"""R5 - deterministic selection of the bounded targeted-relation queue.

STRUCTURE MAY PRIORITISE RESEARCH. STRUCTURE MAY NOT CREATE RELATION FACTS.

Selection is mechanical (no judgement about who a person is): it orders the
material relation gaps of P1 advisors by the frozen priority list and applies
the frozen caps. Executing a target is a separate, evidence-based step.

    MAX_TARGETS_PER_P1   = 2
    ABSOLUTE_MAX_PER_P1  = 3   (only when a recent-first-author gap could
                                materially change the current-period reading)
    GLOBAL_TARGETED_CAP  = 36

Priority (frozen order, R5.5):
    1. recent first author (position 0, recent)
    2. repeated recent collaborator
    3. collaborator-only high structural node
    4. community interpretation flip candidate
    5. current-period bridge
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

MAX_TARGETS_PER_P1 = 2
ABSOLUTE_MAX_PER_P1 = 3
GLOBAL_TARGETED_CAP = 36

PRIORITY_ORDER = (
    "recent_first_author",
    "repeated_recent_collaborator",
    "top_collaborator_only_structural_node",
    "community_flip_candidate",
    "current_period_bridge",
)


def rank_key(gap: dict) -> tuple:
    reasons = gap.get("reasons") or [gap.get("reason")]
    best = min((PRIORITY_ORDER.index(r) for r in reasons
                if r in PRIORITY_ORDER), default=len(PRIORITY_ORDER))
    return (best,
            -(gap.get("collaborator_only_degree") or 0),
            -(gap.get("first_author_occurrences") or 0),
            gap.get("node_key") or "")


def select(out_root: Path, priorities=("P1",)) -> dict:
    ckpt = json.loads((out_root / "checkpoint.json").read_text(encoding="utf-8"))
    p1 = {k: v for k, v in ckpt.items() if v.get("priority") in priorities}
    queue, global_count = [], 0
    for slug in sorted(p1):
        if global_count >= GLOBAL_TARGETED_CAP:
            break
        gaps_path = out_root / slug / "material_relation_gaps.json"
        if not gaps_path.exists():
            continue
        gaps = json.loads(gaps_path.read_text(encoding="utf-8"))
        # `material_relation_gaps` already excludes every node that the overlay
        # knows, so the queue is "gaps without relation evidence" by
        # construction. NOTE: a node's `identity_state` means "identity resolved
        # to a provider id" - it is NOT a relation statement and must not be
        # used as a filter here.
        # The gap file carries no names (identity.nodes uses `display_names`),
        # so enrich from the artifact + corpus rather than re-running the
        # pipeline.
        nodes = {}
        art_path = out_root / slug / "group_graph.json"
        corpus_path = out_root / slug / "engine_corpus.json"
        if not art_path.exists():
            continue
        payload = json.loads(art_path.read_text(encoding="utf-8"))
        for n in (payload.get("identity") or {}).get("nodes") or []:
            nodes[n.get("node_key")] = n
        records = []
        if corpus_path.exists():
            records = (json.loads(corpus_path.read_text(encoding="utf-8"))
                       .get("records") or [])
        if not gaps:
            continue
        for gap in gaps:
            node = nodes.get(gap.get("node_key")) or {}
            names = node.get("display_names") or []
            gap["display_name"] = names[0] if names else None
            gap["display_names"] = names[:3]
            gap["provider_ids"] = node.get("provider_ids") or []
            gap["may_conflate"] = node.get("may_conflate")
            keys = set(names)
            titles = [r.get("title") for r in records
                      if keys & set(r.get("authors") or [])]
            gap["shared_paper_titles"] = [t for t in titles if t][:4]
        gaps.sort(key=rank_key)
        taken = []
        for gap in gaps:
            if len(taken) >= ABSOLUTE_MAX_PER_P1:
                break
            is_first = "recent_first_author" in (gap.get("reasons") or [])
            if len(taken) >= MAX_TARGETS_PER_P1 and not is_first:
                continue  # 3rd slot is reserved for a recent first author
            taken.append(gap)
        for gap in taken:
            if global_count >= GLOBAL_TARGETED_CAP:
                break
            queue.append({
                "advisor": slug,
                "priority": p1[slug].get("priority"),
                "node_key": gap.get("node_key"),
                "display_name": gap.get("display_name"),
                "display_names": gap.get("display_names"),
                "provider_ids": gap.get("provider_ids"),
                "may_conflate": gap.get("may_conflate"),
                "shared_paper_titles": gap.get("shared_paper_titles"),
                "reasons": gap.get("reasons"),
                "first_author_occurrences": gap.get("first_author_occurrences"),
                "last_active_year": gap.get("last_active_year"),
                "collaborator_only_degree": gap.get("collaborator_only_degree"),
                "state": "SELECTED_NOT_YET_EXECUTED",
            })
            global_count += 1
    return {
        "selection_version": 1,
        "non_canonical": True,
        "priority_scope": list(priorities),
        "caps": {"per_p1": MAX_TARGETS_PER_P1, "absolute_max_per_p1": ABSOLUTE_MAX_PER_P1,
                 "global": GLOBAL_TARGETED_CAP},
        "p1_advisors_total": len(p1),
        "p1_advisors_with_gaps": len({q["advisor"] for q in queue}),
        "selected": len(queue),
        "queue": queue,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-root", default="/tmp/phdscout-rgi-portfolio-20260913")
    ap.add_argument("--priorities", default="P1")
    args = ap.parse_args()
    payload = select(Path(args.out_root),
                     tuple(p.strip() for p in args.priorities.split(",") if p.strip()))
    out = Path(args.out_root) / "targeted_relation_queue.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2,
                              sort_keys=True), encoding="utf-8")
    print(json.dumps({k: v for k, v in payload.items() if k != "queue"},
                     ensure_ascii=False, indent=2))
    print("--- first 12 ---")
    for q in payload["queue"][:12]:
        print(f"  {q['advisor']} | {q['display_name']} | {q['reasons']} | "
              f"deg={q['collaborator_only_degree']} 1st={q['first_author_occurrences']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
