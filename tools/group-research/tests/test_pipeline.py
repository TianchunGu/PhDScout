"""G5-G7 - topics, temporal slices, CLI and end-to-end determinism."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from phdscout_group import report, topics
from phdscout_group.cli import main
from phdscout_group.corpus import build_papers, load_engine_artifact
from phdscout_group.temporal import TemporalError, load_phases

from tests.helpers import (
    artifact_from, overlay, person, rec, write_dblp_xml, write_json,
)


def _records():
    return [
        rec("article:1", "Fused GPU Kernel Optimization", 2019,
            [("1", "T Adv"), ("2", "A Stu")]),
        rec("article:2", "Sparse Tensor Core Operator", 2020,
            [("1", "T Adv"), ("2", "A Stu")]),
        rec("article:3", "Mixture of Experts Inference Runtime", 2020,
            [("1", "T Adv"), ("3", "B Stu2")]),
        rec("article:4", "Distributed Checkpointing for Large Models", 2021,
            [("1", "T Adv"), ("4", "F Fac")]),
        rec("article:5", "Sparse Operator Fusion on Tensor Cores", 2021,
            [("1", "T Adv"), ("2", "A Stu")]),
        rec("article:6", "MoE Runtime Scheduling", 2022,
            [("1", "T Adv"), ("3", "B Stu2")]),
        rec("article:7", "Parallel Checkpoint Recovery", 2021,
            [("1", "T Adv"), ("4", "F Fac"), ("5", "G Fac2")]),
    ]


def _inputs(tmp_path):
    records = _records()
    corpus_path = write_json(tmp_path, "corpus.json", artifact_from(records))
    xml = write_dblp_xml(tmp_path, "snap.xml", records)
    overlay_path = write_json(tmp_path, "overlay.json", overlay([
        person("T", "T Adv", "ADVISOR", names=["T Adv"]),
        person("A", "A Stu", "VERIFIED_STUDENT", names=["A Stu"],
               ledger="PRIMARY", relation="LEDGER"),
        person("B", "B Stu2", "PROBABLE_STUDENT", names=["B Stu2"],
               ledger="PAPER_GUIDANCE", relation="LEDGER"),
        person("F", "F Fac", "OTHER_FACULTY", names=["F Fac"],
               relation="NOT_ESTABLISHED"),
    ]))
    return corpus_path, xml, overlay_path


def _run(tmp_path, *, phases=None):
    corpus_path, xml, overlay_path = _inputs(tmp_path)
    return report.run(
        corpus_path=corpus_path, dblp_xml=xml, overlay_path=overlay_path,
        target_pid="1", target_display_name=None,
        target_person_id="T", as_of="2026-09-13", seed=7,
        phases_payload=phases)


def test_end_to_end_is_deterministic_and_non_canonical(tmp_path):
    first = _run(tmp_path)
    second = _run(tmp_path)
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
    assert first["canonical_state"] is False
    assert first["invariants"]["writes_canonical_state"] is False
    assert first["invariants"]["cluster_equals_lab_membership"] is False
    assert first["invariants"]["bipartite_is_analytical_source_of_truth"] is True
    assert first["scope"]["recursive_coauthor_crawl"] is False
    assert first["canonical_scope_doc"].endswith(
        "Research-Group-Intelligence-V1.md")


def test_topics_are_title_only_by_default_with_coverage(tmp_path):
    artifact = _run(tmp_path)
    cov = artifact["topics"]["coverage"]
    assert cov["paper_count"] == 7
    assert cov["abstract_available_count"] == 0
    assert cov["abstract_coverage_rate"] == 0.0
    assert cov["title_only_count"] == 7
    assert artifact["topics"]["embeddings"] is False
    assert artifact["topics"]["topic_mapping"] == "NOT_APPLIED"
    tokens = dict(artifact["topics"]["token_top"])
    assert "sparse" in tokens and "tensor" in tokens
    assert "the" not in tokens  # stopwords dropped


def test_topics_vocabulary_mapping_keeps_other_bucket(tmp_path):
    papers, _ = build_papers(load_engine_artifact(_inputs(tmp_path)[0]),
                             dblp_xml=_inputs(tmp_path)[1])
    result = topics.analyze(papers, vocabulary={"gpu": ["kernel", "gpu"]})
    assert result["topic_mapping"] == "APPLIED__CONTROLLED_VOCABULARY"
    assert result["topic_papers"]["gpu"]
    assert result["topic_papers"]["OTHER"]


def test_phase_names_require_evidence_backing(tmp_path):
    with pytest.raises(TemporalError, match="requires evidence_refs"):
        load_phases({"phases": [{"label": "X", "from_year": 2019,
                                 "to_year": 2020}]})


def test_overlapping_phases_are_ambiguous_not_auto_assigned(tmp_path):
    artifact = _run(tmp_path, phases={"phases": [
        {"label": "EARLY", "from_year": 2019, "to_year": 2020,
         "evidence_refs": ["05-Evidence/x.md"]},
        {"label": "LATE", "from_year": 2020, "to_year": 2022,
         "evidence_refs": ["05-Evidence/x.md"]},
    ]})
    assignment = artifact["temporal"]["phase_assignment"]
    assert assignment["2019"] == "EARLY"
    assert assignment["2020"] == "PHASE_AMBIGUOUS"
    assert assignment["2021"] == "LATE"
    assert artifact["temporal"]["phase_state"] == "APPLIED__EVIDENCE_BACKED"


def test_small_slice_fails_closed(tmp_path):
    artifact = _run(tmp_path)
    annual = artifact["temporal"]["annual"]
    assert annual["2019"]["paper_count"] == 1
    assert annual["2019"]["temporal_state"] == "INSUFFICIENT_TEMPORAL_EVIDENCE"
    assert annual["2019"]["communities"] == []
    assert annual["2021"]["temporal_state"] == "OK"


def test_annual_and_rolling_denominators_are_never_pooled(tmp_path):
    artifact = _run(tmp_path)
    temporal = artifact["temporal"]
    assert temporal["window_mode"] == ["annual", "rolling_3"]
    assert set(temporal["annual"]) == {"2019", "2020", "2021", "2022"}
    assert all("-" in key for key in temporal["rolling"])
    assert set(temporal["annual"]).isdisjoint(set(temporal["rolling"]))
    assert "never pooled" in temporal["denominators"]
    assert temporal["cluster_event_state"] == "ANALYTICAL_ONLY"


def test_cli_writes_only_to_out_dir(tmp_path):
    corpus_path, xml, overlay_path = _inputs(tmp_path)
    out = tmp_path / "out"
    rc = main(["build", "--corpus", corpus_path, "--dblp-xml", xml,
               "--overlay", overlay_path, "--target-pid", "1",
               "--target-person-id", "T", "--as-of", "2026-09-13",
               "--out", str(out), "--graphml"])
    assert rc == 0
    assert (out / "group_graph.json").exists()
    assert (out / "group_summary.md").exists()
    assert (out / "coauthor.graphml").exists()
    payload = json.loads((out / "group_graph.json").read_text(encoding="utf-8"))
    assert payload["canonical_state"] is False
    assert payload["target"]["node_key"] == "pid:1"
    # nothing was written outside the requested out dir
    assert sorted(p.name for p in Path(tmp_path).iterdir()
                  if p.is_dir()) == ["out"]


def test_cli_requires_a_target_selector(tmp_path, capsys):
    corpus_path, xml, overlay_path = _inputs(tmp_path)
    rc = main(["build", "--corpus", corpus_path, "--overlay", overlay_path,
               "--as-of", "2026-09-13", "--out", str(tmp_path / "o")])
    assert rc == 2
    assert "target-pid" in capsys.readouterr().err
