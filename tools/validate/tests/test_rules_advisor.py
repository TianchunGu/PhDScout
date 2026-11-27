"""Advisor rule tests (positive + negative)."""

from __future__ import annotations

from phdscout_validate.frontmatter import load_frontmatter_text
from phdscout_validate.links import LinkIndex
from phdscout_validate.rules import check_advisor

from .conftest import (
    VALID_ADVISOR,
    VALID_EVIDENCE,
    VALID_RESEARCH_AREA,
    VALID_SCHOOL,
    build_repo,
    write_file,
)


def _load(text, relpath="03-Advisors/x.md"):
    return load_frontmatter_text(text, relpath, relpath)


def _index_from(repo):
    from phdscout_validate.frontmatter import load_all_markdown
    docs = load_all_markdown(repo, [
        "00-Home", "01-Profile", "02-Schools", "03-Advisors",
        "04-Research-Areas", "05-Evidence", "06-Comparisons",
        "07-Decisions", "08-Logs", "09-Contacts", "90-Templates", "99-System",
    ])
    by_rel = {d.relpath: d for d in docs if d.has_frontmatter}
    return LinkIndex(by_rel)


def test_valid_advisor_no_errors(tmp_path):
    repo = build_repo(tmp_path)
    doc = _load(VALID_ADVISOR)
    idx = _index_from(repo)
    findings = check_advisor(doc, idx, profile_version=2)
    errors = [f for f in findings if f.severity.value == "ERROR"]
    assert errors == []


def test_valid_scored_advisor_no_errors(tmp_path):
    from .conftest import VALID_SCORED_ADVISOR
    repo = build_repo(tmp_path)
    doc = _load(VALID_SCORED_ADVISOR)
    idx = _index_from(repo)
    findings = check_advisor(doc, idx, profile_version=2)
    errors = [f for f in findings if f.severity.value == "ERROR"]
    assert errors == []


def test_unscored_advisor_allows_blank_confidence(tmp_path):
    repo = build_repo(tmp_path)
    doc = _load(VALID_ADVISOR)
    idx = _index_from(repo)
    findings = check_advisor(doc, idx, profile_version=2)
    # no score_total -> no SCORE004
    assert not any(f.rule_id == "SCORE004" for f in findings)


def test_illegal_status():
    doc = _load(VALID_ADVISOR.replace("status: 待初筛", "status: 已录取"))
    findings = check_advisor(doc, LinkIndex({}), profile_version=2)
    assert any(f.rule_id == "ADV002" for f in findings)


def test_illegal_priority():
    doc = _load(VALID_ADVISOR.replace("priority: P2", "priority: P9"))
    findings = check_advisor(doc, LinkIndex({}), profile_version=2)
    assert any(f.rule_id == "ADV003" for f in findings)


def test_unquoted_doctoral_supervisor_boolean(tmp_path):
    repo = build_repo(tmp_path)
    text = VALID_ADVISOR.replace('doctoral_supervisor: "yes"', "doctoral_supervisor: yes")
    doc = _load(text)
    idx = _index_from(repo)
    findings = check_advisor(doc, idx, profile_version=2)
    assert any(f.rule_id == "ADV005" for f in findings)
    assert any(f.rule_id == "ADV007" for f in findings)


def test_illegal_blocker_enum(tmp_path):
    repo = build_repo(tmp_path)
    text = VALID_ADVISOR.replace(
        "hard_blocker_status:",
        'hard_blocker_status: NOT_APPLICABLE',
    )
    doc = _load(text)
    idx = _index_from(repo)
    findings = check_advisor(doc, idx, profile_version=2)
    assert any(f.rule_id == "ADV009" for f in findings)


def test_score_zero_is_error(tmp_path):
    repo = build_repo(tmp_path)
    text = VALID_ADVISOR.replace(
        "score_research_fit:",
        "score_research_fit: 0",
    )
    doc = _load(text)
    idx = _index_from(repo)
    findings = check_advisor(doc, idx, profile_version=2)
    assert any(f.rule_id == "SCORE001" for f in findings)


def test_score_six_is_error(tmp_path):
    repo = build_repo(tmp_path)
    text = VALID_ADVISOR.replace(
        "score_research_fit:",
        "score_research_fit: 6",
    )
    doc = _load(text)
    idx = _index_from(repo)
    findings = check_advisor(doc, idx, profile_version=2)
    assert any(f.rule_id == "SCORE001" for f in findings)


def test_score_total_mismatch(tmp_path):
    from .conftest import VALID_SCORED_ADVISOR
    repo = build_repo(tmp_path)
    text = VALID_SCORED_ADVISOR.replace("score_total: 54", "score_total: 50")
    doc = _load(text)
    idx = _index_from(repo)
    findings = check_advisor(doc, idx, profile_version=2)
    assert any(f.rule_id == "SCORE003" for f in findings)


