from __future__ import annotations

from pathlib import Path

from phdscout_discovery.repo_compare import exact_name_hints, load_advisor_names


def write_advisor(root: Path, stem: str, name: str = ""):
    directory = root / "03-Advisors"
    directory.mkdir(exist_ok=True)
    (directory / f"{stem}.md").write_text(
        f"---\ntype: advisor\nname: \"{name}\"\n---\n", encoding="utf-8")


def test_exact_case_whitespace_normalization(tmp_path):
    write_advisor(tmp_path, "测试大学-Alice Smith", " Alice   Smith ")
    index = load_advisor_names(tmp_path)
    assert len(exact_name_hints("alice smith", index)) == 1


def test_substring_does_not_match(tmp_path):
    write_advisor(tmp_path, "测试大学-Alice Smith")
    assert exact_name_hints("Alice", load_advisor_names(tmp_path)) == []


def test_chinese_transliteration_does_not_match(tmp_path):
    write_advisor(tmp_path, "测试大学-李环")
    assert exact_name_hints("Li Huan", load_advisor_names(tmp_path)) == []


def test_multiple_repo_candidates_are_hints(tmp_path):
    write_advisor(tmp_path, "甲大学-张三")
    write_advisor(tmp_path, "乙大学-张三")
    rows = exact_name_hints("张三", load_advisor_names(tmp_path))
    assert len(rows) == 2
    assert {row["meaning"] for row in rows} == {"NAME_MATCH_HINT_ONLY"}


def test_nested_and_legacy_advisors_are_both_discovered(tmp_path):
    write_advisor(tmp_path, "甲大学-张三")
    nested = tmp_path / "03-Advisors" / "乙大学" / "乙大学-张三.md"
    nested.parent.mkdir(parents=True)
    nested.write_text('---\ntype: advisor\nname: 张三\n---\n', encoding="utf-8")
    rows = exact_name_hints("张三", load_advisor_names(tmp_path))
    assert {r["advisor_path"] for r in rows} == {
        "03-Advisors/甲大学-张三.md", "03-Advisors/乙大学/乙大学-张三.md"}


def test_category_and_school_advisor_path_is_discovered(tmp_path):
    path = tmp_path / "03-Advisors" / "985高校" / "测试大学" / "测试大学-张三.md"
    path.parent.mkdir(parents=True)
    path.write_text('---\ntype: advisor\nname: 张三\n---\n', encoding="utf-8")
    rows = exact_name_hints("张三", load_advisor_names(tmp_path))
    assert [r["advisor_path"] for r in rows] == ["03-Advisors/985高校/测试大学/测试大学-张三.md"]
