"""Offline unit tests for the portfolio acquisition helpers (no network).

`acquire` is import-safe without extra dependencies (PyYAML is imported lazily
inside `school_english_names`), so these run in CI.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "portfolio"))

import acquire  # noqa: E402


def test_school_english_names_reads_category_region_and_legacy(tmp_path, monkeypatch):
    nested = tmp_path / "02-Schools" / "985高校" / "四川省" / "示范大学.md"
    nested.parent.mkdir(parents=True)
    nested.write_text('---\nname: 示范大学\nname_en: Demo University\n---\n', encoding="utf-8")
    legacy = tmp_path / "02-Schools" / "旧学校.md"
    legacy.write_text('---\nname: 旧学校\nname_en: Old University\n---\n', encoding="utf-8")
    monkeypatch.setattr(acquire, "REPO", tmp_path)
    assert acquire.school_english_names() == {"示范大学": "Demo University", "旧学校": "Old University"}


def test_norm_name_is_accent_insensitive_and_order_sensitive():
    """`norm_name` is an identity key: it folds accents but preserves order."""
    assert acquire.norm_name("Torsten Höfler") == acquire.norm_name("Torsten Hofler")
    assert acquire.norm_name("Shigang Li") == "shigangli"
    assert acquire.norm_name("Li Shigang") == "lishigang"  # order preserved
    assert acquire.norm_name("") == ""


def test_name_compatible_accepts_abbreviation_forms():
    cands = ["Shigang Li", "lishigang"]
    assert acquire.name_compatible("Shigang Li", cands)
    assert acquire.name_compatible("Li Shigang", cands)  # reversed order
    assert not acquire.name_compatible("Ming Chen", cands)
    # email pinyin key: surname + given initial
    assert acquire.name_compatible("Xiong Fu", ["fux"])
    # initial + surname
    assert acquire.name_compatible("Shaoshuai Zhang", ["szhang94"])
    # a different person sharing the surname must not pass
    assert not acquire.name_compatible("Wei Zhang", ["szhang94"])


def test_title_matches_is_conservative():
    known = ("FlashSparse: Minimizing Computation Redundancy for Fast "
             "Sparse Matrix Multiplication")
    assert acquire.title_matches(known, known)
    assert acquire.title_matches(
        known, "FlashSparse: minimizing computation redundancy for fast sparse "
               "matrix multiplication")
    assert not acquire.title_matches(known, "OptiFX: automatic optimization")
    assert not acquire.title_matches("DHash", "A completely different paper")


def test_display_name_and_orcid_extraction():
    a = {"given": "Shigang", "family": "Li", "ORCID": "https://orcid.org/0000-0003-0022-7865"}
    assert acquire.display_name_of(a) == "Shigang Li"
    assert acquire.orcid_of(a) == "0000-0003-0022-7865"
    assert acquire.display_name_of({"name": "Some Consortium"}) == "Some Consortium"
    assert acquire.orcid_of({}) is None


def test_build_manifest_s2_keeps_ordered_authors_and_provider_ids():
    items = [{
        "paperId": "abc123",
        "title": "A Paper",
        "year": "2024",
        "venue": "PPoPP",
        "externalIds": {"DOI": "10.1/x"},
        "publicationTypes": ["JournalArticle"],
        "authors": [{"authorId": "1", "name": "A One"},
                    {"authorId": "2", "name": "B Two"}],
        "abstract": "text",
    }]
    manifest, sidecar, abstracts = acquire.build_manifest_s2(items)
    assert manifest["records"][0]["authors"] == ["A One", "B Two"]
    assert sidecar["s2:abc123"] == ["s2:1", "s2:2"]
    assert abstracts == {"s2:abc123": "text"}
    assert manifest["source"] == "semantic-scholar"


def test_build_manifest_s2_skips_records_without_authors():
    manifest, sidecar, _ = acquire.build_manifest_s2(
        [{"paperId": "x", "title": "No authors", "authors": []}])
    assert manifest["records"] == []
    assert sidecar == {}


def test_name_compatible_handles_empty_inputs():
    assert not acquire.name_compatible("", ["Shigang Li"])
    assert not acquire.name_compatible("Shigang Li", [])
    assert acquire.name_compatible("Shigang Li", ["Shigang Li"])
