from __future__ import annotations

import copy
import json
from pathlib import Path

from phdscout_discovery.leads import build_lead_manifest, canonical_json

FIXTURE = Path(__file__).parent / "fixtures" / "snapshot.json"


def snapshot():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_author_aggregation_and_target_filter(tmp_path):
    result = build_lead_manifest(snapshot(), tmp_path)
    leads = {lead["author_id"]: lead for lead in result["leads"]}
    assert set(leads) == {"https://openalex.org/A1", "https://openalex.org/A3",
                          "https://openalex.org/A4"}
    assert leads["https://openalex.org/A1"]["matched_work_count"] == 2
    assert "https://openalex.org/A2" not in leads
    assert result["counts"]["skipped_missing_author_id"] == 1


def test_same_name_different_ids_preserved_and_warned(tmp_path):
    result = build_lead_manifest(snapshot(), tmp_path)
    wei = [row for row in result["leads"] if row["display_name"] == "Wei Zhang"]
    assert len(wei) == 2
    assert result["counts"]["duplicate_display_name_groups"] == 1
    assert any(w["code"] == "DUPLICATE_DISPLAY_NAME_MULTIPLE_AUTHOR_IDS"
               for w in result["warnings"])


def test_multiple_target_institutions_retained(tmp_path):
    result = build_lead_manifest(snapshot(), tmp_path)
    a3 = next(row for row in result["leads"] if row["author_id"].endswith("A3"))
    assert len(a3["institution_signals"]) == 2
    assert {s["signal_type"] for s in a3["institution_signals"]} == {
        "MATCHED_WORK_AFFILIATION_SIGNAL"}


def test_input_order_shuffle_is_byte_identical(tmp_path):
    one = snapshot()
    two = copy.deepcopy(one)
    two["works"].reverse()
    for work in two["works"]:
        work["authorships"].reverse()
    assert canonical_json(build_lead_manifest(one, tmp_path)) == \
        canonical_json(build_lead_manifest(two, tmp_path))


def test_no_forbidden_advisor_fields(tmp_path):
    rendered = canonical_json(build_lead_manifest(snapshot(), tmp_path))
    for key in ("score_total", "research_fit_score", "advisor_probability",
                "doctoral_supervisor", "current_faculty", "recommended"):
        assert f'"{key}"' not in rendered
