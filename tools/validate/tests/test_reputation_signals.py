"""Anonymous Reputation Signals V1 (ARS V1) validator tests.

Covers the RS* focused checker, the Advisor/Decision reputation-signal
firewalls, and template semantics. All fixtures are synthetic; no real
anonymous signal is created anywhere (ARS_V1 scope freeze).
"""

from __future__ import annotations

from phdscout_validate.frontmatter import load_all_markdown, load_frontmatter_text
from phdscout_validate.links import LinkIndex
from phdscout_validate.model import Severity
from phdscout_validate.reputation_signals import check_reputation_signal
from phdscout_validate.rules import check_advisor, check_decision, check_template

from .conftest import VALID_ADVISOR, VALID_EVIDENCE, VALID_STATUS_DECISION, write_file

ALL_SUBDIRS = [
    "00-Home", "01-Profile", "02-Schools", "03-Advisors",
    "04-Research-Areas", "05-Evidence", "06-Comparisons",
    "07-Decisions", "08-Logs", "09-Contacts", "10-Reputation-Signals",
    "90-Templates", "99-System",
]

VALID_SIGNAL = """---
type: reputation-signal
canonical_state: false

advisor: "[[测试导师]]"

source_url: "https://example.com/post/123"
platform: "测试论坛"
published_at:
retrieved_at: 2026-09-13

source_class: ANONYMOUS_FIRST_HAND

dimensions:
  - WORKLOAD_BOUNDARIES

direction: NEGATIVE

signal_state: SINGLE_SOURCE_SIGNAL

independence_cluster: "ARS-20260913-001"

canonical_impact: NONE

tags:
  - phdscout/reputation-signal
---

# 匿名口碑信号

## 1. Neutral Signal Summary

- 匿名来源声称目标实验室存在固定周末到组要求。

## 2. Source Context

- 来源平台：测试论坛
- 与目标导师关系：UNVERIFIED
"""

SERIOUS_SIGNAL = VALID_SIGNAL.replace(
    "signal_state: SINGLE_SOURCE_SIGNAL", "signal_state: SERIOUS_ALLEGATION_HOLD"
).replace("direction: NEGATIVE", "direction: NEUTRAL")


def _load(text, relpath="10-Reputation-Signals/s.md"):
    return load_frontmatter_text(text, relpath, relpath)


def _idx(repo):
    docs = load_all_markdown(repo, ALL_SUBDIRS)
    by_rel = {d.relpath: d for d in docs if d.has_frontmatter}
    return LinkIndex(by_rel)


def _build(tmp_path, advisor=VALID_ADVISOR):
    root = str(tmp_path / "repo")
    write_file(root, "03-Advisors/测试导师.md", advisor)
    write_file(root, "05-Evidence/2026-09-13_测试证据.md", VALID_EVIDENCE)
    return root


def _errors(findings):
    return [f for f in findings if f.severity == Severity.ERROR]


# ---------------------------------------------------------------------------
# Valid signals
# ---------------------------------------------------------------------------

def test_valid_anonymous_signal_passes(tmp_path):
    repo = _build(tmp_path)
    doc = _load(VALID_SIGNAL)
    findings = check_reputation_signal(doc, _idx(repo))
    assert _errors(findings) == []


def test_serious_allegation_hold_with_none_impact_passes(tmp_path):
    repo = _build(tmp_path)
    doc = _load(SERIOUS_SIGNAL)
    findings = check_reputation_signal(doc, _idx(repo))
    assert _errors(findings) == []
    assert doc.data["canonical_impact"] == "NONE"


# ---------------------------------------------------------------------------
# Schema contract
# ---------------------------------------------------------------------------

def test_canonical_state_true_is_error(tmp_path):
    repo = _build(tmp_path)
    doc = _load(VALID_SIGNAL.replace("canonical_state: false",
                                     "canonical_state: true"))
    findings = check_reputation_signal(doc, _idx(repo))
    assert any(f.rule_id == "RS003" for f in findings)


