"""Governance V1.3 Phase 5 — Coverage + Discovery V1 static coverage.

Deterministic structural coverage of the optional coverage audit contract on
`type: regional-scan` documents (canonical: 99-System/数据模型与字段规范.md §20).

Rules COV001-COV029 exercised here; a legacy regional-scan WITHOUT the Phase 5
fields must PASS untouched (NO MASS MIGRATION).
"""

from __future__ import annotations

import yaml

from phdscout_validate.coverage import check_coverage
from phdscout_validate.frontmatter import load_frontmatter_text
from phdscout_validate.links import LinkIndex
from phdscout_validate.model import Severity


def _doc(data, path, body="# body\n"):
    text = "---\n" + yaml.safe_dump(data, allow_unicode=True, sort_keys=False) + "---\n" + body
    return load_frontmatter_text(text, path, path)


def _school(path="02-Schools/测试大学.md"):
    return _doc({"type": "school", "name": "测试大学"}, path)


def _advisor(path="03-Advisors/测试导师.md"):
    return _doc({"type": "advisor", "name": "测试导师"}, path)


def _evidence(path="05-Evidence/ev.md"):
    return _doc({"type": "evidence", "evidence_mode": "SOURCE"}, path)


def _scan(**overrides):
    data = {"type": "regional-scan", "name": "测试省高校初筛", "province": "测试省",
            "scan_date": "2026-09-03", "scope": "测试扫描",
            "discovery_mode": "HIGH_YIELD_DISCOVERY", "discovery_status": "PARTIAL",
            "coverage_audit_version": 1}
    data.update(overrides)
    return _doc(data, "02-Schools/测试省高校初筛.md")


def _unit(unit_name="测试大学", state="COVERED", advisor_refs=None,
          evidence_refs=None, school_ref="[[测试大学]]", note="已按 protocol 完成"):
    return {"unit_name": unit_name, "school_ref": school_ref,
            "coverage_state": state,
            "advisor_refs": advisor_refs if advisor_refs is not None else [],
            "evidence_refs": evidence_refs if evidence_refs is not None
            else ["[[ev]]"], "note": note}


def _audit(**overrides):
    audit = {
        "assessed_at": "2026-09-03",
        "universe_kind": "DECLARED_SET",
        "universe_description": "用户指定的测试省 3 所单位",
        "search_protocol": ["official doctoral program / graduate-school pages",
                            "college faculty rosters"],
        "units": [_unit()],
        "stop_reason": "all declared in-scope units COVERED",
        "residuals": [],
    }
    audit.update(overrides)
    return audit


def _index(*docs):
    items = list(docs)
    want = [("02-Schools/测试大学.md", _school), ("03-Advisors/测试导师.md", _advisor),
            ("05-Evidence/ev.md", _evidence)]
    have = {d.relpath for d in items}
    for path, factory in want:
        if path not in have:
            items.append(factory())
    return LinkIndex({d.relpath: d for d in items})


def _errors(findings):
    return {f.rule_id for f in findings if f.severity == Severity.ERROR}


def _scan_with_audit(**scan_override):
    scan = _scan(coverage_audit=_audit())
    scan.data.update(scan_override)
    return scan


# Activation / legacy ---------------------------------------------------------

def test_1_legacy_regional_scan_without_coverage_audit_passes():
    # 1. legacy regional-scan without coverage audit = PASS
    scan = _doc({"type": "regional-scan", "name": "测试省高校初筛", "province": "测试省",
                 "scan_date": "2026-08-21", "scope": "旧扫描",
                 "discovery_status": "COMPLETE"},
                "02-Schools/旧扫描.md")
    assert not [f for f in check_coverage(scan, _index())
                if f.severity == Severity.ERROR]


def test_2_valid_declared_set_audit_passes():
    # 2. valid DECLARED_SET audit = PASS
    scan = _scan(coverage_audit=_audit(), discovery_status="COMPLETE")
    assert not [f for f in check_coverage(scan, _index())
                if f.severity == Severity.ERROR]


def test_3_valid_open_world_audit_passes():
    # 3. valid OPEN_WORLD audit = PASS
    audit = _audit(universe_kind="OPEN_WORLD",
                   universe_description="测试省高收益发现，无法证明母集闭合",
                   stop_reason="open-world discovery reached protocol saturation")
    scan = _scan(coverage_audit=audit, discovery_status="COMPLETE")
    assert not [f for f in check_coverage(scan, _index())
                if f.severity == Severity.ERROR]


# Block shape / version -------------------------------------------------------

