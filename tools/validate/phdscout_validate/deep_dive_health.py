"""Deterministic, read-only Deep Dive artifact health report."""

from __future__ import annotations

import os
from collections import Counter

from .decision_support import (
    Context,
    advisor_has_legacy_deep_dive,
    advisor_typed_logs,
    latest_typed_log,
    split_name_display,
)
from .v12 import DD_REQUIRED_FIELDS, DD_TERMINAL_STATES


DEEP_GENERATION_MODERN = "MODERN_TYPED"
DEEP_GENERATION_LEGACY = "LEGACY_ONLY"
DEEP_GENERATION_NONE = "NO_STRUCTURED_DEEP"

ANOMALY_ORDER = (
    "COMPLETE_WITHOUT_DISCOVERABLE_DEEP",
    "COMPLETE_WITH_NONTERMINAL_TYPED_CONTRACT",
    "LATEST_TYPED_MISSING_REQUIRED_METADATA",
    "MULTIPLE_LATEST_TIE",
)

_PRIORITY_KEYS = ("P0", "P1", "P2", "P3", "PX", "PRIORITY_BLANK")
_VERIFICATION_KEYS = ("CONFIRMED", "CORRECTED", "CONFLICT", "UNRESOLVED")


def validate_health_invariants(report: dict) -> list[str]:
    """Return structural findings without imposing current census values."""
    summary = report.get("summary")
    if not isinstance(summary, dict):
        return ["SUMMARY_MISSING_OR_INVALID"]

    findings: list[str] = []

    def number(key: str) -> int | None:
        value = summary.get(key)
        if isinstance(value, bool) or not isinstance(value, int):
            findings.append(f"{key}_NOT_INTEGER")
            return None
        return value

    total = number("TOTAL_ADVISORS")
    priority_values = [number(key) for key in _PRIORITY_KEYS]
    if total is not None and all(value is not None for value in priority_values):
        if sum(priority_values) != total:
            findings.append("PRIORITY_PARTITION_MISMATCH")

    generation_keys = (
        "TYPED_DEEP_ADVISORS",
        "LEGACY_ONLY_ADVISORS",
        "NO_STRUCTURED_DEEP_ADVISORS",
    )
    generation_values = [number(key) for key in generation_keys]
    if total is not None and all(value is not None for value in generation_values):
        if sum(generation_values) != total:
            findings.append("DEEP_GENERATION_PARTITION_MISMATCH")

    p1 = number("P1")
    p1_deep = number("P1_WITH_ANY_DEEP")
    p1_without = number("P1_WITHOUT_DEEP")
    if None not in (p1, p1_deep, p1_without) and p1_deep + p1_without != p1:
        findings.append("P1_PARTITION_MISMATCH")

    typed = number("TYPED_DEEP_ADVISORS")
    with_verification = number("LATEST_TYPED_WITH_VERIFICATION")
    without_verification = number("LATEST_TYPED_WITHOUT_VERIFICATION")
    if None not in (typed, with_verification, without_verification):
        if with_verification + without_verification != typed:
            findings.append("LATEST_VERIFICATION_PARTITION_MISMATCH")

    claims_total = number("VERIFICATION_CLAIMS_TOTAL")
    claim_values = [number(f"VERIFICATION_{key}") for key in _VERIFICATION_KEYS]
    if claims_total is not None and all(value is not None for value in claim_values):
        if sum(claim_values) != claims_total:
            findings.append("VERIFICATION_STATUS_PARTITION_MISMATCH")

    complete_nonterminal = number("COMPLETE_TYPED_CONTRACT_NONTERMINAL")
    if complete_nonterminal is not None and complete_nonterminal != 0:
        findings.append("COMPLETE_TYPED_CONTRACT_NONTERMINAL")
    return findings


def _text(value) -> str:
    if value is None:
        return ""
    if hasattr(value, "isoformat"):
        return str(value.isoformat()).strip()
    return str(value).strip()


def _blank(value) -> bool:
    return value is None or value == "" or value == []


