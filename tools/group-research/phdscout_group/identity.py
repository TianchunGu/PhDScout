"""G1 - runtime author identity projection.

Scope (issue #2):

- NON-CANONICAL / runtime only. No canonical person database, no canonical
  `Author` entity, no provider id written into Advisor YAML.
- Merge policy is deliberately narrow: **only a shared source-local provider
  id merges nodes**. Name variants merge iff the provider id says so; a shared
  display name NEVER merges two distinct provider ids, and no fuzzy/similarity
  matching exists anywhere in this module.
- Nodes without a provider id are kept but flagged
  `may_conflate = True` (a homonym could be folded into them), and stay
  `UNRESOLVED`.
"""

from __future__ import annotations

from collections import Counter, defaultdict

from .model import (
    AuthorNode, IdentityBasis, IdentityState, PaperRecord,
    Provenance,
)

MERGE_REASON_PID_VARIANTS = "provider_id_shared__display_name_variants"
MERGE_REASON_DISPLAY_NAME_ONLY = "display_name_only__no_provider_id"


def normalize_display_name(raw: str) -> str:
    """Whitespace-normalize a source display name.

    Deliberately conservative: no case folding, no unicode transliteration, no
    punctuation stripping. `Torsten Hoefler` and `Torsten Höfler` must stay two
    distinct strings so that only a provider id can merge them.
    """
    return " ".join(str(raw).split())


def node_key_for(display_name: str, provider_id: str | None) -> str:
    if provider_id:
        return f"pid:{provider_id}"
    return f"name:{normalize_display_name(display_name)}"


def build_author_nodes(papers: list[PaperRecord]) -> tuple[
        dict[str, AuthorNode], dict]:
    """Project ordered author occurrences onto runtime author nodes.

    Returns `(nodes_by_key, report)`. `report` carries the anti-conflation
    audit: name collisions refused, variant merges performed, and detail
    provenance counters.
    """
    nodes: dict[str, AuthorNode] = {}
    names_to_pids: dict[str, set[str]] = defaultdict(set)
    pids_to_names: dict[str, set[str]] = defaultdict(set)
    provenance_counter: Counter[str] = Counter()
    duplicate_slots: list[str] = []

    for paper in papers:
        seen_on_paper: set[str] = set()
        for occ in paper.authors:
            name = normalize_display_name(occ.display_name)
            key = node_key_for(name, occ.provider_id)
            provenance_counter[occ.provenance] += 1
            if key in seen_on_paper:
                duplicate_slots.append(f"{paper.source_key}:{key}")
            seen_on_paper.add(key)
            if occ.provider_id:
                names_to_pids[name].add(occ.provider_id)
                pids_to_names[occ.provider_id].add(name)

            node = nodes.get(key)
            if node is None:
                node = AuthorNode(
                    node_key=key,
                    identity_basis=(IdentityBasis.PROVIDER_ID
                                    if occ.provider_id
                                    else IdentityBasis.SOURCE_LOCAL_DISPLAY_NAME),
                    identity_state=(IdentityState.RESOLVED if occ.provider_id
                                    else IdentityState.UNRESOLVED),
                )
                nodes[key] = node
            if name not in node.display_names:
                node.display_names.append(name)
            if occ.provider_id and occ.provider_id not in node.provider_ids:
                node.provider_ids.append(occ.provider_id)
            node.occurrences += 1
            if paper.source_key not in node.paper_keys:
                node.paper_keys.append(paper.source_key)

    for node in nodes.values():
        if node.identity_basis == IdentityBasis.PROVIDER_ID:
            if len(node.display_names) > 1:
                node.merge_reason = MERGE_REASON_PID_VARIANTS
            else:
                node.merge_reason = ""
        else:
            node.may_conflate = True
            node.merge_reason = MERGE_REASON_DISPLAY_NAME_ONLY

    collisions = {
        name: sorted(pids) for name, pids in names_to_pids.items()
        if len(pids) > 1
    }
    variant_merges = {
        pid: sorted(names) for pid, names in pids_to_names.items()
        if len(names) > 1
    }

    report = {
        "author_nodes": len(nodes),
        "provider_id_nodes": sum(
            1 for n in nodes.values()
            if n.identity_basis == IdentityBasis.PROVIDER_ID),
        "display_name_only_nodes": sum(
            1 for n in nodes.values()
            if n.identity_basis == IdentityBasis.SOURCE_LOCAL_DISPLAY_NAME),
        "may_conflate_nodes": sum(1 for n in nodes.values() if n.may_conflate),
        "merge_count": sum(1 for n in nodes.values() if n.merge_reason
                           == MERGE_REASON_PID_VARIANTS),
        "display_name_collisions_refused": collisions,
        "provider_id_variant_merges": variant_merges,
        "detail_provenance": dict(sorted(provenance_counter.items())),
        "duplicate_author_slots": sorted(duplicate_slots),
        "merge_policy": "PROVIDER_ID_ONLY__NO_FUZZY_NAME_MERGE",
    }
    return nodes, report


def resolve_target_node(nodes: dict[str, AuthorNode], *,
                        target_pid: str | None = None,
                        target_display_name: str | None = None) -> str:
    """Return the target advisor's runtime node key (explicit, never guessed)."""
    if target_pid:
        key = f"pid:{target_pid}"
        if key not in nodes:
            raise KeyError(f"target pid not present in corpus: {target_pid}")
        return key
    if target_display_name:
        key = node_key_for(target_display_name, None)
        if key not in nodes:
            raise KeyError(
                f"target display name not present in corpus: {target_display_name}")
        return key
    raise ValueError("one of target_pid / target_display_name is required")


__all__ = [
    "build_author_nodes", "node_key_for", "normalize_display_name",
    "resolve_target_node", "MERGE_REASON_PID_VARIANTS",
    "MERGE_REASON_DISPLAY_NAME_ONLY", "Provenance",
]
