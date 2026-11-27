"""Governance V1.3 Phase 3 — Structured Identity Resolution V2 static coverage."""

from __future__ import annotations

import yaml

from phdscout_validate.frontmatter import load_frontmatter_text
from phdscout_validate.identity_resolution import (
    check_advisor_identity,
    check_identity_consistency,
    check_identity_evidence,
)
from phdscout_validate.links import LinkIndex
from phdscout_validate.model import Severity


def _doc(data, path, body="# body\n"):
    text = "---\n" + yaml.safe_dump(data, allow_unicode=True, sort_keys=False) + "---\n" + body
    return load_frontmatter_text(text, path, path)


def _advisor(**overrides):
    data = {"type": "advisor", "name": "测试导师", "school": "测试大学",
            "college": "计算机学院", "status": "待初筛", "priority": "P2"}
    data.update(overrides)
    return _doc(data, "03-Advisors/测试导师.md")


def _source(path="05-Evidence/source.md"):
    return _doc({"type": "evidence", "evidence_mode": "SOURCE"}, path)


def _ledger_doc(resolution="RESOLVED", *, advisor="[[测试导师]]",
                mode="SYNTHESIS", candidates=None, name_variants=None,
                assessed_at="2026-09-03", path="05-Evidence/identity.md", **extra):
    data = {"type": "evidence", "evidence_mode": mode}
    ledger = {
        "advisor": advisor,
        "resolution_status": resolution,
        "assessed_at": assessed_at,
        "candidates": candidates if candidates is not None else [{
            "system": "DBLP", "display_name": "Xin-Hong Hei",
            "match_state": "CONFIRMED_SAME", "note": "",
            "source_refs": ["[[source]]"],
        }],
        "source_refs": [],
    }
    if name_variants is not None:
        ledger["name_variants"] = name_variants
    ledger.update(extra)
    data["identity_ledger"] = ledger
    return _doc(data, path)


def _index(*docs):
    items = list(docs)
    if not any(doc.relpath == "05-Evidence/source.md" for doc in items):
        items.append(_source())
    return LinkIndex({doc.relpath: doc for doc in items})


def _errors(findings):
    return {f.rule_id for f in findings if f.severity == Severity.ERROR}


def _rules(findings):
    return {f.rule_id for f in findings}


# Evidence: identity_ledger container ------------------------------------------

def test_identity_ledger_valid_resolved_synthesis_clean():
    doc = _ledger_doc("RESOLVED", mode="SYNTHESIS", name_variants=["Hei Xinhong"])
    findings = check_identity_evidence(doc, _index(_advisor()))
    assert not [f for f in findings if f.severity == Severity.ERROR]


def test_identity_ledger_valid_source_provisional_clean():
    # A SOURCE (single-page) ledger may keep rows self-supported (no refs).
    candidates = [{"system": "UNI_OFFICIAL", "display_name": "示范导师",
                   "match_state": "LIKELY_SAME", "note": "仅官方页自述",
                   "source_refs": []}]
    doc = _ledger_doc("PROVISIONAL", mode="SOURCE", candidates=candidates)
    assert not [f for f in check_identity_evidence(doc, _index(_advisor()))
                if f.severity == Severity.ERROR]


def test_idr001_ledger_requires_valid_evidence_mode():
    doc = _ledger_doc("PROVISIONAL")
    doc.data.pop("evidence_mode")
    assert "IDR001" in _errors(check_identity_evidence(doc, _index(_advisor())))
    doc.data["evidence_mode"] = "MIXED"
    assert "IDR001" in _errors(check_identity_evidence(doc, _index(_advisor())))


def test_idr002_ledger_must_be_mapping():
    data = {"type": "evidence", "evidence_mode": "SYNTHESIS",
            "identity_ledger": ["not", "a", "mapping"]}
    doc = _doc(data, "05-Evidence/identity.md")
    assert "IDR002" in _errors(check_identity_evidence(doc, _index(_advisor())))


def test_idr003_ledger_required_fields():
    doc = _ledger_doc("RESOLVED", advisor=None)
    doc.data["identity_ledger"].pop("assessed_at")
    doc.data["identity_ledger"].pop("candidates")
    assert "IDR003" in _errors(check_identity_evidence(doc, _index(_advisor())))


