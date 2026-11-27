"""Evidence / School / Decision / Regional / Template / Contact rule tests."""

from __future__ import annotations

import pytest

from phdscout_validate.frontmatter import load_frontmatter_text
from phdscout_validate.links import LinkIndex
from phdscout_validate.model import Severity
from phdscout_validate.rules import (
    check_decision,
    check_evidence,
    check_regional_scan,
    check_school,
    check_template,
)

from .conftest import (
    VALID_EVIDENCE,
    VALID_NONSTATUS_DECISION,
    VALID_REGIONAL,
    VALID_SCHOOL,
    VALID_STATUS_DECISION,
    build_repo,
    write_file,
)


def _load(text, relpath="f.md"):
    return load_frontmatter_text(text, relpath, relpath)


def _idx(repo):
    from phdscout_validate.frontmatter import load_all_markdown
    docs = load_all_markdown(repo, [
        "00-Home", "01-Profile", "02-Schools", "03-Advisors",
        "04-Research-Areas", "05-Evidence", "06-Comparisons",
        "07-Decisions", "08-Logs", "09-Contacts", "90-Templates", "99-System",
    ])
    by_rel = {d.relpath: d for d in docs if d.has_frontmatter}
    return LinkIndex(by_rel)


def test_school_index_resolves_category_and_region_with_legacy_root(tmp_path):
    repo = build_repo(tmp_path)
    nested = "02-Schools/985高校/四川省/新学校.md"
    write_file(repo, nested, VALID_SCHOOL.replace("测试大学", "新学校"))
    index = _idx(repo)
    assert index.resolve("[[02-Schools/985高校/四川省/新学校]]", type_filter="school").path == nested
    assert index.resolve("[[02-Schools/测试大学]]", type_filter="school").ok


# ---------------------------------------------------------------------------
# Evidence
# ---------------------------------------------------------------------------

def test_valid_evidence_no_errors(tmp_path):
    repo = build_repo(tmp_path)
    doc = _load(VALID_EVIDENCE, "05-Evidence/e.md")
    findings = check_evidence(doc, _idx(repo))
    assert [f for f in findings if f.severity == Severity.ERROR] == []


@pytest.mark.parametrize("mode", ["SOURCE", "SYNTHESIS"])
@pytest.mark.parametrize("cycle", ["", "''"])
def test_evidence_explicit_blank_applicability_is_not_missing(mode, cycle):
    """Non-admission sources and syntheses may leave applicability unknown."""
    text = (VALID_EVIDENCE
            .replace("type: evidence", f"type: evidence\nevidence_mode: {mode}")
            .replace("currentness:", "currentness: HISTORICAL")
            .replace("web_audit_status:", "web_audit_status: UNKNOWN")
            .replace("admission_cycle:", f"admission_cycle: {cycle}"))
    findings = check_evidence(_load(text, "05-Evidence/e.md"), LinkIndex({}))
    assert not any(f.rule_id == "EVID_V11_METADATA_MISSING" for f in findings)


@pytest.mark.parametrize("field,line", [
    ("currentness", "currentness:"),
    ("admission_cycle", "admission_cycle:"),
    ("applies_to_programs", "applies_to_programs: []"),
    ("applies_to_units", "applies_to_units: []"),
    ("conflicts_with", "conflicts_with: []"),
    ("related_subjects", "related_subjects: []"),
    ("web_audit_status", "web_audit_status:"),
])
def test_evidence_absent_metadata_key_still_warns(field, line):
    text = (VALID_EVIDENCE
            .replace("currentness:", "currentness: HISTORICAL")
            .replace("web_audit_status:", "web_audit_status: UNKNOWN"))
    if field == "currentness":
        line = "currentness: HISTORICAL"
    elif field == "web_audit_status":
        line = "web_audit_status: UNKNOWN"
    text = text.replace(line + "\n", "")
    findings = check_evidence(_load(text, "05-Evidence/e.md"), LinkIndex({}))
    warnings = [f for f in findings if f.rule_id == "EVID_V11_METADATA_MISSING"]
    assert len(warnings) == 1
    assert warnings[0].severity == Severity.WARNING
    assert warnings[0].details["missing"] == [field]


