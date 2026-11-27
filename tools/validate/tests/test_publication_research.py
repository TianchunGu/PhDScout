"""Governance V1.3 Phase 6 — publication_research audit contract tests.

Rules PR001-PR023 exercised here; legacy Evidence WITHOUT the Phase 6 block
must PASS untouched (NO MASS MIGRATION).
"""

from __future__ import annotations

import yaml

from phdscout_validate.frontmatter import load_frontmatter_text
from phdscout_validate.links import LinkIndex
from phdscout_validate.model import Severity
from phdscout_validate.publication_research import check_publication_research


def _doc(data, path, body="# body\n"):
    text = "---\n" + yaml.safe_dump(data, allow_unicode=True, sort_keys=False) + "---\n" + body
    return load_frontmatter_text(text, path, path)


def _evidence(path="05-Evidence/ev.md", mode="SOURCE"):
    return _doc({"type": "evidence", "evidence_mode": mode,
                 "subject_type": "advisor"}, path)


def _index(*docs):
    items = list(docs)
    if not any(d.relpath == "05-Evidence/ev.md" for d in items):
        items.append(_evidence())
    if not any(d.relpath == "05-Evidence/ev2.md" for d in items):
        items.append(_evidence("05-Evidence/ev2.md"))
    return LinkIndex({d.relpath: d for d in items})


def _errors(findings):
    return {f.rule_id for f in findings if f.severity == Severity.ERROR}


def _block(**overrides):
    b = {
        "assessed_at": "2026-09-03",
        "window": {"from_year": 2022, "to_year": 2026},
        "source_refs": ["[[ev]]"],
        "identity_evidence_refs": [],
        "source_scope": "DBLP author profile snapshot 2022-2026; "
                        "DBLP completeness only",
        "source_record_count": 100,
        "window_record_count": 40,
        "attributed_record_count": 38,
        "excluded_record_count": 1,
        "ambiguous_record_count": 1,
        "engine_mode": "DETERMINISTIC_LOCAL_V1",
    }
    b.update(overrides)
    return b


def _synth(**overrides):
    data = {"type": "evidence", "evidence_mode": "SYNTHESIS",
            "subject": "[[测试导师]]", "subject_type": "advisor",
            "publication_research_version": 1,
            "publication_research": _block()}
    data.update(overrides)
    return _doc(data, "05-Evidence/2026-09-03_综合.md")


def _errors_for(doc, index=None):
    return _errors(check_publication_research(doc, index if index is not None
                                              else _index()))


# Activation / legacy ---------------------------------------------------------

def test_pr_legacy_evidence_without_block_passes():
    # legacy Evidence without publication_research block = PASS
    doc = _evidence("05-Evidence/legacy.md", mode="SYNTHESIS")
    assert not _errors_for(doc)


def test_pr_valid_synthesis_passes():
    # valid publication research SYNTHESIS = PASS
    assert not _errors_for(_synth())


# Placement -------------------------------------------------------------

def test_pr_source_evidence_with_audit_errors():
    # SOURCE Evidence with audit = ERROR
    doc = _synth(evidence_mode="SOURCE")
    assert "PR002" in _errors_for(doc)


def test_pr_non_advisor_subject_errors():
    # non-advisor subject_type = ERROR
    doc = _synth(subject_type="school")
    assert "PR003" in _errors_for(doc)


# Block shape -----------------------------------------------------------

def test_pr_version_not_1_errors():
    doc = _synth(publication_research_version=2)
    assert "PR004" in _errors_for(doc)


def test_pr_missing_assessed_at_errors():
    b = _block()
    del b["assessed_at"]
    assert "PR008" in _errors_for(_synth(publication_research=b))


def test_pr_non_iso_assessed_at_errors():
    b = _block(assessed_at="2026/09/03")
    assert "PR009" in _errors_for(_synth(publication_research=b))


# Window -----------------------------------------------------------------

def test_pr_invalid_window_errors():
    b = _block(window={"from_year": "2022", "to_year": 2026})
    assert "PR012" in _errors_for(_synth(publication_research=b))


def test_pr_window_from_gt_to_errors():
    b = _block(window={"from_year": 2026, "to_year": 2022})
    assert "PR013" in _errors_for(_synth(publication_research=b))


# source_refs ------------------------------------------------------------

def test_pr_empty_source_refs_errors():
    b = _block(source_refs=[])
    assert "PR014" in _errors_for(_synth(publication_research=b))


def test_pr_source_ref_to_synthesis_errors():
    # source_ref targeting SYNTHESIS Evidence = ERROR
    idx = _index()
    idx = LinkIndex({
        "05-Evidence/ev.md": _evidence(),
        "05-Evidence/ev2.md": _evidence("05-Evidence/ev2.md", mode="SYNTHESIS"),
    })
    b = _block(source_refs=["[[ev2]]"])
    assert "PR016" in _errors(check_publication_research(_synth(
        publication_research=b), idx))


def test_pr_unresolvable_identity_ref_errors():
    b = _block(identity_evidence_refs=["[[不存在身份证据]]"])
    assert "PR018" in _errors_for(_synth(publication_research=b))


# Counts -----------------------------------------------------------------

def test_pr_negative_count_errors():
    b = _block(attributed_record_count=-1)
    assert "PR020" in _errors_for(_synth(publication_research=b))


def test_pr_sum_mismatch_errors():
    b = _block(attributed_record_count=30, excluded_record_count=1,
               ambiguous_record_count=1)  # 32 != window 40
    assert "PR022" in _errors_for(_synth(publication_research=b))


def test_pr_window_gt_source_errors():
    b = _block(source_record_count=10, window_record_count=40)
    assert "PR021" in _errors_for(_synth(publication_research=b))


def test_pr_wrong_engine_mode_errors():
    b = _block(engine_mode="LLM_ASSISTED_V2")
    assert "PR023" in _errors_for(_synth(publication_research=b))


def test_pr_blank_source_scope_errors():
    b = _block(source_scope="")
    assert "PR019" in _errors_for(_synth(publication_research=b))
