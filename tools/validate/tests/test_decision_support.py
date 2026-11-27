"""DM-1 — shared decision-support helper unit tests.

Covers the mechanical helpers in phdscout_validate/decision_support.py that both
read-only CLIs share: date handling, profile binding, score dimension states,
typed/legacy Deep Dive classification, Verification aggregation, typed-ledger
presence and coverage residuals. All assertions are deterministic; none of
these tests modify the fixture repositories.
"""

from __future__ import annotations

import datetime

from phdscout_validate.decision_support import (
    IMPORTANT_DIMENSIONS,
    PROFILE_BINDING_CURRENT,
    PROFILE_BINDING_STALE,
    PROFILE_BINDING_UNRECORDED,
    build_quality_report,
    coverage_residuals,
    deep_dive_info,
    ledger_presence,
    latest_typed_log,
    load_context,
    parse_iso,
    profile_binding,
    score_dimension_states,
    verification_aggregate,
)
from tests.conftest import build_repo, write_file

AS_OF = datetime.date(2026, 9, 3)


def _load(root):
    return load_context(root)


def _advisor_by_name(ctx, name):
    for doc in ctx.advisors:
        if str(doc.data.get("name")) == name:
            return doc
    raise AssertionError(f"advisor {name} not found")


def test_parse_iso_roundtrip():
    assert parse_iso("2026-09-03") == datetime.date(2026, 9, 3)
    assert parse_iso(datetime.date(2026, 9, 3)) == datetime.date(2026, 9, 3)
    assert parse_iso("2026/09/03") is None
    assert parse_iso("") is None
    assert parse_iso("2026-13-99") is None
    assert parse_iso(None) is None


def test_profile_binding_current(repo_root):
    ctx = _load(repo_root)
    advisor = _advisor_by_name(ctx, "已评分导师")
    binding = profile_binding(advisor, ctx)
    assert binding["state"] == PROFILE_BINDING_CURRENT
    assert binding["current_profile_version"] == "2"
    assert binding["score_profile_version"] == "2"


