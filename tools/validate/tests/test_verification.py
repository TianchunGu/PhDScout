"""Governance V1.3 Phase 1 — Independent Evidence Verification Contract tests.

Covers the four frozen statuses (CONFIRMED / CORRECTED / CONFLICT /
UNRESOLVED), illegal status, missing claim_id, CORRECTED-without-preserved
initial, CONFLICT without competing evidence, UNRESOLVED without search_scope,
malformed source_refs, staged gate for new Deep Dive Logs, legacy WARNING and
trivial-touch compatibility.
"""

from __future__ import annotations

import yaml

from phdscout_validate.frontmatter import load_frontmatter_text
from phdscout_validate.links import LinkIndex
from phdscout_validate.model import Options, Severity
from phdscout_validate.runner import run_staged
from phdscout_validate.v12 import check_deep_dive_log, check_template_v12
from phdscout_validate.verification import (
    check_verification_contract,
)

from .conftest import VALID_ADVISOR, VALID_EVIDENCE, git_stage, write_file


def _doc(data, path, body="# body\n"):
    text = "---\n" + yaml.safe_dump(data, allow_unicode=True, sort_keys=False) + "---\n" + body
    return load_frontmatter_text(text, path, path)


def _ev(path="05-Evidence/source.md", mode="SOURCE", cycle="2027"):
    return _doc({"type": "evidence", "evidence_mode": mode, "admission_cycle": cycle}, path)


def _index(*docs):
    items = list(docs)
    return LinkIndex({doc.relpath: doc for doc in items})


def _log(**overrides):
    data = {
        "type": "deep-dive-log",
        "advisor": "[[测试导师]]",
        "baseline_head": "a" * 40,
        "assessed_at": "2026-08-30",
        "deep_dive_contract_version": 1,
        "verification_contract_version": 1,
        "canonical_state": False,
        "target_application_cycle": "2027",
        "profile_version": 2,
        "verification_contract": {"version": 1, "scope": "HIGH_IMPACT_ONLY",
                                  "claims": []},
        "axes": {},
    }
    data.update(overrides)
    return _doc(data, "08-Logs/2026-09-02_测试大学_测试导师_Deep_Dive.md")


def _claim(**overrides):
    claim = {
        "claim_id": "v1-c1",
        "claim_class": "doctoral-supervisor",
        "claim_question": "该导师是否具备博士招生资格并实际招收目标类型博士？",
        "impact": "HIGH",
        "initial": {"value": "是（校方研招页博导列名）", "source_refs": ["[[source]]"]},
        "independent": {"value": "是（学院官方目录确认）", "source_refs": ["[[source]]"],
                        "search_scope": ["学院官网 2026 目录", "校研招网"],
                        "searched_at": "2026-09-02"},
        "reconciliation": {"status": "CONFIRMED", "value": "是",
                           "rationale": "两个官方来源独立一致",
                           "reconciled_at": "2026-09-02"},
    }
    claim.update(overrides)
    return claim


def _rules(findings):
    return {f.rule_id for f in findings}


def _errors(findings):
    return [f for f in findings if f.severity == Severity.ERROR]


def _log_with(claim, **kw):
    return _log(verification_contract={"version": 1, "scope": "HIGH_IMPACT_ONLY",
                                       "claims": [claim]}, **kw)


# PASS: four valid statuses ------------------------------------------------

def _check(claim):
    src = _ev()
    log = _log_with(claim)
    return check_verification_contract(log, _index(src, log))


def test_verified_contract_empty_claims_is_valid():
    src = _ev()
    log = _log()
    assert not _errors(check_verification_contract(log, _index(src, log)))


def test_pass_confirmed_valid():
    assert not _errors(_check(_claim()))


def test_pass_corrected_valid():
    claim = _claim(
        reconciliation={"status": "CORRECTED", "value": "副教授（非教授）",
                        "rationale": "独立复核研招页职称字段，纠正为副教授",
                        "reconciled_at": "2026-09-02"})
    assert not _errors(_check(claim))


