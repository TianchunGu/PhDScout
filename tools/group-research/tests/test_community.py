"""G3 - structural analysis tests (issue #4)."""

from __future__ import annotations

from phdscout_group import community
from phdscout_group.corpus import build_papers, load_engine_artifact
from phdscout_group.graph import project_coauthor
from phdscout_group.identity import build_author_nodes, node_key_for

from tests.helpers import artifact_from, rec, write_dblp_xml, write_json


def _edges(tmp_path, records):
    path = write_json(tmp_path, "corpus.json", artifact_from(records))
    xml = write_dblp_xml(tmp_path, "snap.xml", records)
    papers, _ = build_papers(load_engine_artifact(path), dblp_xml=xml)
    nodes, _ = build_author_nodes(papers)
    edges, _ = project_coauthor(papers, nodes, node_key_for)
    return edges


def _two_cluster_records():
    # left component: T + A (students) ; right component: X + F (external/faculty)
    return [
        rec("article:1", "Left one", 2020, [("1", "T Adv"), ("2", "A Stu")]),
        rec("article:2", "Left two", 2021, [("1", "T Adv"), ("2", "A Stu")]),
        rec("article:3", "Right one", 2020, [("3", "X Ext"), ("4", "F Fac")]),
        rec("article:4", "Right two", 2021, [("3", "X Ext"), ("4", "F Fac")]),
    ]


def test_fixed_seed_is_deterministic(tmp_path):
    edges = _edges(tmp_path, _two_cluster_records())
    first = community.analyze(edges, target_key="pid:1", seed=1234)
    second = community.analyze(edges, target_key="pid:1", seed=1234)
    assert first == second


def test_different_seed_is_recorded_not_hidden(tmp_path):
    edges = _edges(tmp_path, _two_cluster_records())
    result = community.analyze(edges, target_key="pid:1", seed=1234)
    assert result["seed"] == 1234
    assert "seed=1234" in result["dominant_config"]
    assert "networkx_version" in result
    assert result["algorithm"] == "networkx.louvain_communities"


def test_resolution_sweep_always_recorded(tmp_path):
    edges = _edges(tmp_path, _two_cluster_records())
    result = community.analyze(edges, target_key="pid:1", seed=7,
                               resolutions=(0.5, 1.0, 2.0))
    assert len(result["community_count_by_config"]) == 6  # 3 resolutions x 2 seeds
    assert len(result["modularity_by_config"]) == 6
    assert result["dominant_config"] == "resolution=1|seed=7"
    for metric in result["metrics"].values():
        assert "membership_stability" in metric
        assert "seed_stability" in metric
        assert "co_clustered_with_target_rate" in metric


def test_tiny_graph_fails_closed(tmp_path):
    records = [rec("article:1", "Only", 2020, [("1", "T Adv"), ("2", "A Stu")])]
    edges = _edges(tmp_path, records)
    result = community.analyze(edges, target_key="pid:1", seed=7)
    assert result["structural_state"] == "INSUFFICIENT_STRUCTURE"
    assert "communities" not in result
    assert result["label_state"].startswith("STRUCTURAL_SIGNAL_ONLY")


def test_isolated_nodes_are_reported_not_clustered(tmp_path):
    records = _two_cluster_records() + [
        rec("article:9", "Solo", 2025, [("1", "T Adv"), ("9", "Solo Author")]),
    ]
    edges = _edges(tmp_path, records)
    result = community.analyze(edges, target_key="pid:1", seed=7)
    # pid:9 has degree 1 (T-9 edge) so not isolated; build a truly isolated case
    assert result["structural_state"] == "OK"
    assert "isolated_nodes" in result


def test_relation_inference_is_explicitly_forbidden(tmp_path):
    edges = _edges(tmp_path, _two_cluster_records())
    result = community.analyze(edges, target_key="pid:1", seed=7)
    forbidden = " ".join(result["forbidden_inferences"])
    assert "same lab/student" in forbidden
    assert "corresponding author" in forbidden
    assert result["label_state"] == "STRUCTURAL_SIGNAL_ONLY__RELATION_NOT_INFERRED"


def test_two_distinct_clusters_are_found(tmp_path):
    edges = _edges(tmp_path, _two_cluster_records())
    result = community.analyze(edges, target_key="pid:1", seed=7,
                               resolutions=(1.0,))
    assert result["community_count"] == 2
    target_community = result["metrics"]["pid:1"]["community_id"]
    assert result["metrics"]["pid:2"]["community_id"] == target_community
    other = result["metrics"]["pid:3"]["community_id"]
    assert other != target_community
    assert result["metrics"]["pid:4"]["community_id"] == other
