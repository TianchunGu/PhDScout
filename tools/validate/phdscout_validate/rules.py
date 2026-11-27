"""Entity rules: advisor / school / evidence / decision / regional-scan /
contact / template / profile. Emits Findings with stable rule IDs."""

from __future__ import annotations

import os
import re
from typing import Iterable, Optional

from .links import LinkIndex
from .model import (
    ADVISOR_PRIORITY,
    ADVISOR_STATUS,
    DISCOVERY_MODE,
    DISCOVERY_STATUS,
    DOCTORAL_SUPERVISOR,
    EVIDENCE_CURRENTNESS,
    EVIDENCE_RELIABILITY,
    FORBIDDEN_ACTIVE_TYPES,
    FORBIDDEN_TEMPLATE_KEYS,
    INVESTIGATION_STATUS,
    RECOGNIZED_TYPES,
    RESEARCH_TOPICS_VOCAB,
    SCORE_CONFIDENCE,
    SCORE_DIMENSIONS,
    SCORE_WEIGHTS,
    SCHOOL_INSTITUTION_TYPE,
    TRIPLE_STATE,
    TRACKED_RUNTIME_PATTERNS,
    WEB_AUDIT_STATUS,
    Doc,
    Finding,
    Severity,
    is_regional_shadow_status_key,
)
from .scoring import compute_score_total, validate_single_score

ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
URL_RE = re.compile(r"^https?://")
ADMISSION_CYCLE_RE = re.compile(r"^\d{4}$")
# Whether a YAML relation value is written in Obsidian link form at all.
OBSIDIAN_LINK_RE = re.compile(r"^\[\[.+?\]\]$")


def _f(doc: Doc, rule_id: str, message: str, severity: Severity = Severity.ERROR,
       field: Optional[str] = None, line: Optional[int] = None,
       details: Optional[dict] = None) -> Finding:
    return Finding(
        rule_id=rule_id, severity=severity, path=doc.relpath,
        message=message, field=field, line=line, details=details,
    )


def _is_blank(v) -> bool:
    return v is None or v == "" or v == []


def _list_or_empty(v) -> list:
    if v is None or v == "":
        return []
    if isinstance(v, list):
        return v
    return [v]


def _split_and_check_list(doc: Doc, key: str, findings: list[Finding]) -> Optional[list]:
    v = doc.data.get(key)
    if v is None or v == "":
        return None
    if not isinstance(v, list):
        findings.append(_f(
            doc, "YAML_LIST", f"`{key}` must be a list (got {type(v).__name__})",
            field=key,
        ))
        return None
    return v


# ---------------------------------------------------------------------------
# Generic / YAML
# ---------------------------------------------------------------------------

def check_duplicate_keys(doc: Doc) -> list[Finding]:
    out = []
    for k in doc.duplicate_keys:
        out.append(_f(doc, "YAML001", f"duplicate YAML key: {k!r}", field=k))
    return out


def check_parse(doc: Doc) -> list[Finding]:
    if not doc.yaml_ok:
        return [_f(doc, "YAML002", f"frontmatter YAML parse error: {doc.parse_error}")]
    return []


def check_unknown_type(doc: Doc) -> list[Finding]:
    t = doc.data.get("type")
    if t is None:
        return []
    if t not in RECOGNIZED_TYPES:
        return [_f(doc, "TYP001", f"unrecognized type: {t!r}", field="type")]
    return []


def check_forbidden_active_type(doc: Doc) -> list[Finding]:
    t = doc.data.get("type")
    if t in FORBIDDEN_ACTIVE_TYPES:
        return [_f(doc, "TYP002", f"forbidden active type: {t!r}", field="type")]
    return []


# ---------------------------------------------------------------------------
# Advisor
# ---------------------------------------------------------------------------

ADVISOR_REQUIRED_KEYS = [
    "type", "name", "school", "college", "doctoral_supervisor",
    "research_areas", "status", "priority", "last_checked",
    "next_action", "next_action_date",
    *SCORE_DIMENSIONS, "score_total", "score_confidence", "current_conclusion",
]