@pytest.mark.parametrize("field", [
    "applies_to_programs", "applies_to_units", "conflicts_with", "related_subjects",
])
def test_evidence_nonempty_invalid_list_still_errors(field):
    text = VALID_EVIDENCE.replace(f"{field}: []", f"{field}: invalid")
    findings = check_evidence(_load(text, "05-Evidence/e.md"), LinkIndex({}))
    assert any(f.rule_id == "EVID008" and f.field == field
               and f.severity == Severity.ERROR for f in findings)


def test_evidence_blank_status_values_still_warn():
    findings = check_evidence(_load(VALID_EVIDENCE, "05-Evidence/e.md"), LinkIndex({}))
    warning = next(f for f in findings if f.rule_id == "EVID_V11_METADATA_MISSING")
    assert warning.details["missing"] == ["currentness", "web_audit_status"]


def test_illegal_reliability():
    doc = _load(VALID_EVIDENCE.replace("reliability: A-", "reliability: B+"),
                "05-Evidence/e.md")
    findings = check_evidence(doc, LinkIndex({}))
    assert any(f.rule_id == "EVID003" for f in findings)


def test_illegal_currentness():
    doc = _load(VALID_EVIDENCE.replace("currentness:", "currentness: FRESH"),
                "05-Evidence/e.md")
    findings = check_evidence(doc, LinkIndex({}))
    assert any(f.rule_id == "EVID004" for f in findings)


def test_admission_cycle_int_is_error():
    doc = _load(VALID_EVIDENCE.replace("admission_cycle:", 'admission_cycle: "2026"'),
                "05-Evidence/e.md")
    findings = check_evidence(doc, LinkIndex({}))
    assert not any(f.rule_id == "EVID006" for f in findings)
    # unquoted int parses as int
    doc2 = _load(VALID_EVIDENCE.replace("admission_cycle:", "admission_cycle: 2026"),
                 "05-Evidence/e.md")
    findings2 = check_evidence(doc2, LinkIndex({}))
    assert any(f.rule_id == "EVID006" for f in findings2)


def test_subject_type_mismatch(tmp_path):
    repo = build_repo(tmp_path)
    text = VALID_EVIDENCE.replace("subject_type: advisor", "subject_type: school")
    doc = _load(text, "05-Evidence/e.md")
    findings = check_evidence(doc, _idx(repo))
    assert any(f.rule_id == "EVID010" for f in findings)


def test_evidence_subject_dangling(tmp_path):
    repo = build_repo(tmp_path)
    text = VALID_EVIDENCE.replace("[[测试导师]]", "[[不存在的导师]]")
    doc = _load(text, "05-Evidence/e.md")
    findings = check_evidence(doc, _idx(repo))
    assert any(f.rule_id == "LINK005" for f in findings)
    # Governance says structured links are *preferred*, not mandatory:
    # a dangling primary subject must never be a hard failure.
    assert [f for f in findings if f.severity == Severity.ERROR] == []


# ---------------------------------------------------------------------------
# Evidence.subject link severity (V1.1 governance: "优先" != "必须")
#
# Regression guard against the LINK005 false positive where every
# Evidence.subject was required to resolve to a formal entity. Reverting to
# "all Evidence.subject must resolve" must break these four tests.
# ---------------------------------------------------------------------------

def test_subject_resolved_link_passes(tmp_path):
    """CASE 1: link resolves uniquely, subject_type agrees -> clean."""
    repo = build_repo(tmp_path)
    doc = _load(VALID_EVIDENCE, "05-Evidence/e.md")
    findings = check_evidence(doc, _idx(repo))
    assert [f for f in findings if f.severity == Severity.ERROR] == []
    assert [f for f in findings if f.rule_id == "LINK005"] == []


