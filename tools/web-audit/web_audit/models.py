from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any


class CompletenessStatus(StrEnum):
    PASS = "PASS"
    PARTIAL = "PARTIAL"
    UNKNOWN = "UNKNOWN"
    FAILED = "FAILED"


@dataclass(frozen=True)
class Item:
    key: str
    text: str
    ordinal: int | None = None
    url: str | None = None
    data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PageSignals:
    dynamic_page: bool = False
    dynamic_reasons: list[str] = field(default_factory=list)
    pagination_detected: bool = False
    pagination_type: str | None = None
    next_available: bool = False
    reported_total: int | None = None
    api_pagination_candidates: list[str] = field(default_factory=list)


@dataclass
class FetchResult:
    url: str
    final_url: str
    fetch_mode: str
    ok: bool
    status_code: int | None = None
    content_type: str | None = None
    title: str | None = None
    html: str = ""
    markdown: str = ""
    links: list[dict[str, str]] = field(default_factory=list)
    items: list[Item] = field(default_factory=list)
    pages_visited: int = 0
    elapsed_seconds: float = 0.0
    signals: PageSignals = field(default_factory=PageSignals)
    stability_reached: bool = False
    traversal_complete: bool = False
    resource_type: str = "html"
    metadata: dict[str, Any] = field(default_factory=dict)
    error_type: str | None = None
    message: str | None = None


@dataclass
class AuditReport:
    url: str
    final_url: str
    fetch_mode: str
    resource_type: str
    http_status: int | None
    dynamic_page: bool
    dynamic_reasons: list[str]
    pagination_detected: bool
    pagination_type: str | None
    pages_visited: int
    raw_items: int
    deduplicated_items: int
    duplicates_removed: int
    reported_total: int | None
    first_item: str | None
    last_item: str | None
    stability_reached: bool
    completeness_status: CompletenessStatus
    reason: str
    elapsed_seconds: float
    title: str | None = None
    api_pagination_candidates: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    error_type: str | None = None
    message: str | None = None
    items: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["completeness_status"] = self.completeness_status.value
        return value
