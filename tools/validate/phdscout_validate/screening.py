"""DM-3 Auditable Screening / Exclusion Ledger V1.

Deterministic structural validation for the optional append-only screening
event ledger owned by ``type: regional-scan`` documents.  The validator checks
shape and invariants only; it never decides whether evidence justifies a
screening disposition.
"""

from __future__ import annotations

import datetime as dt
import re

from .links import LinkIndex
from .model import Doc, Finding, Severity

SCREENING_VERSION = 1
DISPOSITIONS = frozenset({
    "ESCALATE_TO_ADVISOR_DISCOVERY",
    "EXCLUDE_CURRENT_SCOPE",
    "UNRESOLVED",
    "ALREADY_TRACKED",
})
POSITIVE_REASONS = frozenset({
    "CURRENT_TARGET_ROLE_SIGNAL",
    "RESEARCH_SCOPE_RELEVANT",
    "EXISTING_ADVISOR_IDENTITY_CONFIRMED",
})
EXCLUSION_REASONS = frozenset({
    "NOT_CURRENT_TARGET_INSTITUTION",
    "NON_FACULTY_OR_NON_RESEARCH_ROLE",
    "NO_ELIGIBLE_DOCTORAL_ROUTE_CONFIRMED",
    "OUT_OF_SCOPE_RESEARCH",
})
UNRESOLVED_REASONS = frozenset({
    "IDENTITY_UNRESOLVED",
    "INSUFFICIENT_OFFICIAL_EVIDENCE",
    "TEMPORAL_STATUS_UNCLEAR",
})
REASON_CODES = POSITIVE_REASONS | EXCLUSION_REASONS | UNRESOLVED_REASONS
FORBIDDEN_REASONS_BY_DISPOSITION = {
    "ESCALATE_TO_ADVISOR_DISCOVERY": EXCLUSION_REASONS | UNRESOLVED_REASONS,
    "EXCLUDE_CURRENT_SCOPE": UNRESOLVED_REASONS,
    "UNRESOLVED": EXCLUSION_REASONS,
    "ALREADY_TRACKED": EXCLUSION_REASONS | UNRESOLVED_REASONS,
}

EVENT_KEYS = (
    "event_id", "screening_batch_id", "provider", "provider_author_id",
    "display_name_snapshot", "scope_unit", "source_query_manifest_sha256",
    "source_snapshot_sha256", "source_lead_manifest_sha256", "screened_at",
    "profile_version", "disposition", "reason_codes", "advisor_ref",
    "evidence_refs", "recheck_after", "supersedes_event_id", "notes",
)
HASH_KEYS = (
    "source_query_manifest_sha256", "source_snapshot_sha256",
    "source_lead_manifest_sha256",
)
FORBIDDEN_EVENT_KEYS = frozenset({
    "priority", "score", "score_total", "status", "advisor_probability",
    "research_fit_score", "recommended", "doctoral_supervisor",
})
AUTHOR_ID_RE = re.compile(r"^https://openalex\.org/A[1-9][0-9]*$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _f(doc: Doc, rule: str, message: str, *, field: str | None = None,
       details: dict | None = None) -> Finding:
    return Finding(rule, Severity.ERROR, doc.relpath, message,
                   field=field, details=details)


def _blank(value) -> bool:
    return value is None or value == "" or value == []


def _date(value) -> dt.date | None:
    raw = value.isoformat() if hasattr(value, "isoformat") else str(value or "")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        return None
    try:
        return dt.date.fromisoformat(raw)
    except ValueError:
        return None


def _events(doc: Doc) -> list[dict]:
    rows = doc.data.get("lead_screening_ledger")
    return [row for row in rows if isinstance(row, dict)] \
        if isinstance(rows, list) else []


