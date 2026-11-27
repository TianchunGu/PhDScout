"""G4 - Evidence / Mentoring overlay and conservative group interpretation.

`GRAPH DISCOVERS STRUCTURE; EVIDENCE EXPLAINS RELATION.`

This module consumes an explicit, evidence-backed **overlay manifest** and
joins it onto runtime nodes. It never infers a relation from graph topology,
and it fails closed when an assertion is not evidence-backed:

- `amp_role != UNRESOLVED` with empty `evidence_refs` -> hard error;
- a person the overlay does not know stays `UNRESOLVED` / `unknown`;
- a matched node whose identity was already claimed by another entry -> error
  (a node may not carry two canonical persons).

Community labels are NON-CANONICAL interpretation strings only. Nothing here
writes to `mentoring_ledger`, `05-Evidence/`, or any Advisor field, and no
label may be promoted into a canonical relation without a separate Evidence
investigation.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from .model import (
    AmpRole, CommunityLabel, IdentityState, OverlayEntry, RelationState,
    TemporalScope,
)


class OverlayError(RuntimeError):
    """Raised when an overlay assertion is not evidence-backed or ambiguous."""


#: Below this relation coverage a community label is explicitly marked as
#: describing only the evidence-backed subset of the cluster.
LOW_COVERAGE_THRESHOLD = 0.3
#: At or above this coverage a rank-and-file majority of the cluster carries
#: evidence; below it the label must not use majority wording.
MAJORITY_COVERAGE_THRESHOLD = 0.5


def evidence_basis(coverage: float, resolved_members: int) -> dict:
    """Three-state evidence basis for a NON-CANONICAL community label.

    Frozen semantics (no "majority" wording below 50%):

        coverage == 0        -> NO_RELATION_EVIDENCE
        0 < coverage < 0.50  -> LABEL_DESCRIBES_EVIDENCE_BACKED_SUBSET_ONLY
        coverage >= 0.50     -> LABEL_DESCRIBES_MAJORITY_EVIDENCE

    `confidence` is a separate axis (0.50 / 0.30 thresholds) and is NOT the
    same thing as `basis_state`.
    """
    if coverage <= 0.0:
        basis = "NO_RELATION_EVIDENCE"
    elif coverage < MAJORITY_COVERAGE_THRESHOLD:
        basis = "LABEL_DESCRIBES_EVIDENCE_BACKED_SUBSET_ONLY"
    else:
        basis = "LABEL_DESCRIBES_MAJORITY_EVIDENCE"
    return {
        "resolved_members": resolved_members,
        "coverage": coverage,
        "coverage_state": ("NO_RELATION_EVIDENCE" if coverage <= 0.0
                           else "SUBSET_ONLY_COVERAGE"
                           if coverage < MAJORITY_COVERAGE_THRESHOLD
                           else "MAJORITY_COVERAGE"),
        "low_coverage": coverage < LOW_COVERAGE_THRESHOLD,
        "confidence": ("HIGH" if coverage >= MAJORITY_COVERAGE_THRESHOLD
                       else "MEDIUM" if coverage >= LOW_COVERAGE_THRESHOLD
                       else "LOW"),
        "basis_state": basis,
    }


def load_overlay(path: str | Path) -> tuple[list[OverlayEntry], dict]:
    """Load and validate the overlay manifest (fail closed)."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or "people" not in raw:
        raise OverlayError("overlay manifest must be an object with 'people'")
    entries: list[OverlayEntry] = []
    seen_ids: set[str] = set()
    for item in raw["people"]:
        cid = str(item.get("canonical_person_id") or "").strip()
        name = str(item.get("display_name") or "").strip()
        role = str(item.get("amp_role") or "").strip()
        if not cid or not name:
            raise OverlayError(
                f"overlay entry missing canonical_person_id/display_name: {item!r}")
        if cid in seen_ids:
            raise OverlayError(f"duplicate canonical_person_id: {cid}")
        seen_ids.add(cid)
        if role not in AmpRole.ALL:
            raise OverlayError(f"{cid}: invalid amp_role {role!r}")
        refs = [str(r).strip() for r in (item.get("evidence_refs") or [])]
        if role != AmpRole.UNRESOLVED and not refs:
            raise OverlayError(
                f"{cid}: amp_role={role} requires non-empty evidence_refs "
                f"(relation facts must be evidence-backed)")
        if any(not r for r in refs):
            raise OverlayError(f"{cid}: empty evidence_ref string")
        relation_state = str(
            item.get("relation_state") or RelationState.UNRESOLVED).strip()
        if relation_state not in (RelationState.LEDGER,
                                  RelationState.NOT_ESTABLISHED,
                                  RelationState.UNRESOLVED):
            raise OverlayError(f"{cid}: invalid relation_state {relation_state!r}")
        if relation_state == RelationState.LEDGER and not refs:
            raise OverlayError(f"{cid}: LEDGER relation requires evidence_refs")
        identity_state = str(
            item.get("identity_state") or IdentityState.UNRESOLVED).strip()
        if identity_state not in (IdentityState.RESOLVED, IdentityState.UNRESOLVED):
            raise OverlayError(f"{cid}: invalid identity_state {identity_state!r}")
        temporal_scope = str(
            item.get("temporal_scope") or TemporalScope.UNKNOWN).strip()
        if temporal_scope not in TemporalScope.ALL:
            raise OverlayError(f"{cid}: invalid temporal_scope {temporal_scope!r}")
        pids = [str(p).strip() for p in (item.get("match_pids") or [])]
        names = [" ".join(str(n).split())
                 for n in (item.get("match_display_names") or [])]
        if not pids and not names:
            raise OverlayError(
                f"{cid}: needs match_pids or match_display_names (explicit)")
        entries.append(OverlayEntry(
            canonical_person_id=cid,
            display_name=name,
            amp_role=role,
            identity_state=identity_state,
            relation_state=relation_state,
            ledger_relation=str(item.get("ledger_relation") or ""),
            affiliation=str(item.get("affiliation") or ""),
            period=str(item.get("period") or ""),
            match_pids=pids,
            match_display_names=names,
            evidence_refs=refs,
            temporal_scope=temporal_scope,
            notes=str(item.get("notes") or ""),
        ))
    meta = {
        "overlay_path": str(path),
        "declared_people": len(entries),
        "schema": raw.get("schema", ""),
        "target_canonical_person_id": raw.get("target_canonical_person_id", ""),
    }
    return entries, meta