def test_missing_required_fields_is_error(tmp_path):
    repo = _build(tmp_path)
    text = VALID_SIGNAL.replace('source_url: "https://example.com/post/123"\n', "")
    doc = _load(text)
    findings = check_reputation_signal(doc, _idx(repo))
    assert any(f.rule_id == "RS001" for f in findings)
    assert any(f.rule_id == "RS005" for f in findings)


def test_unresolvable_advisor_is_error(tmp_path):
    repo = _build(tmp_path)
    doc = _load(VALID_SIGNAL.replace("[[测试导师]]", "[[不存在导师]]"))
    findings = check_reputation_signal(doc, _idx(repo))
    assert any(f.rule_id == "RS004" for f in findings)


def test_advisor_must_resolve_to_real_advisor_type(tmp_path):
    # A reputation-signal file itself is never a legal advisor target.
    repo = _build(tmp_path)
    write_file(repo, "10-Reputation-Signals/假导师.md",
               VALID_SIGNAL.replace("[[测试导师]]", "[[假导师]]"))
    doc = _load(VALID_SIGNAL.replace("[[测试导师]]", "[[假导师]]"))
    findings = check_reputation_signal(doc, _idx(repo))
    assert any(f.rule_id == "RS004" for f in findings)


def test_illegal_source_class_is_error(tmp_path):
    repo = _build(tmp_path)
    doc = _load(VALID_SIGNAL.replace("source_class: ANONYMOUS_FIRST_HAND",
                                     "source_class: DIRECT_REFERENCE"))
    findings = check_reputation_signal(doc, _idx(repo))
    assert any(f.rule_id == "RS008" for f in findings)


def test_illegal_dimension_is_error(tmp_path):
    repo = _build(tmp_path)
    doc = _load(VALID_SIGNAL.replace("  - WORKLOAD_BOUNDARIES",
                                     "  - 导师人品"))
    findings = check_reputation_signal(doc, _idx(repo))
    assert any(f.rule_id == "RS009" for f in findings)


def test_illegal_direction_is_error(tmp_path):
    repo = _build(tmp_path)
    doc = _load(VALID_SIGNAL.replace("direction: NEGATIVE",
                                     "direction: VERY_BAD"))
    findings = check_reputation_signal(doc, _idx(repo))
    assert any(f.rule_id == "RS010" for f in findings)


def test_illegal_signal_state_is_error(tmp_path):
    repo = _build(tmp_path)
    doc = _load(VALID_SIGNAL.replace(
        "signal_state: SINGLE_SOURCE_SIGNAL",
        "signal_state: CORROBORATED_PATTERN"))
    findings = check_reputation_signal(doc, _idx(repo))
    assert any(f.rule_id == "RS011" for f in findings)


def test_canonical_impact_not_none_is_error(tmp_path):
    repo = _build(tmp_path)
    doc = _load(VALID_SIGNAL.replace("canonical_impact: NONE",
                                     "canonical_impact: MEDIUM"))
    findings = check_reputation_signal(doc, _idx(repo))
    assert any(f.rule_id == "RS013" for f in findings)


def test_real_artifact_path_boundary(tmp_path):
    repo = _build(tmp_path)
    doc = _load(VALID_SIGNAL, relpath="05-Evidence/signal.md")
    findings = check_reputation_signal(doc, _idx(repo))
    assert any(f.rule_id == "RS002" for f in findings)


def test_blank_source_url_on_real_artifact_is_error(tmp_path):
    repo = _build(tmp_path)
    doc = _load(VALID_SIGNAL.replace('source_url: "https://example.com/post/123"',
                                     "source_url:"))
    findings = check_reputation_signal(doc, _idx(repo))
    assert any(f.rule_id == "RS005" for f in findings)


def test_missing_independence_cluster_on_real_artifact_is_error(tmp_path):
    repo = _build(tmp_path)
    doc = _load(VALID_SIGNAL.replace('independence_cluster: "ARS-20260913-001"',
                                     "independence_cluster:"))
    findings = check_reputation_signal(doc, _idx(repo))
    assert any(f.rule_id == "RS012" for f in findings)

def test_blank_platform_on_real_artifact_is_error(tmp_path):
    repo = _build(tmp_path)
    doc = _load(VALID_SIGNAL.replace('platform: "测试论坛"', "platform:"))
    findings = check_reputation_signal(doc, _idx(repo))
    assert any(f.rule_id == "RS016" for f in findings)


