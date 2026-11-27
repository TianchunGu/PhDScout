"""DM-1 — shared deterministic decision-support helpers (Investigation Queue +
Match Quality Report V1).

Discovery & Matching Optimization Track, DM-1. This module is the single
shared implementation of the *mechanical* state-inspection logic used by the
two read-only CLIs:

  - tools/validate/investigation_queue.py
  - tools/validate/match_quality_report.py

Design invariants (DM-1 scope freeze):

1. READ ONLY / OFFLINE / NO NETWORK / NO FILE WRITES. Nothing here ever
   mutates the repository; both CLIs print to stdout only.
2. Deterministic as-of: every date comparison is anchored on an explicit
   ``as_of`` ISO date passed by the caller. CI always passes --as-of; there is
   no dependence on the runner clock.
3. No second truth system:

   - A queue is NOT a new score. We never compute an advisor-level numeric
     "investigation score", never re-rank by score for the mandatory backlog,
     and never treat P2 as auto-promoted when the P0/P1 backlog is empty.
   - A blank score dimension stays UNKNOWN (never 0, never 3).
   - A blank blocker/veto status is NOT CLEAR.
   - Absence of a Verification Contract is NOT "everything verified".
   - A legacy Deep Dive is never silently upgraded to a typed contract.
   - A completed deterministic validator is not semantic verification.

4. Membership rules mirror the frozen canonical rules in 99-System/:

   A. MANDATORY HIGH-PRIORITY BACKLOG
      priority in {P0, P1} AND investigation_status != COMPLETE AND
      status != 排除
   B. MATERIAL REASSESSMENT / TRIGGER WATCH
      priority in {P0, P1} AND investigation_status == COMPLETE AND
      status != 排除 AND at least one material-trigger reason fires
      (reason codes below). No auto Deep Dive — rows are labelled
      REASSESSMENT_CANDIDATE only.
   C. SELECTIVE P2 POOL
      priority == P2 AND investigation_status != COMPLETE AND status != 排除.
      Display order only; explicitly NOT authorization and NOT a mandatory
      queue (NO_AUTOMATIC_P2_PROMOTION).
   D. COVERAGE / DISCOVERY RESIDUALS
      read-only surface of Phase 5 regional coverage audits: in-scope units in
      PARTIAL / BLOCKED / STALE / NOT_STARTED plus explicit audit residuals[].
      DM-1 never modifies coverage state.

Reason codes (frozen, small enum):

  P0_INCOMPLETE                     priority P0, investigation != COMPLETE
  P1_INCOMPLETE                     priority P1, investigation != COMPLETE
  NEXT_ACTION_DUE                   next_action_date nonblank and <= as_of
  LAST_CHECK_STALE                  last_checked blank or older than 30 days
  PROFILE_VERSION_STALE             score_profile_version != current Profile
  HARD_BLOCKER_UNRESOLVED           hard_blocker_status == UNRESOLVED
  VETO_RISK_UNRESOLVED              veto_risk_status == UNRESOLVED
  LOW_SCORE_CONFIDENCE              score_confidence == low (scored advisors)
  IMPORTANT_SCORE_DIMENSION_UNKNOWN scored advisor has a blank dimension whose
                                    canonical weight >= 10
  LEGACY_DEEP_DIVE_ONLY             COMPLETE but only legacy deep-dive artifact
                                    (no typed Deep Dive Log)
  TYPED_DEEP_DIVE_INCOMPLETE        latest typed Deep Dive Log is not terminal
  SELECTIVE_P2                      P2 selective expansion pool member
  COVERAGE_RESIDUAL                 coverage/discovery residual unit

Staleness reuses the existing Dashboard rule: last_checked older than 30 days
(relative to as_of) is a stale signal. No new 21/45/60-day thresholds.
"Important" score dimensions are the canonical dimensions whose frozen weight
is >= 10 (research_fit 20, admission 20, research_strength 15, platform 10,
mentoring 10, graduation_safety 10); funding/location/career (5 each) are
minor and never fire IMPORTANT_SCORE_DIMENSION_UNKNOWN on their own.

Typed Deep Dive detection is STRUCTURAL (type: deep-dive-log + advisor
relation resolved through the LinkIndex), exactly like the validator's
check_completion_consistency. Legacy-only classification uses the governed
legacy deep-dive evidence naming marker "_深度调查" on advisor-linked legacy
Evidence (the same display convention the Dashboard already documents); it is
a *classification marker*, never a source of typed facts, and legacy logs
without frontmatter cannot be linked reliably so they are not used.

The module intentionally does NOT reimplement the full validator; it reuses
phdscout_validate.frontmatter / links / model / v12 helpers.
"""

from __future__ import annotations

import datetime
import os
import re
from dataclasses import dataclass, field
from typing import Optional

from .frontmatter import load_all_markdown
from .links import LinkIndex
from .model import Doc, SCORE_DIMENSIONS, SCORE_WEIGHTS
from .runner import ENTITY_SUBDIRS
from .v12 import DD_NONTERMINAL_STATES, deep_dive_terminal

# ---------------------------------------------------------------------------
# Frozen derived constants (DM-1)
# ---------------------------------------------------------------------------

STALE_DAYS = 30

# Dimensions whose blank state is "important" for a scored advisor (weight>=10).
IMPORTANT_MIN_WEIGHT = 10
IMPORTANT_DIMENSIONS = tuple(
    d for d in SCORE_DIMENSIONS if SCORE_WEIGHTS[d] >= IMPORTANT_MIN_WEIGHT
)

