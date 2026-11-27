from __future__ import annotations

import asyncio
import re
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from .completeness import find_api_pagination_candidates, inspect_html
from .extractors import choose_extractor
from .models import FetchResult, Item
from .access_policy import BlockCategory, classify_block


USER_AGENT = "PhDScout-WebAudit/0.1 (+public academic research; concurrency=1)"
PDF_TYPE = "application/pdf"


def _links(url: str, html: str) -> list[dict[str, str]]:
    soup = BeautifulSoup(html, "lxml")
    values: list[dict[str, str]] = []
    seen: set[str] = set()
    for anchor in soup.find_all("a", href=True):
        href = urljoin(url, anchor["href"])
        if href in seen:
            continue
        seen.add(href)
        values.append({"text": " ".join(anchor.stripped_strings), "url": href})
    return values


def _title(html: str) -> str | None:
    soup = BeautifulSoup(html, "lxml")
    return " ".join(soup.title.stripped_strings) if soup.title else None


def _is_pdf(url: str, content_type: str | None) -> bool:
    return PDF_TYPE in (content_type or "").lower() or urlparse(url).path.lower().endswith(".pdf")


def fetch_http(
    url: str,
    *,
    selector: str | None = None,
    timeout_seconds: float = 30.0,
) -> FetchResult:
    started = time.perf_counter()
    headers = {"User-Agent": USER_AGENT, "Accept": "text/html,application/pdf;q=0.9,*/*;q=0.8"}
    try:
        with httpx.Client(
            headers=headers,
            follow_redirects=True,
            timeout=timeout_seconds,
            http2=True,
        ) as client:
            if urlparse(url).path.lower().endswith(".pdf"):
                response = client.head(url)
                if response.status_code in {403, 405} or response.status_code >= 500:
                    response = client.get(url, headers={**headers, "Range": "bytes=0-0"})
                content_type = response.headers.get("content-type")
                ok = 200 <= response.status_code < 400 and _is_pdf(str(response.url), content_type)
                return FetchResult(
                    url=url,
                    final_url=str(response.url),
                    fetch_mode="http",
                    ok=ok,
                    status_code=response.status_code,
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
                    message=None if ok else "URL 看似 PDF，但服务器未返回可确认的 PDF 资源",
                )

            response = client.get(url)
            content_type = response.headers.get("content-type")
            if _is_pdf(str(response.url), content_type):
                return FetchResult(
                    url=url,
                    final_url=str(response.url),
                    fetch_mode="http",
                    ok=response.is_success,
                    status_code=response.status_code,
                    content_type=content_type,
                    pages_visited=1,
                    elapsed_seconds=time.perf_counter() - started,
                    stability_reached=response.is_success,
                    traversal_complete=response.is_success,
                    resource_type="pdf",
                    metadata={
                        "content_length": response.headers.get("content-length"),
                        "download_url": str(response.url),
                    },
                )
            response.raise_for_status()
            html = response.text
            signals = inspect_html(html)
            extractor = choose_extractor(str(response.url), html, selector)
            items = extractor.extract(str(response.url), html) if extractor else []
            return FetchResult(
                url=url,
                final_url=str(response.url),
                fetch_mode="http",
                ok=True,
                status_code=response.status_code,
                content_type=content_type,
                title=_title(html),
                html=html,
                links=_links(str(response.url), html),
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
    except httpx.TimeoutException as exc:
        return _failed(url, "http", started, "TIMEOUT", str(exc))
    except httpx.HTTPStatusError as exc:
        return _failed(
            url,
            "http",
            started,
            f"HTTP_{exc.response.status_code}",
            str(exc),
            status_code=exc.response.status_code,
            final_url=str(exc.response.url),
        )
    except httpx.HTTPError as exc:
        return _failed(url, "http", started, "HTTP_ERROR", str(exc))


def _failed(
    url: str,
    mode: str,
    started: float,
    error_type: str,
    message: str,
    *,
    status_code: int | None = None,
    final_url: str | None = None,
) -> FetchResult:
    return FetchResult(
        url=url,
        final_url=final_url or url,
        fetch_mode=mode,
        ok=False,
        status_code=status_code,
        elapsed_seconds=time.perf_counter() - started,
        error_type=error_type,
        message=message,
    )


def _blocked_result(
    url: str,
    mode: str,
    started: float,
    category: str,
    retry_after: str | None,
    *,
    status_code: int | None,
    final_url: str,
    metadata: dict | None = None,
) -> FetchResult:
    result = _failed(
        url,
        mode,
        started,
        f"BLOCK_{category}",
        f"{mode} 返回访问阻断页面（{category}），已停止后续请求",
        status_code=status_code,
        final_url=final_url,
    )
    result.metadata.update(
        {
            "block_category": category,
            "rate_limited": category == BlockCategory.RATE_LIMITED,
            "retry_after_seconds": retry_after,
            **(metadata or {}),
        }
    )
    return result


def _visible_control(page, pattern: re.Pattern[str]):
    controls = page.locator("a, button, [role=button]")
    for index in range(controls.count()):
        control = controls.nth(index)
        try:
            text = " ".join(control.inner_text(timeout=250).split())
            disabled = (
                control.get_attribute("disabled") is not None
                or control.get_attribute("aria-disabled") == "true"
                or "disabled" in (control.get_attribute("class") or "").lower()
            )
            if control.is_visible() and not disabled and pattern.search(text):
                return control
        except Exception:
            continue
    return None


def _next_numbered_control(page, after_page: int):
    candidates: list[tuple[int, object]] = []
    controls = page.locator(
        ".pagination a, .pagination button, .pager a, .pager button, "
        "[class*=pagination] a, [class*=pagination] button, [data-page]"
    )
    for index in range(controls.count()):
        control = controls.nth(index)
        try:
            label = (control.get_attribute("data-page") or control.inner_text(timeout=250)).strip()
            disabled = (
                control.get_attribute("disabled") is not None
                or control.get_attribute("aria-disabled") == "true"
                or re.search(
                    r"\b(?:disabled|active|current)\b",
                    control.get_attribute("class") or "",
                    re.I,
                )
            )
            if label.isdigit() and int(label) > after_page and control.is_visible() and not disabled:
                candidates.append((int(label), control))
        except Exception:
            continue
    return min(candidates, key=lambda pair: pair[0]) if candidates else (None, None)


def _scroll_until_stable(page, extractor, url: str, max_rounds: int = 8) -> tuple[list[Item], bool, int]:
    collected: list[Item] = []
    stable_rounds = 0
    prior_signature: tuple[int, int] | None = None
    rounds = 0
    while rounds < max_rounds and stable_rounds < 3:
        html = page.content()
        if extractor:
            collected.extend(extractor.extract(url, html))
        height = page.evaluate("document.documentElement.scrollHeight")
        count = len(collected)
        signature = (height, count)
        stable_rounds = stable_rounds + 1 if signature == prior_signature else 0
        prior_signature = signature
        page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
        page.wait_for_timeout(700)
        rounds += 1
    return collected, stable_rounds >= 3, rounds


class BrowserFetcherSession:
    """Small reusable, ephemeral Playwright lifecycle (no persistent profile)."""

    def __init__(self) -> None:
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
        from playwright.sync_api import sync_playwright

        self.timeout_error = PlaywrightTimeoutError
        self._manager = sync_playwright()
        self._playwright = self._manager.start()
        self._browser = self._playwright.chromium.launch(headless=True)
        self._context = self._browser.new_context(user_agent=USER_AGENT)
        self._page = self._context.new_page()
        self._request_index = 0
        self._closed = False

    def fetch(
        self,
        url: str,
        *,
        selector: str | None = None,
        max_pages: int = 50,
        wait_ms: int = 800,
        timeout_seconds: float = 45.0,
    ) -> FetchResult:
        self._request_index += 1
        result = _fetch_browser_page(
            self._page,
            self.timeout_error,
            url,
            selector=selector,
            max_pages=max_pages,
            wait_ms=wait_ms,
            timeout_seconds=timeout_seconds,
        )
        result.metadata.update(
            {
                "session_reused": self._request_index > 1,
                "session_request_index": self._request_index,
                "browser_ephemeral_context": True,
            }
        )
        return result

    def close(self) -> None:
        if self._closed:
            return
        try:
            self._page.close()
        finally:
            try:
                self._context.close()
            finally:
                try:
                    self._browser.close()
                finally:
                    self._playwright.stop()
                    self._closed = True

    def __enter__(self) -> "BrowserFetcherSession":
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        self.close()


def fetch_browser(
    url: str,
    *,
    selector: str | None = None,
    max_pages: int = 50,
    wait_ms: int = 800,
    timeout_seconds: float = 45.0,
    browser_session: BrowserFetcherSession | None = None,
) -> FetchResult:
    """One-shot compatibility wrapper, or use an owned browser session."""
    if browser_session is not None:
        return browser_session.fetch(
            url,
            selector=selector,
            max_pages=max_pages,
            wait_ms=wait_ms,
            timeout_seconds=timeout_seconds,
        )
    try:
        with BrowserFetcherSession() as owned:
            return owned.fetch(
                url,
                selector=selector,
                max_pages=max_pages,
                wait_ms=wait_ms,
                timeout_seconds=timeout_seconds,
            )
    except Exception as exc:
        return _failed(url, "playwright", time.perf_counter(), "BROWSER_ERROR", str(exc))


def _fetch_browser_page(
    page,
    timeout_error,
    url: str,
    *,
    selector: str | None,
    max_pages: int,
    wait_ms: int,
    timeout_seconds: float,
) -> FetchResult:
    started = time.perf_counter()
    observed_requests: list[str] = []

    def observe_request(request) -> None:
        if request.resource_type in {"xhr", "fetch"}:
            observed_requests.append(request.url)

    page.set_default_timeout(timeout_seconds * 1_000)
    page.on("request", observe_request)
    try:
        response = page.goto(url, wait_until="domcontentloaded")
        try:
            page.wait_for_load_state(
                "networkidle", timeout=min(15_000, timeout_seconds * 1_000)
            )
        except timeout_error:
            pass
        if wait_ms:
            page.wait_for_timeout(wait_ms)

        html = page.content()
        final_url = page.url
        status = response.status if response else None
        headers = response.headers if response else {}
        title = page.title()
        category, retry_after = classify_block(
            status_code=status,
            headers=headers,
            body=html,
            title=title,
        )
        if category != BlockCategory.NONE:
            return _blocked_result(
                url,
                "playwright",
                started,
                category,
                retry_after,
                status_code=status,
                final_url=final_url,
                metadata={"browser_backend": "playwright"},
            )

        signals = inspect_html(html)
        extractor = choose_extractor(final_url, html, selector)
        items: list[Item] = extractor.extract(final_url, html) if extractor else []
        initial_count = len(items)
        pages_visited = 1
        traversal_complete = not signals.pagination_detected
        stability_reached = not signals.pagination_detected
        max_pages_hit = False

        if signals.pagination_type in {"load_more", "next_button", "page_numbers"}:
            load_pattern = re.compile(
                r"(?:加载更多|显示更多|load\s*more|show\s*more)", re.I
            )
            next_pattern = re.compile(
                r"^(?:下一页|下页|next|next\s*page|›|»|>)$", re.I
            )
            highest_numbered_page = 1
            while pages_visited < max_pages:
                control = _visible_control(page, load_pattern)
                if control is None:
                    control = _visible_control(page, next_pattern)
                numbered_page = None
                if control is None and signals.pagination_type == "page_numbers":
                    numbered_page, control = _next_numbered_control(
                        page, highest_numbered_page
                    )
                if control is None:
                    traversal_complete = True
                    stability_reached = True
                    break
                before = page.content()
                control.click()
                page.wait_for_timeout(max(wait_ms, 500))
                try:
                    page.wait_for_load_state("networkidle", timeout=8_000)
                except timeout_error:
                    pass
                after = page.content()
                pages_visited += 1
                if numbered_page is not None:
                    highest_numbered_page = numbered_page
                current_extractor = choose_extractor(page.url, after, selector) or extractor
                if current_extractor:
                    items.extend(current_extractor.extract(page.url, after))
                if after == before:
                    traversal_complete = True
                    stability_reached = True
                    break
            else:
                max_pages_hit = True
        elif signals.pagination_type == "infinite_scroll":
            more, stability_reached, rounds = _scroll_until_stable(
                page, extractor, final_url
            )
            items.extend(more)
            pages_visited = max(1, rounds)
            traversal_complete = stability_reached

        rendered_html = page.content()
        final_category, final_retry_after = classify_block(
            status_code=status,
            headers=headers,
            body=rendered_html,
            title=page.title(),
        )
        if final_category != BlockCategory.NONE:
            return _blocked_result(
                url,
                "playwright",
                started,
                final_category,
                final_retry_after,
                status_code=status,
                final_url=page.url,
                metadata={"browser_backend": "playwright"},
            )
        rendered_signals = inspect_html(rendered_html)
        rendered_signals.api_pagination_candidates = find_api_pagination_candidates(
            observed_requests
        )
        if signals.pagination_detected:
            rendered_signals.pagination_detected = True
            rendered_signals.pagination_type = signals.pagination_type
            rendered_signals.next_available = not traversal_complete
        if max_pages_hit:
            rendered_signals.next_available = True
        return FetchResult(
            url=url,
            final_url=page.url,
            fetch_mode="playwright",
            ok=response is None or response.ok,
            status_code=status,
            content_type=(headers.get("content-type") if response else None),
            title=title,
            html=rendered_html,
            links=_links(page.url, rendered_html),
            items=items,
            pages_visited=pages_visited,
            elapsed_seconds=time.perf_counter() - started,
            signals=rendered_signals,
            stability_reached=stability_reached,
            traversal_complete=traversal_complete,
            metadata={
                "extractor": extractor.name if extractor else None,
                "global_ordinals": extractor.global_ordinals if extractor else False,
                "initial_items": initial_count,
                "observed_xhr_fetch": len(observed_requests),
                "max_pages_hit": max_pages_hit,
                "browser_backend": "playwright",
            },
        )
    except timeout_error as exc:
        return _failed(url, "playwright", started, "TIMEOUT", str(exc))
    except Exception as exc:
        return _failed(url, "playwright", started, "BROWSER_ERROR", str(exc))
    finally:
        try:
            page.remove_listener("request", observe_request)
        except Exception:
            pass


def _markdown_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    for attribute in ("raw_markdown", "fit_markdown"):
        candidate = getattr(value, attribute, None)
        if isinstance(candidate, str):
            return candidate
    return str(value)


def fetch_crawl4ai(
    url: str,
    *,
    selector: str | None = None,
    timeout_seconds: float = 60.0,
) -> FetchResult:
    started = time.perf_counter()

    async def _crawl():
        from crawl4ai import AsyncWebCrawler, BrowserConfig, CacheMode, CrawlerRunConfig

        browser_config = BrowserConfig(headless=True, verbose=False)
        run_config = CrawlerRunConfig(
            cache_mode=CacheMode.BYPASS,
            page_timeout=int(timeout_seconds * 1_000),
        )
        async with AsyncWebCrawler(config=browser_config) as crawler:
            return await crawler.arun(url=url, config=run_config)

    try:
        crawl = asyncio.run(_crawl())
        html = getattr(crawl, "html", None) or getattr(crawl, "cleaned_html", None) or ""
        final_url = getattr(crawl, "url", None) or url
        status = getattr(crawl, "status_code", None)
        category, retry_after = classify_block(
            status_code=status,
            headers={},
            body=html,
            title=_title(html),
        )
        if category != BlockCategory.NONE:
            return _blocked_result(
                url,
                "crawl4ai",
                started,
                category,
                retry_after,
                status_code=status,
                final_url=final_url,
                metadata={"crawl4ai_backend": True},
            )
        if not crawl.success:
            return _failed(
                url,
                "crawl4ai",
                started,
                "CRAWL4AI_ERROR",
                crawl.error_message or "Crawl4AI 返回失败",
                status_code=status,
                final_url=final_url,
            )
        extractor = choose_extractor(final_url, html, selector)
        items = extractor.extract(final_url, html) if extractor else []
        flattened_links: list[dict[str, str]] = []
        if isinstance(crawl.links, dict):
            for category, entries in crawl.links.items():
                for entry in entries or []:
                    if isinstance(entry, dict) and entry.get("href"):
                        flattened_links.append(
                            {
                                "text": entry.get("text", ""),
                                "url": entry["href"],
                                "category": category,
                            }
                        )
        signals = inspect_html(html)
        return FetchResult(
            url=url,
            final_url=final_url,
            fetch_mode="crawl4ai",
            ok=True,
            status_code=status,
            content_type="text/html",
            title=_title(html),
            html=html,
            markdown=_markdown_text(crawl.markdown),
            links=flattened_links,
            items=items,
            pages_visited=1,
            elapsed_seconds=time.perf_counter() - started,
            signals=signals,
            stability_reached=not signals.pagination_detected,
            traversal_complete=not signals.pagination_detected,
            metadata={
                "extractor": extractor.name if extractor else None,
                "global_ordinals": extractor.global_ordinals if extractor else False,
                "markdown_generated": bool(_markdown_text(crawl.markdown).strip()),
                "crawl4ai_links": len(flattened_links),
            },
        )
    except TimeoutError as exc:
        return _failed(url, "crawl4ai", started, "TIMEOUT", str(exc))
    except Exception as exc:
        return _failed(url, "crawl4ai", started, "CRAWL4AI_ERROR", str(exc))


def markdown_from_html(html: str) -> str:
    """Offline HTML -> Markdown conversion (no second network fetch).

    Uses ``markdownify`` (the same engine Scrapling's ``Response.markdown``
    relies on) directly on the already-fetched HTML string.
    """
    import re

    import markdownify

    if not html:
        return ""
    try:
        # Pre-strip style/script blocks so their raw CSS/JS never leaks into
        # markdown (markdownify's strip option is not always sufficient).
        cleaned = re.sub(
            r"<(?:style|script|noscript)\b[^>]*>.*?</(?:style|script|noscript)>",
            " ",
            html,
            flags=re.S | re.I,
        )
        return markdownify.markdownify(
            cleaned,
            heading_style="ATX",
            bullets="-",
            strip=["script", "style", "noscript"],
        ).strip()
    except Exception:
        return ""


class ScraplingFetcherSession:
    """Reusable Scrapling static HTTP/TLS transport."""

    def __init__(self) -> None:
        from scrapling.fetchers import FetcherSession

        self._manager = FetcherSession(impersonate="chrome")
        self._session = self._manager.__enter__()
        self._request_index = 0
        self._closed = False

    def fetch(
        self,
        url: str,
        *,
        selector: str | None = None,
        timeout_seconds: float = 30.0,
    ) -> FetchResult:
        self._request_index += 1
        return fetch_scrapling(
            url,
            selector=selector,
            timeout_seconds=timeout_seconds,
            transport_session=self._session,
            session_request_index=self._request_index,
        )

    def close(self) -> None:
        if not self._closed:
            self._manager.__exit__(None, None, None)
            self._closed = True

    def __enter__(self) -> "ScraplingFetcherSession":
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        self.close()


def fetch_scrapling(
    url: str,
    *,
    selector: str | None = None,
    timeout_seconds: float = 30.0,
    session_reuse: bool = True,
    transport_session=None,
    session_request_index: int | None = None,
) -> FetchResult:
    """Fetch with Scrapling static transport and propagate real block metadata."""
    started = time.perf_counter()
    owned: ScraplingFetcherSession | None = None
    try:
        if transport_session is None:
            owned = ScraplingFetcherSession()
            transport_session = owned._session
            session_request_index = 1
        response = transport_session.get(url, stealthy_headers=True)
        html = response.html_content or ""
        status = int(response.status) if response.status is not None else None
        final_url = response.url or url
        raw_headers = getattr(response, "headers", {}) or {}
        try:
            headers = dict(raw_headers)
        except (TypeError, ValueError):
            headers = {}

        title = _title(html)
        category, retry_after = classify_block(
            status_code=status,
            headers=headers,
            body=html,
            title=title,
        )
        common_metadata = {
            "scrapling_fetcher": "FetcherSession",
            "scrapling_http_transport": True,
            "session_reused": bool(session_request_index and session_request_index > 1),
            "session_request_index": session_request_index or 1,
        }
        if category != BlockCategory.NONE:
            return _blocked_result(
                url,
                "scrapling",
                started,
                category,
                retry_after,
                status_code=status,
                final_url=final_url,
                metadata=common_metadata,
            )
        signals = inspect_html(html)
        extractor = choose_extractor(final_url, html, selector)
        items = extractor.extract(final_url, html) if extractor else []
        return FetchResult(
            url=url,
            final_url=final_url,
            fetch_mode="scrapling",
            ok=status is None or 200 <= status < 400,
            status_code=status,
            content_type=headers.get("content-type", "text/html"),
            title=title,
            html=html,
            links=_links(final_url, html),
            items=items,
            pages_visited=1,
            elapsed_seconds=time.perf_counter() - started,
            signals=signals,
            stability_reached=not signals.dynamic_page,
            traversal_complete=not signals.pagination_detected,
            metadata={
                "extractor": extractor.name if extractor else None,
                "global_ordinals": extractor.global_ordinals if extractor else False,
                **common_metadata,
            },
            error_type=None if status is None or 200 <= status < 400 else f"HTTP_{status}",
            message=None if status is None or 200 <= status < 400 else f"HTTP {status}",
        )
    except ImportError as exc:  # pragma: no cover - depends on optional dep
        return _failed(
            url,
            "scrapling",
            started,
            "SCRAPLING_UNAVAILABLE",
            f"scrapling[fetchers] 未安装: {exc}",
        )
    except Exception as exc:
        return _failed(url, "scrapling", started, "SCRAPLING_ERROR", str(exc))
    finally:
        if owned is not None:
            owned.close()
