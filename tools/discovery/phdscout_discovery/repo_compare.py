"""Read-only exact normalized Advisor-name comparison."""

from __future__ import annotations

from pathlib import Path

import yaml

from .normalize import clean_text, normalized_name


def load_advisor_names(repo: str | Path) -> dict[str, list[dict]]:
    root = Path(repo).resolve()
    advisor_dir = root / "03-Advisors"
    matches: dict[str, list[dict]] = {}
    if not advisor_dir.is_dir():
        return matches
    for path in sorted(advisor_dir.rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        if not text.startswith("---\n"):
            continue
        try:
            frontmatter = yaml.safe_load(text.split("---", 2)[1]) or {}
        except yaml.YAMLError:
            continue
        if not isinstance(frontmatter, dict) or frontmatter.get("type") != "advisor":
            continue
        names: set[str] = {clean_text(path.stem.split("-", 1)[-1])}
        for key in ("name", "advisor_name"):
            if clean_text(frontmatter.get(key)):
                names.add(clean_text(frontmatter[key]))
        for key in ("aliases", "name_variants"):
            raw = frontmatter.get(key)
            if isinstance(raw, list):
                names.update(clean_text(item) for item in raw if clean_text(item))
        relpath = path.relative_to(root).as_posix()
        for name in sorted(names):
            key = normalized_name(name)
            if key:
                matches.setdefault(key, []).append({
                    "advisor_path": relpath,
                    "advisor_name": name,
                    "match_type": "EXACT_NORMALIZED_NAME_HINT",
                    "meaning": "NAME_MATCH_HINT_ONLY",
                })
    for rows in matches.values():
        rows.sort(key=lambda row: (row["advisor_path"], row["advisor_name"]))
    return matches


def exact_name_hints(display_name: str, index: dict[str, list[dict]]) -> list[dict]:
    return list(index.get(normalized_name(display_name), []))
