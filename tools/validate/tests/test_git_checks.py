"""Git-staged regression tests (§57-60): temp git repo in tmp_path."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from phdscout_validate import git_checks
from phdscout_validate.frontmatter import load_frontmatter

from .conftest import VALID_SCORED_ADVISOR, write_file


def _status(repo):
    r = subprocess.run(["git", "-C", repo, "status", "--porcelain"],
                       capture_output=True, text=True)
    return r.stdout


def test_move_cannot_hide_advisor_status_or_score_changes(git_repo_root):
    repo = git_repo_root
    old = "03-Advisors/已评分导师.md"
    new = "03-Advisors/测试大学/已评分导师.md"
    legacy = VALID_SCORED_ADVISOR.replace("score_profile_version: 2", "score_profile_version:")\
                                 .replace("score_as_of: 2026-08-22", "score_as_of:")
    write_file(repo, old, legacy)
    subprocess.run(["git", "-C", repo, "add", old], check=True)
    subprocess.run(["git", "-C", repo, "commit", "-q", "-m", "legacy"], check=True)
    write_file(repo, new, legacy)
    Path(repo, old).unlink()
    subprocess.run(["git", "-C", repo, "add", old, new], check=True)
    doc = load_frontmatter(f"{repo}/{new}", new)
    assert git_checks.staged_relocations(repo)[new] == old
    assert not git_checks.check_staged_score_binding(repo, {new: doc})
    changed = legacy.replace("score_research_fit: 4", "score_research_fit: 5")
    changed = changed.replace("status: 待初筛", "status: 初筛通过")
    write_file(repo, new, changed)
    subprocess.run(["git", "-C", repo, "add", new], check=True)
    doc = load_frontmatter(f"{repo}/{new}", new)
    assert any(f.rule_id == "ADV_STAGED_SCORE" for f in git_checks.check_staged_score_binding(repo, {new: doc}))
    assert any(f.rule_id == "DEC_STAGED_STATUS_CHANGE" for f in git_checks.check_staged_status_decision(repo, {new: doc}))


def test_staged_deleted_file_does_not_read_recreated_working_copy(git_repo_root):
    from phdscout_validate.model import Options
    from phdscout_validate.runner import run_staged
    repo = git_repo_root
    path = "03-Advisors/测试导师.md"
    subprocess.run(["git", "-C", repo, "rm", "-q", path], check=True)
    write_file(repo, path, "---\ntype: forbidden-type\n---\n")
    findings = run_staged(Options(repo=repo))
    assert not any(f.path == path for f in findings)


def test_staged_status_change_without_decision_error(git_repo_root):
    repo = git_repo_root
    advisor = "03-Advisors/测试导师.md"
    with open(f"{repo}/{advisor}", encoding="utf-8") as f:
        content = f.read()
    content = content.replace("status: 待初筛", "status: 初筛通过")
    write_file(repo, advisor, content)
    subprocess.run(["git", "-C", repo, "add", advisor], check=True)

    doc = load_frontmatter(f"{repo}/{advisor}", advisor)
    findings = git_checks.check_staged_status_decision(repo, {advisor: doc})
    assert any(f.rule_id == "DEC_STAGED_STATUS_CHANGE" for f in findings)


def test_staged_status_change_with_decision_pass(git_repo_root):
    repo = git_repo_root
    advisor = "03-Advisors/测试导师.md"
    with open(f"{repo}/{advisor}", encoding="utf-8") as f:
        content = f.read()
    content = content.replace("status: 待初筛", "status: 初筛通过")
    write_file(repo, advisor, content)

    decision = ("---\ntype: decision\nadvisor: \"[[测试导师]]\"\ndecision_date: 2026-08-23\n"
                "from_status: 待初筛\nto_status: 初筛通过\nreason: t\nevidence: []\n---\n")
    dec_path = "07-Decisions/2026-08-23_测试大学_测试导师_初筛通过.md"
    write_file(repo, dec_path, decision)

    subprocess.run(["git", "-C", repo, "add", advisor, dec_path], check=True)

    docs = {
        advisor: load_frontmatter(f"{repo}/{advisor}", advisor),
        dec_path: load_frontmatter(f"{repo}/{dec_path}", dec_path),
    }
    findings = git_checks.check_staged_status_decision(repo, docs)
    assert not any(f.rule_id == "DEC_STAGED_STATUS_CHANGE" for f in findings)


def test_staged_legacy_score_untouched_warning_not_error(git_repo_root):
    """Case A: legacy advisor with score_total but no profile binding; only
    title changes -> WARNING (full rule), not staged ERROR."""
    repo = git_repo_root
    advisor = "03-Advisors/已评分导师.md"
    # Simulate legacy: strip profile binding from HEAD? Simpler: add a legacy
    # scored advisor without binding into the repo, commit, then touch title.
    legacy = VALID_SCORED_ADVISOR.replace("score_profile_version: 2", "score_profile_version:")\
                                 .replace("score_as_of: 2026-08-22", "score_as_of:")
    write_file(repo, advisor, legacy)
    subprocess.run(["git", "-C", repo, "add", advisor], check=True)
    subprocess.run(["git", "-C", repo, "commit", "-q", "-m", "add legacy"], check=True)

    # Now modify only `title` (add a title field).
    content = legacy.replace('city: "成都"', 'city: "成都"\ntitle: "教授"')
    write_file(repo, advisor, content)
    subprocess.run(["git", "-C", repo, "add", advisor], check=True)

    doc = load_frontmatter(f"{repo}/{advisor}", advisor)
    findings = git_checks.check_staged_score_binding(repo, {advisor: doc})
    # no score field changed -> no staged ERROR
    assert not any(f.rule_id == "ADV_STAGED_SCORE" for f in findings)


def test_staged_score_modified_without_binding_error(git_repo_root):
    """Case B: same legacy advisor, this time changing a score field ->
    staged ERROR."""
    repo = git_repo_root
    advisor = "03-Advisors/已评分导师.md"
    legacy = VALID_SCORED_ADVISOR.replace("score_profile_version: 2", "score_profile_version:")\
                                 .replace("score_as_of: 2026-08-22", "score_as_of:")
    write_file(repo, advisor, legacy)
    subprocess.run(["git", "-C", repo, "add", advisor], check=True)
    subprocess.run(["git", "-C", repo, "commit", "-q", "-m", "add legacy"], check=True)

    content = legacy.replace("score_research_fit: 4", "score_research_fit: 5")
    write_file(repo, advisor, content)
    subprocess.run(["git", "-C", repo, "add", advisor], check=True)

    doc = load_frontmatter(f"{repo}/{advisor}", advisor)
    findings = git_checks.check_staged_score_binding(repo, {advisor: doc})
    assert any(f.rule_id == "ADV_STAGED_SCORE" for f in findings)


@pytest.mark.parametrize("edit", ["adjacent_action", "adjacent_conclusion", "body_score_text"])
def test_legacy_score_context_and_body_do_not_require_rebinding(git_repo_root, edit):
    """A nearby action edit or prose score label is not a new formal score."""
    repo = git_repo_root
    advisor = "03-Advisors/已评分导师.md"
    legacy = VALID_SCORED_ADVISOR.replace("score_profile_version: 2", "score_profile_version:")\
                                 .replace("score_as_of: 2026-08-22", "score_as_of:")
    write_file(repo, advisor, legacy)
    subprocess.run(["git", "-C", repo, "add", advisor], check=True)
    subprocess.run(["git", "-C", repo, "commit", "-q", "-m", "add legacy"], check=True)
    if edit == "adjacent_action":
        content = legacy.replace('next_action: ""', 'next_action: "核验2027招生细则"')
    elif edit == "adjacent_conclusion":
        content = legacy.replace('current_conclusion: ""', 'current_conclusion: "招生名额仍未知"')
    else:
        content = legacy + "历史说明 score_total: 54，当前评分未改。\n"
    write_file(repo, advisor, content)
    subprocess.run(["git", "-C", repo, "add", advisor], check=True)
    doc = load_frontmatter(f"{repo}/{advisor}", advisor)
    findings = git_checks.check_staged_score_binding(repo, {advisor: doc})
    assert not any(f.rule_id == "ADV_STAGED_SCORE" for f in findings)


def test_removing_existing_score_dimension_requires_binding(git_repo_root):
    """Removing a known score is a semantic score change as well."""
    repo = git_repo_root
    advisor = "03-Advisors/已评分导师.md"
    legacy = VALID_SCORED_ADVISOR.replace("score_profile_version: 2", "score_profile_version:")\
                                 .replace("score_as_of: 2026-08-22", "score_as_of:")
    write_file(repo, advisor, legacy)
    subprocess.run(["git", "-C", repo, "add", advisor], check=True)
    subprocess.run(["git", "-C", repo, "commit", "-q", "-m", "add legacy"], check=True)
    content = legacy.replace("score_funding: 4\n", "")
    write_file(repo, advisor, content)
    subprocess.run(["git", "-C", repo, "add", advisor], check=True)
    doc = load_frontmatter(f"{repo}/{advisor}", advisor)
    findings = git_checks.check_staged_score_binding(repo, {advisor: doc})
    assert any(f.rule_id == "ADV_STAGED_SCORE" for f in findings)


def test_staged_regional_legacy_shadow_untouched_warning(git_repo_root):
    """Case A: legacy regional scan with SHAANXI_X_STATUS; only body changes ->
    no staged ERROR."""
    repo = git_repo_root
    path = "02-Schools/测试省高校初筛.md"
    legacy = ("---\ntype: regional-scan\nname: 测试省\nprovince: 测试省\n"
              "SHAANXI_CORE_SCAN_STATUS: PARTIAL\n"
              "discovery_mode:\ndiscovery_status:\n---\n# 正文\n")
    write_file(repo, path, legacy)
    subprocess.run(["git", "-C", repo, "add", path], check=True)
    subprocess.run(["git", "-C", repo, "commit", "-q", "-m", "add regional"], check=True)

    content = legacy + "extra body line\n"
    write_file(repo, path, content)
    subprocess.run(["git", "-C", repo, "add", path], check=True)

    doc = load_frontmatter(f"{repo}/{path}", path)
    findings = git_checks.check_staged_regional_shadow(repo, {path: doc})
    assert not any(f.rule_id == "REG_STAGED_NEW_SHADOW" for f in findings)


def test_staged_regional_new_shadow_error(git_repo_root):
    """Case B: staged diff adds a new shadow key -> ERROR."""
    repo = git_repo_root
    path = "02-Schools/测试省高校初筛.md"
    legacy = ("---\ntype: regional-scan\nname: 测试省\nprovince: 测试省\n"
              "discovery_mode:\ndiscovery_status:\n---\n# 正文\n")
    write_file(repo, path, legacy)
    subprocess.run(["git", "-C", repo, "add", path], check=True)
    subprocess.run(["git", "-C", repo, "commit", "-q", "-m", "add regional"], check=True)

    content = legacy.replace("discovery_status:", "SHAANXI_NEW_STATUS: PARTIAL\ndiscovery_status:")
    write_file(repo, path, content)
    subprocess.run(["git", "-C", repo, "add", path], check=True)

    doc = load_frontmatter(f"{repo}/{path}", path)
    findings = git_checks.check_staged_regional_shadow(repo, {path: doc})
    assert any(f.rule_id == "REG_STAGED_NEW_SHADOW" for f in findings)


def test_staged_runtime_file_error(git_repo_root):
    repo = git_repo_root
    write_file(repo, ".DS_Store", "junk")
    subprocess.run(["git", "-C", repo, "add", ".DS_Store"], check=True)
    findings = git_checks.check_staged_runtime_files(repo)
    assert any(f.rule_id == "REPO002" for f in findings)


def test_validator_is_read_only(git_repo_root):
    """Running staged/full validation must not modify the repo."""
    import os
    from phdscout_validate.model import Options
    from phdscout_validate.runner import run_full, run_staged
    repo = git_repo_root
    before = _status(repo)
    before_tree = sorted(os.listdir(repo))
    run_full(Options(repo=repo))
    run_staged(Options(repo=repo, staged=True))
    after = _status(repo)
    after_tree = sorted(os.listdir(repo))
    assert before == after
    assert before_tree == after_tree


def test_staged_links_resolve_against_full_repo(git_repo_root):
    """Staged link resolution must reflect post-commit repo state.

    Committing a single Advisor without also staging its School /
    Research Area is normal practice; resolving links against the staged
    subset alone would falsely hard-fail LINK001 / LINK002 and make the
    pre-commit gate unusable.
    """
    from phdscout_validate.model import Options, Severity
    from phdscout_validate.runner import run_staged
    repo = git_repo_root
    advisor = "03-Advisors/测试导师.md"
    with open(f"{repo}/{advisor}", encoding="utf-8") as f:
        content = f.read()
    write_file(repo, advisor, content.replace('next_action: ""', 'next_action: "核验招生"'))
    subprocess.run(["git", "-C", repo, "add", advisor], check=True)

    findings = run_staged(Options(repo=repo, staged=True))
    assert [f for f in findings if f.severity == Severity.ERROR] == []
    assert [f for f in findings if f.rule_id in ("LINK001", "LINK002")] == []


def test_staged_dangling_link_still_error(git_repo_root):
    """The relaxed index must not hide genuinely dangling structured links."""
    from phdscout_validate.model import Options, Severity
    from phdscout_validate.runner import run_staged
    repo = git_repo_root
    advisor = "03-Advisors/测试导师.md"
    with open(f"{repo}/{advisor}", encoding="utf-8") as f:
        content = f.read()
    write_file(repo, advisor, content.replace('school: "测试大学"', 'school: "不存在的大学"'))
    subprocess.run(["git", "-C", repo, "add", advisor], check=True)

    findings = run_staged(Options(repo=repo, staged=True))
    assert any(f.rule_id == "LINK001" and f.severity == Severity.ERROR
               for f in findings)
