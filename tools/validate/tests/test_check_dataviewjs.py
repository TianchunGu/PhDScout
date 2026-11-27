"""Focused tests for Markdown fence extraction and Node syntax gating."""

from __future__ import annotations

import importlib.util
from pathlib import Path


_VALIDATE_ROOT = Path(__file__).resolve().parent.parent


def _load_checker():
    path = _VALIDATE_ROOT / "check_dataviewjs.py"
    spec = importlib.util.spec_from_file_location("check_dataviewjs", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_extracts_one_valid_block_with_source_location(tmp_path):
    checker = _load_checker()
    path = tmp_path / "00-Home" / "one.md"
    _write(path, "# title\n\n```dataviewjs\nconst value = 1;\n```\n")
    blocks = checker.extract_dataviewjs_blocks(path, tmp_path)
    assert len(blocks) == 1
    assert blocks[0].index == 0
    assert blocks[0].source == "const value = 1;\n"
    assert blocks[0].source_start_line == 4
    assert blocks[0].unclosed is False


def test_multiple_blocks_and_non_target_fence_are_separate(tmp_path):
    checker = _load_checker()
    path = tmp_path / "00-Home" / "many.md"
    _write(
        path,
        """```dataview
this is not JavaScript
```
```dataviewjs
const first = 1;
```
~~~dataviewjs
const second = 2;
~~~
""",
    )
    blocks = checker.extract_dataviewjs_blocks(path, tmp_path)
    assert [(block.index, block.source.strip()) for block in blocks] == [
        (0, "const first = 1;"),
        (1, "const second = 2;"),
    ]


def test_unclosed_target_fence_is_reported(tmp_path):
    checker = _load_checker()
    path = tmp_path / "00-Home" / "broken-fence.md"
    _write(path, "```dataviewjs\nconst value = 1;\n")
    blocks = checker.extract_dataviewjs_blocks(path, tmp_path)
    assert len(blocks) == 1
    assert blocks[0].unclosed is True
    code, report = checker.check_repo(tmp_path)
    assert code == 1
    assert report["syntax_errors"][0]["block_index"] == 0
    assert "unclosed dataviewjs fence" in report["syntax_errors"][0]["diagnostic"]


def test_valid_and_invalid_blocks_and_files(tmp_path):
    checker = _load_checker()
    _write(tmp_path / "00-Home" / "valid.md", "```dataviewjs\nconst value = 1;\n```\n")
    _write(tmp_path / "00-Home" / "invalid.md", "```dataviewjs\nconst = ;\n```\n")
    _write(tmp_path / "00-Home" / "plain.md", "# no block\n")
    code, report = checker.check_repo(tmp_path)
    assert code == 1
    assert report["files_scanned"] == 3
    assert report["dataviewjs_blocks"] == 2
    assert len(report["syntax_errors"]) == 1
    assert report["syntax_errors"][0]["path"] == "00-Home/invalid.md"
    assert report["syntax_errors"][0]["block_index"] == 0
    assert str(tmp_path) not in report["syntax_errors"][0]["diagnostic"]
    second_code, second_report = checker.check_repo(tmp_path)
    assert second_code == code
    assert second_report == report


def test_node_missing_is_environment_error(tmp_path, monkeypatch):
    checker = _load_checker()
    _write(tmp_path / "00-Home" / "one.md", "```dataviewjs\nconst value = 1;\n```\n")
    monkeypatch.setattr(checker.shutil, "which", lambda name: None)
    code, report = checker.check_repo(tmp_path)
    assert code == 2
    assert report["error"] == "NODE_RUNTIME_NOT_AVAILABLE"
