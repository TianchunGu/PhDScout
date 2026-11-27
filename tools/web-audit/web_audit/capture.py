from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path

from .access_policy import BlockCategory
from .cache import CacheEntry, CaptureCache
from .completeness import build_audit
from .fetchers import markdown_from_html
from .models import AuditReport, CompletenessStatus, FetchResult
from .session import CaptureSession


@dataclass
class CaptureOutcome:
    result: FetchResult
    audit: AuditReport
    http_audit: AuditReport | None = None


def _items_expected(result: FetchResult, selector: str | None) -> bool:
    return bool(selector or result.metadata.get("extractor"))


def _blocked(result: FetchResult) -> bool:
    return (result.metadata.get("block_category") or BlockCategory.NONE) != BlockCategory.NONE


def _is_rate_or_hard_block(result: FetchResult) -> bool:
    category = result.metadata.get("block_category")
    return category in {
        BlockCategory.RATE_LIMITED,
        BlockCategory.ACCESS_DENIED,
        BlockCategory.CHALLENGE,
        BlockCategory.LOGIN_REQUIRED,
        BlockCategory.PAYWALL,
        BlockCategory.ROBOTS_DISALLOWED,
    }


def _apply_markdown_local(result: FetchResult) -> FetchResult:
    """Convert already-fetched HTML to Markdown locally (zero network)."""
    if result.html and not result.markdown:
        result.markdown = markdown_from_html(result.html)
        result.metadata["markdown_local"] = bool(result.markdown)
    return result


def capture(
    url: str,
    *,
    mode: str = "auto",
    selector: str | None = None,
    max_pages: int = 50,
    wait_ms: int = 800,
    timeout_seconds: float = 45.0,
    markdown: bool = False,
    refresh: bool = False,
    session: CaptureSession | None = None,
    cache: CaptureCache | None = None,
) -> CaptureOutcome:
    """Capture pipeline with resilience.

    ``session``/``cache`` may be injected for lifecycle control and tests;
    otherwise a session is created here and closed at the end of the call.
    """
    own_session = session is None
    if session is None:
        session = CaptureSession(timeout_seconds=timeout_seconds)
    if cache is not None:
        session.cache = cache
    try:
        return _capture_inner(
            url,
            mode=mode,
            selector=selector,
            max_pages=max_pages,
            wait_ms=wait_ms,
            timeout_seconds=timeout_seconds,
            markdown=markdown,
            refresh=refresh,
            session=session,
        )
    finally:
        if own_session:
            session.close()


