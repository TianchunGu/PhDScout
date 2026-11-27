"""Governance V1.3 Phase 4 — Adaptive Deep Dive V1 (static).

Deterministic structural rules for the Adaptive research audit block living in
a Deep Dive Log (canonical schema: 99-System/数据模型与字段规范.md §19):

  AR001-AR010  block shape / version / objective / gaps / rounds / stop

Design invariants:

- No `adaptive_research` / `adaptive_research_version` on a Deep Dive Log =
  legacy/ordinary log -> PASS (NO MASS MIGRATION).
- `adaptive_research_version` MUST equal 1 when the block is declared.
- `adaptive_research` is a mapping: objective (nonblank), initial_gaps
  (non-empty list), rounds (non-empty list), stop_reason (nonblank),
  remaining_gaps (list).
- initial_gaps[] rows require axis + gap + decision_relevance; remaining_gaps[]
  rows require axis + gap. `axis` MUST be an existing canonical required or
  conditional Deep Dive axis (imported from v12 constants — never a second
  mechanical copy here; an unknown axis is the mechanical gate against dynamic
  axes).
- rounds[] rows require question_id (unique, nonblank) / axis / question /
  rationale / source_plan (non-empty list) / result_summary / evidence_refs
  (list; resolvable to 05-Evidence; SOURCE or SYNTHESIS both legal) /
  next_decision. question/rationale/result_summary/next_decision nonblank.
- NO semantic/keyword rules (no rationale length threshold, no "是否" regex,
  no "blocked" regex, no "high impact" keyword rule, no similarity, no LLM
  score). No chain-of-thought is validated structurally — storing it is an
  Agent/QA semantic violation, not something a parser can prove.

Like all PhDScout validation this module is offline, deterministic and read-only.
"""

from __future__ import annotations

from .links import LinkIndex
from .model import Doc, Finding, Severity
from .v12 import DD_CONDITIONAL_AXES, DD_REQUIRED_AXES

# Canonical fixed axes come from the V1.2 module (single mechanical source);
# this is the anti-dynamic-axis gate: any other axis name is an ERROR.
CANONICAL_AXES = frozenset(DD_REQUIRED_AXES) | frozenset(DD_CONDITIONAL_AXES)

ADAPTIVE_VERSION = 1

BLOCK_KEYS = ("objective", "initial_gaps", "rounds", "stop_reason", "remaining_gaps")
INITIAL_GAP_KEYS = ("axis", "gap", "decision_relevance")
REMAINING_GAP_KEYS = ("axis", "gap")
ROUND_KEYS = (
    "question_id", "axis", "question", "rationale", "source_plan",
    "result_summary", "evidence_refs", "next_decision",
)


def _f(doc: Doc, rule: str, message: str, *, severity=Severity.ERROR,
       field: str | None = None, details: dict | None = None) -> Finding:
    return Finding(rule, severity, doc.relpath, message, field=field, details=details)


def _blank(value) -> bool:
    return value is None or value == "" or value == []


def _is_template(doc: Doc) -> bool:
    return doc.relpath.startswith("90-Templates/")


