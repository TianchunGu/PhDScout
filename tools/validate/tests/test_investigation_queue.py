"""DM-1 — Investigation Queue V1 regression tests.

Semantics under test (frozen DM-1 rules):

- P0 / P1 investigation-incomplete advisors appear in the MANDATORY backlog.
- P2 investigation-incomplete advisors never become mandatory (SELECTIVE pool
  only; NO_AUTOMATIC_P2_PROMOTION when the mandatory backlog is empty).
- PX and status==排除 advisors are excluded from the active queue.
- reason codes: NEXT_ACTION_DUE / LAST_CHECK_STALE / PROFILE_VERSION_STALE /
  HARD_BLOCKER_UNRESOLVED / VETO_RISK_UNRESOLVED are mechanically derived.
- blank score dimensions stay UNKNOWN (never 0 / 3) and never drive a reason.
- deterministic ordering + same repo + same as-of => byte-identical output.
- read-only: running the CLI never mutates the repository.
"""

from __future__ import annotations

import datetime
import importlib.util
import os
import subprocess
from pathlib import Path

from phdscout_validate.decision_support import (
    build_queue,
    load_context,
)
from tests.conftest import build_repo, git_init, write_file

AS_OF = datetime.date(2026, 9, 3)

_VALIDATE_ROOT = Path(__file__).resolve().parent.parent