def test_idr004_advisor_relation_unresolvable():
    doc = _ledger_doc("PROVISIONAL", advisor="[[不存在导师]]")
    assert "IDR004" in _errors(check_identity_evidence(doc, _index(_advisor())))


def test_idr004_subject_mismatch_warning():
    doc = _ledger_doc("PROVISIONAL")
    doc.data["subject"] = "[[另一导师]]"
    doc.data["subject_type"] = "advisor"
    index = _index(_advisor(), _doc({"type": "advisor", "name": "另一导师"},
                                    "03-Advisors/另一导师.md"))
    assert "IDR004" in _rules(check_identity_evidence(doc, index))


def test_idr005_resolution_status_enum():
    doc = _ledger_doc("SOLVED")
    assert "IDR005" in _errors(check_identity_evidence(doc, _index(_advisor())))


def test_idr006_assessed_at_iso_and_nonblank():
    doc = _ledger_doc("PROVISIONAL", assessed_at="2026/09/03")
    assert "IDR006" in _errors(check_identity_evidence(doc, _index(_advisor())))
    doc.data["identity_ledger"]["assessed_at"] = ""
    assert "IDR006" in _errors(check_identity_evidence(doc, _index(_advisor())))


def test_idr007_candidates_list_and_nonempty():
    doc = _ledger_doc("PROVISIONAL", candidates="not-a-list")
    assert "IDR007" in _errors(check_identity_evidence(doc, _index(_advisor())))
    doc = _ledger_doc("PROVISIONAL", candidates=[])
    assert "IDR007" in _errors(check_identity_evidence(doc, _index(_advisor())))


def test_idr008_candidate_required_keys_and_shape():
    doc = _ledger_doc("PROVISIONAL", candidates=[{"system": "DBLP"}])
    findings = check_identity_evidence(doc, _index(_advisor()))
    assert "IDR008" in _errors(findings)
    doc = _ledger_doc("PROVISIONAL", candidates=["DBLP"])
    assert "IDR008" in _errors(check_identity_evidence(doc, _index(_advisor())))


def test_idr009_010_system_and_match_state_enums():
    bad = {"system": "GOOGLE", "display_name": "X", "match_state": "SAME",
           "source_refs": []}
    doc = _ledger_doc("PROVISIONAL", mode="SOURCE", candidates=[bad])
    rules = _errors(check_identity_evidence(doc, _index(_advisor())))
    assert "IDR009" in rules
    assert "IDR010" in rules


def test_idr011_candidate_display_name_nonblank():
    cand = {"system": "DBLP", "display_name": "", "match_state": "LIKELY_SAME",
            "note": "x", "source_refs": []}
    doc = _ledger_doc("PROVISIONAL", mode="SOURCE", candidates=[cand])
    assert "IDR011" in _errors(check_identity_evidence(doc, _index(_advisor())))


def test_idr012_conflicted_and_excluded_require_note():
    for state in ("CONFLICTED", "EXCLUDED"):
        cand = {"system": "DBLP", "display_name": "X", "match_state": state,
                "note": "", "source_refs": []}
        doc = _ledger_doc("PROVISIONAL", mode="SOURCE", candidates=[cand])
        assert "IDR012" in _errors(check_identity_evidence(doc, _index(_advisor())))
        cand["note"] = "basis"
        doc = _ledger_doc("PROVISIONAL", mode="SOURCE", candidates=[cand])
        assert "IDR012" not in _errors(
            check_identity_evidence(doc, _index(_advisor())))


def test_idr013_resolved_requires_synthesis_mode():
    doc = _ledger_doc("RESOLVED", mode="SOURCE")
    assert "IDR013" in _errors(check_identity_evidence(doc, _index(_advisor())))


def test_idr014_resolved_requires_confirmed_same_candidate():
    cand = {"system": "DBLP", "display_name": "X", "match_state": "LIKELY_SAME",
            "note": "close but not conclusive", "source_refs": ["[[source]]"]}
    doc = _ledger_doc("RESOLVED", mode="SYNTHESIS", candidates=[cand])
    assert "IDR014" in _errors(check_identity_evidence(doc, _index(_advisor())))


def test_idr015_name_variants_list_of_strings():
    doc = _ledger_doc("PROVISIONAL", name_variants="Hei Xinhong")
    assert "IDR015" in _errors(check_identity_evidence(doc, _index(_advisor())))
    doc = _ledger_doc("PROVISIONAL", name_variants=["Hei Xinhong", ""])
    assert "IDR015" in _errors(check_identity_evidence(doc, _index(_advisor())))