QUEUE_CLASS_MANDATORY = "MANDATORY"
QUEUE_CLASS_REASSESSMENT = "REASSESSMENT"
QUEUE_CLASS_SELECTIVE_P2 = "SELECTIVE_P2"
QUEUE_CLASS_COVERAGE_RESIDUAL = "COVERAGE_RESIDUAL"

PRIORITY_RANK = {"P0": 0, "P1": 1, "P2": 2, "P3": 3, "PX": 4}
CONFIDENCE_RANK = {"high": 0, "medium": 1, "low": 2, "": 3}

REASON_CODES = frozenset({
    "P0_INCOMPLETE", "P1_INCOMPLETE", "NEXT_ACTION_DUE", "LAST_CHECK_STALE",
    "PROFILE_VERSION_STALE", "HARD_BLOCKER_UNRESOLVED",
    "VETO_RISK_UNRESOLVED", "LOW_SCORE_CONFIDENCE",
    "IMPORTANT_SCORE_DIMENSION_UNKNOWN", "LEGACY_DEEP_DIVE_ONLY",
    "TYPED_DEEP_DIVE_INCOMPLETE", "SELECTIVE_P2", "COVERAGE_RESIDUAL",
})

# Deterministic display order for reason codes (never derived from set
# iteration — hash randomization must not change output).
REASON_CODE_ORDER = (
    "P0_INCOMPLETE", "P1_INCOMPLETE", "NEXT_ACTION_DUE", "LAST_CHECK_STALE",
    "PROFILE_VERSION_STALE", "HARD_BLOCKER_UNRESOLVED",
    "VETO_RISK_UNRESOLVED", "LOW_SCORE_CONFIDENCE",
    "IMPORTANT_SCORE_DIMENSION_UNKNOWN", "LEGACY_DEEP_DIVE_ONLY",
    "TYPED_DEEP_DIVE_INCOMPLETE", "SELECTIVE_P2", "COVERAGE_RESIDUAL",
)

# Coverage states that surface as discovery residuals in section D.
RESIDUAL_COVERAGE_STATES = frozenset(
    {"PARTIAL", "BLOCKED", "STALE", "NOT_STARTED"}
)

# Legacy deep-dive Evidence naming marker (governed legacy artifact suffix,
# documented in the Dashboard read-model; classification only).
LEGACY_DEEP_DIVE_MARKER = "_深度调查"

# Mapping canonical typed-ledger dimension -> Evidence YAML key.
LEDGER_KEYS = {
    "admission": "admission_ledger",
    "project": "project_ledger",
    "mentoring": "mentoring_ledger",
    "publication": "publication_ledger",
    "platform": "platform_ledger",
}
LEDGER_LABELS = {
    "admission": "Admission",
    "project": "Project/Funding",
    "mentoring": "Mentoring",
    "publication": "Publication",
    "platform": "Platform",
}

VERIFICATION_STATUS_ORDER = ("CONFIRMED", "CORRECTED", "CONFLICT", "UNRESOLVED")

PROFILE_BINDING_CURRENT = "CURRENT"
PROFILE_BINDING_STALE = "STALE"
PROFILE_BINDING_UNRECORDED = "UNRECORDED"

LEDGER_PRESENT = "PRESENT"
LEDGER_ABSENT = "ABSENT"
LEDGER_LEGACY_ONLY = "LEGACY_ONLY"
LEDGER_NOT_DERIVABLE = "NOT_DETERMINISTICALLY_DERIVABLE"

# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------


