"""Owned Web Audit lifecycle: transports, host policy and capture cache."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import TypeVar

import httpx

from .access_policy import BlockCategory, HostAccessPolicy, classify_block, host_of
from .cache import CacheEntry, CaptureCache
from .completeness import inspect_html
from .extractors import choose_extractor
from .fetchers import (
    BrowserFetcherSession,
    ScraplingFetcherSession,
    USER_AGENT,
    _failed,
    _is_pdf,
    _links,
    _title,
    fetch_crawl4ai,
)
from .models import FetchResult

HTTP_HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/pdf;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}
_T = TypeVar("_T", bound=FetchResult)


class CaptureSession:
    """One explicit process lifecycle for all reusable capture transports."""

    def __init__(
        self,
        *,
        cache: CaptureCache | None = None,
        policy: HostAccessPolicy | None = None,
        timeout_seconds: float = 30.0,
        user_agent: str | None = None,
    ) -> None:
        self.timeout_seconds = timeout_seconds
        self.policy = policy or HostAccessPolicy()
        self.cache = cache
        self._client = httpx.Client(
            headers={"User-Agent": user_agent or USER_AGENT, **HTTP_HEADERS},
            follow_redirects=True,
            timeout=timeout_seconds,
            http2=True,
        )
        self._http_request_index = 0
        self._scrapling_session: ScraplingFetcherSession | None = None
        self._browser_session: BrowserFetcherSession | None = None
        self._lifecycle_lock = threading.Lock()
        self._closed = False

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        first_error: Exception | None = None
        resources = [
            self._browser_session,
            self._scrapling_session,
            self._client,
            self.policy,
            self.cache,
        ]
        for resource in resources:
            if resource is None:
                continue
            try:
                resource.close()
            except Exception as exc:  # finish closing the remaining resources
                if first_error is None:
                    first_error = exc
        if first_error is not None:
            raise first_error

    def __enter__(self) -> "CaptureSession":
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        self.close()

    @property
    def client(self) -> httpx.Client:
        return self._client

    def _scrapling(self) -> ScraplingFetcherSession:
        with self._lifecycle_lock:
            if self._scrapling_session is None:
                self._scrapling_session = ScraplingFetcherSession()
            return self._scrapling_session

    def _browser(self) -> BrowserFetcherSession:
        with self._lifecycle_lock:
            if self._browser_session is None:
                self._browser_session = BrowserFetcherSession()
            return self._browser_session

    def _run_network(
        self,
        url: str,
        backend: str,
        operation: Callable[[], _T],
    ) -> _T | FetchResult:
        host = host_of(url)
        lease = self.policy.acquire(host)
        if not lease.acquired:
            return _access_failed(url, backend, lease.reason or "CIRCUIT_OPEN")
        try:
            try:
                result = operation()
            except Exception:
                self.policy.record_failure(host)
                raise
            category = result.metadata.get("block_category", BlockCategory.NONE)
            if category != BlockCategory.NONE:
                self.policy.record_block(
                    host,
                    category,
                    result.metadata.get("retry_after_seconds"),
                )
            elif result.ok:
                self.policy.record_success(host)
            else:
                self.policy.record_failure(host)
            result.metadata.update(
                {
                    "host": host,
                    "host_wait_seconds": lease.wait_seconds,
                    "circuit_state": self.policy.circuit_state(host),
                    "network_attempted": True,
                }
            )
            return result
        finally:
            lease.release()

    def fetch_http(self, url: str, *, selector: str | None = None) -> FetchResult:
        def operation() -> FetchResult:
            self._http_request_index += 1
            request_index = self._http_request_index
            result = self._fetch_http_unleased(url, selector=selector)
            result.metadata.update(
                {
                    "session_reused": request_index > 1,
                    "session_request_index": request_index,
                }
            )
            return result

        return self._run_network(url, "http", operation)

    def _fetch_http_unleased(
        self, url: str, *, selector: str | None = None
    ) -> FetchResult:
        started = time.perf_counter()
        try:
            response = self._client.get(url)
        except httpx.TimeoutException as exc:
            return _failed(url, "http", started, "TIMEOUT", str(exc))
        except httpx.HTTPError as exc:
            return _failed(url, "http", started, "HTTP_ERROR", str(exc))

        status = response.status_code
        body = response.text
        content_type = response.headers.get("content-type")
        title = _title(body) if body else None
        category, retry_after = classify_block(
            status_code=status,
            headers=dict(response.headers),
            body=body,
            title=title,
        )
        if category != BlockCategory.NONE:
            result = _failed(
                url,
                "http",
                started,
                f"BLOCK_{category}",
                _block_message(category, status),
                status_code=status,
                final_url=str(response.url),
            )
            result.metadata.update(
                {
                    "block_category": category,
                    "rate_limited": category == BlockCategory.RATE_LIMITED,
                    "retry_after_seconds": retry_after,
                    "response_length": len(response.content),
                }
            )
            return result

        if _is_pdf(str(response.url), content_type):
            ok = 200 <= status < 400
            return FetchResult(
                url=url,
                final_url=str(response.url),
                fetch_mode="http",
                ok=ok,
                status_code=status,
                content_type=content_type,
                pages_visited=1,
                elapsed_seconds=time.perf_counter() - started,
                stability_reached=ok,
                traversal_complete=ok,
                resource_type="pdf",
                metadata={
                    "content_length": response.headers.get("content-length"),
                    "etag": response.headers.get("etag"),
                    "last_modified": response.headers.get("last-modified"),
                    "download_url": str(response.url),
                },
                error_type=None if ok else "PDF_RESOURCE_ERROR",
                message=None
                if ok
                else "URL 看似 PDF，但服务器未返回可确认的 PDF 资源",
            )

        if status >= 400:
            return _failed(
                url,
                "http",
                started,
                f"HTTP_{status}",
                f"HTTP {status}",
                status_code=status,
                final_url=str(response.url),
            )

        signals = inspect_html(body)
        extractor = choose_extractor(str(response.url), body, selector)
        items = extractor.extract(str(response.url), body) if extractor else []
        return FetchResult(
            url=url,
            final_url=str(response.url),
            fetch_mode="http",
            ok=True,
            status_code=status,
            content_type=content_type,
            title=title,
            html=body,
            links=_links(str(response.url), body),
            items=items,
            pages_visited=1,
            elapsed_seconds=time.perf_counter() - started,
            signals=signals,
            stability_reached=not signals.dynamic_page,
            traversal_complete=not signals.pagination_detected,
            metadata={
                "extractor": extractor.name if extractor else None,
                "global_ordinals": extractor.global_ordinals if extractor else False,
                "content_length_header": response.headers.get("content-length"),
                "received_bytes": len(response.content),
            },
        )

    def fetch_scrapling(
        self, url: str, *, selector: str | None = None, timeout_seconds: float | None = None
    ) -> FetchResult:
        started = time.perf_counter()

        def operation() -> FetchResult:
            try:
                return self._scrapling().fetch(
                    url,
                    selector=selector,
                    timeout_seconds=timeout_seconds or self.timeout_seconds,
                )
            except ImportError as exc:
                return _failed(
                    url,
                    "scrapling",
                    started,
                    "SCRAPLING_UNAVAILABLE",
                    f"scrapling[fetchers] 未安装: {exc}",
                )
            except Exception as exc:
                return _failed(url, "scrapling", started, "SCRAPLING_ERROR", str(exc))

        return self._run_network(
            url,
            "scrapling",
            operation,
        )

    def fetch_browser(
        self,
        url: str,
        *,
        selector: str | None = None,
        max_pages: int = 50,
        wait_ms: int = 800,
        timeout_seconds: float | None = None,
    ) -> FetchResult:
        started = time.perf_counter()

        def operation() -> FetchResult:
            try:
                return self._browser().fetch(
                    url,
                    selector=selector,
                    max_pages=max_pages,
                    wait_ms=wait_ms,
                    timeout_seconds=timeout_seconds or self.timeout_seconds,
                )
            except Exception as exc:
                return _failed(
                    url, "playwright", started, "BROWSER_ERROR", str(exc)
                )

        return self._run_network(
            url,
            "playwright",
            operation,
        )

    def fetch_crawl4ai(
        self, url: str, *, selector: str | None = None, timeout_seconds: float | None = None
    ) -> FetchResult:
        return self._run_network(
            url,
            "crawl4ai",
            lambda: fetch_crawl4ai(
                url,
                selector=selector,
                timeout_seconds=timeout_seconds or self.timeout_seconds,
            ),
        )

    def can_fetch(self, url: str) -> tuple[bool, str | None]:
        return self.policy.can_fetch(host_of(url))

    def cache_get(
        self, url: str, selector: str | None, rendering: str
    ) -> CacheEntry | None:
        if self.cache is None:
            return None
        return self.cache.get(url, selector, rendering)

    def cache_put(self, entry: CacheEntry) -> None:
        if self.cache is not None:
            self.cache.put(entry)


def _access_failed(url: str, backend: str, reason: str) -> FetchResult:
    result = FetchResult(
        url=url,
        final_url=url,
        fetch_mode=backend,
        ok=False,
        elapsed_seconds=0.0,
        error_type=reason,
        message=f"主机访问策略拒绝请求（{reason}），本轮未联网",
    )
    result.metadata.update(
        {
            "block_category": BlockCategory.NONE,
            "circuit_state": reason,
            "host": host_of(url),
            "host_wait_seconds": 0.0,
            "network_attempted": False,
        }
    )
    return result


def _block_message(category: str, status: int | None) -> str:
    if category == BlockCategory.RATE_LIMITED:
        return f"服务器限流（HTTP {status} 或限流页面），已停止后续请求并进入冷却"
    if category == BlockCategory.ACCESS_DENIED:
        return f"访问被拒绝（HTTP {status}），不自动切换后端"
    if category == BlockCategory.CHALLENGE:
        return "检测到人机验证/挑战页，PhDScout 不自动绕过"
    if category == BlockCategory.LOGIN_REQUIRED:
        return "需要登录，PhDScout 不进行凭据自动登录"
    if category == BlockCategory.PAYWALL:
        return "付费墙，PhDScout 不自动绕过"
    return f"访问受限（{category}）"
