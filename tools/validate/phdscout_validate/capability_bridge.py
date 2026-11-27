"""DM-5 Capability Inventory / Capability Bridge V1.

This module owns the deterministic mechanical contract only:

* Profile capability items are demonstrated, Evidence-backed capabilities.
* Advisor requirements are Evidence-backed research capability needs.
* Persisted mappings use the frozen DIRECT / TRANSFERABLE / NEW_LEARNING /
  UNRESOLVED enum.
* Pivot cost is recomputed from CORE mappings only.

It never generates mappings, scores, rankings, probabilities, or mutations.
Semantic truth remains the responsibility of the Profile / Evidence / Advisor
authors and the repository governance workflow.
"""

from __future__ import annotations

import datetime
import os
import re
from dataclasses import dataclass, field
from typing import Any, Optional

from .frontmatter import load_all_markdown
from .links import LinkIndex
from .model import Doc, Finding, Severity


CAPABILITY_INVENTORY_CONTRACT_VERSION = 1
CAPABILITY_BRIDGE_CONTRACT_VERSION = 1

TRANSFER_CLASSES = frozenset({
    "DIRECT", "TRANSFERABLE", "NEW_LEARNING", "UNRESOLVED",
})
REQUIREMENT_ROLES = frozenset({"CORE", "SECONDARY"})
PIVOT_COST_CLASSES = frozenset({"LOW", "MEDIUM", "HIGH", "UNRESOLVED"})

SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

INVENTORY_KEYS = (
    "capability_inventory_contract_version",
    "capability_inventory_version",
    "capability_inventory_as_of",
    "capabilities",
)
BRIDGE_KEYS = ("capability_bridge_contract_version", "capability_bridge")

CAPABILITY_REQUIRED_KEYS = (
    "capability_id", "label", "summary", "evidence_refs", "boundary",
)
REQUIREMENT_REQUIRED_KEYS = (
    "requirement_id", "label", "role", "advisor_evidence_refs",
)
MAPPING_REQUIRED_KEYS = (
    "requirement_id", "transfer_class", "applicant_capability_ids", "rationale",
)

# Explicitly frozen non-goals. The scan is limited to the two DM-5 blocks, so
# unrelated canonical fields such as Advisor.score_total are not implicated.
FORBIDDEN_DM5_KEYS = frozenset({
    "score", "skill_score", "fit_score", "match_score", "match_score_v2",
    "priority_score", "pivot_score", "pivot_cost_score",
    "capability_score", "compatibility_score", "recommendation_score",
    "ranking_score", "research_strength_score", "research_value_score",
    "information_gain_score", "admission_probability", "advisor_probability",
    "fit_probability", "recommendation_probability", "match_percentage",
    "expert_percent",
    "confidence_percent", "capability_strength", "ranking", "level",
    "embedding_similarity", "vector_similarity",
})


def _finding(
    doc: Doc,
    rule_id: str,
    message: str,
    *,
    severity: Severity = Severity.ERROR,
    field_name: Optional[str] = None,
    details: Optional[dict[str, Any]] = None,
) -> Finding:
    return Finding(
        rule_id=rule_id,
        severity=severity,
        path=doc.relpath,
        message=message,
        field=field_name,
        details=details,
    )


def _blank(value: Any) -> bool:
    return value is None or value == "" or value == []


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.isoformat()
    return str(value).strip()


def _valid_iso_date(value: Any) -> bool:
    raw = _text(value)
    if not ISO_DATE_RE.match(raw):
        return False
    try:
        datetime.date.fromisoformat(raw)
    except ValueError:
        return False
    return True


def _positive_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _block_present(data: dict[str, Any], keys: tuple[str, ...]) -> bool:
    return any(key in data and not _blank(data.get(key)) for key in keys)


def _walk_forbidden(value: Any, path: str = "") -> list[str]:
    hits: list[str] = []
    if isinstance(value, dict):
        for raw_key, child in value.items():
            key = str(raw_key)
            child_path = f"{path}.{key}" if path else key
            if key in FORBIDDEN_DM5_KEYS:
                hits.append(child_path)
            hits.extend(_walk_forbidden(child, child_path))
    elif isinstance(value, list):
        for pos, child in enumerate(value):
            hits.extend(_walk_forbidden(child, f"{path}[{pos}]"))
    return hits


