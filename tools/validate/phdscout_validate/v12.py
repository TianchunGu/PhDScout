"""Governance V1.2 Phase 2B artifact and typed-ledger rules.

The module is deliberately structural: it reads YAML and resolved relations,
never body prose and never the network.
"""

from __future__ import annotations

import re
from collections import defaultdict

from .links import LinkIndex
from .model import Doc, Finding, Severity
from .verification import check_verification_contract

ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
YEAR_RE = re.compile(r"^\d{4}$")
SHA40_RE = re.compile(r"^[0-9a-fA-F]{40}$")

DD_REQUIRED_FIELDS = (
    "type", "advisor", "baseline_head", "assessed_at",
    "deep_dive_contract_version", "canonical_state",
    "target_application_cycle", "profile_version", "axes",
)
DD_REQUIRED_AXES = (
    "identity", "admission_applicability", "current_research_identity",
    "formal_area_mapping", "funding_projects", "platform_access", "mentoring",
    "graduation_rules", "fit_and_score", "strategy",
)
DD_CONDITIONAL_AXES = (
    "author_disambiguation", "publication_type", "hardware_attribution",
    "web_dataset_completeness",
)
DD_TERMINAL_STATES = frozenset({
    "SUPPORTED", "SCOPED_NEGATIVE", "UNRESOLVED_AFTER_SEARCH",
    "BLOCKED_WITH_FALLBACK", "NOT_APPLICABLE",
})
DD_NONTERMINAL_STATES = frozenset({"NOT_RESEARCHED", "PARTIAL", "CONFLICTED", "STALE"})
DD_STATES = DD_TERMINAL_STATES | DD_NONTERMINAL_STATES
DD_FOLLOWUP_STATES = frozenset({"UNRESOLVED_AFTER_SEARCH", "BLOCKED_WITH_FALLBACK", "STALE"})
DD_EVIDENCE_REQUIRED_STATES = frozenset({
    "SUPPORTED", "SCOPED_NEGATIVE", "UNRESOLVED_AFTER_SEARCH",
    "BLOCKED_WITH_FALLBACK",
})

EVIDENCE_MODES = frozenset({"SOURCE", "SYNTHESIS"})
LEDGER_NAMES = (
    "admission_ledger", "project_ledger", "mentoring_ledger",
    "publication_ledger", "platform_ledger",
)
CURRENT_FIELDS = frozenset({
    "status", "priority", "investigation_status", "score_research_fit",
    "score_admission_feasibility", "score_research_strength",
    "score_platform_resources", "score_mentoring", "score_graduation_safety",
    "score_funding", "score_location", "score_career", "score_total",
    "score_confidence", "current_conclusion", "next_action",
    "hard_blocker_status", "veto_risk_status",
})


def _f(doc: Doc, rule: str, message: str, *, severity=Severity.ERROR,
       field: str | None = None, details: dict | None = None) -> Finding:
    return Finding(rule, severity, doc.relpath, message, field=field, details=details)


def _blank(value) -> bool:
    return value is None or value == "" or value == []


def _is_template(doc: Doc) -> bool:
    return doc.relpath.startswith("90-Templates/")


def _iso(value) -> bool:
    return bool(ISO_DATE_RE.fullmatch(str(value)))


def _year_string(value) -> bool:
    return isinstance(value, str) and bool(YEAR_RE.fullmatch(value))


def _noncanonical_fields(doc: Doc) -> list[Finding]:
    if doc.data.get("canonical_state") is not False:
        return []
    forbidden = sorted(CURRENT_FIELDS.intersection(doc.data))
    if not forbidden:
        return []
    return [_f(doc, "SOT001", "non-canonical artifact defines Advisor current-state field(s)",
               details={"fields": forbidden})]


