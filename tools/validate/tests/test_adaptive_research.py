"""Governance V1.3 Phase 4 — Adaptive Deep Dive V1 static coverage."""

from __future__ import annotations

import yaml

from phdscout_validate.adaptive_research import check_adaptive_research
from phdscout_validate.frontmatter import load_frontmatter_text
from phdscout_validate.links import LinkIndex
from phdscout_validate.model import Severity


def _doc(data, path, body="# body\n"):
    text = "---\n" + yaml.safe_dump(data, allow_unicode=True, sort_keys=False) + "---\n" + body
    return load_frontmatter_text(text, path, path)


def _log(**overrides):
    data = {"type": "deep-dive-log", "advisor": "[[测试导师]]",
            "baseline_head": "0" * 40, "assessed_at": "2026-09-03",
            "deep_dive_contract_version": 1, "canonical_state": False,
            "target_application_cycle": "2027", "profile_version": "2",
            "axes": {}}
    data.update(overrides)
    return _doc(data, "08-Logs/log.md")


def _evidence(path="05-Evidence/ev.md"):
    return _doc({"type": "evidence", "evidence_mode": "SOURCE"}, path)


def _index(*docs):
    items = list(docs)
    if not any(doc.relpath == "05-Evidence/ev.md" for doc in items):
        items.append(_evidence())
    return LinkIndex({doc.relpath: doc for doc in items})


def _errors(findings):
    return {f.rule_id for f in findings if f.severity == Severity.ERROR}


def _rules(findings):
    return {f.rule_id for f in findings}


def _gap(axis="mentoring", gap="是否存在具名在校博士 roster", relevance=None):
    row = {"axis": axis, "gap": gap}
    if relevance is not None:
        row["decision_relevance"] = relevance
    return row


def _round(question_id="Q1", axis="mentoring", question="该导师官方个人页是否存在具名在校博士生 roster？",
           rationale="mentoring score remains blank and this is a current high-value public-source gap",
           source_plan=None, result_summary="已确认官方个人页列出 3 名具名博士生",
           evidence_refs=None, next_decision="对已激活 mentoring axis 继续 relation attribution"):
    return {"question_id": question_id, "axis": axis, "question": question,
            "rationale": rationale,
            "source_plan": source_plan if source_plan is not None else
            ["official personal homepage", "college roster"],
            "result_summary": result_summary,
            "evidence_refs": evidence_refs if evidence_refs is not None else ["[[ev]]"],
            "next_decision": next_decision}


def _block(**overrides):
    block = {
        "objective": "在当前 decision-relevant gaps 中选出能改变 mentoring/graduation 判断的最有价值下一条问题",
        "initial_gaps": [_gap(relevance="mentoring score 仍 blank，且是当前高价值公开来源缺口")],
        "rounds": [_round()],
        "stop_reason": "required sufficiency reached; remaining unknown unlikely to change current application decision",
        "remaining_gaps": [_gap()],
    }
    block.update(overrides)
    return block


def _adaptive_log(**block_overrides):
    return _log(adaptive_research_version=1,
                adaptive_research=_block(**block_overrides))


def _errors_for_log(log, index=None):
    index = index if index is not None else _index()
    return _errors(check_adaptive_research(log, index))


# Legacy / activation gate ----------------------------------------------------

def test_ar_legacy_deep_dive_without_adaptive_block_passes():
    # 1. legacy Deep Dive without adaptive block = PASS
    log = _log()
    assert "adaptive_research" not in log.data
    assert not [f for f in check_adaptive_research(log, _index())
                if f.severity == Severity.ERROR]


def test_ar_valid_adaptive_trace_passes():
    # 2. valid adaptive trace = PASS
    log = _adaptive_log()
    assert not [f for f in check_adaptive_research(log, _index())
                if f.severity == Severity.ERROR]


def test_ar_version_must_equal_one():
    # 3. adaptive version != 1 = ERROR
    log = _log(adaptive_research_version=2, adaptive_research=_block())
    assert "AR_VERSION" in _errors_for_log(log)


def test_ar_block_must_be_mapping():
    # 4. adaptive_research not a mapping = ERROR
    log = _log(adaptive_research_version=1,
               adaptive_research=["not", "a", "mapping"])
    assert "AR_BLOCK_MAPPING" in _errors_for_log(log)


def test_ar_objective_blank_error():
    # 5. blank objective = ERROR
    log = _adaptive_log(objective="")
    assert "AR_OBJECTIVE_BLANK" in _errors_for_log(log)


def test_ar_initial_gaps_empty_error():
    # 6. initial_gaps empty = ERROR
    log = _adaptive_log(initial_gaps=[])
    assert "AR_INITIAL_GAPS_EMPTY" in _errors_for_log(log)


