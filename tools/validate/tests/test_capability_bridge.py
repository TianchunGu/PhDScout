"""DM-5 Capability Inventory / Capability Bridge contract regressions."""

from __future__ import annotations

import pytest

from phdscout_validate.capability_bridge import (
    check_capability_bridge,
    check_capability_inventory,
    derive_pivot_cost,
)
from phdscout_validate.frontmatter import load_all_markdown, load_frontmatter
from phdscout_validate.links import LinkIndex
from phdscout_validate.model import Severity
from tests.conftest import VALID_ADVISOR, build_repo, write_file


def _inventory(*, capability_id="gpu-engineering", label="GPU engineering",
               summary="Implemented GPU kernels.", boundary="No distributed stack.",
               refs='["[[2026-08-23_测试大学_测试导师_学院官网]]"]',
               extra=""):
    return f"""---
type: profile
profile_version: 2
as_of: 2026-08-21
capability_inventory_contract_version: 1
capability_inventory_version: 1
capability_inventory_as_of: 2026-09-04
capabilities:
  - capability_id: {capability_id}
    label: "{label}"
    summary: "{summary}"
    evidence_refs: {refs}
    boundary: "{boundary}"
{extra}tags: [phdscout/profile]
---

# Profile
"""


def _bridge(*, requirements=None, mappings=None, pivot="LOW", version=1,
            bridge_version=1, extra=""):
    requirements = requirements or [
        {
            "requirement_id": "req-gpu",
            "label": "GPU systems engineering",
            "role": "CORE",
            "refs": '["[[2026-08-23_测试大学_测试导师_学院官网]]"]',
        }
    ]
    mappings = mappings or [
        {
            "requirement_id": "req-gpu",
            "transfer_class": "DIRECT",
            "capability_ids": "[gpu-engineering]",
            "rationale": "Existing kernel implementation directly covers the systems method; project adaptation remains.",
        }
    ]
    req_lines = []
    for req in requirements:
        req_lines.extend([
            f"  - requirement_id: {req['requirement_id']}",
            f"    label: \"{req.get('label', 'Requirement')}\"",
            f"    role: {req.get('role', 'CORE')}",
            f"    advisor_evidence_refs: {req.get('refs', '[]')}",
        ])
    map_lines = []
    for mapping in mappings:
        map_lines.extend([
            f"  - requirement_id: {mapping['requirement_id']}",
            f"    transfer_class: {mapping.get('transfer_class', 'DIRECT')}",
            f"    applicant_capability_ids: {mapping.get('capability_ids', '[]')}",
            f"    rationale: \"{mapping.get('rationale', 'Substantive mapping rationale.')}\"",
        ])
    block = "\n".join([
        f"capability_bridge_contract_version: {version}",
        "capability_bridge:",
        f"  capability_inventory_version: {bridge_version}",
        "  assessed_at: 2026-09-04",
        "  requirements:",
        *[f"  {line}" for line in req_lines],
        "  mappings:",
        *[f"  {line}" for line in map_lines],
        f"  pivot_cost_class: {pivot}",
        *([f"  {extra}"] if extra else []),
    ])
    return VALID_ADVISOR.replace("current_conclusion: \"\"", block + "\ncurrent_conclusion: \"\"")


def _context(root):
    docs = load_all_markdown(root, ["01-Profile", "02-Schools", "03-Advisors",
                                    "04-Research-Areas", "05-Evidence"])
    by_rel = {doc.relpath: doc for doc in docs if doc.has_frontmatter}
    profile = next(doc for doc in docs if doc.relpath.startswith("01-Profile/"))
    return docs, LinkIndex(by_rel), profile


def _prepare(tmp_path, *, profile_text=None, advisor_text=None):
    root = build_repo(tmp_path)
    write_file(root, "01-Profile/博士申请画像.md", profile_text or _inventory())
    if advisor_text is not None:
        write_file(root, "03-Advisors/测试导师.md", advisor_text)
    docs, index, profile = _context(root)
    advisor = next(doc for doc in docs if doc.relpath == "03-Advisors/测试导师.md")
    return root, index, profile, advisor


def _rule_ids(findings):
    return {finding.rule_id for finding in findings}