def check_deep_dive_log(doc: Doc, index: LinkIndex) -> list[Finding]:
    out: list[Finding] = []
    d = doc.data
    template = _is_template(doc)
    missing = [key for key in DD_REQUIRED_FIELDS if key not in d]
    if missing:
        out.append(_f(doc, "DD001", "missing required field(s)", details={"missing": missing}))
    if d.get("deep_dive_contract_version") != 1:
        out.append(_f(doc, "DD002", "deep_dive_contract_version must equal 1",
                      field="deep_dive_contract_version"))
    if d.get("canonical_state") is not False:
        out.append(_f(doc, "DD003", "canonical_state must be false", field="canonical_state"))

    advisor = d.get("advisor")
    if not _blank(advisor):
        resolved = index.resolve(str(advisor), type_filter="advisor", allowed_dirs=["03-Advisors"])
        if not resolved.ok:
            out.append(_f(doc, "DD004", f"advisor relation unresolvable: {resolved.reason}", field="advisor"))
    elif not template:
        out.append(_f(doc, "DD004", "advisor relation must be nonblank", field="advisor"))

    assessed = d.get("assessed_at")
    if not _blank(assessed) and not _iso(assessed):
        out.append(_f(doc, "DD005", "assessed_at must be ISO YYYY-MM-DD", field="assessed_at"))
    elif _blank(assessed) and not template:
        out.append(_f(doc, "DD005", "assessed_at must be nonblank", field="assessed_at"))
    cycle = d.get("target_application_cycle")
    if not _blank(cycle) and not _year_string(cycle):
        out.append(_f(doc, "DD006", "target_application_cycle must be a quoted 4-digit string",
                      field="target_application_cycle"))
    elif _blank(cycle) and not template:
        out.append(_f(doc, "DD006", "target_application_cycle must be nonblank",
                      field="target_application_cycle"))
    if not template:
        business_missing = [key for key in ("baseline_head", "profile_version") if _blank(d.get(key))]
        if business_missing:
            out.append(_f(doc, "DD018", "actual Deep Dive Log requires nonblank business field(s)",
                          details={"missing": business_missing}))

    axes = d.get("axes")
    if not isinstance(axes, dict):
        out.append(_f(doc, "DD007", "axes must be a mapping", field="axes"))
    else:
        missing_axes = [axis for axis in DD_REQUIRED_AXES if axis not in axes]
        if missing_axes:
            out.append(_f(doc, "DD008", "missing required axis/axes",
                          field="axes", details={"missing": missing_axes}))
        unknown = sorted(set(axes) - set(DD_REQUIRED_AXES) - set(DD_CONDITIONAL_AXES))
        if unknown:
            out.append(_f(doc, "DD009", "unknown axis/axes", field="axes",
                          details={"unknown": unknown}))
        for axis, row in axes.items():
            out.extend(_check_axis(doc, axis, row, index, template))
    out.extend(_noncanonical_fields(doc))
    # V1.3 Phase 1: Verification Contract audit shape (only when declared on
    # an actual log; templates with a blank declaration are left for the Agent).
    out.extend(check_verification_contract(doc, index))
    return out


