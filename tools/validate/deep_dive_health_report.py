#!/usr/bin/env python3
"""Deep Dive artifact/contract health report (read-only, offline, deterministic).

This report describes mechanical repository state only. It does not choose a
next Deep Dive, rank Advisors, score research value, infer eligibility, or
mutate any canonical artifact.

Usage:
  uv run --frozen python deep_dive_health_report.py --repo ../.. --as-of 2026-09-13
  uv run --frozen python deep_dive_health_report.py --repo ../.. --as-of 2026-09-13 --format json
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys

from phdscout_validate.decision_support import load_context, split_name_display
from phdscout_validate.deep_dive_health import build_health_report


def _resolve_advisor(ctx, raw: str):
    candidates = []
    for advisor in ctx.advisors:
        stem = os.path.splitext(os.path.basename(advisor.relpath))[0]
        if raw in {split_name_display(advisor), advisor.relpath, stem}:
            candidates.append(advisor)
    if len(candidates) == 1:
        return candidates[0]
    return None


def _render_text(report: dict) -> str:
    summary = report["summary"]
    lines = [
        "Deep Dive Health Report",
        "=======================",
        f"AS_OF: {report['as_of']}",
        "READ_ONLY: YES",
        "OFFLINE: YES",
        "DETERMINISTIC: YES",
        "",
        "Summary",
        "-------",
    ]
    for key, value in summary.items():
        lines.append(f"{key}: {value}")
    lines += ["", "Advisors", "--------"]
    for row in report["advisors"]:
        lines += [
            f"{row['advisor']} [{row['advisor_path']}]",
            f"  priority/status/investigation: {row['priority']} / {row['status']} / {row['investigation_status'] or '(blank)'}",
            f"  deep_generation: {row['deep_generation']}",
            f"  latest_typed_log: {row['latest_typed_log'] or '-'}",
            f"  latest_typed_assessed_at: {row['latest_typed_assessed_at'] or '-'}",
            f"  typed_active_axes: {', '.join(row['typed_active_axes']) or '-'}",
            f"  typed_terminal_axes: {', '.join(row['typed_terminal_axes']) or '-'}",
            f"  typed_nonterminal_axes: {', '.join(row['typed_nonterminal_axes']) or '-'}",
            f"  verification_contract_present: {str(row['verification_contract_present']).lower()}",
            f"  verification_claim_counts: {json.dumps(row['verification_claim_counts'], ensure_ascii=False, sort_keys=True)}",
            f"  legacy_deep_present: {str(row['legacy_deep_present']).lower()}",
            f"  structured_deep_present: {str(row['structured_deep_present']).lower()}",
            f"  mechanical_anomalies: {', '.join(row['mechanical_anomalies']) or '-'}",
        ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".")
    parser.add_argument("--as-of", required=True, dest="as_of")
    parser.add_argument("--advisor")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)

    try:
        as_of = datetime.date.fromisoformat(args.as_of)
    except ValueError:
        print("invalid --as-of; expected YYYY-MM-DD", file=sys.stderr)
        return 2

    try:
        ctx = load_context(args.repo)
        advisor_relpath = None
        if args.advisor:
            advisor = _resolve_advisor(ctx, args.advisor)
            if advisor is None:
                print(f"advisor not found or ambiguous: {args.advisor}", file=sys.stderr)
                return 1
            advisor_relpath = advisor.relpath
        report = build_health_report(
            ctx, as_of.isoformat(), advisor_relpath=advisor_relpath
        )
    except (OSError, ValueError, TypeError) as exc:
        print(f"health report failed: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(_render_text(report), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
