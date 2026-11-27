"""Governance V1.3 Phase 3 — Structured Identity Resolution V2 (static).

Deterministic structural rules for person-level identity resolution:

  IDR001-019  Evidence carrying `identity_ledger` (typed ledger, mapping)
  IDR101-114  Advisor current identity summary fields
  IDR201-202  cross-artifact Advisor summary <-> identity Evidence consistency

Design invariants (single source of truth lives in 99-System/数据模型与字段规范.md
第 12.6 / 18 节; these constants mirror it for mechanical checks):

- 4-state resolution enum:
    RESOLVED / PROVISIONAL / CONFLICTED / UNRESOLVED
- per-candidate `system` enum (source system of the candidate identity record):
    UNI_OFFICIAL / DBLP / ORCID / SCHOLAR / PUBLISHER / INSTITUTION_REPO / OTHER
- per-candidate `match_state` enum:
    CONFIRMED_SAME / LIKELY_SAME / CONFLICTED / EXCLUDED / UNRESOLVED
- RESOLVED is an Evidence-first strong claim: it requires a SYNTHESIS
  identity ledger with >= 1 CONFIRMED_SAME candidate backed by non-empty,
  resolvable source_refs. Fabricated RESOLVED is a semantic violation.
- Advisor holds only a concise current identity summary (4 optional fields:
  `identity_resolution_status` / `identity_checked_at` / `identity_summary` /
  `identity_evidence`); the full identity ledger lives in Evidence. Advisor
  must not define `identity_ledger`, `external_ids`, or provider-specific ID
  fields (`dblp_id` / `orcid_id` / `openalex_id` / `semantic_scholar_id` /
  `google_scholar_id`).
- `identity_checked_at` currentness (Phase 3 Final Semantic Closure):
  status blank -> checked_at normally blank; status nonblank -> checked_at MUST
  be nonblank ISO YYYY-MM-DD and equal the latest referenced identity
  ledger's `assessed_at` (latest = max assessed_at across identity_evidence
  ledgers bound to this advisor; never guessed from filenames). It is the
  assessment date the current status relies on, not `last_checked` and not
  derived from `retrieved_at`.

Like all PhDScout validation this module is offline, deterministic and read-only.
"""

from __future__ import annotations

import re

from .links import LinkIndex
from .model import Doc, Finding, Severity

ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

RESOLUTION_STATUSES = frozenset({
    "RESOLVED", "PROVISIONAL", "CONFLICTED", "UNRESOLVED",
})
SYSTEMS = frozenset({
    "UNI_OFFICIAL", "DBLP", "ORCID", "SCHOLAR",
    "PUBLISHER", "INSTITUTION_REPO", "OTHER",
})
MATCH_STATES = frozenset({
    "CONFIRMED_SAME", "LIKELY_SAME", "CONFLICTED", "EXCLUDED", "UNRESOLVED",
})
EVIDENCE_MODES = frozenset({"SOURCE", "SYNTHESIS"})

# Forbidden keys on the Advisor YAML: identity facts must live in Evidence
# candidate rows (`system_id` is source-local, never an Advisor canonical
# field). `identity_ledger` is the ledger container and belongs to Evidence.
# Provider-specific canonical identifiers (DBLP PID / ORCID iD / OpenAlex /
# Semantic Scholar / Google Scholar) are only structural owners inside
# Evidence `identity_ledger.candidates[].system_id` (P3-F5 exact-field guard).
ADVISOR_FORBIDDEN_IDENTITY_KEYS = (
    "identity_ledger", "external_ids",
    "dblp_id", "orcid_id", "openalex_id",
    "semantic_scholar_id", "google_scholar_id",
)

LEDGER_REQUIRED_KEYS = (
    "advisor", "resolution_status", "assessed_at", "candidates", "source_refs",
)
CANDIDATE_REQUIRED_KEYS = ("system", "display_name", "match_state", "source_refs")

ADVISOR_STATUS_FIELD = "identity_resolution_status"
ADVISOR_CHECKED_AT_FIELD = "identity_checked_at"
ADVISOR_SUMMARY_FIELD = "identity_summary"
ADVISOR_EVIDENCE_FIELD = "identity_evidence"

# Four-field identity current summary (Phase 3 Final Semantic Closure: P3-F2).
ADVISOR_IDENTITY_FIELDS = (
    ADVISOR_STATUS_FIELD, ADVISOR_CHECKED_AT_FIELD,
    ADVISOR_SUMMARY_FIELD, ADVISOR_EVIDENCE_FIELD,
)


