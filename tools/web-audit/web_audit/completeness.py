from __future__ import annotations

import re
from collections.abc import Iterable

from bs4 import BeautifulSoup

from .models import (
    AuditReport,
    CompletenessStatus,
    FetchResult,
    Item,
    PageSignals,
)


NEXT_TEXT = re.compile(r"^(?:下一页|下页|next|next\s*page|›|»|>)$", re.IGNORECASE)
LOAD_MORE_TEXT = re.compile(r"(?:加载更多|显示更多|load\s*more|show\s*more)", re.IGNORECASE)
TOTAL_PATTERNS = (
    re.compile(r"共\s*(\d{1,9})\s*(?:条|项|人|位|个|名)"),
    re.compile(r"(?:total|共计)\s*[:：]?\s*(\d{1,9})", re.IGNORECASE),
)
API_PAGE_KEYS = re.compile(
    r"(?:[?&]|\b)(?:page|pageNum|pageNo|current|offset|limit|size)=",
    re.IGNORECASE,
)


def deduplicate_items(items: Iterable[Item]) -> list[Item]:
    seen: set[str] = set()
    unique: list[Item] = []
    for item in items:
        normalized = item.key.strip() or item.text.strip()
        if normalized in seen:
            continue
        seen.add(normalized)
        unique.append(item)
    return unique


def _is_disabled(node) -> bool:
    classes = " ".join(node.get("class", []))
    return bool(
        node.has_attr("disabled")
        or str(node.get("aria-disabled", "")).lower() == "true"
        or re.search(r"\b(?:disabled|inactive)\b", classes, re.IGNORECASE)
    )


def inspect_html(html: str) -> PageSignals:
    soup = BeautifulSoup(html or "", "lxml")
    text = " ".join(soup.stripped_strings)
    lowered_html = (html or "").lower()
    reasons: list[str] = []

    if len(text) < 200:
        reasons.append("HTML 可见文本过少")

    for selector in ("#app", "#root", "#__next"):
        node = soup.select_one(selector)
        if node is not None and len(" ".join(node.stripped_strings)) < 40:
            reasons.append(f"检测到空或近空 SPA shell: {selector}")
            break

    load_more = any(LOAD_MORE_TEXT.search(" ".join(node.stripped_strings)) for node in soup.select("a, button, [role=button]"))
    infinite = bool(
        re.search(r"infinite[-_ ]?(?:scroll|loader)|intersectionobserver", lowered_html)
    )
    next_nodes = [
        node
        for node in soup.select("a, button, [role=button]")
        if NEXT_TEXT.match(" ".join(node.stripped_strings).strip())
    ]
    next_available = any(not _is_disabled(node) for node in next_nodes)
    pagination_container = soup.select_one(
        "nav[aria-label*=pagination i], .pagination, .pager, .page-list, [class*=pagination], [data-page]"
    )
    page_numbers = False
    if pagination_container:
        numeric_labels = {
            value
            for node in pagination_container.select("a, button, [data-page]")
            if (value := " ".join(node.stripped_strings).strip()).isdigit()
        }
        page_numbers = len(numeric_labels) >= 2 or pagination_container.has_attr("data-page")

    pagination_type: str | None = None
    if load_more:
        pagination_type = "load_more"
    elif infinite:
        pagination_type = "infinite_scroll"
    elif page_numbers:
        pagination_type = "page_numbers"
    elif next_nodes:
        pagination_type = "next_button"

    if load_more:
        reasons.append("检测到 Load More 控件")
    if infinite:
        reasons.append("检测到无限滚动信号")

    reported_total = None
    for pattern in TOTAL_PATTERNS:
        match = pattern.search(text)
        if match:
            reported_total = int(match.group(1))
            break

    script_dynamic = bool(re.search(r"\b(?:fetch|xmlhttprequest|axios)\s*\(", lowered_html))
    if script_dynamic and len(text) < 1_000:
        reasons.append("低文本页面包含 XHR/fetch 脚本信号")

    return PageSignals(
        dynamic_page=bool(reasons),
        dynamic_reasons=reasons,
        pagination_detected=pagination_type is not None,
        pagination_type=pagination_type,
        next_available=next_available or load_more,
        reported_total=reported_total,
    )


