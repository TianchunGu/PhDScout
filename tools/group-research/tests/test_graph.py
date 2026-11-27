"""G2 - bipartite substrate and coauthor projection tests (issue #3)."""

from __future__ import annotations

from phdscout_group.corpus import build_papers, load_engine_artifact
from phdscout_group.graph import (
    author_metrics, build_bipartite, project_coauthor,
)
from phdscout_group.identity import build_author_nodes, node_key_for

from tests.helpers import artifact_from, rec, write_dblp_xml, write_json


def _pipeline(tmp_path, records):
    path = write_json(tmp_path, "corpus.json", artifact_from(records))
    xml = write_dblp_xml(tmp_path, "snap.xml", records)
    papers, _ = build_papers(load_engine_artifact(path), dblp_xml=xml)
    nodes, _ = build_author_nodes(papers)
    return papers, nodes


def test_newman_weighting_large_paper_cannot_inflate_a_pair(tmp_path):
    big = [(str(i), f"N{i} P{i}") for i in range(1, 21)]
    records = [
        rec("article:big", "Big Collaboration", 2023, big),
        rec("article:small", "Small", 2023, [("1", "N1 P1"), ("2", "N2 P2")]),
    ]
    papers, nodes = _pipeline(tmp_path, records)
    edges, stats = project_coauthor(papers, nodes, node_key_for)
    big_edge = edges[("pid:1", "pid:2")]
    assert big_edge.shared_paper_count == 2
    # 1/19 from the 20-author paper + 1.0 from the 2-author paper
    assert abs(big_edge.collaboration_weight - (1 / 19 + 1.0)) < 1e-12
    only_big = edges[("pid:3", "pid:4")]
    assert only_big.shared_paper_count == 1
    assert abs(only_big.collaboration_weight - 1 / 19) < 1e-12
    assert stats["weighting"] == "shared_paper_count + newman_1_over_(d-1)"


def test_every_edge_traces_back_to_its_papers(tmp_path):
    records = [
        rec("article:1", "Alpha", 2020, [("1", "T Adv"), ("2", "A Stu")]),
        rec("article:2", "Beta", 2021, [("1", "T Adv"), ("2", "A Stu"),
                                        ("3", "X Ext")]),
    ]
    papers, nodes = _pipeline(tmp_path, records)
    edges, _ = project_coauthor(papers, nodes, node_key_for)
    keys = {p.source_key for p in papers}
    for edge in edges.values():
        assert set(edge.paper_keys) <= keys
        assert edge.paper_keys
        assert edge.shared_paper_count == len(set(edge.paper_keys))
    assert edges[("pid:1", "pid:2")].shared_paper_count == 2
    assert edges[("pid:1", "pid:2")].first_shared_year == 2020
    assert edges[("pid:1", "pid:2")].last_shared_year == 2021


def test_projection_is_deterministic(tmp_path):
    records = [
        rec("article:1", "Alpha", 2020, [("1", "T Adv"), ("2", "A Stu"),
                                         ("3", "X Ext")]),
        rec("article:2", "Beta", 2021, [("1", "T Adv"), ("4", "F Fac")]),
    ]
    papers, nodes = _pipeline(tmp_path, records)
    first = project_coauthor(papers, nodes, node_key_for)[0]
    second = project_coauthor(papers, nodes, node_key_for)[0]
    assert {k: v.to_dict() for k, v in first.items()} == {
        k: v.to_dict() for k, v in second.items()}


def test_author_order_preserved_without_derived_facts(tmp_path):
    records = [
        rec("article:1", "Alpha", 2020, [("2", "A Stu"), ("1", "T Adv"),
                                         ("3", "X Ext")]),
    ]
    papers, nodes = _pipeline(tmp_path, records)
    edges, _ = build_bipartite(papers, nodes, node_key_for)
    assert [e["author"] for e in edges] == ["pid:2", "pid:1", "pid:3"]
    assert [e["position"] for e in edges] == [0, 1, 2]
    # no derived first-author / corresponding facts anywhere in the edge shape
    assert set(edges[0]) == {"paper", "author", "position", "provenance"}


def test_author_metrics_describe_position_and_activity(tmp_path):
    records = [
        rec("article:1", "Alpha", 2020, [("1", "T Adv"), ("2", "A Stu")]),
        rec("article:2", "Beta", 2022, [("1", "T Adv"), ("2", "A Stu")]),
        rec("article:3", "Gamma", 2023, [("1", "T Adv"), ("3", "X Ext")]),
    ]
    papers, nodes = _pipeline(tmp_path, records)
    metrics = author_metrics(papers, nodes, node_key_for, "pid:2")
    a = metrics["pid:2"]
    assert a["papers_total"] == 2
    assert a["papers_with_target"] == 2
    assert a["first_active_year"] == 2020
    assert a["last_active_year"] == 2022
    assert a["active_span_years"] == 3
    assert a["position_histogram"] == {"1": 2}
    t = metrics["pid:1"]
    assert t["papers_total"] == 3
    # `papers_with_target` = papers that also contain the target key (pid:2)
    assert t["papers_with_target"] == 2
