"""G2 - Paper-Author bipartite substrate and derived coauthor projection.

The bipartite view is the analytical source of truth: every projected edge can
be traced back to the exact papers that produced it (issue #3, acceptance
"任意共著边都能回溯到产生它的论文集合").

Two weights are emitted side by side:

- `shared_paper_count` - raw, human-explained count;
- `collaboration_weight` - Newman collaboration weighting: a paper with
  `d >= 2` authors contributes `1/(d-1)` to each author pair, so a 20-author
  paper cannot inflate a pair the way an unweighted clique would.

Author order is preserved on the bipartite edges but never converted into a
derived fact (no co-first / corresponding inference).
"""

from __future__ import annotations

from collections import Counter, defaultdict

from .model import AuthorNode, CoauthorEdge, PaperRecord


def paper_node_keys(paper: PaperRecord, nodes: dict[str, AuthorNode],
                    key_for) -> list[str]:
    """Ordered, de-duplicated runtime node keys for one paper."""
    keys: list[str] = []
    for occ in paper.authors:
        key = key_for(occ.display_name, occ.provider_id)
        if key not in keys:
            keys.append(key)
    return keys


def build_bipartite(papers: list[PaperRecord],
                    nodes: dict[str, AuthorNode],
                    key_for) -> tuple[list[dict], dict]:
    """Paper -> ordered author node keys, with source provenance.

    `position` is the 0-based source-declared author position and is carried
    through verbatim; nothing is inferred from it.
    """
    edges: list[dict] = []
    for paper in papers:
        for occ in paper.authors:
            edges.append({
                "paper": paper.source_key,
                "author": key_for(occ.display_name, occ.provider_id),
                "position": occ.position,
                "provenance": occ.provenance,
            })
    edges.sort(key=lambda e: (e["paper"], e["position"]))
    stats = {
        "paper_nodes": len(papers),
        "bipartite_edges": len(edges),
        "papers_with_single_author": sum(
            1 for p in papers if len(p.authors) < 2),
    }
    return edges, stats


def project_coauthor(papers: list[PaperRecord],
                     nodes: dict[str, AuthorNode],
                     key_for) -> tuple[dict[tuple[str, str], CoauthorEdge], dict]:
    """Derive the coauthor projection from the bipartite substrate."""
    edges: dict[tuple[str, str], CoauthorEdge] = {}
    seen_pairs = 0
    skipped_papers = 0
    for paper in papers:
        keys = paper_node_keys(paper, nodes, key_for)
        d = len(keys)
        if d < 2:
            skipped_papers += 1
            continue
        contrib = 1.0 / (d - 1)
        for i in range(d):
            for j in range(i + 1, d):
                a, b = sorted((keys[i], keys[j]))
                edge = edges.get((a, b))
                if edge is None:
                    edge = CoauthorEdge(a=a, b=b)
                    edges[(a, b)] = edge
                edge.shared_paper_count += 1
                edge.collaboration_weight += contrib
                if paper.source_key not in edge.paper_keys:
                    edge.paper_keys.append(paper.source_key)
                if paper.year is not None:
                    if edge.first_shared_year is None:
                        edge.first_shared_year = paper.year
                    edge.first_shared_year = min(edge.first_shared_year, paper.year)
                    if edge.last_shared_year is None:
                        edge.last_shared_year = paper.year
                    edge.last_shared_year = max(edge.last_shared_year, paper.year)
                seen_pairs += 1
    stats = {
        "coauthor_edges": len(edges),
        "pair_instances": seen_pairs,
        "papers_skipped_single_author": skipped_papers,
        "weighting": "shared_paper_count + newman_1_over_(d-1)",
    }
    return dict(sorted(edges.items())), stats


def author_metrics(papers: list[PaperRecord], nodes: dict[str, AuthorNode],
                   key_for, target_key: str) -> dict[str, dict]:
    """Descriptive per-author metrics inside the target corpus.

    `papers_total` counts the papers the author appears on;
    `papers_with_target` counts how many of those also carry the target
    advisor key (i.e. co-authored papers). `coauthor_degree` /
    `coauthor_weighted_degree` are computed on the projection and filled in by
    the caller. Nothing here is a contribution or seniority judgement - issue
    #3 asks for descriptive author-position data only.
    """
    metrics: dict[str, dict] = {}
    for paper in papers:
        keys = paper_node_keys(paper, nodes, key_for)
        for occ in paper.authors:
            key = key_for(occ.display_name, occ.provider_id)
            m = metrics.get(key)
            if m is None:
                m = {
                    "node_key": key,
                    "papers_total": 0,
                    "papers_with_target": 0,
                    "first_active_year": None,
                    "last_active_year": None,
                    "active_span_years": None,
                    "position_histogram": {},
                }
                metrics[key] = m
            if paper.source_key in m.setdefault("_papers", []):
                pass
            else:
                m["_papers"].append(paper.source_key)
                m["papers_total"] += 1
                if target_key in keys:
                    m["papers_with_target"] += 1
                if paper.year is not None:
                    if m["first_active_year"] is None:
                        m["first_active_year"] = paper.year
                    m["first_active_year"] = min(m["first_active_year"], paper.year)
                    if m["last_active_year"] is None:
                        m["last_active_year"] = paper.year
                    m["last_active_year"] = max(m["last_active_year"], paper.year)
                pos = str(occ.position)
                m["position_histogram"][pos] = m["position_histogram"].get(pos, 0) + 1
    for m in metrics.values():
        m.pop("_papers", None)
        if (m["first_active_year"] is not None
                and m["last_active_year"] is not None):
            m["active_span_years"] = (
                m["last_active_year"] - m["first_active_year"] + 1)
        m["position_histogram"] = dict(sorted(
            m["position_histogram"].items(), key=lambda kv: int(kv[0])))
    return dict(sorted(metrics.items()))
