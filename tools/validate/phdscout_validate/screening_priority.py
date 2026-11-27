"""DM-4 deterministic screening batch planning primitives.

The planner sequences lightweight review work.  It is not an advisor ranking,
fit judgment, admission probability, or recommendation system.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from .screening_state import load_screening_events, resolve_screening_state, screening_key


POLICY_FORMAT = "phdscout-dm4-screening-policy-v1"
PLAN_FORMAT = "phdscout-dm4-screening-plan-v1"
LEADS_FORMAT = "phdscout-openalex-leads-v1"
PROVIDER = "OpenAlex"
AUTHOR_ID_RE = re.compile(r"^https://openalex\.org/A[1-9][0-9]*$")

BUCKETS = (
    "B0_IDENTITY_HINT_REVIEW",
    "B1_DIRECT_MULTI_RECENT",
    "B2_DIRECT_SINGLE_RECENT",
    "B3_DIRECT_OLDER",
    "B4_ADJACENT_RECENT",
    "B5_ADJACENT_OLDER",
    "B6_UNCLASSIFIED_QUERY_SIGNAL",
)
REASON_ORDER = (
    "REPO_NAME_HINT_PRESENT",
    "DIRECT_MULTI_QUERY_SIGNAL",
    "DIRECT_QUERY_SIGNAL",
    "RECENT_MATCHED_WORK_SIGNAL",
    "OLDER_MATCHED_WORK_SIGNAL",
    "ADJACENT_QUERY_SIGNAL",
    "UNCLASSIFIED_QUERY_SIGNAL",
)
POLICY_KEYS = frozenset({
    "format", "scope_unit", "profile_version", "batch_size",
    "recent_year_cutoff", "direct_query_ids", "adjacent_query_ids",
})


@dataclass(frozen=True)
class ScreeningPolicy:
    scope_unit: str
    profile_version: int
    batch_size: int
    recent_year_cutoff: int
    direct_query_ids: frozenset[str]
    adjacent_query_ids: frozenset[str]


def sha256_bytes(source: bytes) -> str:
    return hashlib.sha256(source).hexdigest()


def canonical_json(data: object) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def _positive_int(value, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"policy {name} must be a positive integer")
    return value


def _query_ids(value, name: str, *, allow_empty: bool) -> frozenset[str]:
    if not isinstance(value, list) or (not allow_empty and not value):
        suffix = "a list" if allow_empty else "a non-empty list"
        raise ValueError(f"policy {name} must be {suffix}")
    if any(not isinstance(item, str) or not item.strip() for item in value):
        raise ValueError(f"policy {name} values must be nonblank strings")
    normalized = [item.strip() for item in value]
    if len(normalized) != len(set(normalized)):
        raise ValueError(f"policy {name} must not contain duplicates")
    return frozenset(normalized)


def parse_policy(data: object) -> ScreeningPolicy:
    if not isinstance(data, dict):
        raise ValueError("policy must be a mapping")
    if set(data) != POLICY_KEYS:
        missing = sorted(POLICY_KEYS - set(data))
        extra = sorted(set(data) - POLICY_KEYS)
        raise ValueError(f"policy fields mismatch: missing={missing}, extra={extra}")
    if data.get("format") != POLICY_FORMAT:
        raise ValueError(f"policy format must be {POLICY_FORMAT}")
    scope = data.get("scope_unit")
    if not isinstance(scope, str) or not scope.strip():
        raise ValueError("policy scope_unit must be a nonblank string")
    profile_version = _positive_int(data.get("profile_version"), "profile_version")
    batch_size = _positive_int(data.get("batch_size"), "batch_size")
    if batch_size > 25:
        raise ValueError("policy batch_size must be between 1 and 25")
    cutoff = _positive_int(data.get("recent_year_cutoff"), "recent_year_cutoff")
    direct = _query_ids(data.get("direct_query_ids"), "direct_query_ids",
                        allow_empty=False)
    adjacent = _query_ids(data.get("adjacent_query_ids"), "adjacent_query_ids",
                          allow_empty=True)
    overlap = sorted(direct & adjacent)
    if overlap:
        raise ValueError(f"policy direct/adjacent query IDs must be disjoint: {overlap}")
    return ScreeningPolicy(
        scope_unit=scope.strip(), profile_version=profile_version,
        batch_size=batch_size, recent_year_cutoff=cutoff,
        direct_query_ids=direct, adjacent_query_ids=adjacent,
    )


def load_policy(path: str | Path) -> tuple[ScreeningPolicy, str]:
    source = Path(path).read_bytes()
    try:
        data = yaml.safe_load(source)
    except yaml.YAMLError as exc:
        raise ValueError(f"invalid policy YAML/JSON: {exc}") from exc
    return parse_policy(data), sha256_bytes(source)


def load_leads(path: str | Path) -> tuple[dict, str]:
    source = Path(path).read_bytes()
    try:
        data = json.loads(source)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid lead manifest JSON: {exc}") from exc
    if not isinstance(data, dict) or data.get("format") != LEADS_FORMAT:
        raise ValueError(f"lead manifest format must be {LEADS_FORMAT}")
    if data.get("provider") != PROVIDER or not isinstance(data.get("leads"), list):
        raise ValueError("lead manifest must declare provider OpenAlex and a leads list")
    seen: set[str] = set()
    for pos, lead in enumerate(data["leads"]):
        if not isinstance(lead, dict):
            raise ValueError(f"lead[{pos}] must be a mapping")
        author_id = lead.get("author_id")
        if not isinstance(author_id, str) or not AUTHOR_ID_RE.fullmatch(author_id):
            raise ValueError(f"lead[{pos}].author_id must be canonical OpenAlex Author ID")
        if author_id in seen:
            raise ValueError(f"duplicate lead author_id: {author_id}")
        seen.add(author_id)
        query_ids = lead.get("matched_query_ids")
        if not isinstance(query_ids, list) or any(
                not isinstance(item, str) or not item.strip() for item in query_ids):
            raise ValueError(f"lead[{pos}].matched_query_ids must be a string list")
        if len(query_ids) != len(set(query_ids)):
            raise ValueError(f"lead[{pos}].matched_query_ids contains duplicates")
    return data, sha256_bytes(source)


def _metric(value) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def classify_lead(lead: dict, policy: ScreeningPolicy) -> dict:
    query_ids = set(lead.get("matched_query_ids", []))
    direct_ids = sorted(query_ids & policy.direct_query_ids)
    adjacent_ids = sorted(query_ids & policy.adjacent_query_ids)
    known_ids = policy.direct_query_ids | policy.adjacent_query_ids
    unknown_ids = sorted(query_ids - known_ids)
    year = _metric(lead.get("latest_matched_year"))
    work_count = _metric(lead.get("matched_work_count"))
    recent = year is not None and year >= policy.recent_year_cutoff
    hints = lead.get("repo_name_matches")
    has_hint = isinstance(hints, list) and bool(hints)

    if has_hint:
        bucket = BUCKETS[0]
    elif len(direct_ids) >= 2 and recent:
        bucket = BUCKETS[1]
    elif len(direct_ids) == 1 and recent:
        bucket = BUCKETS[2]
    elif direct_ids:
        bucket = BUCKETS[3]
    elif adjacent_ids and recent:
        bucket = BUCKETS[4]
    elif adjacent_ids:
        bucket = BUCKETS[5]
    else:
        bucket = BUCKETS[6]

    reasons: set[str] = set()
    if has_hint:
        reasons.add("REPO_NAME_HINT_PRESENT")
    if len(direct_ids) >= 2:
        reasons.add("DIRECT_MULTI_QUERY_SIGNAL")
    elif len(direct_ids) == 1:
        reasons.add("DIRECT_QUERY_SIGNAL")
    if recent:
        reasons.add("RECENT_MATCHED_WORK_SIGNAL")
    elif year is not None:
        reasons.add("OLDER_MATCHED_WORK_SIGNAL")
    if adjacent_ids:
        reasons.add("ADJACENT_QUERY_SIGNAL")
    if not direct_ids and not adjacent_ids:
        reasons.add("UNCLASSIFIED_QUERY_SIGNAL")

    return {
        "provider": PROVIDER,
        "author_id": lead["author_id"],
        "display_name": str(lead.get("display_name") or ""),
        "bucket": bucket,
        "reason_codes": [reason for reason in REASON_ORDER if reason in reasons],
        "latest_matched_year": year,
        "direct_query_count": len(direct_ids),
        "direct_query_ids": direct_ids,
        "adjacent_query_count": len(adjacent_ids),
        "adjacent_query_ids": adjacent_ids,
        "unknown_query_ids": unknown_ids,
        "matched_work_count": work_count,
        "repo_name_matches": hints if isinstance(hints, list) else [],
    }


def _sort_key(row: dict) -> tuple:
    year = row["latest_matched_year"]
    work_count = row["matched_work_count"]
    return (
        BUCKETS.index(row["bucket"]),
        year is None, -(year or 0),
        -row["direct_query_count"],
        work_count is None, -(work_count or 0),
        row["author_id"],
    )


def build_plan(repo: str, lead_manifest: str, policy_path: str, as_of: dt.date,
               batch_id: str) -> dict:
    if not isinstance(batch_id, str) or not batch_id.strip():
        raise ValueError("batch_id must be a nonblank string")
    policy, policy_hash = load_policy(policy_path)
    manifest, lead_hash = load_leads(lead_manifest)
    events, profile_version = load_screening_events(repo)
    if isinstance(profile_version, bool) or profile_version != policy.profile_version:
        raise ValueError(
            f"policy profile_version {policy.profile_version} does not match "
            f"current Profile {profile_version}"
        )
    state = resolve_screening_state(events, scope_unit=policy.scope_unit)
    active_keys: set[tuple[object, object, object]] = set()
    for event in state.active:
        key = screening_key(event)
        if key in active_keys:
            raise ValueError(f"multiple active screening events for {key}")
        active_keys.add(key)
    manifest_ids = {lead["author_id"] for lead in manifest["leads"]}
    due_events = [
        event for event in state.active
        if event.get("provider") == PROVIDER
        and event.get("provider_author_id") in manifest_ids
        and event.get("recheck_after")
        and event["recheck_after"] <= as_of.isoformat()
    ]
    due_events.sort(key=lambda row: (row.get("recheck_after", ""),
                                     row.get("provider_author_id", ""),
                                     row.get("event_id", "")))

    classified: list[dict] = []
    active_screened: list[str] = []
    warnings: list[dict] = []
    for lead in manifest["leads"]:
        author_id = lead["author_id"]
        key = (PROVIDER, author_id, policy.scope_unit)
        if key in active_keys:
            active_screened.append(author_id)
            continue
        item = classify_lead(lead, policy)
        classified.append(item)
        for query_id in item["unknown_query_ids"]:
            warnings.append({
                "code": "UNKNOWN_QUERY_ID_IGNORED",
                "author_id": author_id,
                "query_id": query_id,
            })
    classified.sort(key=_sort_key)
    selected = classified[:policy.batch_size]
    bucket_counts = {bucket: 0 for bucket in BUCKETS}
    for item in classified:
        bucket_counts[item["bucket"]] += 1
    warnings.sort(key=lambda row: (row["author_id"], row["query_id"]))
    due_ids = {row.get("provider_author_id") for row in due_events}
    already_screened = sorted(set(active_screened) - due_ids)

    return {
        "format": PLAN_FORMAT,
        "semantics": {
            "kind": "DETERMINISTIC_SCREENING_WORK_QUEUE",
            "is_advisor_ranking": False,
            "is_research_fit_judgment": False,
            "is_admission_probability": False,
            "due_rechecks_consume_batch_slots": False,
        },
        "mode": "READ_ONLY_OFFLINE_DETERMINISTIC",
        "batch_id": batch_id.strip(),
        "as_of": as_of.isoformat(),
        "scope_unit": policy.scope_unit,
        "profile_version": policy.profile_version,
        "policy": {
            "format": POLICY_FORMAT,
            "batch_size": policy.batch_size,
            "recent_year_cutoff": policy.recent_year_cutoff,
            "direct_query_ids": sorted(policy.direct_query_ids),
            "adjacent_query_ids": sorted(policy.adjacent_query_ids),
        },
        "source_hashes": {
            "lead_manifest_sha256": lead_hash,
            "source_snapshot_sha256": str(manifest.get("source_snapshot_sha256") or ""),
            "policy_sha256": policy_hash,
        },
        "counts": {
            "input_leads": len(manifest["leads"]),
            "active_already_screened": len(already_screened),
            "due_rechecks": len(due_events),
            "unscreened": len(classified),
            "selected": len(selected),
        },
        "screening_state_counts": {
            "ACTIVE_ALREADY_SCREENED": len(already_screened),
            "DUE_RECHECK": len(due_events),
            "UNSCREENED": len(classified),
        },
        "bucket_counts": bucket_counts,
        "active_already_screened_author_ids": already_screened,
        "due_rechecks": [
            {
                "provider": row.get("provider"),
                "author_id": row.get("provider_author_id"),
                "event_id": row.get("event_id"),
                "recheck_after": row.get("recheck_after"),
            }
            for row in due_events
        ],
        "selected": selected,
        "warnings": warnings,
    }