def test_4_coverage_version_not_1_errors():
    # 4. coverage_audit_version != 1 = ERROR
    scan = _scan(coverage_audit_version=2, coverage_audit=_audit())
    assert "COV001" in _errors(check_coverage(scan, _index()))


def test_5_coverage_block_not_mapping_errors():
    # 5. coverage_audit not a mapping = ERROR
    scan = _scan(coverage_audit="not-a-mapping")
    assert "COV003" in _errors(check_coverage(scan, _index()))


def test_6_invalid_universe_kind_errors():
    # 6. invalid universe_kind = ERROR
    audit = _audit(universe_kind="INFINITE_SET")
    scan = _scan(coverage_audit=audit)
    assert "COV006" in _errors(check_coverage(scan, _index()))


def test_7_blank_universe_description_errors():
    # 7. blank universe_description = ERROR
    audit = _audit(universe_description="")
    scan = _scan(coverage_audit=audit)
    assert "COV007" in _errors(check_coverage(scan, _index()))


def test_8_empty_search_protocol_errors():
    # 8. empty search_protocol = ERROR
    audit = _audit(search_protocol=[])
    scan = _scan(coverage_audit=audit)
    assert "COV008" in _errors(check_coverage(scan, _index()))


def test_9_units_empty_errors():
    # 9. units empty = ERROR
    audit = _audit(units=[])
    scan = _scan(coverage_audit=audit)
    assert "COV014" in _errors(check_coverage(scan, _index()))


# Unit rows -------------------------------------------------------------------

def test_10_duplicate_unit_name_errors():
    # 10. duplicate unit_name = ERROR
    audit = _audit(units=[_unit("测试大学"), _unit("测试大学")])
    scan = _scan(coverage_audit=audit)
    assert "COV018" in _errors(check_coverage(scan, _index()))


def test_11_invalid_coverage_state_errors():
    # 11. invalid coverage_state = ERROR
    audit = _audit(units=[_unit(state="DONE")])
    scan = _scan(coverage_audit=audit)
    assert "COV020" in _errors(check_coverage(scan, _index()))


def test_12_unresolvable_school_ref_errors():
    # 12. unresolvable school_ref = ERROR
    audit = _audit(units=[_unit(school_ref="[[不存在大学]]")])
    scan = _scan(coverage_audit=audit)
    assert "COV019" in _errors(check_coverage(scan, _index()))


def test_13_unresolvable_advisor_ref_errors():
    # 13. unresolvable advisor_ref = ERROR
    audit = _audit(units=[_unit(advisor_refs=["[[不存在导师]]"])])
    scan = _scan(coverage_audit=audit)
    assert "COV022" in _errors(check_coverage(scan, _index()))


def test_14_unresolvable_evidence_ref_errors():
    # 14. unresolvable evidence_ref = ERROR
    audit = _audit(units=[_unit(evidence_refs=["[[不存在证据]]"])])
    scan = _scan(coverage_audit=audit)
    assert "COV024" in _errors(check_coverage(scan, _index()))


# Evidence-by-state -----------------------------------------------------------

def test_15_covered_without_evidence_errors():
    # 15. COVERED without evidence = ERROR
    audit = _audit(units=[_unit(state="COVERED", evidence_refs=[])])
    scan = _scan(coverage_audit=audit)
    assert "COV026" in _errors(check_coverage(scan, _index()))


def test_16_partial_without_evidence_errors():
    # 16. PARTIAL without evidence = ERROR
    audit = _audit(units=[_unit(state="PARTIAL", evidence_refs=[])])
    scan = _scan(coverage_audit=audit)
    assert "COV026" in _errors(check_coverage(scan, _index()))


def test_17_blocked_without_evidence_errors():
    # 17. BLOCKED without evidence = ERROR
    audit = _audit(units=[_unit(state="BLOCKED", evidence_refs=[],
                                note="官方页不可访问")])
    scan = _scan(coverage_audit=audit)
    assert "COV026" in _errors(check_coverage(scan, _index()))


def test_18_stale_without_evidence_errors():
    # 18. STALE without evidence = ERROR
    audit = _audit(units=[_unit(state="STALE", evidence_refs=[],
                                note="来源已变化")])
    scan = _scan(coverage_audit=audit)
    assert "COV026" in _errors(check_coverage(scan, _index()))


def test_19_out_of_scope_without_note_errors():
    # 19. OUT_OF_SCOPE without note = ERROR
    audit = _audit(units=[_unit(state="OUT_OF_SCOPE", note="")])
    scan = _scan(coverage_audit=audit)
    assert "COV027" in _errors(check_coverage(scan, _index()))