def _match_nodes(entry: OverlayEntry, nodes: dict) -> list[str]:
    hits: set[str] = set()
    for pid in entry.match_pids:
        key = f"pid:{pid}"
        if key in nodes:
            hits.add(key)
    for name in entry.match_display_names:
        for key, node in nodes.items():
            if name in node.display_names:
                hits.add(key)
    return sorted(hits)


def bind_overlay(nodes: dict, entries: list[OverlayEntry]) -> tuple[dict, dict]:
    """Join evidence-backed assertions onto runtime author nodes.

    Returns `(node_overlay, overlay_summary)`. No structure is involved:
    binding and label interpretation are deliberately separable so that the
    same binding can label more than one structural view.
    """
    by_node: dict[str, OverlayEntry] = {}
    unmatched: list[str] = []
    ambiguous: list[str] = []
    for entry in entries:
        matched = _match_nodes(entry, nodes)
        if not matched:
            unmatched.append(entry.canonical_person_id)
            continue
        for key in matched:
            if key in by_node:
                ambiguous.append(f"{key}:{by_node[key].canonical_person_id}"
                                 f"/{entry.canonical_person_id}")
                continue
            by_node[key] = entry
            node = nodes[key]
            node.canonical_person_id = entry.canonical_person_id
            node.source_refs = list(entry.evidence_refs)
    if ambiguous:
        raise OverlayError(
            "one runtime node matched by multiple canonical persons: "
            + ", ".join(sorted(ambiguous)))

    node_overlay: dict[str, dict] = {}
    for key, node in sorted(nodes.items()):
        entry = by_node.get(key)
        if entry is None:
            node_overlay[key] = {
                "canonical_person_id": None,
                "identity_state": node.identity_state,
                "amp_role": AmpRole.UNRESOLVED,
                "relation_state": RelationState.UNRESOLVED,
                "ledger_relation": "",
                "affiliation": "",
                "temporal_scope": TemporalScope.UNKNOWN,
                "evidence_refs": [],
                "state": "UNKNOWN_STAYS_UNKNOWN",
            }
        else:
            node_overlay[key] = {
                "canonical_person_id": entry.canonical_person_id,
                "identity_state": entry.identity_state,
                "amp_role": entry.amp_role,
                "relation_state": entry.relation_state,
                "ledger_relation": entry.ledger_relation,
                "affiliation": entry.affiliation,
                "temporal_scope": entry.temporal_scope,
                "evidence_refs": list(entry.evidence_refs),
                "state": "EVIDENCE_BACKED",
            }

    resolved_nodes = [k for k, v in node_overlay.items()
                      if v["amp_role"] != AmpRole.UNRESOLVED]
    role_counts = Counter(v["amp_role"] for v in node_overlay.values())

    overlay_summary = {
        "declared_people": len(entries),
        "matched_nodes": len(by_node),
        "unmatched_people": sorted(unmatched),
        "nodes_with_relation_evidence": len(resolved_nodes),
        "nodes_unknown": len(node_overlay) - len(resolved_nodes),
        "role_counts": dict(sorted(role_counts.items())),
        "unknown_stays_unknown": True,
        "graph_creates_relation_fact": False,
    }
    return node_overlay, overlay_summary