def test_idr017_unresolvable_candidate_source_ref():
    cand = {"system": "ORCID", "display_name": "X", "match_state": "CONFIRMED_SAME",
            "source_refs": ["[[missing-source]]"]}
    doc = _ledger_doc("RESOLVED", candidates=[cand])
    assert "IDR017" in _errors(check_identity_evidence(doc, _index(_advisor())))


def test_idr018_synthesis_source_ref_must_not_target_synthesis():
    cand = {"system": "DBLP", "display_name": "X", "match_state": "CONFIRMED_SAME",
            "source_refs": ["[[identity]]"]}
    doc = _ledger_doc("RESOLVED", candidates=[cand])
    # self-reference to another SYNTHESIS doc that itself carries a ledger
    index = _index(_advisor(), _ledger_doc("RESOLVED"))
    assert "IDR018" in _errors(check_identity_evidence(doc, index))


def test_idr019_legacy_source_ref_warning():
    legacy = _doc({"type": "evidence"}, "05-Evidence/legacy.md")
    cand = {"system": "DBLP", "display_name": "X", "match_state": "LIKELY_SAME",
            "note": "ok", "source_refs": ["[[legacy]]"]}
    doc = _ledger_doc("PROVISIONAL", candidates=[cand])
    assert "IDR019" in _rules(check_identity_evidence(doc, _index(legacy, _advisor())))


def test_idr_warnings_contradictory_top_level():
    cand = {"system": "DBLP", "display_name": "X", "match_state": "CONFIRMED_SAME",
            "source_refs": ["[[source]]"]}
    doc = _ledger_doc("UNRESOLVED", candidates=[cand])
    assert "IDR_WARN_UNRESOLVED_CONFIRMED" in _rules(
        check_identity_evidence(doc, _index(_advisor())))
    doc = _ledger_doc("CONFLICTED", mode="SOURCE",
                      candidates=[{"system": "DBLP", "display_name": "X",
                                   "match_state": "LIKELY_SAME", "note": "x",
                                   "source_refs": []}])
    assert "IDR_WARN_CONFLICTED_NO_ROW" in _rules(
        check_identity_evidence(doc, _index(_advisor())))


# Advisor current identity summary ---------------------------------------------

def test_advisor_identity_blank_fields_clean():
    findings = check_advisor_identity(_advisor(), _index())
    assert not [f for f in findings if f.severity == Severity.ERROR]


def test_advisor_identity_valid_resolved_clean():
    advisor = _advisor(
        identity_resolution_status="RESOLVED",
        identity_checked_at="2026-09-03",
        identity_summary="校方与 DBLP 指向同一人",
        identity_evidence=["[[identity]]"])
    index = _index(advisor, _ledger_doc("RESOLVED"))
    assert not [f for f in check_advisor_identity(advisor, index)
                if f.severity == Severity.ERROR]


def test_idr101_advisor_forbidden_ledger_and_external_ids():
    advisor = _advisor(identity_ledger={"x": 1})
    assert "IDR101" in _errors(check_advisor_identity(advisor, _index()))
    advisor = _advisor(external_ids={"dblp": "34/6545-1"})
    assert "IDR101" in _errors(check_advisor_identity(advisor, _index()))


def test_idr102_advisor_status_enum():
    advisor = _advisor(identity_resolution_status="SOLVED",
                       identity_evidence=["[[identity]]"])
    index = _index(advisor, _ledger_doc("RESOLVED"))
    assert "IDR102" in _errors(check_advisor_identity(advisor, index))


def test_idr103_status_requires_evidence():
    advisor = _advisor(identity_resolution_status="PROVISIONAL")
    assert "IDR103" in _errors(check_advisor_identity(advisor, _index()))
    advisor = _advisor(identity_resolution_status="PROVISIONAL",
                       identity_evidence="[[identity]]")
    assert "IDR103" in _errors(check_advisor_identity(advisor, _index()))


def test_idr104_unresolvable_identity_evidence():
    advisor = _advisor(identity_resolution_status="PROVISIONAL",
                       identity_evidence=["[[missing]]"])
    assert "IDR104" in _errors(check_advisor_identity(advisor, _index()))


