"""G6 - time slices and community / topic lineage.

Slices are descriptive (issue #7). Nothing here converts a slice-overlap
number into a claim that a research group really reorganised:

- phase names are only used when the caller supplies them from Evidence -
  never auto-named from year ranges;
- a slice that carries too little data fails closed with
  `INSUFFICIENT_TEMPORAL_EVIDENCE`;
- annual and rolling windows are reported side by side and never pooled into
  one denominator.
"""

from __future__ import annotations

from collections import Counter

from . import community as community_mod
from .model import (
    AmpRole, LineageEvent, TemporalScope, TemporalState,
)

MIN_SLICE_PAPERS = 3
LINEAGE_CONTINUE_JACCARD = 0.5
LINEAGE_INCLUSION = 0.6
TOPIC_EMERGE_PREVALENCE = 0.15
TOPIC_DECLINE_RATIO = 0.5


class TemporalError(RuntimeError):
    pass


def annual_windows(papers) -> dict[str, list]:
    out: dict[str, list] = {}
    for p in papers:
        if p.year is None:
            continue
        out.setdefault(str(p.year), []).append(p)
    return {k: sorted(v, key=lambda p: p.source_key)
            for k, v in sorted(out.items())}


def rolling_windows(papers, *, width: int = 3) -> dict[str, list]:
    years = sorted({p.year for p in papers if p.year is not None})
    out: dict[str, list] = {}
    if not years:
        return out
    for start in range(max(years) - width + 1, max(years) + 1):
        end = start + width - 1
        batch = [p for p in papers
                 if p.year is not None and start <= p.year <= end]
        if not batch:
            continue
        out[f"{start}-{end}"] = sorted(batch, key=lambda p: p.source_key)
    return dict(sorted(out.items()))


def load_phases(payload: dict) -> list[dict]:
    """Validate caller-supplied, Evidence-backed career/institution phases."""
    phases = []
    for item in payload.get("phases", []):
        label = str(item.get("label") or "").strip()
        start, end = item.get("from_year"), item.get("to_year")
        if not label or not isinstance(start, int) or not isinstance(end, int):
            raise TemporalError(f"invalid phase declaration: {item!r}")
        if not item.get("evidence_refs"):
            raise TemporalError(
                f"phase {label!r} requires evidence_refs (phase names must be "
                f"Evidence-backed, never derived from years)")
        phases.append({
            "label": label, "from_year": start, "to_year": end,
            "evidence_refs": [str(r) for r in item["evidence_refs"]],
        })
    return sorted(phases, key=lambda p: p["from_year"])


def _phase_for(year: int | None, phases: list[dict]) -> str:
    if year is None:
        return "UNKNOWN"
    hits = [p["label"] for p in phases if p["from_year"] <= year <= p["to_year"]]
    if not hits:
        return "OUTSIDE_DECLARED_PHASES"
    if len(hits) > 1:
        return "PHASE_AMBIGUOUS"
    return hits[0]


def analyze(papers, nodes, key_for, overlay_result: dict, *,
            target_key: str, seed: int, phases: list[dict] | None = None,
            rolling_width: int = 3) -> dict:
    """Per-slice metrics plus consecutive-slice community / topic lineage."""
    node_overlay = overlay_result["node_overlay"]
    phases = phases or []

    def slice_metrics(label: str, batch: list) -> tuple[dict, dict | None]:
        edges, _ = _project(batch, nodes, key_for)
        authors = sorted({k for e in edges.values() for k in (e.a, e.b)})
        roles = Counter(node_overlay.get(a, {}).get("amp_role",
                                                    AmpRole.UNRESOLVED)
                        for a in authors)
        internal = 0.0
        external = 0.0
        for edge in edges.values():
            if target_key in (edge.a, edge.b):
                internal += edge.collaboration_weight
            else:
                external += edge.collaboration_weight
        entry = {
            "slice": label,
            "years": sorted({p.year for p in batch if p.year is not None}),
            "paper_count": len(batch),
            "active_author_count": len(authors),
            "authors": authors,
            "role_counts": dict(sorted(roles.items())),
            "evidence_backed_student_count": sum(
                roles[r] for r in AmpRole.STUDENT),
            "external_collaborator_count": roles[
                AmpRole.EXTERNAL_COLLABORATOR],
            "target_tie_weight": round(internal, 12),
            "other_collaboration_weight": round(external, 12),
            "temporal_state": TemporalState.OK,
        }
        if len(batch) < MIN_SLICE_PAPERS:
            entry["temporal_state"] = TemporalState.INSUFFICIENT_TEMPORAL_EVIDENCE
            entry["reason"] = (
                f"slice has {len(batch)} papers < MIN_SLICE_PAPERS="
                f"{MIN_SLICE_PAPERS}; community/lineage not computed")
            entry["community_count"] = None
            entry["communities"] = []
            return entry, None
        analysis = community_mod.analyze(
            edges, target_key=target_key, seed=seed, resolutions=(1.0,))
        entry["community_count"] = analysis.get("community_count")
        entry["communities"] = [
            {"community_id": c["community_id"], "size": c["size"],
             "members": c["members"]}
            for c in analysis.get("communities", [])
        ]
        entry["structural_state"] = analysis.get("structural_state")
        return entry, analysis

    annual = annual_windows(papers)
    rolling = rolling_windows(papers, width=rolling_width)

    slices: dict[str, dict] = {}
    prev_members: set[str] = set()
    for label, batch in annual.items():
        entry, _ = slice_metrics(label, batch)
        members = set(entry["authors"])
        if prev_members:
            entry["new_authors"] = sorted(members - prev_members)
            entry["continuing_authors"] = sorted(members & prev_members)
            entry["inactive_authors"] = sorted(prev_members - members)
        prev_members = members
        slices[label] = entry

    rolling_slices: dict[str, dict] = {}
    for label, batch in rolling.items():
        entry, _ = slice_metrics(label, batch)
        rolling_slices[label] = entry

    recurrence = Counter()
    for entry in slices.values():
        recurrence.update(set(entry["authors"]))
    core_authors = sorted(a for a, n in recurrence.items() if n >= 2)

    phase_assignment = {
        label: _phase_for(int(label), phases) for label in slices
    }

    return {
        "window_mode": ["annual", f"rolling_{rolling_width}"],
        "annual": slices,
        "rolling": rolling_slices,
        "phase_declarations": phases,
        "phase_assignment": phase_assignment,
        "phase_state": ("APPLIED__EVIDENCE_BACKED"
                        if phases else "NOT_DECLARED"),
        "recurring_core_authors": core_authors,
        "community_lineage": _community_lineage(slices, rolling_slices),
        "topic_lineage": _topic_lineage(annual, rolling),
        "denominators": ("annual and rolling slices are reported separately; "
                         "never pooled"),
        "cluster_event_state": "ANALYTICAL_ONLY",
    }


