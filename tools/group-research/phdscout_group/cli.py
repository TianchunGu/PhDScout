"""RGI V1 command line interface.

Offline, deterministic, read-only with respect to the repository.

    python -m phdscout_group build \
        --corpus  engine_artifact.json \
        --dblp-xml dblp_author_profile.xml \
        --overlay pilot_person_overlay.json \
        --phases pilot_phases.json \
        --target-pid 24/6178-2 \
        --as-of 2026-09-13 \
        --out /tmp/rgi-demo

The tool NEVER fetches the network, never writes into the repo, and never
touches canonical state.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import report


def _load_json(path: str | None) -> dict | None:
    if not path:
        return None
    return json.loads(Path(path).read_text(encoding="utf-8"))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="phdscout_group",
        description="PhDScout Research Group Intelligence V1 (RGI V1) - "
                    "NON-CANONICAL local analysis")
    sub = parser.add_subparsers(dest="command", required=True)

    build = sub.add_parser(
        "build", help="build the group artifact for exactly one target advisor")
    build.add_argument("--corpus", required=True,
                       help="Publication Research Engine JSON artifact")
    build.add_argument("--dblp-xml", default=None,
                       help="raw DBLP author profile XML for author pid join")
    build.add_argument("--author-ids", default=None,
                       help="JSON sidecar {source_key: [author_id|null, ...]} "
                            "for sources exposing their own author ids")
    build.add_argument("--overlay", required=True,
                       help="evidence-backed person overlay manifest (JSON)")
    build.add_argument("--phases", default=None,
                       help="Evidence-backed phase declarations (JSON)")
    build.add_argument("--target-pid", default=None)
    build.add_argument("--target-name", default=None)
    build.add_argument("--target-person-id", default="",
                       help="canonical person id recorded for the target")
    build.add_argument("--as-of", required=True)
    build.add_argument("--out", required=True)
    build.add_argument("--seed", type=int, default=20260913)
    build.add_argument("--top-k", type=int, default=30)
    build.add_argument("--rolling-width", type=int, default=3)
    build.add_argument("--graphml", action="store_true")
    build.add_argument("--print-summary", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command != "build":  # pragma: no cover - argparse enforces
        return 2
    if not args.target_pid and not args.target_name:
        print("error: one of --target-pid / --target-name is required",
              file=sys.stderr)
        return 2
    artifact = report.run(
        corpus_path=args.corpus,
        dblp_xml=args.dblp_xml,
        author_ids=args.author_ids,
        overlay_path=args.overlay,
        target_pid=args.target_pid,
        target_display_name=args.target_name,
        target_person_id=args.target_person_id,
        as_of=args.as_of,
        seed=args.seed,
        top_k=args.top_k,
        phases_payload=_load_json(args.phases),
        rolling_width=args.rolling_width,
    )
    written = report.write_artifacts(artifact, args.out,
                                     write_graphml=args.graphml)
    for kind, path in sorted(written.items()):
        print(f"wrote {kind}: {path}")
    cov = artifact["coverage"]
    print("target:", artifact["target"]["node_key"])
    print("papers:", cov["corpus_coverage"]["papers"],
          "author_nodes:", cov["corpus_coverage"]["author_nodes"],
          "coauthor_edges:", cov["corpus_coverage"]["coauthor_edges"])
    print("structural_state:", cov["structural_state"],
          "communities:", artifact["structure"].get("community_count"))
    print("relation_coverage:", cov["relation_coverage"]["rate"],
          "abstract_coverage:", cov["abstract_coverage"]["abstract_coverage_rate"])
    print("NON-CANONICAL: no Advisor / Evidence / Decision / Contact was written")
    if args.print_summary:
        print(report.markdown_summary(artifact))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