def _validate_evidence_refs(
    doc: Doc,
    refs: Any,
    link_index: LinkIndex,
    *,
    empty_rule: str,
    link_rule: str,
    field_name: str,
) -> list[Finding]:
    out: list[Finding] = []
    if not isinstance(refs, list) or not refs:
        return [_finding(
            doc,
            empty_rule,
            f"{field_name} must be a non-empty list of Evidence links",
            field_name=field_name,
        )]
    for raw in refs:
        if not isinstance(raw, str):
            out.append(_finding(
                doc, link_rule, f"{field_name} entry must be an Obsidian link",
                field_name=field_name,
            ))
            continue
        resolved = link_index.resolve(
            raw, type_filter="evidence", allowed_dirs=["05-Evidence"],
        )
        if not resolved.ok:
            out.append(_finding(
                doc,
                link_rule,
                f"{field_name} link must resolve to Evidence: {raw!r} "
                f"({resolved.reason})",
                field_name=field_name,
            ))
    return out


def capability_inventory(profile_doc: Optional[Doc]) -> dict[str, dict[str, Any]]:
    """Return capability_id -> item for a valid-looking current inventory.

    This helper is intentionally non-validating; callers must use
    ``check_capability_inventory`` for findings.
    """
    if profile_doc is None:
        return {}
    raw = profile_doc.data.get("capabilities")
    if not isinstance(raw, list):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for item in raw:
        if not isinstance(item, dict):
            continue
        capability_id = _text(item.get("capability_id"))
        if capability_id and capability_id not in out:
            out[capability_id] = item
    return out


def check_capability_inventory(doc: Doc, link_index: LinkIndex) -> list[Finding]:
    """Validate the optional Profile Capability Inventory V1 (CAP*)."""
    data = doc.data
    if not _block_present(data, INVENTORY_KEYS):
        return []  # Legacy Profile: optional / touch-on-write.

    out: list[Finding] = []
    missing = [key for key in INVENTORY_KEYS if key not in data or _blank(data.get(key))]
    if missing:
        out.append(_finding(
            doc, "CAP001", f"incomplete capability inventory: {', '.join(missing)}",
            field_name="capabilities", details={"missing": missing},
        ))

    contract_version = data.get("capability_inventory_contract_version")
    if contract_version != CAPABILITY_INVENTORY_CONTRACT_VERSION:
        out.append(_finding(
            doc, "CAP002", "capability_inventory_contract_version must be integer 1",
            field_name="capability_inventory_contract_version",
        ))
    if not _positive_int(data.get("capability_inventory_version")):
        out.append(_finding(
            doc, "CAP003", "capability_inventory_version must be a positive integer",
            field_name="capability_inventory_version",
        ))
    if not _valid_iso_date(data.get("capability_inventory_as_of")):
        out.append(_finding(
            doc, "CAP004", "capability_inventory_as_of must be ISO YYYY-MM-DD",
            field_name="capability_inventory_as_of",
        ))

    capabilities = data.get("capabilities")
    if not isinstance(capabilities, list) or not capabilities:
        out.append(_finding(
            doc, "CAP005", "capabilities must be a non-empty list",
            field_name="capabilities",
        ))
        capabilities = []

    seen: set[str] = set()
    for pos, item in enumerate(capabilities):
        prefix = f"capabilities[{pos}]"
        if not isinstance(item, dict):
            out.append(_finding(
                doc, "CAP006", f"{prefix} must be a mapping",
                field_name="capabilities",
            ))
            continue
        missing_item = [key for key in CAPABILITY_REQUIRED_KEYS if key not in item]
        if missing_item:
            out.append(_finding(
                doc, "CAP006", f"{prefix} missing: {', '.join(missing_item)}",
                field_name="capabilities", details={"missing": missing_item},
            ))

        capability_id = _text(item.get("capability_id"))
        if not capability_id or not SLUG_RE.match(capability_id):
            out.append(_finding(
                doc, "CAP007", f"{prefix}.capability_id must be a stable lowercase slug",
                field_name="capability_id",
            ))
        elif capability_id in seen:
            out.append(_finding(
                doc, "CAP008", f"duplicate capability_id: {capability_id!r}",
                field_name="capability_id",
            ))
        else:
            seen.add(capability_id)

        for key in ("label", "summary", "boundary"):
            if not isinstance(item.get(key), str) or not item.get(key, "").strip():
                out.append(_finding(
                    doc, "CAP009", f"{prefix}.{key} must be a non-blank string",
                    field_name=key,
                ))
        out.extend(_validate_evidence_refs(
            doc,
            item.get("evidence_refs"),
            link_index,
            empty_rule="CAP010",
            link_rule="CAP011",
            field_name=f"{prefix}.evidence_refs",
        ))

    forbidden = _walk_forbidden({
        key: data.get(key) for key in INVENTORY_KEYS if key in data
    })
    if forbidden:
        out.append(_finding(
            doc, "CAP012", "capability inventory contains forbidden scoring/ranking fields",
            field_name=forbidden[0], details={"fields": forbidden},
        ))
    return out


