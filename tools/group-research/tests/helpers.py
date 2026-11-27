"""Shared synthetic builders for RGI V1 tests.

All fixtures are synthetic and in-memory/tmp only: the test suite must never
depend on the real knowledge base or the network.
"""

from __future__ import annotations

import json


def corpus(records: list[dict]) -> dict:
    """Wrap records in the Publication Research Engine artifact shape."""
    years = {}
    types = {}
    for rec in records:
        years[str(rec["year"])] = years.get(str(rec["year"]), 0) + 1
        types[rec["source_record_type"]] = (
            types.get(rec["source_record_type"], 0) + 1)
    return {
        "input_format": "dblp-xml",
        "input_scope": "synthetic test corpus",
        "source_record_count": len(records),
        "normalized_unique_count": len(records),
        "window_record_count": len(records),
        "records_by_year": dict(sorted(years.items())),
        "records_by_source_type": dict(sorted(types.items())),
        "records_with_doi": 0,
        "records_without_doi": len(records),
        "duplicate_groups": [],
        "metadata_conflict_groups": [],
        "parse_warnings": [],
        "records": records,
    }


def rec(key: str, title: str, year: int, authors: list, *,
        kind: str = "article", venue: str = "TESTV") -> dict:
    """One synthetic record.

    `authors` keeps the engine-artifact shape (ordered display names) while
    `_dblp_authors` carries the (pid, name) pairs the XML snapshot needs.
    Private `_`-prefixed keys never reach the engine artifact.
    """
    return {
        "source_key": key,
        "title": title,
        "year": year,
        "venue": venue,
        "doi": "",
        "source_record_type": kind,
        "authors": [a[1] for a in authors],
        "_dblp_authors": [list(a) for a in authors],
    }


def artifact_from(records: list[dict]) -> dict:
    """Engine-artifact-shaped payload for the given synthetic records."""
    cleaned = [{k: v for k, v in r.items()
                if k != "kind" and not k.startswith("_")}
               for r in records]
    return corpus(cleaned)


def write_json(tmp_path, name: str, payload) -> str:
    path = tmp_path / name
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return str(path)


def write_dblp_xml(tmp_path, name: str, records: list[dict]) -> str:
    """Minimal DBLP author-profile XML carrying per-author pids."""
    parts = ['<dblpperson name="Target" pid="1" n="%d">' % len(records)]
    for r in records:
        # engine source_key is "<record_type>:<dblp key>" (see corpus.build_papers)
        src = r["source_key"]
        if ":" in src:
            default_kind, dblp_key = src.split(":", 1)
        else:
            default_kind, dblp_key = "article", src
        kind = r.get("kind", default_kind)
        parts.append(f'<r><{kind} key="{dblp_key}">')
        for pid, nm in r.get("_dblp_authors", r["authors"]):
            parts.append(f'<author pid="{pid}">{nm}</author>')
        parts.append(f'<title>{r["title"]}</title>')
        parts.append(f'<year>{r["year"]}</year>')
        parts.append(f'</{kind}></r>')
    parts.append("</dblpperson>")
    path = tmp_path / name
    path.write_text("\n".join(parts), encoding="utf-8")
    return str(path)


def person(cid: str, name: str, role: str, *, pids: list[str] | None = None,
           names: list[str] | None = None, refs: list[str] | None = None,
           ledger: str = "", relation: str = "UNRESOLVED",
           scope: str = "CURRENT",
           identity: str = "RESOLVED") -> dict:
    entry = {
        "canonical_person_id": cid,
        "display_name": name,
        "amp_role": role,
        "identity_state": identity,
        "relation_state": relation,
        "temporal_scope": scope,
        "match_pids": pids or [],
        "match_display_names": names or [],
        "evidence_refs": refs if refs is not None else [f"05-Evidence/{cid}.md"],
    }
    if ledger:
        entry["ledger_relation"] = ledger
    return entry


def overlay(people: list[dict], *, target: str = "T") -> dict:
    return {
        "schema": "phdscout-rgi-overlay-v1",
        "target_canonical_person_id": target,
        "people": people,
    }
