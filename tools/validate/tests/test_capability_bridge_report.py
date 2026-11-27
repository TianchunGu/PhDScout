"""DM-5 read-only Capability Bridge report regressions."""

from __future__ import annotations

import datetime
import importlib.util
import json
import subprocess
from pathlib import Path

from phdscout_validate.capability_bridge import (
    build_bridge_report,
    load_bridge_context,
    resolve_advisor,
)
from tests.conftest import build_repo, git_init, write_file
from tests.test_capability_bridge import _bridge, _inventory


_ROOT = Path(__file__).resolve().parent.parent


def _cli_module():
    path = _ROOT / "capability_bridge_report.py"
    spec = importlib.util.spec_from_file_location("capability_bridge_report_cli", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _repo(tmp_path, *, bridge=True, bridge_version=1, transfer="DIRECT",
          pivot="LOW"):
    root = build_repo(tmp_path)
    write_file(root, "01-Profile/博士申请画像.md", _inventory())
    if bridge:
        mapping = [{
            "requirement_id": "req-gpu",
            "transfer_class": transfer,
            "capability_ids": "[]" if transfer in {"NEW_LEARNING", "UNRESOLVED"}
            else "[gpu-engineering]",
            "rationale": "Current evidence supports this explicit transfer boundary.",
        }]
        write_file(
            root,
            "03-Advisors/测试导师.md",
            _bridge(mappings=mapping, pivot=pivot, bridge_version=bridge_version),
        )
    return root


def _report(root):
    ctx = load_bridge_context(root)
    advisor = resolve_advisor(ctx, "测试大学-测试导师")
    assert advisor is not None
    return build_bridge_report(ctx, advisor, datetime.date(2026, 9, 4))


def test_bridge_absent_reports_no_capability_bridge(tmp_path):
    report = _report(_repo(tmp_path, bridge=False))
    assert report["status"] == "NO_CAPABILITY_BRIDGE"
    assert report["requirements"] == []


def test_current_bridge_report(tmp_path):
    report = _report(_repo(tmp_path))
    assert report["status"] == "CAPABILITY_BRIDGE_PRESENT"
    assert report["capability_inventory_version"] == 1
    assert report["bridge_assessed_at"] == "2026-09-04"
    assert report["counts"]["core"] == 1
    assert report["counts"]["direct"] == 1
    assert report["pivot_cost_class"] == "LOW"
    assert report["pivot_matches_derived"] is True
    assert report["staleness_flags"] == []


def test_stale_inventory_flag(tmp_path):
    report = _report(_repo(tmp_path, bridge_version=2))
    assert "CAPABILITY_BRIDGE_STALE" in report["staleness_flags"]


def test_unknown_mapping_stays_unresolved(tmp_path):
    report = _report(_repo(
        tmp_path, transfer="UNRESOLVED", pivot="UNRESOLVED"))
    row = report["requirements"][0]
    assert row["transfer_class"] == "UNRESOLVED"
    assert row["applicant_capability_ids"] == []
    assert report["unresolved_core_requirements"] == ["req-gpu"]
    assert report["pivot_cost_class"] == "UNRESOLVED"


def test_report_payload_has_no_canonical_strategy_fields(tmp_path):
    report = _report(_repo(tmp_path))
    dumped = json.dumps(report, ensure_ascii=False)
    for forbidden in ["score_total", "research_fit_score", '"priority"',
                      '"advisor_status"', "admission_probability"]:
        assert forbidden not in dumped


def test_json_and_text_are_deterministic(tmp_path, capsys):
    root = _repo(tmp_path)
    cli = _cli_module()
    argv_json = ["--repo", root, "--advisor", "测试大学-测试导师",
                 "--as-of", "2026-09-04", "--format", "json"]
    assert cli.main(argv_json) == 0
    json_first = capsys.readouterr().out
    assert cli.main(argv_json) == 0
    assert capsys.readouterr().out == json_first
    argv_text = ["--repo", root, "--advisor", "测试大学-测试导师",
                 "--as-of", "2026-09-04", "--format", "text"]
    assert cli.main(argv_text) == 0
    text_first = capsys.readouterr().out
    assert cli.main(argv_text) == 0
    assert capsys.readouterr().out == text_first
    assert "NO SCORE GENERATED" in text_first


def test_cli_is_repo_read_only(tmp_path, capsys):
    root = _repo(tmp_path)
    git_init(root)
    before = subprocess.check_output(
        ["git", "-C", root, "status", "--porcelain"], text=True)
    cli = _cli_module()
    assert cli.main([
        "--repo", root,
        "--advisor", "测试大学-测试导师",
        "--as-of", "2026-09-04",
    ]) == 0
    capsys.readouterr()
    after = subprocess.check_output(
        ["git", "-C", root, "status", "--porcelain"], text=True)
    assert after == before
