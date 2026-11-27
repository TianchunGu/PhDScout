"""Publication Research Engine V1 - deterministic regression tests."""

from __future__ import annotations

import json
import os

import pytest

from phdscout_publication.corpus import build_corpus
from phdscout_publication.dblp import DBLPParseError, parse_dblp_snapshot, parse_dblp_xml
from phdscout_publication.dedupe import dedupe_records
from phdscout_publication.json_manifest import (
    MANIFEST_FORMAT, JSONManifestError, parse_json_manifest,
    records_to_manifest_text)
from phdscout_publication.model import Record, WarningCode
from phdscout_publication.normalize import normalize_title

SAMPLE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<dblpperson name="Fujun He">
  <r>
    <article key="journals/tnsm/He21" mdate="2021-01-01">
      <author>Fujun He</author>
      <title>Preventive Priority Setting Against Multiple Controller Failures in Software Defined Networks</title>
      <pages>2352-2364</pages>
      <year>2023</year>
      <volume>34</volume>
      <journal>IEEE Transactions on Parallel and Distributed Systems</journal>
      <doi>10.1109/TPDS.2023.0000</doi>
      <ee>https://doi.org/10.1109/TPDS.2023.0000</ee>
    </article>
    <inproceedings key="conf/dac/He26">
      <author>Fujun He</author>
      <title>MemFlow: Characterizing Memory Traffic Contention in Disaggregated Architectures</title>
      <year>2026</year>
      <booktitle>63rd ACM/IEEE Design Automation Conference (DAC)</booktitle>
    </inproceedings>
    <article key="journals/tnsm/He22">
      <author>Fujun He</author>
      <title>  Preventive  Priority Setting Against Multiple   Controller Failures</title>
      <year>2023</year>
      <journal>IEEE TNSM</journal>
    </article>
  </r>
