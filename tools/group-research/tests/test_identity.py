"""G1 - identity projection anti-conflation tests (issue #2 acceptance)."""

from __future__ import annotations

import pytest

from phdscout_group.corpus import CorpusError, build_papers, load_engine_artifact
from phdscout_group.identity import (
    MERGE_REASON_DISPLAY_NAME_ONLY, MERGE_REASON_PID_VARIANTS,
    build_author_nodes, resolve_target_node,
)

from tests.helpers import artifact_from, rec, write_dblp_xml, write_json


def _build(tmp_path, records, *, with_xml=True):
    path = write_json(tmp_path, "corpus.json", artifact_from(records))
    xml = write_dblp_xml(tmp_path, "snap.xml", records) if with_xml else None
    papers, meta = build_papers(load_engine_artifact(path), dblp_xml=xml)
    return papers, meta


def test_same_name_different_pid_is_not_merged(tmp_path):
    records = [
        rec("article:1", "Alpha", 2020, [("1", "T Adv"), ("7", "J Kim")]),
        rec("article:2", "Beta", 2021, [("1", "T Adv"), ("8", "J Kim")]),
    ]
    papers, _ = _build(tmp_path, records)
    nodes, report = build_author_nodes(papers)
    assert "pid:7" in nodes and "pid:8" in nodes
    assert nodes["pid:7"].display_names == ["J Kim"]
    assert nodes["pid:8"].display_names == ["J Kim"]
    assert report["display_name_collisions_refused"] == {"J Kim": ["7", "8"]}
    assert report["merge_policy"] == "PROVIDER_ID_ONLY__NO_FUZZY_NAME_MERGE"


def test_same_pid_name_variants_are_merged(tmp_path):
    records = [
        rec("article:1", "Alpha", 2020, [("1", "T Adv"), ("9", "M Variant")]),
        rec("article:2", "Beta", 2021, [("1", "T Adv"), ("9", "M Varianté")]),
    ]
    papers, _ = _build(tmp_path, records)
    nodes, report = build_author_nodes(papers)
    node = nodes["pid:9"]
    assert sorted(node.display_names) == ["M Variant", "M Varianté"]
    assert node.merge_reason == MERGE_REASON_PID_VARIANTS
    assert report["provider_id_variant_merges"] == {
        "9": ["M Variant", "M Varianté"]}
    assert report["merge_count"] == 1


def test_display_name_only_node_may_conflate(tmp_path):
    records = [
        rec("article:1", "Alpha", 2020, [("1", "T Adv"), ("7", "J Kim")]),
    ]
    papers, meta = _build(tmp_path, records, with_xml=False)
    assert meta["pid_join"] == "NOT_REQUESTED"
    nodes, report = build_author_nodes(papers)
    key = "name:J Kim"
    assert nodes[key].may_conflate is True
    assert nodes[key].identity_state == "UNRESOLVED"
    assert nodes[key].merge_reason == MERGE_REASON_DISPLAY_NAME_ONLY
    assert report["may_conflate_nodes"] == 2


def test_pid_join_mismatch_fails_closed(tmp_path):
    records = [rec("article:1", "Alpha", 2020, [("1", "T Adv")])]
    path = write_json(tmp_path, "corpus.json", artifact_from(records))
    xml = write_dblp_xml(tmp_path, "snap.xml", [
        rec("article:OTHER", "Alpha", 2020, [("1", "T Adv")])])
    with pytest.raises(CorpusError, match="pid join failed"):
        build_papers(load_engine_artifact(path), dblp_xml=xml)


def test_author_name_mismatch_fails_closed(tmp_path):
    records = [rec("article:1", "Alpha", 2020, [("1", "T Adv")])]
    path = write_json(tmp_path, "corpus.json", artifact_from(records))
    xml = write_dblp_xml(tmp_path, "snap.xml", [
        rec("article:1", "Alpha", 2020, [("1", "Someone Else")])])
    with pytest.raises(CorpusError, match="name mismatch"):
        build_papers(load_engine_artifact(path), dblp_xml=xml)


def test_resolve_target_node_is_explicit(tmp_path):
    records = [rec("article:1", "Alpha", 2020, [("1", "T Adv")])]
    papers, _ = _build(tmp_path, records)
    nodes, _ = build_author_nodes(papers)
    assert resolve_target_node(nodes, target_pid="1") == "pid:1"
    with pytest.raises(KeyError):
        resolve_target_node(nodes, target_pid="999")
    with pytest.raises(ValueError):
        resolve_target_node(nodes)


def test_no_canonical_merge_without_provider_id(tmp_path):
    """Two identical display names with no pids stay one node, flagged."""
    records = [
        rec("article:1", "Alpha", 2020, [("1", "T Adv"), ("2", "S One")]),
        rec("article:2", "Beta", 2021, [("1", "T Adv"), ("3", "S One")]),
    ]
    papers, _ = _build(tmp_path, records, with_xml=False)
    nodes, _ = build_author_nodes(papers)
    assert "name:S One" in nodes
    assert nodes["name:S One"].may_conflate is True
    assert nodes["name:S One"].occurrences == 2
