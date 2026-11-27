"""Governance V1.3 Phase 5 — Coverage + Discovery V1 (static).

Deterministic structural rules for the optional Coverage audit contract living
on a `type: regional-scan` document (canonical schema:
99-System/数据模型与字段规范.md §20):

  COV001-COV0xx  block shape / version / assessed_at / universe / protocol /
  units / states

Design invariants:

- A legacy regional-scan WITHOUT `coverage_audit_version` / `coverage_audit`
  is fully legal -> PASS (NO MASS MIGRATION). The Phase 5 rule family only
  activates when any Phase 5 coverage field is present.
- `coverage_audit_version` MUST equal 1 when declared.
- `coverage_audit` is a mapping: universe_kind (one of DECLARED_SET /
  OPEN_WORLD), universe_description (nonblank string), search_protocol
  (non-empty list of nonblank strings), units (non-empty list), stop_reason
  (nonblank), residuals (list).
- units[] rows: unit_name (nonblank, unique in the contract), school_ref
  (blank OR resolves to a School doc), coverage_state (one of the canonical
  six), advisor_refs (list; nonblank refs resolve to Advisor docs),
  evidence_refs (list; nonblank refs resolve to 05-Evidence docs), note.
- Evidence-by-state: COVERED / PARTIAL / BLOCKED / STALE rows MUST have
  non-empty evidence_refs; NOT_STARTED may be empty; OUT_OF_SCOPE may be
  empty but requires a nonblank note.
- DECLARED_SET COMPLETE guard: when universe_kind == DECLARED_SET and
  discovery_status == COMPLETE, every non-OUT_OF_SCOPE unit must be COVERED.
- Forbidden persisted percentage keys: coverage_percent / coverage_ratio /
  coverage_probability / completeness_probability -> ERROR.
- NO brittle semantic regex, no semantic/keyword rules (this module cannot
  prove that a unit was "really" covered or that a residual is valuable).

Like all PhDScout validation this module is offline, deterministic and read-only.
"""

from __future__ import annotations

import re

from .links import LinkIndex
from .model import Doc, Finding, Severity

COVERAGE_VERSION = 1

COVERAGE_UNIVERSE_KINDS = frozenset({"DECLARED_SET", "OPEN_WORLD"})

COVERAGE_STATES = frozenset({
    "NOT_STARTED", "PARTIAL", "COVERED", "BLOCKED", "STALE", "OUT_OF_SCOPE",
})

# Research-state claims that MUST carry at least one evidence ref.
EVIDENCE_REQUIRED_STATES = frozenset({"COVERED", "PARTIAL", "BLOCKED", "STALE"})

AUDIT_KEYS = (
    "assessed_at", "universe_kind", "universe_description", "search_protocol",
    "units", "stop_reason", "residuals",
)
UNIT_KEYS = (
    "unit_name", "school_ref", "coverage_state", "advisor_refs",
    "evidence_refs", "note",
)
RESIDUAL_KEYS = ("unit_name", "gap", "next_action")

# Forbidden persisted percentage keys (canonical §20.9). Derived percentages
# may only appear in the read-only coverage report output.
FORBIDDEN_PERCENTAGE_KEYS = frozenset({
    "coverage_percent", "coverage_ratio",
    "coverage_probability", "completeness_probability",
})

# Legacy regional-scan discovery_status values the DECLARED_SET guard consults.
NONTERMINAL_COVERAGE_STATES = frozenset(
    {"NOT_STARTED", "PARTIAL", "BLOCKED", "STALE"}
)


def _f(doc: Doc, rule: str, message: str, *, severity=Severity.ERROR,
       field: str | None = None, details: dict | None = None) -> Finding:
    return Finding(rule, severity, doc.relpath, message, field=field, details=details)


def _blank(value) -> bool:
    return value is None or value == "" or value == []


def _is_blank_or_resolvable(ref, index: LinkIndex, type_filter: str,
                            allowed_dirs: list[str]) -> bool:
    if _blank(ref):
        return True
    resolved = index.resolve(str(ref), type_filter=type_filter,
                             allowed_dirs=allowed_dirs)
    return resolved.ok