def derive_pivot_cost(requirements: Any, mappings: Any) -> Optional[str]:
    """Mechanically derive V1 pivot class from CORE mappings only."""
    if not isinstance(requirements, list) or not isinstance(mappings, list):
        return None
    role_by_id: dict[str, str] = {}
    for req in requirements:
        if isinstance(req, dict):
            req_id = _text(req.get("requirement_id"))
            role = _text(req.get("role"))
            if req_id and req_id not in role_by_id:
                role_by_id[req_id] = role
    mapping_by_id: dict[str, str] = {}
    for mapping in mappings:
        if isinstance(mapping, dict):
            req_id = _text(mapping.get("requirement_id"))
            transfer = _text(mapping.get("transfer_class"))
            if req_id and req_id not in mapping_by_id:
                mapping_by_id[req_id] = transfer

    core_ids = [req_id for req_id, role in role_by_id.items() if role == "CORE"]
    if not core_ids or any(req_id not in mapping_by_id for req_id in core_ids):
        return None
    classes = [mapping_by_id[req_id] for req_id in core_ids]
    if any(value not in TRANSFER_CLASSES for value in classes):
        return None
    if "UNRESOLVED" in classes:
        return "UNRESOLVED"
    if all(value == "NEW_LEARNING" for value in classes):
        return "HIGH"
    if all(value in {"DIRECT", "TRANSFERABLE"} for value in classes) and \
            "DIRECT" in classes:
        return "LOW"
    return "MEDIUM"