def _check_axis(doc: Doc, axis: str, row, index: LinkIndex, template: bool) -> list[Finding]:
    out: list[Finding] = []
    if not isinstance(row, dict):
        return [_f(doc, "DD010", f"axis {axis!r} must be a mapping", field=f"axes.{axis}")]
    required = ("state", "checked_at", "evidence", "note", "next_check")
    missing = [key for key in required if key not in row]
    if missing:
        out.append(_f(doc, "DD011", f"axis {axis!r} missing row field(s)",
                      field=f"axes.{axis}", details={"missing": missing}))
    state = row.get("state")
    if not _blank(state) and state not in DD_STATES:
        out.append(_f(doc, "DD012", f"illegal axis state: {state!r}", field=f"axes.{axis}.state"))
    elif _blank(state) and not template:
        out.append(_f(doc, "DD012", "actual axis state must be nonblank", field=f"axes.{axis}.state"))
    checked = row.get("checked_at")
    if not _blank(state) and not _iso(checked):
        out.append(_f(doc, "DD013", "nonblank state requires ISO checked_at",
                      field=f"axes.{axis}.checked_at"))
    evidence = row.get("evidence")
    if not isinstance(evidence, list):
        out.append(_f(doc, "DD014", "axis evidence must be a list", field=f"axes.{axis}.evidence"))
    else:
        for ref in evidence:
            resolved = index.resolve(str(ref), type_filter="evidence", allowed_dirs=["05-Evidence"])
            if not resolved.ok:
                out.append(_f(doc, "DD015", f"axis Evidence ref unresolvable: {ref!r}",
                              field=f"axes.{axis}.evidence"))
    if state in DD_FOLLOWUP_STATES:
        if _blank(row.get("note")):
            out.append(_f(doc, "DD016", f"{state} requires note", field=f"axes.{axis}.note"))
        if _blank(row.get("next_check")):
            out.append(_f(doc, "DD017", f"{state} requires next_check",
                          field=f"axes.{axis}.next_check"))
    if not template and state in DD_EVIDENCE_REQUIRED_STATES and isinstance(evidence, list) \
            and not evidence:
        out.append(_f(doc, "DD019", f"{state} requires non-empty evidence",
                      field=f"axes.{axis}.evidence"))
    if not template and state == "NOT_APPLICABLE" and _blank(row.get("note")):
        out.append(_f(doc, "DD020", "NOT_APPLICABLE requires note",
                      field=f"axes.{axis}.note"))
    return out


def deep_dive_terminal(doc: Doc) -> bool:
    axes = doc.data.get("axes")
    if not isinstance(axes, dict) or any(axis not in axes for axis in DD_REQUIRED_AXES):
        return False
    active = list(DD_REQUIRED_AXES) + [axis for axis in DD_CONDITIONAL_AXES if axis in axes]
    return all(isinstance(axes.get(axis), dict) and
               axes[axis].get("state") in DD_TERMINAL_STATES for axis in active)


def _advisor_key(raw: object, index: LinkIndex) -> str | None:
    if _blank(raw):
        return None
    resolved = index.resolve(str(raw), type_filter="advisor", allowed_dirs=["03-Advisors"])
    return resolved.path if resolved.ok else None


def check_completion_consistency(docs: dict[str, Doc], index: LinkIndex,
                                 *, focus_paths: set[str] | None = None,
                                 strict_complete_paths: set[str] | None = None) -> list[Finding]:
    """Cross-artifact COMPLETE consistency over a full snapshot.

    focus_paths limits emitted findings in staged mode. strict_complete_paths
    identifies new/transitioned COMPLETE Advisors, which must have a terminal
    contract instead of receiving the legacy warning.
    """
    out: list[Finding] = []
    logs: dict[str, list[Doc]] = defaultdict(list)
    for doc in docs.values():
        if doc.data.get("type") == "deep-dive-log":
            key = _advisor_key(doc.data.get("advisor"), index)
            if key:
                logs[key].append(doc)
    strict_complete_paths = strict_complete_paths or set()
    for path, advisor in docs.items():
        if advisor.data.get("type") != "advisor":
            continue
        related = logs.get(path, [])
        relevant = focus_paths is None or path in focus_paths or any(x.relpath in focus_paths for x in related)
        if not relevant:
            continue
        latest = None
        if related:
            related.sort(key=lambda x: (str(x.data.get("assessed_at") or ""), x.relpath), reverse=True)
            latest = related[0]
            date_key = str(latest.data.get("assessed_at") or "")
            tied = sorted(x.relpath for x in related if str(x.data.get("assessed_at") or "") == date_key)
            if len(tied) > 1:
                out.append(_f(latest, "DD_AMBIGUOUS_LATEST_CONTRACT",
                              "multiple typed contracts share latest assessed_at; filename tie-break used",
                              severity=Severity.WARNING, details={"paths": tied}))
        complete = advisor.data.get("investigation_status") == "COMPLETE"
        if path in strict_complete_paths and (latest is None or not deep_dive_terminal(latest)):
            out.append(_f(advisor, "DD_STAGED_COMPLETE_CONTRACT",
                          "new or transitioned COMPLETE Advisor requires terminal typed Deep Dive Log in index"))
        elif complete and latest is None:
            out.append(_f(advisor, "DD_LEGACY_COMPLETE_MISSING_CONTRACT",
                          "legacy COMPLETE Advisor has no typed V1.2 Deep Dive contract",
                          severity=Severity.WARNING))
        elif complete and latest is not None and not deep_dive_terminal(latest):
            out.append(_f(latest, "DD_COMPLETE_NONTERMINAL", "COMPLETE Advisor latest typed contract is nonterminal"))
        elif not complete and latest is not None and deep_dive_terminal(latest):
            out.append(_f(latest, "DD_TERMINAL_ADVISOR_NOT_COMPLETE",
                          "latest contract is terminal but Advisor is not COMPLETE",
                          severity=Severity.WARNING))
    return out


