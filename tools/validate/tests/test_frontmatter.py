"""Frontmatter parsing tests: duplicate keys, parse failure, no frontmatter."""

from __future__ import annotations

from phdscout_validate.frontmatter import load_frontmatter_text
from phdscout_validate.rules import check_duplicate_keys, check_parse


def test_valid_frontmatter():
    doc = load_frontmatter_text("---\ntype: advisor\nname: x\n---\n", "f", "f.md")
    assert doc.yaml_ok
    assert doc.data["type"] == "advisor"
    assert doc.duplicate_keys == []


def test_duplicate_key_detected():
    text = "---\ntype: advisor\ntype: school\nname: x\n---\n"
    doc = load_frontmatter_text(text, "f", "f.md")
    assert doc.yaml_ok
    assert "type" in doc.duplicate_keys
    findings = check_duplicate_keys(doc)
    assert len(findings) == 1
    assert findings[0].rule_id == "YAML001"
    assert findings[0].severity.value == "ERROR"


def test_nested_duplicate_key_detected():
    text = "---\nfoo:\n  a: 1\n  a: 2\n---\n"
    doc = load_frontmatter_text(text, "f", "f.md")
    assert "a" in doc.duplicate_keys


def test_parse_failure_is_error():
    text = "---\ntype: [unclosed\n---\n"
    doc = load_frontmatter_text(text, "f", "f.md")
    assert not doc.yaml_ok
    findings = check_parse(doc)
    assert len(findings) == 1
    assert findings[0].rule_id == "YAML002"


def test_no_frontmatter_is_not_error():
    doc = load_frontmatter_text("plain body text", "f", "f.md")
    assert not doc.has_frontmatter
    assert doc.yaml_ok
    assert check_parse(doc) == []


def test_doctoral_supervisor_unquoted_parses_as_bool():
    text = "---\ntype: advisor\ndoctoral_supervisor: yes\n---\n"
    doc = load_frontmatter_text(text, "f", "f.md")
    # PyYAML parses `yes` as boolean True under YAML 1.1.
    assert doc.data.get("doctoral_supervisor") is True
