"""DM-3 screening ledger structural and supersession regressions."""

from __future__ import annotations

import copy

import pytest
import yaml

from phdscout_validate.frontmatter import load_frontmatter_text
from phdscout_validate.links import LinkIndex
from phdscout_validate.model import Severity
from phdscout_validate.screening import check_screening, check_screening_consistency

HASH = "a" * 64


def _doc(data, path):
    text = "---\n" + yaml.safe_dump(data, allow_unicode=True, sort_keys=False) + "---\n# body\n"
    return load_frontmatter_text(text, path, path)


def _evidence():
    return _doc({"type": "evidence", "evidence_mode": "SOURCE"},
                "05-Evidence/筛选证据.md")


def _advisor():
    return _doc({"type": "advisor", "name": "测试导师"},
                "03-Advisors/测试大学-测试导师.md")


def _index(*docs):
    items = [_evidence(), _advisor(), *docs]
    return LinkIndex({doc.relpath: doc for doc in items})


def _event(**overrides):
    row = {
        "event_id": "openalex-A123-20260904-01",
        "screening_batch_id": "batch-1",
        "provider": "OpenAlex",
        "provider_author_id": "https://openalex.org/A123",
        "display_name_snapshot": "Wei Zhang",
        "scope_unit": "浙江大学",
        "source_query_manifest_sha256": HASH,
        "source_snapshot_sha256": "b" * 64,
        "source_lead_manifest_sha256": "c" * 64,
        "screened_at": "2026-09-04",
        "profile_version": 2,
        "disposition": "ESCALATE_TO_ADVISOR_DISCOVERY",
        "reason_codes": ["CURRENT_TARGET_ROLE_SIGNAL"],
        "advisor_ref": "",
        "evidence_refs": ["[[筛选证据]]"],
        "recheck_after": "",
        "supersedes_event_id": "",
        "notes": "轻量筛选",
    }
    row.update(overrides)
    return row


def _scan(events, path="02-Schools/区域扫描/浙江省高校初筛.md"):
    return _doc({
        "type": "regional-scan", "name": "浙江省高校初筛", "province": "浙江省",
        "scan_date": "2026-09-04", "scope": "测试", "discovery_status": "COMPLETE",
        "lead_screening_contract_version": 1, "lead_screening_ledger": events,
    }, path)


def _errors(findings):
    return {f.rule_id for f in findings if f.severity == Severity.ERROR}


@pytest.mark.parametrize(("disposition", "reasons", "advisor_ref"), [
    ("ESCALATE_TO_ADVISOR_DISCOVERY", ["RESEARCH_SCOPE_RELEVANT"], ""),
    ("EXCLUDE_CURRENT_SCOPE", ["NOT_CURRENT_TARGET_INSTITUTION"], ""),
    ("UNRESOLVED", ["INSUFFICIENT_OFFICIAL_EVIDENCE"], ""),
    ("ALREADY_TRACKED", ["EXISTING_ADVISOR_IDENTITY_CONFIRMED"],
     "[[测试大学-测试导师]]"),
])
def test_valid_dispositions(disposition, reasons, advisor_ref):
    scan = _scan([_event(disposition=disposition, reason_codes=reasons,
                         advisor_ref=advisor_ref)])
    assert not _errors(check_screening(scan, _index(scan)))


def test_exclude_with_positive_reason_is_valid():
    scan = _scan([_event(
        disposition="EXCLUDE_CURRENT_SCOPE",
        reason_codes=["CURRENT_TARGET_ROLE_SIGNAL", "OUT_OF_SCOPE_RESEARCH"],
    )])
    assert not _errors(check_screening(scan, _index(scan)))


@pytest.mark.parametrize(("disposition", "reasons", "advisor_ref"), [
    ("EXCLUDE_CURRENT_SCOPE",
     ["OUT_OF_SCOPE_RESEARCH", "IDENTITY_UNRESOLVED"], ""),
    ("UNRESOLVED",
     ["INSUFFICIENT_OFFICIAL_EVIDENCE", "OUT_OF_SCOPE_RESEARCH"], ""),
    ("ESCALATE_TO_ADVISOR_DISCOVERY",
     ["RESEARCH_SCOPE_RELEVANT", "TEMPORAL_STATUS_UNCLEAR"], ""),
    ("ALREADY_TRACKED",
     ["EXISTING_ADVISOR_IDENTITY_CONFIRMED", "IDENTITY_UNRESOLVED"],
     "[[测试大学-测试导师]]"),
])
def test_reason_class_conflicts_are_rejected(disposition, reasons, advisor_ref):
    scan = _scan([_event(disposition=disposition, reason_codes=reasons,
                         advisor_ref=advisor_ref)])
    assert "SCR028" in _errors(check_screening(scan, _index(scan)))


