"""G4 - Evidence/Mentoring overlay tests (issue #5)."""

from __future__ import annotations

import pytest

from phdscout_group import community
from phdscout_group.corpus import build_papers, load_engine_artifact
from phdscout_group.graph import project_coauthor
from phdscout_group.identity import build_author_nodes, node_key_for
from phdscout_group.overlay import OverlayError, apply_overlay, load_overlay

from tests.helpers import (
    artifact_from, overlay, person, rec, write_dblp_xml, write_json,
)


def _substrate(tmp_path, records):
    path = write_json(tmp_path, "corpus.json", artifact_from(records))
    xml = write_dblp_xml(tmp_path, "snap.xml", records)
    papers, _ = build_papers(load_engine_artifact(path), dblp_xml=xml)
    nodes, _ = build_author_nodes(papers)
    edges, _ = project_coauthor(papers, nodes, node_key_for)
    structure = community.analyze(edges, target_key="pid:1", seed=7,
                                  resolutions=(1.0,))
    return nodes, structure


TWO_CLUSTER = [
    rec("article:1", "Left one", 2020, [("1", "T Adv"), ("2", "A Stu")]),
    rec("article:2", "Left two", 2021, [("1", "T Adv"), ("2", "A Stu")]),
    rec("article:3", "Right one", 2020, [("3", "X Ext"), ("4", "F Fac")]),
    rec("article:4", "Right two", 2021, [("3", "X Ext"), ("4", "F Fac")]),
]

ONE_CLUSTER = [
    rec("article:1", "Together", 2020, [("1", "T Adv"), ("2", "A Stu"),
                                        ("3", "X Ext")]),
    rec("article:2", "Together two", 2021, [("1", "T Adv"), ("2", "A Stu"),
                                            ("3", "X Ext")]),
]


def _apply(tmp_path, records, people):
    nodes, structure = _substrate(tmp_path, records)
    path = write_json(tmp_path, "overlay.json", overlay(people))
    entries, _ = load_overlay(path)
    return apply_overlay(nodes, structure, entries, target_key="pid:1")


def _labels(result):
    return {l["community_id"]: l
            for l in result["structure"]["community_interpretation"]["labels"]}


def test_role_without_evidence_refs_fails_closed(tmp_path):
    path = write_json(tmp_path, "overlay.json", overlay([
        person("A Stu", "A Stu", "VERIFIED_STUDENT", names=["A Stu"], refs=[]),
    ]))
    with pytest.raises(OverlayError, match="requires non-empty evidence_refs"):
        load_overlay(path)


def test_unresolved_role_needs_no_evidence_refs(tmp_path):
    path = write_json(tmp_path, "overlay.json", overlay([
        person("L Zhang", "L Zhang", "UNRESOLVED", names=["L Zhang"], refs=[]),
    ]))
    entries, _ = load_overlay(path)
    assert entries[0].amp_role == "UNRESOLVED"


def test_invalid_role_and_duplicate_person_fail_closed(tmp_path):
    bad = write_json(tmp_path, "bad.json", overlay([
        person("A Stu", "A Stu", "STUDENT", names=["A Stu"]),  # not in vocabulary
    ]))
    with pytest.raises(OverlayError, match="invalid amp_role"):
        load_overlay(bad)
    dup = write_json(tmp_path, "dup.json", overlay([
        person("A", "A Stu", "PROBABLE_STUDENT", names=["A Stu"]),
        person("A", "T Adv", "ADVISOR", names=["T Adv"]),
    ]))
    with pytest.raises(OverlayError, match="duplicate canonical_person_id"):
        load_overlay(dup)


def test_overlay_requires_an_explicit_match(tmp_path):
    path = write_json(tmp_path, "o.json", overlay([
        person("A Stu", "A Stu", "VERIFIED_STUDENT", names=[]),
    ]))
    with pytest.raises(OverlayError, match="needs match_pids or match_display_names"):
        load_overlay(path)