def _capture_inner(
    url: str,
    *,
    mode: str,
    selector: str | None,
    max_pages: int,
    wait_ms: int,
    timeout_seconds: float,
    markdown: bool,
    refresh: bool,
    session: CaptureSession,
) -> CaptureOutcome:
    if mode not in {"auto", "http", "scrapling", "browser", "crawl4ai"}:
        raise ValueError(f"不支持的 mode: {mode}")

    # Cache namespace follows the requested mode, never the backend eventually
    # selected by auto. A cache hit has zero backend attempts.
    if not refresh:
        entry = session.cache_get(url, selector, mode)
        if entry is not None:
            result = _entry_to_result(entry, url=url, selector=selector)
            audit = build_audit(result, items_expected=_items_expected(result, selector))
            return CaptureOutcome(result=result, audit=audit)

    if mode != "auto":
        result = _explicit_fetch(
            session,
            url,
            mode=mode,
            selector=selector,
            max_pages=max_pages,
            wait_ms=wait_ms,
            timeout_seconds=timeout_seconds,
        )
        explicit_attempts: list[str] = []
        _append_attempt(explicit_attempts, result, mode)
        _set_attempts(result, explicit_attempts)
        if markdown and result.ok and result.html and mode != "crawl4ai":
            _apply_markdown_local(result)
        audit = build_audit(result, items_expected=_items_expected(result, selector))
        if result.ok:
            _maybe_cache_success(session, result, selector, namespace=mode)
            # Preserve the established safe shortcut: an explicit successful
            # static PASS HTTP capture is also valid input for later auto.
            if (
                mode == "http"
                and audit.completeness_status == CompletenessStatus.PASS
                and not result.signals.dynamic_page
            ):
                _maybe_cache_success(session, result, selector, namespace="auto")
        return CaptureOutcome(result=result, audit=audit)

    attempts: list[str] = []
    http_result = session.fetch_http(url, selector=selector)
    _append_attempt(attempts, http_result, "http")
    _set_attempts(http_result, attempts)
    http_audit = build_audit(http_result, items_expected=_items_expected(http_result, selector))

    if http_result.resource_type == "pdf":
        return CaptureOutcome(result=http_result, audit=http_audit, http_audit=http_audit)

    if _is_rate_or_hard_block(http_result) or not http_result.metadata.get(
        "network_attempted", True
    ):
        _maybe_cache_failure(session, http_result, selector)
        return CaptureOutcome(result=http_result, audit=http_audit, http_audit=http_audit)

    http_pass = http_audit.completeness_status == CompletenessStatus.PASS
    if http_pass and not http_result.signals.dynamic_page:
        if markdown:
            _apply_markdown_local(http_result)
        _maybe_cache_success(session, http_result, selector, namespace="auto")
        return CaptureOutcome(result=http_result, audit=http_audit, http_audit=http_audit)

    # Scrapling is a static compatibility transport, not a JS renderer.
    # Dynamic/sparse HTTP content goes directly to the browser.
    if _http_transport_failure(http_result):
        scrapling_result = session.fetch_scrapling(
            url, selector=selector, timeout_seconds=timeout_seconds
        )
        _append_attempt(attempts, scrapling_result, "scrapling")
        _set_attempts(scrapling_result, attempts)
        scrapling_audit = build_audit(
            scrapling_result,
            items_expected=_items_expected(scrapling_result, selector),
        )
        if _is_rate_or_hard_block(scrapling_result) or not scrapling_result.metadata.get(
            "network_attempted", True
        ):
            _maybe_cache_failure(session, scrapling_result, selector)
            return CaptureOutcome(
                result=scrapling_result,
                audit=scrapling_audit,
                http_audit=http_audit,
            )
        if (
            scrapling_result.ok
            and scrapling_audit.completeness_status == CompletenessStatus.PASS
            and not scrapling_result.signals.dynamic_page
        ):
            if markdown:
                _apply_markdown_local(scrapling_result)
            _maybe_cache_success(session, scrapling_result, selector, namespace="auto")
            return CaptureOutcome(
                result=scrapling_result,
                audit=scrapling_audit,
                http_audit=http_audit,
            )
    elif not http_result.ok:
        # 4xx and other non-transport failures do not justify another request.
        return CaptureOutcome(result=http_result, audit=http_audit, http_audit=http_audit)

    browser_result = session.fetch_browser(
        url,
        selector=selector,
        max_pages=max_pages,
        wait_ms=wait_ms,
        timeout_seconds=timeout_seconds,
    )
    _append_attempt(attempts, browser_result, "browser")
    _set_attempts(browser_result, attempts)
    if markdown and browser_result.ok:
        _apply_markdown_local(browser_result)
    browser_result.metadata["http_initial_status"] = http_audit.completeness_status.value
    browser_result.metadata["http_initial_items"] = http_audit.deduplicated_items
    browser_audit = build_audit(
        browser_result,
        items_expected=_items_expected(browser_result, selector),
    )
    if browser_result.ok:
        _maybe_cache_success(session, browser_result, selector, namespace="auto")
    return CaptureOutcome(
        result=browser_result,
        audit=browser_audit,
        http_audit=http_audit,
    )


def _explicit_fetch(
    session: CaptureSession,
    url: str,
    *,
    mode: str,
    selector: str | None,
    max_pages: int,
    wait_ms: int,
    timeout_seconds: float,
) -> FetchResult:
    if mode == "http":
        return session.fetch_http(url, selector=selector)
    if mode == "scrapling":
        return session.fetch_scrapling(
            url, selector=selector, timeout_seconds=timeout_seconds
        )
    if mode == "browser":
        return session.fetch_browser(
            url,
            selector=selector,
            max_pages=max_pages,
            wait_ms=wait_ms,
            timeout_seconds=timeout_seconds,
        )
    return session.fetch_crawl4ai(
        url, selector=selector, timeout_seconds=timeout_seconds
    )


def _http_transport_failure(result: FetchResult) -> bool:
    if result.ok:
        return False
    if result.error_type in {"TIMEOUT", "HTTP_ERROR"}:
        return True
    if result.error_type and result.error_type.startswith("HTTP_5"):
        return True
    return False


def _append_attempt(attempts: list[str], result: FetchResult, backend: str) -> None:
    if result.metadata.get("network_attempted", True):
        attempts.append(backend)


def _set_attempts(result: FetchResult, attempts: list[str]) -> None:
    result.metadata["backend_attempts"] = list(attempts)


def _entry_to_result(
    entry: CacheEntry, *, url: str, selector: str | None
) -> FetchResult:
    fetch_mode = entry.fetch_mode
    signals_result = _signals_from_html(entry.html)
    from .extractors import choose_extractor

    extractor = choose_extractor(entry.final_url, entry.html, selector)
    items = extractor.extract(entry.final_url, entry.html) if extractor else []
    metadata = {
        **entry.metadata,
        "cache_hit": True,
        "captured_at": entry.captured_at,
        "cache_age_seconds": entry.age_seconds(),
        "cache_ttl_seconds": entry.ttl_seconds,
        "backend_attempts": [],
        "network_attempted": False,
    }
    return FetchResult(
        url=url,
        final_url=entry.final_url,
        fetch_mode=fetch_mode,
        ok=True,
        status_code=entry.status_code,
        content_type=entry.content_type,
        title=entry.title,
        html=entry.html,
        markdown=entry.markdown,
        items=items,
        pages_visited=1,
        signals=signals_result,
        stability_reached=not signals_result.dynamic_page,
        traversal_complete=not signals_result.pagination_detected,
        metadata=metadata,
    )


