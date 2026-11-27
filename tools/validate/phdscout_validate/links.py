"""Obsidian structured-link resolution for high-value structured fields.

First version only validates structured fields (Advisor.school,
Advisor.research_areas, Evidence.subject / related_subjects / conflicts_with,
Advisor.risk_evidence, Decision.advisor, Contact.advisor). It does NOT scan
every [[wiki link]] in the body.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Optional

LINK_RE = re.compile(r"^\[\[(.+?)\]\]$")

# Structured field -> directory bucket where the target is expected.
# Buckets are searched in order; the resolver falls back to a stem search.
FIELD_BUCKETS = {
    "advisor.school": ["02-Schools"],
    "advisor.research_areas": ["04-Research-Areas"],
    "evidence.subject": None,  # depends on subject_type; resolved dynamically
    "advisor.risk_evidence": ["05-Evidence"],
    "decision.advisor": ["03-Advisors"],
    "contact.advisor": ["03-Advisors"],
}


@dataclass
class Resolved:
    ok: bool
    path: Optional[str]  # repo-relative path
    target_type: Optional[str]
    reason: str


class LinkIndex:
    """In-memory index of every .md file's stem / relative path / type."""

    def __init__(self, docs_by_relpath: dict[str, object]):
        self.by_relpath: dict[str, object] = docs_by_relpath  # "dir/file.md" -> Doc
        self.by_stem: dict[str, list[tuple[str, object]]] = {}
        for rel, doc in docs_by_relpath.items():
            stem = os.path.basename(rel)[:-3]
            self.by_stem.setdefault(stem, []).append((rel, doc))

    def resolve(
        self,
        raw: str,
        *,
        type_filter: Optional[str] = None,
        allowed_dirs: Optional[list[str]] = None,
    ) -> Resolved:
        m = LINK_RE.match(raw.strip())
        if not m:
            return Resolved(False, None, None, f"not an Obsidian link: {raw!r}")
        target = m.group(1).strip()
        # Strip alias: [[path|Alias]]
        target = re.split(r"\|", target, maxsplit=1)[0].strip()
        # Strip .md extension
        if target.endswith(".md"):
            target = target[:-3]

        candidates: list[tuple[str, object]] = []

        if "/" in target or target.endswith(".md"):
            # Path form
            rel = f"{target}.md"
            if rel in self.by_relpath:
                candidates.append((rel, self.by_relpath[rel]))
        else:
            # Stem form
            for rel, doc in self.by_stem.get(target, []):
                candidates.append((rel, doc))

        # Apply directory constraint if provided.
        if allowed_dirs:
            candidates = [
                (rel, doc) for rel, doc in candidates
                if rel.split("/")[0] in allowed_dirs
            ]

        # Apply type filter.
        if type_filter:
            candidates = [
                (rel, doc) for rel, doc in candidates
                if getattr(doc, "data", {}).get("type") == type_filter
            ]

        if len(candidates) == 1:
            rel, doc = candidates[0]
            return Resolved(True, rel, doc.data.get("type"), "unique")
        if len(candidates) == 0:
            return Resolved(False, None, None, f"no file resolves for {target!r}")
        return Resolved(
            False, None, None,
            f"ambiguous: {len(candidates)} matches for {target!r}",
        )
