"""Publication Research Engine V1 - generic normalized JSON manifest parser.

Runtime-only input format `phdscout-publication-normalized-v1` (P6-F6).

The manifest is a RUNTIME ONLY, NON-CANONICAL transport format. It is NOT a new
Evidence schema, NOT a new publication entity, NOT a database format. It lets
an operator feed an equivalent normalized corpus through the exact same
deterministic engine pipeline as a DBLP XML snapshot:

    JSON parse -> Record runtime model -> same normalize -> same dedupe
    -> same year-window -> same counts -> same deterministic output

There is deliberately NO second corpus logic: JSON rows map 1:1 onto the same
`Record` runtime model that the DBLP parser produces, and `build_corpus` is
shared.

Manifest shape (root):
    format   == "phdscout-publication-normalized-v1"   (required)
    records  == list of row objects                 (required)

Row fields:
    required: source_key (nonblank string), title (nonblank string)
    optional: year (int or null), venue/pages/source_record_type/doi/url
              (string or blank)
    optional: authors (list of nonblank strings, or null) — AMP OPTION_B
              runtime transport for ordered source-declared author display
              names; order is preserved verbatim (no sorting / dedupe /
              identity normalization). Absent or null -> [].
Unknown row fields are ignored (never canonical). Invalid rows are a hard,
deterministic ERROR (graceful CLI failure), because a hand-authored runtime
manifest must be strict.
"""

from __future__ import annotations

import json

from .model import ParsedSnapshot, ParseWarning, Record, WarningCode
from .normalize import normalize_doi

MANIFEST_FORMAT = "phdscout-publication-normalized-v1"

_RECOGNIZED_FIELDS = {
    "source_key", "title", "year", "venue", "pages",
    "source_record_type", "doi", "url",
    "authors",  # AMP OPTION_B runtime transport (ordered, source-declared)
}


class JSONManifestError(Exception):
    """Raised when the manifest is not a valid normalized-v1 document."""


def _row_error(index: int, message: str) -> JSONManifestError:
    return JSONManifestError(f"records[{index}]: {message}")


def _clean_str(value, index: int, field: str, *, allow_blank: bool = True) -> str:
    """Validate an optional string field: None / str, else hard ERROR."""
    if value is None:
        if not allow_blank:
            raise _row_error(index, f"'{field}' must be a nonblank string")
        return ""
    if not isinstance(value, str):
        raise _row_error(index, f"'{field}' must be a string or null")
    out = value.strip()
    if not allow_blank and not out:
        raise _row_error(index, f"'{field}' must be a nonblank string")
    return out


def _parse_authors(row: dict, index: int) -> list[str]:
    """Strict ordered-authors validation (AMP OPTION_B runtime transport).

    absent / null -> []; present -> must be a list of nonblank strings.
    Never coerces (no "string -> [string]", no "123 -> '123'"); any violation
    is a hard JSONManifestError so a hand-authored manifest stays strict.
    """
    raw = row.get("authors")
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise _row_error(index, "'authors' must be a list of strings or null")
    authors: list[str] = []
    for pos, item in enumerate(raw):
        if not isinstance(item, str):
            raise _row_error(
                index, f"'authors'[{pos}] must be a string (got "
                       f"{type(item).__name__}: {item!r})")
        name = item.strip()
        if not name:
            raise _row_error(index, f"'authors'[{pos}] must be a nonblank string")
        authors.append(name)
    return authors


