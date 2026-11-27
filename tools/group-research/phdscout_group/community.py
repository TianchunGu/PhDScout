"""G3 - exploratory community / centrality / core analysis.

Structural results are **signals only** (issue #4). Nothing in this module
converts topology into a relation fact:

- `same cluster` never means `same lab / student`;
- high centrality never means `senior` or `student leader`;
- advisor-adjacent never means `supervised student`;
- a bridge never means `corresponding author`.

The module fails closed (`INSUFFICIENT_STRUCTURE`) on corpora too small or too
sparse to carry community structure, and it always reports a resolution sweep
with a fixed seed - a single random partition is never presented as fact.
"""

from __future__ import annotations

from collections import Counter

import networkx as nx

from .model import StabilityState, StructuralState

MIN_NODES = 3
MIN_EDGES = 2
DEFAULT_RESOLUTIONS = (0.5, 1.0, 2.0)
DEFAULT_SEED = 20260913


def build_projected_graph(edges: dict, *, nodes: list[str] | None = None,
                          weight: str = "collaboration_weight",
                          allow_extra: bool = True) -> nx.Graph:
    """Deterministic weighted graph built from projection edges.

    `nodes` is the authoritative node set (so isolated nodes survive).
    `allow_extra=False` refuses to add nodes that are not in `nodes`.
    """
    g = nx.Graph()
    keys = sorted(nodes) if nodes is not None else sorted(
        {k for e in edges.values() for k in (e.a, e.b)})
    for key in keys:
        g.add_node(key)
    for (a, b) in sorted(edges):
        if not allow_extra and (a not in g or b not in g):
            continue
        g.add_edge(a, b, **{
            "shared_paper_count": edges[(a, b)].shared_paper_count,
            weight: edges[(a, b)].collaboration_weight,
        })
    return g


def _config_key(resolution: float, seed: int) -> str:
    return f"resolution={resolution:g}|seed={seed}"


class View:
    """RGI-local structural view names (NON-CANONICAL runtime vocabulary)."""

    #: target advisor + all collaborators
    FULL_EGO = "FULL_EGO_GRAPH"
    #: target advisor node and its incident edges removed
    COLLABORATOR_ONLY = "COLLABORATOR_ONLY_GRAPH"