def check_screening(doc: Doc, index: LinkIndex) -> list[Finding]:
    """Validate one Regional Scan's optional DM-3 screening block."""
    out: list[Finding] = []
    d = doc.data
    has_version = "lead_screening_contract_version" in d
    has_ledger = "lead_screening_ledger" in d
    if not has_version and not has_ledger:
        return out
    if doc.relpath.startswith("90-Templates/"):
        return out
    if d.get("type") != "regional-scan":
        return [_f(doc, "SCR001", "screening contract is only allowed on "
                   "type: regional-scan", field="lead_screening_ledger")]
    if d.get("lead_screening_contract_version") != SCREENING_VERSION:
        out.append(_f(doc, "SCR002", "lead_screening_contract_version must equal 1",
                      field="lead_screening_contract_version"))
    rows = d.get("lead_screening_ledger")
    if not isinstance(rows, list):
        out.append(_f(doc, "SCR003", "lead_screening_ledger must be a list",
                      field="lead_screening_ledger"))
        return out

    for pos, row in enumerate(rows):
        base = f"lead_screening_ledger[{pos}]"
        if not isinstance(row, dict):
            out.append(_f(doc, "SCR004", "screening event must be a mapping",
                          field=base))
            continue
        missing = [key for key in EVENT_KEYS if key not in row]
        if missing:
            out.append(_f(doc, "SCR005", "screening event missing field(s)",
                          field=base, details={"missing": missing}))

        for key in ("event_id", "screening_batch_id", "display_name_snapshot",
                    "scope_unit"):
            if not isinstance(row.get(key), str) or _blank(row.get(key)):
                out.append(_f(doc, "SCR006", f"{key} must be a nonblank string",
                              field=f"{base}.{key}"))
        if row.get("provider") != "OpenAlex":
            out.append(_f(doc, "SCR007", "provider must equal OpenAlex",
                          field=f"{base}.provider"))
        if not isinstance(row.get("provider_author_id"), str) or not \
                AUTHOR_ID_RE.fullmatch(row.get("provider_author_id", "")):
            out.append(_f(doc, "SCR008", "provider_author_id must be canonical "
                                          "https://openalex.org/A...",
                          field=f"{base}.provider_author_id"))
        for key in HASH_KEYS:
            if not isinstance(row.get(key), str) or not \
                    SHA256_RE.fullmatch(row.get(key, "")):
                out.append(_f(doc, "SCR009", f"{key} must be lowercase SHA-256",
                              field=f"{base}.{key}"))
        screened = _date(row.get("screened_at"))
        if screened is None:
            out.append(_f(doc, "SCR010", "screened_at must be ISO YYYY-MM-DD",
                          field=f"{base}.screened_at"))
        version = row.get("profile_version")
        if isinstance(version, bool) or not isinstance(version, int) or version < 1:
            out.append(_f(doc, "SCR011", "profile_version must be a positive integer",
                          field=f"{base}.profile_version"))

        disposition = row.get("disposition")
        if disposition not in DISPOSITIONS:
            out.append(_f(doc, "SCR012", f"illegal disposition: {disposition!r}",
                          field=f"{base}.disposition"))
        reasons = row.get("reason_codes")
        if not isinstance(reasons, list) or not reasons or any(
                not isinstance(reason, str) or not reason for reason in reasons):
            out.append(_f(doc, "SCR013", "reason_codes must be a non-empty list "
                                          "of nonblank strings",
                          field=f"{base}.reason_codes"))
            reasons = []
        illegal = sorted(set(reasons) - REASON_CODES)
        if illegal:
            out.append(_f(doc, "SCR014", "illegal reason code(s)",
                          field=f"{base}.reason_codes", details={"illegal": illegal}))
        reason_set = set(reasons)
        if disposition == "ESCALATE_TO_ADVISOR_DISCOVERY" and not \
                (reason_set & POSITIVE_REASONS):
            out.append(_f(doc, "SCR015", "ESCALATE requires a positive reason code",
                          field=f"{base}.reason_codes"))
        if disposition == "EXCLUDE_CURRENT_SCOPE" and not \
                (reason_set & EXCLUSION_REASONS):
            out.append(_f(doc, "SCR015", "EXCLUDE_CURRENT_SCOPE requires an "
                                          "exclusion reason code",
                          field=f"{base}.reason_codes"))
        if disposition == "UNRESOLVED" and not (reason_set & UNRESOLVED_REASONS):
            out.append(_f(doc, "SCR015", "UNRESOLVED requires an unresolved reason code",
                          field=f"{base}.reason_codes"))
        if disposition == "ALREADY_TRACKED" and \
                "EXISTING_ADVISOR_IDENTITY_CONFIRMED" not in reason_set:
            out.append(_f(doc, "SCR015", "ALREADY_TRACKED requires "
                                          "EXISTING_ADVISOR_IDENTITY_CONFIRMED",
                          field=f"{base}.reason_codes"))
        conflicting = sorted(
            reason_set & FORBIDDEN_REASONS_BY_DISPOSITION.get(disposition, frozenset())
        )
        if conflicting:
            out.append(_f(doc, "SCR028", "reason code class conflicts with disposition",
                          field=f"{base}.reason_codes",
                          details={"conflicting": conflicting,
                                   "disposition": disposition}))

        refs = row.get("evidence_refs")
        if not isinstance(refs, list) or not refs or any(_blank(ref) for ref in refs):
            out.append(_f(doc, "SCR016", "evidence_refs must be a non-empty list",
                          field=f"{base}.evidence_refs"))
        else:
            for ref in refs:
                resolved = index.resolve(str(ref), type_filter="evidence",
                                         allowed_dirs=["05-Evidence"])
                if not resolved.ok:
                    out.append(_f(doc, "SCR017", f"evidence_ref unresolvable: {ref!r}",
                                  field=f"{base}.evidence_refs"))

        advisor_ref = row.get("advisor_ref")
        if disposition == "ALREADY_TRACKED":
            resolved = index.resolve(str(advisor_ref or ""), type_filter="advisor",
                                     allowed_dirs=["03-Advisors"])
            if _blank(advisor_ref) or not resolved.ok:
                out.append(_f(doc, "SCR018", "ALREADY_TRACKED requires a resolvable "
                                              "Advisor advisor_ref",
                              field=f"{base}.advisor_ref"))
        elif not _blank(advisor_ref):
            out.append(_f(doc, "SCR018", "advisor_ref is forbidden unless disposition "
                                          "is ALREADY_TRACKED",
                          field=f"{base}.advisor_ref"))

        recheck = row.get("recheck_after")
        if not _blank(recheck):
            recheck_date = _date(recheck)
            if recheck_date is None:
                out.append(_f(doc, "SCR019", "recheck_after must be blank or ISO YYYY-MM-DD",
                              field=f"{base}.recheck_after"))
            elif screened is not None and recheck_date < screened:
                out.append(_f(doc, "SCR019", "recheck_after cannot precede screened_at",
                              field=f"{base}.recheck_after"))
        supersedes = row.get("supersedes_event_id")
        if not _blank(supersedes) and (not isinstance(supersedes, str) or
                                       supersedes == row.get("event_id")):
            out.append(_f(doc, "SCR020", "supersedes_event_id must be blank or a "
                                          "different event ID",
                          field=f"{base}.supersedes_event_id"))
        if not isinstance(row.get("notes"), str):
            out.append(_f(doc, "SCR021", "notes must be a string",
                          field=f"{base}.notes"))
        forbidden = sorted(FORBIDDEN_EVENT_KEYS & row.keys())
        if forbidden:
            out.append(_f(doc, "SCR022", "screening event contains forbidden field(s)",
                          field=base, details={"forbidden": forbidden}))
    return out