def _is_reputation_signal_ref(raw, link_index: LinkIndex) -> bool:
    """Recognize ARS refs by resolved type, including stem-only wikilinks."""
    probe = str(raw)
    if "10-Reputation-Signals/" in probe:
        return True
    resolved = link_index.resolve(probe)
    return resolved.ok and resolved.target_type == "reputation-signal"


def check_advisor(doc: Doc, link_index: LinkIndex, profile_version) -> list[Finding]:
    out: list[Finding] = []
    d = doc.data

    # Required keys present (missing optional V1.1 fields are a WARNING family).
    missing_required = [k for k in ADVISOR_REQUIRED_KEYS if k not in d]
    if missing_required:
        out.append(_f(
            doc, "ADV001", f"missing required field(s): {', '.join(missing_required)}",
            details={"missing": missing_required},
        ))

    # status / priority enums
    status = d.get("status")
    if status is not None and status not in ADVISOR_STATUS:
        out.append(_f(doc, "ADV002", f"illegal status: {status!r}", field="status"))
    priority = d.get("priority")
    if priority is not None and priority not in ADVISOR_PRIORITY:
        out.append(_f(doc, "ADV003", f"illegal priority: {priority!r}", field="priority"))

    # doctoral_supervisor: string + quoted rule.
    ds = d.get("doctoral_supervisor")
    if ds is None:
        out.append(_f(doc, "ADV004", "doctoral_supervisor missing", field="doctoral_supervisor"))
    else:
        if not isinstance(ds, str):
            out.append(_f(
                doc, "ADV005",
                f"doctoral_supervisor must be a quoted string; parsed as {type(ds).__name__} "
                f"(write \"yes\"/\"no\"/\"unknown\")",
                field="doctoral_supervisor",
            ))
        elif ds not in DOCTORAL_SUPERVISOR:
            out.append(_f(
                doc, "ADV006",
                f"illegal doctoral_supervisor value: {ds!r} (allowed: yes/no/unknown)",
                field="doctoral_supervisor",
            ))
    # Unquoted boolean forms: raw YAML contains `doctoral_supervisor: yes` etc.
    m = re.search(r"(?m)^\s*doctoral_supervisor\s*:\s*(yes|no|true|false)\s*$",
                  doc.frontmatter_raw)
    if m:
        out.append(_f(
            doc, "ADV007",
            f"doctoral_supervisor must be double-quoted; raw form `: {m.group(1)}` "
            f"parses as boolean",
            field="doctoral_supervisor",
        ))

    # V1.1 optional enums (if present and non-empty).
    inv = d.get("investigation_status")
    if inv is not None and inv != "" and inv not in INVESTIGATION_STATUS:
        out.append(_f(doc, "ADV008", f"illegal investigation_status: {inv!r}", field="investigation_status"))

    for key in ("hard_blocker_status", "veto_risk_status"):
        v = d.get(key)
        if v is None or v == "":
            continue
        if v not in TRIPLE_STATE:
            out.append(_f(
                doc, "ADV009", f"illegal {key}: {v!r} (allowed: CLEAR/PRESENT/UNRESOLVED)",
                field=key,
            ))

    # research_topics vocabulary
    rt = d.get("research_topics")
    if rt is not None and rt != "":
        if not isinstance(rt, list):
            out.append(_f(doc, "ADV010", "research_topics must be a list", field="research_topics"))
        else:
            for t in rt:
                if t not in RESEARCH_TOPICS_VOCAB:
                    out.append(_f(
                        doc, "ADV011", f"unknown research_topic: {t!r} (update System Spec to add)",
                        field="research_topics",
                    ))

    # Score range checks. Blank dimensions are legal; any other non-integer
    # 1..5 value is SCORE001 (never coerced, never crashes). Malformed
    # dimensions are excluded from total math by compute_score_total().
    for dim in SCORE_DIMENSIONS:
        v = d.get(dim)
        if v is None or v == "":
            continue
        if not validate_single_score(v):
            out.append(_f(
                doc, "SCORE001", f"illegal score for {dim}: {v!r} (must be int 1-5 or blank)",
                field=dim,
            ))

    # score_total formula. compute_score_total() returns None whenever any
    # non-empty dimension is malformed, so an invalid dimension produces the
    # root-cause SCORE001 above without a misleading SCORE003 cascade.
    stored_total = d.get("score_total")
    calc_total = compute_score_total(d)
    if stored_total is not None:
        if not isinstance(stored_total, int) or isinstance(stored_total, bool):
            out.append(_f(
                doc, "SCORE002", f"score_total must be int, got {stored_total!r}",
                field="score_total",
            ))
        elif calc_total is not None and stored_total != calc_total:
            out.append(_f(
                doc, "SCORE003",
                f"score_total mismatch: stored={stored_total} calculated={calc_total}",
                field="score_total", details={"stored": stored_total, "calculated": calc_total},
            ))
        # score_confidence required when score_total non-null.
        conf = d.get("score_confidence")
        if conf not in SCORE_CONFIDENCE:
            out.append(_f(
                doc, "SCORE004",
                f"score_total non-null requires score_confidence low/medium/high, got {conf!r}",
                field="score_confidence",
            ))
        # V1.1 profile binding: full mode = WARNING for legacy; staged enforced elsewhere.
        pv = d.get("score_profile_version")
        ao = d.get("score_as_of")
        missing_binding = []
        if pv is None or pv == "":
            missing_binding.append("score_profile_version")
        if ao is None or ao == "":
            missing_binding.append("score_as_of")
        if missing_binding:
            out.append(_f(
                doc, "ADV_V11_PROFILE_BINDING",
                f"scored advisor missing V1.1 profile binding: {', '.join(missing_binding)}",
                field="score_profile_version", severity=Severity.WARNING,
                details={"missing": missing_binding},
            ))
        else:
            if str(pv) != str(profile_version):
                out.append(_f(
                    doc, "ADV_V11_PROFILE_STALE",
                    f"score_profile_version={pv!r} != current profile_version={profile_version!r} "
                    f"(NEEDS_REVIEW / STALE WARNING)",
                    field="score_profile_version", severity=Severity.WARNING,
                ))

    # Missing V1.1 optional metadata (single aggregated warning per advisor).
    missing_v11 = []
    if _is_blank(d.get("investigation_status")):
        missing_v11.append("investigation_status")
    if _is_blank(d.get("hard_blocker_status")):
        missing_v11.append("hard_blocker_status")
    if _is_blank(d.get("veto_risk_status")):
        missing_v11.append("veto_risk_status")
    if _is_blank(d.get("score_profile_version")):
        missing_v11.append("score_profile_version")
    if _is_blank(d.get("score_as_of")):
        missing_v11.append("score_as_of")
    if _is_blank(d.get("research_topics")):
        missing_v11.append("research_topics")
    if missing_v11 and not doc.relpath.startswith("90-Templates/"):
        out.append(_f(
            doc, "ADV_V11_METADATA_MISSING",
            "advisor missing V1.1 optional field(s)",
            severity=Severity.WARNING, details={"missing": missing_v11},
        ))

    # Risk evidence: PRESENT/CLEAR require non-empty resolvable risk_evidence.
    for key in ("hard_blocker_status", "veto_risk_status"):
        v = d.get(key)
        if v in ("PRESENT", "CLEAR"):
            re_list = d.get("risk_evidence")
            if not isinstance(re_list, list) or len(re_list) == 0:
                out.append(_f(
                    doc, "ADV012",
                    f"{key}={v} requires non-empty risk_evidence",
                    field="risk_evidence",
                ))
            else:
                for raw in re_list:
                    resolved = link_index.resolve(raw, type_filter="evidence",
                                                  allowed_dirs=["05-Evidence"])
                    if not resolved.ok:
                        out.append(_f(
                            doc, "LINK004",
                            f"risk_evidence link unresolvable: {raw!r} ({resolved.reason})",
                            field="risk_evidence",
                        ))

    # Risk-evidence reliability gate: PRESENT/CLEAR supported only by C/D evidence -> ERROR.
    for key in ("hard_blocker_status", "veto_risk_status"):
        v = d.get(key)
        if v in ("PRESENT", "CLEAR"):
            re_list = d.get("risk_evidence") or []
            if re_list:
                if not _has_reliable_risk_evidence(re_list, link_index):
                    out.append(_f(
                        doc, "ADV013",
                        f"{key}={v} risk_evidence lacks A/A-/B reliability (only C/D)",
                        field=key,
                    ))

    # PX / 排除 consistency.
    if status == "排除" and priority != "PX":
        out.append(_f(doc, "ADV014", "status=排除 requires priority=PX", field="priority"))
    if priority == "PX" and status != "排除":
        out.append(_f(doc, "ADV015", "priority=PX requires status=排除", field="status"))

    # ARS V1 firewall (Anonymous-Reputation-Signals-V1.md): Advisor structured
    # evidence-support fields must never reference reputation signals
    # (10-Reputation-Signals/). General resolution quality of risk_evidence is
    # enforced by LINK004 above (PRESENT/CLEAR); this check is independent of
    # the risk triple-state so an anonymous signal can never quietly sit in a
    # risk/evidence slot.
    for field_name in ("evidence_refs", "risk_evidence"):
        val = d.get(field_name)
        if not isinstance(val, list):
            continue
        for raw in val:
            if _is_reputation_signal_ref(raw, link_index):
                out.append(_f(
                    doc, "LINK009",
                    f"{field_name} must not reference reputation signals "
                    f"(parallel noncanonical intelligence): {raw!r}",
                    field=field_name,
                ))

    # Structured links: school and research_areas.
    school = d.get("school")
    if school:
        resolved = link_index.resolve(f"[[{school}]]", type_filter="school",
                                      allowed_dirs=["02-Schools"])
        if not resolved.ok:
            out.append(_f(
                doc, "LINK001",
                f"school link unresolvable: {school!r} ({resolved.reason})",
                field="school",
            ))

    ra_list = _split_and_check_list(doc, "research_areas", out)
    if ra_list:
        for ra in ra_list:
            resolved = link_index.resolve(f"[[{ra}]]", type_filter="research-area",
                                          allowed_dirs=["04-Research-Areas"])
            if not resolved.ok:
                out.append(_f(
                    doc, "LINK002",
                    f"research_area link unresolvable: {ra!r} ({resolved.reason})",
                    field="research_areas",
                ))

    return out


