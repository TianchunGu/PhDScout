"""Git-aware staged checks (--staged mode)."""

from __future__ import annotations

import os
import re
import subprocess
from typing import Iterable, Optional

from .frontmatter import load_frontmatter_text
from .links import LinkIndex
from .model import (
    TRACKED_RUNTIME_PATTERNS,
    Doc,
    Finding,
    Severity,
    is_regional_shadow_status_key,
)
from .scoring import SCORE_DIMENSIONS


def git(repo: str, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", repo, *args],
        capture_output=True, text=True, check=True,
    ).stdout


def git_quiet(repo: str, *args: str) -> tuple[int, str]:
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    return r.returncode, r.stdout


def is_git_repo(repo: str) -> bool:
    rc, _ = git_quiet(repo, "rev-parse", "--is-inside-work-tree")
    return rc == 0


def staged_files(repo: str) -> list[str]:
    """Return repo-relative paths staged (added or modified)."""
    out = git(repo, "diff", "--cached", "--no-renames", "--name-only", "-z")
    if not out:
        return []
    return [p for p in out.split("\0") if p]


def new_staged_files(repo: str) -> set[str]:
    """Files added (new) in the index."""
    out = git(repo, "diff", "--cached", "--no-renames", "--name-only", "--diff-filter=A", "-z")
    return {p for p in out.split("\0") if p} - set(staged_relocations(repo))


def staged_relocations(repo: str) -> dict[str, str]:
    """Unique same-bucket, same-filename deleted/addition pairs in the index.

    Do not rely on Git's similarity heuristic: path-link updates and large
    batches can suppress rename detection. Only pair unambiguous paths; checks
    still compare the old and new semantic fields, so a move cannot hide edits.
    """
    def paths(kind: str) -> list[str]:
        out = git(repo, "diff", "--cached", "--no-renames", "--name-only", f"--diff-filter={kind}", "-z")
        return [p for p in out.split("\0") if p]
    deleted: dict[tuple[str, str], list[str]] = {}
    added: dict[tuple[str, str], list[str]] = {}
    for kind, buckets in (("D", deleted), ("A", added)):
        for path in paths(kind):
            bucket = path.split("/", 1)[0]
            if bucket not in {"02-Schools", "03-Advisors", "05-Evidence", "06-Comparisons",
                              "07-Decisions", "08-Logs", "09-Contacts"} or not path.endswith(".md"):
                continue
            key = (bucket, os.path.basename(path))
            buckets.setdefault(key, []).append(path)
    return {new[0]: deleted[key][0] for key, new in added.items()
            if len(new) == 1 and len(deleted.get(key, [])) == 1}


def index_files(repo: str) -> list[str]:
    """Return every repo-relative path currently in the Git index.

    This is exactly the tree that `git commit` would produce next: it
    includes HEAD files that were not touched, staged additions and staged
    modifications, and it excludes staged deletions as well as any
    unstaged / untracked working-tree file. NUL-safe for spaces and CJK
    filenames (no shell string interpolation).
    """
    out = git(repo, "ls-files", "-z")
    if not out:
        return []
    return [p for p in out.split("\0") if p]


def index_markdown_files(repo: str) -> list[str]:
    """Markdown paths from the full Git index snapshot (next-commit tree)."""
    return [p for p in index_files(repo) if p.endswith(".md")]


def read_head_file(repo: str, path: str) -> Optional[str]:
    rc, out = git_quiet(repo, "show", f"HEAD:{path}")
    if rc != 0:
        return None
    return out


def read_index_file(repo: str, path: str) -> Optional[str]:
    """Read the staged blob content (git show :path)."""
    rc, out = git_quiet(repo, "show", f":{path}")
    if rc != 0:
        return None
    return out


def staged_diff_has_key_changes(repo: str, path: str, keys: Iterable[str],
                                old_path: str | None = None) -> bool:
    """Compare canonical YAML values, excluding diff context and body prose.

    Nearby next-action/conclusion edits can include unchanged score lines in
    Git's context. Such lines must not turn a legacy record into a rescore.
    """
    head = read_head_file(repo, old_path or path)
    staged = read_index_file(repo, path)
    if head is None or staged is None:
        return True
    before = load_frontmatter_text(head, path, path)
    after = load_frontmatter_text(staged, path, path)
    if not before.yaml_ok or not after.yaml_ok:
        return True  # Parse findings also reject the malformed snapshot.
    return any(before.data.get(key) != after.data.get(key) for key in keys)


def check_staged_runtime_files(repo: str) -> list[Finding]:
    """Newly staged runtime/cache files -> ERROR."""
    out: list[Finding] = []
    new = new_staged_files(repo)
    for f in sorted(new):
        if any(p in f for p in TRACKED_RUNTIME_PATTERNS):
            out.append(Finding(
                rule_id="REPO002", severity=Severity.ERROR, path=f,
                message="new runtime/cache file staged",
            ))
    return out


