"""Offline resilience tests for the PhDScout web-audit access layer.

All tests are network-free: they use local ``http.server`` fixtures,
in-memory/mock backends and monkeypatched clocks. Never hits real websites.
"""

from __future__ import annotations

import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from web_audit.access_policy import (
    BlockCategory,
    CircuitState,
    HostAccessPolicy,
    classify_block,
)
from web_audit.cache import CacheEntry, CaptureCache
from web_audit.capture import capture, _is_rate_or_hard_block
from web_audit.cli import _build_session, parser
from web_audit.completeness import inspect_html
from web_audit.fetchers import (
    BrowserFetcherSession,
    _fetch_browser_page,
    fetch_crawl4ai,
    fetch_http,
    fetch_scrapling,
    markdown_from_html,
)
from web_audit.models import CompletenessStatus, FetchResult
from web_audit.session import CaptureSession


# ---------------------------------------------------------------- local server
class _Handler(BaseHTTPRequestHandler):
    _table: dict[str, tuple[int, str]] = {}
    hits: list[str] = []

    def _serve(self) -> None:
        type(self).hits.append(self.path)
        status, body = type(self)._table.get(self.path, (404, "not found"))
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body.encode())))
        self.end_headers()
        self.wfile.write(body.encode())

    def do_GET(self) -> None:  # noqa: N802
        self._serve()

    def log_message(self, format: str, *args) -> None:  # silence
        pass


@pytest.fixture()
def local_server():
    _Handler._table = {}
    _Handler.hits = []
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server
    server.shutdown()
    server.server_close()


def server_url(server) -> str:
    host, port = server.server_address
    return f"http://127.0.0.1:{port}"


STATIC_HTML = (
    "<html><head><title>Static</title></head><body>"
    "<h1>List</h1>"
    '<div class="item" data-id="1">One</div>'
    '<div class="item" data-id="2">Two</div>'
    "<p>这是一段用于填充可见文本长度的说明文字，确保页面正文显著超过动态页面判定的最小阈值，"
    "从而被正确识别为静态完整页面而不是被误判为动态壳。PhDScout web audit 的完整性审计需要足够"
    "的可见文本才能将页面归类为 PASS，因此这里提供足够长的填充内容，避免短页面触发动态误判。"
    "我们继续补充更多文字以确保总可见字符数超过两百字符的动态页面判定阈值，从而让本夹具在"
    "所有依赖静态页面判定的测试中稳定返回 PASS 完整性状态，不因文本过短而进入动态渲染分支。"
    "</p>"
    "</body></html>"
)


def _successful_result(url: str, mode: str, *, title: str = "Static") -> FetchResult:
    signals = inspect_html(STATIC_HTML)
    return FetchResult(
        url=url,
        final_url=url,
        fetch_mode=mode,
        ok=True,
        status_code=200,
        title=title,
        html=STATIC_HTML,
        pages_visited=1,
        signals=signals,
        stability_reached=True,
        traversal_complete=True,
        metadata={"network_attempted": True},
    )


def test_cache_prevents_duplicate_fetch(local_server, tmp_path: Path) -> None:
    _Handler._table = {"/list": (200, STATIC_HTML)}
    base = server_url(local_server)
    cache = CaptureCache(cache_dir=tmp_path / "cache")
    session = CaptureSession(policy=HostAccessPolicy(min_delay=0.0, jitter=0.0), timeout_seconds=5.0)
    try:
        first = capture(base + "/list", mode="http", cache=cache, selector=".item", session=session)
        assert first.result.ok is True
        assert len(_Handler.hits) == 1

        second = capture(base + "/list", mode="auto", cache=cache, selector=".item", session=session)
        assert second.result.ok is True
        assert second.result.metadata.get("cache_hit") is True
        # backend NOT called again (cache hit => zero network)
        assert len(_Handler.hits) == 1
    finally:
        session.close()


def test_refresh_bypasses_cache(local_server, tmp_path: Path) -> None:
    _Handler._table = {"/r": (200, STATIC_HTML)}
    base = server_url(local_server)
    cache = CaptureCache(cache_dir=tmp_path / "cache")
    session = CaptureSession(policy=HostAccessPolicy(min_delay=0.0, jitter=0.0), timeout_seconds=5.0)
    try:
        capture(base + "/r", mode="http", cache=cache, selector=".item", session=session)
        assert len(_Handler.hits) == 1

        capture(base + "/r", mode="auto", cache=cache, selector=".item", refresh=True, session=session)
        # backend called again because refresh bypasses cache
        assert len(_Handler.hits) == 2
    finally:
        session.close()