# DECLARED_SET COMPLETE guard -------------------------------------------------

def test_20_declared_set_complete_with_partial_unit_errors():
    # 20. DECLARED_SET COMPLETE with PARTIAL unit = ERROR
    audit = _audit(units=[_unit(state="PARTIAL")])
    scan = _scan(coverage_audit=audit, discovery_status="COMPLETE")
    assert "COV028" in _errors(check_coverage(scan, _index()))


def test_21_declared_set_complete_with_blocked_unit_errors():
    # 21. DECLARED_SET COMPLETE with BLOCKED unit = ERROR
    audit = _audit(units=[_unit(state="BLOCKED", note="blocked")])
    scan = _scan(coverage_audit=audit, discovery_status="COMPLETE")
    assert "COV028" in _errors(check_coverage(scan, _index()))


def test_22_declared_set_complete_all_covered_passes():
    # 22. DECLARED_SET COMPLETE all covered = PASS
    audit = _audit(units=[_unit(), _unit(unit_name="测试大学2",
                                         school_ref="")])
    scan = _scan(coverage_audit=audit, discovery_status="COMPLETE")
    assert not [f for f in check_coverage(scan, _index())
                if f.severity == Severity.ERROR]


def test_23_open_world_complete_passes_without_denominator_claim():
    # 23. OPEN_WORLD COMPLETE = PASS (wave-complete semantics; no % claim)
    audit = _audit(universe_kind="OPEN_WORLD",
                   universe_description="高收益发现，无 bounded denominator",
                   stop_reason="open-world discovery reached protocol saturation")
    scan = _scan(coverage_audit=audit, discovery_status="COMPLETE")
    assert not [f for f in check_coverage(scan, _index())
                if f.severity == Severity.ERROR]


# Forbidden persisted percentages ---------------------------------------------

def test_24_persisted_coverage_percent_errors():
    # 24. persisted coverage_percent = ERROR
    scan = _scan(coverage_audit=_audit(), coverage_percent=100)
    assert "COV029" in _errors(check_coverage(scan, _index()))


def test_25_persisted_coverage_ratio_errors():
    # 25. persisted coverage_ratio = ERROR
    scan = _scan(coverage_audit=_audit(), coverage_ratio="1.0")
    assert "COV029" in _errors(check_coverage(scan, _index()))


def test_26_template_skeleton_passes():
    # 26. regional template blank coverage skeleton = PASS (no fake defaults)
    template = _doc({"type": "regional-scan", "name": "", "province": "",
                     "scan_date": "", "scope": "",
                     "coverage_audit_version": 1,
                     "coverage_audit": {"assessed_at": "",
                                        "universe_kind": "",
                                        "universe_description": "",
                                        "search_protocol": [],
                                        "units": [{"unit_name": "",
                                                   "school_ref": "",
                                                   "coverage_state": "",
                                                   "advisor_refs": [],
                                                   "evidence_refs": [],
                                                   "note": ""}],
                                        "stop_reason": "",
                                        "residuals": [{"unit_name": "",
                                                       "gap": "",
                                                       "next_action": ""}]}},
                    "90-Templates/区域扫描模板.md")
    assert not [f for f in check_coverage(template, _index())
                if f.severity == Severity.ERROR]


# assessed_at (Phase 5 closure) -----------------------------------------------

def test_27_valid_assessed_at_passes():
    # 27. valid assessed_at = PASS
    scan = _scan(coverage_audit=_audit())  # _audit has assessed_at 2026-09-03
    assert not [f for f in check_coverage(scan, _index())
                if f.severity == Severity.ERROR]


def test_28_missing_assessed_at_errors():
    # 28. missing assessed_at = ERROR
    audit = _audit()
    del audit["assessed_at"]
    scan = _scan(coverage_audit=audit)
    assert "COV030" in _errors(check_coverage(scan, _index()))


def test_29_blank_assessed_at_errors():
    # 29. blank assessed_at = ERROR
    audit = _audit(assessed_at="")
    scan = _scan(coverage_audit=audit)
    assert "COV030" in _errors(check_coverage(scan, _index()))


def test_30_non_iso_assessed_at_errors():
    # 30. non-ISO assessed_at = ERROR
    audit = _audit(assessed_at="2026/09/03")
    scan = _scan(coverage_audit=audit)
    assert "COV031" in _errors(check_coverage(scan, _index()))