def _project(batch, nodes, key_for):
    from .graph import project_coauthor
    return project_coauthor(batch, nodes, key_for)


def _jaccard(a: set, b: set) -> float:
    if not a and not b:
        return 0.0
    return len(a & b) / len(a | b)


def _community_lineage(annual: dict, rolling: dict) -> dict:
    def chain(source: dict) -> list[dict]:
        events: list[dict] = []
        labels = list(source)
        for i in range(1, len(labels)):
            prev, cur = source[labels[i - 1]], source[labels[i]]
            pc = {c["community_id"]: set(c["members"])
                  for c in prev.get("communities", [])}
            cc = {c["community_id"]: set(c["members"])
                  for c in cur.get("communities", [])}
            shared_papers = bool(set(prev.get("authors", []))
                                 & set(cur.get("authors", [])))
            for cid in sorted(cc):
                best = max(((_jaccard(cc[cid], m), pid) for pid, m in pc.items()),
                           default=(0.0, None))
                if not shared_papers and not pc:
                    event = LineageEvent.EMERGE
                elif best[0] >= LINEAGE_CONTINUE_JACCARD:
                    event = LineageEvent.CONTINUE
                elif best[1] and (len(cc[cid] & pc[best[1]]) / max(len(cc[cid]), 1)
                                  >= LINEAGE_INCLUSION):
                    event = LineageEvent.SPLIT
                else:
                    event = LineageEvent.EMERGE
                events.append({
                    "from_slice": labels[i - 1], "to_slice": labels[i],
                    "to_community": cid, "best_jaccard": round(best[0], 6),
                    "matched_from": best[1], "event": event,
                    "state": "NON_CANONICAL_ANALYTICAL_EVENT",
                })
            for pid in sorted(pc):
                if not any(e["matched_from"] == pid
                           and e["to_slice"] == labels[i]
                           and e["event"] in (LineageEvent.CONTINUE,
                                              LineageEvent.SPLIT)
                           for e in events):
                    events.append({
                        "from_slice": labels[i - 1], "to_slice": labels[i],
                        "to_community": None, "best_jaccard": 0.0,
                        "matched_from": pid, "event": LineageEvent.FADE,
                        "state": "NON_CANONICAL_ANALYTICAL_EVENT",
                    })
        return events

    return {
        "annual": chain(annual),
        "rolling": chain(rolling),
        "thresholds": {"continue_jaccard": LINEAGE_CONTINUE_JACCARD,
                       "split_inclusion": LINEAGE_INCLUSION},
        "note": ("cluster id equality/inequality alone is never evidence that "
                 "the real group changed"),
    }


def _topic_lineage(annual: dict, rolling: dict) -> dict:
    from .topics import tokens

    def chain(source: dict) -> list[dict]:
        labels = list(source)
        events: list[dict] = []
        for i in range(1, len(labels)):
            a = _doc_freq(source[labels[i - 1]])
            b = _doc_freq(source[labels[i]])
            for tok in sorted(set(a) | set(b)):
                pa, pb = a.get(tok, 0.0), b.get(tok, 0.0)
                if pa == 0 and pb >= TOPIC_EMERGE_PREVALENCE:
                    event = "EMERGING"
                elif pb == 0 and pa >= TOPIC_EMERGE_PREVALENCE:
                    event = "DECLINING"
                elif pa and pb and pb >= pa:
                    event = "CONTINUING"
                elif pa and pb:
                    event = ("DECLINING"
                             if pb <= pa * TOPIC_DECLINE_RATIO
                             else "CONTINUING")
                else:
                    continue
                events.append({
                    "from_slice": labels[i - 1], "to_slice": labels[i],
                    "topic": tok,
                    "prevalence_from": round(pa, 6),
                    "prevalence_to": round(pb, 6),
                    "event": event,
                    "state": "TOKEN_BASELINE__NON_CANONICAL",
                })
        return events

    def _doc_freq(batch):
        total = len(batch)
        counts: Counter[str] = Counter()
        for p in batch:
            counts.update(set(tokens(p.title)))
        return {t: c / total for t, c in counts.items()} if total else {}

    return {
        "annual": chain(annual),
        "rolling": chain(rolling),
        "representation": "TOKEN_BASELINE (no embeddings, no semantic model)",
        "thresholds": {"emerge_prevalence": TOPIC_EMERGE_PREVALENCE,
                       "decline_ratio": TOPIC_DECLINE_RATIO},
        "requires_paper_support": True,
    }