def check_capability_bridge(
    doc: Doc,
    link_index: LinkIndex,
    profile_doc: Optional[Doc],
    *,
    staged: bool = False,
) -> list[Finding]:
    """Validate the optional Advisor Capability Bridge V1 (CBR*)."""
    data = doc.data
    if not _block_present(data, BRIDGE_KEYS):
        return []  # Legacy/non-pilot Advisor: optional / touch-on-write.

    out: list[Finding] = []
    if data.get("capability_bridge_contract_version") != CAPABILITY_BRIDGE_CONTRACT_VERSION:
        out.append(_finding(
            doc, "CBR001", "capability_bridge_contract_version must be integer 1",
            field_name="capability_bridge_contract_version",
        ))
    bridge = data.get("capability_bridge")
    if not isinstance(bridge, dict):
        return out + [_finding(
            doc, "CBR002", "capability_bridge must be a non-empty mapping",
            field_name="capability_bridge",
        )]

    inventory = capability_inventory(profile_doc)
    profile_inventory_version = (
        profile_doc.data.get("capability_inventory_version")
        if profile_doc is not None else None
    )
    if not inventory or not _positive_int(profile_inventory_version):
        out.append(_finding(
            doc, "CBR003", "current Profile has no usable capability inventory",
            field_name="capability_inventory_version",
        ))

    bridge_inventory_version = bridge.get("capability_inventory_version")
    if not _positive_int(bridge_inventory_version):
        out.append(_finding(
            doc, "CBR004", "bridge capability_inventory_version must be a positive integer",
            field_name="capability_inventory_version",
        ))
    elif profile_inventory_version is not None and \
            str(bridge_inventory_version) != str(profile_inventory_version):
        out.append(_finding(
            doc,
            "CBR005",
            f"CAPABILITY_BRIDGE_STALE: bridge inventory version "
            f"{bridge_inventory_version!r} != current Profile "
            f"{profile_inventory_version!r}",
            severity=Severity.ERROR if staged else Severity.WARNING,
            field_name="capability_inventory_version",
        ))

    if not _valid_iso_date(bridge.get("assessed_at")):
        out.append(_finding(
            doc, "CBR006", "capability_bridge.assessed_at must be ISO YYYY-MM-DD",
            field_name="assessed_at",
        ))

    requirements = bridge.get("requirements")
    if not isinstance(requirements, list) or not requirements:
        out.append(_finding(
            doc, "CBR007", "requirements must be a non-empty list",
            field_name="requirements",
        ))
        requirements = []

    requirement_ids: list[str] = []
    seen_requirements: set[str] = set()
    core_count = 0
    for pos, requirement in enumerate(requirements):
        prefix = f"capability_bridge.requirements[{pos}]"
        if not isinstance(requirement, dict):
            out.append(_finding(
                doc, "CBR008", f"{prefix} must be a mapping",
                field_name="requirements",
            ))
            continue
        missing = [key for key in REQUIREMENT_REQUIRED_KEYS if key not in requirement]
        if missing:
            out.append(_finding(
                doc, "CBR008", f"{prefix} missing: {', '.join(missing)}",
                field_name="requirements", details={"missing": missing},
            ))
        req_id = _text(requirement.get("requirement_id"))
        if not req_id or not SLUG_RE.match(req_id):
            out.append(_finding(
                doc, "CBR009", f"{prefix}.requirement_id must be a stable lowercase slug",
                field_name="requirement_id",
            ))
        elif req_id in seen_requirements:
            out.append(_finding(
                doc, "CBR010", f"duplicate requirement_id: {req_id!r}",
                field_name="requirement_id",
            ))
        else:
            seen_requirements.add(req_id)
            requirement_ids.append(req_id)
        if not isinstance(requirement.get("label"), str) or \
                not requirement.get("label", "").strip():
            out.append(_finding(
                doc, "CBR011", f"{prefix}.label must be a non-blank string",
                field_name="label",
            ))
        role = requirement.get("role")
        if role not in REQUIREMENT_ROLES:
            out.append(_finding(
                doc, "CBR012", f"invalid requirement role: {role!r}",
                field_name="role",
            ))
        elif role == "CORE":
            core_count += 1
        out.extend(_validate_evidence_refs(
            doc,
            requirement.get("advisor_evidence_refs"),
            link_index,
            empty_rule="CBR013",
            link_rule="CBR014",
            field_name=f"{prefix}.advisor_evidence_refs",
        ))
    if requirements and core_count == 0:
        out.append(_finding(
            doc, "CBR015", "capability bridge must contain at least one CORE requirement",
            field_name="requirements",
        ))

    mappings = bridge.get("mappings")
    if not isinstance(mappings, list) or not mappings:
        out.append(_finding(
            doc, "CBR016", "mappings must be a non-empty list",
            field_name="mappings",
        ))
        mappings = []

    mapping_ids: list[str] = []
    seen_mappings: set[str] = set()
    for pos, mapping in enumerate(mappings):
        prefix = f"capability_bridge.mappings[{pos}]"
        if not isinstance(mapping, dict):
            out.append(_finding(
                doc, "CBR017", f"{prefix} must be a mapping", field_name="mappings",
            ))
            continue
        missing = [key for key in MAPPING_REQUIRED_KEYS if key not in mapping]
        if missing:
            out.append(_finding(
                doc, "CBR017", f"{prefix} missing: {', '.join(missing)}",
                field_name="mappings", details={"missing": missing},
            ))
        req_id = _text(mapping.get("requirement_id"))
        if req_id in seen_mappings:
            out.append(_finding(
                doc, "CBR018", f"duplicate mapping for requirement_id: {req_id!r}",
                field_name="requirement_id",
            ))
        elif req_id:
            seen_mappings.add(req_id)
            mapping_ids.append(req_id)
        if req_id and req_id not in seen_requirements:
            out.append(_finding(
                doc, "CBR019", f"orphan mapping requirement_id: {req_id!r}",
                field_name="requirement_id",
            ))

        transfer_class = mapping.get("transfer_class")
        if transfer_class not in TRANSFER_CLASSES:
            out.append(_finding(
                doc, "CBR020", f"invalid transfer_class: {transfer_class!r}",
                field_name="transfer_class",
            ))
        capability_ids = mapping.get("applicant_capability_ids")
        if not isinstance(capability_ids, list):
            out.append(_finding(
                doc, "CBR021", "applicant_capability_ids must be a list",
                field_name="applicant_capability_ids",
            ))
            capability_ids = []
        if transfer_class in {"DIRECT", "TRANSFERABLE"} and not capability_ids:
            out.append(_finding(
                doc,
                "CBR022",
                f"{transfer_class} mapping requires at least one applicant capability",
                field_name="applicant_capability_ids",
            ))
        for capability_id in capability_ids:
            if not isinstance(capability_id, str) or capability_id not in inventory:
                out.append(_finding(
                    doc,
                    "CBR023",
                    f"unknown applicant capability_id: {capability_id!r}",
                    field_name="applicant_capability_ids",
                ))
        if not isinstance(mapping.get("rationale"), str) or \
                not mapping.get("rationale", "").strip():
            out.append(_finding(
                doc, "CBR024", f"{prefix}.rationale must be a non-blank string",
                field_name="rationale",
            ))

    missing_mappings = sorted(set(requirement_ids) - set(mapping_ids))
    if missing_mappings:
        out.append(_finding(
            doc,
            "CBR025",
            "every requirement must have exactly one mapping",
            field_name="mappings",
            details={"missing_requirement_ids": missing_mappings},
        ))

    stored_pivot = bridge.get("pivot_cost_class")
    if stored_pivot not in PIVOT_COST_CLASSES:
        out.append(_finding(
            doc, "CBR026", f"invalid pivot_cost_class: {stored_pivot!r}",
            field_name="pivot_cost_class",
        ))
    expected_pivot = derive_pivot_cost(requirements, mappings)
    if expected_pivot is not None and stored_pivot in PIVOT_COST_CLASSES and \
            stored_pivot != expected_pivot:
        out.append(_finding(
            doc,
            "CBR027",
            f"pivot_cost_class mismatch: stored={stored_pivot}, "
            f"derived={expected_pivot}",
            field_name="pivot_cost_class",
            details={"stored": stored_pivot, "derived": expected_pivot},
        ))

    forbidden = _walk_forbidden(bridge)
    if forbidden:
        out.append(_finding(
            doc, "CBR028", "capability bridge contains forbidden scoring/ranking fields",
            field_name=forbidden[0], details={"fields": forbidden},
        ))
    return out