def _f(doc: Doc, rule: str, message: str, *, severity=Severity.ERROR,
       field: str | None = None, details: dict | None = None) -> Finding:
    return Finding(rule, severity, doc.relpath, message, field=field, details=details)


def _blank(value) -> bool:
    return value is None or value == "" or value == []


def _is_template(doc: Doc) -> bool:
    return doc.relpath.startswith("90-Templates/")


def _iso(value) -> bool:
    return isinstance(value, str) and bool(ISO_DATE_RE.fullmatch(value))


def _enum(doc, holder, key, allowed, field, rule) -> list[Finding]:
    value = holder.get(key)
    if not _blank(value) and value not in allowed:
        return [_f(doc, rule, f"illegal {key}: {value!r}", field=f"{field}.{key}")]
    return []


def _resolve_evidence_refs(doc: Doc, refs, field: str, index: LinkIndex,
                           *, require_nonempty: bool,
                           rule_list: str, rule_unresolved: str,
                           rule_synth: str, rule_legacy: str) -> list[Finding]:
    """Shared evidence-ref gate mirroring the V1.2 LEDGER row rules:
    list shape, SYNTHESIS non-empty, resolvable to Evidence, no direct
    SYNTHESIS target, legacy target WARNING."""
    out: list[Finding] = []
    if not isinstance(refs, list):
        return [_f(doc, rule_list, "source_refs must be a list", field=field)]
    if require_nonempty and not refs:
        out.append(_f(doc, rule_synth, "SYNTHESIS requires non-empty source_refs", field=field))
    for ref in refs:
        resolved = index.resolve(str(ref), type_filter="evidence",
                                 allowed_dirs=["05-Evidence"])
        if not resolved.ok:
            out.append(_f(doc, rule_unresolved,
                          f"source_ref unresolvable: {ref!r} ({resolved.reason})",
                          field=field))
            continue
        source = index.by_relpath[resolved.path]
        source_mode = source.data.get("evidence_mode")
        if source_mode == "SYNTHESIS":
            out.append(_f(doc, rule_synth,
                          "direct source_ref must not target SYNTHESIS Evidence",
                          field=field))
        elif _blank(source_mode):
            out.append(_f(doc, rule_legacy,
                          "direct source_ref targets legacy Evidence without evidence_mode",
                          field=field, severity=Severity.WARNING))
    return out


# ---------------------------------------------------------------------------
# Evidence carrying identity_ledger
# ---------------------------------------------------------------------------

