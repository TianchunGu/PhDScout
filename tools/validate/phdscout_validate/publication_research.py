"""Governance V1.3 Phase 6 — Publication Research Engine audit contract (static).

Deterministic structural rules for the optional `publication_research` audit
block living on a SYNTHESIS Evidence whose subject is an advisor (canonical
schema: 99-System/数据模型与字段规范.md §21):

  PR001-PR0xx  version / placement / window / counts / refs / engine_mode

Design invariants:

- Legacy Evidence WITHOUT `publication_research_version` /
  `publication_research` is fully legal -> PASS (NO MASS MIGRATION).
- When declared, the doc MUST be `type: evidence`, `evidence_mode: SYNTHESIS`
  and `subject_type: advisor`; otherwise ERROR.
- `publication_research_version` MUST equal 1.
- `publication_research` is a mapping: assessed_at (ISO YYYY-MM-DD), window
  {from_year, to_year} (int, from <= to), source_refs (non-empty list
  resolving to SOURCE Evidence), identity_evidence_refs (list resolving to
  Evidence), source_scope (nonblank string), source_record_count,
  window_record_count, attributed_record_count, excluded_record_count,
  ambiguous_record_count (ints >= 0), engine_mode
  == DETERMINISTIC_LOCAL_V1.
- Mechanical invariant: window_record_count <= source_record_count and
  attributed + excluded + ambiguous == window_record_count.
- The validator NEVER judges semantic truth: whether the advisor really
  authored a paper, whether a paper is representative / HPC / systems, venue
  quality, topic classification, author contribution - all remain Agent
  research (phdscout-publication-corpus).

Like all PhDScout validation this module is offline, deterministic and read-only.
"""

from __future__ import annotations

import re

from .links import LinkIndex
from .model import Doc, Finding, Severity

PUBLICATION_RESEARCH_VERSION = 1
ENGINE_MODE = "DETERMINISTIC_LOCAL_V1"

ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

BLOCK_KEYS = (
    "assessed_at", "window", "source_refs", "identity_evidence_refs",
    "source_scope", "source_record_count", "window_record_count",
    "attributed_record_count", "excluded_record_count",
    "ambiguous_record_count", "engine_mode",
)
WINDOW_KEYS = ("from_year", "to_year")
COUNT_KEYS = (
    "source_record_count", "window_record_count",
    "attributed_record_count", "excluded_record_count",
    "ambiguous_record_count",
)


def _f(doc: Doc, rule: str, message: str, *, severity=Severity.ERROR,
       field: str | None = None, details: dict | None = None) -> Finding:
    return Finding(rule, severity, doc.relpath, message, field=field, details=details)


def _blank(value) -> bool:
    return value is None or value == "" or value == []