def check_coverage(doc: Doc, index: LinkIndex) -> list[Finding]:
    """Phase 5 coverage audit contract (regional-scan only; canonical §20)."""
    out: list[Finding] = []
    d = doc.data

    # Template skeletons (90-Templates/) keep the coverage block blank for
    # structural documentation only; business rules never fire on them (same
    # policy as the optional verification/adaptive contracts).
    if doc.relpath.startswith("90-Templates/"):
        return out

    has_version = "coverage_audit_version" in d
    has_audit = "coverage_audit" in d
    if not has_version and not has_audit:
        # Legacy regional-scan without any Phase 5 coverage field -> PASS.
        return out

    version = d.get("coverage_audit_version")
    if version != COVERAGE_VERSION:
        out.append(_f(doc, "COV001",
                      f"coverage_audit_version must equal {COVERAGE_VERSION}",
                      field="coverage_audit_version"))
    if not has_audit:
        out.append(_f(doc, "COV002", "coverage_audit block is required when "
                                      "coverage_audit_version is declared",
                      field="coverage_audit"))
        return out

    audit = d.get("coverage_audit")
    if not isinstance(audit, dict):
        out.append(_f(doc, "COV003", "coverage_audit must be a mapping",
                      field="coverage_audit"))
        return out

    missing = [key for key in AUDIT_KEYS if key not in audit]
    if missing:
        out.append(_f(doc, "COV004", "coverage_audit missing field(s)",
                      field="coverage_audit", details={"missing": missing}))

    # assessed_at (Phase 5 closure): required + nonblank ISO when audit exists.
    # PyYAML parses unquoted YYYY-MM-DD scalars as datetime.date; normalize.
    assessed = audit.get("assessed_at")
    if assessed is None:
        out.append(_f(doc, "COV030", "coverage_audit.assessed_at is required "
                                      "(nonblank ISO YYYY-MM-DD)",
                      field="coverage_audit.assessed_at"))
    else:
        raw = assessed.isoformat() if hasattr(assessed, "isoformat") else str(assessed)
        if raw == "":
            out.append(_f(doc, "COV030", "coverage_audit.assessed_at is required "
                                          "(nonblank ISO YYYY-MM-DD)",
                          field="coverage_audit.assessed_at"))
        elif not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
            out.append(_f(doc, "COV031", f"illegal assessed_at: {assessed!r} "
                                         "(must be ISO YYYY-MM-DD)",
                          field="coverage_audit.assessed_at"))

    # universe_kind
    kind = audit.get("universe_kind")
    if _blank(kind):
        out.append(_f(doc, "COV005", "universe_kind must be nonblank",
                      field="coverage_audit.universe_kind"))
    elif kind not in COVERAGE_UNIVERSE_KINDS:
        out.append(_f(doc, "COV006", f"illegal universe_kind: {kind!r}",
                      field="coverage_audit.universe_kind"))

    # universe_description
    desc = audit.get("universe_description")
    if not isinstance(desc, str) or _blank(desc):
        out.append(_f(doc, "COV007", "universe_description must be a nonblank string",
                      field="coverage_audit.universe_description"))

    # search_protocol
    protocol = audit.get("search_protocol")
    if not isinstance(protocol, list) or not protocol:
        out.append(_f(doc, "COV008", "search_protocol must be a non-empty list",
                      field="coverage_audit.search_protocol"))
    elif any(not isinstance(item, str) or _blank(item) for item in protocol):
        out.append(_f(doc, "COV009", "search_protocol entries must be nonblank strings",
                      field="coverage_audit.search_protocol"))

    # stop_reason
    stop = audit.get("stop_reason")
    if not isinstance(stop, str) or _blank(stop):
        out.append(_f(doc, "COV010", "stop_reason must be a nonblank string",
                      field="coverage_audit.stop_reason"))

    # residuals
    residuals = audit.get("residuals")
    if residuals is None:
        out.append(_f(doc, "COV011", "residuals must be a list",
                      field="coverage_audit.residuals"))
    elif not isinstance(residuals, list):
        out.append(_f(doc, "COV011", "residuals must be a list",
                      field="coverage_audit.residuals"))
    else:
        for pos, row in enumerate(residuals):
            field = f"coverage_audit.residuals[{pos}]"
            if not isinstance(row, dict):
                out.append(_f(doc, "COV012", "residual row must be a mapping",
                              field=field))
                continue
            for key in RESIDUAL_KEYS:
                value = row.get(key)
                if not isinstance(value, str) or _blank(value):
                    out.append(_f(doc, "COV013",
                                  f"residual row {key!r} must be a nonblank string",
                                  field=f"{field}.{key}"))

    # units
    units = audit.get("units")
    if not isinstance(units, list) or not units:
        out.append(_f(doc, "COV014", "units must be a non-empty list",
                      field="coverage_audit.units"))
        return out

    seen_names: set[str] = set()
    for pos, row in enumerate(units):
        field = f"coverage_audit.units[{pos}]"
        if not isinstance(row, dict):
            out.append(_f(doc, "COV015", "unit row must be a mapping", field=field))
            continue
        for key in UNIT_KEYS:
            if key not in row:
                out.append(_f(doc, "COV016", f"unit row missing {key!r}",
                              field=field, details={"missing": key}))
        unit_name = row.get("unit_name")
        if not isinstance(unit_name, str) or _blank(unit_name):
            out.append(_f(doc, "COV017", "unit_name must be a nonblank string",
                          field=f"{field}.unit_name"))
        elif unit_name in seen_names:
            out.append(_f(doc, "COV018", f"duplicate unit_name: {unit_name!r}",
                          field=f"{field}.unit_name"))
        else:
            seen_names.add(unit_name)

        school_ref = row.get("school_ref")
        if not _is_blank_or_resolvable(school_ref, index, "school",
                                       ["02-Schools"]):
            out.append(_f(doc, "COV019", f"school_ref unresolvable: {school_ref!r}",
                          field=f"{field}.school_ref"))

        state = row.get("coverage_state")
        if state not in COVERAGE_STATES:
            out.append(_f(doc, "COV020", f"illegal coverage_state: {state!r}",
                          field=f"{field}.coverage_state"))

        advisor_refs = row.get("advisor_refs")
        if not isinstance(advisor_refs, list):
            out.append(_f(doc, "COV021", "advisor_refs must be a list",
                          field=f"{field}.advisor_refs"))
        else:
            for ref in advisor_refs:
                if _blank(ref):
                    continue
                resolved = index.resolve(str(ref), type_filter="advisor",
                                         allowed_dirs=["03-Advisors"])
                if not resolved.ok:
                    out.append(_f(doc, "COV022",
                                  f"advisor_ref unresolvable: {ref!r}",
                                  field=f"{field}.advisor_refs"))

        evidence_refs = row.get("evidence_refs")
        if not isinstance(evidence_refs, list):
            out.append(_f(doc, "COV023", "evidence_refs must be a list",
                          field=f"{field}.evidence_refs"))
        else:
            for ref in evidence_refs:
                if _blank(ref):
                    continue
                resolved = index.resolve(str(ref), type_filter="evidence",
                                         allowed_dirs=["05-Evidence"])
                if not resolved.ok:
                    out.append(_f(doc, "COV024",
                                  f"evidence_ref unresolvable: {ref!r}",
                                  field=f"{field}.evidence_refs"))

        note = row.get("note")
        if not isinstance(note, str):
            out.append(_f(doc, "COV025", "note must be a string",
                          field=f"{field}.note"))

        # Evidence-by-state gate.
        if state in EVIDENCE_REQUIRED_STATES and (
                not isinstance(evidence_refs, list) or not evidence_refs):
            out.append(_f(doc, "COV026",
                          f"{state} requires non-empty evidence_refs",
                          field=f"{field}.evidence_refs"))
        if state == "OUT_OF_SCOPE" and (not isinstance(note, str) or _blank(note)):
            out.append(_f(doc, "COV027", "OUT_OF_SCOPE requires a nonblank note",
                          field=f"{field}.note"))

    # DECLARED_SET COMPLETE guard (canonical §20.6).
    discovery_status = d.get("discovery_status")
    if kind == "DECLARED_SET" and discovery_status == "COMPLETE":
        unresolved = [row.get("unit_name")
                      for row in units
                      if isinstance(row, dict)
                      and row.get("coverage_state") in NONTERMINAL_COVERAGE_STATES]
        if unresolved:
            out.append(_f(doc, "COV028",
                          "DECLARED_SET with discovery_status COMPLETE has "
                          "non-COVERED in-scope unit(s)",
                          field="discovery_status",
                          details={"units": unresolved}))

    # Forbidden persisted percentage keys (canonical §20.9).
    present = sorted(FORBIDDEN_PERCENTAGE_KEYS.intersection(d))
    if present:
        out.append(_f(doc, "COV029",
                      "persisted coverage percentage key(s) forbidden in YAML",
                      details={"keys": present}))

    return out