def check_comparison(doc: Doc, index: LinkIndex) -> list[Finding]:
    out: list[Finding] = []
    d = doc.data
    template = _is_template(doc)
    required = ("type", "subjects", "as_of", "baseline_head", "profile_version",
                "source_refs", "canonical_state")
    missing = [key for key in required if key not in d]
    if missing:
        out.append(_f(doc, "CMP001", "missing required field(s)", details={"missing": missing}))
    subjects = d.get("subjects")
    if not isinstance(subjects, list):
        out.append(_f(doc, "CMP002", "subjects must be a list", field="subjects"))
    elif not subjects and not template:
        out.append(_f(doc, "CMP003", "actual comparison requires non-empty subjects", field="subjects"))
    else:
        for ref in subjects or []:
            resolved = index.resolve(str(ref))
            if not resolved.ok:
                out.append(_f(doc, "CMP004", f"subject relation unresolvable: {ref!r}", field="subjects"))
    as_of = d.get("as_of")
    if not _blank(as_of) and not _iso(as_of):
        out.append(_f(doc, "CMP005", "as_of must be ISO YYYY-MM-DD", field="as_of"))
    elif _blank(as_of) and not template:
        out.append(_f(doc, "CMP005", "as_of must be nonblank", field="as_of"))
    head = d.get("baseline_head")
    if not _blank(head) and not SHA40_RE.fullmatch(str(head)):
        out.append(_f(doc, "CMP006", "baseline_head must be a full 40-hex SHA", field="baseline_head"))
    elif _blank(head) and not template:
        out.append(_f(doc, "CMP006", "baseline_head must be nonblank", field="baseline_head"))
    if d.get("canonical_state") is not False:
        out.append(_f(doc, "CMP007", "canonical_state must be false", field="canonical_state"))
    if not template and _blank(d.get("profile_version")):
        out.append(_f(doc, "CMP010", "actual comparison requires nonblank profile_version",
                      field="profile_version"))
    refs = d.get("source_refs")
    if not isinstance(refs, list):
        out.append(_f(doc, "CMP008", "source_refs must be a list", field="source_refs"))
    else:
        for ref in refs:
            resolved = index.resolve(str(ref), type_filter="evidence", allowed_dirs=["05-Evidence"])
            if not resolved.ok:
                out.append(_f(doc, "CMP009", f"source_ref unresolvable: {ref!r}", field="source_refs"))
    out.extend(_noncanonical_fields(doc))
    return out


def check_legacy_comparisons(docs: list[Doc]) -> list[Finding]:
    out = []
    for doc in docs:
        if doc.relpath.startswith("06-Comparisons/") and doc.relpath.endswith(".md") \
                and doc.data.get("type") != "comparison" and not _is_template(doc):
            out.append(_f(doc, "CMP_LEGACY_CONTRACT_MISSING",
                          "legacy comparison has no type: comparison contract",
                          severity=Severity.WARNING))
    return out