# ---------------------------------------------------------------------------
# Read-only report helpers
# ---------------------------------------------------------------------------


@dataclass
class BridgeContext:
    repo: str
    by_rel: dict[str, Doc]
    index: LinkIndex
    profile: Optional[Doc]
    advisors: list[Doc] = field(default_factory=list)
    evidences: list[Doc] = field(default_factory=list)


def load_bridge_context(repo: str) -> BridgeContext:
    root = os.path.abspath(repo)
    docs = load_all_markdown(root, ["01-Profile", "03-Advisors", "05-Evidence"])
    by_rel = {doc.relpath: doc for doc in docs if doc.has_frontmatter}
    profile = next((doc for doc in docs if doc.relpath.startswith("01-Profile/")
                    and (doc.data.get("type") == "profile"
                         or "profile_version" in doc.data)), None)
    advisors = sorted(
        (doc for doc in docs if doc.data.get("type") == "advisor"),
        key=lambda doc: doc.relpath,
    )
    evidences = sorted(
        (doc for doc in docs if doc.data.get("type") == "evidence"),
        key=lambda doc: doc.relpath,
    )
    return BridgeContext(
        repo=root,
        by_rel=by_rel,
        index=LinkIndex(by_rel),
        profile=profile,
        advisors=advisors,
        evidences=evidences,
    )


def advisor_display_name(doc: Doc) -> str:
    school = _text(doc.data.get("school"))
    name = _text(doc.data.get("name"))
    if school and name:
        return f"{school}-{name}"
    return os.path.basename(doc.relpath).removesuffix(".md")


def resolve_advisor(ctx: BridgeContext, raw: str) -> Optional[Doc]:
    wanted = raw.strip()
    matches: list[Doc] = []
    for doc in ctx.advisors:
        if advisor_display_name(doc) == wanted or \
                doc.relpath.endswith(f"/{wanted}.md") or \
                _text(doc.data.get("name")) == wanted:
            matches.append(doc)
    unique = {doc.relpath: doc for doc in matches}
    if len(unique) == 1:
        return next(iter(unique.values()))
    if not unique:
        return None
    raise ValueError(
        f"ambiguous advisor name {raw!r}: {', '.join(sorted(unique))}")


def _evidence_currentness_flags(
    ctx: BridgeContext, requirement: dict[str, Any]
) -> list[str]:
    refs = requirement.get("advisor_evidence_refs")
    if not isinstance(refs, list) or not refs:
        return []
    states: list[str] = []
    for raw in refs:
        if not isinstance(raw, str):
            continue
        resolved = ctx.index.resolve(
            raw, type_filter="evidence", allowed_dirs=["05-Evidence"],
        )
        if resolved.ok and resolved.path in ctx.by_rel:
            states.append(_text(ctx.by_rel[resolved.path].data.get("currentness")))
    if states and all(state in {"HISTORICAL", "SUPERSEDED"} for state in states):
        return ["REQUIREMENT_CURRENTNESS_WARNING"]
    return []


