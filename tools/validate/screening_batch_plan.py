#!/usr/bin/env python3
"""Plan or verify a DM-4 deterministic lightweight-screening batch."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

from phdscout_validate.screening_priority import (
    PLAN_FORMAT,
    build_plan,
    canonical_json,
)
from phdscout_validate.screening_state import load_screening_events


def _date(value: str) -> dt.date | None:
    try:
        parsed = dt.date.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.isoformat() == value else None


def _inside(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _safe_output(repo: str, output: str | None) -> Path | None:
    if output is None:
        return None
    target = Path(output).expanduser().resolve()
    repo_path = Path(repo).resolve()
    if _inside(target, repo_path):
        raise ValueError("--output must be outside the repository")
    for parent in repo_path.parents:
        if parent != repo_path and (parent / ".git").exists() and _inside(target, parent):
            raise ValueError("--output must not target a parent repository")
    return target


def verify_plan(repo: str, plan_path: str) -> dict:
    try:
        plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid plan JSON: {exc}") from exc
    if not isinstance(plan, dict) or plan.get("format") != PLAN_FORMAT:
        raise ValueError(f"plan format must be {PLAN_FORMAT}")
    batch_id = plan.get("batch_id")
    scope = plan.get("scope_unit")
    selected = plan.get("selected")
    if not isinstance(batch_id, str) or not batch_id or not isinstance(scope, str) \
            or not scope or not isinstance(selected, list):
        raise ValueError("plan must contain nonblank batch_id/scope_unit and selected list")
    expected_ids = [row.get("author_id") for row in selected if isinstance(row, dict)]
    if len(expected_ids) != len(selected) or any(not isinstance(value, str) or not value
                                                for value in expected_ids):
        raise ValueError("every selected row must contain a nonblank author_id")
    duplicate_selected = sorted({value for value in expected_ids if expected_ids.count(value) > 1})

    events, _ = load_screening_events(repo)
    batch_events = [row for row in events if row.get("screening_batch_id") == batch_id]
    correct = [row for row in batch_events
               if row.get("scope_unit") == scope and row.get("provider") == "OpenAlex"]
    actual_ids = [row.get("provider_author_id") for row in correct]
    expected_set = set(expected_ids)
    actual_set = set(actual_ids)
    missing = sorted(expected_set - actual_set)
    extra = sorted(actual_set - expected_set)
    wrong_scope = sorted({
        str(row.get("provider_author_id") or row.get("event_id") or "")
        for row in batch_events if row.get("scope_unit") != scope
    })
    wrong_provider = sorted({
        str(row.get("provider_author_id") or row.get("event_id") or "")
        for row in batch_events if row.get("provider") != "OpenAlex"
    })
    duplicate_events = sorted({value for value in actual_ids if actual_ids.count(value) > 1})
    replaced = min(len(missing), len(extra))
    passed = not any((missing, extra, wrong_scope, wrong_provider,
                      duplicate_selected, duplicate_events))
    return {
        "format": "phdscout-dm4-screening-plan-verification-v1",
        "mode": "READ_ONLY_OFFLINE_DETERMINISTIC",
        "batch_id": batch_id,
        "scope_unit": scope,
        "expected_selected": len(expected_ids),
        "persisted_batch_events": len(batch_events),
        "matched": len(expected_set & actual_set),
        "missing": missing,
        "extra": extra,
        "replaced_count": replaced,
        "wrong_scope": wrong_scope,
        "wrong_provider": wrong_provider,
        "duplicate_selected": duplicate_selected,
        "duplicate_events": duplicate_events,
        "verified": passed,
    }


def _text_plan(plan: dict) -> str:
    lines = [
        "PhDScout DM-4 Screening Batch Plan",
        f"BATCH_ID = {plan['batch_id']}",
        f"AS_OF = {plan['as_of']}",
        f"SCOPE_UNIT = {plan['scope_unit']}",
        "SEMANTICS = WORK QUEUE; NOT ADVISOR RANKING",
        f"INPUT_LEADS = {plan['counts']['input_leads']}",
        f"ACTIVE_ALREADY_SCREENED = {plan['counts']['active_already_screened']}",
        f"DUE_RECHECKS = {plan['counts']['due_rechecks']}",
        f"UNSCREENED = {plan['counts']['unscreened']}",
        f"SELECTED = {plan['counts']['selected']}",
    ]
    for row in plan["selected"]:
        lines.append(f"{row['bucket']}\t{row['author_id']}\t{row['display_name']}")
    return "\n".join(lines) + "\n"


def _text_verify(result: dict) -> str:
    return "\n".join([
        "PhDScout DM-4 Screening Plan Verification",
        f"BATCH_ID = {result['batch_id']}",
        f"SCOPE_UNIT = {result['scope_unit']}",
        f"EXPECTED_SELECTED = {result['expected_selected']}",
        f"PERSISTED_BATCH_EVENTS = {result['persisted_batch_events']}",
        f"MATCHED = {result['matched']}",
        f"MISSING = {len(result['missing'])}",
        f"EXTRA = {len(result['extra'])}",
        f"REPLACED = {result['replaced_count']}",
        f"WRONG_SCOPE = {len(result['wrong_scope'])}",
        f"VERIFIED = {'YES' if result['verified'] else 'NO'}",
    ]) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    plan_parser = sub.add_parser("plan", help="build a read-only queue plan")
    plan_parser.add_argument("--repo", required=True)
    plan_parser.add_argument("--lead-manifest", required=True)
    plan_parser.add_argument("--policy", required=True)
    plan_parser.add_argument("--as-of", required=True)
    plan_parser.add_argument("--batch-id", required=True)
    plan_parser.add_argument("--format", choices=["json", "text"], default="text")
    plan_parser.add_argument("--output")
    verify_parser = sub.add_parser("verify", help="compare plan with persisted DM-3 events")
    verify_parser.add_argument("--repo", required=True)
    verify_parser.add_argument("--plan", required=True)
    verify_parser.add_argument("--format", choices=["json", "text"], default="text")
    args = parser.parse_args(argv)

    try:
        repo = os.path.abspath(args.repo)
        if not os.path.isdir(repo):
            raise ValueError(f"not a directory: {repo}")
        if args.command == "plan":
            as_of = _date(args.as_of)
            if as_of is None:
                raise ValueError(f"--as-of must be ISO YYYY-MM-DD, got {args.as_of!r}")
            result = build_plan(repo, args.lead_manifest, args.policy, as_of, args.batch_id)
            rendered = canonical_json(result) if args.format == "json" else _text_plan(result)
            output = _safe_output(repo, args.output)
            if output is None:
                sys.stdout.write(rendered)
            else:
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_text(rendered, encoding="utf-8")
        else:
            result = verify_plan(repo, args.plan)
            rendered = canonical_json(result) if args.format == "json" else _text_verify(result)
            sys.stdout.write(rendered)
            if not result["verified"]:
                return 1
    except (OSError, ValueError) as exc:
        print(f"error: DM-4 screening batch operation failed: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