def check_evidence_v12(doc: Doc, index: LinkIndex) -> list[Finding]:
    out: list[Finding] = []
    d = doc.data
    template = _is_template(doc)
    mode = d.get("evidence_mode")
    if _blank(mode):
        if not template:
            out.append(_f(doc, "EVID_V12_MODE_MISSING", "legacy Evidence missing evidence_mode",
                          severity=Severity.WARNING, field="evidence_mode"))
    elif mode not in EVIDENCE_MODES:
        out.append(_f(doc, "EVID_V12_MODE_INVALID", f"illegal evidence_mode: {mode!r}",
                      field="evidence_mode"))
    present = [name for name in LEDGER_NAMES if name in d]
    if present and mode not in EVIDENCE_MODES:
        out.append(_f(doc, "LEDGER001", "typed ledger requires valid evidence_mode",
                      field="evidence_mode"))
        return out
    for name in present:
        value = d[name]
        if name == "admission_ledger":
            out.extend(_check_admission(doc, value, mode, index))
        else:
            out.extend(_check_row_ledger(doc, name, value, mode, index))
    return out


def check_template_v12(doc: Doc) -> list[Finding]:
    """Reject business-value defaults while permitting structural constants."""
    out: list[Finding] = []
    if not _is_template(doc):
        return out
    d = doc.data
    if d.get("type") == "evidence" and not _blank(d.get("evidence_mode")):
        out.append(_f(doc, "TPL_V12_001", "Evidence template must leave evidence_mode blank",
                      field="evidence_mode"))
    elif d.get("type") == "deep-dive-log":
        fake = [key for key in ("advisor", "baseline_head", "assessed_at",
                                "target_application_cycle", "profile_version")
                if not _blank(d.get(key))]
        axes = d.get("axes")
        if isinstance(axes, dict):
            fake.extend(f"axes.{axis}" for axis, row in axes.items()
                        if isinstance(row, dict) and any(not _blank(row.get(key))
                                                        for key in ("state", "checked_at", "note", "next_check")))
            conditional = sorted(set(axes).intersection(DD_CONDITIONAL_AXES))
            if conditional:
                out.append(_f(doc, "TPL_V12_002", "Deep Dive template must not activate conditional axes by default",
                              field="axes", details={"conditional": conditional}))
        # V1.3 Phase 1: template keeps the contract skeleton (structural
        # constants version/scope mirror deep_dive_contract_version: 1 and are
        # allowed), but must NOT fill business values: verification_contract
        # version marker stays blank and claims stay empty. Filled claims
        # would be fake business defaults copied into every new Log.
        vblock = d.get("verification_contract")
        vver = d.get("verification_contract_version")
        if vver is not None:
            fake.append("verification_contract_version")
        if isinstance(vblock, dict):
            claims = vblock.get("claims")
            if isinstance(claims, list) and claims:
                fake.append("verification_contract.claims")
        if fake:
            out.append(_f(doc, "TPL_V12_003", "Deep Dive template contains fake business default(s)",
                          details={"fields": fake}))
    elif d.get("type") == "comparison":
        fake = [key for key in ("as_of", "baseline_head", "profile_version") if not _blank(d.get(key))]
        if d.get("subjects") not in (None, []) or d.get("source_refs") not in (None, []):
            fake.append("subjects/source_refs")
        if fake:
            out.append(_f(doc, "TPL_V12_004", "Comparison template contains fake business default(s)",
                          details={"fields": fake}))
    return out


