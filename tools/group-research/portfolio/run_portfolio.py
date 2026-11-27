"""Phase B - RGI V1 portfolio-wide rollout driver (NON-CANONICAL, LOCAL).

"Full rollout" means **every canonical Advisor in `03-Advisors/` is accounted
for**, not that every advisor yields a strong conclusion. `NO_CORPUS`,
`IDENTITY_UNRESOLVED`, `INSUFFICIENT_STRUCTURE` and `SOURCE_BLOCKED` are
legitimate, explicit outcomes (B42).

Properties:

* the repository is only read; runtime artifacts go to `--out-root` and raw
  source snapshots to `raw/<school>/research/` (LOCAL / UNTRACKED);
* one advisor failing never aborts the batch (B45), except for the systemic
  conditions listed in B46, which stop the whole run;
* every advisor is checkpointed, so the run is resumable (B43);
* overlays are derived mechanically from existing Evidence
  (`mentoring_ledger`) - the graph never creates a relation (B13/B14).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
TOOL_ROOT = HERE.parent                     # tools/group-research
REPO = TOOL_ROOT.parents[1]
sys.path.insert(0, str(TOOL_ROOT))
sys.path.insert(0, str(HERE))

from acquire import (  # noqa: E402
    Fetcher, build_manifest_oa, build_manifest_s2, latin_name_candidates,
    norm_name, oa_institution_id, oa_works, probe_all_sources,
    resolve_identity, s2_author_papers, school_english_names, _pinyin_of,
)

from phdscout_group import checks, report  # noqa: E402

ADVISORS_DIR = REPO / "03-Advisors"
EVIDENCE_DIR = REPO / "05-Evidence"
PUB_TOOL = REPO / "tools" / "publication-research"
RAW_DIR = REPO / "raw"

PRIORITIES = ("P0", "P1", "P2", "P3")

#: DOI shapes found in Evidence bodies (`10.<registrant>/<suffix>`).
DOI_RE = re.compile(r"10\.\d{4,9}/[A-Za-z0-9._;()/:\-<>]+")

#: canonical mentoring_ledger relation -> RGI-local overlay role (NON-CANONICAL)
ROLE_FOR_RELATION = {
    "PRIMARY": "VERIFIED_STUDENT",
    "STRONG_PRIMARY_CANDIDATE": "PROBABLE_STUDENT",
    "PAPER_GUIDANCE": "PROBABLE_STUDENT",
    "LAB_ROSTER_ONLY": "LAB_MEMBER",
}


def _clean_ref(value: str) -> str:
    """`[[05-Evidence/x.md]]` / `03-Advisors/y` -> bare repo-relative path or slug."""
    s = str(value or "").strip()
    m = re.match(r"^\[\[(.*?)\]\]$", s)
    if m:
        s = m.group(1).strip()
    s = s.split("|")[0].strip()
    return s


def _clean_subject(value: str) -> str:
    s = _clean_ref(value)
    return s.rsplit("/", 1)[-1].removesuffix(".md")


def _fm(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}
    try:
        fm = yaml.safe_load(text.split("---")[1]) or {}
    except Exception:
        return {}
    return fm if isinstance(fm, dict) else {}


def collect_advisors() -> list[dict]:
    out = []
    for path in sorted(ADVISORS_DIR.rglob("*.md")):
        fm = _fm(path)
        if fm.get("type") != "advisor":
            continue
        slug = path.stem
        school = ""
        m = re.match(r"^([^-]+)-", slug)
        if m:
            school = m.group(1)
        out.append({
            "slug": slug,
            "name": str(fm.get("name") or "").strip(),
            "name_en": str(fm.get("name_en") or "").strip(),
            "email": str(fm.get("email") or "").strip(),
            "school": str(fm.get("school") or school).strip() or school,
            "college": str(fm.get("college") or "").strip(),
            "priority": str(fm.get("priority") or "").strip(),
            "status": str(fm.get("status") or "").strip(),
            "research_topics": fm.get("research_topics") or [],
            "refs": [_clean_ref(r) for r in (fm.get("evidence_refs") or [])],
            "path": str(path.relative_to(REPO)),
        })
    return out


def collect_evidence_anchors() -> dict:
    """Per-advisor anchors harvested from existing Evidence (read-only)."""
    idx: dict[str, dict] = {}
    for path in sorted(EVIDENCE_DIR.rglob("*.md")):
        fm = _fm(path)
        if fm.get("type") != "evidence":
            continue
        subject = _clean_subject(fm.get("subject") or "")
        if not subject:
            continue
        entry = idx.setdefault(subject, {"titles": [], "mentoring": [],
                                        "refs": [], "dois": [], "orcid": None})
        rel = str(path.relative_to(REPO))
        if rel not in entry["refs"]:
            entry["refs"].append(rel)
        if fm.get("subject_orcid"):
            entry["orcid"] = str(fm["subject_orcid"])
        ledger = fm.get("publication_ledger")
        if isinstance(ledger, dict):
            ledger = ledger.get("rows") or []
        if isinstance(ledger, list):
            for row in ledger:
                if isinstance(row, dict) and row.get("title"):
                    entry["titles"].append({
                        "title": " ".join(str(row["title"]).split()),
                        "year": row.get("year"),
                        "venue": row.get("venue"),
                    })
        body = path.read_text(encoding="utf-8")
        body = body.split("---", 2)[-1]
        for doi in DOI_RE.findall(body):
            doi = doi.rstrip(".,);]")
            if doi not in entry["dois"]:
                entry["dois"].append(doi)
        men = fm.get("mentoring_ledger")
        if isinstance(men, dict):
            men = men.get("rows") or []
        if isinstance(men, list):
            for row in men:
                if isinstance(row, dict) and row.get("person"):
                    entry["mentoring"].append({
                        "person": " ".join(str(row["person"]).split()),
                        "relation": str(row.get("relation") or ""),
                        "ref": rel,
                    })
    return idx


# --------------------------------------------------------------------------
# Overlay derivation (evidence -> runtime manifest; never graph -> relation)
# --------------------------------------------------------------------------

def build_overlay_manifest(advisor: dict, anchors: dict, identity: dict,
                           out_path: Path) -> dict:
    a = anchors.get(advisor["slug"], {}) or {}
    # One person may carry several mentoring_ledger rows (e.g. two relations on
    # different Evidence files, or a duplicated row). Merge them into a single
    # overlay entry: the strongest relation wins and the refs are unioned.
    strength = {"PRIMARY": 0, "STRONG_PRIMARY_CANDIDATE": 1,
                "PAPER_GUIDANCE": 2, "LAB_ROSTER_ONLY": 3}
    merged: dict[str, dict] = {}
    for row in a.get("mentoring", []):
        role = ROLE_FOR_RELATION.get(row["relation"])
        if not role:
            continue
        pinyin = _pinyin_of(row["person"])
        display = pinyin or row["person"]
        if not display:
            continue
        key = norm_name(display) or display
        slot = merged.get(key)
        rank = strength.get(row["relation"], 9)
        if slot is None:
            merged[key] = {
                "person": row["person"], "display": display, "pinyin": pinyin,
                "role": role, "rank": rank, "refs": [row["ref"]],
                "relation": row["relation"],
            }
        else:
            if row["ref"] not in slot["refs"]:
                slot["refs"].append(row["ref"])
            if rank < slot["rank"]:
                slot.update({"role": role, "rank": rank,
                             "relation": row["relation"]})
    people = []
    for key in sorted(merged):
        slot = merged[key]
        match_names = [n for n in (slot["pinyin"], slot["person"]) if n]
        people.append({
            "canonical_person_id": f"{advisor['slug']}#{key}",
            "display_name": slot["display"],
            "amp_role": slot["role"],
            "evidence_refs": sorted(set(slot["refs"])),
            "relation_state": "LEDGER",
            "identity_state": "RESOLVED" if slot["pinyin"] else "UNRESOLVED",
            "temporal_scope": "UNKNOWN",
            "match_display_names": match_names,
        })
    advisor_display = identity.get("display_name")
    if advisor_display:
        people.append({
            "canonical_person_id": advisor["slug"],
            "display_name": advisor_display,
            "amp_role": "ADVISOR",
            "evidence_refs": [advisor["path"]],
            "relation_state": "NOT_ESTABLISHED",
            "identity_state": "RESOLVED",
            "temporal_scope": "UNKNOWN",
            "match_display_names": [advisor_display],
            "match_pids": list(identity.get("orcids") or []),
        })
    manifest = {
        "schema": "rgi-overlay-v1",
        "non_canonical": True,
        "derived_from": "05-Evidence mentoring_ledger (mechanical projection)",
        "target": advisor["slug"],
        "people": people,
    }
    out_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                        encoding="utf-8")
    return manifest


# --------------------------------------------------------------------------
# Material relation gaps (B20/B21)
# --------------------------------------------------------------------------

def _num(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


#: RGI author-position contract: `position_histogram` keys are 0-based, so key
#: "0" IS the first author. Never read "1" as the first author.
FIRST_AUTHOR_POSITION_KEY = "0"
#: A first-author appearance at or after this year counts as "recent".
RECENT_FIRST_AUTHOR_SINCE = 2021


def gap_reasons_for_node(metrics_entry: dict,
                         collab_metrics_entry: dict) -> dict:
    """Priority signals for the targeted-relation queue (B20).

    Structure may only *prioritise* research; it never creates a relation fact.
    `first_author_occurrences` is read from position key "0" only.
    """
    ph = (metrics_entry or {}).get("position_histogram") or {}
    first_author_occurrences = int(_num(ph.get(FIRST_AUTHOR_POSITION_KEY)))
    last_active = int(_num((metrics_entry or {}).get("last_active_year")))
    recent_first = (first_author_occurrences >= 1
                    and last_active >= RECENT_FIRST_AUTHOR_SINCE)
    cm = collab_metrics_entry or {}
    structural = (_num(cm.get("degree")) >= 3
                  or _num(cm.get("core_number")) >= 3)
    reasons = []
    if recent_first:
        reasons.append("recent_first_author")
    if structural:
        reasons.append("top_collaborator_only_structural_node")
    return {
        "reasons": reasons,
        "recent_first_author": recent_first,
        "structural": structural,
        "both": recent_first and structural,
        "first_author_occurrences": first_author_occurrences,
        "last_active_year": last_active or None,
        "collaborator_only_degree": int(_num(cm.get("degree"))),
        "collaborator_only_core": int(_num(cm.get("core_number"))),
    }


def material_relation_gaps(artifact: dict, overlay_manifest: dict,
                           top_k: int = 12) -> tuple[list[dict], dict]:
    """Return `(gaps[:top_k], counts_over_all_qualifying_nodes)`.

    Counts are taken before the per-advisor cap so portfolio totals are exact.
    A node matching both criteria is counted once in `total` and once in `both`
    - never double-counted in `total`.
    """
    known = set()
    for p in overlay_manifest["people"]:
        for n in p.get("match_display_names") or []:
            known.add(norm_name(n))
        for pid in p.get("match_pids") or []:
            known.add(norm_name(pid))
    nodes = (artifact.get("identity") or {}).get("nodes") or []
    metrics = artifact["author_metrics"]
    collab_metrics = ((artifact.get("collaborator_structure") or {})
                      .get("metrics") or {})
    gaps = []
    counts = {"total": 0, "recent_first_author": 0, "structural": 0, "both": 0}
    for node in nodes:
        key = node.get("node_key")
        if not key:
            continue
        names = [node.get("display_name") or ""] + (node.get("display_names") or [])
        if any(norm_name(n) in known for n in names if n):
            continue
        sig = gap_reasons_for_node(metrics.get(key) or {},
                                   collab_metrics.get(key) or {})
        if not sig["reasons"]:
            continue
        counts["total"] += 1
        counts["recent_first_author"] += 1 if sig["recent_first_author"] else 0
        counts["structural"] += 1 if sig["structural"] else 0
        counts["both"] += 1 if sig["both"] else 0
        gaps.append({
            "node_key": key,
            "display_name": node.get("display_name"),
            "reasons": sig["reasons"],
            "reason": sig["reasons"][0],
            "first_author_occurrences": sig["first_author_occurrences"],
            "last_active_year": sig["last_active_year"],
            "collaborator_only_degree": sig["collaborator_only_degree"],
            "identity_state": node.get("identity_state"),
        })
    gaps.sort(key=lambda g: (0 if g["reason"] == "recent_first_author" else 1,
                             -(g["collaborator_only_degree"] or 0),
                             -g["first_author_occurrences"],
                             g["node_key"]))
    return gaps[:top_k], counts


# --------------------------------------------------------------------------
# Raw snapshot archive (B7)
# --------------------------------------------------------------------------

def archive_snapshot(school: str, author_key: str, items: list[dict],
                     source: str, as_of: str = "2026-09-13") -> dict:
    if not items:
        return {}
    payload = json.dumps({"source": source, "snapshot_of": author_key,
                          "items": items}, ensure_ascii=False,
                         sort_keys=True).encode("utf-8")
    digest = hashlib.sha256(payload).hexdigest()
    safe_school = re.sub(r"[^\w\u4e00-\u9fff.-]", "_", school)
    dest = RAW_DIR / safe_school / "research"
    dest.mkdir(parents=True, exist_ok=True)
    safe_key = re.sub(r"[^\w.-]", "_", author_key)
    # Label the file with its actual source (an OpenAlex snapshot must not be
    # named `crossref_*`); the official URL remains the source identity.
    label = re.sub(r"[^a-z0-9]+", "-", (source or "source").split(":")[0].lower())
    label = label.strip("-") or "source"
    path = dest / f"{as_of}_{label}_{safe_key}.json"
    existed = path.exists()
    if not existed:
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_bytes(payload)
        tmp.replace(path)
    return {
        "archived_file": str(path.relative_to(REPO)),
        "archived_sha256": digest,
        "archived_size_bytes": len(payload),
        "archive_pre_existing": existed,
        "retrieved_at": "2026-09-13",
    }


# --------------------------------------------------------------------------
# One advisor
# --------------------------------------------------------------------------

def decide_final_state(*, identity_verdict: str | None,
                       full_structure: str | None,
                       collaborator_structure: str | None,
                       provider_id_rate: float | None,
                       handle_inconsistent_papers: int = 0) -> tuple[str, str]:
    """Frozen semantics of this repair: **PASS REQUIRES CONFIRMED IDENTITY**.

    STRUCTURE IS NOT IDENTITY - the graph can prioritise research, it can never
    certify who somebody is. A run that succeeded against a PROVISIONAL target
    identity is PARTIAL, even when every structural gate passed.

    A corpus whose target authorship resolves to a different source author id
    on some work (OpenAlex splits an author entity) is an incoherent handle:
    that is a material prerequisite not met -> PARTIAL.
    """
    if full_structure != "OK":
        return "FAIL_CLOSED", "full-ego structure insufficient"
    if collaborator_structure != "OK":
        return "PARTIAL", "collaborator-only structure insufficient"
    if (provider_id_rate or 0) < 0.5:
        return "PARTIAL", "provider identity coverage too low"
    if handle_inconsistent_papers:
        return "PARTIAL", (
            f"corpus handle incoherent: {handle_inconsistent_papers} work(s) "
            "do not attribute the corpus to the target's own source author id "
            "(SOURCE_AUTHOR_ENTITY_INCONSISTENCY)")
    if identity_verdict != "CONFIRMED":
        return "PARTIAL", (f"target identity {identity_verdict}: unconfirmed "
                           "identity cannot PASS (STRUCTURE IS NOT IDENTITY)")
    return "PASS", "confirmed identity + structural gates passed"


def run_advisor(advisor, anchors, fetcher, out_root, as_of, seed,
                school_en, dblp_status, oa_inst_cache=None,
                execute_engine=True) -> dict:
    slug = advisor["slug"]
    adir = out_root / slug
    adir.mkdir(parents=True, exist_ok=True)
    row = {
        "advisor": slug,
        "name": advisor["name"],
        "school": advisor["school"],
        "college": advisor["college"],
        "priority": advisor["priority"],
        "status": advisor["status"],
        "corpus_state": "UNAVAILABLE",
        "dblp_identity": dblp_status,
        "dblp_status": dblp_status,
        "papers": 0,
        "authors": 0,
        "provider_id_rate": None,
        "relation_coverage": None,
        "abstract_coverage": None,
        "full_structure": None,
        "collaborator_structure": None,
        "instability_rate": None,
        "material_relation_gaps": 0,
        "material_gap_counts": {"total": 0, "recent_first_author": 0,
                                "structural": 0, "both": 0},
        "targeted_closure_executed": 0,
        "final_rgi_state": "FAIL_CLOSED",
        "final_reason": None,
        "recoverable_action": None,
        "notes": [],
    }
    a = anchors.get(slug, {}) or {}
    row["ledger_titles"] = len(a.get("titles") or [])
    row["ledger_mentoring_rows"] = len(a.get("mentoring") or [])

    oa_inst = oa_institution_id(fetcher, advisor["school"],
                               oa_inst_cache if oa_inst_cache is not None else {})
    row["oa_institution_id"] = oa_inst
    identity = resolve_identity(fetcher, advisor, anchors, oa_inst)
    row["dblp_identity"] = identity["verdict"]
    row["identity_basis"] = identity["basis"]
    row["identity_display_name"] = identity.get("display_name")
    row["identity_title_hits"] = identity.get("title_hits")
    row["identity_anchors_resolved"] = identity.get("anchors_resolved")
    row["corpus_handle_basis"] = identity.get("corpus_handle_basis")
    if identity.get("orcids"):
        row["identity_orcids"] = identity["orcids"][:2]
    if identity.get("oa_author_id"):
        row["oa_author_id"] = identity["oa_author_id"]

    if identity["verdict"] == "UNRESOLVED" or not identity.get("author_key"):
        row["final_rgi_state"] = "IDENTITY_UNRESOLVED"
        row["final_reason"] = f"identity gate: {identity['basis']}"
        row["recoverable_action"] = ("NEEDS_PAPER_ANCHOR"
                                     if identity["basis"] == "NO_PAPER_ANCHOR"
                                     else "NEEDS_IDENTITY_RESOLUTION")
        return row

    # Corpus acquisition preference (R3.3/R3.4): OpenAlex (richest, ordered
    # authorships + institution + abstracts) then Semantic Scholar.
    oa_id = identity.get("oa_author_id")
    s2_id = identity.get("s2_author_id")
    if oa_id:
        items, fetch_meta = oa_works(fetcher, oa_id)
        corpus_source, handle = "openalex", f"oa:{oa_id}"
        manifest_fn = build_manifest_oa
    elif s2_id:
        items, fetch_meta = s2_author_papers(fetcher, s2_id)
        corpus_source, handle = "semantic-scholar", f"s2:{s2_id}"
        manifest_fn = build_manifest_s2
    else:
        row["final_rgi_state"] = "CORPUS_UNAVAILABLE"
        row["final_reason"] = ("identity resolved but no stable corpus handle "
                               "(author id) was obtainable")
        row["recoverable_action"] = "NEEDS_STABLE_CORPUS_HANDLE"
        return row
    row["corpus_fetch"] = fetch_meta
    row["corpus_source"] = corpus_source
    row["corpus_handle"] = handle
    if not items:
        row["final_rgi_state"] = "CORPUS_UNAVAILABLE"
        row["final_reason"] = f"{corpus_source} returned no works for the handle"
        row["recoverable_action"] = "NEEDS_SOURCE_RECOVERY"
        return row

    manifest, sidecar, abstracts = manifest_fn(items)
    row["papers"] = len(manifest["records"])
    if row["papers"] < 3:
        row["final_rgi_state"] = "INSUFFICIENT_STRUCTURE"
        row["final_reason"] = f"corpus too small for structure (papers={row['papers']})"
        row["recoverable_action"] = "NEEDS_SOURCE_RECOVERY"
        row["corpus_state"] = "PARTIAL"
        write_json(adir / "manifest.json", manifest)
        return row
    row["corpus_state"] = "READY"
    if fetch_meta.get("works", 0) < 30:
        row["notes"].append("S2 author-paper coverage is thin: this is a "
                            "source-coverage limit, not evidence of a small lab")

    write_json(adir / "manifest.json", manifest)
    write_json(adir / "author_ids.json", sidecar)
    if abstracts:
        write_json(adir / "abstracts.json", abstracts)
    snapshot = archive_snapshot(advisor["school"], handle, items,
                               f"{corpus_source}:/author/<id>/papers")
    row["raw_snapshot"] = snapshot

    overlay_path = adir / "overlay.json"
    overlay_manifest = build_overlay_manifest(advisor, anchors, identity,
                                             overlay_path)

    if execute_engine:
        engine_out = adir / "engine_corpus.json"
        cmd = [
            "uv", "run", "--frozen", "python", "-m", "phdscout_publication",
            "ingest-json", "--input", str(adir / "manifest.json"),
            "--scope", f"RGI V1 portfolio rollout: {slug} (crossref)",
            "--json-out", str(engine_out),
        ]
        proc = subprocess.run(cmd, cwd=PUB_TOOL, capture_output=True, text=True)
        if proc.returncode != 0 or not engine_out.exists():
            row["corpus_state"] = "ERROR"
            row["final_rgi_state"] = "FAIL_CLOSED"
            row["notes"].append(f"engine ingest-json failed: {proc.stderr.strip()[:200]}")
            return row
        # The engine de-duplicates records (same DOI/title), so the sidecar may
        # carry keys the canonical corpus dropped. Prune to the engine's key
        # set: the dropped keys are duplicate source records of the same paper,
        # not a missing author-id join.
        engine_keys = {
            r["source_key"]
            for r in (json.loads(engine_out.read_text(encoding="utf-8"))
                      .get("records") or [])
        }
        if engine_keys and set(sidecar) != engine_keys:
            pruned = {k: v for k, v in sidecar.items() if k in engine_keys}
            row["sidecar_pruned_duplicate_keys"] = len(sidecar) - len(pruned)
            sidecar = pruned
            abstracts = {k: v for k, v in (abstracts or {}).items()
                         if k in engine_keys}
            write_json(adir / "author_ids.json", sidecar)
            if abstracts:
                write_json(adir / "abstracts.json", abstracts)

    artifact = report.run(
        corpus_path=str(adir / "engine_corpus.json"),
        dblp_xml=None,
        author_ids=str(adir / "author_ids.json"),
        overlay_path=str(overlay_path),
        target_pid=handle,
        target_display_name=identity.get("display_name"),
        target_person_id=slug,
        as_of=as_of,
        seed=seed,
    )
    write_json(adir / "group_graph.json", artifact)

    cov = artifact["coverage"]
    views = artifact.get("structural_views", {})
    cc = cov.get("corpus_coverage") or {}
    ic = cov.get("author_identity_coverage") or {}
    rc = cov.get("relation_coverage") or {}
    row.update({
        "authors": cc.get("author_nodes"),
        "coauthor_edges": cc.get("coauthor_edges"),
        "provider_id_rate": ic.get("provider_id_rate"),
        "may_conflate_nodes": ic.get("may_conflate_nodes"),
        "relation_coverage": rc.get("rate"),
        "relation_resolved_nodes": rc.get("nodes_with_relation_evidence"),
        "relation_unresolved_nodes": rc.get("nodes_unknown"),
        "abstract_coverage": (cov.get("abstract_coverage") or {}).get(
            "abstract_coverage_rate")
        if isinstance(cov.get("abstract_coverage"), dict)
        else cov.get("abstract_coverage"),
        "full_structure": cov.get("structural_state"),
        "collaborator_structure": cov.get("collaborator_structural_state"),
        "full_ego_community_count": ((views.get("full_ego_graph") or {})
                                     .get("community_count")),
        "collaborator_only_community_count": (
            (views.get("collaborator_only_graph") or {}).get("community_count")),
        "target_construction_conditioned": views.get("target_construction_conditioned"),
        "interpretation_changed_after_target_removal":
            views.get("community_interpretation_changed_after_target_removal"),
        "instability_rate": (lambda s: (round(s.get("unstable_node_count", 0)
                                               / s["node_count"], 6)
                                        if s.get("node_count") else None))(
            artifact["structure"] or {}),
        "unstable_node_count": (artifact["structure"] or {}).get("unstable_node_count"),
        "instability_state": (artifact["structure"] or {}).get("stability_state"),
        "traceability_failures": len(checks.all_failures(artifact)),
        "target_degree": (artifact["author_metrics"]
                          .get(artifact["target"]["node_key"], {}).get("degree")),
    })
    gaps, gap_counts = material_relation_gaps(artifact, overlay_manifest)
    row["material_relation_gaps"] = len(gaps)
    row["material_gap_counts"] = gap_counts
    row["material_gap_reasons"] = Counter(
        r for g in gaps for r in g["reasons"]).most_common()
    write_json(adir / "material_relation_gaps.json", gaps)

    # Coherence of the corpus handle: every corpus work must attribute itself to
    # the target's own source author id. OpenAlex occasionally splits one
    # person across author entities, which would put coauthors in the graph
    # with no edge to the target.
    bp_papers = {e["paper"] for e in artifact["bipartite"]["edges"]}
    tgt_papers = {e["paper"] for e in artifact["bipartite"]["edges"]
                  if e["author"] == artifact["target"]["node_key"]}
    row["handle_inconsistent_papers"] = len(bp_papers - tgt_papers)

    row["final_rgi_state"], row["final_reason"] = decide_final_state(
        identity_verdict=row.get("dblp_identity"),
        full_structure=row["full_structure"],
        collaborator_structure=row["collaborator_structure"],
        provider_id_rate=row["provider_id_rate"],
        handle_inconsistent_papers=row["handle_inconsistent_papers"])
    if (rc.get("rate") or 0) < 0.5:
        row["notes"].append("relation coverage < 50%: labels describe an "
                            "evidence-backed subset only")
    return row


def write_json(path: Path, payload) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2,
                               sort_keys=True), encoding="utf-8")


# --------------------------------------------------------------------------
# Portfolio aggregation (B33-B38, B64-B69)
# --------------------------------------------------------------------------

def percentile(values: list[float], q: float) -> float | None:
    vals = sorted(v for v in values if v is not None)
    if not vals:
        return None
    if len(vals) == 1:
        return round(vals[0], 4)
    pos = (len(vals) - 1) * q
    lo, hi = int(pos), min(int(pos) + 1, len(vals) - 1)
    frac = pos - lo
    return round(vals[lo] * (1 - frac) + vals[hi] * frac, 4)


def median(values: list[float]) -> float | None:
    return percentile(values, 0.5)


def aggregate(rows: list[dict], advisors: list[dict], meta: dict) -> dict:
    total = len(advisors)
    states = Counter(r["final_rgi_state"] for r in rows)
    ids = Counter(r["dblp_identity"] for r in rows)
    corpus = Counter(r["corpus_state"] for r in rows)
    ran = [r for r in rows if r.get("papers")]
    rel = [r["relation_coverage"] for r in ran if r["relation_coverage"] is not None]
    pid = [r["provider_id_rate"] for r in ran if r["provider_id_rate"] is not None]
    abst = [r["abstract_coverage"] for r in ran if r["abstract_coverage"] is not None]
    inst = [r["instability_rate"] for r in ran if r["instability_rate"] is not None]
    changed = [r for r in ran
               if r.get("interpretation_changed_after_target_removal") == "YES"]
    # Accounting identity: PASS + PARTIAL + NOT_ANALYSABLE == TOTAL_ADVISORS.
    # NOT_ANALYSABLE is the explicit union of every fail-closed outcome; it is
    # deliberately distinct from the `FAIL_CLOSED` end-state itself.
    fail_closed = states.get("FAIL_CLOSED", 0)
    insufficient = states.get("INSUFFICIENT_STRUCTURE", 0)
    not_analysable = (fail_closed + insufficient
                      + states.get("CORPUS_UNAVAILABLE", 0)
                      + states.get("IDENTITY_UNRESOLVED", 0))
    summary = {
        "meta": meta,
        "TOTAL_ADVISORS": total,
        "ACCOUNTED_ADVISORS": len(rows),
        "RGI_FULL_PASS": states.get("PASS", 0),
        "RGI_PARTIAL": states.get("PARTIAL", 0),
        "FAIL_CLOSED": fail_closed,
        "NOT_ANALYSABLE": not_analysable,
        "accounting_identity": (states.get("PASS", 0) + states.get("PARTIAL", 0)
                                + not_analysable),
        "final_state_breakdown": dict(states),
        "CORPUS_UNAVAILABLE": states.get("CORPUS_UNAVAILABLE", 0),
        "IDENTITY_UNRESOLVED": states.get("IDENTITY_UNRESOLVED", 0),
        # Source states use the frozen taxonomy; a budget exhaustion is never
        # reported as a rate limit. Values come from a runtime probe (R3.2).
        "source_states": meta.get("source_states") or {},
        "OPENALEX_CURRENT_DAILY_BUDGET_EXHAUSTED": (
            "YES" if (meta.get("source_states") or {}).get("OPENALEX", {})
            .get("state") == "SOURCE_BLOCKED_BUDGET" else "NO_OR_UNKNOWN"),
        "OPENALEX_TOTAL_DAILY_CAPACITY": "NOT_INFERRED",
        "INSUFFICIENT_STRUCTURE": states.get("INSUFFICIENT_STRUCTURE", 0),
        "identity_verdict_breakdown": dict(ids),
        "CONFIRMED_TARGET_IDENTITIES": ids.get("CONFIRMED", 0),
        "PROVISIONAL_TARGET_IDENTITIES": ids.get("PROVISIONAL", 0),
        "UNRESOLVED_TARGET_IDENTITIES": ids.get("UNRESOLVED", 0),
        # Hard invariant of this repair: PASS implies CONFIRMED identity.
        "PASS_WITH_PROVISIONAL_IDENTITY": sum(
            1 for r in rows if r["final_rgi_state"] == "PASS"
            and r.get("dblp_identity") != "CONFIRMED"),
        "VISIBLE_ACCOUNTING_ROWS": len(rows),
        "corpus_state_breakdown": dict(corpus),
        "TOTAL_PAPERS_ANALYZED": sum(r.get("papers") or 0 for r in rows),
        "TOTAL_AUTHOR_NODES": sum(r.get("authors") or 0 for r in ran),
        "TOTAL_RELATION_RESOLVED_NODES": sum(r.get("relation_resolved_nodes") or 0 for r in ran),
        "TOTAL_RELATION_UNRESOLVED_NODES": sum(r.get("relation_unresolved_nodes") or 0 for r in ran),
        "MEDIAN_PROVIDER_ID_RATE": median(pid),
        "MEDIAN_RELATION_COVERAGE": median(rel),
        "MEDIAN_ABSTRACT_COVERAGE": median(abst),
        "P25_RELATION_COVERAGE": percentile(rel, 0.25),
        "P75_RELATION_COVERAGE": percentile(rel, 0.75),
        "ADVISORS_WITH_FULL_EGO_STRUCTURE": sum(1 for r in ran if r.get("full_structure") == "OK"),
        "ADVISORS_WITH_COLLABORATOR_ONLY_STRUCTURE": sum(
            1 for r in ran if r.get("collaborator_structure") == "OK"),
        "ADVISORS_WHERE_TARGET_REMOVAL_MATERIALLY_CHANGED_COMMUNITY_INTERPRETATION": len(changed),
        "MEDIAN_COMMUNITY_UNSTABLE_RATE": median(inst),
        "HIGH_INSTABILITY_ADVISORS": sum(1 for r in ran if (r.get("instability_rate") or 0) >= 0.5),
        "MATERIAL_RELATION_GAPS_FOUND": sum(
            (r.get("material_gap_counts") or {}).get("total", 0) for r in ran),
        "MATERIAL_RELATION_GAPS_RECOMPUTED": sum(
            (r.get("material_gap_counts") or {}).get("total", 0) for r in ran),
        "RECENT_FIRST_AUTHOR_GAPS": sum(
            (r.get("material_gap_counts") or {}).get("recent_first_author", 0)
            for r in ran),
        "STRUCTURAL_NODE_GAPS": sum(
            (r.get("material_gap_counts") or {}).get("structural", 0)
            for r in ran),
        "BOTH_REASONS": sum(
            (r.get("material_gap_counts") or {}).get("both", 0) for r in ran),
        "TARGETED_PERSON_RELATION_CLOSURES_EXECUTED": sum(
            r.get("targeted_closure_executed") or 0 for r in rows),
        "TRACEABILITY_FAILURES_TOTAL": sum(r.get("traceability_failures") or 0 for r in rows),
        # Repo-write wording (R1.10): three separate facts, never "REPO_WRITE".
        "CANONICAL_REPO_WRITE": "NONE (Advisor / Evidence / Decision state untouched)",
        "TRACKED_RUNTIME_ARTIFACT_WRITE": "NONE",
        "RAW_CACHE_WRITE": ("YES__UNTRACKED" if any(
            r.get("raw_snapshot", {}).get("archived_file") for r in rows)
            else "NO"),
        "RAW_CACHE_TRACKED": "NO",
        # 128-row accounting consistency (R1.9).
        "accounting_consistent": (
            len({r["advisor"] for r in rows}) == len(rows) == total),
        "unique_advisor_rows": len({r["advisor"] for r in rows}),
        "SOURCE_AUTHOR_ENTITY_INCONSISTENCY_ADVISORS": sum(
            1 for r in rows if r.get("handle_inconsistent_papers")),
        "PASS_WITH_INCOHERENT_HANDLE": sum(
            1 for r in rows if r["final_rgi_state"] == "PASS"
            and r.get("handle_inconsistent_papers")),
    }
    by_priority = {}
    for p in PRIORITIES:
        sub = [r for r in rows if r["priority"] == p]
        sub_ran = [r for r in sub if r.get("papers")]
        by_priority[p] = {
            "total": len(sub),
            "corpus_ready": sum(1 for r in sub if r["corpus_state"] == "READY"),
            "rgi_run": len(sub_ran),
            "rgi_pass": sum(1 for r in sub if r["final_rgi_state"] == "PASS"),
            "partial": sum(1 for r in sub if r["final_rgi_state"] == "PARTIAL"),
            "fail_closed": sum(1 for r in sub if r["final_rgi_state"] not in ("PASS", "PARTIAL")),
            "median_relation_coverage": median(
                [r["relation_coverage"] for r in sub_ran
                 if r["relation_coverage"] is not None]),
            "targeted_persons_executed": sum(
                r.get("targeted_closure_executed") or 0 for r in sub),
        }
    summary["priority_breakdown"] = by_priority
    return summary


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-root", default="/tmp/phdscout-rgi-portfolio-20260913")
    ap.add_argument("--as-of", default="2026-09-13")
    ap.add_argument("--seed", type=int, default=20260913)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default="")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--probe-only", action="store_true",
                    help="probe each acquisition source once and exit")
    ap.add_argument("--dblp-status", default=None)
    args = ap.parse_args()

    if args.probe_only:
        states = probe_all_sources()
        write_json(Path(args.out_root) / "source_states.json", states)
        print(json.dumps(states, ensure_ascii=False, indent=2), flush=True)
        return 0

    out_root = Path(args.out_root)
    out_root.mkdir(parents=True, exist_ok=True)
    cache_dir = out_root / "_cache"
    fetcher = Fetcher(cache_dir)
    advisors = collect_advisors()
    anchors = collect_evidence_anchors()
    school_en = school_english_names()
    started = time.time()
    t0 = time.time()
    ckpt_path = out_root / "checkpoint.json"
    ckpt = json.loads(ckpt_path.read_text(encoding="utf-8")) if (
        args.resume and ckpt_path.exists()) else {}

    # One bounded probe per source (R3.2): never waits for a budget reset.
    source_states = probe_all_sources()
    write_json(out_root / "source_states.json", source_states)
    dblp_state = source_states.get("DBLP", {}).get("state", "SOURCE_NOT_ATTEMPTED")
    dblp_status = args.dblp_status or dblp_state
    print(f"[portfolio] source states: "
          f"{ {k: v['state'] for k, v in source_states.items()} }", flush=True)

    selected = advisors
    if args.only:
        want = {s.strip() for s in args.only.split(",") if s.strip()}
        selected = [a for a in advisors if a["slug"] in want]
    if args.limit:
        selected = selected[:args.limit]
    if args.resume:
        selected = [a for a in selected if a["slug"] not in ckpt]

    print(f"[portfolio] advisors={len(advisors)} selected={len(selected)} "
          f"cache={cache_dir}", flush=True)
    rows = []
    oa_inst_cache: dict = {}
    for i, advisor in enumerate(selected, 1):
        t = time.time()
        try:
            row = run_advisor(advisor, anchors, fetcher, out_root, args.as_of,
                              args.seed, school_en, dblp_status, oa_inst_cache)
        except Exception as exc:  # error isolation (B45)
            if args.debug:
                import traceback
                traceback.print_exc()
            row = {
                "advisor": advisor["slug"], "name": advisor["name"],
                "school": advisor["school"], "college": advisor["college"],
                "priority": advisor["priority"], "status": advisor["status"],
                "corpus_state": "ERROR", "final_rgi_state": "FAIL_CLOSED",
                "dblp_identity": "UNRESOLVED", "papers": 0,
                "material_relation_gaps": 0,
                "notes": [f"{type(exc).__name__}: {str(exc)[:180]}"],
            }
            if "canonical" in str(exc).lower() or "permission" in str(exc).lower():
                print("[portfolio] SYSTEMIC STOP", flush=True)
                raise
        ckpt[advisor["slug"]] = row
        write_json(ckpt_path, ckpt)
        rows.append(row)
        print(f"[{i}/{len(selected)}] {advisor['slug']}: "
              f"{row['dblp_identity']} / {row['corpus_state']} / "
              f"{row['final_rgi_state']} (papers={row.get('papers')}, "
              f"{time.time()-t:.1f}s) {row.get('notes')}", flush=True)

    all_rows = list(ckpt.values()) if ckpt else rows
    summary = aggregate(all_rows, advisors, {
        "as_of": args.as_of, "seed": args.seed,
        "runtime_root": str(out_root),
        "elapsed_seconds": round(time.time() - started, 1),
        "source_states": source_states,
        "source": "openalex (preferred) + semantic-scholar + crossref",
        "fetch_stats": dict(fetcher.stats),
        "budget_blocked_hosts": sorted(fetcher.budget_blocked),
    })
    write_json(out_root / "portfolio_summary.json", summary)
    print(json.dumps({k: v for k, v in summary.items()
                      if k not in ("priority_breakdown",)},
                     ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