def check_identity_evidence(doc: Doc, index: LinkIndex) -> list[Finding]:
    if "identity_ledger" not in doc.data:
        return []
    out: list[Finding] = []
    d = doc.data
    template = _is_template(doc)
    mode = d.get("evidence_mode")
    if _blank(mode):
        if not template:
            out.append(_f(doc, "IDR001",
                          "identity_ledger requires evidence_mode SOURCE/SYNTHESIS",
                          field="evidence_mode"))
    elif mode not in EVIDENCE_MODES:
        out.append(_f(doc, "IDR001", f"illegal evidence_mode: {mode!r}",
                      field="evidence_mode"))

    ledger = d["identity_ledger"]
    if not isinstance(ledger, dict):
        return out + [_f(doc, "IDR002", "identity_ledger must be a mapping",
                         field="identity_ledger")]
    if not template:
        missing = [key for key in LEDGER_REQUIRED_KEYS if key not in ledger]
        if missing:
            out.append(_f(doc, "IDR003", "identity_ledger missing field(s)",
                          field="identity_ledger", details={"missing": missing}))

    advisor = ledger.get("advisor")
    if not _blank(advisor):
        resolved = index.resolve(str(advisor), type_filter="advisor",
                                 allowed_dirs=["03-Advisors"])
        if not resolved.ok:
            out.append(_f(doc, "IDR004",
                          f"ledger advisor relation unresolvable: {resolved.reason}",
                          field="identity_ledger.advisor"))
        else:
            subject = d.get("subject")
            if not _blank(subject) and doc.data.get("subject_type") == "advisor":
                subj = index.resolve(str(subject), type_filter="advisor",
                                     allowed_dirs=["03-Advisors"])
                if subj.ok and subj.path != resolved.path:
                    out.append(_f(doc, "IDR004",
                                  "identity_ledger.advisor differs from subject advisor",
                                  severity=Severity.WARNING,
                                  field="identity_ledger.advisor"))
    elif not template:
        out.append(_f(doc, "IDR004", "identity_ledger.advisor must be nonblank",
                      field="identity_ledger.advisor"))

    out.extend(_enum(doc, ledger, "resolution_status", RESOLUTION_STATUSES,
                     "identity_ledger", "IDR005"))

    assessed = ledger.get("assessed_at")
    if not _blank(assessed) and not _iso(assessed):
        out.append(_f(doc, "IDR006", "assessed_at must be ISO YYYY-MM-DD",
                      field="identity_ledger.assessed_at"))
    elif _blank(assessed) and not template:
        out.append(_f(doc, "IDR006", "assessed_at must be nonblank",
                      field="identity_ledger.assessed_at"))

    variants = ledger.get("name_variants")
    if variants not in (None, ""):
        if not isinstance(variants, list):
            out.append(_f(doc, "IDR015", "name_variants must be a list of strings",
                          field="identity_ledger.name_variants"))
        else:
            for v in variants:
                if not isinstance(v, str) or v == "":
                    out.append(_f(doc, "IDR015",
                                  "name_variants entries must be non-empty strings",
                                  field="identity_ledger.name_variants"))

    refs = ledger.get("source_refs")
    if refs is not None:
        out.extend(_resolve_evidence_refs(
            doc, refs, "identity_ledger.source_refs", index,
            require_nonempty=False, rule_list="IDR016",
            rule_unresolved="IDR017", rule_synth="IDR018", rule_legacy="IDR019"))

    candidates = ledger.get("candidates")
    if not isinstance(candidates, list):
        out.append(_f(doc, "IDR007", "candidates must be a list",
                      field="identity_ledger.candidates"))
        return out
    if not candidates and not template:
        out.append(_f(doc, "IDR007", "identity_ledger requires at least one candidate",
                      field="identity_ledger.candidates"))
    resolution = ledger.get("resolution_status")
    match_states = []
    for pos, row in enumerate(candidates):
        field = f"identity_ledger.candidates[{pos}]"
        if not isinstance(row, dict):
            out.append(_f(doc, "IDR008", "candidate must be a mapping", field=field))
            continue
        missing = [key for key in CANDIDATE_REQUIRED_KEYS if key not in row]
        if missing:
            out.append(_f(doc, "IDR008", "candidate missing field(s)",
                          field=field, details={"missing": missing}))
        out.extend(_enum(doc, row, "system", SYSTEMS, field, "IDR009"))
        out.extend(_enum(doc, row, "match_state", MATCH_STATES, field, "IDR010"))
        display = row.get("display_name")
        if _blank(display):
            out.append(_f(doc, "IDR011", "candidate display_name must be nonblank",
                          field=f"{field}.display_name"))
        state = row.get("match_state")
        if state in ("CONFLICTED", "EXCLUDED") and _blank(row.get("note")):
            out.append(_f(doc, "IDR012", f"match_state={state} requires note",
                          field=f"{field}.note"))
        if state == "CONFIRMED_SAME":
            match_states.append(state)
        row_refs = row.get("source_refs")
        require_row_refs = mode == "SYNTHESIS" or state == "CONFIRMED_SAME"
        out.extend(_resolve_evidence_refs(
            doc, row_refs, f"{field}.source_refs", index,
            require_nonempty=bool(require_row_refs), rule_list="IDR016",
            rule_unresolved="IDR017", rule_synth="IDR018", rule_legacy="IDR019"))

    # RESOLVED is Evidence-first: SYNTHESIS ledger + a ref-backed
    # CONFIRMED_SAME candidate. Anything less is an overclaim.
    if resolution == "RESOLVED" and not template:
        if mode != "SYNTHESIS":
            out.append(_f(doc, "IDR013",
                          "resolution_status=RESOLVED requires evidence_mode SYNTHESIS",
                          field="evidence_mode"))
        if not match_states:
            out.append(_f(doc, "IDR014",
                          "resolution_status=RESOLVED requires a CONFIRMED_SAME candidate",
                          field="identity_ledger.resolution_status"))

    # Lightweight contradiction WARNINGs (never used to fake confirmation).
    if not template:
        if resolution == "UNRESOLVED" and match_states:
            out.append(_f(doc, "IDR_WARN_UNRESOLVED_CONFIRMED",
                          "UNRESOLVED top-level with CONFIRMED_SAME candidate",
                          severity=Severity.WARNING,
                          field="identity_ledger.resolution_status"))
        if resolution == "CONFLICTED" and not any(
                isinstance(c, dict) and c.get("match_state") == "CONFLICTED"
                for c in candidates):
            out.append(_f(doc, "IDR_WARN_CONFLICTED_NO_ROW",
                          "CONFLICTED top-level without a CONFLICTED candidate row",
                          severity=Severity.WARNING,
                          field="identity_ledger.resolution_status"))
    return out


