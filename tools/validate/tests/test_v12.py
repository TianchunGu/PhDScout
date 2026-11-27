"""Governance V1.2 Phase 2B regression coverage."""

from __future__ import annotations

import subprocess

import pytest
import yaml

from phdscout_validate.frontmatter import load_frontmatter_text
from phdscout_validate.links import LinkIndex
from phdscout_validate.model import Options, Severity
from phdscout_validate.runner import run_full, run_staged
from phdscout_validate.v12 import (
    DD_REQUIRED_AXES,
    check_comparison,
    check_completion_consistency,
    check_deep_dive_log,
    check_evidence_v12,
    check_legacy_comparisons,
    check_template_v12,
    deep_dive_terminal,
)

from .conftest import VALID_ADVISOR, VALID_EVIDENCE, git_stage, write_file


def _doc(data, path, body="# body\n"):
    text = "---\n" + yaml.safe_dump(data, allow_unicode=True, sort_keys=False) + "---\n" + body
    return load_frontmatter_text(text, path, path)


def _index(*docs):
    items = list(docs)
    if not any(doc.relpath == "05-Evidence/source.md" for doc in items):
        items.append(_source())
    return LinkIndex({doc.relpath: doc for doc in items})


def _advisor(*, complete=False):
    return _doc({"type": "advisor", "name": "测试导师",
                 "investigation_status": "COMPLETE" if complete else "PARTIAL"},
                "03-Advisors/测试导师.md")


def _source(path="05-Evidence/source.md", cycle="2027"):
    return _doc({"type": "evidence", "evidence_mode": "SOURCE",
                 "admission_cycle": cycle}, path)


def _axes(state="SUPPORTED"):
    evidence = ["[[source]]"] if state in {
        "SUPPORTED", "SCOPED_NEGATIVE", "UNRESOLVED_AFTER_SEARCH",
        "BLOCKED_WITH_FALLBACK",
    } else []
    return {axis: {"state": state, "checked_at": "2026-08-29", "evidence": evidence.copy(),
                   "note": "ok", "next_check": ""}
            for axis in DD_REQUIRED_AXES}


def _deep_dive(**overrides):
    data = {"type": "deep-dive-log", "advisor": "[[测试导师]]",
            "baseline_head": "a" * 40, "assessed_at": "2026-08-29",
            "deep_dive_contract_version": 1, "canonical_state": False,
            "target_application_cycle": "2027", "profile_version": 2,
            "verification_contract_version": 1,
            "verification_contract": {"version": 1, "scope": "HIGH_IMPACT_ONLY",
                                      "claims": []},
            "axes": _axes()}
    data.update(overrides)
    return _doc(data, "08-Logs/2026-08-29_测试导师_Deep_Dive.md")


def _evidence_with(name, rows, *, mode="SOURCE", **extra):
    data = {"type": "evidence", "evidence_mode": mode, name: rows}
    data.update(extra)
    return _doc(data, "05-Evidence/ledger.md")


def _comparison(**overrides):
    data = {"type": "comparison", "subjects": ["[[测试导师]]"],
            "as_of": "2026-08-29", "baseline_head": "b" * 40,
            "profile_version": 2, "source_refs": [], "canonical_state": False}
    data.update(overrides)
    return _doc(data, "06-Comparisons/new.md")


def _rules(findings):
    return {finding.rule_id for finding in findings}


# Deep Dive / completion contract ------------------------------------------------

def test_dd_valid_terminal_contract():
    advisor = _advisor()
    log = _deep_dive()
    assert deep_dive_terminal(log)
    assert not [f for f in check_deep_dive_log(log, _index(advisor))
                if f.severity == Severity.ERROR]


def test_dd_missing_axis_and_illegal_state():
    axes = _axes()
    axes.pop("strategy")
    axes["identity"]["state"] = "DONE"
    findings = check_deep_dive_log(_deep_dive(axes=axes), _index(_advisor()))
    assert {"DD008", "DD012"} <= _rules(findings)


def test_dd_unresolved_requires_note_and_next_check():
    axes = _axes()
    axes["identity"].update(state="UNRESOLVED_AFTER_SEARCH", note="", next_check="")
    findings = check_deep_dive_log(_deep_dive(axes=axes), _index(_advisor()))
    assert {"DD016", "DD017"} <= _rules(findings)


