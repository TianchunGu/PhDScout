"""OpenAlex fetch client and minimum-necessary snapshot normalization."""

from __future__ import annotations

import json
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import datetime, timezone

from . import SNAPSHOT_FORMAT
from .manifest import QueryManifest
from .normalize import canonical_openalex_id, clean_text

API_BASE = "https://api.openalex.org"
SELECT_FIELDS = "id,title,publication_year,doi,type,authorships"
USER_AGENT = "PhDScout-DM2/1.0 (+https://github.com/your-org/PhDScout)"


class ProviderError(RuntimeError):
    pass


def warning(code: str, *, query_id: str = "", work_id: str = "",
            detail: str = "") -> dict:
    return {"code": code, "query_id": query_id, "work_id": work_id,
            "detail": clean_text(detail)}


def warning_key(item: dict) -> tuple:
    return (item.get("code", ""), item.get("query_id", ""),
            item.get("work_id", ""), item.get("detail", ""))


def _normalize_institutions(raw: object) -> list[dict]:
    if not isinstance(raw, list):
        return []
    rows: dict[str, dict] = {}
    for item in raw:
        if not isinstance(item, dict):
            continue
        institution_id = canonical_openalex_id(item.get("id"), "I")
        if institution_id:
            rows[institution_id] = {
                "id": institution_id,
                "display_name": clean_text(item.get("display_name")),
            }
    return [rows[key] for key in sorted(rows)]


def normalize_work(raw: object, query_id: str) -> tuple[dict | None, list[dict]]:
    warnings: list[dict] = []
    if not isinstance(raw, dict):
        return None, [warning("UNEXPECTED_PROVIDER_SHAPE", query_id=query_id,
                              detail="work is not an object")]
    work_id = canonical_openalex_id(raw.get("id"), "W")
    if not work_id:
        return None, [warning("MISSING_WORK_ID", query_id=query_id,
                              detail="work has no usable OpenAlex Work ID")]
    year = raw.get("publication_year")
    if isinstance(year, bool) or not isinstance(year, int) or not 1000 <= year <= 2100:
        if year is not None:
            warnings.append(warning("INVALID_YEAR", query_id=query_id,
                                    work_id=work_id, detail=str(year)))
        year = None
    authorships: list[dict] = []
    raw_authorships = raw.get("authorships", [])
    if not isinstance(raw_authorships, list):
        warnings.append(warning("UNEXPECTED_PROVIDER_SHAPE", query_id=query_id,
                                work_id=work_id,
                                detail="authorships is not a list"))
        raw_authorships = []
    for index, item in enumerate(raw_authorships):
        if not isinstance(item, dict):
            warnings.append(warning("MALFORMED_AUTHORSHIP", query_id=query_id,
                                    work_id=work_id, detail=f"index={index}"))
            continue
        author = item.get("author")
        if not isinstance(author, dict):
            warnings.append(warning("MALFORMED_AUTHORSHIP", query_id=query_id,
                                    work_id=work_id, detail=f"index={index}"))
            author = {}
        author_id = canonical_openalex_id(author.get("id"), "A")
        if not author_id:
            warnings.append(warning("MISSING_AUTHOR_ID", query_id=query_id,
                                    work_id=work_id, detail=f"index={index}"))
        authorships.append({
            "author_id": author_id,
            "display_name": clean_text(author.get("display_name")),
            "orcid": clean_text(author.get("orcid")),
            "institutions": _normalize_institutions(item.get("institutions")),
        })
    authorships.sort(key=lambda row: (row["author_id"], row["display_name"],
                                      json.dumps(row["institutions"], sort_keys=True)))
    work = {
        "openalex_work_id": work_id,
        "title": clean_text(raw.get("title") or raw.get("display_name")),
        "publication_year": year,
        "doi": clean_text(raw.get("doi")),
        "type": clean_text(raw.get("type")),
        "matched_query_ids": [query_id],
        "authorships": authorships,
    }
    return work, warnings


def merge_works(works: list[dict]) -> list[dict]:
    grouped: dict[str, list[dict]] = {}
    for work in works:
        grouped.setdefault(work["openalex_work_id"], []).append(work)
    merged: list[dict] = []
    for work_id in sorted(grouped):
        rows = grouped[work_id]
        authorships: dict[tuple, dict] = {}
        for row in rows:
            for authorship in row.get("authorships", []):
                key = (authorship.get("author_id", ""),
                       authorship.get("display_name", ""),
                       authorship.get("orcid", ""),
                       json.dumps(authorship.get("institutions", []),
                                  ensure_ascii=False, sort_keys=True))
                authorships[key] = authorship
        def stable_scalar(key: str):
            values = [row.get(key) for row in rows
                      if row.get(key) not in (None, "")]
            return sorted(values, key=lambda value: str(value))[0] if values else None
        merged.append({
            "openalex_work_id": work_id,
            "title": stable_scalar("title") or "",
            "publication_year": stable_scalar("publication_year"),
            "doi": stable_scalar("doi") or "",
            "type": stable_scalar("type") or "",
            "matched_query_ids": sorted({qid for row in rows
                                           for qid in row["matched_query_ids"]}),
            "authorships": [authorships[key] for key in sorted(authorships)],
        })
    return merged