def test_subject_unresolved_link_is_warning_only(tmp_path):
    """CASE 2: evidence-only / Future Watch subject -> WARNING, never ERROR.

    Mirrors 05-Evidence/综合与其他/其他与待确认/2026-10-01_示范大学_某硕导_近期活动复核.md, whose
    subject is a 硕士生导师 that must NOT get a formal Advisor file created.
    """
    repo = build_repo(tmp_path)
    text = VALID_EVIDENCE.replace("[[测试导师]]", "[[仅证据人物]]")
    doc = _load(text, "05-Evidence/e.md")
    findings = check_evidence(doc, _idx(repo))

    link = [f for f in findings if f.rule_id == "LINK005"]
    assert len(link) == 1
    assert link[0].severity == Severity.WARNING
    assert link[0].details["subject_link_case"] == "unresolved-link"
    assert [f for f in findings if f.severity == Severity.ERROR] == []


def test_subject_plain_string_is_warning_only(tmp_path):
    """CASE 3: plain-string subject -> preferred-link WARNING, never ERROR.

    Mirrors 05-Evidence/示范大学/学校层/2026-10-01_示范大学_招生资格说明.md.
    """
    repo = build_repo(tmp_path)
    text = VALID_EVIDENCE.replace(
        'subject: "[[测试导师]]"', 'subject: "测试大学"',
    ).replace("subject_type: advisor", "subject_type: school")
    doc = _load(text, "05-Evidence/e.md")
    findings = check_evidence(doc, _idx(repo))

    link = [f for f in findings if f.rule_id == "LINK005"]
    assert len(link) == 1
    assert link[0].severity == Severity.WARNING
    assert link[0].details["subject_link_case"] == "plain-string-preferred-link"
    assert [f for f in findings if f.severity == Severity.ERROR] == []


def test_resolved_subject_type_mismatch_is_error(tmp_path):
    """CASE 1 + frozen enum: resolved type vs subject_type mismatch -> ERROR.

    `regional_scan` vs `regional-scan` stays a hard failure even though the
    link itself resolves fine.
    """
    repo = build_repo(tmp_path)
    write_file(repo, "02-Schools/测试省高校初筛.md", VALID_REGIONAL)
    text = VALID_EVIDENCE.replace(
        'subject: "[[测试导师]]"', 'subject: "[[测试省高校初筛]]"',
    ).replace("subject_type: advisor", "subject_type: regional_scan")
    doc = _load(text, "05-Evidence/e.md")
    findings = check_evidence(doc, _idx(repo))

    errs = [f for f in findings if f.rule_id == "EVID010"]
    assert len(errs) == 1
    assert errs[0].severity == Severity.ERROR
    # The link itself resolved, so no LINK005 noise.
    assert [f for f in findings if f.rule_id == "LINK005"] == []


def test_plain_string_subject_type_mismatch_still_error(tmp_path):
    """Relaxing link *form* must not disable the frozen `type` enum check."""
    repo = build_repo(tmp_path)
    write_file(repo, "02-Schools/测试省高校初筛.md", VALID_REGIONAL)
    text = VALID_EVIDENCE.replace(
        'subject: "[[测试导师]]"', 'subject: "测试省高校初筛"',
    ).replace("subject_type: advisor", "subject_type: regional_scan")
    doc = _load(text, "05-Evidence/e.md")
    findings = check_evidence(doc, _idx(repo))
    assert any(f.rule_id == "EVID010" and f.severity == Severity.ERROR
               for f in findings)


def test_evidence_conflicts_with_dangling_stays_error(tmp_path):
    """Explicit structured relations are NOT relaxed alongside `subject`."""
    repo = build_repo(tmp_path)
    text = VALID_EVIDENCE.replace(
        "conflicts_with: []", 'conflicts_with:\n  - "[[不存在的证据]]"',
    )
    doc = _load(text, "05-Evidence/e.md")
    findings = check_evidence(doc, _idx(repo))
    errs = [f for f in findings if f.rule_id == "LINK006"]
    assert len(errs) == 1 and errs[0].severity == Severity.ERROR