def _counting(counter: dict, key: str | None = None):
    def fake(*args, **kwargs):
        target = counter if key is None else counter.setdefault(key, 0)
        if key is not None:
            counter[key] += 1
        else:
            target = counter
            counter["n"] = counter.get("n", 0) + 1
        return FetchResult(url="http://x", final_url="http://x", fetch_mode="mock", ok=False)
    return fake


def _successful_result(url: str, mode: str) -> FetchResult:
    signals = inspect_html(STATIC_HTML)
    return FetchResult(
        url=url,
        final_url=url,
        fetch_mode=mode,
        ok=True,
        status_code=200,
        content_type="text/html",
        title="Static",
        html=STATIC_HTML,
        pages_visited=1,
        signals=signals,
        stability_reached=True,
        traversal_complete=True,
        metadata={"network_attempted": True},
    )


def test_http_429_stops_cascade(local_server, monkeypatch) -> None:
    _Handler._table = {"/x": (429, "too many requests")}
    base = server_url(local_server)
    calls = {}
    monkeypatch.setattr(CaptureSession, "fetch_scrapling", _counting(calls, "scrapling"))
    monkeypatch.setattr(CaptureSession, "fetch_browser", _counting(calls, "playwright"))

    outcome = capture(base + "/x", mode="auto")
    assert outcome.result.metadata.get("block_category") == BlockCategory.RATE_LIMITED
    assert outcome.result.metadata.get("rate_limited") is True
    assert calls.get("scrapling", 0) == 0
    assert calls.get("playwright", 0) == 0


def test_chinese_soft_rate_limit_body_is_classified(local_server, monkeypatch) -> None:
    body = "<html><body>访问过于频繁导致被系统封禁</body></html>"
    _Handler._table = {"/soft": (403, body)}
    base = server_url(local_server)
    calls = {}
    monkeypatch.setattr(CaptureSession, "fetch_scrapling", _counting(calls, "scrapling"))
    monkeypatch.setattr(CaptureSession, "fetch_browser", _counting(calls, "playwright"))

    outcome = capture(base + "/soft", mode="auto")
    assert outcome.result.metadata.get("block_category") == BlockCategory.RATE_LIMITED
    assert calls.get("scrapling", 0) == 0 and calls.get("playwright", 0) == 0


def test_retry_after_governs_cooldown(monkeypatch) -> None:
    policy = HostAccessPolicy()
    monkeypatch.setattr("web_audit.access_policy.time.monotonic", lambda: 1_000.0)

    # 429 with Retry-After: 120 => cooldown >= 120s
    category, ra = classify_block(
        status_code=429,
        headers={"retry-after": "120"},
        body="",
    )
    assert category == BlockCategory.RATE_LIMITED
    assert ra == "120"
    policy.record_block("example.edu", category, ra)
    state = policy._states["example.edu"]
    assert state.circuit_open_until - 1_000.0 >= 120.0


def test_circuit_breaker_blocks_second_request(monkeypatch) -> None:
    policy = HostAccessPolicy()
    now = [1_000.0]
    monkeypatch.setattr("web_audit.access_policy.time.monotonic", lambda: now[0])

    policy.record_block("a.edu", BlockCategory.RATE_LIMITED)
    allowed, reason = policy.can_fetch("a.edu")
    assert allowed is False
    assert reason == "CIRCUIT_OPEN"
    assert policy.circuit_state("a.edu") == CircuitState.OPEN


def test_host_isolation(monkeypatch) -> None:
    policy = HostAccessPolicy()
    now = [1_000.0]
    monkeypatch.setattr("web_audit.access_policy.time.monotonic", lambda: now[0])

    policy.record_block("a.edu", BlockCategory.RATE_LIMITED)
    allowed_a, _ = policy.can_fetch("a.edu")
    allowed_b, _ = policy.can_fetch("b.edu")
    assert allowed_a is False
    assert allowed_b is True


def test_dynamic_fallback_bypasses_static_scrapling(local_server, monkeypatch) -> None:
    dynamic = "<html><body><div id='app'></div><script>fetch('/api')</script></body></html>"
    _Handler._table = {"/dyn": (200, dynamic)}
    base = server_url(local_server)
    calls = {"scrapling": 0, "browser": 0}

    def fake_scrapling(url, *a, **kw):
        calls["scrapling"] += 1
        return _successful_result(url, "scrapling")

    def fake_browser(url, *a, **kw):
        calls["browser"] += 1
        return _successful_result(url, "playwright")

    monkeypatch.setattr(CaptureSession, "fetch_scrapling", fake_scrapling)
    monkeypatch.setattr(CaptureSession, "fetch_browser", fake_browser)
    outcome = capture(base + "/dyn", mode="auto")
    assert outcome.result.ok is True
    assert calls == {"scrapling": 0, "browser": 1}