def test_pass_conflict_valid():
    claim = _claim(
        initial={"value": "助理教授", "source_refs": ["[[source]]"]},
        independent={"value": "研究员（专职）", "source_refs": ["[[source]]"],
                     "search_scope": ["校研招页", "NDSL lab 页"],
                     "searched_at": "2026-09-02"},
        reconciliation={"status": "CONFLICT", "value": "",
                        "rationale": "研招页与 lab 页职称冲突，保留双方待消解",
                        "reconciled_at": "2026-09-02"})
    assert not _errors(_check(claim))


def test_pass_unresolved_valid_with_empty_source_refs():
    claim = _claim(
        initial={"value": "未知", "source_refs": []},
        independent={"value": "", "source_refs": [],
                     "search_scope": ["研究生院发布面", "学院官网"],
                     "searched_at": "2026-09-02"},
        reconciliation={"status": "UNRESOLVED", "value": "",
                        "rationale": "2027 规则尚未发布，未找到可支撑证据",
                        "reconciled_at": "2026-09-02"})
    assert not _errors(_check(claim))


# FAIL: structural errors ---------------------------------------------------

def test_fail_illegal_status():
    claim = _claim()
    claim["reconciliation"]["status"] = "VERIFIED"
    findings = _check(claim)
    assert "VER018" in _rules(findings)


def test_fail_missing_claim_id():
    claim = _claim()
    del claim["claim_id"]
    assert "VER007" in _rules(_check(claim))


def test_fail_corrected_without_preserved_initial_value():
    claim = _claim(
        initial={"value": "", "source_refs": ["[[source]]"]},
        reconciliation={"status": "CORRECTED", "value": "副教授",
                        "rationale": "纠正职称",
                        "reconciled_at": "2026-09-02"})
    assert "VER022" in _rules(_check(claim))


def test_fail_conflict_missing_competing_evidence():
    claim = _claim(
        initial={"value": "教授", "source_refs": ["[[source]]"]},
        independent={"value": "", "source_refs": [],
                     "search_scope": ["校方页"], "searched_at": "2026-09-02"},
        reconciliation={"status": "CONFLICT", "value": "",
                        "rationale": "冲突", "reconciled_at": "2026-09-02"})
    assert "VER023" in _rules(_check(claim))


def test_fail_unresolved_without_search_scope():
    claim = _claim(
        independent={"value": "", "source_refs": [],
                     "search_scope": [], "searched_at": "2026-09-02"},
        reconciliation={"status": "UNRESOLVED", "value": "",
                        "rationale": "未找到", "reconciled_at": "2026-09-02"})
    assert "VER016" in _rules(_check(claim))


def test_fail_unresolved_without_searched_at():
    claim = _claim(
        independent={"value": "", "source_refs": [],
                     "search_scope": ["研招网"], "searched_at": ""},
        reconciliation={"status": "UNRESOLVED", "value": "",
                        "rationale": "未找到", "reconciled_at": "2026-09-02"})
    assert "VER017" in _rules(_check(claim))


def test_fail_malformed_source_refs_dangling():
    claim = _claim()
    claim["initial"]["source_refs"] = ["[[nonexistent-ev]]"]
    findings = _check(claim)
    assert "VER013" in _rules(findings)


def test_fail_source_refs_not_a_list():
    claim = _claim()
    claim["initial"]["source_refs"] = "[[source]]"
    assert "VER012" in _rules(_check(claim))


def test_fail_contract_version_wrong():
    src = _ev()
    log = _log(verification_contract_version=2)
    assert "VER001" in _rules(check_verification_contract(log, _index(src, log)))


def test_fail_block_scope_illegal():
    claim = _claim()
    src = _ev()
    log = _log_with(claim)
    log.data["verification_contract"]["scope"] = "ALL_FIELDS"
    assert "VER004" in _rules(check_verification_contract(log, _index(src, log)))


def test_fail_duplicate_claim_id():
    src = _ev()
    log = _log(verification_contract={"version": 1, "scope": "HIGH_IMPACT_ONLY",
                                      "claims": [_claim(), _claim()]})
    assert "VER008" in _rules(check_verification_contract(log, _index(src, log)))