def check_adaptive_research(doc: Doc, index: LinkIndex) -> list[Finding]:
    if doc.data.get("type") != "deep-dive-log":
        return []
    d = doc.data
    template = _is_template(doc)
    block = d.get("adaptive_research")
    version = d.get("adaptive_research_version")
    active = block not in (None, "") or version not in (None, "")
    if not active or template:
        return []
    out: list[Finding] = []

    if version != ADAPTIVE_VERSION:
        out.append(_f(doc, "AR_VERSION",
                      "adaptive_research_version must equal 1",
                      field="adaptive_research_version"))
    if not isinstance(block, dict):
        out.append(_f(doc, "AR_BLOCK_MAPPING",
                      "adaptive_research must be a mapping",
                      field="adaptive_research"))
        return out

    objective = block.get("objective")
    if _blank(objective) or not isinstance(objective, str):
        out.append(_f(doc, "AR_OBJECTIVE_BLANK",
                      "adaptive_research.objective must be a nonblank string",
                      field="adaptive_research.objective"))

    initial = block.get("initial_gaps")
    if not isinstance(initial, list):
        out.append(_f(doc, "AR_INITIAL_GAPS_TYPE",
                      "adaptive_research.initial_gaps must be a list",
                      field="adaptive_research.initial_gaps"))
    elif not initial:
        out.append(_f(doc, "AR_INITIAL_GAPS_EMPTY",
                      "adaptive_research.initial_gaps must be non-empty",
                      field="adaptive_research.initial_gaps"))
    else:
        for pos, row in enumerate(initial):
            out.extend(_check_gap(doc, row, f"adaptive_research.initial_gaps[{pos}]",
                                  require_relevance=True))

    rounds = block.get("rounds")
    qids: list[str] = []
    if not isinstance(rounds, list):
        out.append(_f(doc, "AR_ROUNDS_TYPE",
                      "adaptive_research.rounds must be a list",
                      field="adaptive_research.rounds"))
    elif not rounds:
        out.append(_f(doc, "AR_ROUNDS_EMPTY",
                      "adaptive_research.rounds must be non-empty",
                      field="adaptive_research.rounds"))
    else:
        for pos, row in enumerate(rounds):
            field = f"adaptive_research.rounds[{pos}]"
            if not isinstance(row, dict):
                out.append(_f(doc, "AR_ROUND_MAPPING",
                              "round must be a mapping", field=field))
                continue
            missing = [key for key in ROUND_KEYS if key not in row]
            if missing:
                out.append(_f(doc, "AR_ROUND_FIELD",
                              "round missing field(s)",
                              field=field, details={"missing": missing}))
            qid = row.get("question_id")
            if _blank(qid):
                out.append(_f(doc, "AR_QID_BLANK",
                              "round question_id must be nonblank", field=f"{field}.question_id"))
            elif qid in qids:
                out.append(_f(doc, "AR_QID_DUP",
                              "round question_id must be unique within the trace",
                              field=f"{field}.question_id"))
            else:
                qids.append(str(qid))
            axis = row.get("axis")
            if _blank(axis):
                out.append(_f(doc, "AR_AXIS_BLANK",
                              "round axis must be nonblank", field=f"{field}.axis"))
            elif axis not in CANONICAL_AXES:
                out.append(_f(doc, "AR_AXIS_UNKNOWN",
                              "round axis is not an existing canonical Deep Dive axis",
                              field=f"{field}.axis"))
            if _blank(row.get("question")) or not isinstance(row.get("question"), str):
                out.append(_f(doc, "AR_QUESTION_BLANK",
                              "round question must be a nonblank string",
                              field=f"{field}.question"))
            if _blank(row.get("rationale")) or not isinstance(row.get("rationale"), str):
                out.append(_f(doc, "AR_RATIONALE_BLANK",
                              "round rationale must be a nonblank string "
                              "(decision-relevant concise rationale; not chain-of-thought)",
                              field=f"{field}.rationale"))
            plan = row.get("source_plan")
            if not isinstance(plan, list):
                out.append(_f(doc, "AR_SOURCE_PLAN_TYPE",
                              "round source_plan must be a list",
                              field=f"{field}.source_plan"))
            elif not plan:
                out.append(_f(doc, "AR_SOURCE_PLAN_EMPTY",
                              "round source_plan must be non-empty",
                              field=f"{field}.source_plan"))
            if _blank(row.get("result_summary")) or not isinstance(
                    row.get("result_summary"), str):
                out.append(_f(doc, "AR_RESULT_BLANK",
                              "round result_summary must be a nonblank string",
                              field=f"{field}.result_summary"))
            if _blank(row.get("next_decision")) or not isinstance(
                    row.get("next_decision"), str):
                out.append(_f(doc, "AR_NEXT_DECISION_BLANK",
                              "round next_decision must be a nonblank string",
                              field=f"{field}.next_decision"))
            refs = row.get("evidence_refs")
            if not isinstance(refs, list):
                out.append(_f(doc, "AR_EVIDENCE_REFS_TYPE",
                              "round evidence_refs must be a list",
                              field=f"{field}.evidence_refs"))
            else:
                for ref in refs:
                    resolved = index.resolve(str(ref), type_filter="evidence",
                                             allowed_dirs=["05-Evidence"])
                    if not resolved.ok:
                        out.append(_f(doc, "AR_EVIDENCE_UNRESOLVED",
                                      f"round evidence_ref unresolvable: {ref!r} "
                                      f"({resolved.reason})",
                                      field=f"{field}.evidence_refs"))

    stop = block.get("stop_reason")
    if _blank(stop) or not isinstance(stop, str):
        out.append(_f(doc, "AR_STOP_BLANK",
                      "adaptive_research.stop_reason must be a nonblank string",
                      field="adaptive_research.stop_reason"))

    remaining = block.get("remaining_gaps")
    if not isinstance(remaining, list):
        out.append(_f(doc, "AR_REMAINING_TYPE",
                      "adaptive_research.remaining_gaps must be a list",
                      field="adaptive_research.remaining_gaps"))
    else:
        for pos, row in enumerate(remaining):
            out.extend(_check_gap(doc, row,
                                  f"adaptive_research.remaining_gaps[{pos}]",
                                  require_relevance=False))
    return out


def _check_gap(doc: Doc, row, field: str, *, require_relevance: bool) -> list[Finding]:
    out: list[Finding] = []
    if not isinstance(row, dict):
        out.append(_f(doc, "AR_GAP_MAPPING", "gap row must be a mapping", field=field))
        return out
    required = list(INITIAL_GAP_KEYS) if require_relevance else list(REMAINING_GAP_KEYS)
    missing = [key for key in required if key not in row]
    if missing:
        out.append(_f(doc, "AR_GAP_FIELD", "gap row missing field(s)",
                      field=field, details={"missing": missing}))
    axis = row.get("axis")
    if _blank(axis):
        out.append(_f(doc, "AR_AXIS_BLANK", "gap axis must be nonblank", field=f"{field}.axis"))
    elif axis not in CANONICAL_AXES:
        out.append(_f(doc, "AR_AXIS_UNKNOWN",
                      "gap axis is not an existing canonical Deep Dive axis",
                      field=f"{field}.axis"))
    if _blank(row.get("gap")) or not isinstance(row.get("gap"), str):
        out.append(_f(doc, "AR_GAP_BLANK",
                      "gap must be a nonblank string", field=f"{field}.gap"))
    if require_relevance:
        rel = row.get("decision_relevance")
        if _blank(rel) or not isinstance(rel, str):
            out.append(_f(doc, "AR_INITIAL_GAP_RELEVANCE",
                          "initial gap decision_relevance must be a nonblank string "
                          "(concise rationale; not chain-of-thought)",
                          field=f"{field}.decision_relevance"))
    return out
