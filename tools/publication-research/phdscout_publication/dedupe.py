"""Publication Research Engine V1 - deterministic dedupe.

Rules:
- DOI exact match is the primary dedupe key.
- No-DOI records fall back to (normalized title + year).
- Records sharing a dedupe key with conflicting metadata (different year /
  different venue / different source_record_type when DOI identical) are
  reported as a metadata-conflict group and are NOT silently merged.
- NO fuzzy merge (no Levenshtein, no embedding, no LLM). A `possible_duplicate`
  report channel may be added later, but the engine never merges on similarity.

Dedupe is intentionally conservative: same author may legitimately have two
different works with the same title in different years (rare) - conflicts
surface rather than collapse.
"""

from __future__ import annotations

from .model import Record
from .normalize import normalize_title

CONFLICT_FIELDS = ("year", "venue", "source_record_type")


def dedupe_records(records: list[Record]) -> tuple[list[Record], list[list[Record]], list[list[Record]]]:
    """Return (unique_records, duplicate_groups, metadata_conflict_groups).

    duplicate_groups: records collapsed as exact duplicates (keep first).
    metadata_conflict_groups: same key but conflicting metadata -> both kept
    in unique output AND reported; not merged.
    """
    buckets: dict[tuple, list[Record]] = {}
    order: list[tuple] = []
    for rec in records:
        key = rec.dedupe_key()
        if key not in buckets:
            buckets[key] = []
            order.append(key)
        buckets[key].append(rec)

    unique: list[Record] = []
    dup_groups: list[list[Record]] = []
    conflict_groups: list[list[Record]] = []

    for key in order:
        group = buckets[key]
        if len(group) == 1:
            unique.append(group[0])
            continue
        # Determine whether members conflict on material metadata.
        conflicting = False
        base = group[0]
        for other in group[1:]:
            for f in CONFLICT_FIELDS:
                a = getattr(base, f)
                b = getattr(other, f)
                if a != b and a not in ("", None) and b not in ("", None):
                    conflicting = True
                    break
            if conflicting:
                break
        if conflicting:
            conflict_groups.append(group)
            unique.extend(group)  # keep all; never silently merge
        else:
            dup_groups.append(group)
            unique.append(group[0])  # exact duplicate; keep first deterministically
    return unique, dup_groups, conflict_groups


def title_year_key(title: str, year: int | None) -> tuple:
    """Single canonical normalized-title+year fallback key (shared with
    Record.dedupe_key). Normalization feeds dedupe (P6-F1)."""
    return ("title_year", normalize_title(title), year)