def _has_reliable_risk_evidence(re_list: list, link_index: LinkIndex) -> bool:
    """Return True if at least one resolved risk Evidence has A/A-/B reliability."""
    from .frontmatter import load_frontmatter
    for raw in re_list:
        resolved = link_index.resolve(raw, type_filter="evidence", allowed_dirs=["05-Evidence"])
        if not resolved.ok:
            continue
        # We only have Docs for loaded files; risk evidence should be in repo.
        doc = link_index.by_relpath.get(resolved.path)
        if doc is None:
            continue
        rel = doc.data.get("reliability")
        if rel in ("A", "A-", "B"):
            return True
    return False


# ---------------------------------------------------------------------------
# School
# ---------------------------------------------------------------------------

def check_school(doc: Doc) -> list[Finding]:
    out: list[Finding] = []
    d = doc.data
    it = d.get("institution_type")
    if it is not None and it != "" and it not in SCHOOL_INSTITUTION_TYPE:
        out.append(_f(
            doc, "SCH001",
            f"illegal institution_type: {it!r} (allowed: 高校/科研院所/军事院校/其他博士招生单位)",
            field="institution_type",
        ))
    return out


# ---------------------------------------------------------------------------
# Evidence
# ---------------------------------------------------------------------------

def check_evidence(doc: Doc, link_index: LinkIndex) -> list[Finding]:
    out: list[Finding] = []
    d = doc.data

    # Templates are not real evidence; their empty placeholders are legal.
    # Required-value checks (EVID002) apply only to real evidence files.
    is_template = doc.relpath.startswith("90-Templates/")

    # Required keys: existence; value-empty policy per field.
    required = ["subject", "source_type", "publisher", "retrieved_at", "reliability"]
    missing = [k for k in required if k not in d]
    if missing:
        out.append(_f(doc, "EVID001", f"missing field(s): {', '.join(missing)}",
                      details={"missing": missing}))

    # Non-empty required values for real evidence.
    if not is_template:
        for k in ["source_type", "publisher", "retrieved_at", "reliability", "subject"]:
            v = d.get(k)
            if v is None or v == "":
                out.append(_f(doc, "EVID002", f"`{k}` must have a value", field=k))

    # reliability enum
    rel = d.get("reliability")
    if rel is not None and rel != "" and rel not in EVIDENCE_RELIABILITY:
        out.append(_f(doc, "EVID003", f"illegal reliability: {rel!r}", field="reliability"))

    # currentness enum
    cur = d.get("currentness")
    if cur is not None and cur != "" and cur not in EVIDENCE_CURRENTNESS:
        out.append(_f(doc, "EVID004", f"illegal currentness: {cur!r}", field="currentness"))

    # web_audit_status enum
    was = d.get("web_audit_status")
    if was is not None and was != "" and was not in WEB_AUDIT_STATUS:
        out.append(_f(doc, "EVID005", f"illegal web_audit_status: {was!r}", field="web_audit_status"))

    # admission_cycle: string, 4-digit year
    ac = d.get("admission_cycle")
    if ac is not None and ac != "":
        if not isinstance(ac, str):
            out.append(_f(
                doc, "EVID006",
                f"admission_cycle must be a quoted string (got {type(ac).__name__}: {ac!r})",
                field="admission_cycle",
            ))
        elif not ADMISSION_CYCLE_RE.match(ac):
            out.append(_f(
                doc, "EVID007", f"admission_cycle not a 4-digit year: {ac!r}",
                field="admission_cycle",
            ))

    # list fields
    for k in ["applies_to_programs", "applies_to_units", "conflicts_with",
              "related_subjects", "claim_tags"]:
        v = d.get(k)
        if v is not None and v != "" and not isinstance(v, list):
            out.append(_f(doc, "EVID008", f"`{k}` must be a list", field=k))

    # subject: primary single value (not a list).
    subj = d.get("subject")
    if isinstance(subj, list):
        out.append(_f(doc, "EVID009", "subject must stay a single primary value", field="subject"))

    # ------------------------------------------------------------------
    # Evidence.subject link semantics.
    #
    # Governance (99-System/数据模型与字段规范.md §5) says structured YAML
    # relation fields such as `subject` are *preferred* ("优先保存") as Obsidian
    # links -- NOT mandatory. The validator must not upgrade "prefer" into
    # "must", so a non-link or unresolvable subject is a WARNING, never an
    # ERROR. Creating a formal entity just to silence such a warning is
    # explicitly forbidden (evidence-only / Future Watch subjects are legal).
    #
    # What DOES stay a hard failure: when the subject uniquely resolves to a
    # formal entity and a non-empty `subject_type` contradicts that entity's
    # frozen `type` (e.g. `regional_scan` vs `regional-scan`) -> EVID010 ERROR.
    # ------------------------------------------------------------------
    st = d.get("subject_type")
    if subj and not isinstance(subj, list):
        is_link, resolved_type = _resolve_evidence_subject(link_index, subj)

        if resolved_type is not None:
            # CASE 1: uniquely resolves to a formal entity.
            # Link resolution passes; only type consistency is enforced.
            if st not in (None, "") and st != resolved_type:
                out.append(_f(
                    doc, "EVID010",
                    f"subject_type={st!r} inconsistent with resolved entity type={resolved_type!r}",
                    field="subject_type",
                ))
            if not is_link:
                # CASE 3: plain string that happens to resolve -> preferred-link WARNING.
                out.append(_f(
                    doc, "LINK005",
                    f"Evidence.subject is a plain string ({subj!r}); an Obsidian link is "
                    "preferred for structured entity relations.",
                    severity=Severity.WARNING, field="subject",
                    details={"subject_link_case": "plain-string-preferred-link"},
                ))
        elif is_link:
            # CASE 2: Obsidian link that does not resolve to a formal entity.
            out.append(_f(
                doc, "LINK005",
                f"Evidence primary subject link does not resolve to a formal repository "
                f"entity ({subj!r}); allowed for evidence-only / Future Watch subjects.",
                severity=Severity.WARNING, field="subject",
                details={"subject_link_case": "unresolved-link"},
            ))
        else:
            # CASE 3b: plain string with no formal entity behind it.
            out.append(_f(
                doc, "LINK005",
                f"Evidence.subject is a plain string with no formal repository entity "
                f"({subj!r}); an Obsidian link is preferred for structured entity relations.",
                severity=Severity.WARNING, field="subject",
                details={"subject_link_case": "plain-string-unresolved"},
            ))

    # Strictly structured multi-subject / conflict relations stay hard ERRORs:
    # these fields are explicit structured entity relations, not soft subjects.
    for k in ["related_subjects", "conflicts_with"]:
        v = d.get(k)
        if isinstance(v, list):
            for raw in v:
                r = link_index.resolve(raw)
                if not r.ok:
                    out.append(_f(
                        doc, "LINK006", f"{k} link unresolvable: {raw!r} ({r.reason})",
                        field=k,
                    ))

    # dates: published_at / retrieved_at must be ISO date or blank.
    for k in ["published_at", "retrieved_at"]:
        v = d.get(k)
        if v is None or v == "":
            continue
        s = str(v)
        if not ISO_DATE_RE.match(s):
            out.append(_f(doc, "DATE001", f"{k} not ISO YYYY-MM-DD: {s!r}", field=k))

    # url syntax (offline only)
    url = d.get("url")
    if url and not URL_RE.match(str(url)):
        out.append(_f(doc, "URL001", f"url must start with http(s):// : {url!r}", field="url"))

    # Missing V1.1 optional metadata -> single aggregated WARNING.
    # Explicitly blank applicability / relation values are legal unknowns or
    # inapplicable values, whereas missing keys remain legacy warnings.
    missing_v11 = []
    for f in ["currentness", "admission_cycle", "applies_to_programs",
              "applies_to_units", "conflicts_with", "related_subjects",
              "web_audit_status"]:
        if f not in d or (f in {"currentness", "web_audit_status"} and _is_blank(d[f])):
            missing_v11.append(f)
    if missing_v11 and not is_template:
        out.append(_f(
            doc, "EVID_V11_METADATA_MISSING",
            "evidence missing V1.1 optional field(s)",
            severity=Severity.WARNING, details={"missing": missing_v11},
        ))

    return out


