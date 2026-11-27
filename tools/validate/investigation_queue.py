#!/usr/bin/env python3
"""DM-1 — Investigation Queue V1 (read-only decision support).

PhDScout Discovery & Matching Optimization Track, DM-1. Derived decision support:
it makes the CURRENT decision state inspectable under the rules the repository
already agreed on. It never creates a new truth system:

  - no advisor-level numeric investigation score
  - no admission probability / ranking model
  - no automatic promotion of P2 when the P0/P1 backlog is empty
  - no modification of Advisor / Evidence / Coverage / Comparison state
  - blank score dimensions stay UNKNOWN (never 0, never 3)
  - a legacy Deep Dive is not upgraded to a typed contract

Queue sections (canonical DM-1 semantics):

  A. MANDATORY HIGH-PRIORITY BACKLOG
     priority in {P0,P1} AND investigation_status != COMPLETE AND status != 排除
  B. MATERIAL REASSESSMENT / TRIGGER WATCH
     P0/P1 COMPLETE advisors carrying at least one material-trigger reason
     (rows are REASSESSMENT_CANDIDATE; never auto Deep Dive)
  C. SELECTIVE P2 POOL
     P2 incomplete advisors (DISPLAY ORDER ONLY — not authorization)
  D. COVERAGE / DISCOVERY RESIDUALS
     read-only surface of Phase 5 regional coverage audits

READ ONLY / OFFLINE / NO NETWORK / NO FILE WRITES / DETERMINISTIC.
CI MUST pass an explicit `--as-of YYYY-MM-DD` (the tool never reads the clock).

Usage:
  cd tools/validate
  uv run --frozen python investigation_queue.py --repo ../.. --as-of 2026-09-03
  uv run --frozen python investigation_queue.py --repo ../.. --as-of 2026-09-03 --format json

Exit codes:
  0 = success
  2 = usage / IO failure
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys

from phdscout_validate.decision_support import (
    build_queue,
    load_context,
    parse_iso,
)

_RULE = "=" * 72


def _append_row(lines: list[str], row: dict, index: int) -> None:
    lines.append(f"{index}. {row['advisor']}")
    lines.append(f"   path: {row['advisor_path']}")
    lines.append(f"   school: {row['school']}")
    lines.append(f"   priority: {row['priority']}")
    lines.append(f"   status: {row['status']}")
    lines.append(f"   investigation: {row['investigation_status'] or '-'}")
    score = row["score_total"] or "-"
    conf = row["score_confidence"] or "-"
    lines.append(f"   score: {score}")
    lines.append(f"   confidence: {conf}")
    lines.append(f"   last_checked: {row['last_checked'] or '-'}")
    lines.append(f"   next_action_date: {row['next_action_date'] or '-'}")
    lines.append("")
    lines.append(f"   queue_class: {row['queue_class']}")
    lines.append("   reasons:")
    for code in row["reason_codes"]:
        lines.append(f"   - {code}")
    lines.append(f"   summary: {row['reason_summary']}")


def _render_text(queue: dict) -> str:
    lines: list[str] = []
    write = lines.append
    write("PhDScout Investigation Queue")
    write(f"as-of: {queue['as_of']}")
    write("mode: READ ONLY / OFFLINE / DETERMINISTIC")

    sections = queue["sections"]
    a = sections["A_MANDATORY"]
    write("")
    write(_RULE)
    write("A. MANDATORY HIGH-PRIORITY BACKLOG")
    write(_RULE)
    write(f"count: {a['count']}")
    if not a["rows"]:
        write("")
        write("NO MANDATORY P0/P1 DEEP-DIVE BACKLOG")
        write("")
        write("P2 remains SELECTIVE")
        write("Next strategic choice:")
        write("- Coverage/Discovery expansion")
        write("- or explicit P2 selection (user authorized)")
    else:
        for pos, row in enumerate(a["rows"], start=1):
            _append_row(lines, row, pos)

    b = sections["B_REASSESSMENT"]
    write("")
    write(_RULE)
    write("B. MATERIAL REASSESSMENT / TRIGGER WATCH")
    write(_RULE)
    write("REASSESSMENT_CANDIDATE — no automatic Deep Dive is started")
    write(f"count: {b['count']}")
    if b["rows"]:
        for pos, row in enumerate(b["rows"], start=1):
            _append_row(lines, row, pos)
    else:
        write("(none)")

    c = sections["C_SELECTIVE_P2"]
    write("")
    write(_RULE)
    write("C. SELECTIVE P2 POOL")
    write(_RULE)
    write("DISPLAY ORDER ONLY")
    write("NO AUTOMATIC PROMOTION — NOT A MANDATORY QUEUE")
    write(f"count: {c['count']}")
    if c["rows"]:
        for pos, row in enumerate(c["rows"], start=1):
            _append_row(lines, row, pos)
    else:
        write("(none)")

    d = sections["D_COVERAGE_RESIDUALS"]
    write("")
    write(_RULE)
    write("D. COVERAGE / DISCOVERY RESIDUALS")
    write(_RULE)
    write("read-only surface of Phase 5 regional coverage audits")
    write(f"residual count: {d['count']}")
    for scan in d["scans"]:
        write("")
        write(f"[{scan['name']}]  {scan['path']}")
        write(f"   discovery_status: {scan['discovery_status'] or '-'}")
        write(f"   universe_kind: {scan['universe_kind'] or '-'}")
        write(f"   assessed_at: {scan['assessed_at'] or '-'}")
        write(f"   in-scope residual units: {len(scan['unit_residuals'])}")
        for u in scan["unit_residuals"]:
            write(f"     - {u['unit_name']}  {u['state']}"
                  f"  {u['note'] or ''}".rstrip())
        write(f"   explicit residual entries: {len(scan['explicit_residuals'])}")
        for u in scan["explicit_residuals"]:
            write(f"     - {u['unit_name']}  {u['gap']}"
                  f"  {u['next_action'] or ''}".rstrip())
        if not scan["unit_residuals"] and not scan["explicit_residuals"]:
            write("     (no active residual)")
    if not d["scans"]:
        write("(no Phase 5 coverage audits found)")

    write("")
    write(_RULE)
    write("No Advisor / Evidence / Coverage state was modified (READ ONLY).")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".", help="PhDScout repo root")
    parser.add_argument("--as-of", required=True,
                        help="queue date anchor, ISO YYYY-MM-DD")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (stdout only)")
    args = parser.parse_args(argv)

    as_of = parse_iso(args.as_of)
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
        ctx = load_context(repo)
        queue = build_queue(ctx, as_of)
    except Exception as exc:  # operational failure -> exit 2
        print(f"error: investigation queue crashed: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        print(json.dumps(queue, ensure_ascii=False, indent=2))
    else:
        sys.stdout.write(_render_text(queue))
    return 0


if __name__ == "__main__":
    sys.exit(main())
