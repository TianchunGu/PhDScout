#!/usr/bin/env python3
"""PhDScout Governance V1.3 Phase 7 — read-only Contact report.

READ ONLY / OFFLINE / NO NETWORK / NO FILE WRITES. Prints:

  DRAFTS
  ACTUAL CONTACTS
  FOLLOW-UPS DUE AS OF <date>

The report NEVER sends anything, never updates follow_up dates, never changes
an Advisor status. Deterministic date handling: CI MUST pass an explicit
`--as-of YYYY-MM-DD` so results never depend on the runner's current date.

Usage:
  cd tools/validate
  uv run --frozen python contact_report.py --repo ../.. --as-of 2026-09-03
"""

from __future__ import annotations

import argparse
import os
import sys

from phdscout_validate.contact_feedback import _raw_date
from phdscout_validate.frontmatter import load_all_markdown
from phdscout_validate.links import LinkIndex

ENTITY_SUBDIRS = [
    "00-Home", "01-Profile", "02-Schools", "03-Advisors",
    "04-Research-Areas", "05-Evidence", "06-Comparisons",
    "07-Decisions", "08-Logs", "09-Contacts", "90-Templates", "99-System",
]

ADVISOR_STATUS_ORDER = {
    "待初筛": 0, "初筛通过": 1, "深度调查": 2, "准备联系": 3, "已联系": 4,
    "已回复": 5, "进一步沟通": 6, "重点候选": 7, "排除": 8,
}


def _s(value) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _normalize_date(value) -> str:
    if value is None:
        return ""
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value).strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, help="PhDScout repo root")
    parser.add_argument("--as-of", required=True,
                        help="report date anchor, ISO YYYY-MM-DD")
    args = parser.parse_args()

    if len(args.as_of) != 10 or args.as_of[4] != "-" or args.as_of[7] != "-":
        print(f"error: --as-of must be ISO YYYY-MM-DD, got {args.as_of!r}",
              file=sys.stderr)
        return 2

    repo = os.path.abspath(args.repo)
    docs = load_all_markdown(repo, ENTITY_SUBDIRS)
    by_rel = {d.relpath: d for d in docs if d.has_frontmatter}
    index = LinkIndex(by_rel)

    contacts = [d for d in by_rel.values() if d.data.get("type") == "contact"]
    contacts = [d for d in contacts if not d.relpath.startswith("90-Templates/")]
    contacts.sort(key=lambda d: _s(d.data.get("advisor")))

    def advisor_context(doc):
        raw = doc.data.get("advisor")
        if not raw:
            return "", "", ""
        r = index.resolve(str(raw), type_filter="advisor",
                          allowed_dirs=["03-Advisors"])
        if not r.ok:
            return _s(raw), "unresolved", ""
        adv = by_rel.get(r.path)
        if adv is None:
            return r.path, "unresolved", ""
        return (_s(adv.data.get("name")),
                _s(adv.data.get("status")),
                _s(adv.data.get("priority")))

    drafts = [d for d in contacts if d.data.get("record_state") == "DRAFT"]
    actuals = [d for d in contacts if d.data.get("record_state") == "ACTUAL"]
    actuals.sort(key=lambda d: _normalize_date(d.data.get("contact_date")),
                 reverse=True)

    print(f"contact report -- as-of {args.as_of} (READ ONLY / OFFLINE)")
    print("=" * 72)
    print(f"DRAFTS ({len(drafts)}) — NOT SENT")
    for d in drafts:
        name, status, priority = advisor_context(d)
        print(f"  DRAFT  {name:<14} channel={_s(d.data.get('channel')):<14}"
              f" direction={_s(d.data.get('direction')):<12}"
              f" advisor_status={status or '-'}  {d.relpath}")
    print("-" * 72)
    print(f"ACTUAL CONTACTS ({len(actuals)})")
    print("  date        advisor        status  priority channel       "
          "direction    outcome")
    for d in actuals:
        name, status, priority = advisor_context(d)
        outcome = _s(d.data.get("outcome"))
        if len(outcome) > 34:
            outcome = outcome[:31] + "..."
        print(f"  {_normalize_date(d.data.get('contact_date')):<12}"
              f" {name:<14} {status or '-':<6} {priority or '-':<9}"
              f" {_s(d.data.get('channel')):<12}"
              f" {_s(d.data.get('direction')):<12} {outcome}")
    print("-" * 72)
    due = []
    upcoming = []
    for d in actuals:
        fud = _normalize_date(d.data.get("follow_up_date"))
        if not fud:
            continue
        name, status, priority = advisor_context(d)
        row = (fud, name, status, priority,
               _s(d.data.get("channel")), _s(d.data.get("direction")),
               _normalize_date(d.data.get("contact_date")), d.relpath)
        (due if fud <= args.as_of else upcoming).append(row)
    due.sort(key=lambda r: r[0])
    upcoming.sort(key=lambda r: r[0])
    print(f"FOLLOW-UPS DUE AS OF {args.as_of} ({len(due)})")
    for fud, name, status, priority, channel, direction, last, rel in due:
        print(f"  DUE {fud}  {name:<14} advisor_status={status or '-'} "
              f"priority={priority or '-'} channel={channel}"
              f" last_actual={last}  {rel}")
    if not due:
        print("  (none)")
    print("-" * 72)
    print(f"UPCOMING FOLLOW-UPS AFTER {args.as_of} ({len(upcoming)})")
    for fud, name, status, priority, channel, direction, last, rel in upcoming:
        print(f"  {fud}  {name:<14} channel={channel}  {rel}")
    if not upcoming:
        print("  (none)")
    print("=" * 72)
    print("READ ONLY: no send, no follow_up update, no Advisor status change.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
