"""Governance V1.3 Phase 2 Wave 1 (+ hardening) — repo-local Agent Skills
structural tests.

Full-mode tests validate the current filesystem tree. Staged tests validate
the Git INDEX snapshot (next-commit tree): staged blobs, dir survival via
git ls-files, and unstaged working-tree edits must not leak into pre-commit
validation.
"""

from __future__ import annotations

import subprocess

import pytest

from phdscout_validate.model import Options, Severity
from phdscout_validate.runner import run_staged
from phdscout_validate.skills import check_skills_tree

from .conftest import git_init, git_stage, write_file


def _skill_md(name: str, desc: str = "test skill description") -> str:
    return (f"---\nname: {name}\ndescription: {desc}\n---\n"
            f"# {name}\n\nbody\n")


def _git(repo: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", repo, *args],
                          capture_output=True, text=True)


# ---- full-mode tests (current filesystem tree) ---------------------------

def test_valid_skill_passes(tmp_path):
    repo = str(tmp_path / "repo")
    write_file(repo, ".agents/skills/phdscout-test/SKILL.md",
               _skill_md("phdscout-test"))
    findings = check_skills_tree(repo)
    assert not [f for f in findings if f.severity == Severity.ERROR]


@pytest.mark.parametrize("skill_name", [
    "phdscout-mentoring-outcomes",
    "phdscout-publication-corpus",
    "phdscout-identity-resolution",
])
def test_wave2_valid_research_skill_passes(tmp_path, skill_name):
    repo = str(tmp_path / "repo")
    write_file(repo, f".agents/skills/{skill_name}/SKILL.md",
               _skill_md(skill_name))
    findings = check_skills_tree(repo)
    assert not [f for f in findings if f.severity == Severity.ERROR]


def test_skill_dir_without_skill_md_fails(tmp_path):
    repo = str(tmp_path / "repo")
    write_file(repo, ".agents/skills/phdscout-test/other.md", "# other\n")
    findings = check_skills_tree(repo)
    assert "SKILL001" in {f.rule_id for f in findings}
    assert [f for f in findings if f.rule_id == "SKILL001"
            and f.severity == Severity.ERROR]


def test_missing_name_fails(tmp_path):
    repo = str(tmp_path / "repo")
    write_file(repo, ".agents/skills/phdscout-test/SKILL.md",
               "---\ndescription: test\n---\n# x\n")
    findings = check_skills_tree(repo)
    assert "SKILL002" in {f.rule_id for f in findings}


def test_directory_name_mismatch_fails(tmp_path):
    repo = str(tmp_path / "repo")
    write_file(repo, ".agents/skills/phdscout-other/SKILL.md",
               _skill_md("phdscout-test"))
    findings = check_skills_tree(repo)
    assert "SKILL003" in {f.rule_id for f in findings}


def test_missing_description_fails(tmp_path):
    repo = str(tmp_path / "repo")
    write_file(repo, ".agents/skills/phdscout-test/SKILL.md",
               "---\nname: phdscout-test\n---\n# x\n")
    findings = check_skills_tree(repo)
    assert "SKILL004" in {f.rule_id for f in findings}


def test_ordinary_non_skill_markdown_unaffected(tmp_path):
    # A normal .md that is NOT under .agents/skills/<name>/SKILL.md must not
    # trigger any SKILL rule.
    repo = str(tmp_path / "repo")
    write_file(repo, "99-System/数据模型与字段规范.md", "# spec\n")
    write_file(repo, ".agents/skills/README.md", "# skills readme\n")
    findings = check_skills_tree(repo)
    assert not [f for f in findings if f.rule_id.startswith("SKILL")]


# ---- staged tests (Git index = next-commit tree semantics) ---------------