def _s(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.isoformat()
    return str(value).strip()


def _blank(value) -> bool:
    return value is None or _s(value) == ""


def parse_iso(value) -> Optional[datetime.date]:
    """Return a date for a YYYY-MM-DD value (str or date), else None."""
    s = _s(value)
    if len(s) != 10 or s[4] != "-" or s[7] != "-":
        return None
    try:
        return datetime.date.fromisoformat(s)
    except ValueError:
        return None


def iso_str(value) -> str:
    d = parse_iso(value)
    return d.isoformat() if d else ""


def resolve_advisor_ref(ref, index: LinkIndex) -> Optional[str]:
    """Resolve an Obsidian link to an advisor doc relpath, else None."""
    if _blank(ref):
        return None
    r = index.resolve(str(ref), type_filter="advisor",
                      allowed_dirs=["03-Advisors"])
    return r.path if r.ok else None


def split_name_display(advisor_doc: Doc) -> str:
    """Deterministic display name: 学校-姓名 (fall back to file stem)."""
    data = advisor_doc.data
    school = _s(data.get("school"))
    name = _s(data.get("name"))
    if school and name:
        return f"{school}-{name}"
    stem = os.path.basename(advisor_doc.relpath)
    if stem.endswith(".md"):
        stem = stem[:-3]
    return stem


# ---------------------------------------------------------------------------
# Repository context
# ---------------------------------------------------------------------------


@dataclass
class Context:
    repo: str
    by_rel: dict
    index: LinkIndex
    advisors: list = field(default_factory=list)
    profile_version: Optional[str] = None
    profile_as_of: Optional[str] = None
    profile_path: Optional[str] = None
    typed_logs: list = field(default_factory=list)
    evidences: list = field(default_factory=list)
    scans: list = field(default_factory=list)

    def advisor_doc(self, relpath: str) -> Optional[Doc]:
        return self.by_rel.get(relpath)


def _profile_info(docs: list[Doc]) -> tuple[Optional[str], Optional[str], Optional[str]]:
    # The canonical Profile doc lives under 01-Profile/ (博士申请画像.md) and
    # historically does not declare `type: profile`; detect by location.
    ordered = sorted(docs, key=lambda d: d.relpath)
    for doc in ordered:
        data = doc.data
        if doc.relpath.startswith("01-Profile/"):
            if "profile_version" in data or data.get("type") == "profile":
                return (_s(data.get("profile_version")) or None,
                        iso_str(data.get("as_of")) or None,
                        doc.relpath)
        elif data.get("type") == "profile":
            return (_s(data.get("profile_version")) or None,
                    iso_str(data.get("as_of")) or None,
                    doc.relpath)
    return None, None, None


def load_context(repo: str) -> Context:
    repo = os.path.abspath(repo)
    docs = load_all_markdown(repo, list(ENTITY_SUBDIRS))
    by_rel = {d.relpath: d for d in docs if d.has_frontmatter}
    index = LinkIndex(by_rel)
    advisors = sorted(
        (d for d in by_rel.values()
         if d.data.get("type") == "advisor"
         and not d.relpath.startswith("90-Templates/")),
        key=lambda d: d.relpath,
    )
    typed_logs = sorted(
        (d for d in by_rel.values()
         if d.data.get("type") == "deep-dive-log"
         and not d.relpath.startswith("90-Templates/")),
        key=lambda d: d.relpath,
    )
    evidences = sorted(
        (d for d in by_rel.values()
         if d.data.get("type") == "evidence"
         and not d.relpath.startswith("90-Templates/")),
        key=lambda d: d.relpath,
    )
    scans = sorted(
        (d for d in by_rel.values()
         if d.data.get("type") == "regional-scan"
         and "coverage_audit" in (d.data or {})
         and not d.relpath.startswith("90-Templates/")),
        key=lambda d: d.relpath,
    )
    pv, pa, pp = _profile_info(docs)
    return Context(repo=repo, by_rel=by_rel, index=index, advisors=advisors,
                   profile_version=pv, profile_as_of=pa, profile_path=pp,
                   typed_logs=typed_logs, evidences=evidences, scans=scans)


# ---------------------------------------------------------------------------
# Advisor relations
# ---------------------------------------------------------------------------


def advisor_typed_logs(ctx: Context, advisor_relpath: str) -> list[Doc]:
    """Typed Deep Dive Logs whose `advisor` relation resolves to the advisor."""
    out = []
    for log in ctx.typed_logs:
        if resolve_advisor_ref(log.data.get("advisor"), ctx.index) == advisor_relpath:
            out.append(log)
    out.sort(key=lambda l: (iso_str(l.data.get("assessed_at")), l.relpath))
    return out


def latest_typed_log(ctx: Context, advisor_relpath: str) -> Optional[Doc]:
    """Latest typed Deep Dive Log (assessed_at DESC, relpath ASC tie-break),
    matching the validator's latest-contract selection."""
    logs = advisor_typed_logs(ctx, advisor_relpath)
    if not logs:
        return None
    latest_assessed_at = max(iso_str(l.data.get("assessed_at")) for l in logs)
    same_day = [
        log for log in logs
        if iso_str(log.data.get("assessed_at")) == latest_assessed_at
    ]
    return min(same_day, key=lambda log: log.relpath)


def advisor_linked_evidence(ctx: Context, advisor_relpath: str) -> list[Doc]:
    """Evidence deterministically linked to an advisor via subject
    (subject_type == advisor) or related_subjects resolution."""
    out = []
    for ev in ctx.evidences:
        data = ev.data
        subject = data.get("subject")
        subject_type = _s(data.get("subject_type"))
        if subject and subject_type == "advisor":
            if resolve_advisor_ref(subject, ctx.index) == advisor_relpath:
                out.append(ev)
                continue
        for rs in (data.get("related_subjects") or []):
            if resolve_advisor_ref(rs, ctx.index) == advisor_relpath:
                out.append(ev)
                break
    out.sort(key=lambda e: e.relpath)
    return out


def advisor_has_legacy_deep_dive(ctx: Context, advisor_relpath: str) -> bool:
    """Legacy deep-dive artifact present: an advisor-linked legacy Evidence
    whose filename carries the governed legacy marker. Classification only."""
    for ev in advisor_linked_evidence(ctx, advisor_relpath):
        name = os.path.basename(ev.relpath)
        if _blank(ev.data.get("evidence_mode")) and \
                LEGACY_DEEP_DIVE_MARKER in name:
            return True
    return False


@dataclass
class DeepDiveInfo:
    mode: str            # TYPED | LEGACY | NONE
    latest_path: Optional[str] = None
    assessed_at: str = ""
    terminal: Optional[bool] = None
    nonterminal_axes: list = field(default_factory=list)
    contract_paths: list = field(default_factory=list)


def deep_dive_info(ctx: Context, advisor_relpath: str) -> DeepDiveInfo:
    """Mechanical Deep Dive coverage classification.

    - mode == TYPED when a typed Deep Dive Log is linked; terminal and
      nonterminal axes come from the LATEST typed log only (same selection as
      the validator's latest-contract rule).
    - mode == LEGACY when no typed log exists but a legacy deep-dive Evidence
      marker is present.
    - mode == NONE otherwise. NO_DEEP_DIVE / legacy are never upgraded to a
      typed contract.
    """
    logs = advisor_typed_logs(ctx, advisor_relpath)
    latest = latest_typed_log(ctx, advisor_relpath)
    if latest is not None:
        axes = latest.data.get("axes")
        nonterm: list[str] = []
        if isinstance(axes, dict):
            for axis, row in axes.items():
                if isinstance(row, dict) and row.get("state") in DD_NONTERMINAL_STATES:
                    nonterm.append(axis)
            nonterm.sort()
        return DeepDiveInfo(
            mode="TYPED",
            latest_path=latest.relpath,
            assessed_at=iso_str(latest.data.get("assessed_at")),
            terminal=deep_dive_terminal(latest),
            nonterminal_axes=nonterm,
            contract_paths=[l.relpath for l in logs],
        )
    if advisor_has_legacy_deep_dive(ctx, advisor_relpath):
        return DeepDiveInfo(mode="LEGACY")
    return DeepDiveInfo(mode="NONE")


def linked_evidence_currentness(ctx: Context, advisor_relpath: str) -> tuple[str, int]:
    """Latest retrieved_at across advisor-linked Evidence (deterministic max)."""
    latest = ""
    count = 0
    for ev in advisor_linked_evidence(ctx, advisor_relpath):
        count += 1
        ra = iso_str(ev.data.get("retrieved_at"))
        if ra and ra > latest:
            latest = ra
    return latest, count


# ---------------------------------------------------------------------------
# Score / risk helpers
# ---------------------------------------------------------------------------


def score_dimension_states(advisor_doc: Doc) -> list[dict]:
    """Per-dimension KNOWN/UNKNOWN state for the nine canonical dimensions."""
    rows = []
    for dim in SCORE_DIMENSIONS:
        raw = advisor_doc.data.get(dim)
        known = not _blank(raw)
        rows.append({
            "dimension": dim,
            "label": dim.replace("score_", ""),
            "value": raw if known else None,
            "state": "KNOWN" if known else "UNKNOWN",
            "weight": SCORE_WEIGHTS[dim],
        })
    return rows


def profile_binding(advisor_doc: Doc, ctx: Context) -> dict:
    """Mechanical Profile binding: CURRENT / STALE / UNRECORDED.

    - CURRENT: advisor.score_profile_version == current profile_version.
    - STALE:   score_profile_version recorded and different from current.
    - UNRECORDED: score_profile_version blank (score may still exist).
    """
    current = _s(ctx.profile_version)
    recorded = _s(advisor_doc.data.get("score_profile_version"))
    if recorded == current and recorded != "":
        state = PROFILE_BINDING_CURRENT
    elif recorded != "":
        state = PROFILE_BINDING_STALE
    else:
        state = PROFILE_BINDING_UNRECORDED
    return {
        "current_profile_version": current,
        "score_profile_version": recorded,
        "score_as_of": iso_str(advisor_doc.data.get("score_as_of")),
        "state": state,
    }


def _important_unknown(advisor_doc: Doc) -> list[str]:
    return [d for d in IMPORTANT_DIMENSIONS
            if _blank(advisor_doc.data.get(d))]


def advisor_reason_codes(advisor_doc: Doc, ctx: Context, as_of: datetime.date,
                         *, section: str) -> list[str]:
    """Deterministic derived reason codes for one advisor row.

    ``section`` is the queue class the row was assigned to
    (MANDATORY / REASSESSMENT / SELECTIVE_P2); membership-class codes are
    added by the queue builder, not here. This function returns the generic
    quality/risk/trigger reasons only.
    """
    codes: list[str] = []
    data = advisor_doc.data

    nad = parse_iso(data.get("next_action_date"))
    if nad is not None and nad <= as_of:
        codes.append("NEXT_ACTION_DUE")

    lc = parse_iso(data.get("last_checked"))
    if lc is None or lc < as_of - datetime.timedelta(days=STALE_DAYS):
        codes.append("LAST_CHECK_STALE")

    recorded = _s(data.get("score_profile_version"))
    if recorded != "" and recorded != _s(ctx.profile_version):
        codes.append("PROFILE_VERSION_STALE")

    if data.get("hard_blocker_status") == "UNRESOLVED":
        codes.append("HARD_BLOCKER_UNRESOLVED")
    if data.get("veto_risk_status") == "UNRESOLVED":
        codes.append("VETO_RISK_UNRESOLVED")

    # Quality codes only fire for advisors that were formally scored, so that
    # an untouched 待初筛 advisor (no score at all) is not noise-flagged.
    scored = not _blank(data.get("score_total"))
    if scored and data.get("score_confidence") == "low":
        codes.append("LOW_SCORE_CONFIDENCE")
    if scored and _important_unknown(advisor_doc):
        codes.append("IMPORTANT_SCORE_DIMENSION_UNKNOWN")

    inv = _s(data.get("investigation_status"))
    dd = deep_dive_info(ctx, advisor_doc.relpath)
    if section == QUEUE_CLASS_REASSESSMENT or inv == "COMPLETE":
        if dd.mode == "TYPED" and not dd.terminal:
            codes.append("TYPED_DEEP_DIVE_INCOMPLETE")
        elif dd.mode == "LEGACY":
            codes.append("LEGACY_DEEP_DIVE_ONLY")

    # Deduplicate while preserving the canonical ordering below.
    return [c for c in REASON_CODE_ORDER if c in codes]


def reason_summary(codes: list[str], data: dict) -> str:
    """Short deterministic human summary of the reason codes."""
    bits = []
    if "P0_INCOMPLETE" in codes:
        bits.append("P0 investigation incomplete")
    if "P1_INCOMPLETE" in codes:
        bits.append("P1 investigation incomplete")
    if "NEXT_ACTION_DUE" in codes:
        bits.append(f"next action due (by as-of)")
    if "LAST_CHECK_STALE" in codes:
        bits.append("last_checked stale (>30 days or blank)")
    if "PROFILE_VERSION_STALE" in codes:
        bits.append("score bound to older Profile version")
    if "HARD_BLOCKER_UNRESOLVED" in codes:
        bits.append("hard blocker UNRESOLVED")
    if "VETO_RISK_UNRESOLVED" in codes:
        bits.append("veto risk UNRESOLVED")
    if "LOW_SCORE_CONFIDENCE" in codes:
        bits.append("score confidence low")
    if "IMPORTANT_SCORE_DIMENSION_UNKNOWN" in codes:
        bits.append("blank important score dimension(s)")
    if "LEGACY_DEEP_DIVE_ONLY" in codes:
        bits.append("only legacy deep-dive evidence (no typed contract)")
    if "TYPED_DEEP_DIVE_INCOMPLETE" in codes:
        bits.append("latest typed Deep Dive Log not terminal")
    if "SELECTIVE_P2" in codes:
        bits.append("selective P2 expansion pool (not mandatory)")
    if "COVERAGE_RESIDUAL" in codes:
        bits.append("coverage/discovery residual")
    return "; ".join(bits) if bits else "no derived trigger"


# ---------------------------------------------------------------------------
# Verification aggregates
# ---------------------------------------------------------------------------


def verification_aggregate(ctx: Context, advisor_relpath: str) -> dict:
    """Mechanical claim counts across the advisor's typed Deep Dive Logs.

    Every valid claim row is one occurrence. ``claim_id`` is only guaranteed
    unique inside one Log, so it must never be used as a cross-Log identity.
    Entries retain ``log_path`` for occurrence-level traceability.
    """
    logs = advisor_typed_logs(ctx, advisor_relpath)
    counts = {s: 0 for s in VERIFICATION_STATUS_ORDER}
    unresolved: list[dict] = []
    conflicts: list[dict] = []
    total = 0

    def log_order(item: Doc) -> tuple:
        assessed_at = parse_iso(item.data.get("assessed_at"))
        return (
            -assessed_at.toordinal() if assessed_at else float("inf"),
            item.relpath,
        )

    for log in sorted(
            logs,
            key=log_order):
        contract = log.data.get("verification_contract")
        if not isinstance(contract, dict):
            continue
        claims = contract.get("claims") or []
        if not isinstance(claims, list):
            continue
        for claim in claims:
            if not isinstance(claim, dict):
                continue
            cid = _s(claim.get("claim_id"))
            recon = claim.get("reconciliation")
            status = _s(recon.get("status")) if isinstance(recon, dict) else ""
            if status not in counts:
                status = ""
            if status:
                total += 1
                counts[status] += 1
                entry = {
                    "claim_id": cid or "",
                    "log_path": log.relpath,
                    "claim_class": _s(claim.get("claim_class")),
                    "claim_question": _s(claim.get("claim_question")),
                }
                if status == "UNRESOLVED":
                    unresolved.append(entry)
                elif status == "CONFLICT":
                    conflicts.append(entry)
    return {
        "present": any(counts.values()),
        "claim_count": total,
        "counts": counts,
        "unresolved": unresolved,
        "conflicts": conflicts,
    }


# ---------------------------------------------------------------------------
# Typed ledger presence (conservative)
# ---------------------------------------------------------------------------


def ledger_presence(ctx: Context, advisor_relpath: str) -> dict:
    """Per-dimension typed ledger presence over advisor-linked Evidence.

    Only advisor-linked Evidence carries weight (association is resolved
    structurally through subject / related_subjects). Typed evidence means
    evidence_mode is declared. Per dimension:

      PRESENT       at least one linked typed Evidence carries the ledger key
      LEGACY_ONLY   no typed carrier exists, but a legacy carrier does
      ABSENT        linked Evidence exists, but none carries the key
      NOT_DETERMINISTICALLY_DERIVABLE   no linked Evidence at all

    Never inferred from filenames or body prose.
    """
    linked = advisor_linked_evidence(ctx, advisor_relpath)
    typed_evs = [e for e in linked if not _blank(e.data.get("evidence_mode"))]
    legacy_evs = [e for e in linked if _blank(e.data.get("evidence_mode"))]
    out = {}
    for dim, key in LEDGER_KEYS.items():
        typed_carriers = [e for e in typed_evs
                          if not _blank(e.data.get(key))]
        legacy_carriers = [e for e in legacy_evs
                           if not _blank(e.data.get(key))]
        if typed_carriers:
            state = LEDGER_PRESENT
        elif legacy_carriers:
            state = LEDGER_LEGACY_ONLY
        elif linked:
            state = LEDGER_ABSENT
        else:
            state = LEDGER_NOT_DERIVABLE
        out[dim] = {
            "label": LEDGER_LABELS[dim],
            "ledger_key": key,
            "state": state,
            "carrier_count": len(typed_carriers) + len(legacy_carriers),
            "typed_carrier_count": len(typed_carriers),
            "legacy_carrier_count": len(legacy_carriers),
        }
    return {
        "dimensions": out,
        "linked_typed_evidence": len(typed_evs),
        "linked_legacy_evidence": len(legacy_evs),
        "total_linked_evidence": len(linked),
    }


# ---------------------------------------------------------------------------
# Coverage residuals (read-only surface)
# ---------------------------------------------------------------------------


def coverage_residuals(ctx: Context) -> list[dict]:
    """Read-only residuals from Phase 5 coverage audits.

    For every regional-scan carrying a coverage_audit contract we surface:
      - in-scope units whose coverage_state is PARTIAL / BLOCKED / STALE /
        NOT_STARTED, and
      - explicit residual entries from the audit residuals[] block.
    Nothing is modified. A DECLARED_SET fully COVERED scan simply produces no
    unit-level residual.
    """
    out = []
    for scan in ctx.scans:
        d = scan.data
        audit = d.get("coverage_audit") or {}
        units = audit.get("units") or []
        residual_rows = audit.get("residuals") or []
        scan_entry = {
            "path": scan.relpath,
            "name": _s(d.get("name")) or scan.relpath,
            "province": _s(d.get("province")),
            "discovery_status": _s(d.get("discovery_status")),
            "universe_kind": _s(audit.get("universe_kind")),
            "assessed_at": iso_str(audit.get("assessed_at")),
            "unit_residuals": [],
            "explicit_residuals": [],
        }
        for row in units:
            if not isinstance(row, dict):
                continue
            state = row.get("coverage_state")
            if state in RESIDUAL_COVERAGE_STATES:
                scan_entry["unit_residuals"].append({
                    "unit_name": _s(row.get("unit_name")),
                    "state": _s(state),
                    "note": _s(row.get("note")),
                })
        for row in residual_rows:
            if not isinstance(row, dict):
                continue
            scan_entry["explicit_residuals"].append({
                "unit_name": _s(row.get("unit_name")),
                "gap": _s(row.get("gap")),
                "next_action": _s(row.get("next_action")),
            })
        out.append(scan_entry)
    return out


# ---------------------------------------------------------------------------
# Investigation Queue builder
# ---------------------------------------------------------------------------


def _score_display(advisor_doc: Doc) -> str:
    raw = advisor_doc.data.get("score_total")
    if raw is None:
        return ""
    return str(raw)


def _advisor_row(advisor_doc: Doc, ctx: Context, as_of: datetime.date,
                 queue_class: str, extra_codes: list[str]) -> dict:
    data = advisor_doc.data
    codes = advisor_reason_codes(advisor_doc, ctx, as_of,
                                 section=queue_class)
    for code in extra_codes:
        if code not in codes:
            codes.append(code)
    inv = _s(data.get("investigation_status"))
    return {
        "advisor": split_name_display(advisor_doc),
        "advisor_path": advisor_doc.relpath,
        "school": _s(data.get("school")),
        "priority": _s(data.get("priority")),
        "status": _s(data.get("status")),
        "investigation_status": inv,
        "score_total": _score_display(advisor_doc),
        "score_confidence": _s(data.get("score_confidence")),
        "last_checked": iso_str(data.get("last_checked")),
        "next_action_date": iso_str(data.get("next_action_date")),
        "queue_class": queue_class,
        "reason_codes": codes,
        "reason_summary": reason_summary(codes, data),
    }


def _sort_mandatory_reassessment(rows: list[dict]) -> list[dict]:
    """Deterministic order: priority (P0 then P1), due next action first,
    unresolved blocker/veto first, older last_checked first, path tie-break.
    Score is deliberately NOT part of the sort key."""
    def key(row):
        lc = row["last_checked"] or "9999-99-99"
        return (
            PRIORITY_RANK.get(row["priority"], 99),
            0 if "NEXT_ACTION_DUE" in row["reason_codes"] else 1,
            0 if ("HARD_BLOCKER_UNRESOLVED" in row["reason_codes"] or
                  "VETO_RISK_UNRESOLVED" in row["reason_codes"]) else 1,
            lc,
            row["advisor_path"],
        )
    return sorted(rows, key=key)


def _sort_selective_p2(rows: list[dict]) -> list[dict]:
    """DISPLAY ORDER ONLY for the P2 selective pool: confidence high -> medium
    -> low -> blank, then score_total desc (blank last), then last_checked
    desc, then path. Explicitly not authorization to investigate."""
    def key(row):
        conf = CONFIDENCE_RANK.get(row["score_confidence"], 3)
        score_raw = row["score_total"]
        score_key = -int(score_raw) if str(score_raw).isdigit() else float("inf")
        checked = parse_iso(row["last_checked"])
        checked_key = -checked.toordinal() if checked else float("inf")
        return (conf, score_key, checked_key, row["advisor_path"])
    return sorted(rows, key=key)


def build_queue(ctx: Context, as_of: datetime.date) -> dict:
    """Build the four-section Investigation Queue as a plain dict tree.

    Read-only: operates entirely on the parsed in-memory snapshot."""
    mandatory: list[dict] = []
    reassessment: list[dict] = []
    selective_p2: list[dict] = []

    for advisor_doc in ctx.advisors:
        data = advisor_doc.data
        priority = _s(data.get("priority"))
        inv = _s(data.get("investigation_status"))
        status = _s(data.get("status"))
        if status == "排除":
            continue
        if priority in ("P0", "P1") and inv != "COMPLETE":
            code = "P0_INCOMPLETE" if priority == "P0" else "P1_INCOMPLETE"
            mandatory.append(_advisor_row(
                advisor_doc, ctx, as_of, QUEUE_CLASS_MANDATORY, [code]))
        elif priority in ("P0", "P1") and inv == "COMPLETE":
            row = _advisor_row(advisor_doc, ctx, as_of,
                               QUEUE_CLASS_REASSESSMENT, [])
            material = {"NEXT_ACTION_DUE", "PROFILE_VERSION_STALE",
                        "LAST_CHECK_STALE", "HARD_BLOCKER_UNRESOLVED",
                        "VETO_RISK_UNRESOLVED", "LOW_SCORE_CONFIDENCE",
                        "IMPORTANT_SCORE_DIMENSION_UNKNOWN",
                        "LEGACY_DEEP_DIVE_ONLY",
                        "TYPED_DEEP_DIVE_INCOMPLETE"}
            if material.intersection(row["reason_codes"]):
                reassessment.append(row)
        elif priority == "P2" and inv != "COMPLETE":
            selective_p2.append(_advisor_row(
                advisor_doc, ctx, as_of, QUEUE_CLASS_SELECTIVE_P2,
                ["SELECTIVE_P2"]))

    mandatory = _sort_mandatory_reassessment(mandatory)
    reassessment = _sort_mandatory_reassessment(reassessment)
    selective_p2 = _sort_selective_p2(selective_p2)
    coverage_scans = coverage_residuals(ctx)
    residual_rows = sum(
        len(s["unit_residuals"]) + len(s["explicit_residuals"])
        for s in coverage_scans)

    return {
        "as_of": as_of.isoformat(),
        "sections": {
            "A_MANDATORY": {
                "queue_class": QUEUE_CLASS_MANDATORY,
                "count": len(mandatory),
                "rows": mandatory,
            },
            "B_REASSESSMENT": {
                "queue_class": QUEUE_CLASS_REASSESSMENT,
                "count": len(reassessment),
                "rows": reassessment,
            },
            "C_SELECTIVE_P2": {
                "queue_class": QUEUE_CLASS_SELECTIVE_P2,
                "count": len(selective_p2),
                "rows": selective_p2,
            },
            "D_COVERAGE_RESIDUALS": {
                "queue_class": QUEUE_CLASS_COVERAGE_RESIDUAL,
                "count": residual_rows,
                "scans": coverage_scans,
            },
        },
        # Global policy invariant: P2 remains selective regardless of whether
        # the mandatory P0/P1 backlog is empty or non-empty.
        "no_automatic_p2_promotion": True,
    }


# ---------------------------------------------------------------------------
# Match Quality Report builder
# ---------------------------------------------------------------------------

# Canonical display order of the quality-flag vocabulary.
QUALITY_FLAG_ORDER = (
    "PROFILE_STALE", "INCOMPLETE_DEEP_DIVE", "LEGACY_DEEP_DIVE_ONLY",
    "IMPORTANT_UNKNOWN_SCORE_DIMENSIONS", "HIGH_IMPACT_UNRESOLVED",
    "HIGH_IMPACT_CONFLICT", "HARD_BLOCKER_UNRESOLVED",
    "VETO_RISK_UNRESOLVED", "NEXT_ACTION_DUE", "LOW_CONFIDENCE",
)

CURRENTNESS_FLAG_ORDER = ("ADVISOR_STALE", "SCORE_PROFILE_STALE",
                          "NEXT_ACTION_DUE")


def _deep_dive_status(dd: DeepDiveInfo) -> str:
    if dd.mode == "TYPED":
        return "TYPED_COMPLETE" if dd.terminal else "TYPED_INCOMPLETE"
    if dd.mode == "LEGACY":
        return "LEGACY_ONLY"
    return "NO_DEEP_DIVE"


def _mechanical_gaps(advisor_doc: Doc, as_of: datetime.date,
                     binding: dict, dd: DeepDiveInfo,
                     verification: dict) -> list[str]:
    gaps: list[str] = []
    for dim, row in enumerate(score_dimension_states(advisor_doc)):
        if row["state"] == "UNKNOWN":
            gaps.append(f"score dimension blank: {row['label']}")
    for axis in dd.nonterminal_axes:
        gaps.append(f"Deep Dive axis nonterminal: {axis}")
    if verification["counts"].get("CONFLICT", 0) > 0:
        gaps.append(f"Verification CONFLICT: {verification['counts']['CONFLICT']}")
    if verification["counts"].get("UNRESOLVED", 0) > 0:
        gaps.append(f"Verification UNRESOLVED: {verification['counts']['UNRESOLVED']}")
    if advisor_doc.data.get("hard_blocker_status") == "UNRESOLVED":
        gaps.append("hard blocker UNRESOLVED")
    if advisor_doc.data.get("veto_risk_status") == "UNRESOLVED":
        gaps.append("veto risk UNRESOLVED")
    if binding["state"] != PROFILE_BINDING_CURRENT:
        gaps.append(f"profile binding {binding['state']}")
    nad = parse_iso(advisor_doc.data.get("next_action_date"))
    if nad is not None and nad <= as_of:
        gaps.append("next action trigger due")
    return gaps


def _quality_flags(advisor_doc: Doc, ctx: Context, as_of: datetime.date,
                   binding: dict, dd: DeepDiveInfo,
                   verification: dict) -> list[str]:
    data = advisor_doc.data
    scored = not _blank(data.get("score_total"))
    flags: set[str] = set()
    if binding["state"] == PROFILE_BINDING_STALE:
        flags.add("PROFILE_STALE")
    if dd.mode == "TYPED" and not dd.terminal:
        flags.add("INCOMPLETE_DEEP_DIVE")
    if dd.mode == "LEGACY":
        flags.add("LEGACY_DEEP_DIVE_ONLY")
    if _important_unknown(advisor_doc):
        flags.add("IMPORTANT_UNKNOWN_SCORE_DIMENSIONS")
    if verification["unresolved"]:
        flags.add("HIGH_IMPACT_UNRESOLVED")
    if verification["conflicts"]:
        flags.add("HIGH_IMPACT_CONFLICT")
    if data.get("hard_blocker_status") == "UNRESOLVED":
        flags.add("HARD_BLOCKER_UNRESOLVED")
    if data.get("veto_risk_status") == "UNRESOLVED":
        flags.add("VETO_RISK_UNRESOLVED")
    nad = parse_iso(data.get("next_action_date"))
    if nad is not None and nad <= as_of:
        flags.add("NEXT_ACTION_DUE")
    if scored and data.get("score_confidence") == "low":
        flags.add("LOW_CONFIDENCE")
    return [f for f in QUALITY_FLAG_ORDER if f in flags]


def build_quality_report(ctx: Context, advisor_doc: Doc,
                         as_of: datetime.date) -> dict:
    """Match Quality Report V1 for one advisor.

    Evaluates the quality / completeness / currentness of the EXISTING match
    judgment. It is not a new score, never computes fit probabilities, never
    re-rates the advisor, and never mutates any file.
    """
    data = advisor_doc.data
    binding = profile_binding(advisor_doc, ctx)
    coverage_rows = score_dimension_states(advisor_doc)
    known = sum(1 for r in coverage_rows if r["state"] == "KNOWN")
    unknown = [r["label"] for r in coverage_rows if r["state"] == "UNKNOWN"]
    dd = deep_dive_info(ctx, advisor_doc.relpath)
    verification = verification_aggregate(ctx, advisor_doc.relpath)
    ledgers = ledger_presence(ctx, advisor_doc.relpath)
    evidence_latest, evidence_count = linked_evidence_currentness(
        ctx, advisor_doc.relpath)
    risk_evidence = data.get("risk_evidence") or []
    risk_evidence = [r for r in risk_evidence if not _blank(r)]

    lc = parse_iso(data.get("last_checked"))
    currentness = []
    if lc is None or lc < as_of - datetime.timedelta(days=STALE_DAYS):
        currentness.append("ADVISOR_STALE")
    if binding["state"] == PROFILE_BINDING_STALE:
        currentness.append("SCORE_PROFILE_STALE")
    nad = parse_iso(data.get("next_action_date"))
    if nad is not None and nad <= as_of:
        currentness.append("NEXT_ACTION_DUE")
    currentness = [c for c in CURRENTNESS_FLAG_ORDER if c in currentness]

    gaps = _mechanical_gaps(advisor_doc, as_of, binding, dd,
                            verification)
    flags = _quality_flags(advisor_doc, ctx, as_of, binding, dd, verification)

    return {
        "advisor": split_name_display(advisor_doc),
        "advisor_path": advisor_doc.relpath,
        "as_of": as_of.isoformat(),
        "canonical": {
            "school": _s(data.get("school")),
            "college": _s(data.get("college")),
            "priority": _s(data.get("priority")),
            "status": _s(data.get("status")),
            "investigation_status": _s(data.get("investigation_status")),
            "score_total": _score_display(advisor_doc),
            "score_confidence": _s(data.get("score_confidence")),
            "last_checked": iso_str(data.get("last_checked")),
            "next_action": _s(data.get("next_action")),
            "next_action_date": iso_str(data.get("next_action_date")),
        },
        "profile_binding": binding,
        "score_coverage": {
            "rows": coverage_rows,
            "scored_dimensions": known,
            "unknown_dimensions": unknown,
            "total_dimensions": len(SCORE_DIMENSIONS),
        },
        "deep_dive": {
            "mode": dd.mode,
            "status": _deep_dive_status(dd),
            "latest_path": dd.latest_path,
            "assessed_at": dd.assessed_at,
            "terminal": dd.terminal,
            "nonterminal_axes": dd.nonterminal_axes,
            "typed_log_count": len(dd.contract_paths),
        },
        "verification": verification,
        "ledgers": ledgers,
        "risk": {
            "hard_blocker_status": _s(data.get("hard_blocker_status")),
            "veto_risk_status": _s(data.get("veto_risk_status")),
            "risk_evidence_count": len(risk_evidence),
        },
        "currentness": {
            "advisor_last_checked": iso_str(data.get("last_checked")),
            "score_as_of": iso_str(data.get("score_as_of")),
            "deep_dive_assessed_at": dd.assessed_at,
            "latest_linked_evidence_retrieved_at": evidence_latest,
            "linked_evidence_count": evidence_count,
            "flags": currentness,
        },
        "gaps": gaps,
        "quality_flags": flags,
    }