def test_profile_binding_stale(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/旧分导师.md", _stale_advisor())
    ctx = _load(root)
    advisor = _advisor_by_name(ctx, "旧分导师")
    assert profile_binding(advisor, ctx)["state"] == PROFILE_BINDING_STALE


def test_profile_binding_unrecorded(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/未记录导师.md", _unrecorded_advisor())
    ctx = _load(root)
    advisor = _advisor_by_name(ctx, "未记录导师")
    assert profile_binding(advisor, ctx)["state"] == PROFILE_BINDING_UNRECORDED


def test_score_dimensions_blank_is_unknown_not_zero(repo_root):
    ctx = _load(repo_root)
    advisor = _advisor_by_name(ctx, "已评分导师")
    rows = score_dimension_states(advisor)
    by = {r["label"]: r for r in rows}
    assert by["mentoring"]["state"] == "UNKNOWN"
    assert by["mentoring"]["value"] is None
    assert by["research_fit"]["state"] == "KNOWN"
    assert by["research_fit"]["value"] == 4
    # blank must never be coerced to 0 or 3 anywhere in the derived output.
    report = build_quality_report(ctx, advisor, AS_OF)
    assert "mentoring" in report["score_coverage"]["unknown_dimensions"]


def test_typed_deep_dive_terminal_detection(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/P1导师.md", _p1_complete_advisor())
    write_file(root, "08-Logs/2026-09-01_测试大学_P1导师_Deep_Dive.md",
               _typed_log(terminal=True))
    ctx = _load(root)
    advisor = _advisor_by_name(ctx, "P1导师")
    info = deep_dive_info(ctx, advisor.relpath)
    assert info.mode == "TYPED"
    assert info.terminal is True
    assert info.nonterminal_axes == []


def test_typed_deep_dive_nonterminal_detection(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/P1导师.md", _p1_complete_advisor())
    write_file(root, "08-Logs/2026-09-01_测试大学_P1导师_Deep_Dive.md",
               _typed_log(terminal=False))
    ctx = _load(root)
    advisor = _advisor_by_name(ctx, "P1导师")
    info = deep_dive_info(ctx, advisor.relpath)
    assert info.mode == "TYPED"
    assert info.terminal is False
    assert "mentoring" in info.nonterminal_axes


def test_latest_typed_log_prefers_newer_assessed_at(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/P1导师.md", _p1_complete_advisor())
    write_file(root, "08-Logs/Z_old.md",
               _typed_log(terminal=False, assessed_at="2026-09-01"))
    write_file(root, "08-Logs/A_new.md",
               _typed_log(terminal=True, assessed_at="2026-09-02"))
    ctx = _load(root)
    advisor = _advisor_by_name(ctx, "P1导师")
    latest = latest_typed_log(ctx, advisor.relpath)
    assert latest is not None
    assert latest.relpath == "08-Logs/A_new.md"
    assert deep_dive_info(ctx, advisor.relpath).latest_path == latest.relpath


def test_latest_typed_log_same_day_uses_relpath_ascending(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/P1导师.md", _p1_complete_advisor())
    write_file(root, "08-Logs/Z.md",
               _typed_log(terminal=False, assessed_at="2026-09-02"))
    write_file(root, "08-Logs/A.md",
               _typed_log(terminal=True, assessed_at="2026-09-02"))
    ctx = _load(root)
    advisor = _advisor_by_name(ctx, "P1导师")
    latest = latest_typed_log(ctx, advisor.relpath)
    info = deep_dive_info(ctx, advisor.relpath)
    assert latest is not None
    assert latest.relpath == "08-Logs/A.md"
    assert info.latest_path == "08-Logs/A.md"
    assert info.terminal is True


def test_legacy_deep_dive_detection(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/P1导师.md", _p1_complete_advisor())
    write_file(root, "05-Evidence/2026-08-20_测试大学_P1导师_深度调查.md",
               _legacy_evidence())
    ctx = _load(root)
    advisor = _advisor_by_name(ctx, "P1导师")
    info = deep_dive_info(ctx, advisor.relpath)
    assert info.mode == "LEGACY"
    assert info.latest_path is None


def test_no_deep_dive_detection(repo_root):
    ctx = _load(repo_root)
    advisor = _advisor_by_name(ctx, "测试导师")
    info = deep_dive_info(ctx, advisor.relpath)
    assert info.mode == "NONE"


def test_verification_aggregate_counts(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/P1导师.md", _p1_complete_advisor())
    write_file(root, "08-Logs/2026-09-01_测试大学_P1导师_Deep_Dive.md",
               _typed_log_with_verification())
    ctx = _load(root)
    advisor = _advisor_by_name(ctx, "P1导师")
    agg = verification_aggregate(ctx, advisor.relpath)
    assert agg["present"] is True
    assert agg["claim_count"] == 4
    assert agg["counts"] == {
        "CONFIRMED": 2, "CORRECTED": 0, "CONFLICT": 1, "UNRESOLVED": 1,
    }
    assert len(agg["unresolved"]) == 1
    assert agg["unresolved"][0]["claim_id"] == "c4"
    assert len(agg["conflicts"]) == 1
    assert agg["conflicts"][0]["claim_id"] == "c3"


def test_verification_aggregate_retains_same_claim_id_across_logs(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/P1导师.md", _p1_complete_advisor())
    write_file(root, "08-Logs/old.md", _single_claim_log(
        assessed_at="2026-09-01", claim_id="v1-c1",
        question="2027 是否列名？", status="CONFIRMED"))
    write_file(root, "08-Logs/new.md", _single_claim_log(
        assessed_at="2026-09-02", claim_id="v1-c1",
        question="当前 funding 是否 active？", status="UNRESOLVED"))
    ctx = _load(root)
    advisor = _advisor_by_name(ctx, "P1导师")
    agg = verification_aggregate(ctx, advisor.relpath)
    assert agg["claim_count"] == 2
    assert agg["counts"]["CONFIRMED"] == 1
    assert agg["counts"]["UNRESOLVED"] == 1
    assert agg["unresolved"] == [{
        "claim_id": "v1-c1",
        "log_path": "08-Logs/new.md",
        "claim_class": "funding",
        "claim_question": "当前 funding 是否 active？",
    }]


def test_verification_aggregate_same_id_same_question_is_still_two_occurrences(
        tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/P1导师.md", _p1_complete_advisor())
    for path, assessed_at in (("08-Logs/A.md", "2026-09-01"),
                              ("08-Logs/B.md", "2026-09-02")):
        write_file(root, path, _single_claim_log(
            assessed_at=assessed_at, claim_id="v1-c1",
            question="相同问题？", status="UNRESOLVED"))
    ctx = _load(root)
    advisor = _advisor_by_name(ctx, "P1导师")
    agg = verification_aggregate(ctx, advisor.relpath)
    assert agg["claim_count"] == 2
    assert agg["counts"]["UNRESOLVED"] == 2
    assert {row["log_path"] for row in agg["unresolved"]} == {
        "08-Logs/A.md", "08-Logs/B.md",
    }


def test_no_verification_is_not_present(repo_root):
    ctx = _load(repo_root)
    advisor = _advisor_by_name(ctx, "测试导师")
    agg = verification_aggregate(ctx, advisor.relpath)
    assert agg["present"] is False
    assert agg["claim_count"] == 0


def test_ledger_presence_present_and_absent(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/P1导师.md", _p1_complete_advisor())
    write_file(root, "05-Evidence/2026-09-01_测试大学_P1导师_ledger.md",
               _typed_evidence_with_ledgers())
    ctx = _load(root)
    advisor = _advisor_by_name(ctx, "P1导师")
    led = ledger_presence(ctx, advisor.relpath)
    assert led["dimensions"]["publication"]["state"] == "PRESENT"
    assert led["dimensions"]["admission"]["state"] == "ABSENT"
    assert led["dimensions"]["project"]["state"] == "ABSENT"


def test_ledger_presence_legacy_only(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/P1导师.md", _p1_complete_advisor())
    write_file(root, "05-Evidence/2026-08-20_测试大学_P1导师_深度调查.md",
               _legacy_evidence())
    ctx = _load(root)
    advisor = _advisor_by_name(ctx, "P1导师")
    led = ledger_presence(ctx, advisor.relpath)
    assert led["dimensions"]["publication"]["state"] == "LEGACY_ONLY"
    assert led["total_linked_evidence"] == 1


def test_ledger_presence_mixed_migration_is_per_dimension(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/P1导师.md", _p1_complete_advisor())
    write_file(root, "05-Evidence/typed-publication.md",
               _typed_evidence_with_ledgers())
    write_file(root, "05-Evidence/legacy-mentoring.md",
               _legacy_evidence_with_mentoring())
    ctx = _load(root)
    advisor = _advisor_by_name(ctx, "P1导师")
    led = ledger_presence(ctx, advisor.relpath)
    publication = led["dimensions"]["publication"]
    mentoring = led["dimensions"]["mentoring"]
    platform = led["dimensions"]["platform"]
    assert publication["state"] == "PRESENT"
    assert publication["typed_carrier_count"] == 1
    assert mentoring["state"] == "LEGACY_ONLY"
    assert mentoring["legacy_carrier_count"] == 1
    assert platform["state"] == "ABSENT"


def test_ledger_presence_not_derivable(repo_root):
    ctx = _load(repo_root)
    advisor = _advisor_by_name(ctx, "已评分导师")
    led = ledger_presence(ctx, advisor.relpath)
    assert led["dimensions"]["publication"]["state"] == \
        "NOT_DETERMINISTICALLY_DERIVABLE"
    assert led["total_linked_evidence"] == 0


def test_important_dimensions_definition():
    # research_fit(20) admission(20) research_strength(15) platform(10)
    # mentoring(10) graduation_safety(10) are important; the 5-weight dims not.
    assert len(IMPORTANT_DIMENSIONS) == 6
    labels = {d.replace("score_", "") for d in IMPORTANT_DIMENSIONS}
    assert labels == {"research_fit", "admission_feasibility",
                      "research_strength", "platform_resources", "mentoring",
                      "graduation_safety"}


def test_coverage_residuals_declared_set_complete(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "02-Schools/测试省初筛.md",
               _scan(coverage_states=[("甲大学", "COVERED")],
                     residuals=[]))
    ctx = _load(root)
    residuals = coverage_residuals(ctx)
    assert len(residuals) == 1
    scan = residuals[0]
    assert scan["unit_residuals"] == []
    assert scan["explicit_residuals"] == []


def test_coverage_residuals_states_surface(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "02-Schools/测试省初筛.md",
               _scan(coverage_states=[
                   ("甲大学", "COVERED"),
                   ("乙大学", "PARTIAL"),
                   ("丙大学", "BLOCKED"),
                   ("丁大学", "STALE"),
                   ("戊大学", "NOT_STARTED"),
                   ("己大学", "OUT_OF_SCOPE"),
               ], residuals=[("庚大学", "2027 路由未发布", "2026-11 复核")]))
    ctx = _load(root)
    residuals = coverage_residuals(ctx)
    states = {u["unit_name"]: u["state"]
              for u in residuals[0]["unit_residuals"]}
    assert states == {"乙大学": "PARTIAL", "丙大学": "BLOCKED",
                      "丁大学": "STALE", "戊大学": "NOT_STARTED"}
    assert len(residuals[0]["explicit_residuals"]) == 1
    assert residuals[0]["explicit_residuals"][0]["unit_name"] == "庚大学"


def test_no_scans_no_residuals(repo_root):
    ctx = _load(repo_root)
    assert coverage_residuals(ctx) == []


# ---------------------------------------------------------------------------
# fixture builders
# ---------------------------------------------------------------------------


def _stale_advisor() -> str:
    return """---
type: advisor
name: "旧分导师"
school: "测试大学"
college: "计算机学院"
doctoral_supervisor: "yes"
status: 初筛通过
priority: P1
investigation_status: COMPLETE
last_checked: 2026-08-23
score_research_fit: 4
score_admission_feasibility: 3
score_research_strength: 3
score_platform_resources: 3
score_mentoring: 3
score_graduation_safety: 3
score_funding: 3
score_location: 3
score_career: 3
score_total: 55
score_confidence: medium
score_profile_version: 1
score_as_of: 2026-08-22
hard_blocker_status:
veto_risk_status:
risk_evidence: []
tags: [phdscout/advisor]
---

# 旧分导师
"""


def _unrecorded_advisor() -> str:
    return """---
type: advisor
name: "未记录导师"
school: "测试大学"
college: "计算机学院"
doctoral_supervisor: "yes"
status: 初筛通过
priority: P2
investigation_status: COMPLETE
last_checked: 2026-08-23
score_research_fit: 3
score_admission_feasibility: 3
score_research_strength: 3
score_platform_resources: 3
score_mentoring: 3
score_graduation_safety: 3
score_funding: 3
score_location: 3
score_career: 3
score_total: 51
score_confidence: medium
score_profile_version:
score_as_of:
hard_blocker_status:
veto_risk_status:
risk_evidence: []
tags: [phdscout/advisor]
---

# 未记录导师
"""


def _p1_complete_advisor() -> str:
    return """---
type: advisor
name: "P1导师"
school: "测试大学"
college: "计算机学院"
doctoral_supervisor: "yes"
status: 准备联系
priority: P1
investigation_status: COMPLETE
last_checked: 2026-09-01
next_action: "测试"
next_action_date: 2026-11-30
score_research_fit: 4
score_admission_feasibility: 3
score_research_strength: 4
score_platform_resources: 3
score_mentoring: 3
score_graduation_safety: 3
score_funding: 3
score_location: 4
score_career: 3
score_total: 58
score_confidence: medium
score_profile_version: 2
score_as_of: 2026-09-01
hard_blocker_status: UNRESOLVED
veto_risk_status: UNRESOLVED
risk_evidence: []
tags: [phdscout/advisor]
---

# P1导师
"""


def _typed_log(*, terminal: bool, assessed_at: str = "2026-09-01") -> str:
    mentoring_state = "SUPPORTED" if terminal else "PARTIAL"
    return f"""---
type: deep-dive-log
advisor: "[[P1导师]]"
baseline_head: "0123456789abcdef0123456789abcdef01234567"
assessed_at: {assessed_at}
deep_dive_contract_version: 1
canonical_state: false
target_application_cycle: "2027"
profile_version: 2
axes:
  identity:
    state: SUPPORTED
    checked_at: 2026-09-01
  admission_applicability:
    state: SUPPORTED
    checked_at: 2026-09-01
  current_research_identity:
    state: SUPPORTED
    checked_at: 2026-09-01
  formal_area_mapping:
    state: SUPPORTED
    checked_at: 2026-09-01
  funding_projects:
    state: SUPPORTED
    checked_at: 2026-09-01
  platform_access:
    state: SUPPORTED
    checked_at: 2026-09-01
  mentoring:
    state: {mentoring_state}
    checked_at: 2026-09-01
  graduation_rules:
    state: SUPPORTED
    checked_at: 2026-09-01
  fit_and_score:
    state: SUPPORTED
    checked_at: 2026-09-01
  strategy:
    state: SUPPORTED
    checked_at: 2026-09-01
---

# P1导师 Deep Dive
"""


def _single_claim_log(*, assessed_at: str, claim_id: str, question: str,
                      status: str) -> str:
    return f"""---
type: deep-dive-log
advisor: "[[P1导师]]"
assessed_at: {assessed_at}
verification_contract:
  claims:
    - claim_id: "{claim_id}"
      claim_class: funding
      claim_question: "{question}"
      reconciliation:
        status: {status}
---

# verification occurrence
"""


def _typed_log_with_verification() -> str:
    return """---
type: deep-dive-log
advisor: "[[P1导师]]"
baseline_head: "0123456789abcdef0123456789abcdef01234567"
assessed_at: 2026-09-01
deep_dive_contract_version: 1
verification_contract_version: 1
canonical_state: false
target_application_cycle: "2027"
profile_version: 2
verification_contract:
  version: 1
  scope: HIGH_IMPACT_ONLY
  claims:
    - claim_id: "c1"
      claim_class: identity
      claim_question: "身份?"
      impact: HIGH
      initial:
        value: "x"
        source_refs: ["[[E1]]"]
      independent:
        value: "x"
        source_refs: ["[[E2]]"]
        search_scope: ["官方页"]
        searched_at: 2026-09-01
      reconciliation:
        status: CONFIRMED
        value: "x"
        rationale: "一致"
        reconciled_at: 2026-09-01
    - claim_id: "c2"
      claim_class: admission
      claim_question: "招生?"
      impact: HIGH
      initial:
        value: "y"
        source_refs: ["[[E3]]"]
      independent:
        value: "y"
        source_refs: ["[[E4]]"]
        search_scope: ["官方页"]
        searched_at: 2026-09-01
      reconciliation:
        status: CONFIRMED
        value: "y"
        rationale: "一致"
        reconciled_at: 2026-09-01
    - claim_id: "c3"
      claim_class: funding
      claim_question: "经费?"
      impact: HIGH
      initial:
        value: "z"
        source_refs: ["[[E5]]"]
      independent:
        value: "z2"
        source_refs: ["[[E6]]"]
        search_scope: ["官方页"]
        searched_at: 2026-09-01
      reconciliation:
        status: CONFLICT
        value: "z"
        rationale: "冲突保留"
        reconciled_at: 2026-09-01
    - claim_id: "c4"
      claim_class: mentoring
      claim_question: "指导结构?"
      impact: HIGH
      initial:
        value: "w"
        source_refs: ["[[E7]]"]
      independent:
        value: ""
        source_refs: []
        search_scope: ["官方页", "实验室页"]
        searched_at: 2026-09-01
      reconciliation:
        status: UNRESOLVED
        value: ""
        rationale: "公开不可得"
        reconciled_at: 2026-09-01
axes:
  identity:
    state: SUPPORTED
    checked_at: 2026-09-01
  admission_applicability:
    state: SUPPORTED
    checked_at: 2026-09-01
  current_research_identity:
    state: SUPPORTED
    checked_at: 2026-09-01
  formal_area_mapping:
    state: SUPPORTED
    checked_at: 2026-09-01
  funding_projects:
    state: SUPPORTED
    checked_at: 2026-09-01
  platform_access:
    state: SUPPORTED
    checked_at: 2026-09-01
  mentoring:
    state: SUPPORTED
    checked_at: 2026-09-01
  graduation_rules:
    state: SUPPORTED
    checked_at: 2026-09-01
  fit_and_score:
    state: SUPPORTED
    checked_at: 2026-09-01
  strategy:
    state: SUPPORTED
    checked_at: 2026-09-01
---

# P1导师 Deep Dive with verification
"""


def _typed_evidence_with_ledgers() -> str:
    return """---
type: evidence
evidence_mode: SYNTHESIS
subject: "[[P1导师]]"
subject_type: advisor
source_type: "深度调查"
publisher: ""
url: ""
published_at:
retrieved_at: 2026-09-01
reliability: B
currentness: CURRENT
admission_cycle:
applies_to_programs: []
applies_to_units: []
conflicts_with: []
related_subjects: []
web_audit_status:
claim_tags: []
archived_file: ""
publication_ledger:
  source_refs: []
  rows: []
tags: [phdscout/evidence]
---

# P1导师 ledger
"""


def _legacy_evidence() -> str:
    return """---
type: evidence
subject: "[[P1导师]]"
subject_type: advisor
source_type: "深度调查"
publisher: ""
url: ""
published_at:
retrieved_at: 2026-08-20
reliability: B
currentness: CURRENT
admission_cycle:
applies_to_programs: []
applies_to_units: []
conflicts_with: []
related_subjects: []
web_audit_status:
claim_tags: []
archived_file: ""
publication_ledger:
  source_refs: []
  rows: []
tags: [phdscout/evidence]
---

# P1导师 深度调查
"""


def _legacy_evidence_with_mentoring() -> str:
    return """---
type: evidence
subject: "[[P1导师]]"
subject_type: advisor
source_type: "历史培养记录"
retrieved_at: 2026-08-20
mentoring_ledger:
  source_refs: []
  rows: []
tags: [phdscout/evidence]
---

# legacy mentoring ledger
"""


def _scan(coverage_states, residuals) -> str:
    lines = []
    for name, state in coverage_states:
        note = "排除" if state == "OUT_OF_SCOPE" else "protocol"
        lines.append(
            f"    - unit_name: {name}\n"
            f"      coverage_state: {state}\n"
            f"      note: {note}")
    units = "\n".join(lines)
    res_lines = []
    for name, gap, action in residuals:
        res_lines.append(
            f"    - unit_name: {name}\n"
            f"      gap: {gap}\n"
            f"      next_action: {action}")
    res = "\n".join(res_lines)
    return f"""---
type: regional-scan
name: "测试省初筛"
province: "测试省"
scan_date: 2026-09-03
scope: "测试"
discovery_status: COMPLETE
coverage_audit_version: 1
coverage_audit:
  assessed_at: 2026-09-03
  universe_kind: DECLARED_SET
  universe_description: "测试范围"
  search_protocol:
    - "官方博士目录"
  units:
{units}
  stop_reason: "protocol done"
  residuals:
{res}
tags: [phdscout/regional-scan]
---

# 测试省初筛
"""
