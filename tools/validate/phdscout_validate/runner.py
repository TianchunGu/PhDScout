"""Full and staged validation runners (importable by tests and CLI)."""

from __future__ import annotations

import os

from . import git_checks
from .adaptive_research import check_adaptive_research
from .contact_feedback import check_contact as check_contact_v1
from .capability_bridge import (
    check_capability_bridge,
    check_capability_inventory,
)
from .coverage import check_coverage
from .frontmatter import load_all_markdown, load_frontmatter_text
from .git_checks import read_index_file
from .identity_resolution import (
    check_advisor_identity,
    check_identity_consistency,
    check_identity_evidence,
)
from .publication_research import check_publication_research
from .reputation_signals import check_reputation_signal
from .screening import check_screening, check_screening_consistency
from .links import LinkIndex
from .local_archives import check_archive_metadata, check_tracked_raw
from .model import Doc, Finding, Options
from .rules import (
    build_census,
    check_advisor,
    check_decision,
    check_duplicate_keys,
    check_evidence,
    check_forbidden_active_type,
    check_parse,
    check_profile,
    check_regional_scan,
    check_school,
    check_template,
    check_tracked_runtime,
    check_unknown_type,
)
from .skills import check_skills_tree, check_staged_skills
from .v12 import (
    check_comparison,
    check_completion_consistency,
    check_deep_dive_log,
    check_evidence_v12,
    check_legacy_comparisons,
    check_template_v12,
)

# Directories scanned for entity frontmatter.
ENTITY_SUBDIRS = [
    "00-Home", "01-Profile", "02-Schools", "03-Advisors",
    "04-Research-Areas", "05-Evidence", "06-Comparisons",
    "07-Decisions", "08-Logs", "09-Contacts", "10-Reputation-Signals",
    "90-Templates", "99-System",
]

# Files that are index/prose pages and legitimately have no entity type.
INDEX_TYPES = {"index"}


def _profile_version(docs: list[Doc]) -> str | None:
    for doc in docs:
        if "01-Profile" in doc.relpath:
            return doc.data.get("profile_version")
    return None


def _profile_doc(docs: list[Doc]) -> Doc | None:
    for doc in sorted(docs, key=lambda item: item.relpath):
        if doc.relpath.startswith("01-Profile/") and (
                doc.data.get("type") == "profile"
                or "profile_version" in doc.data):
            return doc
    return None


def _entity_docs(docs: list[Doc]) -> dict[str, Doc]:
    return {d.relpath: d for d in docs if d.has_frontmatter}


def _load_frontmatter_from_text(path: str, text: str) -> Doc:
    return load_frontmatter_text(text, path, path)


def _load_index_markdown(repo: str) -> dict[str, Doc]:
    """Load every structured Markdown file of the FULL Git index snapshot from
    its index blob (`git show :path`) -- i.e. the exact next-commit tree.

    The working tree is deliberately NOT consulted: unstaged modifications and
    untracked files do not exist in the index and therefore must not satisfy
    link or profile-version resolution. Staged additions DO exist in the index
    and participate in resolution.
    """
    by_rel: dict[str, Doc] = {}
    for path in git_checks.index_markdown_files(repo):
        blob = git_checks.read_index_file(repo, path)
        if blob is None:
            continue
        doc = load_frontmatter_text(blob, path, path)
        if doc.has_frontmatter:
            by_rel[path] = doc
    return by_rel


def _apply_type_rules(doc: Doc, link_index: LinkIndex, profile_version,
                      profile_doc: Doc | None, findings: list[Finding],
                      *, staged: bool = False) -> None:
    t = doc.data.get("type")
    if t == "advisor":
        findings.extend(check_advisor(doc, link_index, profile_version))
        findings.extend(check_capability_bridge(
            doc, link_index, profile_doc, staged=staged,
        ))
        # V1.3 Phase 3: current identity summary (blank until identity work).
        findings.extend(check_advisor_identity(doc, link_index))
    elif t == "school":
        findings.extend(check_school(doc))
    elif t == "evidence":
        findings.extend(check_evidence(doc, link_index))
        findings.extend(check_evidence_v12(doc, link_index))
        # V1.3 Phase 3: identity_ledger (Structured Identity Resolution V2).
        findings.extend(check_identity_evidence(doc, link_index))
        # V1.3 Phase 6: publication_research audit (SYNTHESIS advisor Evidence).
        findings.extend(check_publication_research(doc, link_index))
    elif t == "decision":
        findings.extend(check_decision(doc, link_index))
    elif t == "regional-scan":
        findings.extend(check_regional_scan(doc))
        # V1.3 Phase 5: Coverage + Discovery V1 optional audit contract.
        findings.extend(check_coverage(doc, link_index))
        # DM-3: optional append-only screening event ledger.
        findings.extend(check_screening(doc, link_index))
    elif t == "contact":
        # V1.3 Phase 7: Contact / Feedback V1 rules (CT* family, §22).
        findings.extend(check_contact_v1(doc, link_index))
    elif t == "deep-dive-log":
        findings.extend(check_deep_dive_log(doc, link_index))
        # V1.3 Phase 4: Adaptive Deep Dive audit block (Deep Dive Log).
        findings.extend(check_adaptive_research(doc, link_index))
    elif t == "comparison":
        findings.extend(check_comparison(doc, link_index))
    elif t == "reputation-signal":
        # ARS V1: parallel NONCANONICAL reputation intelligence (RS* family).
        findings.extend(check_reputation_signal(doc, link_index))
    elif t == "profile":
        findings.extend(check_capability_inventory(doc, link_index))
    if doc.relpath.startswith("90-Templates/"):
        findings.extend(check_template(doc))
        findings.extend(check_template_v12(doc))


