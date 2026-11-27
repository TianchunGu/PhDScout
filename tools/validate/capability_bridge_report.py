#!/usr/bin/env python3
"""DM-5 Capability Bridge report (read-only/offline/deterministic).

The report renders and checks an already-persisted Advisor capability bridge.
It never generates a bridge from prose, keywords, embeddings, or an LLM, and
never changes scores, priority, status, or admission strategy.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys

from phdscout_validate.capability_bridge import (
    build_bridge_report,
    load_bridge_context,
    resolve_advisor,
)


def _parse_iso(raw: str) -> datetime.date | None:
    try:
        value = datetime.date.fromisoformat(raw)
    except (TypeError, ValueError):
        return None
    return value if value.isoformat() == raw else None


def _render(report: dict) -> str:
    lines: list[str] = [
        "Capability Bridge Report",
        f"Advisor: {report['advisor']}",
        f"As-of: {report['as_of']}",
        "Mode: READ ONLY / OFFLINE / DETERMINISTIC",
        "",
        f"Status: {report['status']}",
        f"Capability Inventory Version: "
        f"{report.get('capability_inventory_version') or '-'}",
    ]
    if report["status"] == "NO_CAPABILITY_BRIDGE":
        lines.extend(["", "NO_CAPABILITY_BRIDGE"])
    else:
        lines.extend([
            f"Bridge Inventory Version: "
            f"{report.get('bridge_capability_inventory_version') or '-'}",
            f"Bridge Assessed At: {report.get('bridge_assessed_at') or '-'}",
            "",
            "Requirements",
            "------------",
        ])
        for row in report["requirements"]:
            lines.extend([
                f"[{row['role']}] {row['requirement_id']} — {row['label']}",
                f"  Transfer Class: {row['transfer_class'] or '-'}",
                "  Applicant Capabilities: "
                + (", ".join(row["applicant_capability_ids"]) or "(none)"),
                "  Advisor Evidence: "
                + (", ".join(row["advisor_evidence_refs"]) or "(none)"),
                f"  Rationale: {row['rationale'] or '-'}",
            ])
            if row["currentness_flags"]:
                lines.append(
                    "  Currentness: " + ", ".join(row["currentness_flags"]))
        counts = report["counts"]
        lines.extend([
            "",
            "Summary",
            "-------",
            f"CORE / SECONDARY: {counts['core']} / {counts['secondary']}",
            f"DIRECT: {counts['direct']}",
            f"TRANSFERABLE: {counts['transferable']}",
            f"NEW_LEARNING: {counts['new_learning']}",
            f"UNRESOLVED: {counts['unresolved']}",
            f"Pivot Cost Class: {report['pivot_cost_class']}",
            f"Derived Pivot Cost Class: {report['derived_pivot_cost_class']}",
            f"Pivot Matches Derived: "
            f"{'YES' if report['pivot_matches_derived'] else 'NO'}",
            "Unresolved Core Requirements: "
            + (", ".join(report["unresolved_core_requirements"]) or "(none)"),
            "Staleness Flags: "
            + (", ".join(report["staleness_flags"]) or "NONE"),
        ])
    lines.extend(["", *report["guardrails"]])
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".", help="PhDScout repo root")
    parser.add_argument("--advisor", help="学校-导师 display name or file stem")
    parser.add_argument("--all", action="store_true", help="report all Advisors")
    parser.add_argument("--as-of", required=True, help="ISO YYYY-MM-DD")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    args = parser.parse_args(argv)

    if bool(args.advisor) == bool(args.all):
        print("error: provide exactly one of --advisor <name> or --all",
              file=sys.stderr)
        return 2
    as_of = _parse_iso(args.as_of)
    if as_of is None:
        print(f"error: --as-of must be ISO YYYY-MM-DD, got {args.as_of!r}",
              file=sys.stderr)
        return 2
    repo = os.path.abspath(args.repo)
    if not os.path.isdir(os.path.join(repo, "03-Advisors")):
        print(f"error: {repo} does not look like a PhDScout repository root",
              file=sys.stderr)
        return 2

    try:
        ctx = load_bridge_context(repo)
        if args.advisor:
            advisor = resolve_advisor(ctx, args.advisor)
            if advisor is None:
                print(f"error: advisor not found: {args.advisor!r}",
                      file=sys.stderr)
                return 1
            reports = [build_bridge_report(ctx, advisor, as_of)]
        else:
            reports = [build_bridge_report(ctx, advisor, as_of)
                       for advisor in ctx.advisors]
    except Exception as exc:
        print(f"error: capability bridge report crashed: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        payload = reports[0] if args.advisor else reports
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        for pos, report in enumerate(reports):
            if pos:
                print("")
            sys.stdout.write(_render(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
