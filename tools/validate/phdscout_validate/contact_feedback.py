"""Governance V1.3 Phase 7 — Contact / Feedback V1 (static).

Deterministic structural rules for `type: contact` records (canonical schema:
99-System/数据模型与字段规范.md §22). Phase 7 deliberately does NOT create a
second Advisor lifecycle: a Contact record is a draft workspace / chronological
contact-event record. `Advisor` remains the only canonical owner of current
status / priority / next_action; `Decision` remains the only record of
lifecycle transitions; `Evidence` is where facts learned from real replies
live (contact files themselves are NOT Evidence).

Design invariants (V1):

- `record_state` is one of DRAFT / ACTUAL.
- `channel` enum: email / wechat / phone / online-meeting / in-person / other.
- `direction` enum: outgoing / incoming / bidirectional.
- DRAFT = prepared communication, NOT externally sent. DRAFT MUST have blank
  `contact_date`, blank `outcome`, empty `result_evidence_refs`, direction
  outgoing, and non-empty `basis_evidence_refs` (all resolvable Evidence).
- ACTUAL = a real contact event occurred. ACTUAL MUST have ISO `contact_date`
  and non-blank `outcome`.
- Optional `progress_result` is an event result, permitted only on ACTUAL.
- `follow_up_date` / `contact_date` (nonblank) MUST be ISO; when both present
  on an ACTUAL record `follow_up_date >= contact_date`.
- `reply_to`, when present, MUST resolve to another `type: contact` doc for the
  SAME advisor and MUST NOT self-reference.
- Forbidden keys (second-lifecycle SOT guard): status / priority / score_total /
  investigation_status / contact_status / advisor_status -> ERROR.
- Lifecycle compatibility (read-only consultation of the Advisor's CURRENT
  status; the Contact record itself never changes it):
    DRAFT ................ {准备联系, 已联系, 已回复, 进一步沟通, 重点候选}
    ACTUAL outgoing ...... {已联系, 已回复, 进一步沟通, 重点候选, 排除}
    ACTUAL incoming ...... {已回复, 进一步沟通, 重点候选, 排除}
    ACTUAL bidirectional . {已联系, 已回复, 进一步沟通, 重点候选, 排除}
  A current status may legitimately be AHEAD of the historical contact event
  (e.g. old outgoing contact + current 重点候选) - that is allowed.

Like all PhDScout validation this module is offline, deterministic and read-only.
It cannot prove that a message was "really" sent or that a reply was genuine -
those are user/Agent obligations recorded via record_state and Evidence.
"""

from __future__ import annotations

import re

from .links import LinkIndex
from .model import Doc, Finding, Severity

CONTACT_VERSION = 1

RECORD_STATES = frozenset({"DRAFT", "ACTUAL"})

CHANNELS = frozenset({"email", "wechat", "phone", "online-meeting",
                      "in-person", "other"})

DIRECTIONS = frozenset({"outgoing", "incoming", "bidirectional"})

# Optional event results (canonical §22.13).
PROGRESS_RESULTS = frozenset({
    "AWAITING_MEETING_TIME", "MEETING_SCHEDULED", "MEETING_HELD",
    "AWAITING_TEAM_CONTACT", "INTERVIEW_PENDING", "INTERVIEW_HELD",
    "SUGGESTED_OTHER_ADVISORS", "NO_CURRENT_QUOTA", "DECLINED",
    "NEXT_STEP_UNCONFIRMED", "APPLICANT_WITHDREW",
})

# Required V1 fields (canonical §22).
REQUIRED_FIELDS = (
    "type", "advisor", "record_state", "contact_date", "channel",
    "direction", "basis_evidence_refs", "outcome", "follow_up_date",
    "reply_to", "result_evidence_refs",
)

# Forbidden current-state keys: Contact must never host a second lifecycle SOT.
FORBIDDEN_KEYS = frozenset({
    "status", "priority", "score_total", "investigation_status",
    "contact_status", "advisor_status",
})

# Advisor current status values compatible with each contact direction/state.
DRAFT_COMPATIBLE_STATUSES = frozenset({
    "准备联系", "已联系", "已回复", "进一步沟通", "重点候选",
})
ACTUAL_OUTGOING_COMPATIBLE = frozenset({
    "已联系", "已回复", "进一步沟通", "重点候选", "排除",
})
ACTUAL_INCOMING_COMPATIBLE = frozenset({
    "已回复", "进一步沟通", "重点候选", "排除",
})
ACTUAL_BIDIRECTIONAL_COMPATIBLE = frozenset({
    "已联系", "已回复", "进一步沟通", "重点候选", "排除",
})

_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Legacy lifecycle states on which a new DRAFT is forbidden (canonical §22.7).
DRAFT_FORBIDDEN_STATUSES = frozenset({
    "待初筛", "初筛通过", "深度调查", "排除",
})


