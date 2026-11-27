"""V1.1 validator final hardening regression tests.

HARDENING-A: staged LinkIndex / Profile baseline must come from the FULL Git
             index snapshot (next-commit state), never the working tree.
HARDENING-B: Regional shadow detection is structural (uppercase snake-case
             STATUS keys), future-proof, not a region-prefix whitelist.
HARDENING-C: malformed score values produce SCORE001 findings and never crash
             the validator (no coercion, no misleading SCORE003 cascade,
             CLI exit 1 not 2).
"""

from __future__ import annotations

import os
import subprocess
import sys

from phdscout_validate import git_checks
from phdscout_validate.frontmatter import load_frontmatter, load_frontmatter_text
from phdscout_validate.links import LinkIndex
from phdscout_validate.model import Options, Severity
from phdscout_validate.rules import (
    check_advisor,
    check_regional_scan,
    check_template,
)
from phdscout_validate.runner import run_full, run_staged

from .conftest import (
    VALID_ADVISOR,
    VALID_REGIONAL,
    VALID_SCHOOL,
    VALID_SCORED_ADVISOR,
    build_repo,
    write_file,
)


def _load(text, relpath="03-Advisors/x.md"):
    return load_frontmatter_text(text, relpath, relpath)


def _index_from(repo):
    from phdscout_validate.frontmatter import load_all_markdown
    docs = load_all_markdown(repo, [
        "00-Home", "01-Profile", "02-Schools", "03-Advisors",
        "04-Research-Areas", "05-Evidence", "06-Comparisons",
        "07-Decisions", "08-Logs", "09-Contacts", "90-Templates", "99-System",
    ])
    by_rel = {d.relpath: d for d in docs if d.has_frontmatter}
    return LinkIndex(by_rel)


def _git(repo, *args):
    subprocess.run(["git", "-C", repo, *args], check=True)


# ---------------------------------------------------------------------------
# HARDENING-A: staged dependency resolution from the full Git index snapshot
# ---------------------------------------------------------------------------

def test_a1_single_advisor_staged_with_existing_deps(git_repo_root):
    """HEAD/index already has School + Research Area; only the Advisor is
    staged -> LINK001 / LINK002 must not fire."""
    repo = git_repo_root
    advisor = "03-Advisors/测试导师.md"
    with open(f"{repo}/{advisor}", encoding="utf-8") as f:
        content = f.read()
    write_file(repo, advisor, content.replace('next_action: ""', 'next_action: "核验招生"'))
    _git(repo, "add", advisor)

    findings = run_staged(Options(repo=repo, staged=True))
    assert [f for f in findings if f.rule_id in ("LINK001", "LINK002")] == []
    assert [f for f in findings if f.severity == Severity.ERROR] == []


def test_a2_unstaged_untracked_school_must_not_rescue_staged_advisor(git_repo_root):
    """An untracked (never staged) School must NOT satisfy a staged Advisor's
    school link: after commit the School would not exist -> LINK001 ERROR.

    This is the regression that kills the old 'working tree + staged override'
    implementation.
    """
    repo = git_repo_root
    # Untracked school: never git add'ed.
    write_file(repo, "02-Schools/未暂存大学.md",
               VALID_SCHOOL.replace('name: "测试大学"', 'name: "未暂存大学"'))
    advisor = "03-Advisors/测试导师.md"
    content = VALID_ADVISOR.replace('school: "测试大学"', 'school: "未暂存大学"')
    write_file(repo, advisor, content)
    _git(repo, "add", advisor)

    findings = run_staged(Options(repo=repo, staged=True))
    assert any(f.rule_id == "LINK001" and f.severity == Severity.ERROR
               for f in findings)


def test_a3_staged_school_and_advisor_pass(git_repo_root):
    """School + Advisor both staged -> the staged School participates in
    resolution -> LINK001 PASS."""
    repo = git_repo_root
    write_file(repo, "02-Schools/新大学.md",
               VALID_SCHOOL.replace('name: "测试大学"', 'name: "新大学"'))
    advisor = "03-Advisors/测试导师.md"
    content = VALID_ADVISOR.replace('school: "测试大学"', 'school: "新大学"')
    write_file(repo, advisor, content)
    _git(repo, "add", "02-Schools/新大学.md", advisor)

    findings = run_staged(Options(repo=repo, staged=True))
    assert not any(f.rule_id == "LINK001" for f in findings)
    assert [f for f in findings if f.severity == Severity.ERROR] == []