def _load_queue_module():
    path = _VALIDATE_ROOT / "investigation_queue.py"
    spec = importlib.util.spec_from_file_location("investigation_queue_cli", path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _queue(root, as_of=AS_OF):
    return build_queue(load_context(root), as_of)


def _names(rows):
    return [r["advisor"] for r in rows]


# ---------------------------------------------------------------------------
# fixtures
# ---------------------------------------------------------------------------


def _p0_incomplete() -> str:
    return """---
type: advisor
name: "P0导师"
school: "测试大学"
college: "计算机学院"
doctoral_supervisor: "yes"
status: 初筛通过
priority: P0
investigation_status: PARTIAL
last_checked: 2026-08-20
next_action: "继续核验"
next_action_date: 2026-08-25
score_research_fit:
score_admission_feasibility:
score_research_strength:
score_platform_resources:
score_mentoring:
score_graduation_safety:
score_funding:
score_location:
score_career:
score_total:
score_confidence:
score_profile_version:
score_as_of:
hard_blocker_status: UNRESOLVED
veto_risk_status: UNRESOLVED
risk_evidence: []
tags: [phdscout/advisor]
---

# P0导师
"""


def _p1_incomplete() -> str:
    return """---
type: advisor
name: "P1未完成"
school: "测试大学"
college: "计算机学院"
doctoral_supervisor: "yes"
status: 初筛通过
priority: P1
investigation_status: PARTIAL
last_checked: 2026-07-01
next_action: "核验目录"
next_action_date: 2026-08-01
score_research_fit: 3
score_admission_feasibility: 3
score_research_strength: 3
score_platform_resources:
score_mentoring:
score_graduation_safety: 3
score_funding: 3
score_location: 3
score_career: 3
score_total: 30
score_confidence: low
score_profile_version: 2
score_as_of: 2026-08-22
hard_blocker_status: UNRESOLVED
veto_risk_status: CLEAR
risk_evidence: []
tags: [phdscout/advisor]
---

# P1未完成
"""


def _p2_incomplete() -> str:
    return """---
type: advisor
name: "P2未完成"
school: "测试大学"
college: "计算机学院"
doctoral_supervisor: "yes"
status: 待初筛
priority: P2
last_checked: 2026-08-01
score_research_fit:
score_admission_feasibility:
score_research_strength:
score_platform_resources:
score_mentoring:
score_graduation_safety:
score_funding:
score_location:
score_career:
score_total:
score_confidence:
score_profile_version:
score_as_of:
hard_blocker_status:
veto_risk_status:
risk_evidence: []
tags: [phdscout/advisor]
---

# P2未完成
"""


def _px_incomplete() -> str:
    return """---
type: advisor
name: "PX导师"
school: "测试大学"
college: "计算机学院"
doctoral_supervisor: "yes"
status: 待初筛
priority: PX
last_checked: 2026-08-01
tags: [phdscout/advisor]
---

# PX导师
"""


def _excluded_p1() -> str:
    return """---
type: advisor
name: "排除P1"
school: "测试大学"
college: "计算机学院"
doctoral_supervisor: "yes"
status: 排除
priority: P1
investigation_status: PARTIAL
last_checked: 2026-08-01
tags: [phdscout/advisor]
---

# 排除P1
"""


def _p1_complete_due() -> str:
    return """---
type: advisor
name: "P1到期"
school: "测试大学"
college: "计算机学院"
doctoral_supervisor: "yes"
status: 初筛通过
priority: P1
investigation_status: COMPLETE
last_checked: 2026-08-23
next_action: "2027 目录复核"
next_action_date: 2026-08-30
score_research_fit: 4
score_admission_feasibility: 3
score_research_strength: 4
score_platform_resources: 3
score_mentoring: 3
score_graduation_safety: 3
score_funding: 3
score_location: 3
score_career: 3
score_total: 56
score_confidence: medium
score_profile_version: 2
score_as_of: 2026-08-23
hard_blocker_status:
veto_risk_status:
risk_evidence: []
tags: [phdscout/advisor]
---

# P1到期
"""


def _p1_complete_stale() -> str:
    return """---
type: advisor
name: "P1旧核"
school: "测试大学"
college: "计算机学院"
doctoral_supervisor: "yes"
status: 初筛通过
priority: P1
investigation_status: COMPLETE
last_checked: 2026-07-15
next_action: "暂缓"
next_action_date: 2026-12-31
score_research_fit: 3
score_admission_feasibility: 3
score_research_strength: 3
score_platform_resources: 3
score_mentoring: 3
score_graduation_safety: 3
score_funding: 3
score_location: 3
score_career: 3
score_total: 48
score_confidence: medium
score_profile_version: 1
score_as_of: 2026-07-15
hard_blocker_status:
veto_risk_status: UNRESOLVED
risk_evidence: []
tags: [phdscout/advisor]
---

# P1旧核
"""


def _queue_repo(tmp_path):
    """A repo containing every queue-membership scenario."""
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/P0导师.md", _p0_incomplete())
    write_file(root, "03-Advisors/P1未完成.md", _p1_incomplete())
    write_file(root, "03-Advisors/P2未完成.md", _p2_incomplete())
    write_file(root, "03-Advisors/PX导师.md", _px_incomplete())
    write_file(root, "03-Advisors/排除P1.md", _excluded_p1())
    write_file(root, "03-Advisors/P1到期.md", _p1_complete_due())
    write_file(root, "03-Advisors/P1旧核.md", _p1_complete_stale())
    return root


# ---------------------------------------------------------------------------
# A. mandatory backlog semantics
# ---------------------------------------------------------------------------


def test_p0_incomplete_appears_mandatory(tmp_path):
    root = _queue_repo(tmp_path)
    q = _queue(root)
    a = q["sections"]["A_MANDATORY"]
    names = _names(a["rows"])
    assert "测试大学-P0导师" in names
    row = [r for r in a["rows"] if r["advisor"] == "测试大学-P0导师"][0]
    assert row["queue_class"] == "MANDATORY"
    assert "P0_INCOMPLETE" in row["reason_codes"]
    assert "HARD_BLOCKER_UNRESOLVED" in row["reason_codes"]
    assert "VETO_RISK_UNRESOLVED" in row["reason_codes"]
    assert "NEXT_ACTION_DUE" in row["reason_codes"]
    assert row["priority"] == "P0"


def test_p1_incomplete_appears_mandatory(tmp_path):
    root = _queue_repo(tmp_path)
    q = _queue(root)
    row = [r for r in q["sections"]["A_MANDATORY"]["rows"]
           if r["advisor"] == "测试大学-P1未完成"][0]
    assert "P1_INCOMPLETE" in row["reason_codes"]
    assert "NEXT_ACTION_DUE" in row["reason_codes"]
    assert "LAST_CHECK_STALE" in row["reason_codes"]
    assert "HARD_BLOCKER_UNRESOLVED" in row["reason_codes"]
    # veto is CLEAR in the fixture -> reason must NOT fire
    assert "VETO_RISK_UNRESOLVED" not in row["reason_codes"]


def test_p2_incomplete_does_not_become_mandatory(tmp_path):
    root = _queue_repo(tmp_path)
    q = _queue(root)
    a_names = _names(q["sections"]["A_MANDATORY"]["rows"])
    b_names = _names(q["sections"]["B_REASSESSMENT"]["rows"])
    assert "测试大学-P2未完成" not in a_names
    assert "测试大学-P2未完成" not in b_names
    c = q["sections"]["C_SELECTIVE_P2"]
    c_names = _names(c["rows"])
    assert "测试大学-P2未完成" in c_names
    row = [r for r in c["rows"]
           if r["advisor"] == "测试大学-P2未完成"][0]
    assert row["queue_class"] == "SELECTIVE_P2"
    assert "SELECTIVE_P2" in row["reason_codes"]


def test_p2_remains_selective_when_mandatory_backlog_nonempty(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/P1未完成.md", _p1_incomplete())
    write_file(root, "03-Advisors/P2未完成.md", _p2_incomplete())
    q = _queue(root)
    assert q["sections"]["A_MANDATORY"]["count"] == 1
    assert _names(q["sections"]["A_MANDATORY"]["rows"]) == [
        "测试大学-P1未完成"]
    assert _names(q["sections"]["B_REASSESSMENT"]["rows"]) == []
    c_names = _names(q["sections"]["C_SELECTIVE_P2"]["rows"])
    assert "测试大学-P2未完成" in c_names
    assert q["no_automatic_p2_promotion"] is True
    text = _load_queue_module()._render_text(q)
    assert "DISPLAY ORDER ONLY" in text
    assert "NO AUTOMATIC PROMOTION" in text
    assert "NOT A MANDATORY QUEUE" in text


def test_px_and_excluded_excluded_from_active_queue(tmp_path):
    root = _queue_repo(tmp_path)
    q = _queue(root)
    all_names = (_names(q["sections"]["A_MANDATORY"]["rows"])
                 + _names(q["sections"]["B_REASSESSMENT"]["rows"])
                 + _names(q["sections"]["C_SELECTIVE_P2"]["rows"]))
    assert "测试大学-PX导师" not in all_names
    assert "测试大学-排除P1" not in all_names


def test_material_reassessment_trigger_watch(tmp_path):
    root = _queue_repo(tmp_path)
    q = _queue(root)
    b = q["sections"]["B_REASSESSMENT"]
    names = _names(b["rows"])
    assert "测试大学-P1到期" in names
    row = [r for r in b["rows"] if r["advisor"] == "测试大学-P1到期"][0]
    assert "NEXT_ACTION_DUE" in row["reason_codes"]
    # COMPLETE, no risk, current profile: no membership-class codes
    assert "HARD_BLOCKER_UNRESOLVED" not in row["reason_codes"]


def test_last_checked_stale_reason(tmp_path):
    root = _queue_repo(tmp_path)
    q = _queue(root)
    b = q["sections"]["B_REASSESSMENT"]
    row = [r for r in b["rows"] if r["advisor"] == "测试大学-P1旧核"][0]
    assert "LAST_CHECK_STALE" in row["reason_codes"]
    assert "PROFILE_VERSION_STALE" in row["reason_codes"]
    assert "VETO_RISK_UNRESOLVED" in row["reason_codes"]


def test_profile_version_stale_reason(tmp_path):
    root = _queue_repo(tmp_path)
    q = _queue(root)
    row = [r for r in q["sections"]["B_REASSESSMENT"]["rows"]
           if r["advisor"] == "测试大学-P1旧核"][0]
    assert "PROFILE_VERSION_STALE" in row["reason_codes"]


def test_no_backlog_prints_no_auto_p2_promotion(tmp_path):
    """A repo with only COMPLETE P0/P1 and P2 incomplete must print the
    NO MANDATORY / P2-SELECTIVE terminal note, never auto-promote P2."""
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/P1到期.md", _p1_complete_due())
    write_file(root, "03-Advisors/P2未完成.md", _p2_incomplete())
    mod = _load_queue_module()
    queue = mod.build_queue(load_context(root), AS_OF) if hasattr(
        mod, "build_queue") else _queue(root)
    assert queue["sections"]["A_MANDATORY"]["count"] == 0
    assert queue["no_automatic_p2_promotion"] is True
    text = mod._render_text(queue)
    assert "NO MANDATORY P0/P1 DEEP-DIVE BACKLOG" in text
    assert "P2 remains SELECTIVE" in text
    assert "NO AUTOMATIC PROMOTION" in text


def test_blank_score_dimension_stays_unknown(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/P1未完成.md", _p1_incomplete())
    q = _queue(root)
    a = q["sections"]["A_MANDATORY"]
    row = [r for r in a["rows"]
           if r["advisor"] == "测试大学-P1未完成"][0]
    # the advisor is scored (30) with two blank important dimensions
    assert "IMPORTANT_SCORE_DIMENSION_UNKNOWN" in row["reason_codes"]
    # a blank dimension must never be materialized as 0/3 anywhere
    assert "0/3" not in row["reason_summary"]


def test_deterministic_ordering_mandatory_first(tmp_path):
    """P0 before P1; due next-action before not-due; older last_checked first;
    score is NOT a sort key."""
    root = _queue_repo(tmp_path)
    q = _queue(root)
    rows = q["sections"]["A_MANDATORY"]["rows"]
    assert rows[0]["priority"] == "P0"
    assert rows[1]["priority"] == "P1"


def test_selective_p2_orders_score_desc_within_confidence(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/低分.md",
               _p2_order_advisor("低分", score=50))
    write_file(root, "03-Advisors/高分.md",
               _p2_order_advisor("高分", score=60))
    names = _names(_queue(root)["sections"]["C_SELECTIVE_P2"]["rows"])
    target_names = [name for name in names
                    if name in {"测试大学-高分", "测试大学-低分"}]
    assert target_names == ["测试大学-高分", "测试大学-低分"]


def test_selective_p2_orders_last_checked_desc_within_score(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/旧核.md", _p2_order_advisor(
        "旧核", score=50, last_checked="2026-08-20"))
    write_file(root, "03-Advisors/新核.md", _p2_order_advisor(
        "新核", score=50, last_checked="2026-09-02"))
    names = _names(_queue(root)["sections"]["C_SELECTIVE_P2"]["rows"])
    target_names = [name for name in names
                    if name in {"测试大学-新核", "测试大学-旧核"}]
    assert target_names == ["测试大学-新核", "测试大学-旧核"]


def test_selective_p2_blank_last_checked_sorts_after_valid_date(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/空日期.md", _p2_order_advisor(
        "空日期", score=50, last_checked=""))
    write_file(root, "03-Advisors/有日期.md", _p2_order_advisor(
        "有日期", score=50, last_checked="2026-08-20"))
    names = _names(_queue(root)["sections"]["C_SELECTIVE_P2"]["rows"])
    target_names = [name for name in names
                    if name in {"测试大学-有日期", "测试大学-空日期"}]
    assert target_names == ["测试大学-有日期", "测试大学-空日期"]


def test_selective_p2_path_is_final_ascending_tiebreak(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/A.md", _p2_order_advisor("甲", score=50))
    write_file(root, "03-Advisors/B.md", _p2_order_advisor("乙", score=50))
    rows = _queue(root)["sections"]["C_SELECTIVE_P2"]["rows"]
    target_paths = [row["advisor_path"] for row in rows
                    if row["advisor_path"] in {
                        "03-Advisors/A.md", "03-Advisors/B.md"}]
    assert target_paths == [
        "03-Advisors/A.md", "03-Advisors/B.md"]


def test_same_input_byte_identical_stdout(tmp_path, capsys):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/P1未完成.md", _p1_incomplete())
    write_file(root, "03-Advisors/P1到期.md", _p1_complete_due())
    mod = _load_queue_module()
    assert mod.main(["--repo", root, "--as-of", "2026-09-03"]) == 0
    first = capsys.readouterr().out
    assert mod.main(["--repo", root, "--as-of", "2026-09-03"]) == 0
    second = capsys.readouterr().out
    assert first == second


def test_read_only_no_repo_mutation(tmp_path):
    root = _queue_repo(tmp_path)
    git_init(root)
    mod = _load_queue_module()
    assert mod.main(["--repo", root, "--as-of", "2026-09-03"]) == 0
    out = subprocess.run(["git", "-C", root, "status", "--porcelain"],
                         capture_output=True, text=True, check=True).stdout
    assert out.strip() == ""


def test_queue_render_has_sections_and_as_of(tmp_path):
    root = _queue_repo(tmp_path)
    mod = _load_queue_module()
    queue = _queue(root)
    text = mod._render_text(queue)
    assert "PhDScout Investigation Queue" in text
    assert "as-of: 2026-09-03" in text
    for header in ["A. MANDATORY HIGH-PRIORITY BACKLOG",
                   "B. MATERIAL REASSESSMENT / TRIGGER WATCH",
                   "C. SELECTIVE P2 POOL",
                   "D. COVERAGE / DISCOVERY RESIDUALS"]:
        assert header in text
    assert "READ ONLY" in text


def _p2_order_advisor(name: str, *, score: int,
                      last_checked: str = "2026-09-01") -> str:
    return f"""---
type: advisor
name: "{name}"
school: "测试大学"
college: "计算机学院"
doctoral_supervisor: "yes"
status: 待初筛
priority: P2
investigation_status: PARTIAL
last_checked: {last_checked}
score_research_fit: 4
score_admission_feasibility: 3
score_research_strength: 3
score_platform_resources: 3
score_mentoring: 3
score_graduation_safety: 3
score_funding: 3
score_location: 3
score_career: 3
score_total: {score}
score_confidence: medium
score_profile_version: 2
score_as_of: 2026-09-01
hard_blocker_status:
veto_risk_status:
risk_evidence: []
tags: [phdscout/advisor]
---

# {name}
"""
