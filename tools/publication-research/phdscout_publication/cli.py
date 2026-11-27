"""Publication Research Engine V1 - deterministic local corpus processing.

The engine does NOT decide what the advisor studies. It makes the corpus
mechanically inspectable:

    source snapshot -> parse -> normalize -> dedupe -> filter -> count
    -> compare (read-only)

Author identity, representative works, research identity, paper type,
implementation depth, fit and strategy remain evidence-based semantic
judgments (phdscout-publication-corpus / Agent).

Network: the engine itself never accesses the network. Inputs are local
source snapshots or deterministic local exports fetched through Web Access
Resilience / Agent web access.

Commands:
  ingest-dblp    parse a local DBLP XML snapshot into a candidate corpus
  ingest-json    parse a generic normalized JSON manifest
                 (phdscout-publication-normalized-v1, RUNTIME ONLY) through the
                 exact same corpus pipeline
  compare-repo   read-only compare a corpus JSON against canonical
                 publication_ledger rows for a target advisor
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Callable

from .model import ParseWarning


def _make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="phdscout-publication",
                                     description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_ingest = sub.add_parser("ingest-dblp", help="parse DBLP XML snapshot")
    p_ingest.add_argument("--input", required=True,
                          help="local DBLP XML snapshot path")
    p_ingest.add_argument("--from-year", type=int, default=None)
    p_ingest.add_argument("--to-year", type=int, default=None)
    p_ingest.add_argument("--scope", default="DBLP author profile snapshot",
                          help="human-readable input scope for the report")
    p_ingest.add_argument("--json-out", default=None,
                          help="optional path to write NON-CANONICAL runtime "
                               "artifact (never auto git add / Evidence)")
    p_ingest.set_defaults(func=cmd_ingest)

    p_json = sub.add_parser(
        "ingest-json",
        help="parse generic normalized JSON manifest "
             "(phdscout-publication-normalized-v1)")
    p_json.add_argument("--input", required=True,
                        help="local normalized-v1 JSON manifest path")
    p_json.add_argument("--from-year", type=int, default=None)
    p_json.add_argument("--to-year", type=int, default=None)
    p_json.add_argument("--scope", default="generic normalized JSON manifest",
                        help="human-readable input scope for the report")
    p_json.add_argument("--json-out", default=None,
                        help="optional path to write NON-CANONICAL runtime "
                             "artifact (never auto git add / Evidence)")
    p_json.set_defaults(func=cmd_ingest_json)

    p_cmp = sub.add_parser("compare-repo",
                           help="read-only compare corpus vs publication_ledger")
    p_cmp.add_argument("--repo", required=True, help="PhDScout repo root")
    p_cmp.add_argument("--advisor", required=True,
                       help="advisor name (e.g. 学校-导师)")
    p_cmp.add_argument("--corpus-json", required=True)
    p_cmp.set_defaults(func=cmd_compare)
    return parser


def _to_jsonable(result) -> dict:
    return {
        "input_format": result.input_format,
        "input_scope": result.input_scope,
        "raw_entry_count": result.source_record_count,
        "source_record_count": result.source_record_count,
        "normalized_unique_count": result.normalized_unique_count,
        "window_record_count": result.window_record_count,
        "records_by_year": result.records_by_year,
        "records_by_source_type": result.records_by_source_type,
        "records_with_doi": result.records_with_doi,
        "records_without_doi": result.records_without_doi,
        "duplicate_groups": [[r.title for r in g]
                             for g in result.duplicate_groups],
        "metadata_conflict_groups": [
            [{"title": r.title, "year": r.year, "venue": r.venue,
              "source_record_type": r.source_record_type} for r in g]
            for g in result.metadata_conflict_groups],
        "parse_warnings": [w.to_dict() for w in result.parse_warnings],
        "records": [{"source_key": r.source_key, "title": r.title,
                     "year": r.year, "venue": r.venue, "pages": r.pages,
                     "source_record_type": r.source_record_type, "doi": r.doi,
                     "url": r.url,
                     # AMP OPTION_B (runtime only): ordered source-declared
                     # author display names; always present ([] when the
                     # source has no author metadata) so consumers never need
                     # to distinguish "field missing" vs "empty metadata".
                     "authors": list(r.extra.get("authors") or [])}
                    for r in result.records],
    }


def _print_warnings(warnings: list[ParseWarning]) -> None:
    print(f"parse warnings: {len(warnings)}")
    for w in warnings:
        print(f"  [{w.code}] {w.source_key}: {w.message}")


def _print_summary(result, from_year: int | None, to_year: int | None) -> None:
    print(f"input format: {result.input_format}")
    print(f"input scope: {result.input_scope}")
    if result.parse_warnings:
        _print_warnings(result.parse_warnings)
    else:
        print("parse warnings: 0")
    print(f"source record count (raw parsed entries): "
          f"{result.source_record_count}")
    print(f"normalized unique count: {result.normalized_unique_count}")
    print(f"window: {from_year}-{to_year}"
          if from_year or to_year else "window: (none)")
    print(f"window record count: {result.window_record_count}")
    print("records by year: "
          + ", ".join(f"{k}={v}" for k, v in result.records_by_year.items()))
    print("records by source_record_type: "
          + ", ".join(f"{k}={v}"
                      for k, v in result.records_by_source_type.items()))
    print(f"records with DOI: {result.records_with_doi}")
    print(f"records without DOI: {result.records_without_doi}")
    print(f"duplicate groups: {len(result.duplicate_groups)}")
    print(f"metadata conflict groups: {len(result.metadata_conflict_groups)}")
    if result.metadata_conflict_groups:
        print("  (conflicts NOT silently merged; see json-out for detail)")


def _write_json(result, json_out: str) -> None:
    with open(json_out, "w", encoding="utf-8") as fh:
        json.dump(_to_jsonable(result), fh, ensure_ascii=False, indent=2,
                  sort_keys=True)
    print(f"json artifact written: {json_out} "
          "(NON-CANONICAL runtime artifact; not auto-committed)")


def cmd_ingest(args) -> int:
    from .corpus import build_corpus
    from .dblp import DBLPParseError, parse_dblp_snapshot

    try:
        snapshot = parse_dblp_snapshot(args.input)
    except DBLPParseError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    result = build_corpus(snapshot.records, from_year=args.from_year,
                          to_year=args.to_year,
                          input_format="dblp-xml", input_scope=args.scope,
                          raw_entry_count=snapshot.raw_entry_count,
                          parse_warnings=snapshot.warnings)
    _print_summary(result, args.from_year, args.to_year)
    if args.json_out:
        _write_json(result, args.json_out)
    return 0


def cmd_ingest_json(args) -> int:
    from .corpus import build_corpus
    from .json_manifest import JSONManifestError, parse_json_manifest

    try:
        snapshot = parse_json_manifest(args.input)
    except JSONManifestError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    result = build_corpus(snapshot.records, from_year=args.from_year,
                          to_year=args.to_year,
                          input_format="json-manifest", input_scope=args.scope,
                          raw_entry_count=snapshot.raw_entry_count,
                          parse_warnings=snapshot.warnings)
    _print_summary(result, args.from_year, args.to_year)
    if args.json_out:
        _write_json(result, args.json_out)
    return 0


def cmd_compare(args) -> int:
    from .repo_compare import (RepoCompareError, compare_corpus_with_ledger,
                               load_corpus_json,
                               load_publication_ledger_rows)
    try:
        corpus = load_corpus_json(args.corpus_json)
        ledger_rows = load_publication_ledger_rows(args.repo, args.advisor)
    except RepoCompareError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    out = compare_corpus_with_ledger(ledger_rows, corpus)
    print(f"advisor: {args.advisor} (READ ONLY)")
    print(f"canonical publication_ledger rows found: {out['ledger_total']}")
    print(f"corpus records compared: {len(corpus)}")
    print(f"overlap (already represented): {len(out['overlap'])}")
    print(f"not represented in ledger: {len(out['not_represented'])}")
    print(f"metadata mismatch candidates: {len(out['metadata_mismatch_candidates'])}")
    for item in out["not_represented"][:20]:
        print(f"  NOT_IN_LEDGER: {item['title']} ({item['year']})")
    for item in out["metadata_mismatch_candidates"]:
        print(f"  MISMATCH: {item['title']} corpus={item['corpus_year']} "
              f"ledger={item['ledger_year']}")
    print("note: not-represented does NOT mean must-add; representative "
          "selection stays with Agent (phdscout-publication-corpus)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = _make_parser()
    args = parser.parse_args(argv)
    func: Callable = args.func
    return func(args)


if __name__ == "__main__":
    sys.exit(main())