# legacy & template compatibility -------------------------------------------

def test_legacy_log_without_contract_is_warning_only():
    src = _ev()
    data = {"type": "deep-dive-log", "advisor": "[[测试导师]]",
            "baseline_head": "a" * 40, "assessed_at": "2026-08-29",
            "deep_dive_contract_version": 1, "canonical_state": False,
            "target_application_cycle": "2027", "profile_version": 2, "axes": {}}
    log = _doc(data, "08-Logs/2026-08-29_测试大学_测试导师_Deep_Dive.md")
    findings = check_verification_contract(log, _index(src, log))
    assert "VER_LEGACY_LOG_NO_CONTRACT" in _rules(findings)
    assert not _errors(findings)


def test_template_with_blank_verification_is_legal():
    # Deep Dive Log template keeps skeleton (version/scope structural) but
    # leaves version marker blank and claims empty; check_template_v12 must not
    # flag it.
    required_axes = ("identity", "admission_applicability", "current_research_identity",
                     "formal_area_mapping", "funding_projects", "platform_access",
                     "mentoring", "graduation_rules", "fit_and_score", "strategy")
    axes = {axis: {"state": None, "checked_at": None, "evidence": [],
                   "note": None, "next_check": None} for axis in required_axes}
    data = {"type": "deep-dive-log", "advisor": None, "baseline_head": None,
            "assessed_at": None, "deep_dive_contract_version": 1,
            "verification_contract_version": None, "canonical_state": False,
            "target_application_cycle": None, "profile_version": None,
            "verification_contract": {"version": 1, "scope": "HIGH_IMPACT_ONLY",
                                      "claims": []},
            "axes": axes}
    log = _doc(data, "90-Templates/深度调查日志模板.md")
    assert not [f for f in check_deep_dive_log(log, _index())
                if f.severity == Severity.ERROR]
    assert "TPL_V12_003" not in _rules(check_template_v12(log))


def test_template_with_fake_verification_claims_is_rejected():
    data = {"type": "deep-dive-log", "advisor": None, "baseline_head": None,
            "assessed_at": None, "deep_dive_contract_version": 1,
            "verification_contract_version": 1, "canonical_state": False,
            "target_application_cycle": None, "profile_version": None,
            "verification_contract": {"version": 1, "scope": "HIGH_IMPACT_ONLY",
                                      "claims": [_claim()]},
            "axes": {}}
    log = _doc(data, "90-Templates/深度调查日志模板.md")
    assert "TPL_V12_003" in _rules(check_template_v12(log))


# staged gate ---------------------------------------------------------------

def _staged_log_content(advisor_name="测试导师", with_ver=True):
    axes = {}
    data = {"type": "deep-dive-log", "advisor": f"[[{advisor_name}]]",
            "baseline_head": "a" * 40, "assessed_at": "2026-09-02",
            "deep_dive_contract_version": 1, "canonical_state": False,
            "target_application_cycle": "2027", "profile_version": 2, "axes": axes}
    if with_ver:
        data["verification_contract_version"] = 1
        data["verification_contract"] = {"version": 1, "scope": "HIGH_IMPACT_ONLY",
                                         "claims": []}
    return "---\n" + yaml.safe_dump(data, allow_unicode=True, sort_keys=False) + "---\n"


def test_staged_new_deep_dive_log_requires_verification_contract(git_repo_root):
    repo = git_repo_root
    path = "08-Logs/2026-09-02_测试大学_测试导师_Deep_Dive.md"
    write_file(repo, path, _staged_log_content(with_ver=False))
    git_stage(repo, path)
    rules = _rules(run_staged(Options(repo=repo, staged=True)))
    assert "VER_STAGED_NEW_LOG_NO_CONTRACT" in rules


def test_staged_new_deep_dive_log_with_contract_passes(git_repo_root):
    repo = git_repo_root
    path = "08-Logs/2026-09-02_测试大学_测试导师_Deep_Dive.md"
    write_file(repo, path, _staged_log_content(with_ver=True))
    git_stage(repo, path)
    rules = _rules(run_staged(Options(repo=repo, staged=True)))
    assert "VER_STAGED_NEW_LOG_NO_CONTRACT" not in rules
    assert "DD_STAGED_TYPE" not in rules