def _f(doc: Doc, rule: str, message: str, *, severity=Severity.ERROR,
       field: str | None = None, details: dict | None = None) -> Finding:
    return Finding(rule, severity, doc.relpath, message, field=field,
                   details=details)


def _blank(value) -> bool:
    return value is None or value == "" or value == [] or value == {}


def _raw_date(value) -> str:
    if value is None:
        return ""
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value).strip()


def _resolve_doc(index: LinkIndex, ref, type_filter: str,
                 allowed_dirs: list[str]):
    """Resolve a wikilink ref to (Resolved, target Doc | None)."""
    r = index.resolve(str(ref), type_filter=type_filter,
                      allowed_dirs=allowed_dirs)
    if not r.ok:
        return r, None
    return r, index.by_relpath.get(r.path)


def check_contact(doc: Doc, index: LinkIndex) -> list[Finding]:
    """Phase 7 Contact V1 rules (09-Contacts records; canonical §22).

    Template skeletons (90-Templates/) keep the V1 block blank for structural
    documentation only; business rules never fire on them (same policy as the
    optional verification/coverage/adaptive contracts).
    """
    out: list[Finding] = []
    if doc.relpath.startswith("90-Templates/"):
        return out

    d = doc.data
    # --- required fields -----------------------------------------------------
    missing = [key for key in REQUIRED_FIELDS if key not in d]
    if missing:
        out.append(_f(doc, "CT001", "Contact V1 missing required field(s)",
                      details={"missing": missing}))

    # --- forbidden second-lifecycle keys --------------------------------------
    present = sorted(FORBIDDEN_KEYS.intersection(d))
    if present:
        out.append(_f(doc, "CT022", "forbidden current-state key(s) on "
                                     "Contact (no second lifecycle SOT)",
                      details={"keys": present}))

    # --- record_state ---------------------------------------------------------
    state = d.get("record_state")
    if state not in RECORD_STATES:
        out.append(_f(doc, "CT002", f"illegal record_state: {state!r} "
                                    "(must be DRAFT / ACTUAL)",
                      field="record_state"))
        return out  # without a legal state the rest is undefined

    # --- advisor --------------------------------------------------------------
    advisor_raw = d.get("advisor")
    advisor_path: str | None = None
    advisor_status: str | None = None
    if _blank(advisor_raw):
        out.append(_f(doc, "CT001", "Contact V1 missing field 'advisor'",
                      field="advisor"))
    else:
        resolved, advisor_doc = _resolve_doc(index, advisor_raw, "advisor",
                                             ["03-Advisors"])
        if not resolved.ok:
            out.append(_f(doc, "CT016", f"advisor link unresolvable: "
                                        f"{advisor_raw!r} ({resolved.reason})",
                          field="advisor"))
        else:
            advisor_path = resolved.path
            advisor_status = advisor_doc.data.get("status") if advisor_doc else None

    # --- enums ----------------------------------------------------------------
    channel = d.get("channel")
    if channel not in CHANNELS:
        out.append(_f(doc, "CT003", f"illegal channel: {channel!r}",
                      field="channel"))
    direction = d.get("direction")
    if direction not in DIRECTIONS:
        out.append(_f(doc, "CT004", f"illegal direction: {direction!r}",
                      field="direction"))

    # --- shared list/date helpers ----------------------------------------------
    contact_date_raw = _raw_date(d.get("contact_date"))
    follow_up_raw = _raw_date(d.get("follow_up_date"))
    outcome = d.get("outcome")
    progress = d.get("progress_result")
    basis = d.get("basis_evidence_refs")
    result = d.get("result_evidence_refs")
    reply_to = d.get("reply_to")

    if progress is not None and progress != "":
        if state == "DRAFT":
            out.append(_f(doc, "CT024", "DRAFT progress_result must be blank",
                          field="progress_result"))
        elif not isinstance(progress, str) or progress not in PROGRESS_RESULTS:
            out.append(_f(doc, "CT024", f"illegal progress_result: {progress!r}",
                          field="progress_result"))

    if not isinstance(basis, list):
        out.append(_f(doc, "CT017", "basis_evidence_refs must be a list",
                      field="basis_evidence_refs"))
    else:
        for ref in basis:
            if _blank(ref):
                continue
            r, _ = _resolve_doc(index, ref, "evidence", ["05-Evidence"])
            if not r.ok:
                out.append(_f(doc, "CT017",
                              f"basis_evidence_ref unresolvable: {ref!r} "
                              f"({r.reason})", field="basis_evidence_refs"))

    if not isinstance(result, list):
        out.append(_f(doc, "CT018", "result_evidence_refs must be a list",
                      field="result_evidence_refs"))
    else:
        for ref in result:
            if _blank(ref):
                continue
            r, _ = _resolve_doc(index, ref, "evidence", ["05-Evidence"])
            if not r.ok:
                out.append(_f(doc, "CT018",
                              f"result_evidence_ref unresolvable: {ref!r} "
                              f"({r.reason})", field="result_evidence_refs"))

    # --- reply_to ---------------------------------------------------------------
    if not _blank(reply_to):
        r, reply_doc = _resolve_doc(index, reply_to, "contact",
                                    ["09-Contacts"])
        if not r.ok:
            out.append(_f(doc, "CT019", f"reply_to unresolvable: {reply_to!r} "
                                        f"({r.reason})", field="reply_to"))
        elif reply_doc is None or r.path == doc.relpath:
            out.append(_f(doc, "CT021", "reply_to must not self-reference",
                          field="reply_to"))
        else:
            other_advisor = reply_doc.data.get("advisor")
            if advisor_path is not None and not _blank(other_advisor):
                ra, other_doc = _resolve_doc(index, other_advisor, "advisor",
                                             ["03-Advisors"])
                if not ra.ok or other_doc is None:
                    out.append(_f(doc, "CT020",
                                  "reply_to advisor unresolvable "
                                  f"({other_advisor!r})", field="reply_to"))
                elif ra.path != advisor_path:
                    out.append(_f(doc, "CT020",
                                  "reply_to must reference the SAME advisor as "
                                  "the current contact", field="reply_to"))

    # --- DRAFT invariants --------------------------------------------------------
    if state == "DRAFT":
        if contact_date_raw != "":
            out.append(_f(doc, "CT005", "DRAFT contact_date must be blank "
                                        "(draft creation time lives in git)",
                          field="contact_date"))
        if not _blank(outcome):
            out.append(_f(doc, "CT006", "DRAFT outcome must be blank",
                          field="outcome"))
        if result and len([x for x in result if not _blank(x)]) > 0:
            out.append(_f(doc, "CT007", "DRAFT result_evidence_refs must be "
                                        "empty", field="result_evidence_refs"))
        if direction != "outgoing":
            out.append(_f(doc, "CT008", "DRAFT direction MUST be outgoing "
                                        "(an incoming draft does not exist)",
                          field="direction"))
        if not isinstance(basis, list) or not basis:
            out.append(_f(doc, "CT009", "outgoing DRAFT requires non-empty "
                                        "basis_evidence_refs",
                          field="basis_evidence_refs"))
        if advisor_path is not None and advisor_status in DRAFT_FORBIDDEN_STATUSES:
            out.append(_f(doc, "CT023",
                          f"DRAFT incompatible with Advisor current status "
                          f"{advisor_status!r} (allowed: "
                          f"{sorted(DRAFT_COMPATIBLE_STATUSES)})",
                          field="record_state",
                          details={"advisor_status": advisor_status}))

    # --- ACTUAL invariants --------------------------------------------------------
    else:  # ACTUAL
        if contact_date_raw == "":
            out.append(_f(doc, "CT010", "ACTUAL contact requires nonblank "
                                        "contact_date", field="contact_date"))
        elif not _ISO_RE.match(contact_date_raw):
            out.append(_f(doc, "CT011", f"illegal contact_date: "
                                        f"{contact_date_raw!r} (must be ISO "
                                        f"YYYY-MM-DD)", field="contact_date"))
        if _blank(outcome):
            out.append(_f(doc, "CT012", "ACTUAL contact requires nonblank "
                                        "outcome", field="outcome"))
        if not _blank(follow_up_raw) and not _ISO_RE.match(follow_up_raw):
            out.append(_f(doc, "CT014", f"illegal follow_up_date: "
                                        f"{follow_up_raw!r} (must be ISO "
                                        f"YYYY-MM-DD)", field="follow_up_date"))
        if (contact_date_raw and _ISO_RE.match(contact_date_raw)
                and follow_up_raw and _ISO_RE.match(follow_up_raw)
                and follow_up_raw < contact_date_raw):
            out.append(_f(doc, "CT015", "follow_up_date must be >= contact_date",
                          field="follow_up_date"))
        if not _blank(reply_to) and direction == "outgoing":
            # reply_to is only meaningful on inbound/bi flow records; an
            # outgoing ACTUAL record may still reference the prior contact it
            # answered, but the canonical usage is incoming. Keep permissive
            # here (CT020 handles advisor mismatch); no extra rule.
            pass
        if advisor_path is not None:
            compat = {
                "outgoing": ACTUAL_OUTGOING_COMPATIBLE,
                "incoming": ACTUAL_INCOMING_COMPATIBLE,
                "bidirectional": ACTUAL_BIDIRECTIONAL_COMPATIBLE,
            }.get(direction)
            if compat is not None and advisor_status not in compat:
                out.append(_f(doc, "CT023",
                              f"ACTUAL {direction} contact incompatible with "
                              f"Advisor current status {advisor_status!r} "
                              f"(allowed: {sorted(compat)})",
                              field="record_state",
                              details={"advisor_status": advisor_status}))
    return out