def test_idr105_evidence_without_ledger_for_this_advisor():
    other = _doc({"type": "evidence", "evidence_mode": "SOURCE"},
                 "05-Evidence/other.md")
    advisor = _advisor(identity_resolution_status="PROVISIONAL",
                       identity_evidence=["[[other]]"])
    assert "IDR105" in _errors(check_advisor_identity(advisor, _index(other)))


def test_idr106_advisor_resolved_requires_resolved_ledger():
    advisor = _advisor(identity_resolution_status="RESOLVED",
                       identity_evidence=["[[identity]]"])
    index = _index(advisor, _ledger_doc("PROVISIONAL"))
    assert "IDR106" in _errors(check_advisor_identity(advisor, index))


def test_idr107_108_summary_without_status_warnings():
    advisor = _advisor(identity_summary="未做身份调查")
    rules = _rules(check_advisor_identity(advisor, _index()))
    assert "IDR107" in rules
    advisor = _advisor(identity_evidence=["[[identity]]"])
    index = _index(advisor, _ledger_doc("PROVISIONAL"))
    assert "IDR108" in _rules(check_advisor_identity(advisor, index))


def test_idr109_110_summary_types():
    advisor = _advisor(identity_summary=["not", "string"])
    assert "IDR109" in _errors(check_advisor_identity(advisor, _index()))
    advisor = _advisor(identity_evidence="[[identity]]")
    assert "IDR110" in _errors(check_advisor_identity(advisor, _index()))


def test_idr_template_default_rejected():
    advisor = _doc({"type": "advisor", "name": "",
                    "identity_resolution_status": "RESOLVED"},
                   "90-Templates/导师档案模板.md")
    assert "IDR_TEMPLATE_DEFAULT" in _errors(
        check_advisor_identity(advisor, _index()))


# Cross-artifact consistency ---------------------------------------------------

def test_idr201_advisor_status_differs_from_latest_ledger():
    advisor = _advisor(identity_resolution_status="RESOLVED",
                       identity_evidence=["[[identity]]"])
    ledger = _ledger_doc("PROVISIONAL")
    index = _index(advisor, ledger)
    findings = check_identity_consistency({advisor.relpath: advisor,
                                           ledger.relpath: ledger}, index)
    assert any(f.rule_id == "IDR201" and f.severity == Severity.WARNING
               for f in findings)


def test_idr202_ledger_without_advisor_summary():
    advisor = _advisor()
    ledger = _ledger_doc("PROVISIONAL")
    index = _index(advisor, ledger)
    findings = check_identity_consistency({advisor.relpath: advisor,
                                           ledger.relpath: ledger}, index)
    assert any(f.rule_id == "IDR202" and f.severity == Severity.WARNING
               for f in findings)


def test_consistency_clean_when_matching():
    advisor = _advisor(identity_resolution_status="PROVISIONAL",
                       identity_summary="官方页为主，DBLP 变体未完全闭合",
                       identity_evidence=["[[identity]]"])
    ledger = _ledger_doc("PROVISIONAL")
    index = _index(advisor, ledger)
    findings = check_identity_consistency({advisor.relpath: advisor,
                                           ledger.relpath: ledger}, index)
    assert not [f for f in findings if f.severity == Severity.ERROR]


def test_consistency_focus_paths_limits_scope():
    advisor = _advisor(identity_resolution_status="RESOLVED",
                       identity_evidence=["[[identity]]"])
    ledger = _ledger_doc("PROVISIONAL")
    index = _index(advisor, ledger)
    # Focus on an unrelated staged file -> no findings about this advisor.
    findings = check_identity_consistency(
        {advisor.relpath: advisor, ledger.relpath: ledger}, index,
        focus_paths={"02-Schools/测试大学.md"})
    assert not findings


# ---------------------------------------------------------------------------
# Phase 3 Final Semantic Closure — identity_checked_at currentness (IDR111-114)
# + provider-ID exact-field guard (P3-F2 / P3-F4 / P3-F5)
# ---------------------------------------------------------------------------

def test_p3f_valid_status_with_checked_at_clean():
    # 1. valid status + identity_checked_at == latest referenced ledger date = PASS
    advisor = _advisor(identity_resolution_status="PROVISIONAL",
                       identity_checked_at="2026-09-03",
                       identity_summary="官方锚点 + DBLP 记录级绑定",
                       identity_evidence=["[[identity]]"])
    index = _index(advisor, _ledger_doc("PROVISIONAL"))
    findings = check_advisor_identity(advisor, index)
    assert not [f for f in findings if f.severity == Severity.ERROR]


