"""Shared read-only state resolution for DM-3 screening events.

This module only resolves persisted ledger state.  It does not validate the
ledger and it never changes repository files.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from .frontmatter import load_all_markdown


ENTITY_SUBDIRS = (
    "00-Home", "01-Profile", "02-Schools", "03-Advisors",
    "04-Research-Areas", "05-Evidence", "06-Comparisons",
    "07-Decisions", "08-Logs", "09-Contacts", "90-Templates", "99-System",
)


def iso_value(value) -> str:
    """Return a stable string for YAML dates and scalar values."""
    return value.isoformat() if hasattr(value, "isoformat") else str(value or "").strip()


def screening_key(row: dict) -> tuple[object, object, object]:
    """Return the canonical screening identity tuple."""
    return row.get("provider"), row.get("provider_author_id"), row.get("scope_unit")


@dataclass(frozen=True)
class ScreeningState:
    """Resolved subset plus its active and superseded rows."""

    selected: tuple[dict, ...]
    active: tuple[dict, ...]
    superseded: tuple[dict, ...]


def load_screening_events(repo: str) -> tuple[list[dict], int | None]:
    """Load screening events and the current Profile version from a repo."""
    docs = load_all_markdown(os.path.abspath(repo), ENTITY_SUBDIRS)
    events: list[dict] = []
    profile_version = None
    for doc in docs:
        version = doc.data.get("profile_version")
        if doc.data.get("type") == "profile" and isinstance(version, int):
            profile_version = version
        if doc.data.get("type") != "regional-scan" or doc.relpath.startswith("90-Templates/"):
            continue
        rows = doc.data.get("lead_screening_ledger")
        if not isinstance(rows, list):
            continue
        for row in rows:
            if isinstance(row, dict):
                item = dict(row)
                item["screened_at"] = iso_value(item.get("screened_at"))
                item["recheck_after"] = iso_value(item.get("recheck_after"))
                item["regional_scan_path"] = doc.relpath
                events.append(item)
    events.sort(key=lambda row: (str(row.get("event_id") or ""),
                                 row["regional_scan_path"]))
    return events, profile_version


def resolve_screening_state(events: list[dict], *, batch_id: str | None = None,
                            scope_unit: str | None = None) -> ScreeningState:
    """Resolve active rows after global supersession, then filter the view."""
    superseded_ids = {
        row.get("supersedes_event_id") for row in events
        if row.get("supersedes_event_id")
    }
    selected = tuple(
        row for row in events
        if (batch_id is None or row.get("screening_batch_id") == batch_id)
        and (scope_unit is None or row.get("scope_unit") == scope_unit)
    )
    active = tuple(row for row in selected if row.get("event_id") not in superseded_ids)
    superseded = tuple(row for row in selected if row.get("event_id") in superseded_ids)
    return ScreeningState(selected=selected, active=active, superseded=superseded)
