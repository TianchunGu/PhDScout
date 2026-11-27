"""DM-1 — Match Quality Report V1 regression tests.

The report evaluates the quality / completeness / currentness of the EXISTING
match judgment. Semantics under test (frozen DM-1 rules):

- it is NOT a new score: no quality-score / confidence-percent anywhere;
- profile binding CURRENT / STALE / UNRECORDED;
- 9/9 vs 8/9 score coverage; blank dimension stays UNKNOWN (never 0 / 3);
- typed vs legacy Deep Dive distinction; typed terminal vs incomplete;
- Verification CONFIRMED/CORRECTED/CONFLICT/UNRESOLVED counts surface;
  absence of a Verification Contract is NOT "verified";
- blank blocker/veto is NOT CLEAR;
- deterministic output for identical input;
- read-only: the CLI never mutates the repository.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
from pathlib import Path

from phdscout_validate.decision_support import build_quality_report, load_context
from tests.conftest import build_repo, git_init, write_file

_VALIDATE_ROOT = Path(__file__).resolve().parent.parent


def _load_report_module():
    path = _VALIDATE_ROOT / "match_quality_report.py"
    spec = importlib.util.spec_from_file_location("match_quality_report_cli",
                                                  path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _advisor_by_name(ctx, name):
    for doc in ctx.advisors:
        if str(doc.data.get("name")) == name:
            return doc
    raise AssertionError(f"advisor {name} not found")


def _report(root, name):
    ctx = load_context(root)
    return build_quality_report(ctx, _advisor_by_name(ctx, name),
                                __import__("datetime").date(2026, 9, 3))


# ---------------------------------------------------------------------------
# fixtures
# ---------------------------------------------------------------------------


def _advisor(name, *, priority="P1", status="初筛通过", investigation="COMPLETE",
             last_checked="2026-08-23", next_action_date="2026-11-30",
             profile_version="2", confidence="medium",
             blocker="", veto="", blanks=(), score_total=None):
    dims = {
        "score_research_fit": 4,
        "score_admission_feasibility": 3,
        "score_research_strength": 4,
        "score_platform_resources": 3,
        "score_mentoring": 3,
        "score_graduation_safety": 3,
        "score_funding": 3,
        "score_location": 3,
        "score_career": 3,
    }
    for b in blanks:
        dims[b] = ""
    total = score_total if score_total is not None else "56"
    lines = ["---", "type: advisor", f'name: "{name}"', 'school: "测试大学"',
             'college: "计算机学院"', 'doctoral_supervisor: "yes"',
             f"status: {status}", f"priority: {priority}",
             f"investigation_status: {investigation}",
             f"last_checked: {last_checked}", 'next_action: "测试"',
             f"next_action_date: {next_action_date}"]
    for key, value in dims.items():
        lines.append(f"{key}: {value}")
    lines += [f"score_total: {total}", f"score_confidence: {confidence}",
              f"score_profile_version: {profile_version}",
              f"score_as_of: {last_checked}",
              f"hard_blocker_status: {blocker}",
              f"veto_risk_status: {veto}", "risk_evidence: []",
              "tags: [phdscout/advisor]", "---", "", f"# {name}"]
    return "\n".join(lines) + "\n"


def _typed_log(advisor_name="张导师", *, terminal=True,
               verification_claims=None, assessed_at="2026-09-01"):
    mentoring = "SUPPORTED" if terminal else "PARTIAL"
    axes = {axis: mentoring if axis == "mentoring" else "SUPPORTED"
            for axis in [
                "identity", "admission_applicability",
                "current_research_identity", "formal_area_mapping",
                "funding_projects", "platform_access", "mentoring",
                "graduation_rules", "fit_and_score", "strategy"]}
    blocks = []
    for axis, state in axes.items():
        blocks.append(f"  {axis}:\n    state: {state}\n    checked_at: 2026-09-01")
    axes_yaml = "\n".join(blocks)
    verification = ""
    if verification_claims is not None:
        claims_yaml = "\n".join(verification_claims)
        verification = (
            "verification_contract_version: 1\n"
            "verification_contract:\n"
            "  version: 1\n"
            "  scope: HIGH_IMPACT_ONLY\n"
            "  claims:\n" + claims_yaml)
    return f"""---
type: deep-dive-log
advisor: "[[{advisor_name}]]"
baseline_head: "0123456789abcdef0123456789abcdef01234567"
assessed_at: {assessed_at}
deep_dive_contract_version: 1
canonical_state: false
target_application_cycle: "2027"
profile_version: 2
{verification}
axes:
{axes_yaml}
---

