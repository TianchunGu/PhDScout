"""Deterministic self-consistency checks over an RGI artifact.

These are the mechanical invariants the pilot witness and the test suite share.
They operate purely on the produced artifact (no repo access, no network), so a
failure is reproducible from the artifact alone.
"""

from __future__ import annotations

EVIDENCE_BASIS_STATES = (
    "NO_RELATION_EVIDENCE",
    "LABEL_DESCRIBES_EVIDENCE_BACKED_SUBSET_ONLY",
    "LABEL_DESCRIBES_MAJORITY_EVIDENCE",
)


def corpus_universe(artifact: dict) -> set[str]:
    """Every paper source_key the corpus claims to contain.

    Prefers the explicit corpus universe; falls back to the bipartite paper
    set only when the artifact predates that field.
    """
    corpus = artifact.get("corpus") or {}
    keys = corpus.get("paper_keys")
    if keys:
        return set(keys)
    return {be["paper"] for be in artifact.get("bipartite", {}).get("edges", [])}


def traceability_failures(artifact: dict) -> list[str]:
    """Verify every projected edge is explainable by real corpus papers."""
    out: list[str] = []
    universe = corpus_universe(artifact)
    if not universe:
        return ["traceability: corpus paper universe is empty"]
    edges = artifact.get("coauthor", {}).get("edges", [])
    tracked = 0
    for edge in edges:
        label = f"{edge.get('a')}~{edge.get('b')}"
        keys = edge.get("paper_keys") or []
        if not keys:
            out.append(f"traceability: edge {label} has no paper_keys")
            continue
        if len(set(keys)) != len(keys):
            out.append(f"traceability: edge {label} has duplicate paper_keys")
        unknown = sorted(set(keys) - universe)
        if unknown:
            out.append(f"traceability: edge {label} references unknown "
                       f"papers {unknown[:3]}")
        if edge.get("shared_paper_count") != len(set(keys)):
            out.append(
                f"traceability: edge {label} shared_paper_count "
                f"{edge.get('shared_paper_count')} != unique paper_keys "
                f"{len(set(keys))}")
        if edge.get("paper_count_refs") != len(keys):
            out.append(f"traceability: edge {label} paper_count_refs mismatch")
        tracked += 1
    if tracked != len(edges):
        out.append(f"traceability: only {tracked}/{len(edges)} edges checked")
    return out


def newman_weight_failures(artifact: dict) -> list[str]:
    """`collaboration_weight` can never exceed `shared_paper_count`."""
    out: list[str] = []
    for edge in artifact.get("coauthor", {}).get("edges", []):
        weight = float(edge.get("collaboration_weight") or 0.0)
        count = int(edge.get("shared_paper_count") or 0)
        if weight > count + 1e-9:
            out.append(f"newman: edge {edge.get('a')}~{edge.get('b')} "
                       f"weight {weight} > count {count}")
    return out


def evidence_basis_failures(artifact: dict) -> list[str]:
    """No 'majority' wording below 50% coverage; states must be legal."""
    out: list[str] = []
    for view_key in ("structure", "collaborator_structure"):
        view = artifact.get(view_key) or {}
        for label in view.get("community_interpretation", {}).get("labels", []):
            basis = label.get("evidence_basis") or {}
            state = basis.get("basis_state")
            coverage = basis.get("coverage")
            cid = label.get("community_id")
            if state not in EVIDENCE_BASIS_STATES:
                out.append(f"{view_key}/{cid}: illegal basis_state {state!r}")
                continue
            if coverage is None:
                continue
            if coverage <= 0.0 and state != "NO_RELATION_EVIDENCE":
                out.append(f"{view_key}/{cid}: coverage 0 must be "
                           f"NO_RELATION_EVIDENCE, got {state}")
            if 0.0 < coverage < 0.5 and state != (
                    "LABEL_DESCRIBES_EVIDENCE_BACKED_SUBSET_ONLY"):
                out.append(f"{view_key}/{cid}: coverage {coverage} < 0.50 must "
                           f"not claim majority, got {state}")
            if coverage >= 0.5 and state != "LABEL_DESCRIBES_MAJORITY_EVIDENCE":
                out.append(f"{view_key}/{cid}: coverage {coverage} >= 0.50 must "
                           f"be majority, got {state}")
    return out


def dual_view_failures(artifact: dict) -> list[str]:
    """The two structural views must exist and differ exactly as specified."""
    out: list[str] = []
    full = artifact.get("structure") or {}
    collab = artifact.get("collaborator_structure")
    if not collab:
        return ["dual-view: collaborator_structure missing"]
    if full.get("view") != "FULL_EGO_GRAPH":
        out.append(f"dual-view: structure view is {full.get('view')!r}")
    if collab.get("view") != "COLLABORATOR_ONLY_GRAPH":
        out.append(f"dual-view: collaborator view is {collab.get('view')!r}")
    if full.get("centrality_scope") != "DESCRIPTIVE_WITHIN_EGO_CORPUS":
        out.append("dual-view: FULL_EGO centrality_scope missing")
    if full.get("target_connectivity_interpretation") != (
            "CONSTRUCTION_CONDITIONED"):
        out.append("dual-view: FULL_EGO construction-conditioned caveat missing")
    if collab.get("target_present") is not False:
        out.append("dual-view: collaborator graph still contains the target")
    target = (artifact.get("target") or {}).get("node_key")
    if target in (collab.get("metrics") or {}):
        out.append("dual-view: target node present in collaborator metrics")
    views = artifact.get("structural_views") or {}
    if views.get("target_construction_conditioned") is not True:
        out.append("dual-view: structural_views caveat missing")
    if full.get("structural_state") == "OK":
        metric = (full.get("metrics") or {}).get(target) or {}
        expected = full.get("node_count", 0) - 1
        if metric.get("degree") != expected:
            out.append(
                f"dual-view: FULL_EGO target degree {metric.get('degree')} != "
                f"node_count-1 ({expected}) - sampling construction violated")
    return out


def all_failures(artifact: dict) -> list[str]:
    return (traceability_failures(artifact)
            + newman_weight_failures(artifact)
            + evidence_basis_failures(artifact)
            + dual_view_failures(artifact))
