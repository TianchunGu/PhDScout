"""Publication Research Engine V1 - DBLP XML snapshot parser.

Parses a LOCAL DBLP XML export (e.g. an author profile XML snapshot saved by
Web Access Resilience / manual fetch). The engine never fetches the network
itself; a local snapshot is the formal input.

Record-level behaviour:
- year missing -> year None (kept; window filter can drop or keep per policy)
- title missing -> counted as a raw entry, surfaced as a MISSING_TITLE parse
  warning (P6-F8), NOT silently dropped
- `<author>` elements are preserved as ordered source-declared display names
  in `Record.extra["authors"]` (AMP OPTION_B, runtime only — never sorted,
  deduped, identity-normalized, or used as a dedupe key; [] when absent)
- `source_record_type` mirrors DBLP element names (article/inproceedings/...);
  it is NEVER upgraded to canonical publication_type here.
- Parser-level source_key de-dup is REMOVED (P6-F10): repeated DBLP entries are
  seen by the corpus dedupe engine as duplicates / metadata conflicts instead
  of being silently deleted in the parser. `raw_entry_count` always reflects
  the entries actually encountered.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET

from .model import ParseWarning, ParsedSnapshot, Record, WarningCode
from .normalize import normalize_doi


class DBLPParseError(Exception):
    """Raised when the snapshot is not parseable DBLP XML."""


def parse_dblp_xml(path_or_text: str, *, as_text: bool = False) -> list[Record]:
    """Backwards-compatible wrapper: returns only the parsed records.

    Use `parse_dblp_snapshot` when the operator needs the full runtime audit
    (raw_entry_count + parse warnings).
    """
    return parse_dblp_snapshot(path_or_text, as_text=as_text).records


def parse_dblp_snapshot(path_or_text: str, *, as_text: bool = False,
                        ) -> ParsedSnapshot:
    """Parse a DBLP XML author-profile snapshot into a ParsedSnapshot.

    Accepts a file path (default) or raw text (`as_text=True`). Raises
    DBLPParseError on malformed XML (graceful failure for the CLI).
    """
    try:
        if as_text:
            root = ET.fromstring(path_or_text)
        else:
            tree = ET.parse(path_or_text)
            root = tree.getroot()
    except ET.ParseError as exc:  # noqa: PERF203 - intentional broad catch
        raise DBLPParseError(f"invalid DBLP XML: {exc}") from exc

    records: list[Record] = []
    warnings: list[ParseWarning] = []
    raw_count = 0
    for elem in root:
        tag = elem.tag
        # DBLP author-profile XML: <dblpperson><r><article>...</r></dblpperson>
        if tag == "dblpperson":
            for child in elem:
                raw_count += _collect(child, records, warnings)
            continue
        # Some exports wrap entries in <r> under the root as well.
        if tag == "r":
            raw_count += _collect(elem, records, warnings)
            continue
        # Flat <dblp> with <article>/<inproceedings>/... directly under root.
        if tag in _ENTRY_TAGS:
            raw_count += _collect(elem, records, warnings)

    return ParsedSnapshot(input_format="dblp-xml", records=records,
                          raw_entry_count=raw_count, warnings=warnings)


def _collect(elem, records: list[Record],
             warnings: list[ParseWarning]) -> int:
    """Collect entry records from one element, recursing through wrappers.

    Returns the number of raw publication entries encountered (P6-F10), which
    is >= the number of records appended (missing-title entries are counted
    but only warned about). DBLP `<person>` author-entity records are never
    publication entries and are excluded from the raw count.
    """
    tag = elem.tag
    if tag in _NON_PUBLICATION_TAGS:
        return 0
    if tag == "r":
        n = 0
        for child in elem:
            n += _collect(child, records, warnings)
        return n
    if tag in _ENTRY_TAGS:
        _parse_entry(elem, records, warnings)
        return 1
    return 0


_ENTRY_TAGS = {
    "article", "inproceedings", "proceedings", "book", "incollection",
    "phdthesis", "mastersthesis", "www", "data", "edition",
}
# `<person>` is a DBLP author-entity record, NOT a publication entry. Author
# profile snapshots always carry a `<person>` homepage element with no <title>;
# counting it as a raw publication entry would permanently pollute
# raw_entry_count (P6-F10) and emit a spurious MISSING_TITLE warning (P6-F8)
# for every profile snapshot. Other DBLP record types (incl. `data`) are
# treated as publication entries.
_NON_PUBLICATION_TAGS = {"person"}


def _clean(value: str | None) -> str:
    return (value or "").strip()


def _itertext(elem, tag: str) -> str:
    """Deterministic text extraction that preserves nested markup text.

    DBLP titles/booktitles may contain inline markup (<i>, <sub>, <sup>, ...);
    findtext() would drop child text. ''.join(element.itertext()) preserves
    order of all text nodes (P6-F5).
    """
    child = elem.find(tag)
    if child is None:
        return ""
    return "".join(child.itertext()).strip()


def _parse_year(container) -> tuple[int | None, str | None]:
    """Return (year, invalid-year-message). Missing/blank year -> None, no msg.
    A present but non-integer year is an INVALID_YEAR parse warning (P6-F8)."""
    year_el = container.find("year")
    if year_el is None or not year_el.text:
        return None, None
    txt = year_el.text.strip()
    if not txt:
        return None, None
    try:
        return int(txt), None
    except ValueError:
        return None, f"<year> is not an integer: {txt!r}"


_DOI_EE_PREFIXES = (
    "https://doi.org/",
    "http://doi.org/",
    "https://dx.doi.org/",
    "http://dx.doi.org/",
)


def _extract_doi(container) -> tuple[str, list[tuple[str, str]]]:
    """Deterministic DOI extraction (P6-F3).

    Precedence:
      1. explicit <doi> element, if present and looks like a DOI
      2. otherwise inspect ALL <ee> elements; only accept an ee URL that
         deterministically encodes a DOI (doi.org / dx.doi.org prefix)
      3. normalize to bare DOI (see normalize.normalize_doi)
      4. otherwise ''

    Returns (doi, warnings) where each warning is (code, message). Multiple
    distinct DOIs across ee elements are NOT silently resolved: they produce a
    MULTIPLE_DISTINCT_DOI warning and yield '' (ambiguous). An explicit <doi>
    that is not a deterministically recognized DOI yields INVALID_EXPLICIT_DOI.
    """
    warnings: list[tuple[str, str]] = []

    # 1. explicit <doi>
    doi_el = container.find("doi")
    if doi_el is not None:
        txt = _clean(doi_el.text)
        if txt:
            ndoi = normalize_doi(txt)
            if ndoi:
                return ndoi, warnings
            warnings.append((
                WarningCode.INVALID_EXPLICIT_DOI,
                f"explicit <doi> not a deterministically recognized DOI: {txt!r}"))

    # 2. all <ee> elements
    candidates: list[str] = []
    for ee in container.findall("ee"):
        txt = _clean(ee.text)
        if not txt:
            continue
        lowered = txt.lower()
        if not any(lowered.startswith(p) for p in _DOI_EE_PREFIXES):
            continue  # non-DOI ee (publisher URL, wikidata, ...) ignored
        ndoi = normalize_doi(txt)
        if ndoi and ndoi not in candidates:
            candidates.append(ndoi)
    if len(candidates) == 1:
        return candidates[0], warnings
    if len(candidates) > 1:
        warnings.append((
            WarningCode.MULTIPLE_DISTINCT_DOI,
            f"multiple distinct DOI ee URLs not silently resolved: {candidates}"))
        return "", warnings
    return "", warnings


def _extract_authors(container) -> list[str]:
    """Ordered source-declared author display names (AMP OPTION_B, runtime only).

    Reads `<author>` children in XML document order and preserves it:
    authors[0] is the source-declared first author. Names are stripped of
    surrounding whitespace; nested inline text is preserved (same policy as
    `_itertext`). Deliberately NO sorting, NO dedupe, NO identity
    normalization, NO pid/ID capture, NO first/last-author role semantics —
    DBLP order is not a co-first or corresponding-author annotation. Records
    without author metadata yield [] (never inferred from the profile owner).
    """
    authors: list[str] = []
    for el in container.findall("author"):
        name = "".join(el.itertext()).strip()
        if name:
            authors.append(name)
    return authors


def _source_key(tag: str, container, title: str) -> str:
    """Deterministic within-snapshot key: tag + key attr (DBLP key=) or
    normalized title fallback. Never blank (warnings need a source_key)."""
    key = container.get("key")
    if key:
        return f"{tag}:{key}"
    if title:
        return f"{tag}:title:{title}"
    return f"{tag}:<no-key>"


def _parse_entry(elem, records: list[Record],
                 warnings: list[ParseWarning]) -> None:
    tag = elem.tag
    if tag not in _ENTRY_TAGS:
        return
    title = _itertext(elem, "title")
    source_key = _source_key(tag, elem, title)
    if not title:
        warnings.append(ParseWarning(
            code=WarningCode.MISSING_TITLE, source_key=source_key,
            message=f"{tag} entry has no <title>; entry counted in "
                    f"raw_entry_count but no record produced"))
        return
    # Venue mapping (P6-F2): DBLP emits <journal> for article and <booktitle>
    # for inproceedings/incollection. Only runtime source metadata; never a
    # canonical publication_type mapper.
    venue = _itertext(elem, "venue")
    if not venue:
        if tag == "article":
            venue = _itertext(elem, "journal")
        else:
            venue = _itertext(elem, "booktitle")
    year, year_msg = _parse_year(elem)
    if year_msg:
        warnings.append(ParseWarning(
            code=WarningCode.INVALID_YEAR, source_key=source_key,
            message=year_msg))
    doi, doi_warnings = _extract_doi(elem)
    for code, msg in doi_warnings:
        warnings.append(ParseWarning(code=code, source_key=source_key,
                                     message=msg))
    rec = Record(
        source_key=source_key,
        title=title,
        year=year,
        venue=venue,
        pages=_itertext(elem, "pages"),
        source_record_type=tag,
        doi=doi,
        url=_clean(elem.findtext("ee")),
        # Legacy per-record projection of the same warning origin; the runtime
        # audit SOT is ParsedSnapshot.warnings (P6-F8).
        extra={"key": elem.get("key") or "",
               "doi_warnings": [msg for _code, msg in doi_warnings],
               # AMP OPTION_B (runtime only, NON-CANONICAL): ordered
               # source-declared author display names. Not a dedupe key, not
               # an identity system, not a canonical publication_ledger field.
               "authors": _extract_authors(elem)},
    )
    records.append(rec)
