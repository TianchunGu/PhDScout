from __future__ import annotations

from phdscout_discovery.provider import merge_works, normalize_work


def raw_work(work_id="https://openalex.org/W1", year=2025, title=" GPU  Work "):
    return {"id": work_id, "title": title, "publication_year": year,
            "doi": "", "type": "article", "authorships": []}


def test_same_work_dedup_and_query_union():
    a, _ = normalize_work(raw_work(), "gpu")
    b, _ = normalize_work(raw_work(title="GPU Work"), "hpc")
    merged = merge_works([b, a])
    assert len(merged) == 1
    assert merged[0]["matched_query_ids"] == ["gpu", "hpc"]


def test_missing_work_id_warned_and_skipped():
    work, warnings = normalize_work(raw_work(""), "gpu")
    assert work is None
    assert warnings[0]["code"] == "MISSING_WORK_ID"


def test_invalid_year_stable_and_warned():
    work, warnings = normalize_work(raw_work(year="2025"), "gpu")
    assert work["publication_year"] is None
    assert [w["code"] for w in warnings] == ["INVALID_YEAR"]


def test_title_normalization_deterministic():
    work, _ = normalize_work(raw_work(title="  Méta\t Work  "), "gpu")
    assert work["title"] == "Méta Work"


def test_malformed_authorship_warned():
    raw = raw_work()
    raw["authorships"] = ["bad", {"author": {"id": None}, "institutions": []}]
    _, warnings = normalize_work(raw, "gpu")
    assert {w["code"] for w in warnings} == {"MALFORMED_AUTHORSHIP", "MISSING_AUTHOR_ID"}