def find_api_pagination_candidates(urls: Iterable[str]) -> list[str]:
    return sorted({url for url in urls if API_PAGE_KEYS.search(url)})


def _ordinals_are_contiguous(items: list[Item]) -> bool:
    ordinals = sorted(item.ordinal for item in items if item.ordinal is not None)
    return not ordinals or ordinals == list(range(ordinals[0], ordinals[-1] + 1))


def build_audit(result: FetchResult, *, items_expected: bool = False) -> AuditReport:
    unique = deduplicate_items(result.items)
    raw_count = len(result.items)
    unique_count = len(unique)
    status: CompletenessStatus
    reason: str

    if not result.ok:
        status = CompletenessStatus.FAILED
        reason = result.message or "抓取失败，不能将空结果解释为零条记录"
    elif result.resource_type == "pdf":
        status = CompletenessStatus.PASS
        reason = "已确认 PDF 资源及其元数据；内容解析交由 PDF 工作流"
    elif items_expected and raw_count == 0:
        status = CompletenessStatus.FAILED
        reason = "页面应包含结构化列表但提取结果为空"
    elif result.signals.reported_total is not None and unique_count != result.signals.reported_total:
        if unique_count < result.signals.reported_total:
            status = CompletenessStatus.PARTIAL
            reason = (
                f"页面声明 {result.signals.reported_total} 条，但仅取得 {unique_count} 条"
            )
        else:
            status = CompletenessStatus.UNKNOWN
            reason = (
                f"去重数量 {unique_count} 与页面声明 {result.signals.reported_total} 不一致"
            )
    elif (
        items_expected
        and result.metadata.get("global_ordinals")
        and not _ordinals_are_contiguous(unique)
    ):
        status = CompletenessStatus.UNKNOWN
        reason = "列表序号不连续，无法证明中间没有遗漏"
    elif result.signals.pagination_detected and not result.traversal_complete:
        status = (
            CompletenessStatus.PARTIAL
            if result.signals.next_available
            else CompletenessStatus.UNKNOWN
        )
        reason = "检测到分页或动态加载，但尚未证明已经到达末尾"
    elif result.signals.dynamic_page and not result.stability_reached:
        status = CompletenessStatus.UNKNOWN
        reason = "网页可读，但动态内容尚未达到稳定状态"
    elif result.signals.pagination_detected and result.traversal_complete and result.stability_reached:
        status = CompletenessStatus.PASS
        reason = "已遍历分页/加载控件并在末尾达到稳定状态"
    elif not result.signals.pagination_detected and (
        (result.fetch_mode == "http" and not result.signals.dynamic_page)
        or (result.stability_reached and not result.signals.dynamic_page)
    ):
        status = CompletenessStatus.PASS
        reason = "完整响应中未检测到分页或动态截断信号"
    else:
        status = CompletenessStatus.UNKNOWN
        reason = "网页抓取成功，但现有证据不足以证明完整性"

    return AuditReport(
        url=result.url,
        final_url=result.final_url,
        fetch_mode=result.fetch_mode,
        resource_type=result.resource_type,
        http_status=result.status_code,
        dynamic_page=result.signals.dynamic_page,
        dynamic_reasons=result.signals.dynamic_reasons,
        pagination_detected=result.signals.pagination_detected,
        pagination_type=result.signals.pagination_type,
        pages_visited=result.pages_visited,
        raw_items=raw_count,
        deduplicated_items=unique_count,
        duplicates_removed=raw_count - unique_count,
        reported_total=result.signals.reported_total,
        first_item=unique[0].text if unique else None,
        last_item=unique[-1].text if unique else None,
        stability_reached=result.stability_reached,
        completeness_status=status,
        reason=reason,
        elapsed_seconds=round(result.elapsed_seconds, 3),
        title=result.title,
        api_pagination_candidates=result.signals.api_pagination_candidates,
        metadata=result.metadata,
        error_type=result.error_type,
        message=result.message,
        items=[item.to_dict() for item in unique],
    )
