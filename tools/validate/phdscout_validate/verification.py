"""Governance V1.3 Phase 1 — Independent Evidence Verification Contract rules.

The module is deliberately structural: it reads YAML and resolved relations,
never body prose and never the network. It verifies the mechanical audit
shape of a Verification Contract stored on a Deep Dive Log
(`verification_contract` + `verification_contract_version`), per
99-System/数据模型与字段规范.md §17.

What the validator CANNOT prove: that an LLM actually performed an
independent search before reading the initial answer (anti-confirmation-bias
procedure). That remains an Agent procedure / audit responsibility. The
validator never fabricates a "machine proved independence" claim.
"""

from __future__ import annotations

import re

from .links import LinkIndex
from .model import Doc, Finding, Severity

ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

VERIFICATION_STATUSES = frozenset({"CONFIRMED", "CORRECTED", "CONFLICT", "UNRESOLVED"})
VERIFICATION_SCOPES = frozenset({"HIGH_IMPACT_ONLY"})
VERIFICATION_CONTRACT_VERSION = 1

# Fields inside a single verification claim that the validator understands.
CLAIM_REQUIRED_KEYS = (
    "claim_id", "claim_class", "claim_question", "impact",
    "initial", "independent", "reconciliation",
)
CLAIM_SUB_REQUIRED = ("initial", "independent", "reconciliation")

# Reconciliation sub-structure required by each status.
RECON_STATUS_REQUIRED = {
    "CONFIRMED": ("value", "rationale", "reconciled_at"),
    "CORRECTED": ("value", "rationale", "reconciled_at"),
    "CONFLICT": ("value", "rationale", "reconciled_at"),
    "UNRESOLVED": ("value", "rationale", "reconciled_at"),
}


def _f(doc: Doc, rule: str, message: str, *, severity=Severity.ERROR,
       field: str | None = None, details: dict | None = None) -> Finding:
    return Finding(rule, severity, doc.relpath, message, field=field, details=details)


def _blank(value) -> bool:
    return value is None or value == "" or value == []


def _is_template(doc: Doc) -> bool:
    return doc.relpath.startswith("90-Templates/")


def _iso(value) -> bool:
    return bool(ISO_DATE_RE.fullmatch(str(value)))


def _validate_source_refs(doc: Doc, refs, index: LinkIndex, field: str,
                          *, allow_empty: bool = False,
                          require_nonempty: bool = False) -> list[Finding]:
    """Shared source_refs list validation. Returns findings."""
    out: list[Finding] = []
    if refs is None:
        if require_nonempty:
            out.append(_f(doc, "VER012", f"{field} must be a non-empty list", field=field))
        else:
            out.append(_f(doc, "VER012", f"{field} must be a list", field=field))
        return out
    if not isinstance(refs, list):
        out.append(_f(doc, "VER012", f"{field} must be a list (got {type(refs).__name__})",
                      field=field))
        return out
    if require_nonempty and not refs:
        out.append(_f(doc, "VER012", f"{field} must be non-empty", field=field))
    for ref in refs:
        resolved = index.resolve(str(ref), type_filter="evidence", allowed_dirs=["05-Evidence"])
        if not resolved.ok:
            out.append(_f(doc, "VER013", f"source_ref unresolvable: {ref!r}", field=field))
    return out


