"""Offline deterministic conversion from snapshot Works to author leads."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import LEADS_FORMAT, SNAPSHOT_FORMAT
from .manifest import ManifestError, parse_manifest_data
from .normalize import canonical_openalex_id, clean_text, normalized_name
from .provider import warning, warning_key
from .repo_compare import exact_name_hints, load_advisor_names


class SnapshotError(ValueError):
    pass


FORBIDDEN_LEAD_FIELDS = {
    "priority", "status", "score_total", "research_fit_score",
    "admission_probability", "advisor_probability", "doctoral_supervisor",
    "current_faculty", "recommended",
}


def canonical_json(data: object) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def load_snapshot(path: str | Path) -> tuple[dict, str]:
    source = Path(path).read_bytes()
    try:
        data = json.loads(source)
    except json.JSONDecodeError as exc:
        raise SnapshotError(f"invalid snapshot JSON: {exc}") from exc
    if not isinstance(data, dict) or data.get("format") != SNAPSHOT_FORMAT:
        raise SnapshotError(f"snapshot format must be {SNAPSHOT_FORMAT}")
    try:
        parse_manifest_data(data.get("query_manifest"))
    except ManifestError as exc:
        raise SnapshotError(f"invalid embedded query manifest: {exc}") from exc
    if not isinstance(data.get("works"), list):
        raise SnapshotError("snapshot works must be a list")
    return data, hashlib.sha256(source).hexdigest()


def _canonicalize_works(snapshot: dict) -> tuple[list[dict], list[dict]]:
    from .provider import merge_works

    rows: list[dict] = []
    warnings: list[dict] = []
    for raw in snapshot["works"]:
        if not isinstance(raw, dict):
            continue
        work_id = canonical_openalex_id(raw.get("openalex_work_id"), "W")
        if not work_id:
            continue
        row = dict(raw)
        row["openalex_work_id"] = work_id
        row["matched_query_ids"] = sorted({clean_text(q)
                                            for q in raw.get("matched_query_ids", [])
                                            if clean_text(q)})
        authorships = raw.get("authorships", [])
        if not isinstance(authorships, list):
            warnings.append(warning("UNEXPECTED_PROVIDER_SHAPE", work_id=work_id,
                                    detail="snapshot authorships is not a list"))
            authorships = []
        clean_authorships = []
        for authorship in authorships:
            if not isinstance(authorship, dict):
                warnings.append(warning("MALFORMED_AUTHORSHIP", work_id=work_id,
                                        detail="snapshot authorship is not an object"))
                continue
            clean_authorships.append(authorship)
        row["authorships"] = clean_authorships
        rows.append(row)
    return merge_works(rows), warnings


def build_lead_manifest(snapshot: dict, repo: str | Path,
                        snapshot_sha256: str = "") -> dict:
    manifest = parse_manifest_data(snapshot["query_manifest"])
    targets = set(manifest.institution_ids)
    name_index = load_advisor_names(repo)
    aggregate: dict[str, dict] = {}
    warnings = [row for row in snapshot.get("warnings", [])
                if isinstance(row, dict)]
    skipped_missing_id = 0

    works, canonicalization_warnings = _canonicalize_works(snapshot)
    warnings.extend(canonicalization_warnings)
    for work in works:
        work_id = work["openalex_work_id"]
        qids = set(work.get("matched_query_ids", []))
        year = work.get("publication_year")
        for authorship in work.get("authorships", []):
            if not isinstance(authorship, dict):
                warnings.append(warning("MALFORMED_AUTHORSHIP", work_id=work_id,
                                        detail="snapshot authorship is not an object"))
                continue
            institutions: list[dict] = []
            for institution in authorship.get("institutions", []):
                if not isinstance(institution, dict):
                    continue
                institution_id = canonical_openalex_id(institution.get("id"), "I")
                if institution_id in targets:
                    institutions.append({
                        "institution_id": institution_id,
                        "institution_name": clean_text(institution.get("display_name")),
                        "signal_type": "MATCHED_WORK_AFFILIATION_SIGNAL",
                    })
            if not institutions:
                continue
            author_id = canonical_openalex_id(authorship.get("author_id"), "A")
            if not author_id:
                skipped_missing_id += 1
                warnings.append(warning("MISSING_AUTHOR_ID", work_id=work_id,
                                        detail="target-institution authorship skipped"))
                continue
            lead = aggregate.setdefault(author_id, {
                "provider": "OpenAlex",
                "author_id": author_id,
                "display_names": set(),
                "orcids": set(),
                "matched_query_ids": set(),
                "matched_work_ids": set(),
                "years": set(),
                "institution_signals": {},
            })
            display_name = clean_text(authorship.get("display_name"))
            orcid = clean_text(authorship.get("orcid"))
            if display_name:
                lead["display_names"].add(display_name)
            if orcid:
                lead["orcids"].add(orcid)
            lead["matched_query_ids"].update(qids)
            lead["matched_work_ids"].add(work_id)
            if isinstance(year, int):
                lead["years"].add(year)
            for signal in institutions:
                key = (signal["institution_id"], signal["institution_name"])
                lead["institution_signals"][key] = signal

    leads: list[dict] = []
    for author_id, row in aggregate.items():
        display_name = sorted(row["display_names"], key=lambda x: (normalized_name(x), x))[0] \
            if row["display_names"] else ""
        orcid = sorted(row["orcids"])[0] if row["orcids"] else ""
        work_ids = sorted(row["matched_work_ids"])
        lead = {
            "provider": "OpenAlex",
            "author_id": author_id,
            "display_name": display_name,
            "orcid": orcid,
            "matched_query_ids": sorted(row["matched_query_ids"]),
            "matched_query_count": len(row["matched_query_ids"]),
            "matched_work_count": len(work_ids),
            "matched_work_ids": work_ids,
            "latest_matched_year": max(row["years"]) if row["years"] else None,
            "institution_signals": [row["institution_signals"][key]
                                    for key in sorted(row["institution_signals"])],
            "repo_name_matches": exact_name_hints(display_name, name_index),
        }
        assert not FORBIDDEN_LEAD_FIELDS.intersection(lead)
        leads.append(lead)
    leads.sort(key=lambda row: (normalized_name(row["display_name"]), row["author_id"]))

    duplicate_groups: list[dict] = []
    by_name: dict[str, list[str]] = {}
    for lead in leads:
        key = normalized_name(lead["display_name"])
        if key:
            by_name.setdefault(key, []).append(lead["author_id"])
    for key in sorted(by_name):
        author_ids = sorted(by_name[key])
        if len(author_ids) > 1:
            duplicate_groups.append({"normalized_display_name": key,
                                     "author_ids": author_ids})
            warnings.append(warning("DUPLICATE_DISPLAY_NAME_MULTIPLE_AUTHOR_IDS",
                                    detail=f"{key}: {','.join(author_ids)}"))

    target_occurrences = sum(lead["matched_work_count"] for lead in leads)
    exact_matches = sum(bool(lead["repo_name_matches"]) for lead in leads)
    output = {
        "format": LEADS_FORMAT,
        "provider": "OpenAlex",
        "non_canonical_lead": True,
        "source_snapshot_sha256": snapshot_sha256,
        "semantics": {
            "lead": "A researcher surfaced from a bounded OpenAlex publication search.",
            "order": "ORDER IS DETERMINISTIC DISPLAY ORDER, NOT FIT RANKING.",
            "affiliation": "MATCHED_WORK_AFFILIATION_SIGNAL; not current employment confirmation.",
            "repo_match": "NAME_MATCH_HINT_ONLY; not identity resolution.",
            "not": ["ADVISOR LIST", "RANKING", "RECOMMENDATION",
                    "PROFESSOR OR DOCTORAL-SUPERVISOR CONFIRMATION"],
        },
        "query_scope": manifest.to_dict(),
        "counts": {
            "lead_count": len(leads),
            "target_institution_author_count": len(leads),
            "target_institution_authorship_work_occurrences": target_occurrences,
            "exact_repo_name_match_leads": exact_matches,
            "unseen_name_leads": len(leads) - exact_matches,
            "duplicate_display_name_groups": len(duplicate_groups),
            "skipped_missing_author_id": skipped_missing_id,
            "warning_count": 0,
        },
        "duplicate_display_name_groups": duplicate_groups,
        "leads": leads,
        "warnings": sorted({canonical_json(row).strip(): row for row in warnings}.values(),
                           key=warning_key),
    }
    output["counts"]["warning_count"] = len(output["warnings"])
    return output


def human_report(result: dict) -> str:
    counts = result["counts"]
    lines = [
        "PhDScout DM-2 OpenAlex Lead Provider V1",
        "NON-CANONICAL LEADS ONLY — NOT AN ADVISOR LIST OR RECOMMENDATION.",
        "ORDER IS DETERMINISTIC DISPLAY ORDER, NOT FIT RANKING.",
        "Affiliation means MATCHED_WORK_AFFILIATION_SIGNAL only; not current employment.",
        "Repo comparison means NAME_MATCH_HINT_ONLY; not identity resolution.",
        "",
        f"lead count: {counts['lead_count']}",
        f"exact repo-name match leads: {counts['exact_repo_name_match_leads']}",
        f"unseen-name leads: {counts['unseen_name_leads']}",
        f"skipped missing author ID: {counts['skipped_missing_author_id']}",
        f"warnings: {counts['warning_count']}",
    ]
    for item in result["warnings"]:
        lines.append(f"  [{item['code']}] {item.get('query_id', '')} "
                     f"{item.get('work_id', '')} {item.get('detail', '')}".rstrip())
    lines.append("")
    for lead in result["leads"]:
        lines.append(f"{lead['display_name']} | {lead['author_id']} | "
                     f"works={lead['matched_work_count']} | "
                     f"queries={','.join(lead['matched_query_ids'])} | "
                     f"repo_hints={len(lead['repo_name_matches'])}")
    return "\n".join(lines) + "\n"
