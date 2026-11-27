"""RGI V1 corpus input contract (G2 input layer).

Input = the Publication Research Engine's runtime JSON artifact
(`tools/publication-research`, NON-CANONICAL, produced by `ingest-dblp
--json-out`). RGI deliberately CONSUMES that artifact instead of re-parsing
DBLP itself, so the frozen engine remains the single corpus/parse path.

Optional enrichment: the engine's runtime artifact carries ordered
`authors[]` display names but no author identifiers. When the raw DBLP author
profile XML is supplied, per-author `pid` values are joined back in by the
engine's `source_key` (`"<record_type>:<dblp key>"`). Any join mismatch is a
hard error - a partial join must never silently degrade author identity.
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path

from .model import AuthorOccurrence, PaperRecord, Provenance

PUBLICATION_TAGS = (
    "article", "inproceedings", "incollection", "phdthesis", "proceedings",
)


class CorpusError(RuntimeError):
    """Raised when an input contract is violated (fail closed)."""


def load_engine_artifact(path: str | Path) -> dict:
    """Load and shape-check a Publication Research Engine JSON artifact."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "records" not in data:
        raise CorpusError(
            f"not a publication-engine artifact (missing 'records'): {path}")
    records = data["records"]
    if not isinstance(records, list):
        raise CorpusError("'records' must be a list")
    for rec in records:
        missing = {"source_key", "title", "year", "authors"} - set(rec)
        if missing:
            raise CorpusError(
                f"record {rec.get('source_key')!r} missing {sorted(missing)}")
        if not isinstance(rec["authors"], list):
            raise CorpusError(f"record {rec['source_key']!r}: authors not a list")
    return data


def load_dblp_pids(path: str | Path) -> dict[str, list[tuple[str | None, str]]]:
    """Map engine `source_key` -> ordered [(pid, display_name), ...].

    Deterministic: a raw DBLP author-profile XML snapshot, one publication per
    `<r>` wrapper. `<no>`/`<cite>` children are not publications.
    """
    root = ET.parse(str(path)).getroot()
    out: dict[str, list[tuple[str | None, str]]] = {}
    for wrapper in root.findall("r"):
        children = [c for c in wrapper if c.tag not in ("no", "cite")]
        if len(children) != 1:
            raise CorpusError(
                f"unexpected <r> with {len(children)} publication children")
        rec = children[0]
        if rec.tag not in PUBLICATION_TAGS:
            continue
        key = f"{rec.tag}:{rec.get('key')}"
        authors: list[tuple[str | None, str]] = []
        for node in rec.findall("author"):
            name = " ".join((node.text or "").split())
            authors.append((node.get("pid"), name))
        if key in out:
            raise CorpusError(f"duplicate DBLP key in snapshot: {key}")
        out[key] = authors
    return out