def check_verification_contract(doc: Doc, index: LinkIndex) -> list[Finding]:
    """Validate a Verification Contract declared on a Deep Dive Log."""
    out: list[Finding] = []
    d = doc.data
    template = _is_template(doc)

    # ------------------------------------------------------------------
    # Top-level version declaration
    # ------------------------------------------------------------------
    declared_version = d.get("verification_contract_version")
    if declared_version is None and template:
        # Template leaves version blank on purpose (Agent fills on semantic touch).
        return out
    if declared_version is None:
        # Actual deep-dive log without verification declaration: legacy by
        # default -> WARNING (V1.3 Phase 1 legacy compatibility). The staged
        # gate turns this into an ERROR for NEW Deep Dive Logs. Trivial
        # touches on legacy logs stay WARNING-only.
        out.append(_f(doc, "VER_LEGACY_LOG_NO_CONTRACT",
                      "legacy Deep Dive Log has no verification_contract_version",
                      severity=Severity.WARNING, field="verification_contract_version"))
        return out
    if declared_version != VERIFICATION_CONTRACT_VERSION:
        out.append(_f(doc, "VER001", f"verification_contract_version must equal "
                                      f"{VERIFICATION_CONTRACT_VERSION}",
                      field="verification_contract_version"))
        return out

    # ------------------------------------------------------------------
    # verification_contract block
    # ------------------------------------------------------------------
    block = d.get("verification_contract")
    if not isinstance(block, dict):
        out.append(_f(doc, "VER002", "verification_contract must be a mapping",
                      field="verification_contract"))
        return out

    version = block.get("version")
    if version != VERIFICATION_CONTRACT_VERSION:
        out.append(_f(doc, "VER003", f"verification_contract.version must equal "
                                      f"{VERIFICATION_CONTRACT_VERSION}",
                      field="verification_contract.version"))
    scope = block.get("scope")
    if scope not in VERIFICATION_SCOPES:
        out.append(_f(doc, "VER004", f"illegal verification scope: {scope!r}",
                      field="verification_contract.scope"))

    claims = block.get("claims")
    if not isinstance(claims, list):
        out.append(_f(doc, "VER005", "verification_contract.claims must be a list",
                      field="verification_contract.claims"))
        return out

    seen_ids: set[str] = set()
    for pos, claim in enumerate(claims):
        field = f"verification_contract.claims[{pos}]"
        if not isinstance(claim, dict):
            out.append(_f(doc, "VER006", "claim must be a mapping", field=field))
            continue
        out.extend(_check_claim(doc, claim, index, field, seen_ids))
    return out


def _check_claim(doc: Doc, claim: dict, index: LinkIndex, field: str,
                 seen_ids: set[str]) -> list[Finding]:
    """Validate one verification claim row."""
    out: list[Finding] = []

    # claim_id
    cid = claim.get("claim_id")
    if _blank(cid):
        out.append(_f(doc, "VER007", "claim_id is required", field=f"{field}.claim_id"))
    elif not isinstance(cid, str):
        out.append(_f(doc, "VER007", "claim_id must be a string", field=f"{field}.claim_id"))
    elif cid in seen_ids:
        out.append(_f(doc, "VER008", f"duplicate claim_id: {cid!r}", field=f"{field}.claim_id"))
    else:
        seen_ids.add(cid)

    if _blank(claim.get("claim_class")):
        out.append(_f(doc, "VER009", "claim_class is required", field=f"{field}.claim_class"))
    if _blank(claim.get("claim_question")):
        out.append(_f(doc, "VER010", "claim_question is required", field=f"{field}.claim_question"))
    impact = claim.get("impact")
    if impact not in ("HIGH",):
        out.append(_f(doc, "VER011", f"impact must be HIGH within HIGH_IMPACT_ONLY scope: "
                                     f"{impact!r}", field=f"{field}.impact"))

    for key in CLAIM_SUB_REQUIRED:
        sub = claim.get(key)
        if not isinstance(sub, dict):
            out.append(_f(doc, "VER014", f"claim {key} must be a mapping",
                          field=f"{field}.{key}"))
            continue
        out.extend(_check_sub(doc, key, sub, index, f"{field}.{key}"))

    # Status-specific structural rules (reconciliation is guaranteed dict by
    # the loop above when no VER014 fired; guard again for safety).
    rec = claim.get("reconciliation")
    if isinstance(rec, dict):
        status = rec.get("status")
        if status in VERIFICATION_STATUSES:
            out.extend(_check_status_rules(doc, claim, index, field))
    return out


