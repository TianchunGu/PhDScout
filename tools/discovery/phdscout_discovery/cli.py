"""CLI for the DM-2 OpenAlex provider."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .leads import (SnapshotError, build_lead_manifest, canonical_json,
                    human_report, load_snapshot)
from .manifest import ManifestError, load_manifest
from .provider import OpenAlexClient, ProviderError


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="openalex_leads.py")
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser("fetch", help="network fetch to explicit external snapshot")
    fetch.add_argument("--query", required=True)
    fetch.add_argument("--snapshot-out", required=True)
    fetch.add_argument("--repo", default=str(Path(__file__).resolve().parents[3]))
    fetch.add_argument("--timeout", type=float, default=30.0)
    fetch.add_argument("--max-retries", type=int, default=3)
    fetch.set_defaults(func=cmd_fetch)

    analyze = commands.add_parser("analyze", help="offline deterministic snapshot analysis")
    analyze.add_argument("--snapshot", required=True)
    analyze.add_argument("--repo", required=True)
    analyze.add_argument("--format", choices=("json", "text"), default="text")
    analyze.add_argument("--output", default="")
    analyze.set_defaults(func=cmd_analyze)
    return parser


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def cmd_fetch(args) -> int:
    try:
        manifest = load_manifest(args.query)
        target = Path(args.snapshot_out)
        if _inside(target, Path(args.repo)):
            raise ManifestError("snapshot-out inside PhDScout repo is refused in DM-2 V1")
        if args.max_retries < 0 or args.max_retries > 10:
            raise ManifestError("max-retries must be between 0 and 10")
        client = OpenAlexClient(api_key=os.environ.get("OPENALEX_API_KEY", ""),
                                timeout=args.timeout, max_retries=args.max_retries)
        snapshot = client.fetch(manifest)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(canonical_json(snapshot), encoding="utf-8")
    except (ManifestError, ProviderError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"snapshot written: {target} (NON-CANONICAL runtime artifact)")
    print(f"pages fetched: {snapshot['pages_fetched']}")
    print(f"source records: {snapshot['source_record_count']}")
    print(f"unique works: {snapshot['unique_work_count']}")
    print(f"truncated: {str(snapshot['truncated']).lower()}")
    print(f"warnings: {len(snapshot['warnings'])}")
    return 0


def cmd_analyze(args) -> int:
    try:
        snapshot, digest = load_snapshot(args.snapshot)
        if args.output and _inside(Path(args.output), Path(args.repo)):
            raise ManifestError("analyze output inside PhDScout repo is refused in DM-2 V1")
        result = build_lead_manifest(snapshot, args.repo, digest)
        rendered = canonical_json(result) if args.format == "json" else human_report(result)
        if args.output:
            Path(args.output).write_text(rendered, encoding="utf-8")
        else:
            sys.stdout.write(rendered)
    except (SnapshotError, ManifestError, OSError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