def analyze(edges: dict, *, target_key: str, seed: int = DEFAULT_SEED,
            resolutions: tuple[float, ...] = DEFAULT_RESOLUTIONS,
            exclude_target: bool = False,
            view: str = View.FULL_EGO) -> dict:
    """Community / centrality / core analysis with resolution sensitivity.

    Two views are supported (issue #8 hardening / A6-A9):

    - `FULL_EGO` (default): the target advisor's own ego collaboration graph.
      The target is connected to every author by corpus construction, so its
      degree is **construction-conditioned** and must never be read as
      independent evidence that the advisor is the "most central researcher".
    - `COLLABORATOR_ONLY`: the target node and all its incident edges are
      removed, keeping collaborator-collaborator edges. This is the view that
      can show sub-groups among the collaborators themselves.
    """
    if exclude_target:
        filtered = {k: e for k, e in edges.items()
                    if target_key not in (e.a, e.b)}
        # collaborators stay as nodes even when their only link was the target:
        # "this person co-authored only with the advisor" is a real signal, so
        # they surface in `isolated_nodes` instead of silently disappearing.
        nodes = sorted({k for e in edges.values() for k in (e.a, e.b)}
                       - {target_key})
    else:
        filtered = dict(edges)
        nodes = sorted({k for e in filtered.values() for k in (e.a, e.b)})
    graph = build_projected_graph(filtered, nodes=nodes, allow_extra=False)
    target_present = target_key in graph

    result: dict = {
        "view": view,
        "exclude_target": exclude_target,
        "algorithm": "networkx.louvain_communities",
        "networkx_version": nx.__version__,
        "seed": seed,
        "resolutions": list(resolutions),
        "weighting": "collaboration_weight (newman 1/(d-1))",
        "label_state": "STRUCTURAL_SIGNAL_ONLY__RELATION_NOT_INFERRED",
        "forbidden_inferences": [
            "same cluster => same lab/student",
            "high centrality => senior/student leader/quality",
            "advisor-near node => supervised student",
            "bridge => corresponding author",
        ],
        "node_count": len(nodes),
        "edge_count": graph.number_of_edges(),
        "target_present": target_present,
    }
    if exclude_target:
        result["centrality_scope"] = "DESCRIPTIVE_WITHIN_COLLABORATOR_SUBGRAPH"
        result["sampling_note"] = (
            "target advisor node and its incident edges removed; centrality "
            "here describes the collaborator subgraph only")
    else:
        result["centrality_scope"] = "DESCRIPTIVE_WITHIN_EGO_CORPUS"
        result["target_connectivity_interpretation"] = "CONSTRUCTION_CONDITIONED"
        result["sampling_note"] = (
            "in a 1-hop target-attributed corpus the target is connected to "
            "every included author BY CONSTRUCTION; target degree/betweenness "
            "must not be presented as independent evidence of team centrality "
            "or of being the most central researcher")

    isolated = sorted(n for n in nodes if graph.degree(n) == 0)
    result["isolated_nodes"] = isolated

    if exclude_target:
        below = (len(nodes) < MIN_NODES
                 or graph.number_of_edges() < MIN_EDGES)
        reason = ("collaborator-only graph below minimum size/edge threshold; "
                  "no community output produced")
    else:
        below = (len(nodes) < MIN_NODES
                 or graph.number_of_edges() < MIN_EDGES
                 or not target_present)
        reason = ("graph below minimum size/edge threshold or target absent "
                  "from projection; no community output produced")
    if below:
        result["structural_state"] = StructuralState.INSUFFICIENT_STRUCTURE
        result["structural_reason"] = reason
        return result

    # --- resolution sweep (fixed priority seed, plus one extra stability seed)
    modularity_by_config: dict[str, float | None] = {}
    community_count_by_config: dict[str, int] = {}
    partitions: dict[str, list[set]] = {}
    for resolution in resolutions:
        for s in (seed, seed + 1):
            ck = _config_key(resolution, s)
            parts = [set(c) for c in nx.community.louvain_communities(
                graph, weight="collaboration_weight",
                resolution=resolution, seed=s)]
            parts.sort(key=lambda c: (-len(c), sorted(c)))
            partitions[ck] = parts
            community_count_by_config[ck] = len(parts)
            try:
                modularity_by_config[ck] = round(float(
                    nx.community.modularity(
                        graph, parts, weight="collaboration_weight",
                        resolution=resolution)), 12)
            except Exception:  # pragma: no cover - defensive only
                modularity_by_config[ck] = None

    # --- stability, computed on two clearly separated axes:
    #   * `membership_stability`  - FULL resolution x seed sweep: how
    #     reproducibly a node's own community member-set comes back. < 1.0
    #     means the node's cluster identity is resolution-dependent and it must
    #     not be force-classified (`COMMUNITY_UNSTABLE`).
    #   * `seed_stability`        - seed axis only, at the dominant resolution;
    #     isolates seed-sensitivity from resolution-sensitivity.
    #   * `co_clustered_with_target_rate` - full sweep: how often the node
    #     lands in the SAME community as the target (descriptive). `None` in
    #     the collaborator-only view, where the target is not part of the graph.
    dominant_resolution = resolutions[len(resolutions) // 2]
    seed_configs = [_config_key(dominant_resolution, s) for s in (seed, seed + 1)]
    all_membership: dict[str, list[frozenset]] = {n: [] for n in nodes}
    seed_membership: dict[str, list[frozenset]] = {n: [] for n in nodes}
    for ck, parts in partitions.items():
        target_sets = all_membership if ck not in seed_configs else seed_membership
        for members in parts:
            frozen = frozenset(members)
            for node in members:
                all_membership[node].append(frozen)
                if target_sets is seed_membership:
                    seed_membership[node].append(frozen)
    co_target_hits: dict[str, int] = {n: 0 for n in nodes}
    if target_present:
        for parts in partitions.values():
            for members in parts:
                if target_key in members:
                    for node in members:
                        co_target_hits[node] += 1
    n_all = len(partitions)
    n_seed = len(seed_configs)
    membership_stability: dict[str, float] = {}
    seed_stability: dict[str, float] = {}
    co_clustered_with_target: dict[str, float | None] = {}
    for node in nodes:
        all_counts = Counter(all_membership[node])
        seed_counts = Counter(seed_membership[node])
        membership_stability[node] = round(
            (max(all_counts.values()) / n_all) if n_all else 0.0, 6)
        seed_stability[node] = round(
            (max(seed_counts.values()) / n_seed) if n_seed else 0.0, 6)
        co_clustered_with_target[node] = (
            round(co_target_hits[node] / n_all, 6) if (n_all and target_present)
            else None)

    # --- dominant partition = middle resolution, primary seed
    dominant = partitions[_config_key(dominant_resolution, seed)]
    node_community: dict[str, str] = {}
    for idx, members in enumerate(
            sorted(dominant, key=lambda c: (-len(c), sorted(c))), start=1):
        cid = f"C{idx}"
        for node in sorted(members):
            node_community[node] = cid

    communities: list[dict] = []
    for idx, members in enumerate(
            sorted(dominant, key=lambda c: (-len(c), sorted(c))), start=1):
        cid = f"C{idx}"
        internal = 0.0
        external = 0.0
        for u, v, data in graph.edges(data=True):
            w = float(data["collaboration_weight"])
            if u in members and v in members:
                internal += w
            elif u in members or v in members:
                external += w
        communities.append({
            "community_id": cid,
            "size": len(members),
            "members": sorted(members),
            "internal_weight": round(internal, 12),
            "external_weight": round(external, 12),
            "contains_target": target_key in members,
        })

    metrics: dict[str, dict] = {}
    strength = dict(graph.degree(weight="collaboration_weight"))
    degree = dict(graph.degree())
    betweenness = nx.betweenness_centrality(graph, weight=None)
    core = nx.core_number(graph)
    for node in nodes:
        state = StabilityState.STABLE
        if membership_stability[node] < 1.0:
            state = StabilityState.COMMUNITY_UNSTABLE
        metrics[node] = {
            "degree": int(degree[node]),
            "weighted_degree": round(float(strength[node]), 12),
            "betweenness": round(float(betweenness[node]), 12),
            "core_number": int(core[node]),
            "community_id": node_community.get(node),
            "community_label_state": "NON_CANONICAL",
            "membership_stability": membership_stability[node],
            "seed_stability": seed_stability[node],
            "co_clustered_with_target_rate": co_clustered_with_target[node],
            "stability_state": state,
        }

    result.update({
        "structural_state": StructuralState.OK,
        "dominant_config": _config_key(dominant_resolution, seed),
        "community_count": len(communities),
        "community_count_by_config": community_count_by_config,
        "modularity_by_config": modularity_by_config,
        "communities": communities,
        "metrics": metrics,
        "unstable_nodes": sorted(
            n for n, m in metrics.items()
            if m["stability_state"] == StabilityState.COMMUNITY_UNSTABLE),
        "unstable_node_count": sum(
            1 for m in metrics.values()
            if m["stability_state"] == StabilityState.COMMUNITY_UNSTABLE),
        "stable_node_count": sum(
            1 for m in metrics.values()
            if m["stability_state"] == StabilityState.STABLE),
    })
    return result