def test_evidence_related_subjects_dangling_stays_error(tmp_path):
    repo = build_repo(tmp_path)
    text = VALID_EVIDENCE.replace(
        "related_subjects: []", 'related_subjects:\n  - "[[不存在的主体]]"',
    )
    doc = _load(text, "05-Evidence/e.md")
    findings = check_evidence(doc, _idx(repo))
    errs = [f for f in findings if f.rule_id == "LINK006"]
    assert len(errs) == 1 and errs[0].severity == Severity.ERROR


def test_evidence_missing_required_values():
    doc = _load(VALID_EVIDENCE.replace('publisher: "测试大学计算机学院"', "publisher:"),
                "05-Evidence/e.md")
    findings = check_evidence(doc, LinkIndex({}))
    assert any(f.rule_id == "EVID002" for f in findings)


def test_evidence_url_syntax_offline():
    doc = _load(VALID_EVIDENCE.replace("https://example.com/teacher", "ftp://bad"),
                "05-Evidence/e.md")
    findings = check_evidence(doc, LinkIndex({}))
    assert any(f.rule_id == "URL001" for f in findings)


def test_evidence_bad_date():
    doc = _load(VALID_EVIDENCE.replace("retrieved_at: 2026-08-23", "retrieved_at: 2026/08/23"),
                "05-Evidence/e.md")
    findings = check_evidence(doc, LinkIndex({}))
    assert any(f.rule_id == "DATE001" for f in findings)


# ---------------------------------------------------------------------------
# School
# ---------------------------------------------------------------------------

def test_school_valid():
    doc = _load(VALID_SCHOOL, "02-Schools/s.md")
    assert check_school(doc) == []


def test_school_institution_type_illegal():
    doc = _load(VALID_SCHOOL.replace("institution_type:", "institution_type: 技校"),
                "02-Schools/s.md")
    findings = check_school(doc)
    assert any(f.rule_id == "SCH001" for f in findings)


def test_school_institution_type_legal():
    for v in ["高校", "科研院所", "军事院校", "其他博士招生单位"]:
        doc = _load(VALID_SCHOOL.replace("institution_type:", f"institution_type: {v}"),
                    "02-Schools/s.md")
        assert [f for f in check_school(doc) if f.severity == Severity.ERROR] == []


# ---------------------------------------------------------------------------
# Decision
# ---------------------------------------------------------------------------

def test_status_decision_valid(tmp_path):
    repo = build_repo(tmp_path)
    doc = _load(VALID_STATUS_DECISION, "07-Decisions/2026-08-23_测试大学_测试导师_初筛通过.md")
    findings = check_decision(doc, _idx(repo))
    assert [f for f in findings if f.severity == Severity.ERROR] == []


def test_nonstatus_decision_valid(tmp_path):
    repo = build_repo(tmp_path)
    doc = _load(VALID_NONSTATUS_DECISION, "07-Decisions/2026-08-23_测试大学_测试导师_退出主申.md")
    findings = check_decision(doc, _idx(repo))
    assert [f for f in findings if f.severity == Severity.ERROR] == []


def test_decision_filename_topic_mismatch(tmp_path):
    repo = build_repo(tmp_path)
    # to_status=初筛通过 but filename ends with _排除.md
    doc = _load(VALID_STATUS_DECISION, "07-Decisions/2026-08-23_测试大学_测试导师_排除.md")
    findings = check_decision(doc, _idx(repo))
    assert any(f.rule_id == "DEC004" for f in findings)


def test_decision_from_to_one_filled(tmp_path):
    repo = build_repo(tmp_path)
    text = VALID_STATUS_DECISION.replace('to_status: 初筛通过', 'to_status: ""')
    doc = _load(text, "07-Decisions/2026-08-23_测试大学_测试导师_初筛通过.md")
    findings = check_decision(doc, _idx(repo))
    assert any(f.rule_id == "DEC005" for f in findings)


def test_decision_from_equals_to():
    doc = _load(VALID_STATUS_DECISION.replace('to_status: 初筛通过', 'to_status: 待初筛'),
                "07-Decisions/d.md")
    findings = check_decision(doc, LinkIndex({}))
    assert any(f.rule_id == "DEC003" for f in findings)