def test_a4_unstaged_dependency_modification_ignored(git_repo_root):
    """An unstaged working-tree modification (school type school -> evidence)
    must not pollute the index snapshot; the index still sees type: school
    -> LINK001 PASS for a staged Advisor."""
    repo = git_repo_root
    school = "02-Schools/测试大学.md"
    with open(f"{repo}/{school}", encoding="utf-8") as f:
        sc = f.read()
    write_file(repo, school, sc.replace("type: school", "type: evidence"))  # NOT staged

    advisor = "03-Advisors/测试导师.md"
    with open(f"{repo}/{advisor}", encoding="utf-8") as f:
        ac = f.read()
    write_file(repo, advisor, ac.replace('next_action: ""', 'next_action: "核验"'))
    _git(repo, "add", advisor)

    findings = run_staged(Options(repo=repo, staged=True))
    assert not any(f.rule_id == "LINK001" for f in findings)


def test_a5_staged_profile_version_respected(git_repo_root):
    """Staged Profile bump (2 -> 3) + staged Advisor score_profile_version 3
    -> index profile_version = 3 -> no stale warning."""
    repo = git_repo_root
    profile = "01-Profile/博士申请画像.md"
    with open(f"{repo}/{profile}", encoding="utf-8") as f:
        pc = f.read()
    write_file(repo, profile, pc.replace("profile_version: 2", "profile_version: 3"))
    advisor = "03-Advisors/已评分导师.md"
    with open(f"{repo}/{advisor}", encoding="utf-8") as f:
        ac = f.read()
    write_file(repo, advisor, ac.replace("score_profile_version: 2", "score_profile_version: 3"))
    _git(repo, "add", profile, advisor)

    findings = run_staged(Options(repo=repo, staged=True))
    assert not any(f.rule_id == "ADV_V11_PROFILE_STALE" for f in findings)


def test_a6_unstaged_profile_version_ignored(git_repo_root):
    """Unstaged working-tree Profile bump (2 -> 3) must NOT affect the staged
    gate: index profile_version stays 2, Advisor score_profile_version 2
    matches -> no stale warning."""
    repo = git_repo_root
    profile = "01-Profile/博士申请画像.md"
    with open(f"{repo}/{profile}", encoding="utf-8") as f:
        pc = f.read()
    write_file(repo, profile, pc.replace("profile_version: 2", "profile_version: 3"))  # NOT staged

    advisor = "03-Advisors/已评分导师.md"
    with open(f"{repo}/{advisor}", encoding="utf-8") as f:
        ac = f.read()
    write_file(repo, advisor, ac.replace('next_action: ""', 'next_action: "核验"'))
    _git(repo, "add", advisor)

    findings = run_staged(Options(repo=repo, staged=True))
    assert not any(f.rule_id == "ADV_V11_PROFILE_STALE" for f in findings)


# ---------------------------------------------------------------------------
# HARDENING-B: structural regional shadow detection (no region whitelist)
# ---------------------------------------------------------------------------

def test_b1_legacy_shadow_full_warning(tmp_path):
    """Legacy SHAANXI_CORE_SCAN_STATUS -> full mode REG004 WARNING."""
    repo = build_repo(tmp_path)
    text = VALID_REGIONAL.replace(
        "discovery_status:",
        "discovery_status:\nSHAANXI_CORE_SCAN_STATUS: PARTIAL",
    )
    doc = _load(text, "02-Schools/测试省.md")
    findings = check_regional_scan(doc)
    w = [f for f in findings if f.rule_id == "REG004"]
    assert len(w) == 1 and w[0].severity == Severity.WARNING


def test_b2_hunan_new_shadow_staged_error(git_repo_root):
    """New HUNAN_CORE_SCAN_STATUS (region NOT in any whitelist) staged on a
    fresh regional scan -> REG_STAGED_NEW_SHADOW ERROR."""
    repo = git_repo_root
    path = "02-Schools/测试省高校初筛.md"
    legacy = ("---\ntype: regional-scan\nname: 测试省\nprovince: 测试省\n"
              "discovery_mode:\ndiscovery_status:\n---\n# 正文\n")
    write_file(repo, path, legacy)
    _git(repo, "add", path)
    _git(repo, "commit", "-q", "-m", "add regional")

    content = legacy.replace(
        "discovery_status:", "HUNAN_CORE_SCAN_STATUS: PARTIAL\ndiscovery_status:")
    write_file(repo, path, content)
    _git(repo, "add", path)

    doc = load_frontmatter(f"{repo}/{path}", path)
    findings = git_checks.check_staged_regional_shadow(repo, {path: doc})
    assert any(f.rule_id == "REG_STAGED_NEW_SHADOW" for f in findings)


