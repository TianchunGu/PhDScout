"""Synthetic-only archive contract regressions; no real raw files or network."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest
import yaml

from local_archive_check import main
from phdscout_validate.frontmatter import load_frontmatter_text
from phdscout_validate.local_archives import (
    check_archive_metadata, check_local_archives, check_tracked_raw,
)
from phdscout_validate.model import Options, Severity
from phdscout_validate.runner import run_full, run_staged
from .conftest import VALID_EVIDENCE, git_stage, write_file

RAW_PATH = "raw/测试大学/admission/2027/2026-09-12_博士目录.pdf"
CONTENT = b"%PDF-synthetic\r\n\x00\xff\x80\noriginal bytes\r\n"
DIGEST = hashlib.sha256(CONTENT).hexdigest()
EVIDENCE_PATH = "05-Evidence/archive.md"


def _doc(**fields):
    data = load_frontmatter_text(VALID_EVIDENCE, "e", EVIDENCE_PATH).data
    data["evidence_mode"] = "SOURCE"
    data.update(fields)
    text = "---\n" + yaml.safe_dump(data, allow_unicode=True, sort_keys=False) + "---\n"
    return load_frontmatter_text(text, "e", EVIDENCE_PATH)


def _write_evidence(repo, **fields):
    doc = _doc(**fields)
    write_file(repo, EVIDENCE_PATH, "---\n" + doc.frontmatter_raw + "\n---\n")
    return doc


def _raw(repo, content=CONTENT):
    path = Path(repo) / RAW_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def _errors(findings):
    return [f for f in findings if f.severity == Severity.ERROR]


@pytest.mark.parametrize("fields", [
    {}, {"archived_file": None}, {"archived_file": ""},
    {"archived_file": "", "archived_sha256": "", "archived_size_bytes": None},
    {"archived_file": None, "archived_sha256": None, "archived_size_bytes": ""},
    {"archived_file": RAW_PATH}, {"archived_file": "raw/file.json"},
    {"archived_file": "raw/测试大学/research/a b.xml", "archived_sha256": DIGEST,
     "archived_size_bytes": len(CONTENT)},
    {"archived_size_bytes": 0}, {"archived_sha256": "0" * 64},
])
def test_static_valid_and_legacy_blank(fields):
    assert check_archive_metadata(_doc(**fields)) == []


def test_legacy_without_any_archive_fields():
    doc = _doc()
    doc.data.pop("archived_file")
    assert check_archive_metadata(doc) == []


@pytest.mark.parametrize("path", [
    "/tmp/file.pdf", "/raw/file.pdf", "C:/raw/file.pdf", "C:raw/file.pdf",
    "\\\\server\\raw\\file.pdf", "../raw/file.pdf", "raw/../file.pdf",
    "raw/a/../../file.pdf", "05-Evidence/file.pdf", "raw", "raw/", "raw//a.pdf",
    "raw/./a.pdf", "./raw/a.pdf", "raw/a/", "raw/..\\file.pdf",
    "raw/a\x00.pdf", "raw/a\n.pdf", "raw/a:stream", " raw/a.pdf", 42, False, [], {},
])
def test_static_invalid_paths(path):
    assert "ARCH002" in {f.rule_id for f in check_archive_metadata(_doc(archived_file=path))}


@pytest.mark.parametrize("digest", ["abc", "A" * 64, "g" * 64, "a" * 63, "a" * 65,
                                         "a" * 64 + "\n", 123, False, [], {}])
def test_static_invalid_sha256(digest):
    assert "ARCH003" in {f.rule_id for f in check_archive_metadata(_doc(archived_sha256=digest))}


@pytest.mark.parametrize("size", [-1, 1.5, "10", True, False, [], {}])
def test_static_invalid_size(size):
    assert "ARCH004" in {f.rule_id for f in check_archive_metadata(_doc(archived_size_bytes=size))}


@pytest.mark.parametrize("owner", ["advisor", "school", "decision", "contact", "comparison"])
def test_archive_fields_belong_only_to_evidence(owner):
    findings = check_archive_metadata(_doc(type=owner))
    assert {f.rule_id for f in findings} == {"ARCH001"}


@pytest.mark.parametrize("url", [None, "", "  "])
def test_archive_cannot_replace_source_url(url):
    assert "ARCH005" in {f.rule_id for f in check_archive_metadata(_doc(archived_file=RAW_PATH, url=url))}


def test_local_bytes_match_and_are_unchanged(tmp_path):
    path = _raw(tmp_path)
    before = path.read_bytes()
    doc = _doc(archived_file=RAW_PATH, archived_sha256=DIGEST, archived_size_bytes=len(CONTENT))
    findings, actual = check_local_archives(doc, str(tmp_path))
    assert findings == []
    assert actual == {"archived_file": RAW_PATH, "archived_sha256": DIGEST,
                      "archived_size_bytes": len(CONTENT)}
    assert path.read_bytes() == before


def test_local_optional_hash_and_size(tmp_path):
    _raw(tmp_path)
    findings, actual = check_local_archives(_doc(archived_file=RAW_PATH), str(tmp_path))
    assert findings == [] and actual["archived_sha256"] == DIGEST


@pytest.mark.parametrize("fields,rule", [
    ({"archived_sha256": "a" * 64}, "LARCH003"),
    ({"archived_size_bytes": 0}, "LARCH004"),
])
def test_local_mismatch(tmp_path, fields, rule):
    _raw(tmp_path)
    findings, actual = check_local_archives(_doc(archived_file=RAW_PATH, **fields), str(tmp_path))
    assert {f.rule_id for f in findings} == {rule}
    assert actual["archived_sha256"] == DIGEST


@pytest.mark.parametrize("raw_exists", [False, True])
def test_explicit_local_missing_file_fails(tmp_path, raw_exists):
    if raw_exists:
        (tmp_path / "raw").mkdir()
    findings, actual = check_local_archives(_doc(archived_file=RAW_PATH), str(tmp_path))
    assert {f.rule_id for f in findings} == {"LARCH002"}
    assert actual is None


@pytest.mark.parametrize("kind", ["root", "parent", "file", "dangling", "inside"])
def test_local_rejects_symlinks_before_reading(tmp_path, kind):
    repo = tmp_path / "repo"
    repo.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "private.pdf").write_bytes(b"must not read")
    if kind == "root":
        (repo / "raw").symlink_to(outside, target_is_directory=True)
        relative = "raw/private.pdf"
    else:
        (repo / "raw").mkdir()
        if kind == "parent":
            (repo / "raw/link").symlink_to(outside, target_is_directory=True)
            relative = "raw/link/private.pdf"
        else:
            target = outside / ("missing.pdf" if kind == "dangling" else "private.pdf")
            if kind == "inside":
                target = _raw(repo)
            (repo / "raw/link.pdf").symlink_to(target)
            relative = "raw/link.pdf"
    findings, actual = check_local_archives(_doc(archived_file=relative), str(repo))
    assert {f.rule_id for f in findings} == {"LARCH001"}
    assert actual is None


def test_local_directory_and_fifo_rejected(tmp_path):
    (tmp_path / "raw/folder").mkdir(parents=True)
    findings, _ = check_local_archives(_doc(archived_file="raw/folder"), str(tmp_path))
    assert {f.rule_id for f in findings} == {"LARCH002"}
    if hasattr(os, "mkfifo"):
        os.mkfifo(tmp_path / "raw/pipe")
        findings, _ = check_local_archives(_doc(archived_file="raw/pipe"), str(tmp_path))
        assert {f.rule_id for f in findings} == {"LARCH002"}


def test_local_invalid_path_never_reads(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("invalid metadata must not cause any archive I/O")
    monkeypatch.setattr("phdscout_validate.local_archives.inspect_archive", forbidden)
    findings, actual = check_local_archives(_doc(archived_file="raw/../secret"), str(tmp_path))
    assert {f.rule_id for f in findings} == {"ARCH002"}
    assert actual is None


@pytest.mark.parametrize("raw_state", ["absent", "mismatch", "symlink"])
def test_normal_full_and_staged_do_not_consult_raw(git_repo_root, monkeypatch, raw_state):
    repo = git_repo_root
    _write_evidence(repo, archived_file=RAW_PATH, archived_sha256=DIGEST,
                    archived_size_bytes=len(CONTENT))
    git_stage(repo, EVIDENCE_PATH)
    if raw_state == "mismatch":
        _raw(repo, b"different bytes")
    elif raw_state == "symlink":
        (Path(repo) / "raw").symlink_to(Path(repo).parent, target_is_directory=True)
    def forbidden(*args, **kwargs):
        pytest.fail("normal validator must not inspect raw bytes")
    monkeypatch.setattr("phdscout_validate.local_archives.inspect_archive", forbidden)
    assert _errors(run_full(Options(repo=repo))) == []
    assert _errors(run_staged(Options(repo=repo, staged=True))) == []


def test_staged_archive_metadata_uses_index_blob(git_repo_root):
    repo = git_repo_root
    _write_evidence(repo, archived_file=RAW_PATH, archived_sha256="invalid")
    git_stage(repo, EVIDENCE_PATH)
    _write_evidence(repo, archived_file=RAW_PATH, archived_sha256=DIGEST)
    assert _errors(run_full(Options(repo=repo))) == []
    assert "ARCH003" in {f.rule_id for f in run_staged(Options(repo=repo, staged=True))}


def test_full_and_staged_enforce_owner_even_on_index(git_repo_root):
    write_file(git_repo_root, "05-Evidence/index.md",
               '---\ntype: index\narchived_file: ""\n---\n')
    git_stage(git_repo_root, "05-Evidence/index.md")
    assert "ARCH001" in {f.rule_id for f in run_full(Options(repo=git_repo_root))}
    assert "ARCH001" in {f.rule_id for f in run_staged(Options(repo=git_repo_root, staged=True))}


def test_tracked_raw_gate_is_root_anchored():
    assert [f.path for f in check_tracked_raw(["raw", "raw/a.pdf", "tools/raw/a.pdf"])] == [
        "raw", "raw/a.pdf"]


def test_full_and_staged_reject_tracked_raw(git_repo_root):
    # Synthetic repository has no ignore rule: no force-add is used.
    _raw(git_repo_root)
    git_stage(git_repo_root, RAW_PATH)
    assert "REPO003" in {f.rule_id for f in run_full(Options(repo=git_repo_root))}
    assert "REPO003" in {f.rule_id for f in run_staged(Options(repo=git_repo_root, staged=True))}


@pytest.mark.parametrize("present", [True, False])
def test_cli_local_pass_or_missing_exit_code(repo_root, capsys, present):
    (Path(repo_root) / "99-System").mkdir()
    _write_evidence(repo_root, archived_file=RAW_PATH, archived_sha256=DIGEST,
                    archived_size_bytes=len(CONTENT))
    if present:
        _raw(repo_root)
    assert main(["--repo", repo_root, "--json"]) == (0 if present else 1)
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == ("PASS" if present else "FAIL")
    assert report["mode"] == "LOCAL_ARCHIVE_CHECK"
    assert report["archives_read"] == int(present)
    if present:
        assert report["archives"][0]["hash_checked"] is True
        assert report["archives"][0]["size_checked"] is True


def test_cli_reports_unchecked_optional_metadata(repo_root, capsys):
    (Path(repo_root) / "99-System").mkdir()
    _write_evidence(repo_root, archived_file=RAW_PATH)
    _raw(repo_root)
    assert main(["--repo", repo_root, "--json"]) == 0
    row = json.loads(capsys.readouterr().out)["archives"][0]
    assert row["hash_checked"] is False
    assert row["size_checked"] is False


def test_cli_mismatch_returns_failure_with_actual_bytes(repo_root, capsys):
    (Path(repo_root) / "99-System").mkdir()
    _write_evidence(repo_root, archived_file=RAW_PATH, archived_sha256="a" * 64,
                    archived_size_bytes=0)
    _raw(repo_root)
    assert main(["--repo", repo_root, "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert set(report["by_rule"]) == {"LARCH003", "LARCH004"}
    assert report["archives"][0]["actual"]["archived_sha256"] == DIGEST


def test_cli_no_archives_and_no_raw_is_pass(repo_root, capsys):
    (Path(repo_root) / "99-System").mkdir()
    assert main(["--repo", repo_root]) == 0
    assert "Archives read: 0" in capsys.readouterr().out


def test_cli_parse_failure_is_not_silently_skipped(repo_root, capsys):
    (Path(repo_root) / "99-System").mkdir()
    write_file(repo_root, EVIDENCE_PATH, "---\ntype: evidence\narchived_file: [broken\n---\n")
    assert main(["--repo", repo_root, "--json"]) == 1
    assert "YAML002" in json.loads(capsys.readouterr().out)["by_rule"]


def test_cli_bad_repo_is_operational_failure(tmp_path, capsys):
    assert main(["--repo", str(tmp_path)]) == 2
    assert "does not look like a PhDScout" in capsys.readouterr().err