# {advisor_name} Deep Dive
"""


def _claim(cid, status):
    return (
        f'    - claim_id: "{cid}"\n'
        "      claim_class: identity\n"
        f'      claim_question: "{cid} 事实?"\n'
        "      impact: HIGH\n"
        "      initial:\n"
        '        value: "a"\n'
        '        source_refs: ["[[E1]]"]\n'
        "      independent:\n"
        '        value: "b"\n'
        '        source_refs: ["[[E2]]"]\n'
        "        search_scope: [\"官方页\"]\n"
        "        searched_at: 2026-09-01\n"
        "      reconciliation:\n"
        f"        status: {status}\n"
        '        value: "v"\n'
        '        rationale: "r"\n'
        "        reconciled_at: 2026-09-01")


def _legacy_evidence(name="张导师"):
    return f"""---
type: evidence
subject: "[[{name}]]"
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
tags: [phdscout/evidence]
---

# {name} 深度调查
"""


# ---------------------------------------------------------------------------
# profile binding
# ---------------------------------------------------------------------------


def test_profile_binding_current(repo_root):
    ctx = load_context(repo_root)
    advisor = _advisor_by_name(ctx, "已评分导师")
    report = build_quality_report(ctx, advisor, __import__("datetime").date(
        2026, 9, 3))
    assert report["profile_binding"]["state"] == "CURRENT"


def test_profile_binding_stale(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/旧分导师.md",
               _advisor("旧分导师", profile_version="1"))
    report = _report(root, "旧分导师")
    assert report["profile_binding"]["state"] == "STALE"
    assert "PROFILE_STALE" in report["quality_flags"]


def test_profile_binding_unrecorded(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/未记导师.md",
               _advisor("未记导师", profile_version=""))
    report = _report(root, "未记导师")
    assert report["profile_binding"]["state"] == "UNRECORDED"
    assert "profile binding UNRECORDED" in report["gaps"]


# ---------------------------------------------------------------------------
# score coverage
# ---------------------------------------------------------------------------


def test_score_coverage_9_of_9(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/全分导师.md", _advisor("全分导师"))
    report = _report(root, "全分导师")
    assert report["score_coverage"]["scored_dimensions"] == 9
    assert report["score_coverage"]["unknown_dimensions"] == []
    for row in report["score_coverage"]["rows"]:
        assert row["state"] == "KNOWN"


def test_score_coverage_8_of_9_blank_stays_unknown(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/缺分导师.md",
               _advisor("缺分导师", blanks=["score_funding"]))
    report = _report(root, "缺分导师")
    assert report["score_coverage"]["scored_dimensions"] == 8
    assert report["score_coverage"]["unknown_dimensions"] == ["funding"]
    funding = [r for r in report["score_coverage"]["rows"]
               if r["dimension"] == "score_funding"][0]
    assert funding["state"] == "UNKNOWN"
    assert funding["value"] is None


def test_important_unknown_flag(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/缺重要导师.md",
               _advisor("缺重要导师", blanks=["score_mentoring"]))
    report = _report(root, "缺重要导师")
    assert "IMPORTANT_UNKNOWN_SCORE_DIMENSIONS" in report["quality_flags"]


# ---------------------------------------------------------------------------
# deep dive coverage
# ---------------------------------------------------------------------------


def test_typed_deep_dive_complete(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/张导师.md", _advisor("张导师"))
    write_file(root, "08-Logs/2026-09-01_测试大学_张导师_Deep_Dive.md",
               _typed_log("张导师", terminal=True))
    report = _report(root, "张导师")
    assert report["deep_dive"]["mode"] == "TYPED"
    assert report["deep_dive"]["status"] == "TYPED_COMPLETE"
    assert report["deep_dive"]["terminal"] is True
    assert "INCOMPLETE_DEEP_DIVE" not in report["quality_flags"]


def test_typed_deep_dive_incomplete(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/张导师.md", _advisor("张导师"))
    write_file(root, "08-Logs/2026-09-01_测试大学_张导师_Deep_Dive.md",
               _typed_log("张导师", terminal=False))
    report = _report(root, "张导师")
    assert report["deep_dive"]["mode"] == "TYPED"
    assert report["deep_dive"]["status"] == "TYPED_INCOMPLETE"
    assert "mentoring" in report["deep_dive"]["nonterminal_axes"]
    assert "INCOMPLETE_DEEP_DIVE" in report["quality_flags"]


def test_legacy_deep_dive(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/张导师.md", _advisor("张导师"))
    write_file(root, "05-Evidence/2026-08-20_测试大学_张导师_深度调查.md",
               _legacy_evidence("张导师"))
    report = _report(root, "张导师")
    assert report["deep_dive"]["mode"] == "LEGACY"
    assert report["deep_dive"]["status"] == "LEGACY_ONLY"
    assert "LEGACY_DEEP_DIVE_ONLY" in report["quality_flags"]


def test_no_deep_dive(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/张导师.md", _advisor("张导师"))
    report = _report(root, "张导师")
    assert report["deep_dive"]["mode"] == "NONE"
    assert report["deep_dive"]["status"] == "NO_DEEP_DIVE"


# ---------------------------------------------------------------------------
# verification coverage
# ---------------------------------------------------------------------------


def test_verification_counts_surface(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/张导师.md", _advisor("张导师"))
    claims = [_claim("c1", "CONFIRMED"), _claim("c2", "CONFIRMED"),
              _claim("c3", "CONFLICT"), _claim("c4", "UNRESOLVED")]
    write_file(root, "08-Logs/2026-09-01_测试大学_张导师_Deep_Dive.md",
               _typed_log("张导师", terminal=True,
                          verification_claims=claims))
    report = _report(root, "张导师")
    vf = report["verification"]
    assert vf["present"] is True
    assert vf["claim_count"] == 4
    assert vf["counts"]["CONFIRMED"] == 2
    assert vf["counts"]["CONFLICT"] == 1
    assert vf["counts"]["UNRESOLVED"] == 1
    assert [c["claim_id"] for c in vf["conflicts"]] == ["c3"]
    assert [c["claim_id"] for c in vf["unresolved"]] == ["c4"]
    assert vf["conflicts"][0]["log_path"].startswith("08-Logs/")
    assert vf["unresolved"][0]["log_path"].startswith("08-Logs/")
    assert "HIGH_IMPACT_UNRESOLVED" in report["quality_flags"]
    assert "HIGH_IMPACT_CONFLICT" in report["quality_flags"]
    text = _load_report_module()._render_report(report)
    assert "08-Logs/2026-09-01_测试大学_张导师_Deep_Dive.md :: c3" in text
    assert "08-Logs/2026-09-01_测试大学_张导师_Deep_Dive.md :: c4" in text


def test_no_verification_not_verified(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/张导师.md", _advisor("张导师"))
    report = _report(root, "张导师")
    assert report["verification"]["present"] is False
    assert report["verification"]["claim_count"] == 0
    assert "HIGH_IMPACT_UNRESOLVED" not in report["quality_flags"]


# ---------------------------------------------------------------------------
# risk semantics
# ---------------------------------------------------------------------------


def test_blank_blocker_is_not_clear(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/无风险导师.md",
               _advisor("无风险导师", blocker="", veto=""))
    report = _report(root, "无风险导师")
    assert report["risk"]["hard_blocker_status"] == ""
    assert report["risk"]["veto_risk_status"] == ""
    # blank must never be presented as CLEAR
    assert "HARD_BLOCKER_UNRESOLVED" not in report["quality_flags"]
    assert "VETO_RISK_UNRESOLVED" not in report["quality_flags"]
    text = _load_report_module()._render_report(report)
    assert "blank blocker/veto is NOT CLEAR" in text


def test_unresolved_blocker_flag(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/阻塞导师.md",
               _advisor("阻塞导师", blocker="UNRESOLVED",
                        veto="UNRESOLVED"))
    report = _report(root, "阻塞导师")
    assert "HARD_BLOCKER_UNRESOLVED" in report["quality_flags"]
    assert "VETO_RISK_UNRESOLVED" in report["quality_flags"]


# ---------------------------------------------------------------------------
# currentness / flags / determinism / read-only
# ---------------------------------------------------------------------------


def test_next_action_due_flag(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/到期导师.md",
               _advisor("到期导师", next_action_date="2026-08-01"))
    report = _report(root, "到期导师")
    assert "NEXT_ACTION_DUE" in report["currentness"]["flags"]
    assert "NEXT_ACTION_DUE" in report["quality_flags"]
    assert "next action trigger due" in report["gaps"]


def test_quality_report_is_not_a_new_score(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/张导师.md", _advisor("张导师"))
    mod = _load_report_module()
    text = mod._render_report(_report(root, "张导师"))
    assert "Quality Score" not in text
    assert "Confidence%" not in text
    assert "score:" in text  # existing score is displayed, never recomputed


def test_deterministic_output_same_input(tmp_path, capsys):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/张导师.md", _advisor("张导师"))
    write_file(root, "03-Advisors/旧分导师.md",
               _advisor("旧分导师", profile_version="1"))
    mod = _load_report_module()
    assert mod.main(["--repo", root, "--advisor", "测试大学-张导师",
                     "--as-of", "2026-09-03"]) == 0
    first = capsys.readouterr().out
    assert mod.main(["--repo", root, "--advisor", "测试大学-张导师",
                     "--as-of", "2026-09-03"]) == 0
    second = capsys.readouterr().out
    assert first == second


def test_advisor_not_found_exit_1(tmp_path, capsys):
    root = build_repo(tmp_path)
    mod = _load_report_module()
    rc = mod.main(["--repo", root, "--advisor", "不存在的人",
                   "--as-of", "2026-09-03"])
    assert rc == 1


def test_read_only_no_repo_mutation(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/张导师.md", _advisor("张导师"))
    git_init(root)
    mod = _load_report_module()
    assert mod.main(["--repo", root, "--advisor", "测试大学-张导师",
                     "--as-of", "2026-09-03"]) == 0
    out = subprocess.run(["git", "-C", root, "status", "--porcelain"],
                         capture_output=True, text=True, check=True).stdout
    assert out.strip() == ""