def test_scrapling_generic_failure_allows_playwright(local_server, monkeypatch) -> None:
    _Handler._table = {"/g": (500, "technical failure")}
    base = server_url(local_server)
    calls = {"scrapling": 0, "playwright": 0}

    def fake_scrapling(url, *a, **kw):
        calls["scrapling"] += 1
        return FetchResult(
            url=url, final_url=url, fetch_mode="scrapling", ok=False,
            error_type="SCRAPLING_ERROR", message="technical failure",
        )

    def fake_playwright(url, *a, **kw):
        calls["playwright"] += 1
        return FetchResult(
            url=url, final_url=url, fetch_mode="playwright", ok=True,
            html=STATIC_HTML,
        )

    monkeypatch.setattr(CaptureSession, "fetch_scrapling", fake_scrapling)
    monkeypatch.setattr(CaptureSession, "fetch_browser", fake_playwright)
    session = CaptureSession(policy=HostAccessPolicy(min_delay=0, jitter=0))
    outcome = capture(base + "/g", mode="auto", session=session)
    session.close()
    assert calls["scrapling"] == 1
    assert calls["playwright"] == 1


def test_scrapling_rate_limit_stops_playwright(local_server, monkeypatch) -> None:
    # A generic HTTP transport/server failure advances to static Scrapling;
    # Scrapling then reports a rate limit, so Playwright must NOT be called.
    _Handler._table = {"/rl": (500, "technical failure")}
    base = server_url(local_server)
    calls = {"scrapling": 0, "playwright": 0}

    def fake_scrapling(url, *a, **kw):
        calls["scrapling"] += 1
        return FetchResult(
            url=url, final_url=url, fetch_mode="scrapling", ok=False,
            status_code=403,
            error_type="BLOCK_RATE_LIMITED",
            metadata={"block_category": BlockCategory.RATE_LIMITED},
        )

    monkeypatch.setattr(CaptureSession, "fetch_scrapling", fake_scrapling)
    monkeypatch.setattr(CaptureSession, "fetch_browser", _counting(calls, "playwright"))
    session = CaptureSession(policy=HostAccessPolicy(min_delay=0, jitter=0))
    outcome = capture(base + "/rl", mode="auto", session=session)
    session.close()
    assert calls["scrapling"] == 1
    assert calls["playwright"] == 0


def test_markdown_no_refetch(local_server, monkeypatch, tmp_path: Path) -> None:
    _Handler._table = {"/md": (200, STATIC_HTML)}
    base = server_url(local_server)
    cache = CaptureCache(cache_dir=tmp_path / "cache")
    crawl_calls = {"n": 0}
    monkeypatch.setattr(CaptureSession, "fetch_crawl4ai", _counting(crawl_calls))

    outcome = capture(base + "/md", mode="auto", markdown=True, cache=cache)
    assert outcome.result.ok is True
    assert "List" in (outcome.result.markdown or "")
    # network fetch count stays 1 — markdown came from local conversion
    assert crawl_calls["n"] == 0
    assert len(_Handler.hits) == 1


def test_explicit_modes_remain_callable(monkeypatch) -> None:
    calls = {"http": 0, "scrapling": 0, "browser": 0, "crawl4ai": 0}

    def make(kind):
        def fake(url, *a, **kw):
            calls[kind] += 1
            return FetchResult(url=url, final_url=url, fetch_mode=kind, ok=True, html=STATIC_HTML)
        return fake

    from web_audit.session import CaptureSession

    monkeypatch.setattr(CaptureSession, "fetch_http", make("http"))
    monkeypatch.setattr(CaptureSession, "fetch_scrapling", make("scrapling"))
    monkeypatch.setattr(CaptureSession, "fetch_browser", make("browser"))
    monkeypatch.setattr(CaptureSession, "fetch_crawl4ai", make("crawl4ai"))

    for mode in ("http", "scrapling", "browser", "crawl4ai"):
        outcome = capture("https://example.edu/x", mode=mode)
        assert outcome.result.ok is True
        assert calls[mode] == 1