def check_publication_research(doc: Doc, index: LinkIndex) -> list[Finding]:
    """Phase 6 publication_research audit contract (SYNTHESIS advisor Evidence)."""
    out: list[Finding] = []
    d = doc.data

    has_version = "publication_research_version" in d
    has_block = "publication_research" in d
    if not has_version and not has_block:
        return out

    # Placement: type=evidence, SYNTHESIS, subject_type=advisor.
    if d.get("type") != "evidence":
        out.append(_f(doc, "PR001", "publication_research requires type: evidence",
                      field="type"))
    if d.get("evidence_mode") != "SYNTHESIS":
        out.append(_f(doc, "PR002",
                      "publication_research requires evidence_mode: SYNTHESIS",
                      field="evidence_mode"))
    if d.get("subject_type") != "advisor":
        out.append(_f(doc, "PR003",
                      "publication_research requires subject_type: advisor",
                      field="subject_type"))

    if d.get("publication_research_version") != PUBLICATION_RESEARCH_VERSION:
        out.append(_f(doc, "PR004",
                      f"publication_research_version must equal "
                      f"{PUBLICATION_RESEARCH_VERSION}",
                      field="publication_research_version"))
    if not has_block:
        out.append(_f(doc, "PR005", "publication_research block is required when "
                                    "publication_research_version is declared",
                      field="publication_research"))
        return out

    block = d.get("publication_research")
    if not isinstance(block, dict):
        out.append(_f(doc, "PR006", "publication_research must be a mapping",
                      field="publication_research"))
        return out

    missing = [key for key in BLOCK_KEYS if key not in block]
    if missing:
        out.append(_f(doc, "PR007", "publication_research missing field(s)",
                      field="publication_research", details={"missing": missing}))

    # assessed_at
    assessed = block.get("assessed_at")
    if _blank(assessed):
        out.append(_f(doc, "PR008", "assessed_at must be nonblank",
                      field="publication_research.assessed_at"))
    else:
        raw = assessed.isoformat() if hasattr(assessed, "isoformat") else str(assessed)
        if not ISO_RE.fullmatch(raw):
            out.append(_f(doc, "PR009", f"illegal assessed_at: {assessed!r} "
                                        "(must be ISO YYYY-MM-DD)",
                          field="publication_research.assessed_at"))

    # window
    window = block.get("window")
    if not isinstance(window, dict):
        out.append(_f(doc, "PR010", "window must be a mapping",
                      field="publication_research.window"))
    else:
        wmissing = [k for k in WINDOW_KEYS if k not in window]
        if wmissing:
            out.append(_f(doc, "PR011", "window missing field(s)",
                          field="publication_research.window",
                          details={"missing": wmissing}))
        fy = window.get("from_year")
        ty = window.get("to_year")
        for key, val in (("from_year", fy), ("to_year", ty)):
            if not isinstance(val, int) or isinstance(val, bool):
                out.append(_f(doc, "PR012", f"{key} must be an integer",
                              field=f"publication_research.window.{key}"))
        if isinstance(fy, int) and isinstance(ty, int) and not isinstance(fy, bool) \
                and not isinstance(ty, bool) and fy > ty:
            out.append(_f(doc, "PR013", "from_year must be <= to_year",
                          field="publication_research.window"))

    # source_refs (Evidence-first; non-empty, resolve to SOURCE Evidence)
    refs = block.get("source_refs")
    if not isinstance(refs, list) or not refs:
        out.append(_f(doc, "PR014", "source_refs must be a non-empty list",
                      field="publication_research.source_refs"))
    else:
        for ref in refs:
            resolved = index.resolve(str(ref), type_filter="evidence",
                                     allowed_dirs=["05-Evidence"])
            if not resolved.ok:
                out.append(_f(doc, "PR015",
                              f"source_ref unresolvable: {ref!r}",
                              field="publication_research.source_refs"))
                continue
            source = index.by_relpath[resolved.path]
            if source.data.get("evidence_mode") == "SYNTHESIS":
                out.append(_f(doc, "PR016",
                              "source_ref must not target SYNTHESIS Evidence",
                              field="publication_research.source_refs"))

    # identity_evidence_refs (optional list resolving to Evidence)
    idrefs = block.get("identity_evidence_refs")
    if idrefs is None:
        out.append(_f(doc, "PR017", "identity_evidence_refs must be a list",
                      field="publication_research.identity_evidence_refs"))
    elif not isinstance(idrefs, list):
        out.append(_f(doc, "PR017", "identity_evidence_refs must be a list",
                      field="publication_research.identity_evidence_refs"))
    else:
        for ref in idrefs:
            resolved = index.resolve(str(ref), type_filter="evidence",
                                     allowed_dirs=["05-Evidence"])
            if not resolved.ok:
                out.append(_f(doc, "PR018",
                              f"identity_evidence_ref unresolvable: {ref!r}",
                              field="publication_research.identity_evidence_refs"))

    # source_scope
    scope = block.get("source_scope")
    if not isinstance(scope, str) or _blank(scope):
        out.append(_f(doc, "PR019", "source_scope must be a nonblank string",
                      field="publication_research.source_scope"))

    # counts
    counts: dict[str, int] = {}
    for key in COUNT_KEYS:
        val = block.get(key)
        if not isinstance(val, int) or isinstance(val, bool) or val < 0:
            out.append(_f(doc, "PR020", f"{key} must be an integer >= 0",
                          field=f"publication_research.{key}"))
        else:
            counts[key] = val

    if "source_record_count" in counts and "window_record_count" in counts:
        if counts["window_record_count"] > counts["source_record_count"]:
            out.append(_f(doc, "PR021",
                          "window_record_count must be <= source_record_count",
                          field="publication_research.window_record_count"))

    if all(k in counts for k in ("attributed_record_count",
                                 "excluded_record_count",
                                 "ambiguous_record_count")):
        s = (counts["attributed_record_count"] + counts["excluded_record_count"]
             + counts["ambiguous_record_count"])
        if s != counts.get("window_record_count"):
            out.append(_f(doc, "PR022",
                          "attributed + excluded + ambiguous must equal "
                          "window_record_count",
                          field="publication_research",
                          details={"sum": s,
                                   "window": counts.get("window_record_count")}))

    # engine_mode
    mode = block.get("engine_mode")
    if mode != ENGINE_MODE:
        out.append(_f(doc, "PR023",
                      f"engine_mode must be {ENGINE_MODE!r}",
                      field="publication_research.engine_mode"))

    return out