def _check_sub(doc: Doc, key: str, sub: dict, index: LinkIndex, field: str) -> list[Finding]:
    """Validate initial / independent / reconciliation sub-structures.

    Required keys per block (kept intentionally minimal so a claim does not
    force dozens of unrelated YAML lines):
      - initial:         value, source_refs
      - independent:     value, source_refs, search_scope, searched_at
      - reconciliation:  status, value, rationale, reconciled_at
    """
    out: list[Finding] = []
    required = {
        "initial": ("value", "source_refs"),
        "independent": ("value", "source_refs", "search_scope", "searched_at"),
        "reconciliation": ("status", "value", "rationale", "reconciled_at"),
    }[key]

    missing = [k for k in required if k not in sub]
    if missing:
        out.append(_f(doc, "VER015", f"{key} missing required field(s)",
                      field=field, details={"missing": missing}))

    if key in ("initial", "independent"):
        refs = sub.get("source_refs")
        if refs is not None:
            out.extend(_validate_source_refs(doc, refs, index, f"{field}.source_refs"))

    if key == "independent":
        scope = sub.get("search_scope")
        if not isinstance(scope, list):
            out.append(_f(doc, "VER016", "independent.search_scope must be a list",
                          field=f"{field}.search_scope"))
        elif not scope:
            out.append(_f(doc, "VER016", "independent.search_scope must be non-empty",
                          field=f"{field}.search_scope"))
        searched = sub.get("searched_at")
        if not _blank(searched) and not _iso(searched):
            out.append(_f(doc, "VER017", "independent.searched_at must be ISO YYYY-MM-DD",
                          field=f"{field}.searched_at"))
        elif _blank(searched):
            out.append(_f(doc, "VER017", "independent.searched_at is required",
                          field=f"{field}.searched_at"))

    if key == "reconciliation":
        status = sub.get("status")
        if status not in VERIFICATION_STATUSES:
            out.append(_f(doc, "VER018", f"illegal verification status: {status!r}",
                          field=f"{field}.status"))
        else:
            rfield = f"{field}.rationale"
            if _blank(sub.get("rationale")):
                out.append(_f(doc, "VER019", f"{status} requires rationale", field=rfield))
            rdate = sub.get("reconciled_at")
            if not _blank(rdate) and not _iso(rdate):
                out.append(_f(doc, "VER020", "reconciliation.reconciled_at must be ISO "
                                             "YYYY-MM-DD", field=f"{field}.reconciled_at"))
            elif _blank(rdate):
                out.append(_f(doc, "VER020", "reconciliation.reconciled_at is required",
                              field=f"{field}.reconciled_at"))
    return out