def run_full(opts: Options) -> list[Finding]:
    repo = os.path.abspath(opts.repo)
    docs = load_all_markdown(repo, ENTITY_SUBDIRS)
    by_rel = _entity_docs(docs)
    link_index = LinkIndex(by_rel)
    profile_version = _profile_version(docs)
    profile_doc = _profile_doc(docs)

    findings: list[Finding] = []

    for doc in docs:
        findings.extend(check_parse(doc))
        findings.extend(check_duplicate_keys(doc))
        findings.extend(check_unknown_type(doc))
        findings.extend(check_forbidden_active_type(doc))
        if not doc.yaml_ok or not doc.has_frontmatter:
            continue
        findings.extend(check_archive_metadata(doc))
        if doc.data.get("type") in INDEX_TYPES:
            continue
        _apply_type_rules(
            doc, link_index, profile_version, profile_doc, findings,
        )

    # Profile legacy warning.
    for doc in docs:
        if "01-Profile" in doc.relpath and doc.has_frontmatter:
            findings.extend(check_profile(doc))

    findings.extend(check_legacy_comparisons(docs))
    findings.extend(check_completion_consistency(by_rel, link_index))
    # V1.3 Phase 3: Advisor identity summary <-> identity_ledger consistency.
    findings.extend(check_identity_consistency(by_rel, link_index))
    findings.extend(check_screening_consistency(by_rel))

    # Repo hygiene (full mode): tracked runtime/cache files -> WARNING.
    if git_checks.is_git_repo(repo):
        tracked = git_checks.git(repo, "ls-files").splitlines()
        findings.extend(check_tracked_runtime(tracked))
        findings.extend(check_tracked_raw(git_checks.index_files(repo)))

    # V1.3 Phase 2 Wave 1: repo-local Agent Skills structural checks.
    findings.extend(check_skills_tree(repo))

    return findings


def run_staged(opts: Options) -> list[Finding]:
    repo = os.path.abspath(opts.repo)
    if not git_checks.is_git_repo(repo):
        raise RuntimeError(f"not a git repository: {repo}")

    staged = git_checks.staged_files(repo)
    index_paths = set(git_checks.index_files(repo))
    docs: list[Doc] = []
    for path in staged:
        if not path.endswith(".md") or path not in index_paths:
            continue
        # Validate the staged blob (pre-commit semantic), not working tree.
        blob = read_index_file(repo, path)
        if blob is None:
            raise RuntimeError(f"cannot read staged index blob: {path}")
        docs.append(_load_frontmatter_from_text(path, blob))
    by_rel = _entity_docs(docs)

    # Dependency baseline = the FULL Git index snapshot (next-commit state),
    # NOT the working tree. A pre-commit gate must answer "what would the
    # commit tree look like?", so an unstaged/untracked School must not
    # satisfy a staged Advisor's `school` link, while a staged School may.
    # Documents under validation stay the staged blobs (`docs` / `by_rel`).
    index_docs = _load_index_markdown(repo)
    link_index = LinkIndex(index_docs)
    # Profile baseline also comes from the index snapshot: an unstaged
    # working-tree profile bump must not flip a staged Advisor to stale,
    # while a staged profile bump must be honored.
    profile_version = _profile_version(list(index_docs.values()))
    profile_doc = _profile_doc(list(index_docs.values()))

    findings: list[Finding] = []
    for doc in docs:
        findings.extend(check_parse(doc))
        findings.extend(check_duplicate_keys(doc))
        findings.extend(check_unknown_type(doc))
        findings.extend(check_forbidden_active_type(doc))
        if not doc.yaml_ok or not doc.has_frontmatter:
            continue
        findings.extend(check_archive_metadata(doc))
        _apply_type_rules(
            doc, link_index, profile_version, profile_doc, findings,
            staged=True,
        )

    # Staged-specific gates.
    findings.extend(git_checks.check_staged_runtime_files(repo))
    findings.extend(check_tracked_raw(git_checks.index_files(repo)))
    findings.extend(git_checks.check_staged_score_binding(repo, by_rel))
    findings.extend(git_checks.check_staged_regional_shadow(repo, by_rel))
    findings.extend(git_checks.check_staged_status_decision(repo, by_rel))
    findings.extend(git_checks.check_staged_v12_contracts(repo, docs, index_docs, link_index))

    # V1.3 Phase 3: identity consistency limited to staged .md docs and their
    # related identity Evidence (Advisor / ledger must land in the same commit).
    staged_md = {p for p in staged if p.endswith(".md")}
    if staged_md:
        findings.extend(check_identity_consistency(index_docs, link_index,
                                                   focus_paths=staged_md))
        findings.extend(check_screening_consistency(index_docs,
                                                    focus_paths=staged_md))

    # V1.3 Phase 2 Wave 1: validate staged repo-local Agent Skills structurally,
    # strictly against the Git INDEX (next-commit tree): staged blobs via
    # read_index_file, dir-survival via git ls-files. Unstaged working-tree
    # edits must not affect pre-commit validation.
    staged_skills = [p for p in staged if p.startswith(".agents/skills/")]
    if staged_skills:
        index_paths = git_checks.index_files(repo)
        findings.extend(check_staged_skills(repo, staged_skills, index_paths))

    return findings


def scan_all_docs(repo: str) -> list[Doc]:
    return load_all_markdown(os.path.abspath(repo), ENTITY_SUBDIRS)


def census_for(docs: list[Doc]) -> dict:
    return build_census(docs)