def build_papers(
    artifact: dict,
    *,
    dblp_xml: str | Path | None = None,
    author_ids: str | Path | None = None,
) -> tuple[list[PaperRecord], dict]:
    """Build ordered `PaperRecord`s from the engine artifact.

    Returns `(papers, meta)`. `meta` records the input contract and the id
    join outcome so a pilot/portfolio run can be audited.

    Two mutually exclusive id sources are supported:

    - `dblp_xml`: a raw DBLP author-profile snapshot (per-author `pid`);
    - `author_ids`: a JSON sidecar `{source_key: [id|null, ...]}` for sources
      that expose their own author ids (e.g. OpenAlex author ids).

    Both joins are exact: missing/extra keys, an author-count mismatch or a
    display-name mismatch at the same position is a hard error.
    """
    pid_map: dict[str, list[tuple[str | None, str]]] = {}
    if dblp_xml is not None and author_ids is not None:
        raise CorpusError("pass either dblp_xml or author_ids, not both")
    id_map: dict[str, list[str | None]] = {}
    join_state = "NOT_REQUESTED"
    if dblp_xml is not None:
        pid_map = load_dblp_pids(dblp_xml)
        engine_keys = {rec["source_key"] for rec in artifact["records"]}
        if engine_keys != set(pid_map):
            missing = sorted(engine_keys - set(pid_map))[:5]
            extra = sorted(set(pid_map) - engine_keys)[:5]
            raise CorpusError(
                "pid join failed: engine/DBlP source_key sets differ "
                f"(missing={missing}, extra={extra})")
        join_state = "EXACT"
    elif author_ids is not None:
        raw = json.loads(Path(author_ids).read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise CorpusError("author_ids sidecar must be a JSON object")
        id_map = {str(k): list(v) for k, v in raw.items()}
        engine_keys = {rec["source_key"] for rec in artifact["records"]}
        if engine_keys != set(id_map):
            missing = sorted(engine_keys - set(id_map))[:5]
            extra = sorted(set(id_map) - engine_keys)[:5]
            raise CorpusError(
                "author id join failed: engine/sidecar source_key sets differ "
                f"(missing={missing}, extra={extra})")
        join_state = "EXACT"

    papers: list[PaperRecord] = []
    for rec in artifact["records"]:
        authors: list[AuthorOccurrence] = []
        if dblp_xml is not None:
            joined = pid_map[rec["source_key"]]
            if len(joined) != len(rec["authors"]):
                raise CorpusError(
                    f"{rec['source_key']}: author count differs between "
                    f"engine ({len(rec['authors'])}) and snapshot ({len(joined)})")
            for pos, ((pid, snap_name), eng_name) in enumerate(
                    zip(joined, rec["authors"])):
                name = " ".join(str(eng_name).split())
                if snap_name and name and snap_name != name:
                    raise CorpusError(
                        f"{rec['source_key']}: author[{pos}] name mismatch "
                        f"({snap_name!r} vs {name!r})")
                authors.append(AuthorOccurrence(
                    position=pos, display_name=name,
                    provider_id=pid,
                    provenance=(Provenance.SOURCE_SNAPSHOT_JOIN if pid
                                else Provenance.NONE),
                ))
        elif author_ids is not None:
            joined_ids = id_map[rec["source_key"]]
            if len(joined_ids) != len(rec["authors"]):
                raise CorpusError(
                    f"{rec['source_key']}: author count differs between "
                    f"engine ({len(rec['authors'])}) and sidecar "
                    f"({len(joined_ids)})")
            for pos, (pid, eng_name) in enumerate(
                    zip(joined_ids, rec["authors"])):
                name = " ".join(str(eng_name).split())
                authors.append(AuthorOccurrence(
                    position=pos, display_name=name,
                    provider_id=str(pid) if pid else None,
                    provenance=(Provenance.CORPUS_ARTIFACT if pid
                                else Provenance.NONE),
                ))
        else:
            for pos, eng_name in enumerate(rec["authors"]):
                name = " ".join(str(eng_name).split())
                authors.append(AuthorOccurrence(
                    position=pos, display_name=name,
                    provider_id=None, provenance=Provenance.NONE,
                ))
        papers.append(PaperRecord(
            source_key=rec["source_key"],
            title=" ".join(str(rec["title"]).split()),
            year=rec.get("year"),
            venue=rec.get("venue") or "",
            doi=rec.get("doi") or "",
            source_record_type=rec.get("source_record_type") or "",
            authors=authors,
        ))

    meta = {
        "input_format": artifact.get("input_format"),
        "input_scope": artifact.get("input_scope"),
        "source_record_count": artifact.get("source_record_count"),
        "normalized_unique_count": artifact.get("normalized_unique_count"),
        "window_record_count": artifact.get("window_record_count"),
        "records_by_year": artifact.get("records_by_year"),
        "records_by_source_type": artifact.get("records_by_source_type"),
        "parse_warnings": artifact.get("parse_warnings") or [],
        "pid_join": join_state,
        "pid_join_source": (str(dblp_xml) if dblp_xml
                            else str(author_ids) if author_ids else None),
        "provider_id_namespace": ("DBLP_PID" if dblp_xml
                                  else "SOURCE_AUTHOR_ID" if author_ids
                                  else "NONE"),
        "paper_count": len(papers),
        # explicit corpus universe: lets downstream checks verify that every
        # projected edge traces back to a real corpus paper
        "paper_keys": sorted(p.source_key for p in papers),
        "author_occurrences": sum(len(p.authors) for p in papers),
    }
    return papers, meta