def _seed_skill_repo(tmp_path, *, skill_name="phdscout-test"):
    """Build a git repo with a valid skill committed at HEAD."""
    repo = str(tmp_path / "repo")
    write_file(repo, f".agents/skills/{skill_name}/SKILL.md",
               _skill_md(skill_name))
    git_init(repo)
    return repo


def test_staged_invalid_index_but_valid_unstaged_worktree_fails(tmp_path):
    # Case A: staged (index) version INVALID, working tree VALID but unstaged.
    # Staged validator must look at the INDEX -> FAIL.
    repo = _seed_skill_repo(tmp_path)
    # Break the file in the index only (stage an invalid version), then fix it
    # in the working tree WITHOUT staging.
    broken = "---\ndescription: no name\n---\n# x\n"
    write_file(repo, ".agents/skills/phdscout-test/SKILL.md", broken)
    _git(repo, "add", ".agents/skills/phdscout-test/SKILL.md")
    # Now repair working tree only (not staged).
    write_file(repo, ".agents/skills/phdscout-test/SKILL.md",
               _skill_md("phdscout-test"))
    rules = {f.rule_id for f in run_staged(Options(repo=repo, staged=True))}
    assert "SKILL002" in rules


def test_staged_valid_index_but_invalid_unstaged_worktree_passes(tmp_path):
    # Case B: staged (index) version VALID, working tree INVALID but unstaged.
    # Unstaged edits must NOT affect next-commit validation -> PASS.
    repo = _seed_skill_repo(tmp_path)
    # Damage working tree only.
    write_file(repo, ".agents/skills/phdscout-test/SKILL.md",
               "---\ndescription: no name\n---\n# x\n")
    rules = {f.rule_id for f in run_staged(Options(repo=repo, staged=True))}
    assert "SKILL002" not in rules


def test_staged_new_skill_dir_notes_only_no_skill_md_fails(tmp_path):
    # New skill dir staging only notes.md (no SKILL.md in the index) ->
    # the dir survives in the next commit without SKILL.md -> SKILL001 ERROR.
    repo = _seed_skill_repo(tmp_path)
    write_file(repo, ".agents/skills/phdscout-new/notes.md", "# notes\n")
    _git(repo, "add", ".agents/skills/phdscout-new/notes.md")
    rules = {f.rule_id for f in run_staged(Options(repo=repo, staged=True))}
    assert "SKILL001" in rules


def test_staged_delete_skill_md_while_dir_remains_fails(tmp_path):
    # git rm SKILL.md (worktree + index) while other dir content stays tracked
    # in the next commit -> dir survives without SKILL.md -> SKILL001 ERROR.
    repo = _seed_skill_repo(tmp_path)
    write_file(repo, ".agents/skills/phdscout-test/notes.md", "# notes\n")
    _git(repo, "add", ".agents/skills/phdscout-test/notes.md")
    _git(repo, "rm", "-q", ".agents/skills/phdscout-test/SKILL.md")
    rules = {f.rule_id for f in run_staged(Options(repo=repo, staged=True))}
    assert "SKILL001" in rules


def test_staged_delete_entire_skill_dir_passes(tmp_path):
    # Deleting the WHOLE skill directory (nothing of it remains in the index)
    # is legal -> no SKILL001.
    repo = _seed_skill_repo(tmp_path)
    _git(repo, "rm", "-q", ".agents/skills/phdscout-test/SKILL.md")
    rules = {f.rule_id for f in run_staged(Options(repo=repo, staged=True))}
    assert "SKILL001" not in rules


def test_staged_new_valid_skill_passes(tmp_path):
    repo = _seed_skill_repo(tmp_path)
    write_file(repo, ".agents/skills/phdscout-new/SKILL.md",
               _skill_md("phdscout-new"))
    _git(repo, "add", ".agents/skills/phdscout-new/SKILL.md")
    rules = {f.rule_id for f in run_staged(Options(repo=repo, staged=True))}
    assert not {r for r in rules if r.startswith("SKILL") and r != "SKILL_LONG"}
