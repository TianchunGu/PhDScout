"""Optional Evidence archive metadata and explicit local byte inspection.

Static checks never consult the filesystem. Only inspect_archive/check_local_archives
read raw bytes; the normal full/staged runners must never call them.
"""

from __future__ import annotations

import hashlib
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import stat

from .model import Doc, Finding, Severity

ARCHIVE_FIELDS = ("archived_file", "archived_sha256", "archived_size_bytes")
SHA256_RE = re.compile(r"[0-9a-f]{64}")


def _blank(value) -> bool:
    return value is None or value == ""


def _finding(doc: Doc, rule: str, message: str, field: str) -> Finding:
    return Finding(rule, Severity.ERROR, doc.relpath, message, field=field)


def valid_archive_path(value) -> bool:
    """Portable, literal repo-relative POSIX path beneath raw/, without I/O."""
    if not isinstance(value, str) or not value.startswith("raw/"):
        return False
    if "\\" in value or ":" in value or any(ord(c) < 32 or ord(c) == 127 for c in value):
        return False
    if PurePosixPath(value).is_absolute() or PureWindowsPath(value).drive:
        return False
    return all(part not in ("", ".", "..") for part in value.split("/"))


def check_archive_metadata(doc: Doc) -> list[Finding]:
    """Canonical validation: optional fields, ownership, path/hash/size only."""
    if not any(key in doc.data for key in ARCHIVE_FIELDS):
        return []
    if doc.data.get("type") != "evidence":
        return [_finding(doc, "ARCH001", "archive metadata belongs only to Evidence",
                         key) for key in ARCHIVE_FIELDS if key in doc.data]
    out: list[Finding] = []
    path = doc.data.get("archived_file")
    digest = doc.data.get("archived_sha256")
    size = doc.data.get("archived_size_bytes")
    if not _blank(path) and not valid_archive_path(path):
        out.append(_finding(doc, "ARCH002", "archived_file must be a repo-relative raw/ "
                            "file path; no absolute path, dot/traversal component, backslash, "
                            "colon or control character", "archived_file"))
    if not _blank(digest) and (not isinstance(digest, str) or not SHA256_RE.fullmatch(digest)):
        out.append(_finding(doc, "ARCH003", "archived_sha256 must be 64 lowercase hex characters",
                            "archived_sha256"))
    if not _blank(size) and (type(size) is not int or size < 0):
        out.append(_finding(doc, "ARCH004", "archived_size_bytes must be a nonnegative integer",
                            "archived_size_bytes"))
    url = doc.data.get("url")
    if not _blank(path) and (not isinstance(url, str) or not url.strip()):
        out.append(_finding(doc, "ARCH005", "local archive does NOT replace source URL; "
                            "retain the original URL even if inaccessible", "url"))
    return out


def check_tracked_raw(paths: list[str]) -> list[Finding]:
    """raw/ is never a Git artifact, including an accidentally staged symlink."""
    return [Finding("REPO003", Severity.ERROR, path, "local raw cache must not be tracked by Git")
            for path in sorted(paths) if path == "raw" or path.startswith("raw/")]


class LocalArchiveError(ValueError):
    def __init__(self, rule: str, message: str):
        super().__init__(message)
        self.rule = rule


def inspect_archive(repo: str, relative: str) -> dict:
    """Read a regular original-byte file, rejecting symlinks before opening.

    No network, copying, extraction, conversion or metadata writeback. Run on a
    quiescent local cache (concurrent filesystem mutation is not supported).
    """
    if not valid_archive_path(relative):
        raise LocalArchiveError("ARCH002", "invalid repo-relative raw/ path")
    root = Path(repo).resolve()
    target = root
    try:
        # Reject all symlink components, including raw itself and dangling links.
        for part in relative.split("/"):
            target = target / part
            if stat.S_ISLNK(target.lstat().st_mode):
                raise LocalArchiveError("LARCH001", "archive path must not contain a symlink")
        resolved = target.resolve(strict=True)
        if not resolved.is_relative_to(root / "raw"):
            raise LocalArchiveError("LARCH001", "archive path escapes local raw cache")
        if not stat.S_ISREG(resolved.stat().st_mode):
            raise LocalArchiveError("LARCH002", "archive target must be a regular file")
        digest = hashlib.sha256()
        size = 0
        with resolved.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
                size += len(chunk)
        return {"archived_file": relative, "archived_sha256": digest.hexdigest(),
                "archived_size_bytes": size}
    except FileNotFoundError as exc:
        raise LocalArchiveError("LARCH002", "local archive file is missing") from exc
    except (OSError, RuntimeError) as exc:
        raise LocalArchiveError("LARCH002", f"cannot read local archive: {exc}") from exc


def check_local_archives(doc: Doc, repo: str) -> tuple[list[Finding], dict | None]:
    """Explicit local check only; absent cache is a local failure, never CI failure."""
    findings = check_archive_metadata(doc)
    relative = doc.data.get("archived_file")
    if findings or _blank(relative):
        return findings, None
    try:
        actual = inspect_archive(repo, relative)
    except LocalArchiveError as exc:
        return [_finding(doc, exc.rule, str(exc), "archived_file")], None
    for key, rule in (("archived_sha256", "LARCH003"), ("archived_size_bytes", "LARCH004")):
        expected = doc.data.get(key)
        if not _blank(expected) and expected != actual[key]:
            findings.append(_finding(doc, rule,
                                     f"{key} mismatch: expected={expected}, actual={actual[key]}", key))
    return findings, actual