def test_dd_supported_requires_nonempty_evidence():
    axes = _axes()
    axes["identity"]["evidence"] = []
    findings = check_deep_dive_log(_deep_dive(axes=axes), _index(_advisor()))
    assert "DD019" in _rules(findings)


def test_dd_not_applicable_without_evidence_but_with_note_is_valid():
    axes = _axes()
    axes["platform_access"].update(state="NOT_APPLICABLE", evidence=[], note="目标不涉及平台资源")
    findings = check_deep_dive_log(_deep_dive(axes=axes), _index(_advisor()))
    platform_findings = [f for f in findings if f.field and f.field.startswith("axes.platform_access")]
    assert not [f for f in platform_findings if f.severity == Severity.ERROR]


def test_dd_not_applicable_requires_note():
    axes = _axes()
    axes["platform_access"].update(state="NOT_APPLICABLE", evidence=[], note="")
    findings = check_deep_dive_log(_deep_dive(axes=axes), _index(_advisor()))
    assert "DD020" in _rules(findings)


def test_dd_conditional_present_is_validated_but_absent_is_legal():
    base = _deep_dive()
    assert "DD008" not in _rules(check_deep_dive_log(base, _index(_advisor())))
    axes = _axes()
    axes["publication_type"] = {"state": "BAD", "checked_at": "2026-08-29",
                                 "evidence": [], "note": "", "next_check": ""}
    assert "DD012" in _rules(check_deep_dive_log(_deep_dive(axes=axes), _index(_advisor())))


def test_completion_consistency_legacy_and_mismatches():
    complete = _advisor(complete=True)
    idx = _index(complete)
    findings = check_completion_consistency({complete.relpath: complete}, idx)
    assert "DD_LEGACY_COMPLETE_MISSING_CONTRACT" in _rules(findings)
    assert not [f for f in findings if f.severity == Severity.ERROR]

    nonterminal = _deep_dive(axes=_axes("PARTIAL"))
    docs = {x.relpath: x for x in (complete, nonterminal)}
    findings = check_completion_consistency(docs, _index(*docs.values()))
    assert "DD_COMPLETE_NONTERMINAL" in _rules(findings)

    partial = _advisor(complete=False)
    terminal = _deep_dive()
    docs = {x.relpath: x for x in (partial, terminal)}
    findings = check_completion_consistency(docs, _index(*docs.values()))
    assert "DD_TERMINAL_ADVISOR_NOT_COMPLETE" in _rules(findings)


def test_dd_sot_checks_yaml_not_body():
    bad = _deep_dive(score_total=68)
    assert "SOT001" in _rules(check_deep_dive_log(bad, _index(_advisor())))
    body_only = _doc(_deep_dive().data, "08-Logs/body.md", "# score=68\n")
    assert "SOT001" not in _rules(check_deep_dive_log(body_only, _index(_advisor())))


# Evidence mode / generic source refs -------------------------------------------

def test_evidence_mode_source_and_synthesis_valid():
    source = _source()
    synthesis = _evidence_with("publication_ledger", [{"title": "p", "year": 2026,
        "venue": "v", "publication_type": "MAIN_FULL", "pages": "1-10",
        "source_refs": ["[[source]]"]}], mode="SYNTHESIS")
    assert not [f for f in check_evidence_v12(source, _index(source)) if f.severity == Severity.ERROR]
    assert not [f for f in check_evidence_v12(synthesis, _index(source, synthesis)) if f.severity == Severity.ERROR]


def test_evidence_mode_legacy_warning_and_synthesis_direct_source_error():
    legacy = _doc({"type": "evidence"}, "05-Evidence/legacy.md")
    assert "EVID_V12_MODE_MISSING" in _rules(check_evidence_v12(legacy, _index(legacy)))
    synthesis_source = _doc({"type": "evidence", "evidence_mode": "SYNTHESIS"},
                            "05-Evidence/synth-source.md")
    consumer = _evidence_with("publication_ledger", [{"publication_type": "PREPRINT",
        "source_refs": ["[[synth-source]]"]}], mode="SYNTHESIS")
    assert "LEDGER005" in _rules(check_evidence_v12(consumer, _index(synthesis_source, consumer)))


# Admission ledger --------------------------------------------------------------