def test_valid_inventory(tmp_path):
    _, index, profile, _ = _prepare(tmp_path)
    assert check_capability_inventory(profile, index) == []


def test_legacy_profile_without_inventory_is_allowed(tmp_path):
    root = build_repo(tmp_path)
    _, index, profile = _context(root)
    assert check_capability_inventory(profile, index) == []


def test_duplicate_capability_id(tmp_path):
    duplicate = """  - capability_id: gpu-engineering
    label: "Duplicate"
    summary: "Duplicate current demonstration."
    evidence_refs: ["[[2026-08-23_测试大学_测试导师_学院官网]]"]
    boundary: "Duplicate boundary."
"""
    _, index, profile, _ = _prepare(
        tmp_path, profile_text=_inventory(extra=duplicate))
    assert "CAP008" in _rule_ids(check_capability_inventory(profile, index))


def test_invalid_capability_slug(tmp_path):
    _, index, profile, _ = _prepare(
        tmp_path, profile_text=_inventory(capability_id="GPU Bad"))
    assert "CAP007" in _rule_ids(check_capability_inventory(profile, index))


@pytest.mark.parametrize("field,value", [
    ("label", ""), ("summary", ""), ("boundary", ""),
])
def test_blank_capability_text(tmp_path, field, value):
    kwargs = {field: value}
    _, index, profile, _ = _prepare(
        tmp_path, profile_text=_inventory(**kwargs))
    assert "CAP009" in _rule_ids(check_capability_inventory(profile, index))


def test_capability_evidence_refs_required(tmp_path):
    _, index, profile, _ = _prepare(
        tmp_path, profile_text=_inventory(refs="[]"))
    assert "CAP010" in _rule_ids(check_capability_inventory(profile, index))


def test_capability_evidence_ref_must_resolve(tmp_path):
    _, index, profile, _ = _prepare(
        tmp_path, profile_text=_inventory(refs='["[[不存在]]"]'))
    assert "CAP011" in _rule_ids(check_capability_inventory(profile, index))


@pytest.mark.parametrize("forbidden_field", [
    "skill_score", "match_score_v2", "fit_probability",
])
def test_capability_forbidden_score_field(tmp_path, forbidden_field):
    extra = f"    {forbidden_field}: 9\n"
    text = _inventory().replace("    boundary: \"No distributed stack.\"\n",
                                "    boundary: \"No distributed stack.\"\n" + extra)
    _, index, profile, _ = _prepare(tmp_path, profile_text=text)
    assert "CAP012" in _rule_ids(check_capability_inventory(profile, index))


def test_valid_bridge(tmp_path):
    _, index, profile, advisor = _prepare(tmp_path, advisor_text=_bridge())
    assert check_capability_bridge(advisor, index, profile) == []


def test_invalid_requirement_role(tmp_path):
    req = [{"requirement_id": "req-gpu", "role": "MUST_HAVE"}]
    _, index, profile, advisor = _prepare(
        tmp_path, advisor_text=_bridge(requirements=req))
    assert "CBR012" in _rule_ids(check_capability_bridge(advisor, index, profile))


def test_duplicate_requirement_id(tmp_path):
    req = [{"requirement_id": "req-gpu"}, {"requirement_id": "req-gpu"}]
    _, index, profile, advisor = _prepare(
        tmp_path, advisor_text=_bridge(requirements=req))
    assert "CBR010" in _rule_ids(check_capability_bridge(advisor, index, profile))


@pytest.mark.parametrize("refs,rule", [("[]", "CBR013"), ('["[[不存在]]"]', "CBR014")])
def test_requirement_evidence(tmp_path, refs, rule):
    req = [{"requirement_id": "req-gpu", "refs": refs}]
    _, index, profile, advisor = _prepare(
        tmp_path, advisor_text=_bridge(requirements=req))
    assert rule in _rule_ids(check_capability_bridge(advisor, index, profile))