class OpenAlexClient:
    def __init__(self, *, api_key: str = "", timeout: float = 30.0,
                 max_retries: int = 3, backoff_seconds: float = 1.0,
                 opener: Callable | None = None,
                 sleeper: Callable[[float], None] = time.sleep):
        self.api_key = api_key
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds
        self.opener = opener or urllib.request.urlopen
        self.sleeper = sleeper

    def _request(self, params: dict[str, str]) -> dict:
        url = f"{API_BASE}/works?{urllib.parse.urlencode(params)}"
        headers = {"Accept": "application/json", "User-Agent": USER_AGENT}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        request = urllib.request.Request(url, headers=headers)
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                with self.opener(request, timeout=self.timeout) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                if not isinstance(payload, dict):
                    raise ProviderError("OpenAlex response root is not an object")
                return payload
            except urllib.error.HTTPError as exc:
                last_error = exc
                if exc.code != 429 and not 500 <= exc.code < 600:
                    raise ProviderError(f"OpenAlex HTTP {exc.code}") from exc
            except (urllib.error.URLError, TimeoutError, socket.timeout,
                    json.JSONDecodeError) as exc:
                last_error = exc
            if attempt < self.max_retries:
                self.sleeper(self.backoff_seconds * (2 ** attempt))
        raise ProviderError(f"OpenAlex request failed after retries: {last_error}")

    def fetch(self, manifest: QueryManifest,
              *, retrieved_at: str | None = None) -> dict:
        all_works: list[dict] = []
        executions: list[dict] = []
        warnings: list[dict] = []
        target_filter = "|".join(i.rsplit("/", 1)[-1]
                                 for i in manifest.institution_ids)
        filter_value = (
            f"institutions.id:{target_filter},"
            f"from_publication_date:{manifest.from_year}-01-01,"
            f"to_publication_date:{manifest.to_year}-12-31"
        )
        for query in manifest.queries:
            cursor = "*"
            pages = 0
            records = 0
            truncated = False
            while pages < manifest.max_pages_per_query:
                payload = self._request({
                    "search": query.search,
                    "filter": filter_value,
                    "corpus": manifest.corpus,
                    "per_page": str(manifest.per_page),
                    "cursor": cursor,
                    "select": SELECT_FIELDS,
                })
                raw_results = payload.get("results")
                meta = payload.get("meta")
                if not isinstance(raw_results, list) or not isinstance(meta, dict):
                    raise ProviderError("OpenAlex response missing results/meta")
                pages += 1
                records += len(raw_results)
                for raw in raw_results:
                    normalized, row_warnings = normalize_work(raw, query.query_id)
                    warnings.extend(row_warnings)
                    if normalized is not None:
                        observed = {
                            institution["id"]
                            for authorship in normalized["authorships"]
                            for institution in authorship["institutions"]
                        }
                        if not observed.intersection(manifest.institution_ids):
                            warnings.append(warning(
                                "TARGET_INSTITUTION_FILTER_MISMATCH",
                                query_id=query.query_id,
                                work_id=normalized["openalex_work_id"],
                                detail="no normalized authorship contains a target Institution ID",
                            ))
                        all_works.append(normalized)
                next_cursor = meta.get("next_cursor")
                if not isinstance(next_cursor, str) or not next_cursor:
                    cursor = ""
                    break
                cursor = next_cursor
            if cursor:
                truncated = True
                warnings.append(warning("TRUNCATED_QUERY", query_id=query.query_id,
                                        detail="max_pages_per_query reached with next_cursor"))
            executions.append({
                "query_id": query.query_id,
                "pages_fetched": pages,
                "source_record_count": records,
                "truncated": truncated,
                "query_execution_complete_within_manifest_bounds": True,
            })
        unique = merge_works(all_works)
        return {
            "format": SNAPSHOT_FORMAT,
            "provider": "OpenAlex",
            "provider_base": API_BASE,
            "retrieved_at": retrieved_at or datetime.now(timezone.utc).isoformat(),
            "query_manifest": manifest.to_dict(),
            "query_executions": executions,
            "pages_fetched": sum(row["pages_fetched"] for row in executions),
            "source_record_count": sum(row["source_record_count"] for row in executions),
            "unique_work_count": len(unique),
            "truncated": any(row["truncated"] for row in executions),
            "works": unique,
            "warnings": sorted(warnings, key=warning_key),
        }
