"""RGI V1 orchestration: corpus -> identity -> graph -> structure ->
overlay -> topics -> temporal -> deterministic artifacts.

Everything produced here is NON-CANONICAL runtime output. The tool is
read-only with respect to the repository: it writes only to `--out`.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from . import community as community_mod
from . import graph as graph_mod
from . import identity as identity_mod
from . import overlay as overlay_mod
from . import temporal as temporal_mod
from . import topics as topics_mod
from .corpus import build_papers, load_engine_artifact

SCHEMA = "phdscout-rgi-v1"

INVARIANTS = {
    "graph_discovers_structure": True,
    "evidence_explains_relation": True,
    "cluster_equals_lab_membership": False,
    "coauthor_equals_student": False,
    "corresponding_equals_advisor_relation": False,
    "bipartite_is_analytical_source_of_truth": True,
    "coauthor_graph_is_derived_view": True,
    "artifacts_are_canonical": False,
    "writes_canonical_state": False,
    "auto_git_add": False,
    "graph_db": False,
    "vector_db": False,
    "embeddings": False,
    "recursive_coauthor_crawl": False,
    "provider_id_in_advisor_yaml": False,
}


def run(*, corpus_path: str, dblp_xml: str | None, overlay_path: str,
        target_pid: str | None, target_display_name: str | None,
        as_of: str, seed: int, top_k: int = 30,
        phases_payload: dict | None = None, rolling_width: int = 3,
        target_person_id: str = "", author_ids: str | None = None) -> dict:
    """Execute the full RGI V1 pipeline for exactly one target advisor."""
    artifact = load_engine_artifact(corpus_path)
    papers, corpus_meta = build_papers(artifact, dblp_xml=dblp_xml,
                                      author_ids=author_ids)
    nodes, identity_report = identity_mod.build_author_nodes(papers)
    target_key = identity_mod.resolve_target_node(
        nodes, target_pid=target_pid, target_display_name=target_display_name)

    bipartite_edges, bipartite_stats = graph_mod.build_bipartite(
        papers, nodes, identity_mod.node_key_for)
    coauthor_edges, coauthor_stats = graph_mod.project_coauthor(
        papers, nodes, identity_mod.node_key_for)
    metrics = graph_mod.author_metrics(
        papers, nodes, identity_mod.node_key_for, target_key)
    for key, edge_metrics in _edge_metrics(coauthor_edges).items():
        metrics.setdefault(key, {"node_key": key}).update(edge_metrics)

    structure = community_mod.analyze(
        coauthor_edges, target_key=target_key, seed=seed,
        view=community_mod.View.FULL_EGO,
        resolutions=community_mod.DEFAULT_RESOLUTIONS)
    collaborator_structure = community_mod.analyze(
        coauthor_edges, target_key=target_key, seed=seed,
        exclude_target=True, view=community_mod.View.COLLABORATOR_ONLY,
        resolutions=community_mod.DEFAULT_RESOLUTIONS)

    entries, overlay_meta = overlay_mod.load_overlay(overlay_path)
    node_overlay, overlay_summary = overlay_mod.bind_overlay(nodes, entries)
    structure = overlay_mod.label_structure(structure, node_overlay)
    collaborator_structure = overlay_mod.label_structure(
        collaborator_structure, node_overlay)
    overlay_result = {"node_overlay": node_overlay,
                      "overlay_summary": overlay_summary}

    topic_result = topics_mod.analyze(papers, top_k=top_k)
    temporal_result = temporal_mod.analyze(
        papers, nodes, identity_mod.node_key_for, overlay_result,
        target_key=target_key, seed=seed,
        phases=temporal_mod.load_phases(phases_payload or {}),
        rolling_width=rolling_width)

    target_node = nodes[target_key]
    coverage = _coverage(papers, nodes, coauthor_edges, node_overlay,
                         structure, topic_result, identity_report,
                         collaborator_structure)

    return {
        "schema": SCHEMA,
        "generated_by": "tools/group-research (phdscout_group)",
        "as_of": as_of,
        "canonical_state": False,
        "canonical_scope_doc": "99-System/Research-Group-Intelligence-V1.md",
        "target": {
            "node_key": target_key,
            "canonical_person_id": target_node.canonical_person_id or target_person_id,
            "display_names": sorted(target_node.display_names),
            "provider_ids": sorted(target_node.provider_ids),
        },
        "scope": {
            "mvp": "1-hop target-advisor corpus (advisors' own attributed papers)",
            "recursive_coauthor_crawl": False,
            "recursion_note": ("authors of collaborators' other papers are NOT "
                              "crawled or included"),
        },
        "invariants": dict(INVARIANTS),
        "corpus": corpus_meta,
        "identity": {
            "report": identity_report,
            "nodes": [nodes[k].to_dict() for k in sorted(nodes)],
        },
        "bipartite": {"stats": bipartite_stats, "edges": bipartite_edges},
        "coauthor": {
            "stats": coauthor_stats,
            "edges": [coauthor_edges[k].to_dict()
                      for k in sorted(coauthor_edges)],
        },
        "author_metrics": metrics,
        "structure": structure,
        "collaborator_structure": collaborator_structure,
        "structural_views": _structural_view_index(structure,
                                                   collaborator_structure),
        "overlay": {"meta": overlay_meta, **overlay_result["overlay_summary"]},
        "node_overlay": overlay_result["node_overlay"],
        "topics": topic_result,
        "temporal": temporal_result,
        "coverage": coverage,
        "what_graph_supports": [
            "who co-authored with whom inside this target corpus, and how "
            "strongly (with the papers that produced each edge)",
            "descriptive positional/period activity of each author node",
            "structural signal: clusters, bridges, core structure, and how "
            "sensitive they are to resolution and seed",
        ],
        "what_graph_does_not_support": [
            "who is a student / lab member / external collaborator "
            "(requires the evidence overlay)",
            "research quality, supervision quality, or admission probability",
            "claiming a real group reorganisation from cluster id changes",
            "any statement about authors outside the target 1-hop corpus",
        ],
    }


def _edge_metrics(coauthor_edges: dict) -> dict[str, dict]:
    degree: Counter[str] = Counter()
    strength: Counter[str] = Counter()
    for edge in coauthor_edges.values():
        for node in (edge.a, edge.b):
            degree[node] += 1
            strength[node] += edge.collaboration_weight
    return {
        node: {
            "coauthor_degree": int(degree[node]),
            "coauthor_weighted_degree": round(float(strength[node]), 12),
        }
        for node in degree
    }


def _structural_view_index(full: dict, collaborator: dict) -> dict:
    """Index + divergence between the two structural views.

    The full ego graph necessarily contains the target; the collaborator-only
    graph removes the target node and all its incident edges. Target centrality
    in the full view is construction-conditioned, so the index records both the
    sampling caveat and whether removing the target materially changed the
    community interpretation.
    """
    def _labels(structure: dict) -> list[str]:
        return sorted(
            label["label"] for label in
            structure.get("community_interpretation", {}).get("labels", []))

    full_labels = _labels(full)
    collab_labels = _labels(collaborator)
    changed = (full_labels != collab_labels)
    return {
        "full_ego_graph": {
            "artifact_path": "structure",
            "view": full.get("view"),
            "structural_state": full.get("structural_state"),
            "community_count": full.get("community_count"),
            "node_count": full.get("node_count"),
            "contains_target": full.get("target_present"),
            "centrality_scope": full.get("centrality_scope"),
        },
        "collaborator_only_graph": {
            "artifact_path": "collaborator_structure",
            "view": collaborator.get("view"),
            "structural_state": collaborator.get("structural_state"),
            "community_count": collaborator.get("community_count"),
            "node_count": collaborator.get("node_count"),
            "contains_target": collaborator.get("target_present"),
            "centrality_scope": collaborator.get("centrality_scope"),
        },
        "target_construction_conditioned": True,
        "target_removal_rule": "target node + all incident edges removed",
        "community_interpretation_changed_after_target_removal":
            "YES" if changed else "NO",
        "divergence_basis": ("sorted community-label multisets of the two "
                            "views; not a claim that the real group changed"),
        "both_views_not_canonical": True,
    }


def _coverage(papers, nodes, coauthor_edges, node_overlay, structure,
              topic_result, identity_report, collaborator_structure) -> dict:
    total_nodes = len(nodes)
    provider_nodes = identity_report["provider_id_nodes"]
    resolved_roles = sum(
        1 for v in node_overlay.values()
        if v["amp_role"] != "UNRESOLVED")
    unresolved_nodes = sorted(
        k for k, v in node_overlay.items() if v["amp_role"] == "UNRESOLVED")
    return {
        "corpus_coverage": {
            "papers": len(papers),
            "author_nodes": total_nodes,
            "coauthor_edges": len(coauthor_edges),
            "bipartite_edges": sum(len(p.authors) for p in papers),
        },
        "author_identity_coverage": {
            "provider_id_nodes": provider_nodes,
            "provider_id_rate": round(provider_nodes / total_nodes, 6)
            if total_nodes else 0.0,
            "may_conflate_nodes": identity_report["may_conflate_nodes"],
        },
        "relation_coverage": {
            "nodes_with_relation_evidence": resolved_roles,
            "nodes_unknown": total_nodes - resolved_roles,
            "rate": round(resolved_roles / total_nodes, 6)
            if total_nodes else 0.0,
        },
        "abstract_coverage": topic_result["coverage"],
        "structural_state": structure.get("structural_state"),
        "collaborator_structural_state": collaborator_structure.get(
            "structural_state"),
        "full_ego_community_count": structure.get("community_count"),
        "collaborator_only_community_count": collaborator_structure.get(
            "community_count"),
        "unresolved_nodes": unresolved_nodes,
        "unresolved_node_count": len(unresolved_nodes),
    }


def write_artifacts(artifact: dict, out_dir: str | Path, *,
                    write_graphml: bool = False) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / "group_graph.json"
    json_path.write_text(
        json.dumps(artifact, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    md_path = out / "group_summary.md"
    md_path.write_text(markdown_summary(artifact), encoding="utf-8")
    written = {"json": str(json_path), "markdown": str(md_path)}
    if write_graphml:
        import networkx as nx
        graph = nx.Graph()
        for edge in artifact["coauthor"]["edges"]:
            graph.add_edge(edge["a"], edge["b"],
                           shared_paper_count=edge["shared_paper_count"],
                           collaboration_weight=edge["collaboration_weight"])
        gml_path = out / "coauthor.graphml"
        nx.write_graphml(graph, gml_path)
        written["graphml"] = str(gml_path)
    return written


def markdown_summary(artifact: dict) -> str:
    t = artifact["target"]
    c = artifact["coverage"]
    s = artifact["structure"]
    cs = artifact.get("collaborator_structure", {})
    views = artifact.get("structural_views", {})
    lines = [
        f"# RGI V1 summary - {t['canonical_person_id'] or t['node_key']}",
        "",
        f"- as_of: {artifact['as_of']}  (NON-CANONICAL / canonical_state: false)",
        f"- target node: `{t['node_key']}`",
        f"- papers: {c['corpus_coverage']['papers']}  "
        f"author nodes: {c['corpus_coverage']['author_nodes']}  "
        f"coauthor edges: {c['corpus_coverage']['coauthor_edges']}",
        f"- structural_state (FULL_EGO): {c['structural_state']}  "
        f"communities: {s.get('community_count')}",
        f"- structural_state (COLLABORATOR_ONLY): "
        f"{c.get('collaborator_structural_state')}  "
        f"communities: {cs.get('community_count')}",
        f"- community interpretation changed after target removal: "
        f"{views.get('community_interpretation_changed_after_target_removal')}",
        f"- target centrality: {s.get('centrality_scope')} / "
        f"{s.get('target_connectivity_interpretation')}",
        f"- relation coverage: {c['relation_coverage']['rate']} "
        f"({c['relation_coverage']['nodes_with_relation_evidence']}"
        f"/{c['corpus_coverage']['author_nodes']})",
        f"- abstract coverage: {c['abstract_coverage']['abstract_coverage_rate']}",
        "",
        "## Communities — VIEW A: FULL_EGO_GRAPH (NON-CANONICAL labels)",
        "",
    ]
    labels = {l["community_id"]: l
              for l in s.get("community_interpretation", {}).get("labels", [])}
    for community in s.get("communities", []):
        lab = labels.get(community["community_id"], {})
        basis = lab.get("evidence_basis", {})
        lines.append(
            f"- {community['community_id']}: size={community['size']} "
            f"label={lab.get('label')} coverage={lab.get('relation_coverage')} "
            f"basis={basis.get('basis_state')} target={community['contains_target']}")
    lines += [
        "",
        "## Communities — VIEW B: COLLABORATOR_ONLY_GRAPH "
        "(target node and its edges removed)",
        "",
    ]
    if cs.get("structural_state") == "OK":
        clabels = {l["community_id"]: l for l in
                   cs.get("community_interpretation", {}).get("labels", [])}
        for community in cs.get("communities", []):
            lab = clabels.get(community["community_id"], {})
            basis = lab.get("evidence_basis", {})
            lines.append(
                f"- {community['community_id']}: size={community['size']} "
                f"label={lab.get('label')} coverage={lab.get('relation_coverage')} "
                f"basis={basis.get('basis_state')}")
    else:
        lines.append(f"- not available: {cs.get('structural_state')}")
    lines += [
        "",
        "> In a 1-hop target-attributed corpus the target is connected to every",
        "> included author BY CONSTRUCTION, so VIEW A target degree/betweenness",
        "> is not independent evidence of team centrality. VIEW B answers what",
        "> the collaborators look like among themselves.",
        "",
        "## What the graph does NOT support",
        "",
    ]
    lines += [f"- {x}" for x in artifact["what_graph_does_not_support"]]
    return "\n".join(lines) + "\n"
