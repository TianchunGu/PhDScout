"""Governance V1.3 Phase 2 Wave 1 — repo-local Agent Skills structural rules.

Minimal STRUCTURAL validation of `.agents/skills/<name>/SKILL.md` files:

  SKILL001  .agents/skills/<name>/ (as it will exist in the next commit) must
            contain a SKILL.md
  SKILL002  SKILL.md frontmatter must declare `name`
  SKILL003  frontmatter `name` must equal the parent directory name
  SKILL004  `description` must be non-empty
  SKILL005  SKILL.md must have parseable YAML frontmatter

Source-of-truth separation (V1.3 Phase 2 Wave 1 hardening):
  - full mode   -> validate the committed/current filesystem tree
  - staged mode -> validate the Git INDEX snapshot (next-commit tree), never
                   the working tree. An unstaged working-tree edit must NOT
                   affect pre-commit validation, and a staged blob is what the
                   commit would actually carry.

Deliberately NOT checked (semantic QA, not mechanical):
  - whether a skill duplicates a canonical enum / schema / score anchor
  - whether a skill's language is semantically consistent with 99-System docs
  - whether the skill genuinely complies with the canonical document it cites

These belong to Agent/QA review, not a deterministic validator. No brittle
forbidden-word rules (high false-positive risk).

Skills are instructions only: `.agents/skills/` never holds YAML state, advisor
data, evidence data, cached research or task progress.
"""

from __future__ import annotations

import os
import re

from .frontmatter import load_frontmatter_text
from .model import Finding, Severity

SKILLS_DIR = ".agents/skills"

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")


def _f(rule_id: str, severity: Severity, path: str, message: str,
       field: str | None = None) -> Finding:
    return Finding(rule_id, severity, path, message, field=field)


def _dir_of(rel: str) -> str | None:
    """Return the skill dir name for `.agents/skills/<name>/...`, else None."""
    prefix, sep, rest = rel.partition(f"{SKILLS_DIR}/")
    if not sep or not rest:
        return None
    parts = rest.split("/")
    if len(parts) < 2:
        return None
    return parts[0]


def _is_skill_md(rel: str) -> bool:
    return rel == f"{SKILLS_DIR}/{_dir_of(rel)}/SKILL.md" if _dir_of(rel) else False


def check_skill_text(rel: str, text: str | None, *, size: int = 0) -> list[Finding]:
    """Structural checks over SKILL.md CONTENT, independent of its source
    (filesystem vs Git index blob). `rel` must be .agents/skills/<name>/SKILL.md.

    `text is None` means the file does not exist in the inspected tree; this is
    reported by the caller (SKILL001) when the directory otherwise survives.
    """
    out: list[Finding] = []
    if text is None:
        return out
    dir_name = _dir_of(rel)
    if dir_name is None:
        return out

    doc = load_frontmatter_text(text, rel, rel)
    if not doc.yaml_ok or not doc.has_frontmatter:
        out.append(_f("SKILL005", Severity.ERROR, rel,
                      "SKILL.md frontmatter must parse as YAML"))
        return out

    name = doc.data.get("name")
    if not name:
        out.append(_f("SKILL002", Severity.ERROR, rel,
                      "SKILL.md frontmatter must declare name", field="name"))
    elif not isinstance(name, str) or not NAME_RE.match(name):
        out.append(_f("SKILL002", Severity.ERROR, rel,
                      f"skill name must be lowercase slug: {name!r}", field="name"))
    elif name != dir_name:
        out.append(_f("SKILL003", Severity.ERROR, rel,
                      f"frontmatter name {name!r} must equal directory name "
                      f"{dir_name!r}", field="name"))

    desc = doc.data.get("description")
    if not desc or not str(desc).strip():
        out.append(_f("SKILL004", Severity.ERROR, rel,
                      "SKILL.md description must be non-empty", field="description"))

    # Length guard: a skill should stay lean. Over-long skills get a WARNING
    # (progressive-disclosure guidance), never a hard ERROR.
    if size > 20000:  # ~20 KB: far beyond the 50-150 line guidance
        out.append(_f("SKILL_LONG", Severity.WARNING, rel,
                      "SKILL.md is very large; prefer lean SKILL.md + references/",
                      field="description"))
    return out


def check_skills_tree(repo: str) -> list[Finding]:
    """Full mode: validate every existing skill under the CURRENT filesystem
    tree (the committed/current working tree)."""
    out: list[Finding] = []
    root = os.path.join(repo, SKILLS_DIR)
    if not os.path.isdir(root):
        return out
    for name in sorted(os.listdir(root)):
        sub = os.path.join(root, name)
        if not os.path.isdir(sub):
            continue
        skill_md = os.path.join(SKILLS_DIR, name, "SKILL.md")
        full = os.path.join(sub, "SKILL.md")
        if not os.path.isfile(full):
            out.append(_f("SKILL001", Severity.ERROR, skill_md,
                          f"skill directory {name!r} must contain SKILL.md"))
            continue
        try:
            size = os.path.getsize(full)
            with open(full, encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            text = None
            size = 0
        out.extend(check_skill_text(skill_md, text, size=size))
    return out


def check_staged_skills(repo: str, staged_paths: list[str],
                        index_paths: list[str]) -> list[Finding]:
    """Staged mode (V1.3 Phase 2 Wave 1 hardening): validate Skills strictly
    against the Git INDEX (next-commit tree), never the working tree.

    - affected skill dirs are derived from staged paths under .agents/skills/;
    - for each affected dir, whether `.agents/skills/<dir>/SKILL.md` exists in
      the NEXT COMMIT is decided by `index_paths` (git ls-files), so:
        * a new dir staging only notes.md (no SKILL.md) -> SKILL001 ERROR;
        * `git rm` of SKILL.md while other dir content stays tracked ->
          SKILL001 ERROR (dir survives in next commit without SKILL.md);
        * deleting the ENTIRE skill dir (nothing of it remains in the index)
          -> legal, no finding;
    - staged SKILL.md content is read from the index blob via the caller's
      staged-blob map (read_index_file) — an unstaged working-tree edit is
      ignored.
    """
    from .git_checks import read_index_file

    out: list[Finding] = []
    affected: set[str] = set()
    for p in staged_paths:
        d = _dir_of(p)
        if d is not None:
            affected.add(d)
    if not affected:
        return out

    index_set = set(index_paths)
    for name in sorted(affected):
        skill_md = os.path.join(SKILLS_DIR, name, "SKILL.md")
        dir_has_skill_in_index = skill_md in index_set
        dir_survives_in_index = any(
            p.startswith(f"{SKILLS_DIR}/{name}/") for p in index_set)

        if not dir_has_skill_in_index and dir_survives_in_index:
            out.append(_f("SKILL001", Severity.ERROR, skill_md,
                          f"skill directory {name!r} must contain SKILL.md in the "
                          f"next commit"))
            continue
        if not dir_survives_in_index:
            # Entire skill dir removed from the next commit -> legal.
            continue
        blob = read_index_file(repo, skill_md)
        out.extend(check_skill_text(skill_md, blob, size=len(blob or "")))
    return out