def _resolve_evidence_subject(link_index: LinkIndex, raw) -> tuple[bool, Optional[str]]:
    """Classify + resolve an Evidence `subject`.

    Returns ``(is_obsidian_link, resolved_entity_type_or_None)``.

    A plain string is also probed against the entity index (as if it were
    ``[[value]]``) so that a *preferred-link* subject still gets its
    `subject_type` consistency enforced -- governance only relaxes the link
    *form*, not the frozen `type` enum.
    """
    s = str(raw).strip()
    is_link = bool(OBSIDIAN_LINK_RE.match(s))
    probe = s if is_link else f"[[{s}]]"
    r = link_index.resolve(probe)
    return is_link, (r.target_type if r.ok else None)


# ---------------------------------------------------------------------------
# Decision
# ---------------------------------------------------------------------------

def check_decision(doc: Doc, link_index: LinkIndex) -> list[Finding]:
    out: list[Finding] = []
    d = doc.data
    fname = os.path.basename(doc.relpath)

    fs = d.get("from_status")
    ts = d.get("to_status")

    advisor_raw = d.get("advisor")
    if advisor_raw:
        r = link_index.resolve(advisor_raw, type_filter="advisor", allowed_dirs=["03-Advisors"])
        if not r.ok:
            out.append(_f(doc, "LINK007", f"advisor link unresolvable: {advisor_raw!r} ({r.reason})",
                          field="advisor"))

    has_from = fs is not None and fs != ""
    has_to = ts is not None and ts != ""

    if has_from and has_to:
        # status-change decision
        if fs not in ADVISOR_STATUS:
            out.append(_f(doc, "DEC001", f"illegal from_status: {fs!r}", field="from_status"))
        if ts not in ADVISOR_STATUS:
            out.append(_f(doc, "DEC002", f"illegal to_status: {ts!r}", field="to_status"))
        if fs == ts:
            out.append(_f(doc, "DEC003", "from_status must differ from to_status",
                          field="from_status"))
        suffix = f"_{ts}.md"
        if not fname.endswith(suffix):
            out.append(_f(
                doc, "DEC004",
                f"filename must end with {suffix!r} (topic = to_status), got {fname!r}",
                field="to_status",
            ))
    elif not has_from and not has_to:
        # non-status strategic decision: both blank is legal.
        pass
    else:
        out.append(_f(doc, "DEC005", "from_status/to_status must both be set or both blank"))

    # decision date ISO
    dd = d.get("decision_date")
    if dd:
        if not ISO_DATE_RE.match(str(dd)):
            out.append(_f(doc, "DATE002", f"decision_date not ISO YYYY-MM-DD: {dd!r}",
                          field="decision_date"))

    # ARS V1 firewall (Anonymous-Reputation-Signals-V1.md): Decision formal
    # evidence must resolve to real Evidence files under 05-Evidence/.
    # Reputation signals are parallel NONCANONICAL intelligence and can never
    # satisfy a Decision's evidence support.
    ev = d.get("evidence")
    if ev not in (None, ""):
        if not isinstance(ev, list):
            out.append(_f(doc, "DEC006", "decision evidence must be a list",
                          field="evidence"))
        else:
            for raw in ev:
                resolved = link_index.resolve(str(raw), type_filter="evidence",
                                              allowed_dirs=["05-Evidence"])
                if not resolved.ok:
                    out.append(_f(
                        doc, "LINK008",
                        f"decision evidence link must resolve to 05-Evidence "
                        f"evidence: {raw!r} ({resolved.reason})",
                        field="evidence",
                    ))

    return out