def test_b3_anhui_new_shadow_staged_error(git_repo_root):
    """New ANHUI_CORE_SCAN_STATUS (explicit Governance example) -> staged
    ERROR even though ANHUI is not a known prefix."""
    repo = git_repo_root
    path = "02-Schools/测试省高校初筛.md"
    legacy = ("---\ntype: regional-scan\nname: 测试省\nprovince: 测试省\n"
              "discovery_mode:\ndiscovery_status:\n---\n# 正文\n")
    write_file(repo, path, legacy)
    _git(repo, "add", path)
    _git(repo, "commit", "-q", "-m", "add regional")

    content = legacy.replace(
        "discovery_status:", "ANHUI_CORE_SCAN_STATUS: PARTIAL\ndiscovery_status:")
    write_file(repo, path, content)
    _git(repo, "add", path)

    doc = load_frontmatter(f"{repo}/{path}", path)
    findings = git_checks.check_staged_regional_shadow(repo, {path: doc})
    assert any(f.rule_id == "REG_STAGED_NEW_SHADOW" for f in findings)


def test_b4_existing_shadow_body_only_no_error(git_repo_root):
    """Existing regional scan whose HEAD already has HUNAN_OLD_STATUS, only
    the body is modified -> NO staged new-shadow ERROR; full mode may still
    emit REG004 WARNING for the historical key."""
    repo = git_repo_root
    path = "02-Schools/测试省高校初筛.md"
    legacy = ("---\ntype: regional-scan\nname: 测试省\nprovince: 测试省\n"
              "HUNAN_OLD_STATUS: PARTIAL\n"
              "discovery_mode:\ndiscovery_status:\n---\n# 正文\n")
    write_file(repo, path, legacy)
    _git(repo, "add", path)
    _git(repo, "commit", "-q", "-m", "add regional")

    write_file(repo, path, legacy + "extra body line\n")
    _git(repo, "add", path)

    doc = load_frontmatter(f"{repo}/{path}", path)
    staged = git_checks.check_staged_regional_shadow(repo, {path: doc})
    assert not any(f.rule_id == "REG_STAGED_NEW_SHADOW" for f in staged)
    full = check_regional_scan(doc)
    assert any(f.rule_id == "REG004" for f in full)


def test_b5_totally_new_region_status_staged_error(git_repo_root):
    """Existing regional scan gains a brand-new TOTALLY_NEW_REGION_STATUS
    via the staged diff -> REG_STAGED_NEW_SHADOW ERROR."""
    repo = git_repo_root
    path = "02-Schools/测试省高校初筛.md"
    legacy = ("---\ntype: regional-scan\nname: 测试省\nprovince: 测试省\n"
              "discovery_mode:\ndiscovery_status:\n---\n# 正文\n")
    write_file(repo, path, legacy)
    _git(repo, "add", path)
    _git(repo, "commit", "-q", "-m", "add regional")

    content = legacy.replace(
        "discovery_status:",
        "TOTALLY_NEW_REGION_STATUS: PARTIAL\ndiscovery_status:")
    write_file(repo, path, content)
    _git(repo, "add", path)

    doc = load_frontmatter(f"{repo}/{path}", path)
    findings = git_checks.check_staged_regional_shadow(repo, {path: doc})
    assert any(f.rule_id == "REG_STAGED_NEW_SHADOW" for f in findings)


def test_b6_api_url_not_false_positive(git_repo_root):
    """Uppercase non-status key (API_URL) must NOT trigger any regional
    shadow detector: no REG004 (full), no TPL006 (template), no
    REG_STAGED_NEW_SHADOW (staged new scan)."""
    repo = git_repo_root
    text = VALID_REGIONAL.replace(
        "discovery_status:", "API_URL: https://example.com\ndiscovery_status:")

    doc = _load(text, "02-Schools/测试省.md")
    assert not any(f.rule_id == "REG004" for f in check_regional_scan(doc))

    tpl = _load(text, "90-Templates/区域扫描模板.md")
    assert not any(f.rule_id == "TPL006" for f in check_template(tpl))

    path = "02-Schools/新区域扫描.md"
    write_file(repo, path, text)
    _git(repo, "add", path)
    staged_doc = load_frontmatter(f"{repo}/{path}", path)
    findings = git_checks.check_staged_regional_shadow(repo, {path: staged_doc})
    assert not any(f.rule_id == "REG_STAGED_NEW_SHADOW" for f in findings)