def test_session_close_releases_resources() -> None:
    session = CaptureSession(timeout_seconds=5.0)
    assert session._closed is False
    session.close()
    assert session._closed is True
    session.close()  # idempotent


def test_blocked_result_is_not_cached(local_server, tmp_path: Path) -> None:
    _Handler._table = {"/b": (429, "too many requests")}
    base = server_url(local_server)
    cache = CaptureCache(cache_dir=tmp_path / "cache")
    outcome = capture(base + "/b", mode="http", cache=cache)
    assert outcome.result.ok is False
    assert cache.get(base + "/b", None, "auto") is None


def test_markdown_from_html_offline() -> None:
    md = markdown_from_html("<html><body><h1>T</h1><p>Body</p></body></html>")
    assert "T" in md and "Body" in md


class _FakeScraplingResponse:
    def __init__(self, status: int, html: str, url: str = "https://example.edu/x"):
        self.status = status
        self.html_content = html
        self.url = url
        self.headers = {"retry-after": "45"} if status == 429 else {}


class _FakeScraplingManager:
    response = _FakeScraplingResponse(200, STATIC_HTML)
    constructed = 0
    closed = 0

    def __init__(self, **kwargs):
        type(self).constructed += 1

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        type(self).closed += 1

    def get(self, url, **kwargs):
        return type(self).response


def test_real_fetch_scrapling_propagates_rate_limit_metadata(monkeypatch) -> None:
    import scrapling.fetchers

    _FakeScraplingManager.response = _FakeScraplingResponse(
        429, "<html><body>Too Many Requests</body></html>"
    )
    monkeypatch.setattr(scrapling.fetchers, "FetcherSession", _FakeScraplingManager)
    result = fetch_scrapling("https://example.edu/x")
    assert result.ok is False
    assert result.status_code == 429
    assert result.metadata["block_category"] == BlockCategory.RATE_LIMITED
    assert result.metadata["rate_limited"] is True
    assert result.metadata["retry_after_seconds"] == "45"
    assert result.metadata["scrapling_fetcher"] == "FetcherSession"


def test_real_scrapling_rate_limit_path_stops_browser(
    local_server, monkeypatch
) -> None:
    import scrapling.fetchers

    _Handler._table = {"/real-rl": (500, "technical failure")}
    _FakeScraplingManager.response = _FakeScraplingResponse(
        429, "<html><body>Too Many Requests</body></html>"
    )
    monkeypatch.setattr(scrapling.fetchers, "FetcherSession", _FakeScraplingManager)
    calls = {"browser": 0}
    monkeypatch.setattr(
        CaptureSession, "fetch_browser", _counting(calls, "browser")
    )
    session = CaptureSession(policy=HostAccessPolicy(min_delay=0, jitter=0))
    try:
        outcome = capture(server_url(local_server) + "/real-rl", session=session)
    finally:
        session.close()
    assert outcome.result.metadata["block_category"] == BlockCategory.RATE_LIMITED
    assert outcome.result.metadata["backend_attempts"] == ["http", "scrapling"]
    assert calls["browser"] == 0