def _check_refs(doc: Doc, refs, mode, index: LinkIndex, field: str) -> list[Finding]:
    out: list[Finding] = []
    if not isinstance(refs, list):
        return [_f(doc, "LEDGER002", "source_refs must be a list", field=field)]
    if mode == "SYNTHESIS" and not refs:
        out.append(_f(doc, "LEDGER003", "SYNTHESIS ledger row requires non-empty source_refs", field=field))
    for ref in refs:
        resolved = index.resolve(str(ref), type_filter="evidence", allowed_dirs=["05-Evidence"])
        if not resolved.ok:
            out.append(_f(doc, "LEDGER004", f"source_ref unresolvable: {ref!r}", field=field))
            continue
        source = index.by_relpath[resolved.path]
        source_mode = source.data.get("evidence_mode")
        if source_mode == "SYNTHESIS":
            out.append(_f(doc, "LEDGER005", "direct source_ref must not target SYNTHESIS Evidence", field=field))
        elif _blank(source_mode):
            out.append(_f(doc, "LEDGER006", "direct source_ref targets legacy Evidence without evidence_mode",
                          field=field, severity=Severity.WARNING))
    return out


def _rows(value) -> list | None:
    if isinstance(value, list):
        return value
    return None


def _check_row_ledger(doc: Doc, name: str, value, mode, index: LinkIndex) -> list[Finding]:
    rows = _rows(value)
    if rows is None:
        return [_f(doc, "LEDGER007", f"{name} must be a row list", field=name)]
    out: list[Finding] = []
    for pos, row in enumerate(rows):
        field = f"{name}[{pos}]"
        if not isinstance(row, dict):
            out.append(_f(doc, "LEDGER008", "ledger row must be a mapping", field=field))
            continue
        out.extend(_check_refs(doc, row.get("source_refs"), mode, index, f"{field}.source_refs"))
        if name == "project_ledger":
            out.extend(_check_project_row(doc, row, field))
        elif name == "mentoring_ledger":
            out.extend(_check_mentoring_row(doc, row, field))
        elif name == "publication_ledger":
            out.extend(_check_publication_row(doc, row, field))
        elif name == "platform_ledger":
            out.extend(_check_platform_row(doc, row, field))
    return out


def _enum(doc, row, key, allowed, field, rule):
    value = row.get(key)
    if not _blank(value) and value not in allowed:
        return [_f(doc, rule, f"illegal {key}: {value!r}", field=f"{field}.{key}")]
    return []


def _check_admission(doc: Doc, ledger, mode, index: LinkIndex) -> list[Finding]:
    if not isinstance(ledger, dict):
        return [_f(doc, "ADM001", "admission_ledger must be a mapping", field="admission_ledger")]
    out: list[Finding] = []
    missing = [key for key in ("target_cycle", "reference_cycle", "directory_status",
                               "source_refs", "routes") if key not in ledger]
    if missing:
        out.append(_f(doc, "ADM012", "admission_ledger missing field(s)",
                      field="admission_ledger", details={"missing": missing}))
    target = ledger.get("target_cycle")
    reference = ledger.get("reference_cycle")
    for key, value in (("target_cycle", target), ("reference_cycle", reference)):
        if not _blank(value) and not _year_string(value):
            out.append(_f(doc, "ADM002", f"{key} must be a quoted 4-digit string",
                          field=f"admission_ledger.{key}"))
    out.extend(_enum(doc, ledger, "directory_status",
                     {"PUBLISHED", "NOT_PUBLISHED", "NOT_VERIFIED", "NOT_APPLICABLE"},
                     "admission_ledger", "ADM003"))
    top_refs = ledger.get("source_refs")
    out.extend(_check_refs(doc, top_refs, mode, index, "admission_ledger.source_refs"))
    routes = ledger.get("routes")
    if not isinstance(routes, list):
        out.append(_f(doc, "ADM004", "routes must be a list", field="admission_ledger.routes"))
        return out
    if not routes:
        out.append(_f(doc, "ADM005", "admission_ledger requires at least one route",
                      field="admission_ledger.routes"))
    for pos, row in enumerate(routes):
        field = f"admission_ledger.routes[{pos}]"
        if not isinstance(row, dict):
            out.append(_f(doc, "ADM006", "route must be a mapping", field=field))
            continue
        missing = [key for key in ("unit", "program", "degree_type", "route_status",
                                   "personal_listing_status", "personal_quota_status", "source_refs")
                   if key not in row]
        if missing:
            out.append(_f(doc, "ADM013", "admission route missing field(s)",
                          field=field, details={"missing": missing}))
        out.extend(_enum(doc, row, "degree_type",
                         {"ACADEMIC_DOCTOR", "ENGINEERING_DOCTOR", "OTHER_PROFESSIONAL_DOCTOR",
                          "OTHER_DOCTOR", "UNKNOWN"}, field, "ADM007"))
        common = {"CONFIRMED", "NOT_VERIFIED", "NOT_PUBLISHED", "NOT_APPLICABLE"}
        out.extend(_enum(doc, row, "route_status", common, field, "ADM008"))
        out.extend(_enum(doc, row, "personal_listing_status", common, field, "ADM009"))
        out.extend(_enum(doc, row, "personal_quota_status",
                         common | {"UNRESOLVED"}, field, "ADM010"))
        row_refs = row.get("source_refs")
        out.extend(_check_refs(doc, row_refs, mode, index, f"{field}.source_refs"))
        if any(row.get(key) == "CONFIRMED" for key in
               ("route_status", "personal_listing_status", "personal_quota_status")):
            refs = row_refs if isinstance(row_refs, list) else []
            self_support = mode == "SOURCE" and doc.data.get("admission_cycle") == target
            referenced_support = False
            for ref in refs:
                resolved = index.resolve(str(ref), type_filter="evidence", allowed_dirs=["05-Evidence"])
                if resolved.ok:
                    source = index.by_relpath[resolved.path]
                    if source.data.get("evidence_mode") == "SOURCE" and \
                            source.data.get("admission_cycle") == target:
                        referenced_support = True
            if not self_support and not referenced_support:
                out.append(_f(doc, "ADM011", "CONFIRMED claim lacks target-cycle SOURCE support",
                              field=field))
    return out


