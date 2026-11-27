"""Publication Research Engine V1 - read-only repository ledger comparison.

Reads the PhDScout repo (05-Evidence/*) publication_ledger rows for a target
Advisor and compares title/year overlap against a runtime corpus JSON.

READ ONLY: opens repo files for reading only; never writes, never stages,
never mutates Advisor/Evidence. "not represented" in the canonical ledger does
NOT mean "must be added" - representative/material selection stays with the
Agent (phdscout-publication-corpus).
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import yaml

from .normalize import normalize_title


class RepoCompareError(Exception):
    pass


def _load_frontmatter_yaml(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        text = fh.read()
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end < 0:
        return {}
    try:
        return yaml.safe_load(text[3:end]) or {}
    except yaml.YAMLError:
        return {}


def load_publication_ledger_rows(repo_root: str, advisor_name: str) -> list[dict]:
    """Return publication_ledger rows from Evidence whose subject resolves to
    the named advisor (match by basename without .md)."""
    rows: list[dict] = []
    evidence_dir = os.path.join(repo_root, "05-Evidence")
    if not os.path.isdir(evidence_dir):
        return rows
    for path in sorted(Path(evidence_dir).rglob("*.md")):
        data = _load_frontmatter_yaml(path)
        if not data:
            continue
        subject = str(data.get("subject") or "")
        # Match "[[学校-导师]]" or "学校-导师" basename against advisor_name.
        subject = subject.strip("[]").strip().split("|", 1)[0].rsplit("/", 1)[-1].removesuffix(".md")
        if subject != advisor_name and not subject.endswith("-" + advisor_name):
            # Also match wikilink display "[[X|林知行]]"-style? Keep simple:
            if f"-{advisor_name}" not in subject and subject != advisor_name:
                continue
        ledger = data.get("publication_ledger")
        if isinstance(ledger, list):
            rows.extend(ledger)
    return rows


def compare_corpus_with_ledger(
    ledger_rows: list[dict],
    corpus_records: list[dict],
) -> dict:
    """Compare runtime corpus (json list) with canonical ledger rows.

    Final V1 comparison semantics (P6-F7), mutually exclusive buckets:

        normalized title mismatch                -> NOT_REPRESENTED
        normalized title same + year compatible  -> OVERLAP
        normalized title same + both years known
        + years differ                           -> METADATA_MISMATCH ONLY

    `compatible year` = same year OR one side year unknown/null. Unknown years
    are never invented.

    Multiple canonical ledger candidates with the same normalized title are
    kept as a LIST (never dict-overwritten). Resolution per corpus record:
      1. exact same-year candidate        -> OVERLAP
      2. only unknown-year candidate(s)   -> OVERLAP (compatible)
      3. only conflicting known-year candidates -> METADATA_MISMATCH (no overlap)
      4. mixed / non-uniquely explainable candidates -> conservative
         METADATA_MISMATCH rows (no silent pick, no fuzzy choice)

    Returns {"ledger_total", "overlap", "not_represented",
             "metadata_mismatch_candidates"}.
    """
    ledger_entries = []
    for row in ledger_rows:
        if not isinstance(row, dict):
            continue
        title = str(row.get("title") or "")
        if not title:
            continue
        ledger_entries.append({
            "title": title,
            "title_norm": normalize_title(title),
            "year": row.get("year"),
            "venue": str(row.get("venue") or ""),
            "publication_type": row.get("publication_type"),
        })

    overlap = []
    not_represented = []
    mismatch = []
    # normalized title -> LIST of ledger candidates (P6-F7). Exact normalized
    # title is the only match rule (P6-F4); substring auto-match is removed:
    # "Fast SVD" vs "Fast SVD on GPU Architectures" never auto-overlap.
    ledger_by_norm: dict[str, list[dict]] = {}
    for le in ledger_entries:
        if le["title_norm"]:
            ledger_by_norm.setdefault(le["title_norm"], []).append(le)

    for rec in corpus_records:
        if not isinstance(rec, dict):
            continue
        title = str(rec.get("title") or "")
        year = rec.get("year")
        tn = normalize_title(title)
        cands = ledger_by_norm.get(tn) if tn else None
        if not cands:
            not_represented.append({"title": title, "year": year})
            continue
        _classify(rec_title=title, corpus_year=year, cands=cands,
                  overlap=overlap, mismatch=mismatch)
    return {
        "ledger_total": len(ledger_entries),
        "overlap": overlap,
        "not_represented": not_represented,
        "metadata_mismatch_candidates": mismatch,
    }


def _classify(rec_title: str, corpus_year, cands: list[dict],
              overlap: list, mismatch: list) -> None:
    """Deterministic single corpus-record classification (P6-F7)."""
    if corpus_year is not None:
        exact = [c for c in cands
                 if c["year"] is not None and c["year"] == corpus_year]
        if exact:
            overlap.append({"title": rec_title, "year": corpus_year,
                            "ledger_year": exact[0]["year"]})
            return
        unknown = [c for c in cands if c["year"] is None]
        conflict = [c for c in cands if c["year"] is not None]
        if unknown and not conflict:
            # Only unknown-year compatible candidate(s): title represented.
            overlap.append({"title": rec_title, "year": corpus_year,
                            "ledger_year": None})
            return
        # Only conflicting known-year candidates (rule 3) OR a mixed set that
        # cannot be uniquely explained (rule 4): report mismatch only, never
        # overlap. Every conflicting candidate is surfaced.
        for c in (conflict or unknown):
            mismatch.append({"title": rec_title, "corpus_year": corpus_year,
                             "ledger_year": c["year"]})
        return
    # Corpus year unknown: compatible with any candidate unless the candidate
    # set itself is ambiguous (multiple distinct known years).
    known_years = {c["year"] for c in cands if c["year"] is not None}
    if len(known_years) <= 1:
        first = cands[0]
        overlap.append({"title": rec_title, "year": None,
                        "ledger_year": first["year"]})
        return
    # Multiple distinct known years + unknown corpus year: cannot uniquely
    # explain which ledger row this is -> conservative mismatch rows.
    for c in cands:
        if c["year"] is not None:
            mismatch.append({"title": rec_title, "corpus_year": None,
                             "ledger_year": c["year"]})


def load_corpus_json(path: str) -> list[dict]:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        raise RepoCompareError(f"cannot read corpus json {path}: {exc}") from exc
    if isinstance(data, dict):
        data = data.get("records", [])
    if not isinstance(data, list):
        raise RepoCompareError("corpus json must be a list or {records:[...]}")
    return data