def _legacy_log_paths(ctx: Context, advisor_doc) -> list[str]:
    """Find old filename-based Deep Dive Logs without treating them as typed."""
    data = advisor_doc.data
    school = _text(data.get("school"))
    name = _text(data.get("name"))
    stem = os.path.splitext(os.path.basename(advisor_doc.relpath))[0]
    markers = tuple(
        marker for marker in (f"_{school}_{name}_", f"_{stem}_") if marker != "__"
    )
    typed_paths = {log.relpath for log in ctx.typed_logs}
    log_dir = os.path.join(ctx.repo, "08-Logs")
    if not os.path.isdir(log_dir):
        return []
    paths: list[str] = []
    from pathlib import Path
    for path in sorted(Path(log_dir).rglob("*.md")):
        filename = path.name
        if "Deep_Dive" not in filename:
            continue
        relpath = path.relative_to(ctx.repo).as_posix()
        if relpath in typed_paths:
            continue
        if any(marker in filename for marker in markers):
            paths.append(relpath)
    return paths


def _verification_claim_counts(log) -> tuple[bool, dict[str, int]]:
    from .decision_support import VERIFICATION_STATUS_ORDER

    counts = {status: 0 for status in VERIFICATION_STATUS_ORDER}
    if log is None:
        return False, {"total": 0, **counts}
    if log.data.get("verification_contract_version") != 1:
        return False, {"total": 0, **counts}
    contract = log.data.get("verification_contract")
    if not isinstance(contract, dict):
        return False, {"total": 0, **counts}
    claims = contract.get("claims")
    if not isinstance(claims, list):
        return True, {"total": 0, **counts}
    for claim in claims:
        if not isinstance(claim, dict):
            continue
        reconciliation = claim.get("reconciliation")
        status = _text(reconciliation.get("status")) if isinstance(reconciliation, dict) else ""
        if status in counts:
            counts[status] += 1
    return True, {"total": sum(counts.values()), **counts}


def _latest_tie_paths(logs: list) -> list[str]:
    if not logs:
        return []
    assessed_values = [_text(log.data.get("assessed_at")) for log in logs]
    assessed = max(assessed_values)
    if not assessed:
        return []
    tied = sorted(
        log.relpath for log in logs
        if _text(log.data.get("assessed_at")) == assessed
    )
    return tied if len(tied) > 1 else []


def _row(ctx: Context, advisor_doc) -> dict:
    logs = advisor_typed_logs(ctx, advisor_doc.relpath)
    latest = latest_typed_log(ctx, advisor_doc.relpath)
    legacy_evidence = advisor_has_legacy_deep_dive(ctx, advisor_doc.relpath)
    legacy_logs = _legacy_log_paths(ctx, advisor_doc)
    legacy_present = bool(legacy_evidence or legacy_logs)
    if latest is not None:
        generation = DEEP_GENERATION_MODERN
    elif legacy_present:
        generation = DEEP_GENERATION_LEGACY
    else:
        generation = DEEP_GENERATION_NONE

    axes = latest.data.get("axes") if latest is not None else {}
    axes = axes if isinstance(axes, dict) else {}
    active_axes = sorted(str(axis) for axis in axes)
    terminal_axes = sorted(
        str(axis) for axis, axis_row in axes.items()
        if isinstance(axis_row, dict)
        and axis_row.get("state") in DD_TERMINAL_STATES
    )
    nonterminal_axes = sorted(set(active_axes) - set(terminal_axes))
    verification_present, verification_counts = _verification_claim_counts(latest)

    anomalies: list[str] = []
    details: dict[str, object] = {}
    investigation = _text(advisor_doc.data.get("investigation_status"))
    if investigation == "COMPLETE" and generation == DEEP_GENERATION_NONE:
        anomalies.append("COMPLETE_WITHOUT_DISCOVERABLE_DEEP")
    if investigation == "COMPLETE" and latest is not None and nonterminal_axes:
        anomalies.append("COMPLETE_WITH_NONTERMINAL_TYPED_CONTRACT")
    if latest is not None:
        missing = sorted(
            key for key in DD_REQUIRED_FIELDS
            if _blank(latest.data.get(key))
        )
        if missing:
            anomalies.append("LATEST_TYPED_MISSING_REQUIRED_METADATA")
            details["LATEST_TYPED_MISSING_REQUIRED_METADATA"] = missing
    tied = _latest_tie_paths(logs)
    if tied:
        anomalies.append("MULTIPLE_LATEST_TIE")
        details["MULTIPLE_LATEST_TIE"] = tied

    return {
        "advisor": split_name_display(advisor_doc),
        "advisor_path": advisor_doc.relpath,
        "priority": _text(advisor_doc.data.get("priority")),
        "status": _text(advisor_doc.data.get("status")),
        "investigation_status": investigation,
        "deep_generation": generation,
        "latest_typed_log": latest.relpath if latest is not None else None,
        "latest_typed_assessed_at": (
            _text(latest.data.get("assessed_at")) if latest is not None else ""
        ),
        "typed_active_axes": active_axes,
        "typed_terminal_axes": terminal_axes,
        "typed_nonterminal_axes": nonterminal_axes,
        "verification_contract_present": verification_present,
        "verification_claim_counts": verification_counts,
        "legacy_deep_present": bool(legacy_evidence or legacy_logs),
        "structured_deep_present": latest is not None,
        "mechanical_anomalies": [code for code in ANOMALY_ORDER if code in anomalies],
        "anomaly_details": details,
    }


