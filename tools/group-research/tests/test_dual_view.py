"""Dual structural views: FULL_EGO vs COLLABORATOR_ONLY (hardening A6-A11)."""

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


# T co-authors with A, B, C, D; A-B-C also co-author WITHOUT T; D only ever
# appears with T (so D must surface as an isolated node in the collaborator
# view rather than disappearing).
RECORDS = [
    rec("article:1", "Together", 2020, [("1", "T Adv"), ("2", "A Stu"),
                                        ("3", "B Stu")]),
    rec("article:2", "Pair", 2021, [("2", "A Stu"), ("3", "B Stu")]),
    rec("article:3", "Again", 2022, [("2", "A Stu"), ("3", "B Stu")]),
    rec("article:4", "Solo", 2023, [("1", "T Adv"), ("4", "C Ext")]),
    rec("article:5", "PairTwo", 2024, [("3", "B Stu"), ("4", "C Ext")]),
    rec("article:6", "OnlyTarget", 2025, [("1", "T Adv"), ("5", "D Ext")]),
]


def test_full_ego_is_default_and_construction_conditioned(tmp_path):
    edges = _edges(tmp_path, RECORDS)
    full = community.analyze(edges, target_key="pid:1", seed=7,
                             resolutions=(1.0,))
    assert full["view"] == "FULL_EGO_GRAPH"
    assert full["target_present"] is True
    assert full["centrality_scope"] == "DESCRIPTIVE_WITHIN_EGO_CORPUS"
    assert full["target_connectivity_interpretation"] == "CONSTRUCTION_CONDITIONED"
    assert "BY CONSTRUCTION" in full["sampling_note"]
    # target degree == node_count - 1 by corpus construction
    assert full["metrics"]["pid:1"]["degree"] == full["node_count"] - 1


def test_collaborator_only_removes_target_and_its_edges(tmp_path):
    edges = _edges(tmp_path, RECORDS)
    collab = community.analyze(edges, target_key="pid:1", seed=7,
                               resolutions=(1.0,), exclude_target=True,
                               view=community.View.COLLABORATOR_ONLY)
    assert collab["view"] == "COLLABORATOR_ONLY_GRAPH"
    assert collab["target_present"] is False
    assert collab["structural_state"] == "OK"
    assert "pid:1" not in collab["metrics"]
    assert collab["node_count"] == 4  # A, B, C, D
    # A-B and B-C pair edges survive without the target
    assert collab["metrics"]["pid:2"]["degree"] == 1
    assert collab["metrics"]["pid:3"]["degree"] == 2
    assert collab["metrics"]["pid:4"]["degree"] == 1
    # D only ever co-authored with the target -> isolated, not dropped
    assert collab["isolated_nodes"] == ["pid:5"]
    assert collab["metrics"]["pid:5"]["degree"] == 0
    assert collab["centrality_scope"] == "DESCRIPTIVE_WITHIN_COLLABORATOR_SUBGRAPH"


def test_collaborator_only_does_not_report_target_affinity(tmp_path):
    edges = _edges(tmp_path, RECORDS)
    collab = community.analyze(edges, target_key="pid:1", seed=7,
                               resolutions=(1.0,), exclude_target=True)
    assert all(m["co_clustered_with_target_rate"] is None
               for m in collab["metrics"].values())


def test_collaborator_only_is_deterministic(tmp_path):
    edges = _edges(tmp_path, RECORDS)
    first = community.analyze(edges, target_key="pid:1", seed=7,
                              exclude_target=True)
    second = community.analyze(edges, target_key="pid:1", seed=7,
                               exclude_target=True)
    assert first == second


def test_collaborator_only_fails_closed_when_too_small(tmp_path):
    records = [rec("article:1", "Only", 2020, [("1", "T Adv"), ("2", "A Stu")])]
    edges = _edges(tmp_path, records)
    collab = community.analyze(edges, target_key="pid:1", seed=7,
                               exclude_target=True)
    assert collab["structural_state"] == "INSUFFICIENT_STRUCTURE"
    assert "collaborator-only" in collab["structural_reason"]
    assert "communities" not in collab


def test_full_ego_still_fails_closed_without_target(tmp_path):
    edges = _edges(tmp_path, RECORDS)
    result = community.analyze(edges, target_key="pid:999", seed=7)
    assert result["structural_state"] == "INSUFFICIENT_STRUCTURE"


def test_two_views_are_both_available_and_differ(tmp_path):
    edges = _edges(tmp_path, RECORDS)
    full = community.analyze(edges, target_key="pid:1", seed=7)
    collab = community.analyze(edges, target_key="pid:1", seed=7,
                               exclude_target=True)
    assert full["structural_state"] == "OK"
    assert collab["structural_state"] == "OK"
    assert full["node_count"] == collab["node_count"] + 1
    assert full["edge_count"] != collab["edge_count"]
    # both views report the same stability vocabulary
    for view in (full, collab):
        for metric in view["metrics"].values():
            assert "membership_stability" in metric
            assert "seed_stability" in metric
