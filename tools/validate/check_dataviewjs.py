#!/usr/bin/env python3
"""Statically check JavaScript syntax in DataviewJS Markdown fences.

The checker scans ``00-Home/**/*.md`` (not a hard-coded dashboard list),
extracts fenced ``dataviewjs`` blocks using Markdown fence rules, and invokes
``node --check`` on temporary files outside the repository.

Exit codes:
  0 = every extracted block is syntactically valid
  1 = at least one fence or JavaScript syntax error
  2 = usage, repository, or Node runtime error
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


_OPEN_RE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")


class DataviewJSBlock:
    __slots__ = ("path", "index", "source", "source_start_line", "unclosed")

    def __init__(
        self,
        path: str,
        index: int,
        source: str,
        source_start_line: int,
        unclosed: bool = False,
    ):
        self.path = path
        self.index = index
        self.source = source
        self.source_start_line = source_start_line
        self.unclosed = unclosed


def _is_closing(line: str, fence: str) -> bool:
    stripped = line.strip()
    return bool(
        stripped
        and stripped[0] == fence[0]
        and len(stripped) >= len(fence)
        and set(stripped) == {fence[0]}
    )


def extract_dataviewjs_blocks(path: Path, repo: Path) -> list[DataviewJSBlock]:
    """Extract target fences and retain Markdown-relative source locations."""
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    relative = path.relative_to(repo).as_posix()
    blocks: list[DataviewJSBlock] = []
    active_fence: str | None = None
    active_source: list[str] = []
    active_start = 0
    active_index = 0
    active_target = False

    for line_number, line in enumerate(lines, start=1):
        if active_fence is not None:
            if _is_closing(line, active_fence):
                if active_target:
                    blocks.append(
                        DataviewJSBlock(
                            relative,
                            active_index,
                            "".join(active_source),
                            active_start,
                        )
                    )
                    active_index += 1
                active_fence = None
                active_source = []
                active_target = False
            elif active_target:
                active_source.append(line)
            continue

        match = _OPEN_RE.match(line)
        if not match:
            continue
        fence, info = match.groups()
        active_fence = fence
        active_target = info.strip().split(maxsplit=1)[0:1] == ["dataviewjs"]
        active_source = []
        active_start = line_number + 1

    if active_fence is not None and active_target:
        blocks.append(
            DataviewJSBlock(
                relative,
                active_index,
                "".join(active_source),
                active_start,
                unclosed=True,
            )
        )
    return blocks


def _dashboard_files(repo: Path) -> list[Path]:
    home = repo / "00-Home"
    if not home.is_dir():
        raise FileNotFoundError(f"dashboard directory not found: {home}")
    return sorted(path for path in home.rglob("*.md") if path.is_file())


def _diagnostic(block: DataviewJSBlock, text: str) -> dict:
    return {
        "path": block.path,
        "block_index": block.index,
        "source_start_line": block.source_start_line,
        "diagnostic": text.strip() or "node --check failed without diagnostic",
    }


def check_repo(repo: str | Path) -> tuple[int, dict]:
    root = Path(repo).resolve()
    files = _dashboard_files(root)
    blocks = [
        block
        for path in files
        for block in extract_dataviewjs_blocks(path, root)
    ]

    node = shutil.which("node")
    if node is None:
        return 2, {
            "files_scanned": len(files),
            "dataviewjs_blocks": len(blocks),
            "syntax_errors": [],
            "node_runtime": None,
            "error": "NODE_RUNTIME_NOT_AVAILABLE",
        }
    try:
        version_result = subprocess.run(
            [node, "--version"], capture_output=True, text=True, check=False
        )
    except OSError:
        return 2, {
            "files_scanned": len(files),
            "dataviewjs_blocks": len(blocks),
            "syntax_errors": [],
            "node_runtime": None,
            "error": "NODE_RUNTIME_NOT_AVAILABLE",
        }
    if version_result.returncode != 0:
        return 2, {
            "files_scanned": len(files),
            "dataviewjs_blocks": len(blocks),
            "syntax_errors": [],
            "node_runtime": None,
            "error": "NODE_RUNTIME_NOT_AVAILABLE",
        }

    errors: list[dict] = []
    with tempfile.TemporaryDirectory(prefix="phdscout-dataviewjs-") as temp_dir:
        temp_root = Path(temp_dir)
        for number, block in enumerate(blocks):
            if block.unclosed:
                errors.append(_diagnostic(block, "unclosed dataviewjs fence"))
                continue
            temp_path = temp_root / f"block-{number}.js"
            temp_path.write_text(block.source, encoding="utf-8")
            result = subprocess.run(
                [node, "--check", str(temp_path)],
                capture_output=True,
                text=True,
                check=False,
            )
            if result.returncode != 0:
                diagnostic = "\n".join(
                    part for part in (result.stdout, result.stderr) if part
                )
                for path_variant in sorted(
                    {str(temp_path), str(temp_path.resolve())},
                    key=len,
                    reverse=True,
                ):
                    diagnostic = diagnostic.replace(
                        path_variant, f"<temporary>/{temp_path.name}"
                    )
                errors.append(_diagnostic(block, diagnostic))

    return (1 if errors else 0), {
        "files_scanned": len(files),
        "dataviewjs_blocks": len(blocks),
        "syntax_errors": errors,
        "node_runtime": version_result.stdout.strip(),
    }


def _render_text(report: dict) -> str:
    lines = [
        "DataviewJS Static QA",
        "====================",
        f"FILES_SCANNED: {report['files_scanned']}",
        f"DATAVIEWJS_BLOCKS: {report['dataviewjs_blocks']}",
        f"SYNTAX_ERRORS: {len(report['syntax_errors'])}",
        f"NODE_RUNTIME: {report.get('node_runtime') or 'unavailable'}",
    ]
    if report.get("error"):
        lines.append(f"ERROR: {report['error']}")
    for error in report["syntax_errors"]:
        lines += [
            f"ERROR {error['path']} block_index={error['block_index']} "
            f"source_start_line={error['source_start_line']}",
            error["diagnostic"],
        ]
    if not report.get("error"):
        lines.append("PASS" if not report["syntax_errors"] else "FAIL")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    try:
        code, report = check_repo(args.repo)
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"DataviewJS check failed: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(_render_text(report), end="")
    return code


if __name__ == "__main__":
    sys.exit(main())
