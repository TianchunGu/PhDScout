"""DM-4 deterministic screening priority regressions."""

from __future__ import annotations

import datetime as dt
import json
from copy import deepcopy

import pytest
import yaml

from phdscout_validate.screening_priority import (
    BUCKETS,
    build_plan,
    classify_lead,
    parse_policy,
)
from tests.conftest import build_repo, write_file


def _policy(**overrides):
    data = {
        "format": "phdscout-dm4-screening-policy-v1",
        "scope_unit": "浙江大学",
        "profile_version": 2,
        "batch_size": 10,
        "recent_year_cutoff": 2024,
        "direct_query_ids": ["gpu", "hpc", "heterogeneous", "parallel", "performance"],
        "adjacent_query_ids": ["distributed", "ai-systems"],
    }
    data.update(overrides)
    return data


def _lead(author_id="https://openalex.org/A100", **overrides):
    row = {
        "provider": "OpenAlex", "author_id": author_id, "display_name": "Lead",
        "matched_query_ids": ["gpu"], "matched_query_count": 1,
        "matched_work_count": 2, "matched_work_ids": ["W1", "W2"],
        "latest_matched_year": 2025, "repo_name_matches": [],
    }
    row.update(overrides)
    return row


def _frontmatter(data):
    return "---\n" + yaml.safe_dump(data, allow_unicode=True, sort_keys=False) + "---\n"


def _repo(tmp_path, events=()):
    repo = build_repo(tmp_path)
    write_file(repo, "01-Profile/博士申请画像.md", _frontmatter({
        "type": "profile", "profile_version": 2,
    }))
    write_file(repo, "02-Schools/区域扫描/浙江省高校初筛.md", _frontmatter({
        "type": "regional-scan", "lead_screening_contract_version": 1,
        "lead_screening_ledger": list(events),
    }))
    return repo


def _files(tmp_path, leads, policy=None):
    lead_path = tmp_path / "leads.json"
    policy_path = tmp_path / "policy.yml"
    lead_path.write_text(json.dumps({
        "format": "phdscout-openalex-leads-v1", "provider": "OpenAlex",
        "source_snapshot_sha256": "a" * 64, "leads": leads,
    }), encoding="utf-8")
    policy_path.write_text(yaml.safe_dump(policy or _policy(), allow_unicode=True,
                                          sort_keys=False), encoding="utf-8")
    return lead_path, policy_path


@pytest.mark.parametrize("change", [
    {"format": "wrong"}, {"scope_unit": ""}, {"profile_version": True},
    {"batch_size": 0}, {"batch_size": 26}, {"recent_year_cutoff": "2024"},
    {"direct_query_ids": []}, {"direct_query_ids": ["gpu", "gpu"]},
    {"adjacent_query_ids": ["gpu"]},
])
def test_policy_invalid_cases_fail_closed(change):
    with pytest.raises(ValueError):
        parse_policy(_policy(**change))


def test_policy_rejects_missing_and_extra_fields():
    missing = _policy()
    missing.pop("scope_unit")
    with pytest.raises(ValueError):
        parse_policy(missing)
    with pytest.raises(ValueError):
        parse_policy({**_policy(), "new_rule": 1})


@pytest.mark.parametrize(("lead", "bucket"), [
    (_lead(repo_name_matches=["[[同名导师]]"], matched_query_ids=[]), BUCKETS[0]),
    (_lead(matched_query_ids=["gpu", "hpc"]), BUCKETS[1]),
    (_lead(matched_query_ids=["gpu"]), BUCKETS[2]),
    (_lead(matched_query_ids=["gpu"], latest_matched_year=2023), BUCKETS[3]),
    (_lead(matched_query_ids=["distributed"]), BUCKETS[4]),
    (_lead(matched_query_ids=["distributed"], latest_matched_year=2023), BUCKETS[5]),
    (_lead(matched_query_ids=["unknown"]), BUCKETS[6]),
])
def test_all_buckets(lead, bucket):
    assert classify_lead(lead, parse_policy(_policy())).get("bucket") == bucket


def test_b0_has_precedence_over_direct_bucket():
    row = classify_lead(_lead(repo_name_matches=["[[Lead]]"],
                              matched_query_ids=["gpu", "hpc"]),
                        parse_policy(_policy()))
    assert row["bucket"] == BUCKETS[0]
    assert row["reason_codes"][0] == "REPO_NAME_HINT_PRESENT"


def test_unknown_query_warned_not_counted_and_unknown_only_b6(tmp_path):
    repo = _repo(tmp_path)
    leads, policy = _files(tmp_path, [_lead(matched_query_ids=["mystery"])])
    plan = build_plan(repo, str(leads), str(policy), dt.date(2026, 9, 4), "batch")
    assert plan["selected"][0]["bucket"] == BUCKETS[6]
    assert plan["selected"][0]["direct_query_count"] == 0
    assert plan["warnings"] == [{
        "code": "UNKNOWN_QUERY_ID_IGNORED",
        "author_id": "https://openalex.org/A100", "query_id": "mystery",
    }]