def build_health_report(
    ctx: Context,
    as_of: str,
    *,
    advisor_relpath: str | None = None,
) -> dict:
    """Build a stable report from the current parsed repository snapshot."""
    advisors = [
        advisor for advisor in ctx.advisors
        if advisor_relpath is None or advisor.relpath == advisor_relpath
    ]
    rows = [_row(ctx, advisor) for advisor in advisors]
    rows.sort(key=lambda row: row["advisor_path"])

    priority_counts = Counter(row["priority"] for row in rows)
    investigation_counts = Counter(row["investigation_status"] for row in rows)
    generation_counts = Counter(row["deep_generation"] for row in rows)
    verification_counts = Counter()
    for row in rows:
        counts = row["verification_claim_counts"]
        for status in ("CONFIRMED", "CORRECTED", "CONFLICT", "UNRESOLVED"):
            verification_counts[status] += counts[status]

    summary = {
        "TOTAL_ADVISORS": len(rows),
        "P0": priority_counts["P0"],
        "P1": priority_counts["P1"],
        "P2": priority_counts["P2"],
        "P3": priority_counts["P3"],
        "PX": priority_counts["PX"],
        "PRIORITY_BLANK": priority_counts[""],
        "INVESTIGATION_COMPLETE": investigation_counts["COMPLETE"],
        "INVESTIGATION_PARTIAL": investigation_counts["PARTIAL"],
        "INVESTIGATION_BLANK": investigation_counts[""],
        "TYPED_DEEP_ADVISORS": generation_counts[DEEP_GENERATION_MODERN],
        "TYPED_DEEP_LOGS": sum(
            len(advisor_typed_logs(ctx, advisor.relpath)) for advisor in advisors
        ),
        "LEGACY_ONLY_ADVISORS": generation_counts[DEEP_GENERATION_LEGACY],
        "NO_STRUCTURED_DEEP_ADVISORS": generation_counts[DEEP_GENERATION_NONE],
        "P1_WITH_ANY_DEEP": sum(
            row["priority"] == "P1" and row["deep_generation"] != DEEP_GENERATION_NONE
            for row in rows
        ),
        "P1_WITHOUT_DEEP": sum(
            row["priority"] == "P1" and row["deep_generation"] == DEEP_GENERATION_NONE
            for row in rows
        ),
        "COMPLETE_WITHOUT_DISCOVERABLE_DEEP": sum(
            "COMPLETE_WITHOUT_DISCOVERABLE_DEEP" in row["mechanical_anomalies"]
            for row in rows
        ),
        "COMPLETE_TYPED_CONTRACT_NONTERMINAL": sum(
            "COMPLETE_WITH_NONTERMINAL_TYPED_CONTRACT" in row["mechanical_anomalies"]
            for row in rows
        ),
        "LATEST_TYPED_WITH_VERIFICATION": sum(
            row["verification_contract_present"] for row in rows
        ),
        "LATEST_TYPED_WITHOUT_VERIFICATION": sum(
            row["deep_generation"] == DEEP_GENERATION_MODERN
            and not row["verification_contract_present"]
            for row in rows
        ),
        "VERIFICATION_CLAIMS_TOTAL": sum(verification_counts.values()),
        "VERIFICATION_CONFIRMED": verification_counts["CONFIRMED"],
        "VERIFICATION_CORRECTED": verification_counts["CORRECTED"],
        "VERIFICATION_CONFLICT": verification_counts["CONFLICT"],
        "VERIFICATION_UNRESOLVED": verification_counts["UNRESOLVED"],
    }
    return {"as_of": as_of, "summary": summary, "advisors": rows}
