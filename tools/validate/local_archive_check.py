#!/usr/bin/env python3
"""Explicit, offline, read-only Evidence raw cache inspector (never normal CI)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from phdscout_validate.frontmatter import load_all_markdown
from phdscout_validate.local_archives import check_local_archives
from phdscout_validate.rules import check_duplicate_keys, check_parse
from validate import print_human, summarize


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Explicit local Evidence archive check (read-only)")
    parser.add_argument("--repo", default=".", help="repository root")
    parser.add_argument("--json", action="store_true", help="machine-readable output to stdout")
    args = parser.parse_args(argv)
    repo = Path(args.repo).resolve()
    if not (repo / "99-System").is_dir() or not (repo / "05-Evidence").is_dir():
        print(f"error: {repo} does not look like a PhDScout repository root", file=sys.stderr)
        return 2
    findings = []
    archives = []
    try:
        docs = load_all_markdown(str(repo), ["05-Evidence"])
        for doc in docs:
            parse_findings = check_parse(doc) + check_duplicate_keys(doc)
            findings.extend(parse_findings)
            if parse_findings or doc.data.get("type") != "evidence":
                continue
            errors, actual = check_local_archives(doc, str(repo))
            findings.extend(errors)
            if actual is not None:
                archives.append({"evidence": doc.relpath, "actual": actual,
                                 "hash_checked": doc.data.get("archived_sha256") not in (None, ""),
                                 "size_checked": doc.data.get("archived_size_bytes") not in (None, ""),
                                 "status": "FAIL" if errors else "PASS"})
    except (OSError, ValueError) as exc:
        print(f"error: cannot inspect local archives: {exc}", file=sys.stderr)
        return 2
    summary = summarize(findings, len(docs))
    summary.update({"mode": "LOCAL_ARCHIVE_CHECK", "archives_read": len(archives),
                    "archives": archives})
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print("LOCAL ARCHIVE CHECK — read-only; PASS does not prove provenance or currentness")
        print(f"Archives read: {len(archives)}")
        for row in archives:
            actual = row["actual"]
            print(f"{row['status']} {row['evidence']}: {actual['archived_file']} "
                  f"sha256={actual['archived_sha256']} size={actual['archived_size_bytes']} "
                  f"hash_checked={row['hash_checked']} size_checked={row['size_checked']}")
        print_human(summary)
    return 1 if summary["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