# ---------------------------------------------------------------------------
# Advisor current identity summary
# ---------------------------------------------------------------------------

def check_advisor_identity(doc: Doc, index: LinkIndex) -> list[Finding]:
    d = doc.data
    if doc.data.get("type") != "advisor":
        return []
    out: list[Finding] = []
    template = _is_template(doc)

    # Ledger container / external ids / provider-specific IDs must never live
    # on the Advisor (P3-F5 exact-field guard).
    for key in ADVISOR_FORBIDDEN_IDENTITY_KEYS:
        if key in d:
            out.append(_f(doc, "IDR101",
                          f"advisor must not define {key!r} (identity facts live in Evidence)",
                          field=key))

    # Templates keep the four summary fields blank (no fake default) and skip
    # the Evidence-first requirements that only apply to real Advisor files.
    if template:
        for key in ADVISOR_IDENTITY_FIELDS:
            if not _blank(d.get(key)):
                out.append(_f(doc, "IDR_TEMPLATE_DEFAULT",
                              f"advisor template must leave {key} blank (no fake default)",
                              field=key))
        return out

    status = d.get(ADVISOR_STATUS_FIELD)
    if not _blank(status):
        if status not in RESOLUTION_STATUSES:
            out.append(_f(doc, "IDR102", f"illegal identity_resolution_status: {status!r}",
                          field=ADVISOR_STATUS_FIELD))
        evidence = d.get(ADVISOR_EVIDENCE_FIELD)
        if not isinstance(evidence, list) or not evidence:
            out.append(_f(doc, "IDR103",
                          "identity_resolution_status nonblank requires non-empty "
                          "identity_evidence",
                          field=ADVISOR_EVIDENCE_FIELD))
        # identity_checked_at currentness (P3-F2 / Phase 3 Final Semantic Closure).
        checked = d.get(ADVISOR_CHECKED_AT_FIELD)
        if _blank(checked):
            out.append(_f(doc, "IDR111",
                          "identity_resolution_status nonblank requires nonblank "
                          "identity_checked_at (ISO YYYY-MM-DD)",
                          field=ADVISOR_CHECKED_AT_FIELD))
        elif not _iso(checked):
            out.append(_f(doc, "IDR112",
                          "identity_checked_at must be ISO YYYY-MM-DD",
                          field=ADVISOR_CHECKED_AT_FIELD))
        # Resolve the latest identity_ledger referenced by identity_evidence and
        # bound to this advisor (max assessed_at, tie-break by relpath; never by
        # filename guessing).
        ledger_found = False
        ledger_dates: list[tuple[str, str]] = []
        resolved_ledger_statuses = []
        if isinstance(evidence, list):
            for raw in evidence:
                resolved = index.resolve(str(raw), type_filter="evidence",
                                         allowed_dirs=["05-Evidence"])
                if not resolved.ok:
                    out.append(_f(doc, "IDR104",
                                  f"identity_evidence link unresolvable: {raw!r} "
                                  f"({resolved.reason})",
                                  field=ADVISOR_EVIDENCE_FIELD))
                    continue
                target = index.by_relpath[resolved.path]
                target_ledger = target.data.get("identity_ledger")
                if not isinstance(target_ledger, dict):
                    continue
                ta = target_ledger.get("advisor")
                if _blank(ta):
                    continue
                ta_resolved = index.resolve(str(ta), type_filter="advisor",
                                            allowed_dirs=["03-Advisors"])
                if not ta_resolved.ok or ta_resolved.path != doc.relpath:
                    continue
                ledger_found = True
                rs = target_ledger.get("resolution_status")
                if rs:
                    resolved_ledger_statuses.append(rs)
                assessed = target_ledger.get("assessed_at")
                if not _blank(assessed):
                    ledger_dates.append((str(assessed), target.relpath))
        if not ledger_found:
            out.append(_f(doc, "IDR105",
                          "identity_resolution_status requires identity_evidence pointing "
                          "to an identity_ledger Evidence for this advisor",
                          field=ADVISOR_EVIDENCE_FIELD))
        elif status == "RESOLVED" and "RESOLVED" not in resolved_ledger_statuses:
            out.append(_f(doc, "IDR106",
                          "advisor RESOLVED requires a referenced identity_ledger "
                          "with resolution_status RESOLVED",
                          field=ADVISOR_STATUS_FIELD))
        if ledger_found and ledger_dates and not _blank(checked):
            ledger_dates.sort(reverse=True)
            latest_assessed = ledger_dates[0][0]
            if checked != latest_assessed:
                out.append(_f(doc, "IDR113",
                              "identity_checked_at must equal the latest referenced "
                              "identity_ledger assessed_at",
                              field=ADVISOR_CHECKED_AT_FIELD,
                              details={"identity_checked_at": checked,
                                       "latest_ledger_assessed_at": latest_assessed,
                                       "latest_ledger": ledger_dates[0][1]}))
    else:
        if not _blank(d.get(ADVISOR_CHECKED_AT_FIELD)):
            out.append(_f(doc, "IDR114",
                          "identity_checked_at present while identity_resolution_status blank",
                          severity=Severity.WARNING, field=ADVISOR_CHECKED_AT_FIELD))
        if not _blank(d.get(ADVISOR_SUMMARY_FIELD)):
            out.append(_f(doc, "IDR107",
                          "identity_summary present while identity_resolution_status blank",
                          severity=Severity.WARNING, field=ADVISOR_SUMMARY_FIELD))
        if not _blank(d.get(ADVISOR_EVIDENCE_FIELD)):
            out.append(_f(doc, "IDR108",
                          "identity_evidence present while identity_resolution_status blank",
                          severity=Severity.WARNING, field=ADVISOR_EVIDENCE_FIELD))

    summary = d.get(ADVISOR_SUMMARY_FIELD)
    if not _blank(summary) and not isinstance(summary, str):
        out.append(_f(doc, "IDR109", "identity_summary must be a string",
                      field=ADVISOR_SUMMARY_FIELD))
    ev = d.get(ADVISOR_EVIDENCE_FIELD)
    if ev not in (None, ""):
        if not isinstance(ev, list):
            out.append(_f(doc, "IDR110", "identity_evidence must be a list",
                          field=ADVISOR_EVIDENCE_FIELD))
    return out