def test_one_node_matched_by_two_people_fails_closed(tmp_path):
    nodes, structure = _substrate(tmp_path, TWO_CLUSTER)
    path = write_json(tmp_path, "o.json", overlay([
        person("A Stu", "A Stu", "VERIFIED_STUDENT", names=["A Stu"]),
        person("Someone else", "A Stu again", "PROBABLE_STUDENT",
               names=["A Stu"]),
    ]))
    entries, _ = load_overlay(path)
    with pytest.raises(OverlayError, match="matched by multiple canonical persons"):
        apply_overlay(nodes, structure, entries, target_key="pid:1")


def test_unknown_stays_unknown(tmp_path):
    result = _apply(tmp_path, TWO_CLUSTER, [
        person("T", "T Adv", "ADVISOR", names=["T Adv"]),
    ])
    overlay_nodes = result["node_overlay"]
    assert overlay_nodes["pid:2"]["amp_role"] == "UNRESOLVED"
    assert overlay_nodes["pid:2"]["state"] == "UNKNOWN_STAYS_UNKNOWN"
    assert overlay_nodes["pid:2"]["evidence_refs"] == []
    assert result["overlay_summary"]["unknown_stays_unknown"] is True
    assert result["overlay_summary"]["graph_creates_relation_fact"] is False


def test_unmatched_declared_person_is_reported(tmp_path):
    result = _apply(tmp_path, TWO_CLUSTER, [
        person("T", "T Adv", "ADVISOR", names=["T Adv"]),
        person("Ghost", "Ghost Person", "VERIFIED_STUDENT",
               names=["Ghost Person"]),
    ])
    assert result["overlay_summary"]["unmatched_people"] == ["Ghost"]


def test_labels_lab_core_external_and_historical(tmp_path):
    result = _apply(tmp_path, TWO_CLUSTER, [
        person("T", "T Adv", "ADVISOR", names=["T Adv"]),
        person("A", "A Stu", "VERIFIED_STUDENT", names=["A Stu"],
               ledger="PRIMARY", relation="LEDGER"),
        person("X", "X Ext", "EXTERNAL_COLLABORATOR", names=["X Ext"],
               relation="NOT_ESTABLISHED", scope="HISTORICAL"),
        person("F", "F Fac", "OTHER_FACULTY", names=["F Fac"],
               relation="NOT_ESTABLISHED", scope="HISTORICAL"),
    ])
    labels = _labels(result)
    target_cid = result["structure"]["metrics"]["pid:1"]["community_id"]
    other_cid = result["structure"]["metrics"]["pid:3"]["community_id"]
    assert labels[target_cid]["label"] == "EVIDENCE_BACKED_LAB_CORE_CANDIDATE"
    assert labels[target_cid]["evidence_backed_student_count"] == 1
    assert labels[other_cid]["label"] == "HISTORICAL_COLLABORATION_CLUSTER"
    assert labels[other_cid]["external_collaborator_count"] == 1


def test_labels_insufficient_and_mixed(tmp_path):
    insufficient = _apply(tmp_path, TWO_CLUSTER, [
        person("X", "X Ext", "UNRESOLVED", names=["X Ext"], refs=[]),
        person("F", "F Fac", "UNRESOLVED", names=["F Fac"], refs=[]),
    ])
    labels = _labels(insufficient)
    assert all(l["label"] == "INSUFFICIENT_RELATION_EVIDENCE"
               for l in labels.values())

    mixed = _apply(tmp_path, ONE_CLUSTER, [
        person("T", "T Adv", "ADVISOR", names=["T Adv"]),
        person("A", "A Stu", "VERIFIED_STUDENT", names=["A Stu"],
               ledger="PRIMARY", relation="LEDGER"),
        person("X", "X Ext", "EXTERNAL_COLLABORATOR", names=["X Ext"],
               relation="NOT_ESTABLISHED"),
    ])
    labels = _labels(mixed)
    assert all(l["label"] == "MIXED_CLUSTER" for l in labels.values())


def test_label_reports_coverage_and_never_writes_relations(tmp_path):
    result = _apply(tmp_path, TWO_CLUSTER, [
        person("T", "T Adv", "ADVISOR", names=["T Adv"]),
    ])
    for label in _labels(result).values():
        assert 0.0 <= label["relation_coverage"] <= 1.0
        assert label["canonical_relation_write"] is False
        assert label["label_state"] == "NON_CANONICAL"
        assert set(label["evidence_basis"]) >= {
            "resolved_members", "coverage", "low_coverage", "confidence"}
