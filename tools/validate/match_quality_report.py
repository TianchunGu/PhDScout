#!/usr/bin/env python3
"""DM-1 — Match Quality Report V1 (read-only decision support).

PhDScout Discovery & Matching Optimization Track, DM-1. Reports the
quality / completeness / currentness of the EXISTING match judgment for one
(or more) Advisors. It is NOT a new score:

  - no "Quality Score / Confidence %" is ever produced
  - scores already on the Advisor are displayed, never recomputed
  - unknown dimensions stay UNKNOWN (never 0 / 3)
  - no Verification Contract is never interpreted as "all claims verified"
  - a blank blocker/veto status is NOT CLEAR
  - a legacy Deep Dive is never presented as a typed contract
  - capability-bridge / pivot-cost judgement (DM-5) is out of scope

Sections: canonical snapshot / profile binding / score coverage /
deep dive coverage / verification coverage / typed ledgers / risk /
currentness / decision-relevant gaps / quality flags.

READ ONLY / OFFLINE / NO NETWORK / NO FILE WRITES / DETERMINISTIC.
CI MUST pass an explicit `--as-of YYYY-MM-DD`.

Usage:
  cd tools/validate
  uv run --frozen python match_quality_report.py \
      --repo ../.. --advisor "示范大学-林知行" --as-of 2026-09-03
  uv run --frozen python match_quality_report.py \
      --repo ../.. --all --as-of 2026-09-03 --format json

Exit codes:
  0 = success
  1 = advisor not found / not an advisor
  2 = usage / IO failure
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from phdscout_validate.decision_support import (
    PROFILE_BINDING_UNRECORDED,
    build_quality_report,
    load_context,
    parse_iso,
    split_name_display,
)

_RULE = "-" * 70


def _quote(value: str) -> str:
    return value if value else "(blank)"


def _render_report(report: dict) -> str:
    lines: list[str] = []
    write = lines.append
    write("Match Quality Report")
    write(f"Advisor: {report['advisor']}")
    write(f"As-of: {report['as_of']}")
    write("")

    c = report["canonical"]
    write("Canonical Snapshot")
    write(_RULE)
    write(f"  advisor:            {report['advisor']}")
    write(f"  school:             {c['school']}")
    write(f"  college:            {c['college'] or '-'}")
    write(f"  priority:           {c['priority'] or '-'}")
    write(f"  status:             {c['status'] or '-'}")
    write(f"  investigation:      {c['investigation_status'] or '-'}")
    write(f"  score:              {c['score_total'] or '-'}")
    write(f"  confidence:         {c['score_confidence'] or '-'}")
    write(f"  last_checked:       {c['last_checked'] or '-'}")
    write(f"  next_action:        {_quote(c['next_action'])}")
    write(f"  next_action_date:   {c['next_action_date'] or '-'}")
    write("")

    pb = report["profile_binding"]
    write("Profile Binding")
    write(_RULE)
    write(f"  current profile_version: {pb['current_profile_version'] or '-'}")
    write(f"  advisor score_profile_version: {pb['score_profile_version'] or '-'}")
    write(f"  advisor score_as_of: {pb['score_as_of'] or '-'}")
    write(f"  state: {pb['state']}")
    if pb["state"] == PROFILE_BINDING_UNRECORDED:
        write("  note: score_profile_version unrecorded (never inferred)")
    write("")

    sc = report["score_coverage"]
    write("Score Coverage")
    write(_RULE)
    for row in sc["rows"]:
        value = row["value"] if row["value"] is not None else "-"
        label = row["label"].ljust(26)
        write(f"  {label} {str(value):<4} {row['state']}")
    write(f"  scored: {sc['scored_dimensions']}/{sc['total_dimensions']}")
    if sc["unknown_dimensions"]:
        write(f"  unknown dimensions: {', '.join(sc['unknown_dimensions'])}")
    write("  note: blank dimension stays UNKNOWN (never 0 / 3)")
    write("")

    dd = report["deep_dive"]
    write("Deep Dive")
    write(_RULE)
    write(f"  mode: {dd['mode']}")
    write(f"  status: {dd['status']}")
    write(f"  latest assessed_at: {dd['assessed_at'] or '-'}")
    if dd["latest_path"]:
        write(f"  latest log: {dd['latest_path']}")
    if dd["mode"] == "TYPED":
        write(f"  typed log count: {dd['typed_log_count']}")
        if dd["nonterminal_axes"]:
            write(f"  nonterminal axes: {', '.join(dd['nonterminal_axes'])}")
        else:
            write("  nonterminal axes: (none)")
    write("")

    vf = report["verification"]
    write("Verification")
    write(_RULE)
    if not vf["present"]:
        write("  NOT_PRESENT")
        write("  note: absence of a Verification Contract is not "
              "'all claims verified'")
    else:
        write(f"  claim count: {vf['claim_count']}")
        for status, count in vf["counts"].items():
            write(f"  {status}: {count}")
        for entry in vf["unresolved"]:
            write(f"  UNRESOLVED claim: {entry['log_path']} :: "
                  f"{entry['claim_id'] or '?'} — "
                  f"{entry['claim_question'] or ''}")
        for entry in vf["conflicts"]:
            write(f"  CONFLICT claim: {entry['log_path']} :: "
                  f"{entry['claim_id'] or '?'} — "
                  f"{entry['claim_question'] or ''}")
    write("")

    led = report["ledgers"]
    write("Typed Ledger Presence")
    write(_RULE)
    write(f"  linked evidence: total {led['total_linked_evidence']} "
          f"(typed {led['linked_typed_evidence']}, "
          f"legacy {led['linked_legacy_evidence']})")
    for dim, info in led["dimensions"].items():
        state = info["state"]
        extra = f" ({info['carrier_count']} carrier(s))" \
            if info["carrier_count"] else ""
        write(f"  {info['label'].ljust(16)} {state}{extra}")
    write("  note: legacy-only / non-derivable never asserted as typed facts")
    write("")

    risk = report["risk"]
    write("Risk")
    write(_RULE)
    write(f"  hard_blocker_status: {_quote(risk['hard_blocker_status'])}")
    write(f"  veto_risk_status: {_quote(risk['veto_risk_status'])}")
    write(f"  risk_evidence count: {risk['risk_evidence_count']}")
    write("  note: blank blocker/veto is NOT CLEAR")
    write("")

    cu = report["currentness"]
    write("Currentness")
    write(_RULE)
    write(f"  advisor last_checked: {cu['advisor_last_checked'] or '-'}")
    write(f"  score_as_of: {cu['score_as_of'] or '-'}")
    write(f"  deep dive assessed_at: {cu['deep_dive_assessed_at'] or '-'}")
    write(f"  latest linked evidence retrieved_at: "
          f"{cu['latest_linked_evidence_retrieved_at'] or '-'} "
          f"(linked evidence: {cu['linked_evidence_count']})")
    if cu["flags"]:
        write(f"  flags: {', '.join(cu['flags'])}")
    else:
        write("  flags: NONE")
    write("")

    write("Decision-relevant Gaps")
    write(_RULE)
    if report["gaps"]:
        for gap in report["gaps"]:
            write(f"  - {gap}")
    else:
        write("  (none mechanically derivable)")
    write("")

    write("Quality Flags")
    write(_RULE)
    if report["quality_flags"]:
        for flag in report["quality_flags"]:
            write(f"  - {flag}")
    else:
        write("  (none)")
    write("")
    write("No score / status / priority changed (READ ONLY report).")
    return "\n".join(lines) + "\n"


def _resolve_advisor(ctx, raw: str):
    """Match --advisor by display name (学校-姓名) or advisor file stem."""
    wanted = raw.strip()
    matches = []
    for doc in ctx.advisors:
        display = split_name_display(doc)
        if display == wanted:
            return doc
        if doc.relpath.endswith(f"/{wanted}.md"):
            matches.append(doc)
        name = doc.data.get("name")
        if name and str(name).strip() == wanted:
            matches.append(doc)
    if len(matches) == 1:
        return matches[0]
    if not matches:
        return None
    raise ValueError(
        f"ambiguous advisor name {raw!r}: "
        + ", ".join(m.relpath for m in matches))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".", help="PhDScout repo root")
    parser.add_argument("--advisor", default=None,
                        help="advisor display name (学校-姓名) or file stem")
    parser.add_argument("--all", action="store_true",
                        help="report every active advisor (compact)")
    parser.add_argument("--as-of", required=True,
                        help="report date anchor, ISO YYYY-MM-DD")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (stdout only)")
    args = parser.parse_args(argv)

    if bool(args.advisor) == bool(args.all):
        print("error: provide exactly one of --advisor <name> or --all",
              file=sys.stderr)
        return 2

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
        if args.advisor:
            advisor_doc = _resolve_advisor(ctx, args.advisor)
            if advisor_doc is None:
                print(f"error: advisor not found: {args.advisor!r}",
                      file=sys.stderr)
                return 1
            reports = [build_quality_report(ctx, advisor_doc, as_of)]
        else:
            reports = [build_quality_report(ctx, doc, as_of)
                       for doc in ctx.advisors]
    except Exception as exc:  # operational failure -> exit 2
        print(f"error: match quality report crashed: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        payload = reports[0] if args.advisor else reports
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for pos, report in enumerate(reports):
            if pos:
                print("")
            sys.stdout.write(_render_report(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