def _check_status_rules(doc: Doc, claim: dict, index: LinkIndex, field: str) -> list[Finding]:
    """Cross-field rules per verification status."""
    out: list[Finding] = []
    initial = claim.get("initial") or {}
    independent = claim.get("independent") or {}
    reconciliation = claim.get("reconciliation") or {}
    status = reconciliation.get("status")

    # Helper: resolved value presence, with blank-string tolerated as
    # "deliberately empty"? No: a reconciled value must exist for all four
    # statuses (UNRESOLVED value may be an empty string only when genuinely
    # nothing could be established — but then rationale must say so). Keep the
    # requirement simple: value must be present (non-None). A blank string is
    # allowed only for UNRESOLVED.
    def _has_value(block: dict, key: str) -> bool:
        v = block.get(key)
        if status == "UNRESOLVED":
            return v is not None  # empty-string value acceptable for UNRESOLVED
        return not _blank(v)

    # Helper: does a side carry at least one non-empty, resolvable
    # 05-Evidence ref? Value presence alone is NOT evidence (a bare string
    # claim is not a source). This closes the "value-only competing evidence"
    # loophole: an audit record must trace to Evidence.
    def _has_resolved_evidence(block: dict) -> bool:
        if not isinstance(block, dict):
            return False
        refs = block.get("source_refs")
        if not isinstance(refs, list) or not refs:
            return False
        return any(index.resolve(str(r), type_filter="evidence",
                                 allowed_dirs=["05-Evidence"]).ok for r in refs)

    def _require_side_evidence(label: str, block: dict) -> None:
        if not _has_resolved_evidence(block):
            out.append(_f(doc, "VER025",
                          f"{status} requires non-empty resolvable {label}.source_refs",
                          field=f"{field}.{label}.source_refs"))

    if status == "CONFIRMED":
        for label, block in (("initial", initial), ("independent", independent)):
            if not _has_value(block, "value"):
                out.append(_f(doc, "VER021", f"CONFIRMED requires {label}.value",
                              field=f"{field}.{label}.value"))
            # CONFIRMED means the independent re-check obtained sufficient
            # support: both sides must trace to Evidence.
            _require_side_evidence(label, block)
        if not _has_value(reconciliation, "value"):
            out.append(_f(doc, "VER021", "CONFIRMED requires reconciliation.value",
                          field=f"{field}.reconciliation.value"))

    elif status == "CORRECTED":
        # Preserve-initial guarantee: initial value must still exist and must
        # not be silently overwritten by reconciled value (a CORRECTED claim
        # must carry a distinct reconciled value).
        if _blank(initial.get("value")):
            out.append(_f(doc, "VER022", "CORRECTED must preserve initial.value",
                          field=f"{field}.initial.value"))
        if not _has_value(independent, "value"):
            out.append(_f(doc, "VER022", "CORRECTED requires independent.value",
                          field=f"{field}.independent.value"))
        if not _has_value(reconciliation, "value"):
            out.append(_f(doc, "VER022", "CORRECTED requires reconciliation.value",
                          field=f"{field}.reconciliation.value"))
        # A correction is only auditable if both the old conclusion and the
        # new one are traced to Evidence.
        for label, block in (("initial", initial), ("independent", independent)):
            _require_side_evidence(label, block)
        # rationale already required by VER019; also require non-blank (VER019
        # fires on blank too because it uses _blank).
        if reconciliation.get("value") is not None and initial.get("value") is not None \
                and str(reconciliation.get("value")) == str(initial.get("value")) \
                and str(reconciliation.get("value")) != "":
            # A CORRECTED record whose reconciled value equals the initial
            # value is a red flag for "silent no-op"; but a legitimate
            # correction could re-state the corrected value. Keep this as a
            # guard only when initial and reconciled are IDENTICAL strings and
            # the status is CORRECTED — the correction must at least be
            # explainable by rationale. We do not hard-fail here because a
            # same-value CORRECTED may still carry a meaningful rationale
            # (e.g. "initial ambiguity resolved to the same number"). The
            # rationale is the enforceable part; leave a WARNING.
            out.append(_f(doc, "VER_WARNING_SAME_VALUE_CORRECTED",
                          "CORRECTED reconciled value equals initial value; verify rationale explains the correction",
                          severity=Severity.WARNING,
                          field=f"{field}.reconciliation.value"))

    elif status == "CONFLICT":
        # Both competing evidence sides must be present AND each side must
        # carry non-empty resolvable source_refs. A non-blank value alone is
        # NOT competing evidence — it must be traced to an Evidence record.
        for label, block in (("initial", initial), ("independent", independent)):
            if not _has_value(block, "value"):
                out.append(_f(doc, "VER023", f"CONFLICT requires {label}.value",
                              field=f"{field}.{label}.value"))
            _require_side_evidence(label, block)

    elif status == "UNRESOLVED":
        # independent.source_refs may be empty (nothing found), but
        # search_scope + searched_at + rationale must exist (already enforced
        # by VER016/VER017/VER019 for a dict independent/reconciliation). Add
        # cross-field guarantee here for robustness.
        if not isinstance(independent.get("search_scope"), list) or \
                not independent.get("search_scope"):
            out.append(_f(doc, "VER024", "UNRESOLVED requires independent.search_scope",
                          field=f"{field}.independent.search_scope"))
        if _blank(independent.get("searched_at")):
            out.append(_f(doc, "VER024", "UNRESOLVED requires independent.searched_at",
                          field=f"{field}.independent.searched_at"))
        if _blank(reconciliation.get("rationale")):
            out.append(_f(doc, "VER024", "UNRESOLVED requires reconciliation.rationale",
                          field=f"{field}.reconciliation.rationale"))
    return out