def test_arbitrary_score_field_is_error(tmp_path):
    repo = _build(tmp_path)
    doc = _load(VALID_SIGNAL.replace(
        "canonical_impact: NONE", "canonical_impact: NONE\nscore_future: 1"))
    findings = check_reputation_signal(doc, _idx(repo))
    hits = [f for f in findings if f.rule_id == "RS014"]
    assert hits and "score_future" in (hits[0].details or {}).get("fields", [])


def test_malformed_enum_values_return_findings_not_exceptions(tmp_path):
    repo = _build(tmp_path)
    for field, value in (
        ("source_class", "[]"),
        ("direction", "{}"),
        ("signal_state", "[]"),
        ("canonical_impact", "[]"),
    ):
        text = VALID_SIGNAL.replace(
            f"{field}: {dict(source_class='ANONYMOUS_FIRST_HAND', direction='NEGATIVE', signal_state='SINGLE_SOURCE_SIGNAL', canonical_impact='NONE')[field]}",
            f"{field}: {value}",
        )
        doc = _load(text)
        assert _errors(check_reputation_signal(doc, _idx(repo)))


# ---------------------------------------------------------------------------
# Forbidden fields (no second Advisor/Evidence/Decision system, no score)
# ---------------------------------------------------------------------------

def test_forbidden_score_dimension_field_is_error(tmp_path):
    repo = _build(tmp_path)
    doc = _load(VALID_SIGNAL.replace("canonical_impact: NONE",
                                     "canonical_impact: NONE\nscore_mentoring: 1"))
    findings = check_reputation_signal(doc, _idx(repo))
    hits = [f for f in findings if f.rule_id == "RS014"]
    assert hits and "score_mentoring" in (hits[0].details or {}).get("fields", [])


def test_forbidden_risk_field_is_error(tmp_path):
    repo = _build(tmp_path)
    doc = _load(VALID_SIGNAL.replace("canonical_impact: NONE",
                                     "canonical_impact: NONE\nveto_risk_status: PRESENT"))
    findings = check_reputation_signal(doc, _idx(repo))
    hits = [f for f in findings if f.rule_id == "RS014"]
    assert hits and "veto_risk_status" in (hits[0].details or {}).get("fields", [])


def test_forbidden_evidence_clone_fields_are_error(tmp_path):
    repo = _build(tmp_path)
    doc = _load(VALID_SIGNAL.replace(
        "canonical_impact: NONE",
        "canonical_impact: NONE\nevidence_mode: SOURCE\nreliability: B\nsource_refs: []"))
    findings = check_reputation_signal(doc, _idx(repo))
    hits = [f for f in findings if f.rule_id == "RS014"]
    fields = set((hits[0].details or {}).get("fields", [])) if hits else set()
    assert {"evidence_mode", "reliability", "source_refs"} <= fields


def test_numeric_reputation_score_field_is_error(tmp_path):
    repo = _build(tmp_path)
    doc = _load(VALID_SIGNAL.replace("canonical_impact: NONE",
                                     "canonical_impact: NONE\nreputation_score: 3"))
    findings = check_reputation_signal(doc, _idx(repo))
    assert any(f.rule_id == "RS015" for f in findings)


# ---------------------------------------------------------------------------
# Advisor / Decision firewalls
# ---------------------------------------------------------------------------

def test_advisor_risk_evidence_reputation_signal_is_error(tmp_path):
    repo = _build(tmp_path)
    write_file(repo, "10-Reputation-Signals/2026-09-13_测试导师_信号.md", VALID_SIGNAL)
    advisor_text = VALID_ADVISOR.replace(
        "risk_evidence: []",
        'risk_evidence:\n  - "[[10-Reputation-Signals/2026-09-13_测试导师_信号]]"')
    advisor_text = advisor_text.replace(
        "hard_blocker_status:", "hard_blocker_status: PRESENT")
    doc = load_frontmatter_text(advisor_text, "03-Advisors/测试导师.md",
                                "03-Advisors/测试导师.md")
    findings = check_advisor(doc, _idx(repo), profile_version=2)
    assert any(f.rule_id == "LINK009" for f in _errors(findings))


