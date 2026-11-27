"""AMP OPTION_B — runtime ordered authors regression tests.

Scope: ordered source-declared author names survive the runtime pipeline
(DBLP XML -> Record.extra["authors"] -> normalized JSON manifest -> Record /
CLI runtime artifact). Authors are NON-CANONICAL source metadata: never
sorted, deduped, identity-normalized, used as a dedupe key, or interpreted
as co-first / corresponding / student-role truth.
"""

from __future__ import annotations

import json

import pytest

from phdscout_publication.cli import main as cli_main
from phdscout_publication.corpus import build_corpus
from phdscout_publication.dblp import parse_dblp_snapshot
from phdscout_publication.dedupe import dedupe_records
from phdscout_publication.json_manifest import (
    JSONManifestError, parse_json_manifest, records_to_manifest_text)
from phdscout_publication.model import Record
from phdscout_publication.repo_compare import compare_corpus_with_ledger
from .test_publication_engine import SAMPLE_XML

AUTHORS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<dblpperson name="Some Advisor">
  <r>
    <inproceedings key="conf/x/A26">
      <author>  Student A </author>
      <author>Advisor B</author>
      <author>Collaborator C</author>
      <title>Ordered Authors Paper</title>
      <year>2026</year>
      <booktitle>Conference X</booktitle>
    </inproceedings>
    <article key="journals/x/NoAuth25">
      <title>No Author Metadata Paper</title>
      <year>2025</year>
      <journal>Journal X</journal>
    </article>
  </r>