def parse_json_manifest(path_or_text: str, *,
                        as_text: bool = False) -> ParsedSnapshot:
    """Parse a normalized-v1 JSON manifest into a ParsedSnapshot.

    Accepts a file path (default) or raw text (`as_text=True`). Raises
    JSONManifestError on structural / row-level violations (graceful failure
    for the CLI). Every valid row becomes a Record; no parser-level dedupe is
    applied (repeated rows are seen by the corpus dedupe engine, P6-F10).
    """
    if as_text:
        text = path_or_text
    else:
        try:
            with open(path_or_text, "r", encoding="utf-8") as fh:
                text = fh.read()
        except OSError as exc:
            raise JSONManifestError(f"cannot read manifest {path_or_text}: "
                                    f"{exc}") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise JSONManifestError(f"invalid JSON manifest: {exc}") from exc

    if not isinstance(data, dict):
        raise JSONManifestError(
            "manifest root must be an object with 'format' and 'records'")
    fmt = data.get("format")
    if fmt != MANIFEST_FORMAT:
        raise JSONManifestError(
            f"unsupported manifest format: {fmt!r} "
            f"(expected {MANIFEST_FORMAT!r})")
    raw_records = data.get("records")
    if not isinstance(raw_records, list):
        raise JSONManifestError("manifest 'records' must be a list")

    records: list[Record] = []
    warnings = []
    for i, row in enumerate(raw_records):
        if not isinstance(row, dict):
            raise _row_error(i, "row must be an object")
        source_key = _clean_str(row.get("source_key"), i, "source_key",
                                allow_blank=False)
        title = _clean_str(row.get("title"), i, "title", allow_blank=False)

        year = row.get("year")
        if isinstance(year, bool) or (year is not None
                                      and not isinstance(year, int)):
            raise _row_error(i, "'year' must be an int or null")
        if year is not None and not (0 <= year <= 9999):
            raise _row_error(i, f"'year' out of plausible range: {year}")

        venue = _clean_str(row.get("venue"), i, "venue")
        pages = _clean_str(row.get("pages"), i, "pages")
        stype = _clean_str(row.get("source_record_type"), i,
                           "source_record_type")
        url = _clean_str(row.get("url"), i, "url")

        # DOI normalization must use the exact same deterministic path as the
        # DBLP parser (normalize_doi). A value that is not deterministically a
        # DOI yields '' plus an INVALID_EXPLICIT_DOI warning (P6-F8).
        doi = ""
        raw_doi = row.get("doi")
        if raw_doi is not None:
            if not isinstance(raw_doi, str):
                raise _row_error(i, "'doi' must be a string or null")
            doi = normalize_doi(raw_doi)
            if raw_doi.strip() and not doi:
                warnings.append(ParseWarning(
                    code=WarningCode.INVALID_EXPLICIT_DOI,
                    source_key=source_key,
                    message=f"'doi' not a deterministically recognized DOI: "
                            f"{raw_doi.strip()!r}"))

        # Unknown row fields are intentionally ignored (runtime-only manifest;
        # never canonical). Only recognized fields are consumed.
        extra_fields = {k: v for k, v in row.items()
                        if k not in _RECOGNIZED_FIELDS}
        extra = {"manifest_row": i, "authors": _parse_authors(row, i)}
        if extra_fields:
            extra["unrecognized_fields"] = sorted(extra_fields)

        records.append(Record(
            source_key=source_key,
            title=title,
            year=year,
            venue=venue,
            pages=pages,
            source_record_type=stype,
            doi=doi,
            url=url,
            extra=extra,
        ))
    return ParsedSnapshot(input_format="json-manifest", records=records,
                          raw_entry_count=len(raw_records),
                          warnings=warnings)


def records_to_manifest_text(records: list[Record]) -> str:
    """Serialize runtime Records back into a normalized-v1 manifest (used by
    equivalence tests / replay to feed DBLP output back through ingest-json)."""
    rows = []
    for r in records:
        row = {"source_key": r.source_key, "title": r.title}
        if r.year is not None:
            row["year"] = r.year
        if r.venue:
            row["venue"] = r.venue
        if r.pages:
            row["pages"] = r.pages
        if r.source_record_type:
            row["source_record_type"] = r.source_record_type
        if r.doi:
            row["doi"] = r.doi
        if r.url:
            row["url"] = r.url
        # AMP OPTION_B runtime transport: emit authors only when non-empty
        # (absent == [] on re-parse, so the round-trip stays value-identical).
        authors = r.extra.get("authors") or []
        if authors:
            row["authors"] = list(authors)
        rows.append(row)
    return json.dumps({"format": MANIFEST_FORMAT, "records": rows},
                      ensure_ascii=False, indent=2, sort_keys=True)