def _admission_route(**overrides):
    row = {"unit": "u", "program": "0812", "degree_type": "ACADEMIC_DOCTOR",
           "route_status": "NOT_VERIFIED", "personal_listing_status": "NOT_VERIFIED",
           "personal_quota_status": "UNRESOLVED", "source_refs": []}
    row.update(overrides)
    return row


def _admission(routes, *, mode="SOURCE", cycle="2027", refs=None):
    ledger = {"target_cycle": "2027", "reference_cycle": "2026",
              "directory_status": "PUBLISHED", "source_refs": refs or [], "routes": routes}
    return _evidence_with("admission_ledger", ledger, mode=mode, admission_cycle=cycle)


def test_admission_multiple_routes_valid_and_invalid_degree():
    doc = _admission([_admission_route(), _admission_route(degree_type="ENGINEERING_DOCTOR")])
    assert "ADM007" not in _rules(check_evidence_v12(doc, _index(doc)))
    bad = _admission([_admission_route(degree_type="PROFESSIONAL_DOCTOR")])
    assert "ADM007" in _rules(check_evidence_v12(bad, _index(bad)))


def test_admission_confirmation_requires_target_cycle_source():
    old = _admission([_admission_route(route_status="CONFIRMED")], cycle="2026")
    assert "ADM011" in _rules(check_evidence_v12(old, _index(old)))
    current = _admission([_admission_route(route_status="CONFIRMED")], cycle="2027")
    assert "ADM011" not in _rules(check_evidence_v12(current, _index(current)))


def test_admission_top_level_target_cycle_source_cannot_support_route_confirmation():
    top = _source("05-Evidence/top.md", "2027")
    route = _source("05-Evidence/route.md", "2026")
    consumer = _admission(
        [_admission_route(route_status="CONFIRMED", source_refs=["[[route]]"])],
        mode="SYNTHESIS", refs=["[[top]]"],
    )
    findings = check_evidence_v12(consumer, _index(top, route, consumer))
    assert "ADM011" in _rules(findings)


def test_admission_route_target_cycle_source_supports_route_confirmation():
    top = _source("05-Evidence/top.md", "2026")
    route = _source("05-Evidence/route.md", "2027")
    consumer = _admission(
        [_admission_route(route_status="CONFIRMED", source_refs=["[[route]]"])],
        mode="SYNTHESIS", refs=["[[top]]"],
    )
    findings = check_evidence_v12(consumer, _index(top, route, consumer))
    assert "ADM011" not in _rules(findings)


# Project / mentoring / publication / platform ---------------------------------

def _row_findings(name, row):
    doc = _evidence_with(name, [row])
    return check_evidence_v12(doc, _index(doc))


def test_generic_ledger_rejects_dict_rows_wrapper():
    row = {"name": "p", "role": "PI", "listing_state": "PAGE_LISTED_ONGOING",
           "start_date": "2026-01-01", "end_date": "", "currentness": "UNKNOWN",
           "as_of": "2026-08-29", "source_refs": []}
    wrapped = _evidence_with("project_ledger", {"rows": [row]})
    assert "LEDGER007" in _rules(check_evidence_v12(wrapped, _index(wrapped)))
    assert "LEDGER007" not in _rules(_row_findings("project_ledger", row))


def test_project_currentness_rules():
    base = {"name": "p", "role": "PI", "listing_state": "PAGE_LISTED_ONGOING",
            "start_date": "2025-01-01", "end_date": "2025-12-31",
            "as_of": "2026-08-29", "source_refs": []}
    assert "PRJ005" in _rules(_row_findings("project_ledger", {**base, "currentness": "DATE_VERIFIED_CURRENT"}))
    assert not ({"PRJ006", "PRJ007"} & _rules(_row_findings(
        "project_ledger", {**base, "currentness": "DATE_EXPIRED_BUT_PAGE_LISTED"})))
    assert "PRJ008" in _rules(_row_findings(
        "project_ledger", {**base, "currentness": "DATE_UNKNOWN_PAGE_LISTED"}))


@pytest.mark.parametrize("relation", ["PRIMARY", "LAB_ROSTER_ONLY"])
def test_mentoring_valid_relations(relation):
    row = {"person": "学生", "count": None, "degree": "PHD", "student_state": "CURRENT",
           "relation": relation, "outcome": "", "source_refs": []}
    assert not ({"MENT003", "MENT004", "MENT005"} & _rules(_row_findings("mentoring_ledger", row)))