@pytest.mark.parametrize(("changes", "rule"), [
    ({"disposition": "RECOMMENDED"}, "SCR012"),
    ({"provider_author_id": "A123"}, "SCR008"),
    ({"source_snapshot_sha256": "bad"}, "SCR009"),
    ({"evidence_refs": []}, "SCR016"),
    ({"disposition": "UNRESOLVED", "reason_codes": ["RESEARCH_SCOPE_RELEVANT"]}, "SCR015"),
    ({"disposition": "ALREADY_TRACKED",
      "reason_codes": ["EXISTING_ADVISOR_IDENTITY_CONFIRMED"], "advisor_ref": ""}, "SCR018"),
    ({"advisor_ref": "[[测试大学-测试导师]]"}, "SCR018"),
    ({"score_total": 80}, "SCR022"),
    ({"recheck_after": "2026-09-03"}, "SCR019"),
])
def test_invalid_event_contract(changes, rule):
    scan = _scan([_event(**changes)])
    assert rule in _errors(check_screening(scan, _index(scan)))


def test_append_only_supersession_chain_passes():
    old = _event(event_id="e1", disposition="UNRESOLVED",
                 reason_codes=["IDENTITY_UNRESOLVED"])
    new = _event(event_id="e2", supersedes_event_id="e1")
    scan = _scan([old, new])
    docs = {scan.relpath: scan}
    assert not _errors(check_screening_consistency(docs))


@pytest.mark.parametrize(("events", "rule"), [
    ([_event(event_id="e2", supersedes_event_id="missing")], "SCR024"),
    ([_event(event_id="e1"),
      _event(event_id="e2", provider_author_id="https://openalex.org/A999",
             supersedes_event_id="e1")], "SCR025"),
    ([_event(event_id="e1"),
      _event(event_id="e2", scope_unit="复旦大学", supersedes_event_id="e1")], "SCR025"),
    ([_event(event_id="e1", supersedes_event_id="e2"),
      _event(event_id="e2", supersedes_event_id="e1")], "SCR026"),
    ([_event(event_id="e1"), _event(event_id="e2")], "SCR027"),
])
def test_invalid_supersession(events, rule):
    scan = _scan(events)
    assert rule in _errors(check_screening_consistency({scan.relpath: scan}))


def test_same_name_different_author_ids_are_independent():
    rows = [_event(event_id="e1", provider_author_id="https://openalex.org/A1"),
            _event(event_id="e2", provider_author_id="https://openalex.org/A2")]
    scan = _scan(rows)
    assert not _errors(check_screening_consistency({scan.relpath: scan}))


def test_empty_ledger_is_valid_for_static_contract():
    scan = _scan([])
    assert not _errors(check_screening(scan, _index(scan)))


def test_contract_version_and_ledger_shape():
    wrong_version = _scan([])
    wrong_version.data["lead_screening_contract_version"] = 2
    assert "SCR002" in _errors(check_screening(wrong_version, _index(wrong_version)))
    wrong_ledger = _scan([])
    wrong_ledger.data["lead_screening_ledger"] = {}
    assert "SCR003" in _errors(check_screening(wrong_ledger, _index(wrong_ledger)))


def test_unresolvable_evidence_errors():
    scan = _scan([_event(evidence_refs=["[[不存在证据]]"])])
    assert "SCR017" in _errors(check_screening(scan, _index(scan)))


def test_duplicate_event_id_across_scans_errors():
    first = _scan([_event()], "02-Schools/区域扫描/浙江省高校初筛.md")
    second = _scan([_event(scope_unit="浙江工业大学")], "02-Schools/另一扫描.md")
    assert "SCR023" in _errors(check_screening_consistency({
        first.relpath: first, second.relpath: second,
    }))


def test_cross_provider_supersession_errors():
    rows = [_event(event_id="e1"),
            _event(event_id="e2", provider="Other", supersedes_event_id="e1")]
    scan = _scan(rows)
    assert "SCR025" in _errors(check_screening_consistency({scan.relpath: scan}))


def test_screening_fields_outside_regional_scan_error():
    doc = _doc({"type": "school", "name": "测试大学",
                "lead_screening_contract_version": 1,
                "lead_screening_ledger": []}, "02-Schools/测试大学.md")
    assert "SCR001" in _errors(check_screening_consistency({doc.relpath: doc}))