# ---------------------------------------------------------------------------
# Regional Scan
# ---------------------------------------------------------------------------

def check_regional_scan(doc: Doc) -> list[Finding]:
    out: list[Finding] = []
    d = doc.data
    dm = d.get("discovery_mode")
    if dm is not None and dm != "" and dm not in DISCOVERY_MODE:
        out.append(_f(doc, "REG001", f"illegal discovery_mode: {dm!r}", field="discovery_mode"))
    ds = d.get("discovery_status")
    if ds is not None and ds != "" and ds not in DISCOVERY_STATUS:
        out.append(_f(doc, "REG002", f"illegal discovery_status: {ds!r}", field="discovery_status"))
    if "completeness" in d:
        out.append(_f(doc, "REG003", "regional scan must not define `completeness:`",
                      field="completeness"))
    # Legacy shadow fields -> single aggregated WARNING per file. Detection is
    # structural (uppercase snake-case STATUS keys), not a region whitelist.
    legacy_keys = [k for k in d.keys() if is_regional_shadow_status_key(k)]
    if legacy_keys:
        out.append(_f(
            doc, "REG004",
            "legacy regional shadow field(s) present",
            severity=Severity.WARNING, details={"legacy_keys": legacy_keys},
        ))
    return out


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------

def check_template(doc: Doc) -> list[Finding]:
    """V1.1 template safety: no fake defaults, no deferred schema."""
    out: list[Finding] = []
    d = doc.data
    t = d.get("type")
    rel = os.path.basename(doc.relpath)

    # Forbidden deferred / not-planned keys in template YAML.
    for k in FORBIDDEN_TEMPLATE_KEYS:
        if k in d:
            out.append(_f(doc, "TPL001", f"forbidden template key: {k!r}", field=k))
    if d.get("type") == "institute":
        out.append(_f(doc, "TPL002", "forbidden template type: institute", field="type"))

    if t == "advisor":
        for k in ["score_confidence", "investigation_status", "hard_blocker_status",
                  "veto_risk_status", "score_profile_version", "score_as_of"]:
            v = d.get(k)
            if v not in (None, ""):
                out.append(_f(doc, "TPL003", f"advisor template must leave {k} blank (no fake default)",
                              field=k, severity=Severity.ERROR))
    elif t == "evidence":
        for k in ["subject_type", "reliability", "currentness", "admission_cycle",
                  "web_audit_status"]:
            v = d.get(k)
            if v not in (None, ""):
                out.append(_f(doc, "TPL004", f"evidence template must leave {k} blank (no fake default)",
                              field=k, severity=Severity.ERROR))
    elif t == "regional-scan":
        if "completeness" in d:
            out.append(_f(doc, "TPL005", "regional template must not define completeness",
                          field="completeness"))
        for k in d.keys():
            if is_regional_shadow_status_key(k):
                out.append(_f(doc, "TPL006", f"regional template must not contain shadow key {k!r}",
                              field=k, severity=Severity.ERROR))
    elif t == "decision":
        for k in ["decision_kind", "decision_topic"]:
            if k in d:
                out.append(_f(doc, "TPL007", f"decision template must not contain {k!r}",
                              field=k, severity=Severity.ERROR))
    elif t == "reputation-signal":
        # ARS V1: template keeps the schema skeleton with blank placeholders;
        # no fake business default (no real advisor / source / cluster) and no
        # seeded signal direction may be copied into new artifacts.
        for k in ["advisor", "source_url", "platform", "retrieved_at",
                  "published_at", "source_class", "direction", "signal_state",
                  "independence_cluster", "canonical_impact"]:
            v = d.get(k)
            if v not in (None, ""):
                out.append(_f(
                    doc, "TPL008",
                    f"reputation-signal template must leave {k} blank (no fake default)",
                    field=k, severity=Severity.ERROR,
                ))
        dims = d.get("dimensions")
        if dims not in (None, []):
            out.append(_f(
                doc, "TPL008",
                "reputation-signal template must leave dimensions empty",
                field="dimensions", severity=Severity.ERROR,
            ))
    return out


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------

