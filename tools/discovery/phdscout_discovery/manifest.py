"""Runtime query manifest parsing and validation."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from . import QUERY_FORMAT
from .normalize import canonical_openalex_id, clean_text


class ManifestError(ValueError):
    pass


@dataclass(frozen=True)
class Query:
    query_id: str
    search: str

    def to_dict(self) -> dict:
        return {"id": self.query_id, "search": self.search}


@dataclass(frozen=True)
class QueryManifest:
    corpus: str
    institution_ids: tuple[str, ...]
    from_year: int
    to_year: int
    queries: tuple[Query, ...]
    per_page: int
    max_pages_per_query: int

    def to_dict(self) -> dict:
        return {
            "format": QUERY_FORMAT,
            "corpus": self.corpus,
            "institution_ids": list(self.institution_ids),
            "from_year": self.from_year,
            "to_year": self.to_year,
            "queries": [q.to_dict() for q in self.queries],
            "per_page": self.per_page,
            "max_pages_per_query": self.max_pages_per_query,
        }


def _integer(data: dict, key: str) -> int:
    value = data.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ManifestError(f"{key} must be an integer")
    return value


def parse_manifest_data(data: object) -> QueryManifest:
    if not isinstance(data, dict):
        raise ManifestError("manifest root must be an object")
    if data.get("format") != QUERY_FORMAT:
        raise ManifestError(f"format must be {QUERY_FORMAT}")
    corpus = data.get("corpus")
    if corpus not in {"core", "expansion", "all"}:
        raise ManifestError("corpus must be one of: core, expansion, all")

    raw_ids = data.get("institution_ids")
    if not isinstance(raw_ids, list) or not raw_ids:
        raise ManifestError("institution_ids must be a non-empty list")
    ids: list[str] = []
    for value in raw_ids:
        normalized = canonical_openalex_id(value, "I")
        if not normalized:
            raise ManifestError(f"invalid OpenAlex Institution ID: {value!r}")
        ids.append(normalized)
    if len(ids) != len(set(ids)):
        raise ManifestError("institution_ids must be unique")

    from_year = _integer(data, "from_year")
    to_year = _integer(data, "to_year")
    if not (1900 <= from_year <= to_year <= 2100):
        raise ManifestError("year range must satisfy 1900 <= from_year <= to_year <= 2100")

    raw_queries = data.get("queries")
    if not isinstance(raw_queries, list) or not raw_queries:
        raise ManifestError("queries must be a non-empty list")
    queries: list[Query] = []
    seen: set[str] = set()
    for row in raw_queries:
        if not isinstance(row, dict):
            raise ManifestError("each query must be an object")
        query_id = clean_text(row.get("id"))
        search = clean_text(row.get("search"))
        if not query_id or not search:
            raise ManifestError("each query needs non-empty id and search")
        if query_id in seen:
            raise ManifestError(f"duplicate query id: {query_id}")
        seen.add(query_id)
        queries.append(Query(query_id, search))

    per_page = _integer(data, "per_page")
    if not 1 <= per_page <= 100:
        raise ManifestError("per_page must be between 1 and 100")
    max_pages = _integer(data, "max_pages_per_query")
    if not 1 <= max_pages <= 100:
        raise ManifestError("max_pages_per_query must be between 1 and 100")

    return QueryManifest(corpus, tuple(ids), from_year, to_year, tuple(queries),
                         per_page, max_pages)


def load_manifest(path: str | Path) -> QueryManifest:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ManifestError(f"cannot read query manifest: {exc}") from exc
    return parse_manifest_data(data)
