"""Publication Research Engine V1 - corpus statistics & window filtering.

Deterministic mechanical computations only. The engine NEVER outputs research
quality / advisor strength / HPC relevance scores - those are semantic Agent
judgments.
"""

from __future__ import annotations

from .dedupe import dedupe_records
from .model import CorpusResult, Record


def build_corpus(
    records: list[Record],
    *,
    from_year: int | None = None,
    to_year: int | None = None,
    input_format: str = "unknown",
    input_scope: str = "",
    raw_entry_count: int | None = None,
    parse_warnings: list | None = None,
) -> CorpusResult:
    """Deterministic corpus pipeline: dedupe -> window filter -> counts.

    P6-F10 semantics: `source_record_count` == `raw_entry_count` == number of
    publication entries the parser encountered BEFORE corpus dedupe. When the
    caller has no snapshot (raw records built directly in tests), the raw
    count defaults to len(records). `parse_warnings` carries the parser's
    runtime audit rows through to stdout / the JSON artifact (P6-F8).
    """
    result = CorpusResult(input_format=input_format, input_scope=input_scope)
    if raw_entry_count is None:
        raw_entry_count = len(records)
    result.source_record_count = raw_entry_count
    result.parse_warnings = list(parse_warnings or [])

    unique, dup_groups, conflict_groups = dedupe_records(records)
    result.normalized_unique_count = len(unique)
    result.duplicate_groups = dup_groups
    result.metadata_conflict_groups = conflict_groups

    # Window filter: year missing is excluded from windowed corpus when a
    # window is requested (missing-year handling is explicit; see tests).
    windowed: list[Record] = []
    for rec in unique:
        y = rec.year
        if y is None:
            continue
        if from_year is not None and y < from_year:
            continue
        if to_year is not None and y > to_year:
            continue
        windowed.append(rec)
    # Deterministic ordering by (year desc, normalized title) for stable output.
    from .normalize import normalize_title
    windowed.sort(key=lambda r: (-(r.year or 0), normalize_title(r.title)))

    result.window_record_count = len(windowed)
    result.records = windowed

    by_year: dict[int, int] = {}
    by_type: dict[str, int] = {}
    with_doi = 0
    for rec in windowed:
        assert rec.year is not None  # window filter guaranteed
        by_year[rec.year] = by_year.get(rec.year, 0) + 1
        t = rec.source_record_type or "unknown"
        by_type[t] = by_type.get(t, 0) + 1
        if rec.doi:
            with_doi += 1
    result.records_by_year = dict(sorted(by_year.items()))
    result.records_by_source_type = dict(sorted(by_type.items()))
    result.records_with_doi = with_doi
    result.records_without_doi = result.window_record_count - with_doi
    return result