def check_profile(doc: Doc) -> list[Finding]:
    out: list[Finding] = []
    t = doc.data.get("type")
    if t != "profile":
        out.append(_f(
            doc, "PROF001", "profile missing `type: profile` (legacy)",
            severity=Severity.WARNING, field="type",
        ))
    return out


# ---------------------------------------------------------------------------
# Repository hygiene (full mode)
# ---------------------------------------------------------------------------


def check_tracked_runtime(tracked_files: Iterable[str]) -> list[Finding]:
    out = []
    hits = [f for f in tracked_files if any(p in f for p in TRACKED_RUNTIME_PATTERNS)]
    if hits:
        out.append(Finding(
            rule_id="REPO001", severity=Severity.WARNING,
            path="<repo>",
            message=f"legacy runtime/cache files tracked by git ({len(hits)})",
            details={"files": hits},
        ))
    return out


# ---------------------------------------------------------------------------
# Schema census
# ---------------------------------------------------------------------------

def build_census(docs: list[Doc]) -> dict:
    import collections
    count_by_type: dict = collections.Counter()
    with_fm = 0
    without_fm = 0
    field_coverage: dict[str, dict[str, int]] = {}
    for doc in docs:
        t = doc.data.get("type")
        if doc.has_frontmatter:
            with_fm += 1
            if t:
                count_by_type[t] += 1
                cov = field_coverage.setdefault(t, {})
                for k, v in doc.data.items():
                    if v is not None and v != "" and v != []:
                        cov[k] = cov.get(k, 0) + 1
        else:
            without_fm += 1
    return {
        "count_by_type": dict(count_by_type),
        "files_with_frontmatter": with_fm,
        "files_without_frontmatter": without_fm,
        "field_coverage_by_type": field_coverage,
    }