# ---------------------------------------------------------------------------
# HARDENING-C: malformed score values -> SCORE001, never crash
# ---------------------------------------------------------------------------

def test_c1_string_score_score001_no_crash(tmp_path):
    repo = build_repo(tmp_path)
    text = VALID_SCORED_ADVISOR.replace(
        "score_research_fit: 4", 'score_research_fit: "4"')
    doc = _load(text)
    findings = check_advisor(doc, _index_from(repo), profile_version=2)
    assert any(f.rule_id == "SCORE001" for f in findings)


def test_c2_float_score_score001_no_crash(tmp_path):
    repo = build_repo(tmp_path)
    text = VALID_SCORED_ADVISOR.replace(
        "score_research_fit: 4", "score_research_fit: 4.0")
    doc = _load(text)
    findings = check_advisor(doc, _index_from(repo), profile_version=2)
    assert any(f.rule_id == "SCORE001" for f in findings)


def test_c3_bool_score_score001_no_crash(tmp_path):
    repo = build_repo(tmp_path)
    text = VALID_SCORED_ADVISOR.replace(
        "score_research_fit: 4", "score_research_fit: true")
    doc = _load(text)
    findings = check_advisor(doc, _index_from(repo), profile_version=2)
    assert any(f.rule_id == "SCORE001" for f in findings)


def test_c4_invalid_dimension_no_misleading_score003(tmp_path):
    """Legal scores + one malformed string + non-empty score_total:
    SCORE001 is the root cause; the unreliable total must NOT produce a
    misleading SCORE003 cascade."""
    repo = build_repo(tmp_path)
    text = VALID_SCORED_ADVISOR.replace(
        "score_research_fit: 4", 'score_research_fit: "4"')
    doc = _load(text)
    findings = check_advisor(doc, _index_from(repo), profile_version=2)
    assert any(f.rule_id == "SCORE001" for f in findings)
    assert not any(f.rule_id == "SCORE003" for f in findings)


def _cli(repo: str):
    here = os.path.dirname(os.path.abspath(__file__))
    validate_py = os.path.join(os.path.dirname(here), "validate.py")
    return subprocess.run(
        [sys.executable, validate_py, "--repo", repo],
        capture_output=True, text=True,
    )


def test_c5_cli_malformed_score_exits_1_not_2(tmp_path):
    """A repo containing a string score must complete validation with
    SCORE001 ERROR and exit code 1 -- never an operational crash (exit 2)."""
    repo = build_repo(tmp_path)
    os.makedirs(os.path.join(repo, "99-System"), exist_ok=True)
    advisor = "03-Advisors/已评分导师.md"
    content = VALID_SCORED_ADVISOR.replace(
        "score_research_fit: 4", 'score_research_fit: "4"')
    write_file(repo, advisor, content)

    r = _cli(repo)
    assert r.returncode == 1, f"stdout={r.stdout}\nstderr={r.stderr}"
    assert "SCORE001" in r.stdout
    assert "crashed" not in r.stderr


def test_staged_malformed_score_is_finding_not_crash(git_repo_root):
    """Staged smoke (Scenario 5): string score staged -> validation ERROR,
    not an operational crash (exit 1, SCORE001 present)."""
    repo = git_repo_root
    os.makedirs(os.path.join(repo, "99-System"), exist_ok=True)
    advisor = "03-Advisors/已评分导师.md"
    with open(f"{repo}/{advisor}", encoding="utf-8") as f:
        content = f.read()
    write_file(repo, advisor, content.replace(
        "score_research_fit: 4", 'score_research_fit: "4"'))
    _git(repo, "add", advisor)

    r = _cli(repo)  # full mode also covers the finding path
    assert r.returncode == 1
    findings = run_staged(Options(repo=repo, staged=True))
    assert any(f.rule_id == "SCORE001" for f in findings)
    assert not any(f.rule_id == "SCORE003" for f in findings)