def test_score_total_without_confidence(tmp_path):
    from .conftest import VALID_SCORED_ADVISOR
    repo = build_repo(tmp_path)
    text = VALID_SCORED_ADVISOR.replace("score_confidence: medium", "score_confidence:")
    doc = _load(text)
    idx = _index_from(repo)
    findings = check_advisor(doc, idx, profile_version=2)
    assert any(f.rule_id == "SCORE004" for f in findings)


def test_risk_present_requires_evidence(tmp_path):
    repo = build_repo(tmp_path)
    write_file(repo, "05-Evidence/2026-08-23_测试大学_测试导师_学院官网.md", VALID_EVIDENCE)
    text = VALID_ADVISOR.replace(
        "hard_blocker_status:",
        "hard_blocker_status: PRESENT",
    )
    # keep risk_evidence empty
    doc = _load(text)
    idx = _index_from(repo)
    findings = check_advisor(doc, idx, profile_version=2)
    assert any(f.rule_id == "ADV012" for f in findings)


def test_risk_present_with_valid_evidence_passes(tmp_path):
    repo = build_repo(tmp_path)
    write_file(repo, "05-Evidence/2026-08-23_测试大学_测试导师_学院官网.md", VALID_EVIDENCE)
    text = VALID_ADVISOR.replace(
        "hard_blocker_status:",
        "hard_blocker_status: PRESENT",
    ).replace(
        "risk_evidence: []",
        'risk_evidence:\n  - "[[2026-08-23_测试大学_测试导师_学院官网]]"',
    )
    doc = _load(text)
    idx = _index_from(repo)
    findings = check_advisor(doc, idx, profile_version=2)
    assert not any(f.rule_id == "ADV012" for f in findings)


def test_risk_present_with_only_cd_evidence_is_error(tmp_path):
    repo = build_repo(tmp_path)
    ev = VALID_EVIDENCE.replace("reliability: A-", "reliability: C")
    write_file(repo, "05-Evidence/2026-08-23_测试大学_测试导师_学院官网.md", ev)
    text = VALID_ADVISOR.replace(
        "hard_blocker_status:",
        "hard_blocker_status: PRESENT",
    ).replace(
        "risk_evidence: []",
        'risk_evidence:\n  - "[[2026-08-23_测试大学_测试导师_学院官网]]"',
    )
    doc = _load(text)
    idx = _index_from(repo)
    findings = check_advisor(doc, idx, profile_version=2)
    assert any(f.rule_id == "ADV013" for f in findings)


def test_px_excluded_consistency(tmp_path):
    repo = build_repo(tmp_path)
    # status=排除 but priority=P2 -> error
    text = VALID_ADVISOR.replace("status: 待初筛", "status: 排除")
    doc = _load(text)
    idx = _index_from(repo)
    findings = check_advisor(doc, idx, profile_version=2)
    assert any(f.rule_id == "ADV014" for f in findings)
    # priority=PX but status not 排除 -> error
    text2 = VALID_ADVISOR.replace("priority: P2", "priority: PX")
    doc2 = _load(text2)
    findings2 = check_advisor(doc2, idx, profile_version=2)
    assert any(f.rule_id == "ADV015" for f in findings2)


def test_legacy_missing_v11_is_warning_not_error(tmp_path):
    repo = build_repo(tmp_path)
    from .conftest import VALID_SCORED_ADVISOR
    text = VALID_SCORED_ADVISOR.replace("score_profile_version: 2", "score_profile_version:")\
                               .replace("score_as_of: 2026-08-22", "score_as_of:")
    doc = _load(text)
    idx = _index_from(repo)
    findings = check_advisor(doc, idx, profile_version=2)
    assert any(f.rule_id == "ADV_V11_PROFILE_BINDING" for f in findings
               if f.severity.value == "WARNING")
    assert not any(f.rule_id == "ADV_STAGED_SCORE" for f in findings)


def test_profile_mismatch_is_warning(tmp_path):
    from .conftest import VALID_SCORED_ADVISOR
    repo = build_repo(tmp_path)
    doc = _load(VALID_SCORED_ADVISOR)
    idx = _index_from(repo)
    findings = check_advisor(doc, idx, profile_version=3)
    assert any(f.rule_id == "ADV_V11_PROFILE_STALE" for f in findings
               if f.severity.value == "WARNING")


def test_unknown_research_topic(tmp_path):
    repo = build_repo(tmp_path)
    text = VALID_ADVISOR.replace("- gpu", "- quantum-computing")
    doc = _load(text)
    idx = _index_from(repo)
    findings = check_advisor(doc, idx, profile_version=2)
    assert any(f.rule_id == "ADV011" for f in findings)
