"""R1 repair semantics: 0-based first author + PASS requires CONFIRMED identity.

These are the two frozen rules of the semantic repair:

    FIRST AUTHOR = POSITION 0
    PASS REQUIRES CONFIRMED TARGET IDENTITY

plus the accounting/presentation invariants (128 visible rows, three-part
repo-write wording, source-state taxonomy).
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "portfolio"))

import acquire  # noqa: E402
import run_portfolio as rp  # noqa: E402


def test_nested_advisors_and_evidence_keep_same_subject_key(tmp_path, monkeypatch):
    advisors = tmp_path / "03-Advisors"
    evidence = tmp_path / "05-Evidence"
    a = advisors / "985高校" / "测试大学" / "测试大学-张三.md"
    e = evidence / "测试大学" / "张三" / "证据.md"
    a.parent.mkdir(parents=True)
    e.parent.mkdir(parents=True)
    a.write_text('---\ntype: advisor\nname: 张三\nschool: 测试大学\n---\n', encoding="utf-8")
    e.write_text('---\ntype: evidence\nsubject: "[[03-Advisors/985高校/测试大学/测试大学-张三]]"\n---\n', encoding="utf-8")
    monkeypatch.setattr(rp, "REPO", tmp_path)
    monkeypatch.setattr(rp, "ADVISORS_DIR", advisors)
    monkeypatch.setattr(rp, "EVIDENCE_DIR", evidence)
    assert rp.collect_advisors()[0]["slug"] == "测试大学-张三"
    assert "测试大学-张三" in rp.collect_evidence_anchors()


# --------------------------------------------------------------------------
# FIRST AUTHOR = POSITION 0
# --------------------------------------------------------------------------

def test_position_zero_is_the_first_author():
    sig = rp.gap_reasons_for_node({"position_histogram": {"0": 1},
                                   "last_active_year": 2024}, {})
    assert sig["first_author_occurrences"] == 1
    assert sig["recent_first_author"] is True
    assert "recent_first_author" in sig["reasons"]


def test_position_one_is_not_a_first_author():
    """1 is the SECOND author slot; reading it as first author was the bug."""
    sig = rp.gap_reasons_for_node({"position_histogram": {"1": 5},
                                   "last_active_year": 2024}, {})
    assert sig["first_author_occurrences"] == 0
    assert sig["recent_first_author"] is False
    assert sig["reasons"] == []


def test_position_two_is_not_a_first_author():
    sig = rp.gap_reasons_for_node({"position_histogram": {"2": 9},
                                   "last_active_year": 2024}, {})
    assert sig["first_author_occurrences"] == 0
    assert sig["recent_first_author"] is False


def test_first_author_occurrences_equals_histogram_zero_key():
    ph = {"0": 3, "1": 4, "2": 1}
    sig = rp.gap_reasons_for_node({"position_histogram": ph,
                                   "last_active_year": 2023}, {})
    assert sig["first_author_occurrences"] == ph[rp.FIRST_AUTHOR_POSITION_KEY]
    assert rp.FIRST_AUTHOR_POSITION_KEY == "0"


def test_stale_first_author_is_not_recent():
    sig = rp.gap_reasons_for_node({"position_histogram": {"0": 1},
                                   "last_active_year": 2015}, {})
    assert sig["first_author_occurrences"] == 1
    assert sig["recent_first_author"] is False


def test_both_reasons_do_not_double_count():
    sig = rp.gap_reasons_for_node({"position_histogram": {"0": 2},
                                   "last_active_year": 2025},
                                  {"degree": 5, "core_number": 4})
    assert sig["recent_first_author"] and sig["structural"]
    assert sig["both"] is True
    assert sig["reasons"] == ["recent_first_author",
                              "top_collaborator_only_structural_node"]


def test_structural_gap_alone_is_a_priority_signal_not_a_relation():
    sig = rp.gap_reasons_for_node({"position_histogram": {}},
                                  {"degree": 9, "core_number": 5})
    assert sig["recent_first_author"] is False
    assert sig["reasons"] == ["top_collaborator_only_structural_node"]


def test_gap_counts_are_precomputed_before_the_top_k_cap():
    """Counts must cover all qualifying nodes, not just the displayed slice."""
    nodes = [{"node_key": f"name:a{i}", "display_name": f"A{i}",
              "display_names": [f"A{i}"], "identity_state": "UNRESOLVED"}
             for i in range(20)]
    artifact = {
        "identity": {"nodes": nodes},
        "author_metrics": {f"name:a{i}": {"position_histogram": {"0": 1},
                                          "last_active_year": 2024}
                           for i in range(20)},
        "collaborator_structure": {"metrics": {}},
    }
    gaps, counts = rp.material_relation_gaps(artifact, {"people": []}, top_k=5)
    assert len(gaps) == 5
    assert counts["total"] == 20
    assert counts["recent_first_author"] == 20
    assert counts["structural"] == 0
    assert counts["both"] == 0


# --------------------------------------------------------------------------
# PASS REQUIRES CONFIRMED TARGET IDENTITY
# --------------------------------------------------------------------------

def test_provisional_identity_can_never_pass():
    state, reason = rp.decide_final_state(
        identity_verdict="PROVISIONAL", full_structure="OK",
        collaborator_structure="OK", provider_id_rate=1.0)
    assert state == "PARTIAL"
    assert "PROVISIONAL" in reason


def test_confirmed_identity_may_pass():
    state, reason = rp.decide_final_state(
        identity_verdict="CONFIRMED", full_structure="OK",
        collaborator_structure="OK", provider_id_rate=1.0)
    assert state == "PASS"
    assert reason


def test_unresolved_identity_is_not_pass():
    state, _ = rp.decide_final_state(
        identity_verdict="UNRESOLVED", full_structure="OK",
        collaborator_structure="OK", provider_id_rate=1.0)
    assert state == "PARTIAL"


def test_structural_failure_needs_no_identity_verdict():
    state, reason = rp.decide_final_state(
        identity_verdict="CONFIRMED", full_structure="INSUFFICIENT_STRUCTURE",
        collaborator_structure="OK", provider_id_rate=1.0)
    assert state == "FAIL_CLOSED"
    assert "structure" in reason


def test_low_provider_coverage_is_partial_even_when_confirmed():
    state, reason = rp.decide_final_state(
        identity_verdict="CONFIRMED", full_structure="OK",
        collaborator_structure="OK", provider_id_rate=0.2)
    assert state == "PARTIAL"
    assert "provider" in reason


def test_incoherent_corpus_handle_cannot_pass():
    """OpenAlex author-entity splits must block PASS, not be silently absorbed."""
    state, reason = rp.decide_final_state(
        identity_verdict="CONFIRMED", full_structure="OK",
        collaborator_structure="OK", provider_id_rate=1.0,
        handle_inconsistent_papers=1)
    assert state == "PARTIAL"
    assert "AUTHOR_ENTITY_INCONSISTENCY" in reason


def test_coherent_handle_still_passes():
    state, _ = rp.decide_final_state(
        identity_verdict="CONFIRMED", full_structure="OK",
        collaborator_structure="OK", provider_id_rate=1.0,
        handle_inconsistent_papers=0)
    assert state == "PASS"


# --------------------------------------------------------------------------
# Accounting presentation invariants
# --------------------------------------------------------------------------

def _advisor(i: int) -> dict:
    return {"slug": f"学校{i}-导师{i}", "school": f"学校{i}", "priority": "P1",
            "name": f"导师{i}", "name_en": "", "email": "", "college": "",
            "status": "深度调查", "research_topics": [], "refs": [],
            "path": f"03-Advisors/学校{i}-导师{i}.md"}


def _row(i: int, state: str, identity: str) -> dict:
    return {"advisor": f"学校{i}-导师{i}", "name": f"导师{i}",
            "school": f"学校{i}", "priority": "P1", "corpus_state": "UNAVAILABLE",
            "dblp_identity": identity, "papers": 0, "authors": 0,
            "final_rgi_state": state, "material_relation_gaps": 0,
            "notes": []}


def test_accounting_has_no_duplicate_and_no_missing_advisor():
    advisors = [_advisor(i) for i in range(6)]
    rows = ([_row(i, "PASS", "CONFIRMED") for i in range(2)]
            + [_row(i + 2, "PARTIAL", "PROVISIONAL") for i in range(2)]
            + [_row(i + 4, "IDENTITY_UNRESOLVED", "UNRESOLVED") for i in range(2)])
    summary = rp.aggregate(rows, advisors, {})
    assert summary["TOTAL_ADVISORS"] == 6
    assert summary["ACCOUNTED_ADVISORS"] == 6
    assert summary["VISIBLE_ACCOUNTING_ROWS"] == 6
    assert summary["unique_advisor_rows"] == 6
    assert summary["accounting_consistent"] is True
    assert (summary["RGI_FULL_PASS"] + summary["RGI_PARTIAL"]
            + summary["NOT_ANALYSABLE"]) == summary["TOTAL_ADVISORS"]
    assert summary["PASS_WITH_PROVISIONAL_IDENTITY"] == 0


def test_aggregate_flags_a_pass_with_provisional_identity():
    advisors = [_advisor(0)]
    rows = [_row(0, "PASS", "PROVISIONAL")]
    summary = rp.aggregate(rows, advisors, {})
    assert summary["PASS_WITH_PROVISIONAL_IDENTITY"] == 1


def test_repo_write_wording_is_three_part_and_never_bare_repo_write():
    advisors = [_advisor(0)]
    rows = [_row(0, "IDENTITY_UNRESOLVED", "UNRESOLVED")]
    summary = rp.aggregate(rows, advisors, {})
    assert "REPO_WRITE" not in summary
    assert "CANONICAL_REPO_WRITE" in summary
    assert "TRACKED_RUNTIME_ARTIFACT_WRITE" in summary
    assert summary["RAW_CACHE_TRACKED"] == "NO"
    assert summary["OPENALEX_TOTAL_DAILY_CAPACITY"] == "NOT_INFERRED"


# --------------------------------------------------------------------------
# Source-state taxonomy
# --------------------------------------------------------------------------

def test_budget_exhaustion_is_not_reported_as_rate_limit():
    body = '{"error":"Rate limit exceeded","message":"Insufficient budget. ' \
           'This request costs $0.001 but you only have $0.0006 remaining."}'
    assert acquire.classify_source_response(429, body) == "SOURCE_BLOCKED_BUDGET"


def test_plain_429_is_rate_limited():
    assert acquire.classify_source_response(
        429, '{"message":"Too Many Requests"}') == "SOURCE_RATE_LIMITED"


def test_access_control_block_is_classified_separately():
    assert acquire.classify_source_response(
        403, "denied") == "SOURCE_BLOCKED_ACCESS_CONTROL"
    assert acquire.classify_source_response(
        503, "<title>Making sure you're not a bot! Anubis</title>"
    ) == "SOURCE_BLOCKED_ACCESS_CONTROL"


def test_ok_response_is_available():
    assert acquire.classify_source_response(200, "{}") == "SOURCE_AVAILABLE"


def test_http_200_challenge_page_is_not_availability():
    """DBLP's Anubis serves its challenge with HTTP 200; that is a block."""
    body = ('<!doctype html><html lang="en"><head><title>Making sure '
            'you&#39;re not a bot!</title>')
    assert acquire.classify_source_response(
        200, body) == "SOURCE_BLOCKED_ACCESS_CONTROL"


def test_taxonomy_is_frozen_enum():
    assert set(acquire.SOURCE_STATES) == {
        "SOURCE_BLOCKED_ACCESS_CONTROL", "SOURCE_BLOCKED_BUDGET",
        "SOURCE_RATE_LIMITED", "SOURCE_AVAILABLE", "SOURCE_NOT_ATTEMPTED"}
