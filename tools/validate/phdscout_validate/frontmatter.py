"""Frontmatter parsing with duplicate-key detection.

PyYAML's safe_load silently keeps the last duplicate key; the validator treats
duplicate YAML keys in frontmatter as an ERROR (V1.1 governance).
"""

from __future__ import annotations

import re
from typing import Any

import yaml

from .model import Doc

FRONTMATTER_RE = re.compile(r"^---\n(.*?)\n---\n", re.S)


class _DuplicateKeyLoader(yaml.SafeLoader):
    """SafeLoader that records duplicate mapping keys instead of silently
    overriding. Only applies to top-level and nested mapping nodes in the
    frontmatter."""

    def __init__(self, stream):
        super().__init__(stream)
        self._seen_dup: list[str] = []
        self._state_stack: list[set[str]] = []

    def _check_duplicate(self, node):
        if isinstance(node, yaml.MappingNode):
            seen: set[str] = set()
            self._state_stack.append(seen)
            for key_node, _ in node.value:
                if isinstance(key_node, yaml.ScalarNode):
                    k = key_node.value
                    if k in seen and k not in self._seen_dup:
                        self._seen_dup.append(k)
                    seen.add(k)
        else:
            self._state_stack.append(set())
        return node

    def construct_mapping(self, node, deep=False):
        self._check_duplicate(node)
        try:
            return super().construct_mapping(node, deep=deep)
        finally:
            if self._state_stack:
                self._state_stack.pop()

    def construct_yaml_map(self, node):
        return self.construct_mapping(node, deep=True)


# Re-register with an explicit tag name to avoid clobbering other loaders.
_constructed = False


def _register_loader() -> None:
    global _constructed
    if _constructed:
        return
    _DuplicateKeyLoader.add_constructor(
        yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
        _DuplicateKeyLoader.construct_yaml_map,
    )
    _constructed = True


def load_frontmatter(path: str, relpath: str) -> Doc:
    with open(path, encoding="utf-8") as f:
        content = f.read()
    return load_frontmatter_text(content, path, relpath)


def load_frontmatter_text(content: str, path: str, relpath: str) -> Doc:
    m = FRONTMATTER_RE.match(content)
    if not m:
        return Doc(
            path=path, relpath=relpath, frontmatter_raw="",
            data={}, yaml_ok=True, has_frontmatter=False,
        )
    raw = m.group(1)
    _register_loader()
    loader = _DuplicateKeyLoader(raw)
    try:
        data = loader.get_single_data()
    except yaml.YAMLError as e:
        return Doc(
            path=path, relpath=relpath, frontmatter_raw=raw,
            data={}, yaml_ok=False, parse_error=str(e),
        )
    finally:
        try:
            loader.dispose()
        except Exception:
            pass
    dup = list(getattr(loader, "_seen_dup", []))
    if not isinstance(data, dict):
        data = {}
    return Doc(
        path=path, relpath=relpath, frontmatter_raw=raw,
        data=data, yaml_ok=True, duplicate_keys=dup,
    )


def load_all_markdown(repo: str, subdirs: list[str]) -> list[Doc]:
    """Load frontmatter for every .md file under the given subdirectories."""
    import glob
    import os

    docs: list[Doc] = []
    for sub in subdirs:
        # Entity directories with categorized files must also discover legacy
        # files at the root; the remaining directories keep their old boundary.
        recursive = sub in {"02-Schools", "03-Advisors", "05-Evidence",
                            "06-Comparisons", "07-Decisions", "08-Logs", "09-Contacts"}
        if recursive:
            pattern = os.path.join(repo, sub, "**", "*.md")
        else:
            pattern = os.path.join(repo, sub, "*.md")
        for p in sorted(glob.glob(pattern, recursive=recursive)):
            rel = os.path.relpath(p, repo)
            docs.append(load_frontmatter(p, rel))
    return docs