def test_advisor_evidence_refs_reputation_signal_is_error(tmp_path):
    repo = _build(tmp_path)
    write_file(repo, "10-Reputation-Signals/2026-09-13_测试导师_信号.md", VALID_SIGNAL)
    advisor_text = VALID_ADVISOR.replace(
        "current_conclusion: \"\"",
        'current_conclusion: ""\nevidence_refs:\n  - "[[10-Reputation-Signals/2026-09-13_测试导师_信号]]"')
    doc = load_frontmatter_text(advisor_text, "03-Advisors/测试导师.md",
                                "03-Advisors/测试导师.md")
    findings = check_advisor(doc, _idx(repo), profile_version=2)
    assert any(f.rule_id == "LINK009" for f in _errors(findings))

def test_advisor_firewall_rejects_stem_only_reputation_link(tmp_path):
    repo = _build(tmp_path)
    write_file(repo, "10-Reputation-Signals/匿名信号.md", VALID_SIGNAL)
    advisor_text = VALID_ADVISOR.replace(
        "current_conclusion: \"\"",
        'current_conclusion: ""\nevidence_refs:\n  - "[[匿名信号]]"')
    doc = load_frontmatter_text(advisor_text, "03-Advisors/测试导师.md",
                                "03-Advisors/测试导师.md")
    findings = check_advisor(doc, _idx(repo), profile_version=2)
    assert any(f.rule_id == "LINK009" for f in _errors(findings))


def test_decision_evidence_reputation_signal_is_error(tmp_path):
    repo = _build(tmp_path)
    write_file(repo, "10-Reputation-Signals/2026-09-13_测试导师_信号.md", VALID_SIGNAL)
    decision_text = VALID_STATUS_DECISION.replace(
        "evidence: []",
        'evidence:\n  - "[[10-Reputation-Signals/2026-09-13_测试导师_信号]]"')
    doc = load_frontmatter_text(decision_text, "07-Decisions/d_初筛通过.md",
                                "07-Decisions/d_初筛通过.md")
    findings = check_decision(doc, _idx(repo))
    assert any(f.rule_id == "LINK008" for f in _errors(findings))


def test_decision_evidence_real_evidence_still_passes(tmp_path):
    repo = _build(tmp_path)
    decision_text = VALID_STATUS_DECISION.replace(
        "evidence: []",
        'evidence:\n  - "[[2026-09-13_测试证据]]"')
    doc = load_frontmatter_text(decision_text, "07-Decisions/d_初筛通过.md",
                                "07-Decisions/d_初筛通过.md")
    findings = check_decision(doc, _idx(repo))
    assert _errors(findings) == []


# ---------------------------------------------------------------------------
# Template semantics
# ---------------------------------------------------------------------------

ARS_TEMPLATE = """---
type: reputation-signal
canonical_state: false

advisor:
source_url: ""
platform: ""
published_at:
retrieved_at:

source_class:

dimensions: []

direction:

signal_state:

independence_cluster: ""

canonical_impact:

tags:
  - phdscout/reputation-signal
---

# 匿名口碑信号模板
"""


def test_blank_template_passes_signal_checks():
    doc = _load(ARS_TEMPLATE, relpath="90-Templates/匿名口碑信号模板.md")
    findings = check_reputation_signal(doc, LinkIndex({}))
    assert _errors(findings) == []


def test_template_must_not_carry_fake_defaults():
    doc = _load(ARS_TEMPLATE.replace("advisor:", 'advisor: "[[测试导师]]"'),
                relpath="90-Templates/匿名口碑信号模板.md")
    findings = check_template(doc)
    assert any(f.rule_id == "TPL008" for f in findings)


def test_template_with_real_signal_direction_rejected():
    doc = _load(ARS_TEMPLATE.replace("direction:", "direction: NEGATIVE"),
                relpath="90-Templates/匿名口碑信号模板.md")
    findings = check_template(doc)
    assert any(f.rule_id == "TPL008" for f in findings)