</dblpperson>
"""


def _authors_texts(snapshot):
    return [r.extra.get("authors") for r in snapshot.records]


# ---------------------------------------------------------------------------
# DBLP parser: ordered extraction (closes AMP G1)
# ---------------------------------------------------------------------------

def test_dblp_existing_fixture_authors_retained():
    """AMP G1 regression: the pre-existing fixture already carries ordered
    <author> elements; the parser must now retain them in source order."""
    snapshot = parse_dblp_snapshot(SAMPLE_XML, as_text=True)
    assert _authors_texts(snapshot) == [
        ["Fujun He"], ["Fujun He"], ["Fujun He"]]


def test_dblp_ordered_extraction_preserves_source_order():
    snapshot = parse_dblp_snapshot(AUTHORS_XML, as_text=True)
    rec = next(r for r in snapshot.records if r.title == "Ordered Authors Paper")
    assert rec.extra["authors"] == [
        "Student A", "Advisor B", "Collaborator C"]


def test_dblp_authors_not_sorted_or_deduped():
    xml = ('<dblpperson name="X"><r><article key="k1">'
           "<title>Zeta Paper</title><year>2024</year>"
           "<author>Zed Z</author><author>Alpha A</author>"
           "<author>Zed Z</author><author>Mid M</author>"
           "</article></r></dblpperson>")
    recs = parse_dblp_snapshot(xml, as_text=True).records
    assert recs[0].extra["authors"] == ["Zed Z", "Alpha A", "Zed Z", "Mid M"]


def test_dblp_no_author_record_yields_empty_list():
    snapshot = parse_dblp_snapshot(AUTHORS_XML, as_text=True)
    rec = next(r for r in snapshot.records
               if r.title == "No Author Metadata Paper")
    assert rec.extra["authors"] == []


def test_dblp_authors_strip_whitespace_only():
    snapshot = parse_dblp_snapshot(AUTHORS_XML, as_text=True)
    rec = next(r for r in snapshot.records if r.title == "Ordered Authors Paper")
    assert rec.extra["authors"][0] == "Student A"


def test_dblp_existing_parse_semantics_unchanged():
    """title/year/venue/doi/url extraction is untouched by the authors field."""
    snapshot = parse_dblp_snapshot(AUTHORS_XML, as_text=True)
    by_title = {r.title: r for r in snapshot.records}
    ordered = by_title["Ordered Authors Paper"]
    assert ordered.year == 2026
    assert ordered.venue == "Conference X"
    assert ordered.source_record_type == "inproceedings"
    no_author = by_title["No Author Metadata Paper"]
    assert no_author.year == 2025
    assert no_author.venue == "Journal X"
    assert no_author.doi == ""


def test_dblp_author_pid_attribute_not_captured():
    """DBLP <author pid="..."> attributes are NOT part of the runtime output
    (no identity system in OPTION_B; display names only)."""
    xml = ('<dblpperson name="X"><r><article key="k2">'
           "<title>Pid Paper</title><year>2024</year>"
           '<author pid="12/3456">Pid Person</author>'
           "</article></r></dblpperson>")
    recs = parse_dblp_snapshot(xml, as_text=True).records
    assert recs[0].extra["authors"] == ["Pid Person"]


# ---------------------------------------------------------------------------
# JSON manifest: strict authors transport
# ---------------------------------------------------------------------------

def _manifest(records):
    return {"format": "phdscout-publication-normalized-v1", "records": records}


def test_json_authors_present_ordered(tmp_path):
    p = tmp_path / "m.json"
    p.write_text(json.dumps(_manifest([
        {"source_key": "a1", "title": "T1",
         "authors": ["Author A", "Author B", "Author C"]},
    ])), encoding="utf-8")
    recs = parse_json_manifest(str(p)).records
    assert recs[0].extra["authors"] == ["Author A", "Author B", "Author C"]


def test_json_authors_missing_yields_empty():
    p_text = json.dumps(_manifest([{"source_key": "a2", "title": "T2"}]))
    recs = parse_json_manifest(p_text, as_text=True).records
    assert recs[0].extra["authors"] == []


def test_json_authors_null_yields_empty():
    p_text = json.dumps(_manifest([
        {"source_key": "a3", "title": "T3", "authors": None}]))
    recs = parse_json_manifest(p_text, as_text=True).records
    assert recs[0].extra["authors"] == []


def test_json_authors_invalid_type_is_hard_error():
    p_text = json.dumps(_manifest([
        {"source_key": "a4", "title": "T4", "authors": "A"}]))
    with pytest.raises(JSONManifestError):
        parse_json_manifest(p_text, as_text=True)


def test_json_authors_invalid_member_type_is_hard_error():
    p_text = json.dumps(_manifest([
        {"source_key": "a5", "title": "T5", "authors": ["A", 123]}]))
    with pytest.raises(JSONManifestError):
        parse_json_manifest(p_text, as_text=True)


def test_json_authors_blank_member_is_hard_error():
    p_text = json.dumps(_manifest([
        {"source_key": "a6", "title": "T6", "authors": ["A", "   "]}]))
    with pytest.raises(JSONManifestError):
        parse_json_manifest(p_text, as_text=True)


def test_json_authors_no_longer_reported_as_unrecognized(tmp_path):
    p = tmp_path / "m.json"
    p.write_text(json.dumps(_manifest([
        {"source_key": "a7", "title": "T7", "authors": ["A"]}]),),
        encoding="utf-8")
    recs = parse_json_manifest(str(p)).records
    assert "authors" not in recs[0].extra.get("unrecognized_fields", [])


# ---------------------------------------------------------------------------
# Round-trip: DBLP -> Record -> manifest -> Record (value-identical authors)
# ---------------------------------------------------------------------------

def test_roundtrip_dblp_record_manifest_record_preserves_authors():
    snapshot = parse_dblp_snapshot(AUTHORS_XML, as_text=True)
    first_pass = [r.extra.get("authors", []) for r in snapshot.records]
    manifest_text = records_to_manifest_text(snapshot.records)
    reparsed = parse_json_manifest(manifest_text, as_text=True).records
    second_pass = [r.extra.get("authors", []) for r in reparsed]
    assert second_pass == first_pass
    assert first_pass == [
        ["Student A", "Advisor B", "Collaborator C"],
        [],
    ]


def test_roundtrip_empty_authors_omitted_but_value_identical():
    recs = [Record(source_key="x1", title="No Authors", year=2024)]
    manifest_text = records_to_manifest_text(recs)
    assert '"authors"' not in manifest_text  # omitted when empty
    reparsed = parse_json_manifest(manifest_text, as_text=True).records
    assert reparsed[0].extra["authors"] == []


# ---------------------------------------------------------------------------
# CLI runtime artifact
# ---------------------------------------------------------------------------

def test_cli_json_out_records_authors(tmp_path):
    src = tmp_path / "dblp.xml"
    src.write_text(AUTHORS_XML, encoding="utf-8")
    out = tmp_path / "corpus.json"
    rc = cli_main(["ingest-dblp", "--input", str(src),
                   "--json-out", str(out)])
    assert rc == 0
    artifact = json.loads(out.read_text(encoding="utf-8"))
    records = {r["title"]: r for r in artifact["records"]}
    assert records["Ordered Authors Paper"]["authors"] == [
        "Student A", "Advisor B", "Collaborator C"]
    assert records["No Author Metadata Paper"]["authors"] == []


def test_cli_json_out_authors_always_present(tmp_path):
    """Empty author metadata is [] in the artifact (no missing-vs-empty
    ambiguity for consumers)."""
    src = tmp_path / "dblp.xml"
    src.write_text(
        '<dblpperson name="X"><r><article key="k3">'
        "<title>Lonely Paper</title><year>2023</year>"
        "</article></r></dblpperson>", encoding="utf-8")
    out = tmp_path / "corpus.json"
    assert cli_main(["ingest-dblp", "--input", str(src),
                     "--json-out", str(out)]) == 0
    artifact = json.loads(out.read_text(encoding="utf-8"))
    assert artifact["records"][0]["authors"] == []


def test_cli_ingest_json_manifest_with_authors(tmp_path):
    src = tmp_path / "m.json"
    src.write_text(json.dumps(_manifest([
        {"source_key": "j1", "title": "JSON Paper", "year": 2025,
         "authors": ["B", "A"]}]),), encoding="utf-8")
    out = tmp_path / "corpus.json"
    assert cli_main(["ingest-json", "--input", str(src),
                     "--json-out", str(out)]) == 0
    artifact = json.loads(out.read_text(encoding="utf-8"))
    assert artifact["records"][0]["authors"] == ["B", "A"]


# ---------------------------------------------------------------------------
# Non-interference: dedupe / corpus counts / repo compare
# ---------------------------------------------------------------------------

def _dup_base_records():
    return [
        Record(source_key="d1", title="Dup Paper", year=2024, venue="V"),
        Record(source_key="d2", title="Dup Paper", year=2024, venue="V"),
    ]


def test_dedupe_counts_unchanged_by_author_metadata():
    base = _dup_base_records()
    with_authors = [
        Record(source_key="d1", title="Dup Paper", year=2024, venue="V",
               extra={"authors": ["Student A", "Advisor B"]}),
        Record(source_key="d2", title="Dup Paper", year=2024, venue="V",
               extra={"authors": ["Someone Else"]}),
    ]
    u0, d0, c0 = dedupe_records(base)
    u1, d1, c1 = dedupe_records(with_authors)
    assert (len(u0), len(d0), len(c0)) == (len(u1), len(d1), len(c1))


def test_dedupe_exact_duplicate_different_authors_keeps_first():
    """OPTION_B contract: author metadata is never a dedupe key nor a conflict
    field; exact duplicates keep the FIRST record (with its author metadata)
    deterministically. AUTHOR_CONFLICT_RECONCILIATION = OUT_OF_SCOPE."""
    recs = _dup_base_records()
    recs[0].extra = {"authors": ["Student A"]}
    recs[1].extra = {"authors": ["Different Person"]}
    unique, dups, conflicts = dedupe_records(recs)
    assert len(unique) == 1 and len(dups) == 1 and conflicts == []
    assert unique[0].extra["authors"] == ["Student A"]


def test_corpus_statistics_unchanged_by_authors():
    snapshot = parse_dblp_snapshot(AUTHORS_XML, as_text=True)
    stripped = [
        Record(source_key=r.source_key, title=r.title, year=r.year,
               venue=r.venue, pages=r.pages,
               source_record_type=r.source_record_type, doi=r.doi, url=r.url)
        for r in snapshot.records
    ]
    r_with = build_corpus(snapshot.records)
    r_without = build_corpus(stripped)
    assert r_with.source_record_count == r_without.source_record_count
    assert r_with.normalized_unique_count == r_without.normalized_unique_count
    assert r_with.window_record_count == r_without.window_record_count
    assert r_with.records_by_year == r_without.records_by_year
    assert r_with.records_by_source_type == r_without.records_by_source_type
    assert r_with.records_with_doi == r_without.records_with_doi
    assert r_with.records_without_doi == r_without.records_without_doi


def test_repo_compare_output_identical_with_and_without_authors():
    ledger_rows = [
        {"title": "Ordered Authors Paper", "year": 2026, "venue": "Conference X",
         "publication_type": "MAIN_FULL"},
        {"title": "No Author Metadata Paper", "year": 2025, "venue": "Journal X",
         "publication_type": "JOURNAL"},
    ]
    with_authors = [
        {"title": "Ordered Authors Paper", "year": 2026,
         "authors": ["Student A", "Advisor B", "Collaborator C"]},
        {"title": "No Author Metadata Paper", "year": 2025, "authors": []},
    ]
    without_authors = [
        {"title": "Ordered Authors Paper", "year": 2026},
        {"title": "No Author Metadata Paper", "year": 2025},
    ]
    out_a = compare_corpus_with_ledger(ledger_rows, with_authors)
    out_b = compare_corpus_with_ledger(ledger_rows, without_authors)
    assert out_a == out_b
    assert len(out_a["overlap"]) == 2
    assert out_a["not_represented"] == []
    assert out_a["metadata_mismatch_candidates"] == []
