from pathlib import Path

from web_audit.completeness import build_audit, deduplicate_items, inspect_html
from web_audit.cli import validate_public_url
from web_audit.extractors.base import GenericSelectorExtractor
from web_audit.models import CompletenessStatus, FetchResult, Item, PageSignals


FIXTURES = Path(__file__).parent / "fixtures"


def result(**overrides) -> FetchResult:
    values = {
        "url": "https://example.edu/list",
        "final_url": "https://example.edu/list",
        "fetch_mode": "http",
        "ok": True,
        "status_code": 200,
        "pages_visited": 1,
        "stability_reached": True,
        "traversal_complete": True,
    }
    values.update(overrides)
    return FetchResult(**values)


def test_deduplicate_preserves_first_occurrence() -> None:
    items = [
        Item(key="101", text="甲"),
        Item(key="102", text="乙"),
        Item(key="101", text="甲（重复）"),
    ]
    unique = deduplicate_items(items)
    assert [item.key for item in unique] == ["101", "102"]
    assert unique[0].text == "甲"


def test_pagination_end_and_duplicates_produce_pass() -> None:
    page_1 = (FIXTURES / "page_1.html").read_text(encoding="utf-8")
    page_2 = (FIXTURES / "page_2.html").read_text(encoding="utf-8")
    extractor = GenericSelectorExtractor(".item")
    items = extractor.extract("https://example.edu/page_1.html", page_1)
    items += extractor.extract("https://example.edu/page_2.html", page_2)
    signals = inspect_html(page_1)
    signals.next_available = False
    audit = build_audit(
        result(
            fetch_mode="playwright",
            items=items,
            pages_visited=2,
            signals=signals,
            stability_reached=True,
            traversal_complete=True,
        ),
        items_expected=True,
    )
    assert audit.completeness_status == CompletenessStatus.PASS
    assert audit.raw_items == 4
    assert audit.deduplicated_items == 3
    assert audit.duplicates_removed == 1


def test_reported_total_mismatch_must_not_pass() -> None:
    audit = build_audit(
        result(
            items=[Item(key="1", text="甲", ordinal=1)],
            signals=PageSignals(reported_total=2),
        ),
        items_expected=True,
    )
    assert audit.completeness_status == CompletenessStatus.PARTIAL


def test_dynamic_readable_page_without_stability_is_unknown() -> None:
    audit = build_audit(
        result(
            signals=PageSignals(dynamic_page=True, dynamic_reasons=["SPA shell"]),
            stability_reached=False,
            traversal_complete=False,
        )
    )
    assert audit.completeness_status == CompletenessStatus.UNKNOWN


def test_empty_spa_shell_cannot_pass_merely_because_dom_is_stable() -> None:
    audit = build_audit(
        result(
            fetch_mode="playwright",
            signals=PageSignals(dynamic_page=True, dynamic_reasons=["SPA shell"]),
            stability_reached=True,
            traversal_complete=True,
        )
    )
    assert audit.completeness_status == CompletenessStatus.UNKNOWN


def test_static_html_without_pagination_passes_http_fast_path() -> None:
    html = (FIXTURES / "static.html").read_text(encoding="utf-8")
    signals = inspect_html(html)
    audit = build_audit(result(html=html, signals=signals))
    assert signals.dynamic_page is False
    assert signals.pagination_detected is False
    assert audit.completeness_status == CompletenessStatus.PASS


def test_failed_empty_result_is_not_zero_records() -> None:
    audit = build_audit(
        result(
            ok=False,
            items=[],
            error_type="TIMEOUT",
            message="请求超时",
            stability_reached=False,
            traversal_complete=False,
        ),
        items_expected=True,
    )
    assert audit.completeness_status == CompletenessStatus.FAILED
    assert "请求超时" in audit.reason


def test_cli_accepts_public_https_url() -> None:
    url = "https://example.edu/public"
    assert validate_public_url(url) == url


def test_cli_rejects_private_and_credentialed_urls() -> None:
    for url in (
        "http://127.0.0.1/private",
        "http://192.168.1.10/private",
        "https://user:secret@example.edu/",
    ):
        try:
            validate_public_url(url)
        except ValueError:
            pass
        else:
            raise AssertionError(f"URL should have been rejected: {url}")