def test_ar_initial_gap_unknown_axis_error():
    # 7. initial gap unknown axis = ERROR
    log = _adaptive_log(initial_gaps=[
        _gap(axis="quantum_teleportation", relevance="x")])
    assert "AR_AXIS_UNKNOWN" in _errors_for_log(log)


def test_ar_initial_gap_missing_decision_relevance_error():
    # 8. initial gap missing decision_relevance = ERROR
    row = _gap()
    row.pop("decision_relevance", None)
    log = _adaptive_log(initial_gaps=[row])
    errs = _errors_for_log(log)
    assert "AR_INITIAL_GAP_RELEVANCE" in errs or "AR_GAP_FIELD" in errs


def test_ar_rounds_empty_error():
    # 9. rounds empty = ERROR
    log = _adaptive_log(rounds=[])
    assert "AR_ROUNDS_EMPTY" in _errors_for_log(log)


def test_ar_duplicate_question_id_error():
    # 10. duplicate question_id = ERROR
    log = _adaptive_log(rounds=[
        _round(question_id="Q1"),
        _round(question_id="Q1", question="另一个问题")])
    assert "AR_QID_DUP" in _errors_for_log(log)


def test_ar_round_unknown_axis_error():
    # 11. round unknown axis = ERROR
    log = _adaptive_log(rounds=[_round(axis="dream_axis")])
    assert "AR_AXIS_UNKNOWN" in _errors_for_log(log)


def test_ar_round_blank_question_error():
    # 12. round blank question = ERROR
    log = _adaptive_log(rounds=[_round(question="")])
    assert "AR_QUESTION_BLANK" in _errors_for_log(log)


def test_ar_round_blank_rationale_error():
    # 13. round blank rationale = ERROR
    log = _adaptive_log(rounds=[_round(rationale="")])
    assert "AR_RATIONALE_BLANK" in _errors_for_log(log)


def test_ar_source_plan_not_list_error():
    # 14. source_plan not a list = ERROR
    log = _adaptive_log(rounds=[_round(source_plan="homepage")])
    assert "AR_SOURCE_PLAN_TYPE" in _errors_for_log(log)


def test_ar_source_plan_empty_error():
    # 15. empty source_plan = ERROR
    log = _adaptive_log(rounds=[_round(source_plan=[])])
    assert "AR_SOURCE_PLAN_EMPTY" in _errors_for_log(log)


def test_ar_evidence_refs_not_list_error():
    # 16. evidence_refs not a list = ERROR
    log = _adaptive_log(rounds=[_round(evidence_refs="[[ev]]")])
    assert "AR_EVIDENCE_REFS_TYPE" in _errors_for_log(log)


def test_ar_unresolvable_evidence_ref_error():
    # 17. unresolvable Evidence ref = ERROR
    log = _adaptive_log(rounds=[_round(evidence_refs=["[[missing-evidence]]"])])
    assert "AR_EVIDENCE_UNRESOLVED" in _errors_for_log(log)


def test_ar_blank_result_summary_error():
    # 18. blank result_summary = ERROR
    log = _adaptive_log(rounds=[_round(result_summary="")])
    assert "AR_RESULT_BLANK" in _errors_for_log(log)


def test_ar_blank_next_decision_error():
    # 19. blank next_decision = ERROR
    log = _adaptive_log(rounds=[_round(next_decision="")])
    assert "AR_NEXT_DECISION_BLANK" in _errors_for_log(log)


def test_ar_blank_stop_reason_error():
    # 20. blank stop_reason = ERROR
    log = _adaptive_log(stop_reason="")
    assert "AR_STOP_BLANK" in _errors_for_log(log)


def test_ar_remaining_gaps_not_list_error():
    # 21. remaining_gaps not a list = ERROR
    log = _adaptive_log(remaining_gaps="mentoring still open")
    assert "AR_REMAINING_TYPE" in _errors_for_log(log)


def test_ar_remaining_gap_unknown_axis_error():
    # 22. remaining gap unknown axis = ERROR
    log = _adaptive_log(remaining_gaps=[_gap(axis="freeform_axis")])
    assert "AR_AXIS_UNKNOWN" in _errors_for_log(log)


def test_ar_existing_fixed_conditional_axis_passes():
    # 23. normal existing fixed conditional axis = PASS
    log = _log(adaptive_research_version=1, adaptive_research=_block(
        initial_gaps=[
            _gap(axis="publication_type",
                 gap="venue/type 是否影响 strength 判断",
                 relevance="publication_type conditional axis 已激活")],
        rounds=[
            _round(question_id="Q1", axis="author_disambiguation",
                   question="该 ORCID 记录与官方主页是否同一人？",
                   rationale="author disambiguation conditional axis 已激活且影响 corpus 归因",
                   result_summary="记录级绑定闭合",
                   evidence_refs=["[[ev]]"],
                   next_decision="corpus 归因可收口")],
    ))
    assert not [f for f in check_adaptive_research(log, _index())
                if f.severity == Severity.ERROR]