# Hardening: CONFIRMED / CORRECTED / CONFLICT evidence gates (VER025) --------

def _fail_side_refs(status, side, other_side_refs):
    """Build a claim where `side` has a value but empty source_refs."""
    initial = {"value": "A", "source_refs": ["[[source]]"]}
    independent = {"value": "B", "source_refs": ["[[source]]"],
                   "search_scope": ["scope"], "searched_at": "2026-09-02"}
    target = initial if side == "initial" else independent
    other = independent if side == "initial" else initial
    target["source_refs"] = []
    other["source_refs"] = other_side_refs
    rec = {"status": status, "value": "result", "rationale": "r",
           "reconciled_at": "2026-09-02"}
    return _claim(initial=initial, independent=independent, reconciliation=rec)


def test_fail_confirmed_initial_refs_empty():
    claim = _fail_side_refs("CONFIRMED", "initial", ["[[source]]"])
    findings = _check(claim)
    assert "VER025" in _rules(findings)


def test_fail_confirmed_independent_refs_empty():
    claim = _fail_side_refs("CONFIRMED", "independent", ["[[source]]"])
    findings = _check(claim)
    assert "VER025" in _rules(findings)


def test_fail_corrected_initial_refs_empty():
    claim = _fail_side_refs("CORRECTED", "initial", ["[[source]]"])
    findings = _check(claim)
    assert "VER025" in _rules(findings)


def test_fail_corrected_independent_refs_empty():
    claim = _fail_side_refs("CORRECTED", "independent", ["[[source]]"])
    findings = _check(claim)
    assert "VER025" in _rules(findings)


def test_fail_conflict_initial_value_but_refs_empty():
    # Test A from audit: both sides have non-blank values but BOTH refs empty.
    initial = {"value": "教授", "source_refs": []}
    independent = {"value": "研究员", "source_refs": [],
                   "search_scope": ["校方页"], "searched_at": "2026-09-02"}
    rec = {"status": "CONFLICT", "value": "",
           "rationale": "两来源冲突保留", "reconciled_at": "2026-09-02"}
    findings = _check(_claim(initial=initial, independent=independent,
                             reconciliation=rec))
    assert "VER025" in _rules(findings)


def test_fail_conflict_independent_value_but_refs_empty():
    # Test B from audit: initial has refs, independent value-only -> FAIL.
    initial = {"value": "教授", "source_refs": ["[[source]]"]}
    independent = {"value": "研究员", "source_refs": [],
                   "search_scope": ["校方页"], "searched_at": "2026-09-02"}
    rec = {"status": "CONFLICT", "value": "",
           "rationale": "两来源冲突保留", "reconciled_at": "2026-09-02"}
    findings = _check(_claim(initial=initial, independent=independent,
                             reconciliation=rec))
    assert "VER025" in _rules(findings)


def test_fail_conflict_initial_value_but_refs_empty_other_side_valid():
    # Mirror of Test B: initial value-only, independent has refs -> FAIL.
    initial = {"value": "教授", "source_refs": []}
    independent = {"value": "研究员", "source_refs": ["[[source]]"],
                   "search_scope": ["校方页"], "searched_at": "2026-09-02"}
    rec = {"status": "CONFLICT", "value": "",
           "rationale": "两来源冲突保留", "reconciled_at": "2026-09-02"}
    findings = _check(_claim(initial=initial, independent=independent,
                             reconciliation=rec))
    assert "VER025" in _rules(findings)


def test_pass_conflict_both_values_and_valid_refs():
    # Both competing sides present with values AND resolvable refs -> PASS.
    claim = _claim(
        initial={"value": "助理教授", "source_refs": ["[[source]]"]},
        independent={"value": "研究员（专职）", "source_refs": ["[[source]]"],
                     "search_scope": ["校研招页", "NDSL lab 页"],
                     "searched_at": "2026-09-02"},
        reconciliation={"status": "CONFLICT", "value": "",
                        "rationale": "研招页与 lab 页职称冲突，保留双方待消解",
                        "reconciled_at": "2026-09-02"})
    assert not _errors(_check(claim))