def _signals_from_html(html: str):
    from .completeness import inspect_html

    return inspect_html(html)


def _maybe_cache_success(
    session: CaptureSession,
    result: FetchResult,
    selector: str | None,
    *,
    namespace: str,
) -> None:
    if session.cache is None or not result.ok:
        return
    if not result.html and result.resource_type != "pdf":
        return
    entry = CacheEntry(
        url=result.url,
        final_url=result.final_url,
        fetch_mode=result.fetch_mode,
        captured_at=time.time(),
        status_code=result.status_code,
        content_type=result.content_type,
        title=result.title,
        html=result.html or "",
        markdown=result.markdown or "",
        metadata={**result.metadata, "_selector": selector, "_rendering": namespace},
    )
    session.cache.put(entry)


def _maybe_cache_failure(
    session: CaptureSession, result: FetchResult, selector: str | None
) -> None:
    # intentionally: do NOT cache failed/blocked results as usable captures
    return


def write_artifacts(outcome: CaptureOutcome, output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    result = outcome.result
    audit_value = outcome.audit.to_dict()
    if outcome.http_audit:
        audit_value["http_initial_audit"] = outcome.http_audit.to_dict()
    (output_dir / "audit.json").write_text(
        json.dumps(audit_value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (output_dir / "links.json").write_text(
        json.dumps(result.links, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    if result.html:
        html_name = "raw.html" if result.fetch_mode == "http" else "rendered.html"
        (output_dir / html_name).write_text(result.html, encoding="utf-8")
    if result.markdown:
        (output_dir / "content.md").write_text(result.markdown, encoding="utf-8")


def human_report(outcome: CaptureOutcome) -> str:
    audit = outcome.audit
    result = outcome.result
    meta = result.metadata
    lines = [
        "WEB_CAPTURE_AUDIT",
        "",
        f"URL: {audit.url}",
        f"Final URL: {audit.final_url}",
        f"Mode: {audit.fetch_mode}",
        f"Resource: {audit.resource_type}",
        f"HTTP status: {audit.http_status}",
        f"Dynamic: {str(audit.dynamic_page).lower()}",
        f"Pagination: {str(audit.pagination_detected).lower()}",
        f"Pagination type: {audit.pagination_type}",
        f"Pages: {audit.pages_visited}",
        f"Raw items: {audit.raw_items}",
        f"Unique items: {audit.deduplicated_items}",
        f"Duplicates: {audit.duplicates_removed}",
        f"Reported total: {audit.reported_total}",
        f"First: {audit.first_item}",
        f"Last: {audit.last_item}",
        f"Stability: {str(audit.stability_reached).lower()}",
        f"Completeness: {audit.completeness_status.value}",
        f"Reason: {audit.reason}",
        f"Elapsed: {audit.elapsed_seconds:.3f}s",
    ]
    if meta.get("cache_hit"):
        lines.append(f"Cache: hit (age {meta.get('cache_age_seconds', 0):.0f}s / ttl {meta.get('cache_ttl_seconds', 0)}s)")
    else:
        lines.append(f"Cache: miss")
    lines.append(f"Session reused: {str(bool(meta.get('session_reused'))).lower()}")
    block = meta.get("block_category")
    if block and block != BlockCategory.NONE:
        lines.append(f"Block category: {block}")
    if meta.get("rate_limited"):
        lines.append(f"Rate limited: true")
    if meta.get("retry_after_seconds"):
        lines.append(f"Retry after: {meta.get('retry_after_seconds')}s")
    circuit = meta.get("circuit_state")
    if circuit:
        lines.append(f"Circuit: {circuit}")
    attempts = meta.get("backend_attempts")
    if attempts:
        lines.append(f"Backend attempts: {attempts}")
    if audit.error_type:
        lines.extend(
            [
                f"Error type: {audit.error_type}",
                f"Message: {audit.message}",
            ]
        )
    if outcome.http_audit and outcome.http_audit is not audit:
        lines.extend(
            [
                "",
                "HTTP_INITIAL_AUDIT",
                f"Items: {outcome.http_audit.deduplicated_items}",
                f"Completeness: {outcome.http_audit.completeness_status.value}",
                f"Elapsed: {outcome.http_audit.elapsed_seconds:.3f}s",
            ]
        )
    return "\n".join(lines)
