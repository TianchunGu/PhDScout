#!/usr/bin/env python3
"""DM-3 read-only screening ledger report.

READ ONLY / OFFLINE / DETERMINISTIC.  It reports active and superseded
screening events.  Optional DM-2 lead manifests are compared by the exact
(provider, provider author ID, scope unit) tuple; display names never
participate in identity matching.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys

from phdscout_validate.screening import DISPOSITIONS
from phdscout_validate.screening_state import (
    iso_value,
    load_screening_events,
    resolve_screening_state,
    screening_key,
)


def _parse_date(value: str) -> dt.date | None:
    try:
        parsed = dt.date.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.isoformat() == value else None


def build_report(repo: str, as_of: dt.date, *, lead_manifest: str | None = None,
                 scope_unit: str | None = None,
                 batch_id: str | None = None) -> dict:
    if lead_manifest and (not isinstance(scope_unit, str) or not scope_unit.strip()):
        raise ValueError("--scope-unit is required and must be nonblank with "
                         "--lead-manifest")
    if not lead_manifest and scope_unit is not None:
        raise ValueError("--scope-unit is only valid with --lead-manifest")

    all_events, profile_version = load_screening_events(repo)
    state = resolve_screening_state(
        all_events, batch_id=batch_id,
        scope_unit=scope_unit if lead_manifest else None,
    )
    selected = state.selected
    active = state.active
    due = [row for row in active if iso_value(row.get("recheck_after")) and
           iso_value(row.get("recheck_after")) <= as_of.isoformat()]
    stale = [row for row in active if profile_version is not None and
             row.get("profile_version") != profile_version]
    disposition_counts = {name: 0 for name in sorted(DISPOSITIONS)}
    for row in active:
        if row.get("disposition") in disposition_counts:
            disposition_counts[row["disposition"]] += 1
    report = {
        "as_of": as_of.isoformat(),
        "batch_id": batch_id or "",
        "scope_unit": scope_unit or "",
        "mode": "READ_ONLY_OFFLINE_DETERMINISTIC",
        "profile_version": profile_version,
        "repo": {
            "total_events": len(selected),
            "active_screened_leads": len(active),
            "superseded_events": len(state.superseded),
            "due_recheck": len(due),
            "profile_stale": len(stale),
            "disposition_counts": disposition_counts,
        },
        "active_events": active,
    }

    if lead_manifest:
        with open(lead_manifest, encoding="utf-8") as handle:
            manifest = json.load(handle)
        if manifest.get("format") != "phdscout-openalex-leads-v1" or not \
                isinstance(manifest.get("leads"), list):
            raise ValueError("lead manifest must be phdscout-openalex-leads-v1")
        input_ids = [row.get("author_id") for row in manifest["leads"]
                     if isinstance(row, dict) and isinstance(row.get("author_id"), str)]
        input_id_set = set(input_ids)
        input_keys = {("OpenAlex", author_id, scope_unit) for author_id in input_id_set}
        screened_keys = {screening_key(row) for row in active}
        matched_keys = input_keys & screened_keys
        matched_ids = {key[1] for key in matched_keys}
        due_keys = {screening_key(row) for row in due}
        input_dispositions = {name: 0 for name in sorted(DISPOSITIONS)}
        for row in active:
            if screening_key(row) in input_keys and \
                    row.get("disposition") in input_dispositions:
                input_dispositions[row["disposition"]] += 1
        already_screened = sum(
            ("OpenAlex", author_id, scope_unit) in screened_keys
            for author_id in input_ids
        )
        due_recheck = sum(
            ("OpenAlex", author_id, scope_unit) in due_keys
            for author_id in input_ids
        )
        report["lead_manifest"] = {
            "path": os.path.abspath(lead_manifest),
            "scope_unit": scope_unit,
            "input_leads": len(input_ids),
            "already_screened_in_scope": already_screened,
            "unscreened_in_scope": len(input_ids) - already_screened,
            "due_recheck_in_input": due_recheck,
            "disposition_counts": input_dispositions,
            "already_screened_author_ids": sorted(matched_ids),
        }
    return report


def _render_text(report: dict) -> str:
    repo = report["repo"]
    lines = [
        "PhDScout DM-3 Screening Report",
        f"AS_OF = {report['as_of']}",
        f"BATCH_ID = {report['batch_id'] or 'ALL'}",
        "MODE = READ ONLY / OFFLINE / DETERMINISTIC",
        f"TOTAL_EVENTS = {repo['total_events']}",
        f"ACTIVE_SCREENED_LEADS = {repo['active_screened_leads']}",
        f"SUPERSEDED_EVENTS = {repo['superseded_events']}",
        f"DUE_RECHECK = {repo['due_recheck']}",
        f"PROFILE_STALE = {repo['profile_stale']}",
    ]
    for name, count in repo["disposition_counts"].items():
        lines.append(f"{name} = {count}")
    if "lead_manifest" in report:
        lead = report["lead_manifest"]
        lines.extend([
            f"SCREENING_SCOPE = {lead['scope_unit']}",
            f"DM2_INPUT_LEADS = {lead['input_leads']}",
            f"ALREADY_SCREENED_IN_SCOPE = {lead['already_screened_in_scope']}",
            f"UNSCREENED_IN_SCOPE = {lead['unscreened_in_scope']}",
            f"DUE_RECHECK_IN_INPUT = {lead['due_recheck_in_input']}",
        ])
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, help="PhDScout repo root")
    parser.add_argument("--as-of", required=True, help="ISO YYYY-MM-DD")
    parser.add_argument("--lead-manifest", help="optional DM-2 lead manifest")
    parser.add_argument("--scope-unit", help="exact screening scope; required with "
                                             "--lead-manifest")
    parser.add_argument("--batch-id", help="optional exact screening batch ID")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    args = parser.parse_args(argv)
    as_of = _parse_date(args.as_of)
    if as_of is None:
        print(f"error: --as-of must be ISO YYYY-MM-DD, got {args.as_of!r}",
              file=sys.stderr)
        return 2
    repo = os.path.abspath(args.repo)
    if not os.path.isdir(repo):
        print(f"error: not a directory: {repo}", file=sys.stderr)
        return 2
    try:
        report = build_report(repo, as_of, lead_manifest=args.lead_manifest,
                              scope_unit=args.scope_unit,
                              batch_id=args.batch_id)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: screening report failed: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        sys.stdout.write(_render_text(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
