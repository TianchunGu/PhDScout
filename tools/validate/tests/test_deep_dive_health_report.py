"""Focused tests for the read-only Deep Dive health report."""

from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

from phdscout_validate.decision_support import load_context
from phdscout_validate.deep_dive_health import (
    build_health_report,
    _legacy_log_paths,
    validate_health_invariants,
)
from tests.conftest import build_repo, write_file


_VALIDATE_ROOT = Path(__file__).resolve().parent.parent


def test_legacy_logs_can_be_found_under_school_and_advisor(tmp_path):
    repo = build_repo(tmp_path)
    path = "08-Logs/测试大学/测试导师/2026-08-29_测试大学_测试导师_Deep_Dive.md"
    write_file(repo, path, "# 旧调查记录\n")
    ctx = load_context(repo)
    advisor = ctx.advisor_doc("03-Advisors/测试导师.md")
    assert path in _legacy_log_paths(ctx, advisor)


def _load_cli():
    path = _VALIDATE_ROOT / "deep_dive_health_report.py"
    spec = importlib.util.spec_from_file_location("deep_dive_health_cli", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _advisor(name: str, *, priority: str = "P2", investigation: str = "") -> str:
    return f"""---
type: advisor
name: "{name}"
school: "测试大学"
college: "计算机学院"
status: 初筛通过
priority: {priority}
investigation_status: {investigation}
---

# {name}
"""


def _typed_log(
    name: str,
    *,
    assessed_at: str = "2026-09-01",
    mentoring_state: str = "SUPPORTED",
    metadata: bool = True,
    verification: str = "",
    axes: str | None = None,
) -> str:
    fields = """
baseline_head: "0123456789abcdef0123456789abcdef01234567"
deep_dive_contract_version: 1
canonical_state: false
target_application_cycle: "2027"
profile_version: 2
""" if metadata else ""
    axes = axes or f"""  identity:
    state: SUPPORTED
  mentoring:
    state: {mentoring_state}
"""
    return f"""---
type: deep-dive-log
advisor: "[[{name}]]"
assessed_at: {assessed_at}
{fields}{verification}axes:
{axes}---

# {name} Deep Dive
"""


def _verification_block(statuses: list[str]) -> str:
    claims = ""
    for index, status in enumerate(statuses, start=1):
        claims += f"""    - claim_id: c{index}
      reconciliation:
        status: {status}
"""
    return """verification_contract_version: 1
verification_contract:
  version: 1
  claims:
""" + claims


def _row(report, name: str) -> dict:
    return next(row for row in report["advisors"] if row["advisor"].endswith(f"-{name}"))


def test_generation_summary_distinguishes_typed_legacy_and_none(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/Typed导师.md", _advisor("Typed导师", priority="P1"))
    write_file(root, "03-Advisors/Legacy导师.md", _advisor("Legacy导师", priority="P1"))
    write_file(root, "03-Advisors/None导师.md", _advisor("None导师", priority="P1"))
    write_file(root, "08-Logs/typed.md", _typed_log("Typed导师"))
    write_file(
        root,
        "05-Evidence/2026-09-01_测试大学_Legacy导师_深度调查.md",
        """---
type: evidence
subject: "[[Legacy导师]]"
subject_type: advisor
retrieved_at: 2026-09-01
---
""",
    )

    report = build_health_report(load_context(root), "2026-09-13")
    assert report["summary"]["TYPED_DEEP_ADVISORS"] == 1
    assert report["summary"]["TYPED_DEEP_LOGS"] == 1
    assert report["summary"]["LEGACY_ONLY_ADVISORS"] == 1
    assert report["summary"]["NO_STRUCTURED_DEEP_ADVISORS"] >= 2  # base fixture + None
    assert report["summary"]["P1_WITH_ANY_DEEP"] == 2
    assert report["summary"]["P1_WITHOUT_DEEP"] == 1
    assert _row(report, "Typed导师")["deep_generation"] == "MODERN_TYPED"
    assert _row(report, "Legacy导师")["deep_generation"] == "LEGACY_ONLY"
    assert _row(report, "None导师")["deep_generation"] == "NO_STRUCTURED_DEEP"

def test_legacy_log_only_is_legacy_generation_without_structured_deep(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/仅旧日志.md", _advisor("仅旧日志", priority="P1", investigation="COMPLETE"))
    write_file(
        root,
        "08-Logs/2026-09-01_测试大学_仅旧日志_Deep_Dive.md",
        "# Legacy Deep Dive\\n",
    )

    report = build_health_report(load_context(root), "2026-09-13")
    row = _row(report, "仅旧日志")
    assert row["deep_generation"] == "LEGACY_ONLY"
    assert row["legacy_deep_present"] is True
    assert row["structured_deep_present"] is False
    assert "COMPLETE_WITHOUT_DISCOVERABLE_DEEP" not in row["mechanical_anomalies"]
    assert report["summary"]["P1_WITH_ANY_DEEP"] >= 1
    assert report["summary"]["P1_WITHOUT_DEEP"] == 0


def test_typed_and_legacy_history_keeps_modern_primary_generation(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/混合历史.md", _advisor("混合历史"))
    write_file(root, "08-Logs/typed.md", _typed_log("混合历史"))
    write_file(
        root,
        "08-Logs/2026-09-01_测试大学_混合历史_Deep_Dive.md",
        "# Legacy Deep Dive\\n",
    )
    write_file(
        root,
        "05-Evidence/2026-09-01_测试大学_混合历史_深度调查.md",
        """---
type: evidence
subject: "[[混合历史]]"
subject_type: advisor
retrieved_at: 2026-09-01
---
""",
    )

    row = _row(build_health_report(load_context(root), "2026-09-13"), "混合历史")
    assert row["deep_generation"] == "MODERN_TYPED"
    assert row["legacy_deep_present"] is True
    assert row["structured_deep_present"] is True


def _synthetic_invariant_report() -> dict:
    return {
        "summary": {
            "TOTAL_ADVISORS": 6,
            "P0": 1,
            "P1": 2,
            "P2": 1,
            "P3": 1,
            "PX": 1,
            "PRIORITY_BLANK": 0,
            "TYPED_DEEP_ADVISORS": 3,
            "LEGACY_ONLY_ADVISORS": 2,
            "NO_STRUCTURED_DEEP_ADVISORS": 1,
            "P1_WITH_ANY_DEEP": 1,
            "P1_WITHOUT_DEEP": 1,
            "LATEST_TYPED_WITH_VERIFICATION": 2,
            "LATEST_TYPED_WITHOUT_VERIFICATION": 1,
            "VERIFICATION_CLAIMS_TOTAL": 5,
            "VERIFICATION_CONFIRMED": 2,
            "VERIFICATION_CORRECTED": 1,
            "VERIFICATION_CONFLICT": 1,
            "VERIFICATION_UNRESOLVED": 1,
            "COMPLETE_TYPED_CONTRACT_NONTERMINAL": 0,
        }
    }

def test_dynamic_invariants_allow_future_census_changes():
    report = _synthetic_invariant_report()
    assert validate_health_invariants(report) == []

    future = copy.deepcopy(report)
    summary = future["summary"]
    summary["TOTAL_ADVISORS"] = 7
    summary["P2"] = 2
    summary["TYPED_DEEP_ADVISORS"] = 4
    summary["NO_STRUCTURED_DEEP_ADVISORS"] = 1
    summary["LATEST_TYPED_WITH_VERIFICATION"] = 3
    summary["VERIFICATION_CONFIRMED"] = 3
    summary["VERIFICATION_UNRESOLVED"] = 0
    assert validate_health_invariants(future) == []


def test_dynamic_invariants_reject_structural_mismatch():
    report = _synthetic_invariant_report()
    report["summary"]["TYPED_DEEP_ADVISORS"] += 1
    findings = validate_health_invariants(report)
    assert "DEEP_GENERATION_PARTITION_MISMATCH" in findings

    report = _synthetic_invariant_report()
    report["summary"]["COMPLETE_TYPED_CONTRACT_NONTERMINAL"] = 1
    assert validate_health_invariants(report) == ["COMPLETE_TYPED_CONTRACT_NONTERMINAL"]



def test_latest_typed_selection_and_same_date_tie_are_deterministic(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/目标.md", _advisor("目标"))
    write_file(root, "08-Logs/old.md", _typed_log("目标", assessed_at="2026-09-01"))
    write_file(root, "08-Logs/Z.md", _typed_log("目标", assessed_at="2026-09-02"))
    write_file(root, "08-Logs/A.md", _typed_log("目标", assessed_at="2026-09-02"))

    row = _row(build_health_report(load_context(root), "2026-09-13"), "目标")
    assert row["latest_typed_log"] == "08-Logs/A.md"
    assert "MULTIPLE_LATEST_TIE" in row["mechanical_anomalies"]
    assert row["typed_terminal_axes"] == ["identity", "mentoring"]
    assert row["typed_nonterminal_axes"] == []


def test_health_anomalies_cover_complete_without_deep_and_nonterminal_contract(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/无结构化.md", _advisor("无结构化", investigation="COMPLETE"))
    write_file(root, "03-Advisors/非终态.md", _advisor("非终态", investigation="COMPLETE"))
    write_file(root, "03-Advisors/缺元数据.md", _advisor("缺元数据"))
    write_file(
        root,
        "08-Logs/nonterminal.md",
        _typed_log("非终态", mentoring_state="PARTIAL"),
    )
    write_file(
        root,
        "08-Logs/malformed.md",
        _typed_log("缺元数据", metadata=False),
    )

    report = build_health_report(load_context(root), "2026-09-13")
    assert "COMPLETE_WITHOUT_DISCOVERABLE_DEEP" in _row(report, "无结构化")["mechanical_anomalies"]
    assert "COMPLETE_WITH_NONTERMINAL_TYPED_CONTRACT" in _row(report, "非终态")["mechanical_anomalies"]
    malformed = _row(report, "缺元数据")
    assert "LATEST_TYPED_MISSING_REQUIRED_METADATA" in malformed["mechanical_anomalies"]
    assert "baseline_head" in malformed["anomaly_details"]["LATEST_TYPED_MISSING_REQUIRED_METADATA"]


def test_verification_counts_and_absence_are_explicit(tmp_path):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/有验证.md", _advisor("有验证"))
    write_file(root, "03-Advisors/无验证.md", _advisor("无验证"))
    write_file(
        root,
        "08-Logs/verified.md",
        _typed_log(
            "有验证",
            verification=_verification_block(["CONFIRMED", "CORRECTED", "CONFLICT", "UNRESOLVED"]),
        ),
    )
    write_file(root, "08-Logs/unverified.md", _typed_log("无验证"))

    summary = build_health_report(load_context(root), "2026-09-13")["summary"]
    assert summary["LATEST_TYPED_WITH_VERIFICATION"] == 1
    assert summary["LATEST_TYPED_WITHOUT_VERIFICATION"] == 1
    assert summary["VERIFICATION_CLAIMS_TOTAL"] == 4
    assert summary["VERIFICATION_CONFIRMED"] == 1
    assert summary["VERIFICATION_CORRECTED"] == 1
    assert summary["VERIFICATION_CONFLICT"] == 1
    assert summary["VERIFICATION_UNRESOLVED"] == 1
    row = _row(build_health_report(load_context(root), "2026-09-13"), "无验证")
    assert row["verification_contract_present"] is False
    assert row["verification_claim_counts"]["total"] == 0


def test_json_cli_is_stable(tmp_path, capsys):
    root = build_repo(tmp_path)
    write_file(root, "03-Advisors/目标.md", _advisor("目标"))
    cli = _load_cli()
    args = ["--repo", root, "--as-of", "2026-09-13", "--format", "json"]
    assert cli.main(args) == 0
    first = capsys.readouterr().out
    assert cli.main(args) == 0
    second = capsys.readouterr().out
    assert first == second
    parsed = json.loads(first)
    assert parsed["as_of"] == "2026-09-13"
    assert parsed["advisors"] == sorted(parsed["advisors"], key=lambda row: row["advisor_path"])