def test_pass_unresolved_independent_refs_empty_with_audit_fields():
    # Real "searched but not found" stays legal: empty independent refs is OK
    # as long as search_scope + searched_at + rationale exist.
    claim = _claim(
        initial={"value": "未知", "source_refs": ["[[source]]"]},
        independent={"value": "", "source_refs": [],
                     "search_scope": ["研究生院发布面", "学院官网"],
                     "searched_at": "2026-09-02"},
        reconciliation={"status": "UNRESOLVED", "value": "",
                        "rationale": "2027 规则尚未发布，未找到可支撑证据",
                        "reconciled_at": "2026-09-02"})
    assert not _errors(_check(claim))


# Hardening: staged gate is STRUCTURE-first, not filename-dependent ---------

def _staged_log_at(repo, path, with_ver=True, doc_type="deep-dive-log"):
    axes = {}
    data = {"type": doc_type, "advisor": "[[测试导师]]",
            "baseline_head": "a" * 40, "assessed_at": "2026-09-02",
            "deep_dive_contract_version": 1, "canonical_state": False,
            "target_application_cycle": "2027", "profile_version": 2, "axes": axes}
    if with_ver:
        data["verification_contract_version"] = 1
        data["verification_contract"] = {"version": 1, "scope": "HIGH_IMPACT_ONLY",
                                         "claims": []}
    write_file(repo, path, "---\n" + yaml.safe_dump(data, allow_unicode=True,
                                                    sort_keys=False) + "---\n")
    git_stage(repo, path)


def test_staged_nonstandard_filename_missing_contract_is_error(git_repo_root):
    # A deep-dive-log with a NON-standard filename (no `_Deep_Dive.md`) must
    # still hit the Verification Contract staged gate (STRUCTURE FIRST).
    repo = git_repo_root
    path = "08-Logs/2026-09-02_测试大学_测试导师_Independent_Verification.md"
    _staged_log_at(repo, path, with_ver=False)
    rules = _rules(run_staged(Options(repo=repo, staged=True)))
    assert "VER_STAGED_NEW_LOG_NO_CONTRACT" in rules


def test_staged_nonstandard_filename_with_contract_passes(git_repo_root):
    repo = git_repo_root
    path = "08-Logs/2026-09-02_测试大学_测试导师_Independent_Verification.md"
    _staged_log_at(repo, path, with_ver=True)
    rules = _rules(run_staged(Options(repo=repo, staged=True)))
    assert "VER_STAGED_NEW_LOG_NO_CONTRACT" not in rules
    assert "DD_STAGED_TYPE" not in rules


def test_staged_ordinary_log_not_mistaken_for_deep_dive(git_repo_root):
    # Ordinary 08-Logs/ markdown (e.g. 变更日志.md) must NOT be forced through
    # Deep Dive gates: no type -> no VER/DD staged error.
    repo = git_repo_root
    path = "08-Logs/变更日志.md"
    write_file(repo, path, "---\ntype: changelog\nlast_updated: 2026-09-02\n"
                           "tags: [phdscout/log]\n---\n# 变更日志\n")
    git_stage(repo, path)
    rules = _rules(run_staged(Options(repo=repo, staged=True)))
    assert "VER_STAGED_NEW_LOG_NO_CONTRACT" not in rules
    assert "DD_STAGED_TYPE" not in rules


def test_staged_dd_filename_without_type_still_rejected(git_repo_root):
    # Legacy filename fallback preserved: `*_Deep_Dive.md` WITHOUT
    # type: deep-dive-log still fails DD_STAGED_TYPE.
    repo = git_repo_root
    path = "08-Logs/2026-09-02_测试大学_测试导师_Deep_Dive.md"
    _staged_log_at(repo, path, with_ver=True, doc_type="evidence")
    rules = _rules(run_staged(Options(repo=repo, staged=True)))
    assert "DD_STAGED_TYPE" in rules