def test_exact_order_is_deterministic_under_shuffled_input(tmp_path):
    repo = _repo(tmp_path)
    leads = [
        _lead("https://openalex.org/A500", matched_query_ids=["gpu", "hpc"],
              latest_matched_year=2024, matched_work_count=9),
        _lead("https://openalex.org/A200", matched_query_ids=["gpu", "hpc"],
              latest_matched_year=2025, matched_work_count=1),
        _lead("https://openalex.org/A300", matched_query_ids=["gpu", "hpc"],
              latest_matched_year=2025, matched_work_count=3),
        _lead("https://openalex.org/A100", matched_query_ids=["gpu", "hpc"],
              latest_matched_year=2025, matched_work_count=3),
    ]
    leads.append(_lead("https://openalex.org/A400",
                       matched_query_ids=["gpu", "hpc", "parallel"],
                       latest_matched_year=2025, matched_work_count=0))
    p1, policy = _files(tmp_path, leads, _policy(batch_size=5))
    one = build_plan(repo, str(p1), str(policy), dt.date(2026, 9, 4), "batch")
    p2 = tmp_path / "leads-shuffled.json"
    p2.write_text(json.dumps({
        "format": "phdscout-openalex-leads-v1", "provider": "OpenAlex",
        "source_snapshot_sha256": "a" * 64, "leads": list(reversed(leads)),
    }), encoding="utf-8")
    two = build_plan(repo, str(p2), str(policy), dt.date(2026, 9, 4), "batch")
    assert [row["author_id"] for row in one["selected"]] == [
        "https://openalex.org/A400", "https://openalex.org/A100",
        "https://openalex.org/A300",
        "https://openalex.org/A200", "https://openalex.org/A500",
    ]
    assert [row["author_id"] for row in one["selected"]] == [
        row["author_id"] for row in two["selected"]
    ]


def test_blank_year_and_work_count_sort_after_valid(tmp_path):
    repo = _repo(tmp_path)
    leads, policy = _files(tmp_path, [
        _lead("https://openalex.org/A100", latest_matched_year=None,
              matched_work_count=None),
        _lead("https://openalex.org/A200", latest_matched_year=2023,
              matched_work_count=1),
    ], _policy(batch_size=2))
    plan = build_plan(repo, str(leads), str(policy), dt.date(2026, 9, 4), "batch")
    assert [row["author_id"] for row in plan["selected"]] == [
        "https://openalex.org/A200", "https://openalex.org/A100",
    ]


def test_active_same_scope_excluded_due_is_separate_and_other_scope_independent(tmp_path):
    event = {
        "event_id": "old", "screening_batch_id": "dm3", "provider": "OpenAlex",
        "provider_author_id": "https://openalex.org/A100", "scope_unit": "浙江大学",
        "screened_at": "2026-08-01", "recheck_after": "2026-09-01",
    }
    other_scope = {**event, "event_id": "other", "provider_author_id": "https://openalex.org/A200",
                   "scope_unit": "南京大学", "recheck_after": ""}
    repo = _repo(tmp_path, [event, other_scope])
    leads, policy = _files(tmp_path, [_lead("https://openalex.org/A100"),
                                            _lead("https://openalex.org/A200")])
    plan = build_plan(repo, str(leads), str(policy), dt.date(2026, 9, 4), "batch")
    assert plan["counts"]["active_already_screened"] == 0
    assert plan["counts"]["due_rechecks"] == 1
    assert sum(plan["screening_state_counts"].values()) == 2
    assert plan["counts"]["selected"] == 1
    assert plan["selected"][0]["author_id"] == "https://openalex.org/A200"


def test_superseded_event_does_not_mark_lead_screened(tmp_path):
    old = {"event_id": "old", "screening_batch_id": "dm3", "provider": "OpenAlex",
           "provider_author_id": "https://openalex.org/A100", "scope_unit": "浙江大学",
           "screened_at": "2026-08-01", "recheck_after": ""}
    successor = {**old, "event_id": "new", "provider_author_id": "https://openalex.org/A999",
                 "supersedes_event_id": "old"}
    repo = _repo(tmp_path, [old, successor])
    leads, policy = _files(tmp_path, [_lead("https://openalex.org/A100")])
    plan = build_plan(repo, str(leads), str(policy), dt.date(2026, 9, 4), "batch")
    assert plan["counts"]["active_already_screened"] == 0
    assert plan["counts"]["selected"] == 1


def test_display_names_never_drive_screening_identity(tmp_path):
    event = {"event_id": "e", "screening_batch_id": "dm3", "provider": "OpenAlex",
             "provider_author_id": "https://openalex.org/A999", "scope_unit": "浙江大学",
             "display_name_snapshot": "Same Name", "screened_at": "2026-09-01",
             "recheck_after": ""}
    repo = _repo(tmp_path, [event])
    leads, policy = _files(tmp_path, [_lead(display_name="Same Name")])
    plan = build_plan(repo, str(leads), str(policy), dt.date(2026, 9, 4), "batch")
    assert plan["counts"]["selected"] == 1


def test_profile_mismatch_and_duplicate_author_ids_fail_closed(tmp_path):
    repo = _repo(tmp_path)
    leads, policy = _files(tmp_path, [_lead()], _policy(profile_version=3))
    with pytest.raises(ValueError, match="does not match"):
        build_plan(repo, str(leads), str(policy), dt.date(2026, 9, 4), "batch")
    duplicate, policy2 = _files(tmp_path, [_lead(), deepcopy(_lead())])
    with pytest.raises(ValueError, match="duplicate"):
        build_plan(repo, str(duplicate), str(policy2), dt.date(2026, 9, 4), "batch")


def test_plan_contains_no_forbidden_decision_fields(tmp_path):
    repo = _repo(tmp_path)
    leads, policy = _files(tmp_path, [_lead()])
    plan = build_plan(repo, str(leads), str(policy), dt.date(2026, 9, 4), "batch")
    forbidden = {"score", "score_total", "priority", "admission_probability",
                 "advisor_probability", "research_fit_score", "recommended"}

    def keys(value):
        if isinstance(value, dict):
            return set(value) | set().union(*(keys(v) for v in value.values()), set())
        if isinstance(value, list):
            return set().union(*(keys(v) for v in value), set())
        return set()

    assert not (keys(plan) & forbidden)
