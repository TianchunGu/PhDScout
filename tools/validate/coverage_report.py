#!/usr/bin/env python3
"""Coverage + Discovery V1 — read-only coverage report.

Governance V1.3 Phase 5 read-model: prints, for every Phase 5 regional scan
(document that declares `coverage_audit_version`), the coverage audit summary:

  name / province / city / scope / discovery_mode / discovery_status /
  universe_kind / units total + per-state counts / formal Advisor refs count /
  residual count / stop_reason

Runtime-derived coverage fraction is ONLY emitted for DECLARED_SET universes,
labelled DECLARED_SCOPE_COVERAGE (OUT_OF_SCOPE units excluded from the
denominator). OPEN_WORLD scans always report N/A — no fake denominator.

READ ONLY / OFFLINE / NO NETWORK / NO FILE WRITES. Reuses the validator
parsers and model; prints to stdout. Exit code 0 on success, 2 on usage/IO
failure (mirrors validate.py conventions). Returns 1 only if an internal
inconsistency is detected while aggregating (should not happen on a repo the
full validator has passed).

Usage:
    uv run --frozen python coverage_report.py --repo ../..
"""

from __future__ import annotations

import argparse
import os
import sys

from phdscout_validate.coverage import (
    COVERAGE_STATES,
    EVIDENCE_REQUIRED_STATES,
)
from phdscout_validate.frontmatter import load_all_markdown

ENTITY_SUBDIRS = [
    "00-Home", "01-Profile", "02-Schools", "03-Advisors",
    "04-Research-Areas", "05-Evidence", "06-Comparisons",
    "07-Decisions", "08-Logs", "09-Contacts", "90-Templates", "99-System",
]

# Deterministic state order for the printed table.
_STATE_ORDER = ["COVERED", "PARTIAL", "BLOCKED", "STALE", "NOT_STARTED",
                "OUT_OF_SCOPE"]


def _collect_scans(repo: str) -> list:
    docs = load_all_markdown(os.path.abspath(repo), ENTITY_SUBDIRS)
    out = []
    for doc in docs:
        if doc.data.get("type") != "regional-scan":
            continue
        if doc.relpath.startswith("90-Templates/"):
            continue
        if "coverage_audit_version" not in doc.data or \
                "coverage_audit" not in doc.data:
            continue
        out.append(doc)
    out.sort(key=lambda d: d.relpath)
    return out


def _count_states(units: list) -> dict:
    counts = {state: 0 for state in _STATE_ORDER}
    for row in units:
        if not isinstance(row, dict):
            continue
        state = row.get("coverage_state")
        if state in counts:
            counts[state] += 1
    return counts


def _advisor_ref_count(units: list) -> int:
    total = 0
    for row in units:
        refs = row.get("advisor_refs")
        if isinstance(refs, list):
            total += sum(1 for r in refs if r not in (None, ""))
    return total


def _declared_coverage(units: list) -> str | None:
    """DECLARED_SCOPE_COVERAGE fraction (COVERED / in-scope declared units).

    OUT_OF_SCOPE rows are excluded from the denominator. Returns None when
    there are no in-scope units (never divide by zero).
    """
    counts = _count_states(units)
    in_scope = sum(counts[s] for s in _STATE_ORDER if s != "OUT_OF_SCOPE")
    if in_scope == 0:
        return None
    return f"{counts['COVERED']}/{in_scope} ({counts['COVERED'] / in_scope:.0%})"


def _render(doc) -> str:
    d = doc.data
    audit = d.get("coverage_audit") or {}
    units = audit.get("units") or []
    counts = _count_states(units)
    kind = audit.get("universe_kind")
    residuals = audit.get("residuals") or []
    lines = [
        f"[{d.get('name') or doc.relpath}]",
        f"  path: {doc.relpath}",
        f"  province/city: {d.get('province') or ''} / {d.get('city') or ''}",
        f"  scope: {d.get('scope') or ''}",
        f"  discovery_mode: {d.get('discovery_mode') or ''}",
        f"  discovery_status: {d.get('discovery_status') or ''}",
        f"  universe_kind: {kind}",
        f"  coverage assessed_at: {audit.get('assessed_at') or ''}",
        f"  universe_description: {audit.get('universe_description') or ''}",
    ]
    lines.append(f"  units total: {len(units)}")
    for state in _STATE_ORDER:
        lines.append(f"    {state}: {counts[state]}")
    lines.append(f"  formal Advisor refs count: {_advisor_ref_count(units)}")
    lines.append(f"  residual count: {len(residuals)}")
    lines.append(f"  stop_reason: {audit.get('stop_reason') or ''}")
    if kind == "DECLARED_SET":
        frac = _declared_coverage(units)
        label = frac if frac is not None else "0/0 (no in-scope declared units)"
        lines.append(f"  DECLARED_SCOPE_COVERAGE: {label}")
    else:
        lines.append("  OPEN_WORLD coverage fraction: N/A")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".", help="repository root")
    args = parser.parse_args(argv)

    repo = os.path.abspath(args.repo)
    if not os.path.isdir(repo):
        print(f"error: not a directory: {repo}", file=sys.stderr)
        return 2

    scans = _collect_scans(repo)
    if not scans:
        print("No Phase 5 regional scans with a coverage audit contract found.")
        return 0

    for doc in scans:
        print(_render(doc))
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