def label_structure(structure: dict, node_overlay: dict) -> dict:
    """Attach NON-CANONICAL community interpretation to a structural view."""
    labelled = dict(structure)
    labelled["community_interpretation"] = _label_communities(
        structure, node_overlay)
    return labelled


def apply_overlay(nodes: dict, structure: dict, entries: list[OverlayEntry], *,
                  target_key: str) -> dict:
    """Backward-compatible single-view wrapper (bind + label)."""
    node_overlay, overlay_summary = bind_overlay(nodes, entries)
    structure = label_structure(structure, node_overlay)
    return {"node_overlay": node_overlay, "overlay_summary": overlay_summary,
            "structure": structure}


def _label_communities(structure: dict, node_overlay: dict) -> dict:
    if structure.get("structural_state") != "OK":
        return {
            "state": "NOT_AVAILABLE",
            "reason": structure.get("structural_state"),
            "labels": [],
        }
    labels: list[dict] = []
    for community in structure.get("communities", []):
        members = community["members"]
        roles = [node_overlay[m]["amp_role"] for m in members]
        scopes = [node_overlay[m]["temporal_scope"] for m in members]
        resolved = [r for r in roles if r != AmpRole.UNRESOLVED]
        counts = Counter(roles)
        external = counts[AmpRole.EXTERNAL_COLLABORATOR]
        student = sum(counts[r] for r in AmpRole.STUDENT)
        advisor = counts[AmpRole.ADVISOR]
        faculty = counts[AmpRole.OTHER_FACULTY]
        unresolved = counts[AmpRole.UNRESOLVED]
        coverage = round(len(resolved) / len(members), 6) if members else 0.0

        if not resolved:
            label = CommunityLabel.INSUFFICIENT_RELATION_EVIDENCE
        elif external and (student or advisor):
            label = CommunityLabel.MIXED_CLUSTER
        elif external:
            label = CommunityLabel.EXTERNAL_COLLABORATION_CLUSTER
            if all(s == TemporalScope.HISTORICAL
                   for r, s in zip(roles, scopes)
                   if r != AmpRole.UNRESOLVED):
                label = CommunityLabel.HISTORICAL_COLLABORATION_CLUSTER
        elif student:
            label = CommunityLabel.EVIDENCE_BACKED_LAB_CORE_CANDIDATE
        else:
            label = CommunityLabel.INTERNAL_COLLABORATION_CLUSTER

        labels.append({
            "community_id": community["community_id"],
            "label": label,
            "label_state": "NON_CANONICAL",
            "size": len(members),
            "relation_coverage": coverage,
            "role_counts": dict(sorted(counts.items())),
            "resolved_members": len(resolved),
            "unresolved_members": unresolved,
            "evidence_backed_student_count": student,
            "external_collaborator_count": external,
            "other_faculty_count": faculty,
            "advisor_count": advisor,
            "evidence_basis": evidence_basis(coverage, len(resolved)),
            "canonical_relation_write": False,
        })
    return {
        "state": "OK",
        "rule": ("cluster membership + evidence-backed roles only; "
                 "no topology-derived relation"),
        "labels": labels,
    }