# ---------------------------------------------------------------------------
# Regional Scan
# ---------------------------------------------------------------------------

def test_regional_valid():
    doc = _load(VALID_REGIONAL, "02-Schools/测试省.md")
    assert [f for f in check_regional_scan(doc) if f.severity == Severity.ERROR] == []


def test_regional_illegal_discovery_mode():
    doc = _load(VALID_REGIONAL.replace("discovery_mode:", "discovery_mode: FULL_SCAN"),
                "02-Schools/测试省.md")
    findings = check_regional_scan(doc)
    assert any(f.rule_id == "REG001" for f in findings)


def test_regional_completeness_forbidden():
    text = VALID_REGIONAL.replace(
        "discovery_status:",
        "discovery_status:\ncompleteness: PASS",
    )
    doc = _load(text, "02-Schools/测试省.md")
    findings = check_regional_scan(doc)
    assert any(f.rule_id == "REG003" for f in findings)


def test_regional_legacy_shadow_warning():
    text = VALID_REGIONAL.replace(
        "discovery_status:",
        "discovery_status:\nSHAANXI_CORE_SCAN_STATUS: PARTIAL",
    )
    doc = _load(text, "02-Schools/测试省.md")
    findings = check_regional_scan(doc)
    w = [f for f in findings if f.rule_id == "REG004"]
    assert len(w) == 1 and w[0].severity == Severity.WARNING


# ---------------------------------------------------------------------------
# Contact (V1)
# ---------------------------------------------------------------------------
# Phase 7 moved Contact V1 rules into phdscout_validate/contact_feedback.py
# (CT* rule family, canonical §22). All Contact tests live in
# tests/test_contact_feedback.py. The legacy lenient rules.check_contact was
# superseded (no legacy real contact records existed in the repo -> strict V1
# with no mass migration).


def test_decision_dangling_advisor_stays_error(tmp_path):
    repo = build_repo(tmp_path)
    text = VALID_STATUS_DECISION.replace("[[测试导师]]", "[[不存在]]")
    doc = _load(text, "07-Decisions/2026-08-23_测试大学_不存在_初筛通过.md")
    findings = check_decision(doc, _idx(repo))
    assert any(f.rule_id == "LINK007" and f.severity == Severity.ERROR
               for f in findings)


# ---------------------------------------------------------------------------
# Template
# ---------------------------------------------------------------------------

def test_advisor_template_safety(tmp_path):
    from .conftest import VALID_ADVISOR
    # A template that leaves V1.1 judgment fields blank is safe.
    doc = _load(VALID_ADVISOR, "90-Templates/导师档案模板.md")
    findings = check_template(doc)
    assert [f for f in findings if f.severity == Severity.ERROR] == []


def test_advisor_template_fake_default_is_error():
    text = ("---\ntype: advisor\nscore_confidence: low\n"
            "investigation_status: NOT_STARTED\n---\n")
    doc = _load(text, "90-Templates/导师档案模板.md")
    findings = check_template(doc)
    assert any(f.rule_id == "TPL003" for f in findings)


def test_evidence_template_fake_defaults():
    text = ("---\ntype: evidence\nsubject_type: advisor\nreliability: B\n---\n")
    doc = _load(text, "90-Templates/证据记录模板.md")
    findings = check_template(doc)
    assert any(f.rule_id == "TPL004" for f in findings)


def test_decision_template_no_decision_kind():
    text = "---\ntype: decision\ndecision_kind: x\n---\n"
    doc = _load(text, "90-Templates/决策记录模板.md")
    findings = check_template(doc)
    assert any(f.rule_id == "TPL007" for f in findings)


def test_template_deferred_keys():
    text = "---\ntype: advisor\nschema_version: 1.1\n---\n"
    doc = _load(text, "90-Templates/x.md")
    findings = check_template(doc)
    assert any(f.rule_id == "TPL001" for f in findings)
