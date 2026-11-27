"""Mechanical self-consistency checks + evidence-basis threshold tests."""

from __future__ import annotations

import copy
import json

from phdscout_group import checks
from phdscout_group.overlay import MAJORITY_COVERAGE_THRESHOLD, evidence_basis

from tests.helpers import artifact_from, overlay, person, rec, write_dblp_xml, write_json
from phdscout_group import report


def _artifact(tmp_path):
    records = [
        rec("article:1", "Alpha", 2020, [("1", "T Adv"), ("2", "A Stu")]),
        rec("article:2", "Beta", 2021, [("1", "T Adv"), ("2", "A Stu"),
                                        ("3", "X Ext")]),
        rec("article:3", "Gamma", 2022, [("2", "A Stu"), ("3", "X Ext")]),
        rec("article:4", "Delta", 2023, [("1", "T Adv"), ("4", "F Fac")]),
    ]
    corpus_path = write_json(tmp_path, "c.json", artifact_from(records))
    xml = write_dblp_xml(tmp_path, "s.xml", records)
    overlay_path = write_json(tmp_path, "o.json", overlay([
        person("T", "T Adv", "ADVISOR", names=["T Adv"]),
        person("A", "A Stu", "VERIFIED_STUDENT", names=["A Stu"],
               ledger="PRIMARY", relation="LEDGER"),
        person("X", "X Ext", "EXTERNAL_COLLABORATOR", names=["X Ext"],
               relation="NOT_ESTABLISHED"),
        person("F", "F Fac", "OTHER_FACULTY", names=["F Fac"],
               relation="NOT_ESTABLISHED"),
    ]))
    return report.run(corpus_path=corpus_path, dblp_xml=xml,
                      overlay_path=overlay_path, target_pid="1",
                      target_display_name=None, target_person_id="T",
                      as_of="2026-09-13", seed=7)


# ---- A1 evidence-basis threshold ------------------------------------------

def test_evidence_basis_thresholds():
    cases = {0.0: "NO_RELATION_EVIDENCE",
             0.29: "LABEL_DESCRIBES_EVIDENCE_BACKED_SUBSET_ONLY",
             0.30: "LABEL_DESCRIBES_EVIDENCE_BACKED_SUBSET_ONLY",
             0.40: "LABEL_DESCRIBES_EVIDENCE_BACKED_SUBSET_ONLY",
             0.49: "LABEL_DESCRIBES_EVIDENCE_BACKED_SUBSET_ONLY",
             0.50: "LABEL_DESCRIBES_MAJORITY_EVIDENCE",
             1.0: "LABEL_DESCRIBES_MAJORITY_EVIDENCE"}
    for coverage, expected in cases.items():
        basis = evidence_basis(coverage, resolved_members=1)
        assert basis["basis_state"] == expected, coverage
    assert MAJORITY_COVERAGE_THRESHOLD == 0.5


def test_evidence_basis_confidence_is_a_separate_axis():
    subset_medium = evidence_basis(0.30, 1)
    assert subset_medium["basis_state"] == (
        "LABEL_DESCRIBES_EVIDENCE_BACKED_SUBSET_ONLY")
    assert subset_medium["confidence"] == "MEDIUM"
    low = evidence_basis(0.29, 1)
    assert low["confidence"] == "LOW"
    high = evidence_basis(0.50, 1)
    assert high["confidence"] == "HIGH"
    assert high["basis_state"] == "LABEL_DESCRIBES_MAJORITY_EVIDENCE"


def test_no_majority_wording_below_fifty_percent(tmp_path):
    artifact = _artifact(tmp_path)
    assert checks.evidence_basis_failures(artifact) == []
    broken = copy.deepcopy(artifact)
    labels = broken["structure"]["community_interpretation"]["labels"]
    labels[0]["evidence_basis"] = {"coverage": 0.40,
                                   "basis_state":
                                   "LABEL_DESCRIBES_MAJORITY_EVIDENCE"}
    assert checks.evidence_basis_failures(broken)


# ---- A2/A3 traceability ----------------------------------------------------

def test_traceability_passes_on_real_artifact(tmp_path):
    artifact = _artifact(tmp_path)
    assert checks.traceability_failures(artifact) == []
    assert checks.newman_weight_failures(artifact) == []
    assert checks.all_failures(artifact) == []


def test_traceability_flags_empty_paper_keys(tmp_path):
    artifact = copy.deepcopy(_artifact(tmp_path))
    artifact["coauthor"]["edges"][0]["paper_keys"] = []
    assert any("no paper_keys" in f
               for f in checks.traceability_failures(artifact))


def test_traceability_flags_unknown_paper_key(tmp_path):
    artifact = copy.deepcopy(_artifact(tmp_path))
    artifact["coauthor"]["edges"][0]["paper_keys"] = ["article:GHOST"]
    artifact["coauthor"]["edges"][0]["shared_paper_count"] = 1
    failures = checks.traceability_failures(artifact)
    assert any("unknown" in f for f in failures)


def test_traceability_flags_count_mismatch(tmp_path):
    artifact = copy.deepcopy(_artifact(tmp_path))
    artifact["coauthor"]["edges"][0]["shared_paper_count"] = 99
    assert any("shared_paper_count" in f
               for f in checks.traceability_failures(artifact))


def test_traceability_flags_duplicate_keys_inflating_count(tmp_path):
    artifact = copy.deepcopy(_artifact(tmp_path))
    edge = artifact["coauthor"]["edges"][0]
    edge["paper_keys"] = [edge["paper_keys"][0]] * 3
    edge["shared_paper_count"] = 3
    failures = checks.traceability_failures(artifact)
    assert any("duplicate paper_keys" in f for f in failures)


def test_newman_weight_never_exceeds_count(tmp_path):
    artifact = copy.deepcopy(_artifact(tmp_path))
    artifact["coauthor"]["edges"][0]["collaboration_weight"] = 50.0
    artifact["coauthor"]["edges"][0]["shared_paper_count"] = 1
    assert checks.newman_weight_failures(artifact)


def test_corpus_universe_falls_back_for_legacy_artifacts(tmp_path):
    artifact = copy.deepcopy(_artifact(tmp_path))
    del artifact["corpus"]["paper_keys"]
    universe = checks.corpus_universe(artifact)
    assert universe == {be["paper"] for be in artifact["bipartite"]["edges"]}


def test_checks_are_json_serializable_and_stable(tmp_path):
    artifact = _artifact(tmp_path)
    assert json.dumps(checks.all_failures(artifact)) == "[]"