def test_default_cli_cache_enabled(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("PHDSCOUT_WEB_AUDIT_CACHE_DIR", str(tmp_path / "default"))
    args = parser().parse_args(["https://example.edu/x"])
    session = _build_session(args)
    try:
        assert session.cache is not None
        assert session.cache.cache_dir == tmp_path / "default"
    finally:
        session.close()


def test_no_cache_disables_capture_cache(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("PHDSCOUT_WEB_AUDIT_CACHE_DIR", str(tmp_path / "default"))
    args = parser().parse_args(["https://example.edu/x", "--no-cache"])
    session = _build_session(args)
    try:
        assert session.cache is None
        assert session.policy.state_path == tmp_path / "default" / "access-state.json"
    finally:
        session.close()


def test_auto_http_success_reuses_auto_cache(local_server, tmp_path: Path) -> None:
    _Handler._table = {"/auto-http": (200, STATIC_HTML)}
    session = CaptureSession(
        cache=CaptureCache(tmp_path / "cache"),
        policy=HostAccessPolicy(min_delay=0, jitter=0),
    )
    try:
        first = capture(server_url(local_server) + "/auto-http", session=session)
        second = capture(server_url(local_server) + "/auto-http", session=session)
    finally:
        session.close()
    assert first.result.metadata["backend_attempts"] == ["http"]
    assert second.result.metadata["cache_hit"] is True
    assert second.result.metadata["backend_attempts"] == []
    assert len(_Handler.hits) == 1


def test_auto_scrapling_success_reuses_auto_cache(monkeypatch, tmp_path: Path) -> None:
    calls = {"http": 0, "scrapling": 0, "browser": 0}

    def fake_http(self, url, **kwargs):
        calls["http"] += 1
        return FetchResult(
            url=url,
            final_url=url,
            fetch_mode="http",
            ok=False,
            error_type="HTTP_ERROR",
            metadata={"network_attempted": True},
        )

    def fake_scrapling(self, url, **kwargs):
        calls["scrapling"] += 1
        return _successful_result(url, "scrapling")

    monkeypatch.setattr(CaptureSession, "fetch_http", fake_http)
    monkeypatch.setattr(CaptureSession, "fetch_scrapling", fake_scrapling)
    monkeypatch.setattr(CaptureSession, "fetch_browser", _counting(calls, "browser"))
    session = CaptureSession(cache=CaptureCache(tmp_path / "cache"))
    try:
        first = capture("https://example.edu/s", session=session)
        second = capture("https://example.edu/s", session=session)
    finally:
        session.close()
    assert first.result.metadata["backend_attempts"] == ["http", "scrapling"]
    assert second.result.metadata["cache_hit"] is True
    assert calls == {"http": 1, "scrapling": 1, "browser": 0}


def test_auto_browser_success_reuses_auto_cache(monkeypatch, tmp_path: Path) -> None:
    calls = {"http": 0, "scrapling": 0, "browser": 0}
    dynamic_html = "<html><body><div id='app'></div><script>fetch('/x')</script></body></html>"

    def fake_http(self, url, **kwargs):
        calls["http"] += 1
        return FetchResult(
            url=url,
            final_url=url,
            fetch_mode="http",
            ok=True,
            status_code=200,
            html=dynamic_html,
            signals=inspect_html(dynamic_html),
            metadata={"network_attempted": True},
        )

    def fake_browser(self, url, **kwargs):
        calls["browser"] += 1
        return _successful_result(url, "playwright")

    monkeypatch.setattr(CaptureSession, "fetch_http", fake_http)
    monkeypatch.setattr(CaptureSession, "fetch_scrapling", _counting(calls, "scrapling"))
    monkeypatch.setattr(CaptureSession, "fetch_browser", fake_browser)
    session = CaptureSession(cache=CaptureCache(tmp_path / "cache"))
    try:
        first = capture("https://example.edu/b", session=session)
        second = capture("https://example.edu/b", session=session)
    finally:
        session.close()
    assert first.result.metadata["backend_attempts"] == ["http", "browser"]
    assert second.result.metadata["cache_hit"] is True
    assert calls == {"http": 1, "scrapling": 0, "browser": 1}


def test_explicit_scrapling_cache_is_separate_from_auto(monkeypatch, tmp_path: Path) -> None:
    calls = {"http": 0, "scrapling": 0}

    def fake_scrapling(self, url, **kwargs):
        calls["scrapling"] += 1
        return _successful_result(url, "scrapling")

    def fake_http(self, url, **kwargs):
        calls["http"] += 1
        return _successful_result(url, "http")

    monkeypatch.setattr(CaptureSession, "fetch_scrapling", fake_scrapling)
    monkeypatch.setattr(CaptureSession, "fetch_http", fake_http)
    session = CaptureSession(cache=CaptureCache(tmp_path / "cache"))
    try:
        capture("https://example.edu/separate", mode="scrapling", session=session)
        auto = capture("https://example.edu/separate", mode="auto", session=session)
    finally:
        session.close()
    assert auto.result.metadata.get("cache_hit") is not True
    assert calls == {"http": 1, "scrapling": 1}


def test_refresh_bypasses_read_and_updates_cache(local_server, tmp_path: Path) -> None:
    base = server_url(local_server)
    first_html = STATIC_HTML.replace("<title>Static</title>", "<title>First</title>")
    second_html = STATIC_HTML.replace("<title>Static</title>", "<title>Second</title>")
    _Handler._table = {"/refresh-update": (200, first_html)}
    session = CaptureSession(
        cache=CaptureCache(tmp_path / "cache"),
        policy=HostAccessPolicy(min_delay=0, jitter=0),
    )
    try:
        capture(base + "/refresh-update", session=session)
        _Handler._table["/refresh-update"] = (200, second_html)
        refreshed = capture(base + "/refresh-update", refresh=True, session=session)
        cached = capture(base + "/refresh-update", session=session)
    finally:
        session.close()
    assert refreshed.result.title == "Second"
    assert cached.result.title == "Second"
    assert cached.result.metadata["cache_hit"] is True
    assert len(_Handler.hits) == 2


def test_backend_chain_obeys_reserved_host_pacing(monkeypatch) -> None:
    now = [0.0]
    starts: list[tuple[str, float]] = []

    def fake_sleep(seconds):
        now[0] += seconds

    monkeypatch.setattr("web_audit.access_policy.time.monotonic", lambda: now[0])
    monkeypatch.setattr("web_audit.access_policy.time.sleep", fake_sleep)
    policy = HostAccessPolicy(min_delay=1.0, max_delay=1.0, jitter=0)
    session = CaptureSession(policy=policy)
    response = httpx.Response(
        500,
        text="technical failure",
        request=httpx.Request("GET", "https://example.edu/pacing"),
    )

    def fake_get(url):
        starts.append(("http", now[0]))
        return response

    class FakeScrapling:
        def fetch(self, url, **kwargs):
            starts.append(("scrapling", now[0]))
            return _successful_result(url, "scrapling")

        def close(self):
            pass

    monkeypatch.setattr(session._client, "get", fake_get)
    session._scrapling_session = FakeScrapling()
    try:
        outcome = capture("https://example.edu/pacing", session=session)
    finally:
        session.close()
    assert outcome.result.metadata["backend_attempts"] == ["http", "scrapling"]
    assert starts == [("http", 0.0), ("scrapling", 1.0)]


def test_same_host_concurrency_is_one() -> None:
    policy = HostAccessPolicy(min_delay=0, jitter=0)
    active = 0
    maximum = 0
    lock = threading.Lock()

    def worker():
        nonlocal active, maximum
        lease = policy.acquire("same.edu")
        assert lease.acquired
        try:
            with lock:
                active += 1
                maximum = max(maximum, active)
            time.sleep(0.03)
            with lock:
                active -= 1
        finally:
            lease.release()

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert maximum == 1


def test_different_hosts_are_not_globally_serialized() -> None:
    policy = HostAccessPolicy(min_delay=0, jitter=0)
    barrier = threading.Barrier(2)
    active = 0
    maximum = 0
    lock = threading.Lock()

    def worker(host):
        nonlocal active, maximum
        lease = policy.acquire(host)
        assert lease.acquired
        try:
            with lock:
                active += 1
                maximum = max(maximum, active)
            barrier.wait(timeout=1)
            with lock:
                active -= 1
        finally:
            lease.release()

    threads = [
        threading.Thread(target=worker, args=("a.edu",)),
        threading.Thread(target=worker, args=("b.edu",)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert maximum == 2


def test_half_open_allows_exactly_one_probe_then_success_closes(monkeypatch) -> None:
    now = [1_000.0]
    monkeypatch.setattr("web_audit.access_policy.time.monotonic", lambda: now[0])
    policy = HostAccessPolicy(min_delay=0, jitter=0)
    policy.record_block("a.edu", BlockCategory.RATE_LIMITED)
    assert policy.can_fetch("a.edu") == (False, "CIRCUIT_OPEN")
    now[0] += 31
    assert policy.circuit_state("a.edu") == CircuitState.HALF_OPEN
    first = policy.acquire("a.edu")
    second = policy.acquire("a.edu")
    assert first.acquired is True
    assert second.acquired is False
    assert second.reason == "CIRCUIT_HALF_OPEN_BUSY"
    policy.record_success("a.edu")
    first.release()
    assert policy.circuit_state("a.edu") == CircuitState.CLOSED


def test_half_open_block_reopens_with_longer_cooldown(monkeypatch) -> None:
    now = [1_000.0]
    monkeypatch.setattr("web_audit.access_policy.time.monotonic", lambda: now[0])
    policy = HostAccessPolicy(min_delay=0, jitter=0)
    policy.record_block("a.edu", BlockCategory.RATE_LIMITED)
    now[0] += 31
    lease = policy.acquire("a.edu")
    assert lease.acquired and lease.circuit_state == CircuitState.HALF_OPEN
    policy.record_block("a.edu", BlockCategory.RATE_LIMITED)
    lease.release()
    state = policy._states["a.edu"]
    assert state.circuit == CircuitState.OPEN
    assert state.circuit_open_until - now[0] == 60


def test_cross_process_cooldown_persists_without_sensitive_state(
    monkeypatch, tmp_path: Path
) -> None:
    mono = [100.0]
    wall = [1_000.0]
    monkeypatch.setattr("web_audit.access_policy.time.monotonic", lambda: mono[0])
    monkeypatch.setattr("web_audit.access_policy.time.time", lambda: wall[0])
    state_path = tmp_path / "access-state.json"
    first = HostAccessPolicy(state_path=state_path)
    first.record_block("a.edu", BlockCategory.RATE_LIMITED, "120")
    second = HostAccessPolicy(state_path=state_path)
    assert second.can_fetch("a.edu") == (False, "CIRCUIT_OPEN")
    payload = json.loads(state_path.read_text(encoding="utf-8"))
    assert set(payload["hosts"]["a.edu"]) == {
        "cooldown_until",
        "consecutive_blocks",
        "last_block_category",
        "updated_at",
    }
    serialized = json.dumps(payload).lower()
    assert all(word not in serialized for word in ("cookie", "token", "password", "session_id"))


def test_expired_persisted_cooldown_permits_half_open_probe(
    monkeypatch, tmp_path: Path
) -> None:
    mono = [100.0]
    wall = [1_000.0]
    monkeypatch.setattr("web_audit.access_policy.time.monotonic", lambda: mono[0])
    monkeypatch.setattr("web_audit.access_policy.time.time", lambda: wall[0])
    state_path = tmp_path / "access-state.json"
    HostAccessPolicy(state_path=state_path).record_block(
        "a.edu", BlockCategory.RATE_LIMITED
    )
    mono[0] += 31
    wall[0] += 31
    policy = HostAccessPolicy(state_path=state_path, min_delay=0, jitter=0)
    lease = policy.acquire("a.edu")
    assert lease.acquired is True
    assert lease.circuit_state == CircuitState.HALF_OPEN
    policy.record_success("a.edu")
    lease.release()
    assert policy.circuit_state("a.edu") == CircuitState.CLOSED


def test_http_session_reuse_metadata_is_truthful(monkeypatch) -> None:
    session = CaptureSession(policy=HostAccessPolicy(min_delay=0, jitter=0))

    def response_for(url):
        return httpx.Response(
            200,
            text=STATIC_HTML,
            request=httpx.Request("GET", url),
            headers={"content-type": "text/html"},
        )

    monkeypatch.setattr(session._client, "get", response_for)
    try:
        first = session.fetch_http("https://example.edu/a")
        second = session.fetch_http("https://example.edu/b")
    finally:
        session.close()
    assert first.metadata["session_reused"] is False
    assert second.metadata["session_reused"] is True


def test_scrapling_session_constructed_once_and_closed_once(monkeypatch) -> None:
    import scrapling.fetchers

    _FakeScraplingManager.constructed = 0
    _FakeScraplingManager.closed = 0
    _FakeScraplingManager.response = _FakeScraplingResponse(200, STATIC_HTML)
    monkeypatch.setattr(scrapling.fetchers, "FetcherSession", _FakeScraplingManager)
    session = CaptureSession(policy=HostAccessPolicy(min_delay=0, jitter=0))
    first = session.fetch_scrapling("https://example.edu/a")
    second = session.fetch_scrapling("https://example.edu/b")
    session.close()
    assert _FakeScraplingManager.constructed == 1
    assert _FakeScraplingManager.closed == 1
    assert first.metadata["session_reused"] is False
    assert second.metadata["session_reused"] is True


def test_browser_session_constructed_once_and_closed_once(monkeypatch) -> None:
    import playwright.sync_api

    counts = {"launch": 0, "close": 0, "requests": 0}

    class Page:
        url = "https://example.edu/"

        def set_default_timeout(self, value):
            pass

        def on(self, event, callback):
            pass

        def remove_listener(self, event, callback):
            pass

        def goto(self, url, wait_until):
            self.url = url
            counts["requests"] += 1
            return _FakeBrowserResponse()

        def wait_for_load_state(self, state, timeout):
            pass

        def wait_for_timeout(self, value):
            pass

        def content(self):
            return STATIC_HTML

        def title(self):
            return "Static"

        def close(self):
            pass

    class Context:
        def __init__(self):
            self.page = Page()

        def new_page(self):
            return self.page

        def close(self):
            pass

    class Browser:
        def new_context(self, **kwargs):
            return Context()

        def close(self):
            pass

    class Chromium:
        def launch(self, **kwargs):
            counts["launch"] += 1
            return Browser()

    class Runtime:
        chromium = Chromium()

        def stop(self):
            counts["close"] += 1

    class Manager:
        def start(self):
            return Runtime()

    monkeypatch.setattr(playwright.sync_api, "sync_playwright", lambda: Manager())
    session = CaptureSession(policy=HostAccessPolicy(min_delay=0, jitter=0))
    first = session.fetch_browser("https://example.edu/a")
    second = session.fetch_browser("https://example.edu/b")
    session.close()
    assert counts == {"launch": 1, "close": 1, "requests": 2}
    assert first.metadata["session_reused"] is False
    assert second.metadata["session_reused"] is True


def test_browser_lifecycle_stops_playwright_runtime_object() -> None:
    calls: list[str] = []

    class Closer:
        def __init__(self, name):
            self.name = name

        def close(self):
            calls.append(self.name)

    class Runtime:
        def stop(self):
            calls.append("playwright")

    lifecycle = BrowserFetcherSession.__new__(BrowserFetcherSession)
    lifecycle._page = Closer("page")
    lifecycle._context = Closer("context")
    lifecycle._browser = Closer("browser")
    lifecycle._playwright = Runtime()
    lifecycle._closed = False
    lifecycle.close()
    lifecycle.close()
    assert calls == ["page", "context", "browser", "playwright"]


class _FakeBrowserResponse:
    status = 200
    headers = {"content-type": "text/html"}
    ok = True


class _FakeBrowserPage:
    url = "https://example.edu/soft"

    def set_default_timeout(self, value):
        pass

    def on(self, event, callback):
        pass

    def remove_listener(self, event, callback):
        pass

    def goto(self, url, wait_until):
        self.url = url
        return _FakeBrowserResponse()

    def wait_for_load_state(self, state, timeout):
        pass

    def wait_for_timeout(self, value):
        pass

    def content(self):
        return "<html><title>访问受限</title><body>访问过于频繁，请稍后再试</body></html>"

    def title(self):
        return "访问受限"


def test_browser_soft_limit_page_is_rate_limited() -> None:
    result = _fetch_browser_page(
        _FakeBrowserPage(),
        RuntimeError,
        "https://example.edu/soft",
        selector=None,
        max_pages=1,
        wait_ms=0,
        timeout_seconds=1,
    )
    assert result.ok is False
    assert result.metadata["block_category"] == BlockCategory.RATE_LIMITED
    assert result.metadata["rate_limited"] is True


def test_crawl4ai_explicit_soft_limit_is_classified(monkeypatch) -> None:
    class FakeCrawler:
        def __init__(self, config):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            pass

        async def arun(self, url, config):
            return SimpleNamespace(
                success=True,
                html="<html><body>访问过于频繁，请稍后再试</body></html>",
                cleaned_html="",
                url=url,
                status_code=200,
                links={},
                markdown="",
                error_message=None,
            )

    fake_module = SimpleNamespace(
        AsyncWebCrawler=FakeCrawler,
        BrowserConfig=lambda **kwargs: kwargs,
        CrawlerRunConfig=lambda **kwargs: kwargs,
        CacheMode=SimpleNamespace(BYPASS="BYPASS"),
    )
    monkeypatch.setitem(sys.modules, "crawl4ai", fake_module)
    result = fetch_crawl4ai("https://example.edu/crawl")
    assert result.ok is False
    assert result.metadata["block_category"] == BlockCategory.RATE_LIMITED


def test_cache_strips_sensitive_metadata_but_keeps_diagnostics(tmp_path: Path) -> None:
    cache = CaptureCache(tmp_path / "cache")
    entry = CacheEntry(
        url="https://example.edu/x",
        final_url="https://example.edu/x",
        fetch_mode="http",
        captured_at=time.time(),
        status_code=200,
        content_type="text/html",
        title="x",
        html=STATIC_HTML,
        markdown="",
        metadata={
            "_rendering": "auto",
            "authorization_token": "bad",
            "api_key": "bad",
            "sessionid": "bad",
            "credential": "bad",
            "session_reused": True,
        },
    )
    cache.put(entry)
    loaded = cache.get(entry.url, None, "auto")
    assert loaded is not None
    assert loaded.metadata == {"session_reused": True}


def test_corrupt_cache_index_is_a_harmless_miss(tmp_path: Path) -> None:
    cache = CaptureCache(tmp_path / "cache")
    cache._index_path().write_text("{not-json", encoding="utf-8")
    assert cache.get("https://example.edu/x", None, "auto") is None
