"""Publication Research Engine V1 - runtime record model.

All fields here are RUNTIME model only (internal to the engine), NEVER a
canonical YAML schema. Canonical publication facts stay in Evidence
`publication_ledger` (99-System/数据模型与字段规范.md §12.4).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .normalize import normalize_doi, normalize_title


class WarningCode:
    """Deterministic parse warning codes (runtime audit only).

    These are the minimum warning types frozen by the Phase 6 final engine
    contract (P6-F8). Additional real parser anomalies may be added, but codes
    are never invented for situations that do not exist.
    """

    MISSING_TITLE = "MISSING_TITLE"
    INVALID_YEAR = "INVALID_YEAR"
    INVALID_EXPLICIT_DOI = "INVALID_EXPLICIT_DOI"
    MULTIPLE_DISTINCT_DOI = "MULTIPLE_DISTINCT_DOI"


@dataclass
class ParseWarning:
    """One parse-level anomaly (runtime audit only, never canonical).

    Minimum row shape: code / source_key / message.
    """

    code: str
    source_key: str
    message: str

    def to_dict(self) -> dict:
        return {"code": self.code, "source_key": self.source_key,
                "message": self.message}


@dataclass
class ParsedSnapshot:
    """Runtime result of parsing one source snapshot.

    NON-CANONICAL runtime type. `raw_entry_count` is the number of publication
    entries the parser encountered BEFORE any corpus dedupe (P6-F10). An entry
    whose title is missing is still counted here and surfaced as a
    MISSING_TITLE warning instead of being silently dropped.
    `warnings` is the single runtime warning audit SOT for a parse; per-record
    `Record.extra` detail is only a legacy projection of the same origin.
    """

    input_format: str
    records: list[Record] = field(default_factory=list)
    raw_entry_count: int = 0
    warnings: list[ParseWarning] = field(default_factory=list)


@dataclass
class Record:
    """One normalized publication record after source parsing.

    `source_record_type` mirrors the structured source's own record type
    (e.g. DBLP `article` / `inproceedings`). It is deliberately NOT called
    `publication_type`: material canonical paper type (JOURNAL / MAIN_FULL /
    SHORT / POSTER / DEMO / WORKSHOP / PREPRINT / OTHER) requires
    publisher/proceedings verification by phdscout-publication-corpus and is
    never inferred mechanically from the source type.
    """

    source_key: str          # deterministic key inside the source snapshot
    title: str
    year: int | None
    venue: str = ""
    pages: str = ""
    source_record_type: str = ""
    doi: str = ""
    url: str = ""
    # Extra source-local metadata (authors etc.) kept verbatim for audit.
    extra: dict = field(default_factory=dict)

    def dedupe_key(self) -> tuple:
        """DOI-exact first; normalized-title+year as deterministic fallback.

        Canonical dedupe semantics (single execution path, see dedupe module):
        DOI exact (normalized bare) -> else (normalized_title + year).
        """
        if self.doi:
            ndoi = normalize_doi(self.doi)
            if ndoi:
                return ("doi", ndoi)
        return ("title_year", normalize_title(self.title), self.year)


@dataclass
class CorpusResult:
    """Deterministic engine output summary (runtime, not canonical)."""

    input_format: str
    input_scope: str
    source_record_count: int = 0
    normalized_unique_count: int = 0
    window_record_count: int = 0
    records_by_year: dict = field(default_factory=dict)
    records_by_source_type: dict = field(default_factory=dict)
    records_with_doi: int = 0
    records_without_doi: int = 0
    duplicate_groups: list = field(default_factory=list)
    metadata_conflict_groups: list = field(default_factory=list)
    # Parse-level runtime audit rows (P6-F8): source_record_count is the raw
    # entry count (P6-F10), and every warning the parser raised is preserved
    # here so the operator can see it in stdout / the JSON artifact.
    parse_warnings: list = field(default_factory=list)
    records: list = field(default_factory=list)  # windowed unique records