def check_staged_score_binding(repo: str, docs: dict[str, Doc]) -> list[Finding]:
    """New advisor with score_total, or existing advisor whose staged diff
    changes any score field, must carry score_profile_version/score_as_of/
    score_confidence. Otherwise ERROR."""
    out: list[Finding] = []
    staged = staged_files(repo)
    new = new_staged_files(repo)
    moved = staged_relocations(repo)
    score_keys = set(SCORE_DIMENSIONS) | {"score_total", "score_confidence"}

    for path in staged:
        if not path.startswith("03-Advisors/") or not path.endswith(".md"):
            continue
        doc = docs.get(path)
        if doc is None or doc.data.get("type") != "advisor":
            continue
        if doc.data.get("score_total") in (None, ""):
            continue
        # Is this a new advisor, or does the staged diff change any score key?
        if path in new:
            changed_score = True
        else:
            changed_score = staged_diff_has_key_changes(repo, path, score_keys, moved.get(path))
        if not changed_score:
            continue
        missing = []
        if doc.data.get("score_profile_version") in (None, ""):
            missing.append("score_profile_version")
        if doc.data.get("score_as_of") in (None, ""):
            missing.append("score_as_of")
        if doc.data.get("score_confidence") not in ("low", "medium", "high"):
            missing.append("score_confidence")
        if missing:
            out.append(Finding(
                rule_id="ADV_STAGED_SCORE",
                severity=Severity.ERROR, path=path,
                message="scored advisor staged with changed score requires "
                        "score_profile_version/score_as_of/score_confidence",
                details={"missing": missing},
            ))
    return out


def check_staged_regional_shadow(repo: str, docs: dict[str, Doc]) -> list[Finding]:
    """New regional-scan with any province-specific shadow key -> ERROR.
    Existing regional-scan: only shadow keys newly added by the staged diff
    are ERROR; historical shadow keys remain WARNING (from full rules)."""
    out: list[Finding] = []
    staged = staged_files(repo)
    new = new_staged_files(repo)
    moved = staged_relocations(repo)

    for path in staged:
        if not path.startswith("02-Schools/") or not path.endswith(".md"):
            continue
        doc = docs.get(path)
        if doc is None or doc.data.get("type") != "regional-scan":
            continue
        if path in new:
            # New regional scan: any shadow key is an ERROR. Detection is
            # structural (uppercase snake-case STATUS keys), not a whitelist
            # of known region prefixes.
            shadow = [k for k in doc.data.keys() if is_regional_shadow_status_key(k)]
            for k in shadow:
                out.append(Finding(
                    rule_id="REG_STAGED_NEW_SHADOW", severity=Severity.ERROR, path=path,
                    message=f"new regional scan must not define shadow key {k!r}",
                    field=k,
                ))
        else:
            # Existing regional scan: compare staged YAML keys vs HEAD keys.
            head = read_head_file(repo, moved.get(path, path))
            if head is None:
                continue
            head_keys = _yaml_keys(head)
            staged_keys = set(doc.data.keys())
            newly_added = [k for k in staged_keys if k not in head_keys
                           and is_regional_shadow_status_key(k)]
            for k in newly_added:
                out.append(Finding(
                    rule_id="REG_STAGED_NEW_SHADOW", severity=Severity.ERROR, path=path,
                    message=f"staged diff adds new shadow key {k!r}",
                    field=k,
                ))
    return out


def _yaml_keys(frontmatter_text: str) -> set[str]:
    import yaml
    m = re.match(r"^---\n(.*?)\n---\n", frontmatter_text, re.S)
    if not m:
        return set()
    try:
        data = yaml.safe_load(m.group(1))
    except Exception:
        return set()
    if not isinstance(data, dict):
        return set()
    return set(data.keys())