def test_p3f_status_without_checked_at_error():
    # 2. status without identity_checked_at = ERROR
    advisor = _advisor(identity_resolution_status="PROVISIONAL",
                       identity_summary="x",
                       identity_evidence=["[[identity]]"])
    index = _index(advisor, _ledger_doc("PROVISIONAL"))
    assert "IDR111" in _errors(check_advisor_identity(advisor, index))


def test_p3f_checked_at_non_iso_error():
    # 3. identity_checked_at non-ISO = ERROR
    advisor = _advisor(identity_resolution_status="PROVISIONAL",
                       identity_checked_at="2026/09/03",
                       identity_summary="x",
                       identity_evidence=["[[identity]]"])
    index = _index(advisor, _ledger_doc("PROVISIONAL"))
    assert "IDR112" in _errors(check_advisor_identity(advisor, index))


def test_p3f_checked_at_mismatch_latest_ledger_error():
    # 4. identity_checked_at != latest referenced ledger assessed_at = ERROR
    advisor = _advisor(identity_resolution_status="PROVISIONAL",
                       identity_checked_at="2026-09-02",
                       identity_summary="x",
                       identity_evidence=["[[identity]]"])
    index = _index(advisor, _ledger_doc("PROVISIONAL", assessed_at="2026-09-03"))
    assert "IDR113" in _errors(check_advisor_identity(advisor, index))


def test_p3f_checked_at_multiple_ledgers_takes_latest_assessed():
    # bonus: multiple referenced ledgers -> latest by assessed_at wins
    older = _ledger_doc("PROVISIONAL", assessed_at="2026-08-30",
                        path="05-Evidence/older.md")
    newer = _ledger_doc("PROVISIONAL", assessed_at="2026-09-03",
                        path="05-Evidence/newer.md")
    advisor = _advisor(identity_resolution_status="PROVISIONAL",
                       identity_checked_at="2026-09-03",
                       identity_summary="x",
                       identity_evidence=["[[older]]", "[[newer]]"])
    index = _index(advisor, older, newer)
    assert "IDR113" not in _errors(check_advisor_identity(advisor, index))
    advisor.data["identity_checked_at"] = "2026-08-30"
    assert "IDR113" in _errors(check_advisor_identity(advisor, index))


def test_p3f_template_blank_checked_at_clean():
    # 5. template blank identity_checked_at = PASS
    template = _doc({"type": "advisor", "name": "",
                     "identity_resolution_status": "",
                     "identity_checked_at": "",
                     "identity_summary": "",
                     "identity_evidence": []},
                    "90-Templates/导师档案模板.md")
    assert "IDR_TEMPLATE_DEFAULT" not in _errors(
        check_advisor_identity(template, _index()))
    assert not [f for f in check_advisor_identity(template, _index())
                if f.severity == Severity.ERROR]


def test_p3f_legacy_advisor_no_identity_fields_clean():
    # 6. legacy Advisor without any identity fields = PASS
    advisor = _advisor()
    assert "identity_resolution_status" not in advisor.data
    findings = check_advisor_identity(advisor, _index())
    assert not [f for f in findings if f.severity == Severity.ERROR]


def test_p3f_provider_id_fields_forbidden_on_advisor():
    # 7-11. advisor dblp_id / orcid_id / openalex_id / semantic_scholar_id /
    #       google_scholar_id = ERROR (exact YAML key guard)
    for key in ("dblp_id", "orcid_id", "openalex_id",
                "semantic_scholar_id", "google_scholar_id"):
        advisor = _advisor(**{key: "some-provider-id"})
        assert "IDR101" in _errors(check_advisor_identity(advisor, _index())), key


def test_p3f_provider_system_id_inside_ledger_legal():
    # 12. provider system_id inside identity ledger candidate row = PASS
    cand = {"system": "ORCID", "system_id": "0009-0000-5220-0563",
            "display_name": "Zonghui Wang", "affiliation": "东南大学",
            "match_state": "EXCLUDED", "note": "publisher-confirmed different institution",
            "source_refs": ["[[source]]"]}
    doc = _ledger_doc("PROVISIONAL", candidates=[cand])
    findings = check_identity_evidence(doc, _index(_advisor()))
    assert not [f for f in findings if f.severity == Severity.ERROR]