</dblpperson>
"""


def _rec(title, year, doi="", venue="", stype="article"):
    return Record(source_key=f"{stype}:{title}", title=title, year=year,
                  venue=venue, doi=doi, source_record_type=stype)


# --- DBLP XML parse ----------------------------------------------------------

def test_dblp_xml_parse():
    recs = parse_dblp_xml(SAMPLE_XML, as_text=True)
    assert len(recs) == 3
    titles = {r.title for r in recs}
    assert any("MemFlow" in t for t in titles)
    assert any("Preventive Priority" in t for t in titles)


def test_invalid_xml_graceful_failure(tmp_path):
    bad = tmp_path / "bad.xml"
    bad.write_text("<dblp><article><title>unclosed", encoding="utf-8")
    with pytest.raises(DBLPParseError):
        parse_dblp_xml(str(bad))


def test_missing_year_kept_none():
    recs = parse_dblp_xml(
        '<dblpperson name="X"><r><article key="a1"><title>No Year</title>'
        "</article></r></dblpperson>", as_text=True)
    assert len(recs) == 1
    assert recs[0].year is None


def test_title_missing_skipped():
    recs = parse_dblp_xml(
        '<dblpperson name="X"><r><article key="a2"><year>2020</year>'
        "</article></r></dblpperson>", as_text=True)
    assert recs == []


# --- normalization -----------------------------------------------------------

def test_unicode_title_normalization():
    assert normalize_title("  M\xe9mFlow  ") == "mémflow"


def test_whitespace_normalization():
    assert normalize_title("A   B\t\n C") == "a b c"


def test_punctuation_spacing_normalization():
    assert normalize_title("Hello ,World ;") == "hello,world;"


# --- dedupe ------------------------------------------------------------------

def test_doi_exact_dedupe():
    recs = [_rec("Paper A", 2023, doi="10.1/X"), _rec("Paper A", 2023, doi="10.1/X")]
    unique, dups, conflicts = dedupe_records(recs)
    assert len(unique) == 1
    assert len(dups) == 1


def test_title_year_fallback_dedupe():
    recs = [_rec("Paper A", 2023, doi=""), _rec("Paper A", 2023, doi="")]
    unique, dups, conflicts = dedupe_records(recs)
    assert len(unique) == 1
    assert len(dups) == 1


def test_metadata_conflict_not_silently_merged():
    # Same DOI but different year/venue -> conflict group, both kept.
    recs = [_rec("Paper A", 2023, doi="10.1/X", venue="V1"),
            _rec("Paper A", 2024, doi="10.1/X", venue="V2")]
    unique, dups, conflicts = dedupe_records(recs)
    assert len(unique) == 2
    assert len(conflicts) == 1
    assert len(dups) == 0


def test_no_fuzzy_merge():
    # Near-identical but different titles must NOT merge (deterministic only).
    recs = [_rec("Optimizing Kernel Performance", 2023),
            _rec("Optimizing Kernel Performances", 2023)]
    unique, dups, conflicts = dedupe_records(recs)
    assert len(unique) == 2


# --- window + corpus stats ---------------------------------------------------

def test_window_filtering():
    recs = [_rec("P1", 2020), _rec("P2", 2022), _rec("P3", 2026), _rec("P4", 2024)]
    res = build_corpus(recs, from_year=2022, to_year=2026)
    assert res.window_record_count == 3
    assert sorted(r.title for r in res.records) == ["P2", "P3", "P4"]


def test_year_counts():
    recs = [_rec("P1", 2022), _rec("P2", 2022), _rec("P3", 2024)]
    res = build_corpus(recs, from_year=2020, to_year=2026)
    assert res.records_by_year == {2022: 2, 2024: 1}


def test_source_type_counts():
    recs = [_rec("P1", 2022, stype="article"),
            _rec("P2", 2023, stype="inproceedings")]
    res = build_corpus(recs, from_year=2020, to_year=2026)
    assert res.records_by_source_type == {"article": 1, "inproceedings": 1}


def test_empty_corpus():
    res = build_corpus([], from_year=2020, to_year=2026)
    assert res.source_record_count == 0
    assert res.window_record_count == 0
    assert res.records_by_year == {}


def test_missing_year_excluded_from_window():
    recs = [_rec("NoYear", None), _rec("P2024", 2024)]
    res = build_corpus(recs, from_year=2022, to_year=2026)
    assert res.window_record_count == 1


def test_doi_counts():
    recs = [_rec("P1", 2022, doi="10.1/A"), _rec("P2", 2023)]
    res = build_corpus(recs, from_year=2020, to_year=2026)
    assert res.records_with_doi == 1
    assert res.records_without_doi == 1


# --- deterministic output ----------------------------------------------------

def test_same_input_same_output():
    recs1 = [_rec("Paper A", 2023, doi="10.1/X"), _rec("B", 2024)]
    recs2 = [_rec("Paper A", 2023, doi="10.1/X"), _rec("B", 2024)]
    r1 = build_corpus(recs1, from_year=2020, to_year=2026)
    r2 = build_corpus(recs2, from_year=2020, to_year=2026)
    titles1 = [r.title for r in r1.records]
    titles2 = [r.title for r in r2.records]
    assert titles1 == titles2


def test_source_record_type_not_publication_type():
    """DBLP inproceedings must not leak as canonical publication_type."""
    recs = parse_dblp_xml(SAMPLE_XML, as_text=True)
    for r in recs:
        assert r.source_record_type in ("article", "inproceedings")
        assert not hasattr(r, "publication_type")


# --- repo compare (read-only) ------------------------------------------------

def _write_evidence(tmp_path, advisor, rows_yaml):
    ev_dir = tmp_path / "05-Evidence"
    ev_dir.mkdir(parents=True)
    content = (f"---\ntype: evidence\nevidence_mode: SYNTHESIS\n"
               f"subject: \"[[{advisor}]]\"\nsubject_type: advisor\n"
               f"publication_ledger:\n{rows_yaml}\ntags: [phdscout/evidence]\n---\n\n# x\n")
    (ev_dir / f"2026-09-03_{advisor}_综合.md").write_text(content, encoding="utf-8")


def test_compare_against_ledger(tmp_path):
    from phdscout_publication.repo_compare import (
        compare_corpus_with_ledger, load_publication_ledger_rows)
    advisor = "测试大学-张三"
    _write_evidence(tmp_path, advisor,
                    '  - title: "Paper A"\n    year: 2023\n    venue: "V1"\n'
                    '    publication_type: JOURNAL\n    pages: ""\n'
                    "    source_refs: []\n")
    rows = load_publication_ledger_rows(str(tmp_path), advisor)
    assert len(rows) == 1
    corpus = [{"title": "Paper A", "year": 2023},
              {"title": "Brand New Paper", "year": 2026}]
    out = compare_corpus_with_ledger(rows, corpus)
    assert out["ledger_total"] == 1
    assert len(out["overlap"]) == 1
    assert len(out["not_represented"]) == 1
    assert not out["metadata_mismatch_candidates"]


def test_compare_reads_nested_evidence(tmp_path):
    from phdscout_publication.repo_compare import load_publication_ledger_rows
    advisor = "测试大学-张三"
    _write_evidence(tmp_path, advisor, '  - title: "Nested Paper"\n    year: 2023\n')
    source = next((tmp_path / "05-Evidence").glob("*.md"))
    folder = tmp_path / "05-Evidence" / "测试大学" / "张三"
    folder.mkdir(parents=True)
    target = folder / source.name
    source.rename(target)
    target.write_text(target.read_text(encoding="utf-8").replace(
        f"[[{advisor}]]", f"[[03-Advisors/985高校/测试大学/{advisor}]]"), encoding="utf-8")
    assert [row["title"] for row in load_publication_ledger_rows(str(tmp_path), advisor)] == ["Nested Paper"]


def test_compare_mismatch_detected(tmp_path):
    from phdscout_publication.repo_compare import (
        compare_corpus_with_ledger, load_publication_ledger_rows)
    advisor = "测试大学-张三"
    _write_evidence(tmp_path, advisor,
                    '  - title: "Paper A"\n    year: 2020\n    venue: "V1"\n'
                    '    publication_type: JOURNAL\n    pages: ""\n'
                    "    source_refs: []\n")
    rows = load_publication_ledger_rows(str(tmp_path), advisor)
    corpus = [{"title": "Paper A", "year": 2023}]
    out = compare_corpus_with_ledger(rows, corpus)
    assert len(out["metadata_mismatch_candidates"]) == 1


def test_repo_compare_read_only(tmp_path):
    """compare-repo must not write anything into the repo."""
    advisor = "测试大学-张三"
    _write_evidence(tmp_path, advisor,
                    '  - title: "Paper A"\n    year: 2023\n    venue: "V1"\n'
                    '    publication_type: JOURNAL\n    pages: ""\n'
                    "    source_refs: []\n")
    (tmp_path / "corpus.json").write_text(
        json.dumps([{"title": "Paper A", "year": 2023}]), encoding="utf-8")
    import time

    def _snapshot(root):
        snap = {}
        for dp, _ds, fs in os.walk(str(root)):
            for fn in fs:
                full = os.path.join(dp, fn)
                snap[full] = (os.path.getsize(full), os.path.getmtime(full))
        return snap

    before = _snapshot(tmp_path)
    from phdscout_publication.repo_compare import (compare_corpus_with_ledger,
                                                load_corpus_json,
                                                load_publication_ledger_rows)
    rows = load_publication_ledger_rows(str(tmp_path), advisor)
    corpus = load_corpus_json(str(tmp_path / "corpus.json"))
    compare_corpus_with_ledger(rows, corpus)
    time.sleep(0.05)
    after = _snapshot(tmp_path)
    assert before == after


# --- CLI ---------------------------------------------------------------------

def test_cli_ingest_dblp_stdout(tmp_path):
    xml_file = tmp_path / "sample.xml"
    xml_file.write_text(SAMPLE_XML, encoding="utf-8")
    from phdscout_publication.cli import main
    rc = main(["ingest-dblp", "--input", str(xml_file),
               "--from-year", "2022", "--to-year", "2026"])
    assert rc == 0


def test_cli_json_out_deterministic(tmp_path):
    xml_file = tmp_path / "sample.xml"
    xml_file.write_text(SAMPLE_XML, encoding="utf-8")
    out1 = tmp_path / "o1.json"
    out2 = tmp_path / "o2.json"
    from phdscout_publication.cli import main
    rc1 = main(["ingest-dblp", "--input", str(xml_file),
                "--from-year", "2020", "--to-year", "2026",
                "--json-out", str(out1)])
    rc2 = main(["ingest-dblp", "--input", str(xml_file),
                "--from-year", "2020", "--to-year", "2026",
                "--json-out", str(out2)])
    assert rc1 == 0 and rc2 == 0
    assert out1.read_text(encoding="utf-8") == out2.read_text(encoding="utf-8")


# =============================================================================
# Phase 6 Engine Hardening regression tests (P6-F1..F5)
# =============================================================================

# --- P6-F1: normalized title/year fallback dedupe -----------------------------

def test_dedupe_case_variant_same_year():
    """'Paper A' vs 'paper a' (same year, no DOI) must dedupe."""
    recs = [_rec("Paper A", 2023), _rec("paper a", 2023)]
    unique, dups, conflicts = dedupe_records(recs)
    assert len(unique) == 1
    assert len(dups) == 1


def test_dedupe_whitespace_variant_same_year():
    recs = [_rec("Paper   A", 2023), _rec("Paper A", 2023)]
    unique, dups, conflicts = dedupe_records(recs)
    assert len(unique) == 1
    assert len(dups) == 1


def test_dedupe_unicode_equivalent_title():
    recs = [_rec("M\u00e9mFlow", 2023), _rec("Me\u0301mFlow", 2023)]
    unique, dups, conflicts = dedupe_records(recs)
    assert len(unique) == 1
    assert len(dups) == 1


def test_dedupe_punctuation_spacing_variant():
    recs = [_rec("Hello , World", 2023), _rec("Hello, World", 2023)]
    unique, dups, conflicts = dedupe_records(recs)
    assert len(unique) == 1
    assert len(dups) == 1


def test_dedupe_same_title_different_year_not_deduped():
    recs = [_rec("Paper A", 2022), _rec("Paper A", 2023)]
    unique, dups, conflicts = dedupe_records(recs)
    assert len(unique) == 2
    assert len(dups) == 0


def test_dedupe_doi_variants_same_doi():
    """Same DOI via explicit / ee URL forms must dedupe."""
    recs = [_rec("Paper A", 2023, doi="https://doi.org/10.1145/123.456"),
            _rec("Paper A", 2023, doi="10.1145/123.456")]
    unique, dups, conflicts = dedupe_records(recs)
    assert len(unique) == 1
    assert len(dups) == 1


def test_dedupe_doi_case_normalized():
    recs = [_rec("Paper A", 2023, doi="10.1145/ABC.XYZ"),
            _rec("Paper A", 2023, doi="10.1145/abc.xyz")]
    unique, dups, conflicts = dedupe_records(recs)
    assert len(unique) == 1
    assert len(dups) == 1


def test_dedupe_no_fuzzy_semantic_merge():
    """Near-similar but different titles must NOT merge."""
    recs = [_rec("Fast SVD on GPUs", 2023), _rec("Fast SVD on GPU Clusters", 2023)]
    unique, dups, conflicts = dedupe_records(recs)
    assert len(unique) == 2
    assert len(dups) == 0


# --- P6-F2: DBLP venue / booktitle parsing ------------------------------------

def test_inproceedings_booktitle_venue():
    xml = ('<dblpperson name="X"><r><inproceedings key="k1">'
           "<title>Paper</title><year>2026</year>"
           "<booktitle>HPDC</booktitle></inproceedings></r></dblpperson>")
    recs = parse_dblp_xml(xml, as_text=True)
    assert recs[0].source_record_type == "inproceedings"
    assert recs[0].venue == "HPDC"


def test_article_journal_venue():
    xml = ('<dblpperson name="X"><r><article key="k2">'
           "<title>Paper</title><year>2026</year>"
           "<journal>IEEE TPDS</journal></article></r></dblpperson>")
    recs = parse_dblp_xml(xml, as_text=True)
    assert recs[0].source_record_type == "article"
    assert recs[0].venue == "IEEE TPDS"


def test_incollection_booktitle_venue():
    xml = ('<dblpperson name="X"><r><incollection key="k3">'
           "<title>Paper</title><year>2026</year>"
           "<booktitle>LNCS</booktitle></incollection></r></dblpperson>")
    recs = parse_dblp_xml(xml, as_text=True)
    assert recs[0].venue == "LNCS"


# --- P6-F3: DBLP DOI extraction -----------------------------------------------

def test_doi_explicit_element():
    xml = ('<dblpperson name="X"><r><article key="k4">'
           "<title>Paper</title><year>2026</year>"
           "<doi>10.1109/TPDS.2026.1</doi></article></r></dblpperson>")
    recs = parse_dblp_xml(xml, as_text=True)
    assert recs[0].doi == "10.1109/tpds.2026.1"


def test_doi_from_ee_url():
    xml = ('<dblpperson name="X"><r><article key="k5">'
           "<title>Paper</title><year>2026</year>"
           "<ee>https://doi.org/10.1145/123.456</ee>"
           "</article></r></dblpperson>")
    recs = parse_dblp_xml(xml, as_text=True)
    assert recs[0].doi == "10.1145/123.456"


def test_doi_from_dx_doi_url():
    xml = ('<dblpperson name="X"><r><article key="k6">'
           "<title>Paper</title><year>2026</year>"
           "<ee>http://dx.doi.org/10.1145/987.654</ee>"
           "</article></r></dblpperson>")
    recs = parse_dblp_xml(xml, as_text=True)
    assert recs[0].doi == "10.1145/987.654"


def test_non_doi_ee_ignored():
    xml = ('<dblpperson name="X"><r><article key="k7">'
           "<title>Paper</title><year>2026</year>"
           "<ee>https://www.wikidata.org/entity/Q1</ee>"
           "</article></r></dblpperson>")
    recs = parse_dblp_xml(xml, as_text=True)
    assert recs[0].doi == ""


def test_multiple_ee_one_doi():
    """One DOI ee + one non-DOI ee (wikidata) -> DOI extracted."""
    xml = ('<dblpperson name="X"><r><article key="k8">'
           "<title>Paper</title><year>2026</year>"
           "<ee>https://doi.org/10.1145/111.222</ee>"
           "<ee>https://www.wikidata.org/entity/Q9</ee>"
           "</article></r></dblpperson>")
    recs = parse_dblp_xml(xml, as_text=True)
    assert recs[0].doi == "10.1145/111.222"


def test_multiple_distinct_doi_ee_warns_not_silent():
    """Two distinct DOI ee URLs -> ambiguous, warn, doi empty."""
    xml = ('<dblpperson name="X"><r><article key="k9">'
           "<title>Paper</title><year>2026</year>"
           "<ee>https://doi.org/10.1145/111.222</ee>"
           "<ee>https://doi.org/10.1145/333.444</ee>"
           "</article></r></dblpperson>")
    recs = parse_dblp_xml(xml, as_text=True)
    assert recs[0].doi == ""
    assert any("multiple distinct DOI" in w for w in recs[0].extra.get("doi_warnings", []))


# --- P6-F4: conservative repo comparison ---------------------------------------

def test_repo_compare_exact_normalized_title_match(tmp_path):
    from phdscout_publication.repo_compare import (
        compare_corpus_with_ledger, load_publication_ledger_rows)
    advisor = "测试大学-张三"
    _write_evidence(tmp_path, advisor,
                    '  - title: "Paper A"\n    year: 2023\n    venue: "V1"\n'
                    '    publication_type: JOURNAL\n    pages: ""\n'
                    "    source_refs: []\n")
    rows = load_publication_ledger_rows(str(tmp_path), advisor)
    # case/whitespace variant -> exact normalized title -> overlap
    corpus = [{"title": "paper   a", "year": 2023}]
    out = compare_corpus_with_ledger(rows, corpus)
    assert len(out["overlap"]) == 1
    assert not out["not_represented"]


def test_repo_compare_substring_not_overlap(tmp_path):
    """'Fast SVD' vs 'Fast SVD on GPU Architectures' must NOT auto-overlap."""
    from phdscout_publication.repo_compare import (
        compare_corpus_with_ledger, load_publication_ledger_rows)
    advisor = "测试大学-张三"
    _write_evidence(tmp_path, advisor,
                    '  - title: "Fast SVD on GPU Architectures"\n'
                    '    year: 2024\n    venue: "V"\n'
                    '    publication_type: MAIN_FULL\n    pages: ""\n'
                    "    source_refs: []\n")
    rows = load_publication_ledger_rows(str(tmp_path), advisor)
    corpus = [{"title": "Fast SVD", "year": 2024}]
    out = compare_corpus_with_ledger(rows, corpus)
    assert len(out["overlap"]) == 0
    assert len(out["not_represented"]) == 1


def test_repo_compare_same_title_different_year_mismatch_only(tmp_path):
    """P6-F7: same normalized title + both years known + differ is
    METADATA_MISMATCH ONLY - never double-counted as overlap."""
    from phdscout_publication.repo_compare import (
        compare_corpus_with_ledger, load_publication_ledger_rows)
    advisor = "测试大学-张三"
    _write_evidence(tmp_path, advisor,
                    '  - title: "Paper A"\n    year: 2020\n    venue: "V1"\n'
                    '    publication_type: JOURNAL\n    pages: ""\n'
                    "    source_refs: []\n")
    rows = load_publication_ledger_rows(str(tmp_path), advisor)
    corpus = [{"title": "Paper A", "year": 2023}]
    out = compare_corpus_with_ledger(rows, corpus)
    assert len(out["overlap"]) == 0
    assert len(out["not_represented"]) == 0
    assert len(out["metadata_mismatch_candidates"]) == 1


# --- P6-F5: nested XML text extraction -----------------------------------------

def test_nested_title_text_preserved():
    xml = ('<dblpperson name="X"><r><article key="n1">'
           "<title>Foo <i>Bar</i> Baz</title><year>2026</year>"
           "</article></r></dblpperson>")
    recs = parse_dblp_xml(xml, as_text=True)
    assert recs[0].title == "Foo Bar Baz"


def test_nested_sub_title_text_preserved():
    xml = ('<dblpperson name="X"><r><article key="n2">'
           "<title>CO<sub>2</sub> Emissions</title><year>2026</year>"
           "</article></r></dblpperson>")
    recs = parse_dblp_xml(xml, as_text=True)
    assert recs[0].title == "CO2 Emissions"


def test_nested_booktitle_text_preserved():
    xml = ('<dblpperson name="X"><r><inproceedings key="n3">'
           "<title>Paper</title><year>2026</year>"
           "<booktitle>HPC <i>Systems</i> 2026</booktitle>"
           "</inproceedings></r></dblpperson>")
    recs = parse_dblp_xml(xml, as_text=True)
    assert recs[0].venue == "HPC Systems 2026"


# =============================================================================
# Phase 6 Final Engine Contract tests (P6-F6..F10)
# =============================================================================

def _manifest_text(rows, fmt=MANIFEST_FORMAT):
    import json
    return json.dumps({"format": fmt, "records": rows},
                      ensure_ascii=False)


def _row(source_key="k1", title="Paper A", year=2023, **kw):
    row = {"source_key": source_key, "title": title, "year": year}
    row.update(kw)
    return row


# --- P6-F6: generic normalized JSON manifest ---------------------------------

def test_json_manifest_valid_pass():
    snap = parse_json_manifest(
        _manifest_text([_row(), _row("k2", "Paper B", 2024)]), as_text=True)
    assert snap.input_format == "json-manifest"
    assert snap.raw_entry_count == 2
    assert len(snap.records) == 2
    assert snap.records[0].source_key == "k1"
    assert snap.records[0].title == "Paper A"
    assert snap.records[0].year == 2023
    assert snap.warnings == []


def test_json_manifest_wrong_format_error():
    with pytest.raises(JSONManifestError, match="unsupported manifest format"):
        parse_json_manifest(_manifest_text([], fmt="something-else"),
                            as_text=True)


def test_json_manifest_records_not_list_error():
    with pytest.raises(JSONManifestError, match="'records' must be a list"):
        parse_json_manifest('{"format": "%s", "records": {}}' % MANIFEST_FORMAT,
                            as_text=True)


def test_json_manifest_missing_source_key_error():
    rows = [{"title": "Paper A", "year": 2023}]
    with pytest.raises(JSONManifestError, match="source_key"):
        parse_json_manifest(_manifest_text(rows), as_text=True)


def test_json_manifest_blank_title_error():
    rows = [{"source_key": "k1", "title": "   ", "year": 2023}]
    with pytest.raises(JSONManifestError, match="title"):
        parse_json_manifest(_manifest_text(rows), as_text=True)


def test_json_manifest_year_int_pass():
    snap = parse_json_manifest(_manifest_text([_row(year=2026)]), as_text=True)
    assert snap.records[0].year == 2026


def test_json_manifest_year_null_pass():
    snap = parse_json_manifest(_manifest_text([_row(year=None)]), as_text=True)
    assert snap.records[0].year is None


def test_json_manifest_year_string_error():
    with pytest.raises(JSONManifestError, match="'year' must be an int or null"):
        parse_json_manifest(_manifest_text([_row(year="2026")]), as_text=True)


def test_json_manifest_doi_normalization_same_path():
    """DOI normalization goes through the same normalize_doi path as DBLP."""
    snap = parse_json_manifest(
        _manifest_text([_row(doi="https://doi.org/10.1145/123.456")]),
        as_text=True)
    assert snap.records[0].doi == "10.1145/123.456"
    # A value that is not deterministically a DOI -> '' + INVALID_EXPLICIT_DOI.
    snap2 = parse_json_manifest(_manifest_text([_row(doi="not-a-doi")]),
                                as_text=True)
    assert snap2.records[0].doi == ""
    assert any(w.code == WarningCode.INVALID_EXPLICIT_DOI for w in snap2.warnings)


def test_json_manifest_normalized_title_dedupe_same_as_dblp():
    """Two manifest rows 'Paper A'/'paper a' (same year) dedupe like DBLP."""
    rows = [_row("k1", "Paper A", 2023), _row("k2", "paper a", 2023)]
    snap = parse_json_manifest(_manifest_text(rows), as_text=True)
    res = build_corpus(snap.records, from_year=2020, to_year=2026)
    assert res.source_record_count == 2
    assert res.normalized_unique_count == 1
    assert len(res.duplicate_groups) == 1


def test_json_manifest_window_filtering_same_as_dblp():
    rows = [_row("k1", "P1", 2020), _row("k2", "P2", 2022),
            _row("k3", "P3", 2026), _row("k4", "P4", 2024)]
    snap = parse_json_manifest(_manifest_text(rows), as_text=True)
    res = build_corpus(snap.records, from_year=2022, to_year=2026)
    assert res.window_record_count == 3
    assert sorted(r.title for r in res.records) == ["P2", "P3", "P4"]


def test_json_manifest_equivalent_dblp_fixture():
    """Same equivalent input via DBLP XML and via JSON manifest must yield an
    equivalent normalized corpus except input_format/input_scope (P6-F6)."""
    dblp_snap = parse_dblp_snapshot(SAMPLE_XML, as_text=True)
    corpus_dblp = build_corpus(
        dblp_snap.records, from_year=2020, to_year=2026,
        input_format="dblp-xml", input_scope="dblp-fixture",
        raw_entry_count=dblp_snap.raw_entry_count,
        parse_warnings=dblp_snap.warnings)
    manifest = records_to_manifest_text(dblp_snap.records)
    json_snap = parse_json_manifest(manifest, as_text=True)
    corpus_json = build_corpus(
        json_snap.records, from_year=2020, to_year=2026,
        input_format="json-manifest", input_scope="json-fixture",
        raw_entry_count=json_snap.raw_entry_count,
        parse_warnings=json_snap.warnings)

    assert corpus_dblp.input_format != corpus_json.input_format  # adapter diff ok
    assert corpus_dblp.normalized_unique_count == corpus_json.normalized_unique_count
    assert corpus_dblp.window_record_count == corpus_json.window_record_count
    assert corpus_dblp.records_by_year == corpus_json.records_by_year
    assert (corpus_dblp.records_by_source_type
            == corpus_json.records_by_source_type)
    assert corpus_dblp.records_with_doi == corpus_json.records_with_doi
    assert corpus_dblp.records_without_doi == corpus_json.records_without_doi
    assert len(corpus_dblp.duplicate_groups) == len(corpus_json.duplicate_groups)
    assert (len(corpus_dblp.metadata_conflict_groups)
            == len(corpus_json.metadata_conflict_groups))

    def _identity(corpus):
        return sorted((r.source_key, r.title, r.year, r.venue, r.pages,
                       r.source_record_type, r.doi, r.url)
                      for r in corpus.records)
    assert _identity(corpus_dblp) == _identity(corpus_json)


def test_json_manifest_invalid_json_graceful_error():
    with pytest.raises(JSONManifestError, match="invalid JSON manifest"):
        parse_json_manifest('{"format": "x", "records": [', as_text=True)


def test_json_manifest_invalid_row_not_object():
    with pytest.raises(JSONManifestError, match="row must be an object"):
        parse_json_manifest(_manifest_text(["nope"]), as_text=True)


def test_cli_json_same_input_twice_byte_identical(tmp_path):
    """Same JSON manifest twice -> byte-identical JSON artifacts."""
    from phdscout_publication.cli import main
    manifest = tmp_path / "m.json"
    manifest.write_text(
        _manifest_text([_row("k1", "Paper A", 2023), _row("k2", "B", 2024)]),
        encoding="utf-8")
    out1 = tmp_path / "o1.json"
    out2 = tmp_path / "o2.json"
    rc1 = main(["ingest-json", "--input", str(manifest),
                "--from-year", "2022", "--to-year", "2026",
                "--json-out", str(out1)])
    rc2 = main(["ingest-json", "--input", str(manifest),
                "--from-year", "2022", "--to-year", "2026",
                "--json-out", str(out2)])
    assert rc1 == 0 and rc2 == 0
    assert out1.read_text(encoding="utf-8") == out2.read_text(encoding="utf-8")


# --- P6-F7: repo compare final year semantics --------------------------------

def test_repo_compare_same_title_same_year_overlap_only(tmp_path):
    from phdscout_publication.repo_compare import (
        compare_corpus_with_ledger, load_publication_ledger_rows)
    advisor = "测试大学-张三"
    _write_evidence(tmp_path, advisor,
                    '  - title: "Paper A"\n    year: 2023\n    venue: "V1"\n'
                    '    publication_type: JOURNAL\n    pages: ""\n'
                    "    source_refs: []\n")
    rows = load_publication_ledger_rows(str(tmp_path), advisor)
    out = compare_corpus_with_ledger(rows, [{"title": "Paper A", "year": 2023}])
    assert len(out["overlap"]) == 1
    assert len(out["not_represented"]) == 0
    assert len(out["metadata_mismatch_candidates"]) == 0


def test_repo_compare_ledger_year_null_compatible_overlap(tmp_path):
    from phdscout_publication.repo_compare import (
        compare_corpus_with_ledger, load_publication_ledger_rows)
    advisor = "测试大学-张三"
    _write_evidence(tmp_path, advisor,
                    '  - title: "Paper A"\n    year:\n    venue: "V1"\n'
                    '    publication_type: JOURNAL\n    pages: ""\n'
                    "    source_refs: []\n")
    rows = load_publication_ledger_rows(str(tmp_path), advisor)
    out = compare_corpus_with_ledger(rows, [{"title": "Paper A", "year": 2023}])
    assert len(out["overlap"]) == 1
    assert len(out["metadata_mismatch_candidates"]) == 0


def test_repo_compare_different_title_same_year_not_represented(tmp_path):
    from phdscout_publication.repo_compare import (
        compare_corpus_with_ledger, load_publication_ledger_rows)
    advisor = "测试大学-张三"
    _write_evidence(tmp_path, advisor,
                    '  - title: "Paper A"\n    year: 2023\n    venue: "V1"\n'
                    '    publication_type: JOURNAL\n    pages: ""\n'
                    "    source_refs: []\n")
    rows = load_publication_ledger_rows(str(tmp_path), advisor)
    out = compare_corpus_with_ledger(rows, [{"title": "Paper B", "year": 2023}])
    assert len(out["overlap"]) == 0
    assert len(out["not_represented"]) == 1
    assert len(out["metadata_mismatch_candidates"]) == 0


def test_repo_compare_duplicate_ledger_title_exact_year_overlap(tmp_path):
    """Duplicate ledger title across years + exact corpus year -> exact-year
    overlap (no silent dict overwrite, no mismatch for the corpus record)."""
    from phdscout_publication.repo_compare import (
        compare_corpus_with_ledger, load_publication_ledger_rows)
    advisor = "测试大学-张三"
    _write_evidence(tmp_path, advisor,
                    '  - title: "Paper A"\n    year: 2020\n    venue: "V1"\n'
                    '    publication_type: JOURNAL\n    pages: ""\n'
                    "    source_refs: []\n"
                    '  - title: "Paper A"\n    year: 2023\n    venue: "V2"\n'
                    '    publication_type: JOURNAL\n    pages: ""\n'
                    "    source_refs: []\n")
    rows = load_publication_ledger_rows(str(tmp_path), advisor)
    out = compare_corpus_with_ledger(rows, [{"title": "Paper A", "year": 2023}])
    assert len(out["overlap"]) == 1
    assert out["overlap"][0]["ledger_year"] == 2023
    assert len(out["metadata_mismatch_candidates"]) == 0
    assert len(out["not_represented"]) == 0


def test_repo_compare_duplicate_ledger_title_no_compatible_year_mismatch(tmp_path):
    """Duplicate ledger title, no compatible year -> mismatch only."""
    from phdscout_publication.repo_compare import (
        compare_corpus_with_ledger, load_publication_ledger_rows)
    advisor = "测试大学-张三"
    _write_evidence(tmp_path, advisor,
                    '  - title: "Paper A"\n    year: 2020\n    venue: "V1"\n'
                    '    publication_type: JOURNAL\n    pages: ""\n'
                    "    source_refs: []\n"
                    '  - title: "Paper A"\n    year: 2021\n    venue: "V2"\n'
                    '    publication_type: JOURNAL\n    pages: ""\n'
                    "    source_refs: []\n")
    rows = load_publication_ledger_rows(str(tmp_path), advisor)
    out = compare_corpus_with_ledger(rows, [{"title": "Paper A", "year": 2023}])
    assert len(out["overlap"]) == 0
    assert len(out["metadata_mismatch_candidates"]) == 2


def test_repo_compare_fast_svd_not_overlap_after_contract(tmp_path):
    """Fast SVD (no trailing period) vs longer title still NOT overlap."""
    from phdscout_publication.repo_compare import (
        compare_corpus_with_ledger, load_publication_ledger_rows)
    advisor = "测试大学-张三"
    _write_evidence(tmp_path, advisor,
                    '  - title: "Fast SVD"\n    year: 2024\n    venue: "V"\n'
                    '    publication_type: MAIN_FULL\n    pages: ""\n'
                    "    source_refs: []\n")
    rows = load_publication_ledger_rows(str(tmp_path), advisor)
    corpus = [{"title": "Fast SVD on GPU Architectures", "year": 2024}]
    out = compare_corpus_with_ledger(rows, corpus)
    assert len(out["overlap"]) == 0
    assert len(out["not_represented"]) == 1


# --- P6-F8: parse warning auditability ---------------------------------------

def test_parse_missing_title_warning_and_raw_count():
    xml = ('<dblpperson name="X"><r><article key="m1"><year>2020</year>'
           "</article></r></dblpperson>")
    snap = parse_dblp_snapshot(xml, as_text=True)
    assert snap.records == []
    assert snap.raw_entry_count == 1
    assert len(snap.warnings) == 1
    w = snap.warnings[0]
    assert w.code == WarningCode.MISSING_TITLE
    assert w.source_key == "article:m1"
    assert w.message


def test_parse_invalid_year_warning():
    xml = ('<dblpperson name="X"><r><article key="y1">'
           "<title>Paper</title><year>twenty-six</year>"
           "</article></r></dblpperson>")
    snap = parse_dblp_snapshot(xml, as_text=True)
    assert snap.records[0].year is None
    assert any(w.code == WarningCode.INVALID_YEAR for w in snap.warnings)


def test_parse_typed_doi_warnings_exposed():
    xml = ('<dblpperson name="X"><r><article key="d1">'
           "<title>Paper</title><year>2026</year>"
           "<ee>https://doi.org/10.1145/111.222</ee>"
           "<ee>https://doi.org/10.1145/333.444</ee>"
           "</article></r></dblpperson>")
    snap = parse_dblp_snapshot(xml, as_text=True)
    assert snap.records[0].doi == ""
    assert any(w.code == WarningCode.MULTIPLE_DISTINCT_DOI
               for w in snap.warnings)
    # explicit non-DOI <doi> -> typed INVALID_EXPLICIT_DOI
    xml2 = ('<dblpperson name="X"><r><article key="d2">'
            "<title>Paper</title><year>2026</year>"
            "<doi>not-a-doi</doi></article></r></dblpperson>")
    snap2 = parse_dblp_snapshot(xml2, as_text=True)
    assert any(w.code == WarningCode.INVALID_EXPLICIT_DOI for w in snap2.warnings)


def test_cli_parse_warnings_visible_stdout_and_json(tmp_path, capsys):
    from phdscout_publication.cli import main
    xml_file = tmp_path / "warn.xml"
    xml_file.write_text(
        '<dblpperson name="X"><r>'
        '<article key="a1"><title>Ok Paper</title><year>2023</year></article>'
        '<article key="a2"><year>2020</year></article>'
        "</r></dblpperson>", encoding="utf-8")
    out_json = tmp_path / "warn.json"
    rc = main(["ingest-dblp", "--input", str(xml_file),
               "--from-year", "2020", "--to-year", "2026",
               "--json-out", str(out_json)])
    assert rc == 0
    captured = capsys.readouterr().out
    assert "parse warnings: 1" in captured
    assert "MISSING_TITLE" in captured
    assert "article:a2" in captured
    data = json.loads(out_json.read_text(encoding="utf-8"))
    assert data["source_record_count"] == 2
    assert data["normalized_unique_count"] == 1
    assert data["parse_warnings"][0]["code"] == WarningCode.MISSING_TITLE


# --- P6-F9: terminal period bibliographic normalization ----------------------

def test_trailing_period_single_stripped():
    assert normalize_title("Paper.") == normalize_title("Paper") == "paper"


def test_ellipsis_not_collapsed():
    assert normalize_title("Paper...") != normalize_title("Paper")


def test_question_mark_kept():
    assert normalize_title("Question?") != normalize_title("Question")


def test_period_variant_short_vs_long_title_not_same():
    assert (normalize_title("Fast SVD.")
            != normalize_title("Fast SVD on GPU Architectures"))


def test_trailing_period_single_path_dedupe_and_compare(tmp_path):
    """Terminal-period normalization must feed dedupe AND repo compare through
    one shared normalization path."""
    recs = [_rec("Paper.", 2023), _rec("Paper", 2023)]
    unique, dups, conflicts = dedupe_records(recs)
    assert len(unique) == 1
    assert len(dups) == 1
    from phdscout_publication.repo_compare import (
        compare_corpus_with_ledger, load_publication_ledger_rows)
    advisor = "测试大学-张三"
    _write_evidence(tmp_path, advisor,
                    '  - title: "Paper."\n    year: 2023\n    venue: "V1"\n'
                    '    publication_type: JOURNAL\n    pages: ""\n'
                    "    source_refs: []\n")
    rows = load_publication_ledger_rows(str(tmp_path), advisor)
    out = compare_corpus_with_ledger(rows, [{"title": "Paper", "year": 2023}])
    assert len(out["overlap"]) == 1


def test_dblp_person_element_not_a_raw_publication_entry():
    """DBLP author-profile <person> (author homepage, no title) is NOT a
    publication entry: it must not inflate raw_entry_count nor emit a spurious
    MISSING_TITLE warning (P6-F8 / P6-F10)."""
    xml = ('<dblpperson name="X" pid="1/2345" n="2">'
           '<person key="homepages/1/2345" mdate="2018-03-07">'
           "<author pid=\"1/2345\">X</author></person>"
           '<r><article key="a1"><title>Paper A</title><year>2023</year>'
           "<journal>J1</journal></article></r>"
           '<r><inproceedings key="b1"><title>Paper B</title>'
           "<year>2024</year><booktitle>HPDC</booktitle></inproceedings></r>"
           "</dblpperson>")
    snap = parse_dblp_snapshot(xml, as_text=True)
    assert snap.raw_entry_count == 2  # only the two publications
    assert len(snap.records) == 2
    assert all(w.code != WarningCode.MISSING_TITLE for w in snap.warnings)
    res = build_corpus(snap.records, from_year=2020, to_year=2026,
                       raw_entry_count=snap.raw_entry_count)
    assert res.source_record_count == 2
    assert res.normalized_unique_count == 2


# --- P6-F10: raw source count semantics --------------------------------------

def test_dblp_repeated_entry_duplicate_counts():
    xml = ('<dblpperson name="X"><r>'
           '<article key="r1"><title>Paper A</title><year>2023</year>'
           "<journal>J1</journal></article>"
           '<article key="r1"><title>Paper A</title><year>2023</year>'
           "<journal>J1</journal></article>"
           "</r></dblpperson>")
    snap = parse_dblp_snapshot(xml, as_text=True)
    assert snap.raw_entry_count == 2
    assert len(snap.records) == 2  # parser no longer silently drops source keys
    res = build_corpus(snap.records, from_year=2020, to_year=2026,
                       raw_entry_count=snap.raw_entry_count)
    assert res.source_record_count == 2
    assert res.normalized_unique_count == 1
    assert len(res.duplicate_groups) == 1


def test_dblp_repeated_entry_conflict_counts():
    xml = ('<dblpperson name="X"><r>'
           '<article key="r1"><title>Paper A</title><year>2023</year>'
           "<journal>J1</journal></article>"
           '<article key="r1"><title>Paper A</title><year>2023</year>'
           "<journal>J2</journal></article>"
           "</r></dblpperson>")
    snap = parse_dblp_snapshot(xml, as_text=True)
    res = build_corpus(snap.records, from_year=2020, to_year=2026,
                       raw_entry_count=snap.raw_entry_count)
    assert res.source_record_count == 2
    assert res.normalized_unique_count == 2
    assert len(res.duplicate_groups) == 0
    assert len(res.metadata_conflict_groups) == 1


def test_source_record_count_ge_normalized_unique():
    """Invariant: source_record_count >= normalized_unique_count even with
    missing-title raw entries."""
    xml = ('<dblpperson name="X"><r>'
           '<article key="a1"><title>Paper A</title><year>2023</year></article>'
           '<article key="a2"><title>Paper A</title><year>2023</year></article>'
           '<article key="a3"><year>2020</year></article>'
           "</r></dblpperson>")
    snap = parse_dblp_snapshot(xml, as_text=True)
    res = build_corpus(snap.records, from_year=2020, to_year=2026,
                       raw_entry_count=snap.raw_entry_count)
    assert snap.raw_entry_count == 3
    assert res.source_record_count == 3
    assert res.normalized_unique_count == 1
    assert res.source_record_count >= res.normalized_unique_count