def build_bridge_report(
    ctx: BridgeContext,
    advisor_doc: Doc,
    as_of: datetime.date,
) -> dict[str, Any]:
    inventory = capability_inventory(ctx.profile)
    current_inventory_version = (
        ctx.profile.data.get("capability_inventory_version")
        if ctx.profile is not None else None
    )
    base: dict[str, Any] = {
        "format": "phdscout-dm5-capability-bridge-report-v1",
        "mode": "READ_ONLY_OFFLINE_DETERMINISTIC",
        "as_of": as_of.isoformat(),
        "advisor": advisor_display_name(advisor_doc),
        "advisor_path": advisor_doc.relpath,
        "capability_inventory_version": current_inventory_version,
        "guardrails": [
            "NO SCORE GENERATED",
            "NO PRIORITY CHANGE",
            "NO ADMISSION PROBABILITY",
        ],
    }
    bridge = advisor_doc.data.get("capability_bridge")
    if not isinstance(bridge, dict):
        return {
            **base,
            "status": "NO_CAPABILITY_BRIDGE",
            "requirements": [],
            "staleness_flags": [],
        }

    mappings = bridge.get("mappings") if isinstance(bridge.get("mappings"), list) else []
    mapping_by_id = {
        _text(mapping.get("requirement_id")): mapping
        for mapping in mappings if isinstance(mapping, dict)
    }
    requirements = bridge.get("requirements") \
        if isinstance(bridge.get("requirements"), list) else []
    rows: list[dict[str, Any]] = []
    used_capability_ids: set[str] = set()
    for requirement in requirements:
        if not isinstance(requirement, dict):
            continue
        req_id = _text(requirement.get("requirement_id"))
        mapping = mapping_by_id.get(req_id, {})
        ids = mapping.get("applicant_capability_ids")
        ids = ids if isinstance(ids, list) else []
        used_capability_ids.update(
            capability_id for capability_id in ids
            if isinstance(capability_id, str) and capability_id in inventory
        )
        rows.append({
            "requirement_id": req_id,
            "label": _text(requirement.get("label")),
            "role": _text(requirement.get("role")),
            "advisor_evidence_refs": requirement.get("advisor_evidence_refs")
            if isinstance(requirement.get("advisor_evidence_refs"), list) else [],
            "transfer_class": _text(mapping.get("transfer_class")),
            "applicant_capability_ids": ids,
            "rationale": _text(mapping.get("rationale")),
            "currentness_flags": _evidence_currentness_flags(ctx, requirement),
        })

    bridge_inventory_version = bridge.get("capability_inventory_version")
    staleness_flags: list[str] = []
    if str(bridge_inventory_version) != str(current_inventory_version):
        staleness_flags.append("CAPABILITY_BRIDGE_STALE")
    assessed = _text(bridge.get("assessed_at"))
    if _valid_iso_date(assessed) and datetime.date.fromisoformat(assessed) > as_of:
        staleness_flags.append("BRIDGE_ASSESSED_AFTER_AS_OF")
    for row in rows:
        for flag in row["currentness_flags"]:
            staleness_flags.append(f"{flag}:{row['requirement_id']}")

    expected_pivot = derive_pivot_cost(requirements, mappings)
    stored_pivot = _text(bridge.get("pivot_cost_class"))
    transfer_counts = {
        transfer: sum(1 for row in rows if row["transfer_class"] == transfer)
        for transfer in ("DIRECT", "TRANSFERABLE", "NEW_LEARNING", "UNRESOLVED")
    }
    core_rows = [row for row in rows if row["role"] == "CORE"]
    secondary_rows = [row for row in rows if row["role"] == "SECONDARY"]
    return {
        **base,
        "status": "CAPABILITY_BRIDGE_PRESENT",
        "bridge_capability_inventory_version": bridge_inventory_version,
        "bridge_assessed_at": assessed,
        "requirements": rows,
        "counts": {
            "core": len(core_rows),
            "secondary": len(secondary_rows),
            **{key.lower(): value for key, value in transfer_counts.items()},
        },
        "pivot_cost_class": stored_pivot,
        "derived_pivot_cost_class": expected_pivot,
        "pivot_matches_derived": stored_pivot == expected_pivot,
        "unresolved_core_requirements": [
            row["requirement_id"] for row in core_rows
            if row["transfer_class"] == "UNRESOLVED"
        ],
        "used_capability_ids": sorted(used_capability_ids),
        "unused_capability_ids": sorted(set(inventory) - used_capability_ids),
        "staleness_flags": sorted(set(staleness_flags)),
    }