def check_screening_consistency(docs_by_relpath: dict[str, Doc],
                                *, focus_paths: set[str] | None = None) -> list[Finding]:
    """Validate global event identity, supersession and active-row invariants."""
    all_findings: list[Finding] = []
    events: list[tuple[Doc, int, dict]] = []
    for doc in docs_by_relpath.values():
        d = doc.data or {}
        if ("lead_screening_contract_version" in d or
                "lead_screening_ledger" in d) and d.get("type") != "regional-scan":
            all_findings.append(_f(doc, "SCR001", "screening contract is only allowed "
                                               "on type: regional-scan",
                                       field="lead_screening_ledger"))
        if d.get("type") == "regional-scan":
            for pos, row in enumerate(_events(doc)):
                events.append((doc, pos, row))

    by_id: dict[str, list[tuple[Doc, int, dict]]] = {}
    for item in events:
        event_id = item[2].get("event_id")
        if isinstance(event_id, str) and event_id:
            by_id.setdefault(event_id, []).append(item)
    for event_id, items in by_id.items():
        if len(items) > 1:
            for doc, pos, _row in items:
                all_findings.append(_f(doc, "SCR023", f"duplicate event_id: {event_id!r}",
                                           field=f"lead_screening_ledger[{pos}].event_id"))

    def key(row: dict) -> tuple:
        return (row.get("provider"), row.get("provider_author_id"), row.get("scope_unit"))

    successor_of: dict[str, list[str]] = {}
    for doc, pos, row in events:
        source_id = row.get("event_id")
        target_id = row.get("supersedes_event_id")
        if _blank(target_id) or not isinstance(target_id, str):
            continue
        target_items = by_id.get(target_id, [])
        if len(target_items) != 1:
            all_findings.append(_f(doc, "SCR024", f"superseded event does not resolve "
                                                   f"uniquely: {target_id!r}",
                                       field=f"lead_screening_ledger[{pos}].supersedes_event_id"))
            continue
        target = target_items[0][2]
        if key(row) != key(target):
            all_findings.append(_f(doc, "SCR025", "supersession must keep provider, "
                                                   "provider_author_id and scope_unit",
                                       field=f"lead_screening_ledger[{pos}].supersedes_event_id"))
        if isinstance(source_id, str) and source_id:
            successor_of.setdefault(target_id, []).append(source_id)

    # Detect cycles by walking each event's direct predecessor chain.
    predecessor = {
        row.get("event_id"): row.get("supersedes_event_id")
        for _doc, _pos, row in events
        if isinstance(row.get("event_id"), str) and row.get("event_id") and
        isinstance(row.get("supersedes_event_id"), str) and row.get("supersedes_event_id")
    }
    for doc, pos, row in events:
        start = row.get("event_id")
        if not isinstance(start, str) or not start:
            continue
        seen: set[str] = set()
        current = start
        while current in predecessor:
            if current in seen:
                all_findings.append(_f(doc, "SCR026", "supersession cycle detected",
                                           field=f"lead_screening_ledger[{pos}].supersedes_event_id"))
                break
            seen.add(current)
            current = predecessor[current]

    superseded_ids = set(successor_of)
    active_by_key: dict[tuple, list[tuple[Doc, int, dict]]] = {}
    for item in events:
        event_id = item[2].get("event_id")
        if isinstance(event_id, str) and event_id and event_id not in superseded_ids:
            active_by_key.setdefault(key(item[2]), []).append(item)
    for lead_key, items in active_by_key.items():
        if len(items) > 1:
            for doc, pos, _row in items:
                all_findings.append(_f(doc, "SCR027", "more than one active screening "
                                                   f"event for lead/scope {lead_key!r}",
                                           field=f"lead_screening_ledger[{pos}]"))

    if focus_paths is None:
        return all_findings
    return [finding for finding in all_findings if finding.path in focus_paths]