@pytest.mark.parametrize("transfer,capability_ids,expected_error", [
    ("DIRECT", "[gpu-engineering]", None),
    ("DIRECT", "[]", "CBR022"),
    ("TRANSFERABLE", "[gpu-engineering]", None),
    ("TRANSFERABLE", "[]", "CBR022"),
    ("NEW_LEARNING", "[]", None),
    ("UNRESOLVED", "[]", None),
])
def test_transfer_class_capability_cardinality(
        tmp_path, transfer, capability_ids, expected_error):
    mapping = [{"requirement_id": "req-gpu", "transfer_class": transfer,
                "capability_ids": capability_ids}]
    pivot = {"DIRECT": "LOW", "TRANSFERABLE": "MEDIUM",
             "NEW_LEARNING": "HIGH", "UNRESOLVED": "UNRESOLVED"}[transfer]
    _, index, profile, advisor = _prepare(
        tmp_path, advisor_text=_bridge(mappings=mapping, pivot=pivot))
    ids = _rule_ids(check_capability_bridge(advisor, index, profile))
    assert (expected_error in ids) if expected_error else ("CBR022" not in ids)


def test_unknown_capability_id(tmp_path):
    mapping = [{"requirement_id": "req-gpu", "capability_ids": "[unknown]"}]
    _, index, profile, advisor = _prepare(
        tmp_path, advisor_text=_bridge(mappings=mapping))
    assert "CBR023" in _rule_ids(check_capability_bridge(advisor, index, profile))


def test_mapping_duplicate_missing_and_orphan(tmp_path):
    requirements = [{"requirement_id": "req-a"}, {"requirement_id": "req-b"}]
    mappings = [
        {"requirement_id": "req-a", "capability_ids": "[gpu-engineering]"},
        {"requirement_id": "req-a", "capability_ids": "[gpu-engineering]"},
        {"requirement_id": "req-orphan", "capability_ids": "[gpu-engineering]"},
    ]
    _, index, profile, advisor = _prepare(
        tmp_path, advisor_text=_bridge(requirements=requirements, mappings=mappings))
    ids = _rule_ids(check_capability_bridge(advisor, index, profile))
    assert {"CBR018", "CBR019", "CBR025"} <= ids


@pytest.mark.parametrize("classes,expected", [
    (["DIRECT", "TRANSFERABLE"], "LOW"),
    (["TRANSFERABLE", "TRANSFERABLE"], "MEDIUM"),
    (["DIRECT", "NEW_LEARNING"], "MEDIUM"),
    (["NEW_LEARNING", "NEW_LEARNING"], "HIGH"),
    (["DIRECT", "UNRESOLVED"], "UNRESOLVED"),
])
def test_pivot_rules(classes, expected):
    requirements = [
        {"requirement_id": f"req-{pos}", "role": "CORE"}
        for pos, _ in enumerate(classes)
    ]
    mappings = [
        {"requirement_id": f"req-{pos}", "transfer_class": transfer}
        for pos, transfer in enumerate(classes)
    ]
    assert derive_pivot_cost(requirements, mappings) == expected


def test_secondary_does_not_affect_pivot():
    requirements = [
        {"requirement_id": "req-core", "role": "CORE"},
        {"requirement_id": "req-secondary", "role": "SECONDARY"},
    ]
    mappings = [
        {"requirement_id": "req-core", "transfer_class": "DIRECT"},
        {"requirement_id": "req-secondary", "transfer_class": "NEW_LEARNING"},
    ]
    assert derive_pivot_cost(requirements, mappings) == "LOW"


def test_stored_pivot_mismatch(tmp_path):
    _, index, profile, advisor = _prepare(
        tmp_path, advisor_text=_bridge(pivot="HIGH"))
    assert "CBR027" in _rule_ids(check_capability_bridge(advisor, index, profile))


def test_stale_bridge_warning_full_error_staged(tmp_path):
    _, index, profile, advisor = _prepare(
        tmp_path, advisor_text=_bridge(bridge_version=2))
    full = [f for f in check_capability_bridge(advisor, index, profile)
            if f.rule_id == "CBR005"]
    staged = [f for f in check_capability_bridge(advisor, index, profile, staged=True)
              if f.rule_id == "CBR005"]
    assert full[0].severity == Severity.WARNING
    assert staged[0].severity == Severity.ERROR


def test_bridge_forbidden_score_field(tmp_path):
    _, index, profile, advisor = _prepare(
        tmp_path, advisor_text=_bridge(extra="pivot_score: 1"))
    assert "CBR028" in _rule_ids(check_capability_bridge(advisor, index, profile))