# ---------------------------------------------------------------------------
# Cross-artifact consistency (Advisor summary <-> identity Evidence)
# ---------------------------------------------------------------------------

def check_identity_consistency(docs: dict[str, Doc], index: LinkIndex,
                               *, focus_paths: set[str] | None = None) -> list[Finding]:
    """Repo-level consistency over a snapshot. Advisor identity conclusions must
    not drift from the latest identity_ledger Evidence for the same person.

    focus_paths limits emitted findings in staged mode (an Advisor is relevant
    when the Advisor itself or one of its identity Evidence docs is staged).
    """
    out: list[Finding] = []
    ledgers_by_advisor: dict[str, list[Doc]] = {}
    for doc in docs.values():
        ledger = doc.data.get("identity_ledger")
        if not isinstance(ledger, dict):
            continue
        raw = ledger.get("advisor")
        if _blank(raw):
            continue
        resolved = index.resolve(str(raw), type_filter="advisor",
                                 allowed_dirs=["03-Advisors"])
        if not resolved.ok:
            continue
        ledgers_by_advisor.setdefault(resolved.path, []).append(doc)
    for path, advisor in docs.items():
        if advisor.data.get("type") != "advisor":
            continue
        related = ledgers_by_advisor.get(path, [])
        if focus_paths is not None and path not in focus_paths and \
                not any(x.relpath in focus_paths for x in related):
            continue
        status = advisor.data.get(ADVISOR_STATUS_FIELD)
        if not related:
            continue
        related.sort(key=lambda x: (str(x.data.get("identity_ledger", {}).get("assessed_at") or ""),
                                    x.relpath), reverse=True)
        latest_ledger = related[0].data.get("identity_ledger", {}) or {}
        latest_status = latest_ledger.get("resolution_status")
        if status and latest_status and status != latest_status:
            out.append(_f(advisor, "IDR201",
                          f"advisor identity_resolution_status={status!r} differs from "
                          f"latest identity_ledger status={latest_status!r}",
                          severity=Severity.WARNING,
                          field=ADVISOR_STATUS_FIELD,
                          details={"latest_ledger": related[0].relpath}))
        if not status:
            out.append(_f(advisor, "IDR202",
                          "identity_ledger Evidence exists but Advisor carries no "
                          "identity_resolution_status",
                          severity=Severity.WARNING,
                          field=ADVISOR_STATUS_FIELD,
                          details={"latest_ledger": related[0].relpath}))
    return out
