"""DM-4 command-line and plan verification regressions."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest
import yaml

from tests.conftest import build_repo, write_file


ROOT = Path(__file__).resolve().parent.parent


def _module():
    spec = importlib.util.spec_from_file_location("screening_batch_plan_cli",
                                                  ROOT / "screening_batch_plan.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _fm(data):
    return "---\n" + yaml.safe_dump(data, allow_unicode=True, sort_keys=False) + "---\n"


def _repo(tmp_path, events=()):
    repo = build_repo(tmp_path / "repo")
    write_file(repo, "01-Profile/博士申请画像.md", _fm({
        "type": "profile", "profile_version": 2,
    }))
    write_file(repo, "02-Schools/区域扫描/浙江省高校初筛.md", _fm({
        "type": "regional-scan", "lead_screening_contract_version": 1,
        "lead_screening_ledger": list(events),
    }))
    return repo


def _plan(path, selected=("https://openalex.org/A100",)):
    path.write_text(json.dumps({
        "format": "phdscout-dm4-screening-plan-v1", "batch_id": "batch-1",
        "scope_unit": "浙江大学",
        "selected": [{"author_id": author_id} for author_id in selected],
    }), encoding="utf-8")
    return path


def _event(author_id="https://openalex.org/A100", **overrides):
    row = {"event_id": "e1", "screening_batch_id": "batch-1", "provider": "OpenAlex",
           "provider_author_id": author_id, "scope_unit": "浙江大学"}
    row.update(overrides)
    return row


def test_verify_before_pilot_reports_zero_persisted_and_missing(tmp_path):
    mod = _module()
    result = mod.verify_plan(_repo(tmp_path), str(_plan(tmp_path / "plan.json")))
    assert result["persisted_batch_events"] == 0
    assert result["missing"] == ["https://openalex.org/A100"]
    assert result["verified"] is False


def test_verify_exact_set_passes_independent_of_event_order(tmp_path):
    mod = _module()
    events = [_event("https://openalex.org/A200", event_id="e2"), _event()]
    plan = _plan(tmp_path / "plan.json",
                 ("https://openalex.org/A100", "https://openalex.org/A200"))
    result = mod.verify_plan(_repo(tmp_path, reversed(events)), str(plan))
    assert result["persisted_batch_events"] == 2
    assert result["matched"] == 2
    assert result["verified"] is True


def test_verify_detects_missing_extra_replacement_and_wrong_scope(tmp_path):
    mod = _module()
    events = [_event("https://openalex.org/A999"),
              _event("https://openalex.org/A100", event_id="wrong", scope_unit="南京大学")]
    result = mod.verify_plan(_repo(tmp_path, events),
                             str(_plan(tmp_path / "plan.json")))
    assert result["missing"] == ["https://openalex.org/A100"]
    assert result["extra"] == ["https://openalex.org/A999"]
    assert result["replaced_count"] == 1
    assert result["wrong_scope"] == ["https://openalex.org/A100"]
    assert result["verified"] is False


def test_cli_verify_exit_codes(tmp_path, capsys):
    mod = _module()
    repo = _repo(tmp_path)
    plan = _plan(tmp_path / "plan.json")
    assert mod.main(["verify", "--repo", str(repo), "--plan", str(plan)]) == 1
    assert "VERIFIED = NO" in capsys.readouterr().out
    write_file(repo, "02-Schools/区域扫描/浙江省高校初筛.md", _fm({
        "type": "regional-scan", "lead_screening_contract_version": 1,
        "lead_screening_ledger": [_event()],
    }))
    assert mod.main(["verify", "--repo", str(repo), "--plan", str(plan),
                     "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["verified"] is True


def test_plan_cli_is_read_only_and_deterministic(tmp_path, capsys):
    mod = _module()
    repo = _repo(tmp_path)
    leads = tmp_path / "leads.json"
    policy = tmp_path / "policy.yml"
    leads.write_text(json.dumps({
        "format": "phdscout-openalex-leads-v1", "provider": "OpenAlex",
        "source_snapshot_sha256": "a" * 64,
        "leads": [{"provider": "OpenAlex", "author_id": "https://openalex.org/A100",
                   "display_name": "Lead", "matched_query_ids": ["gpu"],
                   "latest_matched_year": 2025, "matched_work_count": 1,
                   "repo_name_matches": []}],
    }), encoding="utf-8")
    policy.write_text(yaml.safe_dump({
        "format": "phdscout-dm4-screening-policy-v1", "scope_unit": "浙江大学",
        "profile_version": 2, "batch_size": 1, "recent_year_cutoff": 2024,
        "direct_query_ids": ["gpu"], "adjacent_query_ids": [],
    }, allow_unicode=True), encoding="utf-8")
    before = {str(p): p.stat().st_mtime_ns for p in Path(repo).rglob("*") if p.is_file()}
    args = ["plan", "--repo", str(repo), "--lead-manifest", str(leads),
            "--policy", str(policy), "--as-of", "2026-09-04", "--batch-id", "batch",
            "--format", "json"]
    assert mod.main(args) == 0
    first = capsys.readouterr().out
    assert mod.main(args) == 0
    second = capsys.readouterr().out
    assert first == second
    after = {str(p): p.stat().st_mtime_ns for p in Path(repo).rglob("*") if p.is_file()}
    assert before == after


def test_checked_in_fixture_plan_uses_its_own_profile(capsys):
    """CI's fixed policy must not depend on the live applicant Profile."""
    fixtures = ROOT / "tests" / "fixtures"
    repo = fixtures / "dm4-repo"
    mod = _module()
    before = {str(p): p.read_bytes() for p in repo.rglob("*") if p.is_file()}
    assert mod.main([
        "plan", "--repo", str(repo),
        "--lead-manifest", str(fixtures / "dm4-leads.json"),
        "--policy", str(fixtures / "dm4-policy.json"),
        "--as-of", "2026-09-04", "--batch-id", "ci-dm4-fixture",
        "--format", "json",
    ]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["profile_version"] == 2
    assert plan["counts"]["selected"] == 2
    assert before == {str(p): p.read_bytes() for p in repo.rglob("*") if p.is_file()}


def test_output_inside_repo_is_refused(tmp_path, capsys):
    mod = _module()
    repo = _repo(tmp_path)
    with pytest.raises(ValueError, match="outside the repository"):
        mod._safe_output(repo, str(Path(repo) / "plan.json"))
    nested = Path(repo) / "runtime" / "nested"
    nested.mkdir(parents=True)
    (nested / ".git").mkdir()
    with pytest.raises(ValueError, match="outside the repository"):
        mod._safe_output(repo, str(nested / "plan.json"))
