#!/usr/bin/env python3
"""PhDScout knowledge-base deterministic validator.

LOCAL_FIRST / OFFLINE / READ_ONLY / DETERMINISTIC.

Usage:
    python validate.py --repo ../..                # full repository mode
    python validate.py --repo ../.. --staged       # staged/pre-commit mode
    python validate.py --repo ../.. --json         # machine-readable JSON

Exit codes:
    0 = validation completed, ERROR count = 0
    1 = validation completed, ERROR count > 0
    2 = operational / usage failure
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter

from phdscout_validate import git_checks
from phdscout_validate.model import Options, Severity
from phdscout_validate.runner import (
    ENTITY_SUBDIRS,
    census_for,
    run_full,
    run_staged,
    scan_all_docs,
)


def summarize(findings, files_scanned: int) -> dict:
    errors = [f for f in findings if f.severity == Severity.ERROR]
    warnings = [f for f in findings if f.severity == Severity.WARNING]
    by_rule = Counter(f.rule_id for f in findings)
    return {
        "status": "PASS" if not errors and not warnings else
                  "PASS_WITH_WARNINGS" if not errors else "FAIL",
        "errors": len(errors),
        "warnings": len(warnings),
        "files_scanned": files_scanned,
        "findings": [f.to_dict() for f in findings],
        "by_rule": dict(sorted(by_rule.items())),
    }


def print_human(summary: dict) -> None:
    print("PhDScout Validation Summary")
    print(f"Files scanned: {summary['files_scanned']}")
    print(f"Errors:   {summary['errors']}")
    print(f"Warnings: {summary['warnings']}")
    print("")
    if summary["by_rule"]:
        print("By rule:")
        for rule, count in summary["by_rule"].items():
            print(f"  {rule}: {count}")
        print("")
    for f in summary["findings"]:
        sev = f["severity"]
        line = f"{sev} [{f['rule_id']}] {f['path']}: {f['message']}"
        if f.get("field"):
            line += f" (field={f['field']})"
        print(line)
    print("")
    print(f"Result: {summary['status']}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="PhDScout KB deterministic validator")
    parser.add_argument("--repo", default=".", help="repository root")
    parser.add_argument("--staged", action="store_true", help="validate staged changes")
    parser.add_argument("--json", action="store_true", help="machine-readable JSON output")
    args = parser.parse_args(argv)

    opts = Options(repo=args.repo, staged=args.staged, json=args.json)

    repo = os.path.abspath(opts.repo)
    if not os.path.isdir(os.path.join(repo, "99-System")):
        print(f"error: {repo} does not look like a PhDScout repository root", file=sys.stderr)
        return 2

    try:
        if opts.staged:
            findings = run_staged(opts)
        else:
            findings = run_full(opts)
    except RuntimeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except Exception as e:  # operational failure -> exit 2
        print(f"error: validator crashed: {e}", file=sys.stderr)
        return 2

    # Files scanned + census (full mode).
    if opts.staged:
        scanned = len(git_checks.staged_files(repo))
        census = {}
    else:
        docs = scan_all_docs(repo)
        scanned = len(docs)
        census = census_for(docs)

    summary = summarize(findings, scanned)
    summary["schema_census"] = census

    if opts.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print_human(summary)

    errors = summary["errors"]
    if errors > 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