@pytest.mark.parametrize("row,rule", [
    ({"count": 0, "relation": "PRIMARY", "source_refs": []}, "MENT005"),
    ({"person": "", "count": None, "relation": "PRIMARY", "source_refs": []}, "MENT004"),
])
def test_mentoring_invalid_person_count(row, rule):
    assert rule in _rules(_row_findings("mentoring_ledger", row))


@pytest.mark.parametrize("kind", ["MAIN_FULL", "POSTER", "PREPRINT"])
def test_publication_frozen_types_valid(kind):
    row = {"title": "p", "year": "2026", "venue": "v", "publication_type": kind,
           "pages": "", "source_refs": []}
    assert "PUB001" not in _rules(_row_findings("publication_ledger", row))


def test_publication_ambiguous_type_invalid():
    assert "PUB001" in _rules(_row_findings("publication_ledger",
        {"publication_type": "conference", "source_refs": []}))


def test_platform_attribution_rules():
    valid = {"resource": "GPU", "scope": "PAPER_EXPERIMENT", "relation": "ACCESS",
             "currentness": "HISTORICAL", "source_refs": []}
    assert not ({"PLAT002", "PLAT004", "PLAT005"} & _rules(_row_findings("platform_ledger", valid)))
    assert "PLAT004" in _rules(_row_findings("platform_ledger", {**valid, "relation": "OWNERSHIP"}))
    assert "PLAT005" in _rules(_row_findings("platform_ledger", {**valid, "scope": "LAB", "relation": "PERSONAL_QUOTA"}))
    assert "PLAT003" in _rules(_row_findings("platform_ledger", {**valid, "currentness": "HISTORICAL_ACCESS"}))


# Comparison / template / staged semantics --------------------------------------

def test_comparison_valid_and_negative_cases():
    advisor = _advisor()
    valid = _comparison()
    assert not [f for f in check_comparison(valid, _index(advisor)) if f.severity == Severity.ERROR]
    assert "CMP007" in _rules(check_comparison(_comparison(canonical_state=True), _index(advisor)))
    assert "CMP003" in _rules(check_comparison(_comparison(subjects=[]), _index(advisor)))
    assert "SOT001" in _rules(check_comparison(_comparison(priority="P1"), _index(advisor)))


def test_legacy_comparison_warning():
    legacy = _doc({"title": "legacy"}, "06-Comparisons/legacy.md")
    assert "CMP_LEGACY_CONTRACT_MISSING" in _rules(check_legacy_comparisons([legacy]))


def test_nested_contact_preparation_comparison_full_and_staged(git_repo_root):
    repo = git_repo_root
    path = "09-Contacts/测试大学/测试导师/2026-08-29_测试大学_测试导师_交流准备.md"
    valid = _comparison()
    write_file(repo, path, "---\n" + yaml.safe_dump(valid.data, allow_unicode=True) + "---\n# 准备\n")
    git_stage(repo, path)
    for run in (run_full, run_staged):
        assert not any(f.path == path and f.severity == Severity.ERROR
                       for f in run(Options(repo=repo)))
    invalid = _comparison(canonical_state=True)
    write_file(repo, path, "---\n" + yaml.safe_dump(invalid.data, allow_unicode=True) + "---\n# 准备\n")
    git_stage(repo, path)
    for run in (run_full, run_staged):
        assert any(f.path == path and f.rule_id == "CMP007"
                   for f in run(Options(repo=repo)))


def test_templates_allow_blank_business_placeholders():
    blank_axes = _axes("")
    for row in blank_axes.values():
        row["checked_at"] = ""
        row["note"] = ""
    dd = _deep_dive(advisor=None, baseline_head=None, assessed_at=None,
                    target_application_cycle=None, profile_version=None, axes=blank_axes,
                    verification_contract_version=None,
                    verification_contract={"version": 1, "scope": "HIGH_IMPACT_ONLY",
                                           "claims": []})
    dd.relpath = "90-Templates/深度调查日志模板.md"
    cmp_doc = _comparison(subjects=[], as_of=None, baseline_head=None, profile_version=None)
    cmp_doc.relpath = "90-Templates/比较报告模板.md"
    assert not [f for f in check_deep_dive_log(dd, _index()) + check_template_v12(dd)
                if f.severity == Severity.ERROR]
    assert not [f for f in check_comparison(cmp_doc, _index()) + check_template_v12(cmp_doc)
                if f.severity == Severity.ERROR]