def _check_project_row(doc, row, field):
    out = []
    missing = [key for key in ("name", "role", "listing_state", "start_date", "end_date",
                               "currentness", "as_of", "source_refs") if key not in row]
    if missing:
        out.append(_f(doc, "PRJ009", "project row missing field(s)", field=field,
                      details={"missing": missing}))
    out += _enum(doc, row, "role", {"PI", "PROJECT_LEAD", "TOPIC_LEAD", "PARTICIPANT", "NOT_SPECIFIED"}, field, "PRJ001")
    out += _enum(doc, row, "listing_state", {"PAGE_LISTED_ONGOING", "PAGE_LISTED_HISTORICAL", "PAGE_LISTING_UNKNOWN"}, field, "PRJ002")
    out += _enum(doc, row, "currentness", {"DATE_VERIFIED_CURRENT", "DATE_EXPIRED_BUT_PAGE_LISTED", "DATE_UNKNOWN_PAGE_LISTED", "PUBLIC_NOTICE", "HISTORICAL", "UNKNOWN"}, field, "PRJ003")
    for key in ("start_date", "end_date", "as_of"):
        if not _blank(row.get(key)) and not _iso(row.get(key)):
            out.append(_f(doc, "PRJ004", f"{key} must be ISO YYYY-MM-DD", field=f"{field}.{key}"))
    end, as_of = row.get("end_date"), row.get("as_of")
    comparable = not _blank(end) and not _blank(as_of) and _iso(end) and _iso(as_of)
    if comparable and str(end) < str(as_of) and row.get("currentness") == "DATE_VERIFIED_CURRENT":
        out.append(_f(doc, "PRJ005", "expired project cannot be DATE_VERIFIED_CURRENT", field=field))
    if row.get("currentness") == "DATE_EXPIRED_BUT_PAGE_LISTED":
        if not comparable or not str(end) < str(as_of):
            out.append(_f(doc, "PRJ006", "DATE_EXPIRED_BUT_PAGE_LISTED requires end_date < as_of", field=field))
        if row.get("listing_state") != "PAGE_LISTED_ONGOING":
            out.append(_f(doc, "PRJ007", "DATE_EXPIRED_BUT_PAGE_LISTED requires PAGE_LISTED_ONGOING", field=field))
    if row.get("currentness") == "DATE_UNKNOWN_PAGE_LISTED" and not _blank(end):
        out.append(_f(doc, "PRJ008", "DATE_UNKNOWN_PAGE_LISTED forbids end_date", field=f"{field}.end_date"))
    return out