def check_staged_status_decision(repo: str, docs: dict[str, Doc]) -> list[Finding]:
    """Staged change to an existing advisor's status requires a staged Decision
    with matching advisor / from_status / to_status / filename topic."""
    out: list[Finding] = []
    staged = staged_files(repo)
    new = new_staged_files(repo)
    moved = staged_relocations(repo)

    # Collect staged decisions.
    staged_decisions: list[Doc] = []
    for path in staged:
        if path.startswith("07-Decisions/") and path.endswith(".md"):
            doc = docs.get(path)
            if doc is not None and doc.data.get("type") == "decision":
                staged_decisions.append(doc)

    for path in staged:
        if not path.startswith("03-Advisors/") or not path.endswith(".md"):
            continue
        if path in new:
            continue  # new advisors: no status-before to compare
        doc = docs.get(path)
        if doc is None or doc.data.get("type") != "advisor":
            continue
        head = read_head_file(repo, moved.get(path, path))
        if head is None:
            continue
        head_status = _frontmatter_value(head, "status")
        staged_status = doc.data.get("status")
        if head_status is None or staged_status is None:
            continue
        if head_status == staged_status:
            continue

        # status changed -> find matching staged decision.
        match = None
        advisor_link = f"[[{os.path.basename(path)[:-3]}]]"
        for dec in staged_decisions:
            a = dec.data.get("advisor")
            if not a:
                continue
            if (a.strip("[] ") == advisor_link.strip("[] ")) or (
                os.path.basename(str(a).strip("[] ")) == os.path.basename(path)[:-3]
            ):
                if dec.data.get("from_status") == head_status and \
                   dec.data.get("to_status") == staged_status:
                    fname = os.path.basename(dec.relpath)
                    if fname.endswith(f"_{staged_status}.md"):
                        match = dec
                        break
        if match is None:
            out.append(Finding(
                rule_id="DEC_STAGED_STATUS_CHANGE",
                severity=Severity.ERROR, path=path,
                message=f"status changed {head_status!r} -> {staged_status!r} without "
                        f"matching staged Decision",
                details={"from_status": head_status, "to_status": staged_status},
            ))
    return out


def check_staged_v12_contracts(repo: str, staged_docs: list[Doc],
                               index_docs: dict[str, Doc], link_index: LinkIndex) -> list[Finding]:
    """V1.2 gates that distinguish staged-new artifacts from legacy files."""
    from .v12 import check_completion_consistency

    out: list[Finding] = []
    staged = set(staged_files(repo))
    new = new_staged_files(repo)
    moved = staged_relocations(repo)
    staged_by_rel = {doc.relpath: doc for doc in staged_docs}

    for path in sorted(new):
        doc = staged_by_rel.get(path)
        if path.startswith("05-Evidence/") and path.endswith(".md"):
            if doc is None or doc.data.get("evidence_mode") in (None, ""):
                out.append(Finding("EVID_STAGED_MODE", Severity.ERROR, path,
                                   "new Evidence requires evidence_mode: SOURCE or SYNTHESIS",
                                   field="evidence_mode"))
        if path.startswith("06-Comparisons/") and path.endswith(".md"):
            if doc is None or doc.data.get("type") != "comparison":
                out.append(Finding("CMP_STAGED_TYPE", Severity.ERROR, path,
                                   "new Comparison requires type: comparison", field="type"))
        # V1.2/V1.3 staged Deep Dive Log contracts. Deep Dive Log identity is
        # STRUCTURAL (`type: deep-dive-log`), not filename-based: Governance
        # states the `_Deep_Dive.md` filename is only a human convention, so a
        # non-standard filename (e.g. ..._Independent_Verification.md) carrying
        # `type: deep-dive-log` must pass the same gates. The legacy filename
        # check is kept as a fallback so a `*_Deep_Dive.md` file WITHOUT the
        # type is still rejected (DD_STAGED_TYPE).
        if path.startswith("08-Logs/") and path.endswith(".md"):
            is_dd_filename = os.path.basename(path).endswith("_Deep_Dive.md")
            is_dd_type = doc is not None and doc.data.get("type") == "deep-dive-log"
            if is_dd_type and doc is not None:
                # V1.3 Phase 1: a NEW Deep Dive Log (full redo / material
                # reassessment) must adopt the Verification Contract V1
                # declaration. Existing legacy logs modified in place keep the
                # legacy WARNING path (no forced migration).
                vver = doc.data.get("verification_contract_version")
                if vver != 1:
                    out.append(Finding(
                        "VER_STAGED_NEW_LOG_NO_CONTRACT", Severity.ERROR, path,
                        "new Deep Dive Log requires verification_contract_version: 1 "
                        "(Independent Evidence Verification, V1.3 Phase 1)",
                        field="verification_contract_version"))
            elif is_dd_filename:
                out.append(Finding("DD_STAGED_TYPE", Severity.ERROR, path,
                                   "new Deep Dive Log requires type: deep-dive-log",
                                   field="type"))

    strict_complete: set[str] = set()
    for path in staged:
        doc = index_docs.get(path)
        if doc is None or doc.data.get("type") != "advisor" or \
                doc.data.get("investigation_status") != "COMPLETE":
            continue
        if path in new:
            strict_complete.add(path)
            continue
        head = read_head_file(repo, moved.get(path, path))
        if head is not None and _frontmatter_value(head, "investigation_status") != "COMPLETE":
            strict_complete.add(path)
    focus = {path for path in staged if path.startswith(("03-Advisors/", "08-Logs/"))}
    out.extend(check_completion_consistency(index_docs, link_index,
                                             focus_paths=focus,
                                             strict_complete_paths=strict_complete))
    return out


def _frontmatter_value(text: str, key: str) -> Optional[str]:
    import yaml
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return None
    try:
        data = yaml.safe_load(m.group(1))
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    v = data.get(key)
    return str(v) if v is not None else None
