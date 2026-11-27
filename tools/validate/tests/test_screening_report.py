"""DM-3 read-only screening report regressions."""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
import os
from pathlib import Path

import yaml

from tests.conftest import build_repo, write_file

ROOT = Path(__file__).resolve().parent.parent
HASH = "a" * 64


def _module():
    spec = importlib.util.spec_from_file_location("screening_report_cli",
                                                  ROOT / "screening_report.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _event(**overrides):
    row = {
        "event_id": "e1", "screening_batch_id": "batch-1", "provider": "OpenAlex",
        "provider_author_id": "https://openalex.org/A123",
        "display_name_snapshot": "Wei Zhang", "scope_unit": "浙江大学",
        "source_query_manifest_sha256": HASH, "source_snapshot_sha256": "b" * 64,
        "source_lead_manifest_sha256": "c" * 64, "screened_at": "2026-09-03",
        "profile_version": 1, "disposition": "EXCLUDE_CURRENT_SCOPE",
        "reason_codes": ["NOT_CURRENT_TARGET_INSTITUTION"], "advisor_ref": "",
        "evidence_refs": ["[[筛选证据]]"], "recheck_after": "2026-09-04",
        "supersedes_event_id": "", "notes": "scoped",
    }
    row.update(overrides)
    return row


def _frontmatter(data):
    return "---\n" + yaml.safe_dump(data, allow_unicode=True, sort_keys=False) + "---\n# body\n"


def _repo(tmp_path, events):
    repo = build_repo(tmp_path)
    write_file(repo, "01-Profile/博士申请画像.md",
               _frontmatter({"type": "profile", "profile_version": 2,
                             "last_updated": "2026-09-04"}))
    write_file(repo, "02-Schools/区域扫描/浙江省高校初筛.md", _frontmatter({
        "type": "regional-scan", "name": "浙江省高校初筛", "province": "浙江省",
        "lead_screening_contract_version": 1, "lead_screening_ledger": events,
    }))
    return repo


def _manifest(path, leads=None):
    data = {
        "format": "phdscout-openalex-leads-v1",
        "leads": leads or [
            {"author_id": "https://openalex.org/A123", "display_name": "Wei Zhang"},
            {"author_id": "https://openalex.org/A999", "display_name": "Wei Zhang"},
        ],
    }
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_same_id_same_scope_is_screened(tmp_path):
    mod = _module()
    repo = _repo(tmp_path, [_event()])
    manifest = _manifest(tmp_path / "leads.json", [
        {"author_id": "https://openalex.org/A123", "display_name": "Wei Zhang"},
    ])
    report = mod.build_report(repo, dt.date(2026, 9, 4),
                              lead_manifest=str(manifest), scope_unit="浙江大学")
    lead = report["lead_manifest"]
    assert lead["already_screened_in_scope"] == 1
    assert lead["unscreened_in_scope"] == 0


def test_same_name_different_author_ids_are_independent(tmp_path):
    mod = _module()
    repo = _repo(tmp_path, [_event()])
    manifest = _manifest(tmp_path / "leads.json")
    report = mod.build_report(repo, dt.date(2026, 9, 4),
                              lead_manifest=str(manifest), scope_unit="浙江大学")
    lead = report["lead_manifest"]
    assert lead["scope_unit"] == "浙江大学"
    assert lead["already_screened_in_scope"] == 1
    assert lead["unscreened_in_scope"] == 1
    assert lead["already_screened_author_ids"] == ["https://openalex.org/A123"]
    assert lead["disposition_counts"]["EXCLUDE_CURRENT_SCOPE"] == 1


def test_same_id_different_scope_remains_unscreened(tmp_path):
    mod = _module()
    repo = _repo(tmp_path, [_event()])
    manifest = _manifest(tmp_path / "leads.json")
    report = mod.build_report(repo, dt.date(2026, 9, 4),
                              lead_manifest=str(manifest), scope_unit="南京大学")
    lead = report["lead_manifest"]
    assert lead["already_screened_in_scope"] == 0
    assert lead["unscreened_in_scope"] == 2
    assert lead["already_screened_author_ids"] == []
    assert sum(lead["disposition_counts"].values()) == 0


def test_same_id_two_scopes_uses_requested_scope_disposition(tmp_path):
    mod = _module()
    rows = [
        _event(event_id="zju", disposition="EXCLUDE_CURRENT_SCOPE"),
        _event(event_id="nju", scope_unit="南京大学", disposition="UNRESOLVED",
               reason_codes=["IDENTITY_UNRESOLVED"]),
    ]
    manifest = _manifest(tmp_path / "leads.json")
    report = mod.build_report(_repo(tmp_path, rows), dt.date(2026, 9, 4),
                              lead_manifest=str(manifest), scope_unit="南京大学")
    lead = report["lead_manifest"]
    assert lead["already_screened_in_scope"] == 1
    assert lead["disposition_counts"]["UNRESOLVED"] == 1
    assert lead["disposition_counts"]["EXCLUDE_CURRENT_SCOPE"] == 0
    assert report["repo"]["active_screened_leads"] == 1
    assert len(report["active_events"]) == 1
    assert report["active_events"][0]["scope_unit"] == "南京大学"


def test_due_future_profile_stale_and_unresolved_preserved(tmp_path):
    mod = _module()
    rows = [
        _event(event_id="due", disposition="UNRESOLVED",
               reason_codes=["INSUFFICIENT_OFFICIAL_EVIDENCE"]),
        _event(event_id="future", provider_author_id="https://openalex.org/A456",
               recheck_after="2026-09-05"),
    ]
    report = mod.build_report(_repo(tmp_path, rows), dt.date(2026, 9, 4))
    assert report["repo"]["due_recheck"] == 1
    assert report["repo"]["profile_stale"] == 2
    assert report["repo"]["disposition_counts"]["UNRESOLVED"] == 1


def test_superseded_chain_and_batch_filter(tmp_path):
    mod = _module()
    rows = [
        _event(event_id="old", recheck_after=""),
        _event(event_id="new", supersedes_event_id="old", recheck_after="",
               disposition="ESCALATE_TO_ADVISOR_DISCOVERY",
               reason_codes=["CURRENT_TARGET_ROLE_SIGNAL"], screening_batch_id="batch-2"),
    ]
    repo = _repo(tmp_path, rows)
    all_report = mod.build_report(repo, dt.date(2026, 9, 4))
    assert all_report["repo"]["total_events"] == 2
    assert all_report["repo"]["active_screened_leads"] == 1
    assert all_report["repo"]["superseded_events"] == 1
    filtered = mod.build_report(repo, dt.date(2026, 9, 4), batch_id="batch-2")
    assert filtered["repo"]["total_events"] == 1
    assert filtered["repo"]["active_screened_leads"] == 1


def test_report_deterministic_json_and_read_only(tmp_path, capsys):
    mod = _module()
    repo = _repo(tmp_path, [_event()])
    before = {str(p): p.stat().st_mtime_ns for p in Path(repo).rglob("*") if p.is_file()}
    args = ["--repo", str(repo), "--as-of", "2026-09-04", "--format", "json"]
    assert mod.main(args) == 0
    first = capsys.readouterr().out
    assert mod.main(args) == 0
    second = capsys.readouterr().out
    assert first == second
    after = {str(p): p.stat().st_mtime_ns for p in Path(repo).rglob("*") if p.is_file()}
    assert before == after
    source = Path(mod.__file__).read_text(encoding="utf-8")
    assert "urllib" not in source and "requests" not in source


def test_lead_manifest_requires_nonblank_scope_unit(tmp_path, capsys):
    mod = _module()
    repo = _repo(tmp_path, [_event()])
    manifest = _manifest(tmp_path / "leads.json")
    base = ["--repo", str(repo), "--as-of", "2026-09-04",
            "--lead-manifest", str(manifest)]
    assert mod.main(base) == 2
    assert "--scope-unit" in capsys.readouterr().err
    assert mod.main([*base, "--scope-unit", ""]) == 2
    assert "--scope-unit" in capsys.readouterr().err


def test_scope_unit_is_rejected_without_lead_manifest(tmp_path, capsys):
    mod = _module()
    repo = _repo(tmp_path, [])
    assert mod.main(["--repo", str(repo), "--as-of", "2026-09-04",
                     "--scope-unit", "浙江大学"]) == 2
    assert "--scope-unit" in capsys.readouterr().err


def test_empty_repo_report(tmp_path):
    mod = _module()
    repo = _repo(tmp_path, [])
    report = mod.build_report(repo, dt.date(2026, 9, 4))
    assert report["repo"]["total_events"] == 0
    assert report["repo"]["active_screened_leads"] == 0