def _check_mentoring_row(doc, row, field):
    out = []
    missing = [key for key in ("person", "count", "degree", "student_state", "relation",
                               "outcome", "source_refs") if key not in row]
    if missing:
        out.append(_f(doc, "MENT006", "mentoring row missing field(s)", field=field,
                      details={"missing": missing}))
    out += _enum(doc, row, "degree", {"PHD", "MASTER", "UNKNOWN"}, field, "MENT001")
    out += _enum(doc, row, "student_state", {"CURRENT", "GRADUATED", "UNKNOWN"}, field, "MENT002")
    out += _enum(doc, row, "relation", {"PRIMARY", "SHARED", "ASSISTED", "PAPER_GUIDANCE", "LAB_ROSTER_ONLY", "STRONG_PRIMARY_CANDIDATE", "UNVERIFIED"}, field, "MENT003")
    if _blank(row.get("person")) and _blank(row.get("count")):
        out.append(_f(doc, "MENT004", "mentoring row requires person or count", field=field))
    count = row.get("count")
    if not _blank(count) and (not isinstance(count, int) or isinstance(count, bool) or count <= 0):
        out.append(_f(doc, "MENT005", "count must be a positive integer", field=f"{field}.count"))
    return out


def _check_publication_row(doc, row, field):
    out = []
    missing = [key for key in ("title", "year", "venue", "publication_type", "pages", "source_refs")
               if key not in row]
    if missing:
        out.append(_f(doc, "PUB003", "publication row missing field(s)", field=field,
                      details={"missing": missing}))
    out += _enum(doc, row, "publication_type", {"JOURNAL", "MAIN_FULL", "WORKSHOP", "POSTER", "SHORT", "DEMO", "PREPRINT", "OTHER"}, field, "PUB001")
    year = row.get("year")
    if not _blank(year) and not ((isinstance(year, int) and not isinstance(year, bool) and 1000 <= year <= 9999) or
                                 (isinstance(year, str) and YEAR_RE.fullmatch(year))):
        out.append(_f(doc, "PUB002", "year must be a 4-digit integer or string", field=f"{field}.year"))
    return out


def _check_platform_row(doc, row, field):
    out = []
    missing = [key for key in ("resource", "scope", "relation", "currentness", "source_refs")
               if key not in row]
    if missing:
        out.append(_f(doc, "PLAT006", "platform row missing field(s)", field=field,
                      details={"missing": missing}))
    out += _enum(doc, row, "scope", {"PERSONAL", "LAB", "TEAM", "INSTITUTION", "PAPER_EXPERIMENT", "UNKNOWN"}, field, "PLAT001")
    out += _enum(doc, row, "relation", {"ACCESS", "INVENTORY", "OWNERSHIP", "PERSONAL_QUOTA"}, field, "PLAT002")
    out += _enum(doc, row, "currentness", {"CURRENT", "HISTORICAL", "UNKNOWN"}, field, "PLAT003")
    scope, relation = row.get("scope"), row.get("relation")
    if scope == "PAPER_EXPERIMENT" and relation in {"OWNERSHIP", "PERSONAL_QUOTA"}:
        out.append(_f(doc, "PLAT004", "PAPER_EXPERIMENT cannot establish OWNERSHIP/PERSONAL_QUOTA", field=field))
    if relation == "PERSONAL_QUOTA" and scope != "PERSONAL":
        out.append(_f(doc, "PLAT005", "PERSONAL_QUOTA requires PERSONAL scope", field=field))
    return out