def test_template_fake_default_still_rejected():
    dd = _deep_dive(advisor="[[测试导师]]")
    dd.relpath = "90-Templates/深度调查日志模板.md"
    assert "TPL_V12_003" in _rules(check_template_v12(dd))


def test_staged_new_evidence_missing_mode_and_comparison_missing_type(git_repo_root):
    repo = git_repo_root
    write_file(repo, "05-Evidence/new.md", VALID_EVIDENCE)
    write_file(repo, "06-Comparisons/new.md", "---\ntitle: new\n---\n# new\n")
    git_stage(repo, "05-Evidence/new.md", "06-Comparisons/new.md")
    rules = _rules(run_staged(Options(repo=repo, staged=True)))
    assert {"EVID_STAGED_MODE", "CMP_STAGED_TYPE"} <= rules


def test_staged_new_complete_cannot_be_rescued_by_untracked_log(git_repo_root):
    repo = git_repo_root
    content = VALID_ADVISOR.replace("name: \"测试导师\"", "name: \"新增导师\"") \
        .replace("investigation_status:", "investigation_status: COMPLETE")
    write_file(repo, "03-Advisors/新增导师.md", content)
    untracked = _deep_dive(advisor="[[新增导师]]")
    write_file(repo, "08-Logs/untracked.md", "---\n" + yaml.safe_dump(untracked.data,
               allow_unicode=True, sort_keys=False) + "---\n")
    git_stage(repo, "03-Advisors/新增导师.md")
    assert "DD_STAGED_COMPLETE_CONTRACT" in _rules(run_staged(Options(repo=repo, staged=True)))


def test_staged_new_complete_with_terminal_index_log_passes(git_repo_root):
    repo = git_repo_root
    content = VALID_ADVISOR.replace("name: \"测试导师\"", "name: \"新增导师\"") \
        .replace("investigation_status:", "investigation_status: COMPLETE")
    write_file(repo, "03-Advisors/新增导师.md", content)
    log = _deep_dive(advisor="[[新增导师]]")
    write_file(repo, "08-Logs/new.md", "---\n" + yaml.safe_dump(log.data,
               allow_unicode=True, sort_keys=False) + "---\n")
    evidence = VALID_EVIDENCE.replace("type: evidence\n", "type: evidence\nevidence_mode: SOURCE\n") \
        .replace("[[测试导师]]", "[[新增导师]]")
    write_file(repo, "05-Evidence/source.md", evidence)
    git_stage(repo, "03-Advisors/新增导师.md", "05-Evidence/source.md", "08-Logs/new.md")
    dd_findings = [f for f in run_staged(Options(repo=repo, staged=True))
                   if f.rule_id.startswith("DD")]
    assert not [f for f in dd_findings if f.severity == Severity.ERROR]


def test_staged_new_deep_dive_filename_missing_type_is_error(git_repo_root):
    repo = git_repo_root
    path = "08-Logs/2026-08-30_测试大学_测试导师_Deep_Dive.md"
    write_file(repo, path, '---\nadvisor: "[[测试导师]]"\n---\n# invalid\n')
    git_stage(repo, path)
    assert "DD_STAGED_TYPE" in _rules(run_staged(Options(repo=repo, staged=True)))


def test_staged_new_typed_deep_dive_filename_passes_type_gate(git_repo_root):
    repo = git_repo_root
    path = "08-Logs/2026-08-30_测试大学_测试导师_Deep_Dive.md"
    log = _deep_dive(assessed_at="2026-08-30")
    write_file(repo, path, "---\n" + yaml.safe_dump(log.data,
               allow_unicode=True, sort_keys=False) + "---\n")
    evidence = VALID_EVIDENCE.replace("type: evidence\n", "type: evidence\nevidence_mode: SOURCE\n")
    write_file(repo, "05-Evidence/source.md", evidence)
    git_stage(repo, "05-Evidence/source.md", path)
    assert "DD_STAGED_TYPE" not in _rules(run_staged(Options(repo=repo, staged=True)))
