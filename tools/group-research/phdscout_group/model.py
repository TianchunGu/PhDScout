"""RGI V1 runtime model.

Every type and constant here is RUNTIME ONLY (NON-CANONICAL). None of it is a
canonical YAML schema, none of it may be written back into `03-Advisors/`,
`05-Evidence/`, `07-Decisions/` or `09-Contacts/`.

Vocabulary ownership:
- `AmpRole`, `CommunityLabel`, `StructuralState`, `TemporalState` and
  `StabilityState` are RGI-local runtime vocabularies defined by the RGI V1
  scope (`99-System/Research-Group-Intelligence-V1.md`, GitHub issues #2-#8).
- Canonical `mentoring_ledger` relation enum is NOT duplicated here: overlay
  entries carry the ledger relation verbatim as a free string plus
  `evidence_refs`, and the tool records it without re-defining it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# Identity (G1)
# ---------------------------------------------------------------------------


class IdentityBasis:
    """How a runtime author node's identity was established."""

    #: Source provides a source-local identifier (e.g. a DBLP author pid).
    PROVIDER_ID = "PROVIDER_ID"
    #: Only a source-declared display name is available. Nodes under this basis
    #: may conflate homonyms; the tool must flag them (`may_conflate`).
    SOURCE_LOCAL_DISPLAY_NAME = "SOURCE_LOCAL_DISPLAY_NAME"


class IdentityState:
    RESOLVED = "RESOLVED"
    UNRESOLVED = "UNRESOLVED"


class Provenance:
    """Where a per-occurrence author identifier came from."""

    #: provider/source-local id was available in the corpus artifact itself
    CORPUS_ARTIFACT = "CORPUS_ARTIFACT"
    #: id was joined in from a raw source snapshot via engine source_key
    SOURCE_SNAPSHOT_JOIN = "SOURCE_SNAPSHOT_JOIN"
    #: no id anywhere; display-name-only node
    NONE = "NONE"


# ---------------------------------------------------------------------------
# Overlay (G4) - relation explanation layer
# ---------------------------------------------------------------------------


class AmpRole:
    """RGI-local, NON-CANONICAL relation vocabulary (issue #5).

    Kept deliberately separate from `IdentityState` (who the person is) and
    from the canonical `mentoring_ledger` relation enum (what the target
    advisor's supervision relation is). Cluster membership NEVER creates one
    of these values - only the evidence-backed overlay does.
    """

    VERIFIED_STUDENT = "VERIFIED_STUDENT"
    PROBABLE_STUDENT = "PROBABLE_STUDENT"
    LAB_MEMBER = "LAB_MEMBER"
    ADVISOR = "ADVISOR"
    OTHER_FACULTY = "OTHER_FACULTY"
    EXTERNAL_COLLABORATOR = "EXTERNAL_COLLABORATOR"
    UNRESOLVED = "UNRESOLVED"

    ALL = (
        VERIFIED_STUDENT, PROBABLE_STUDENT, LAB_MEMBER, ADVISOR,
        OTHER_FACULTY, EXTERNAL_COLLABORATOR, UNRESOLVED,
    )
    #: roles that assert a target-advisor supervision relation
    STUDENT = (VERIFIED_STUDENT, PROBABLE_STUDENT, LAB_MEMBER)
    #: roles that assert the person belongs to another institution/team
    EXTERNAL = (EXTERNAL_COLLABORATOR,)
    #: roles that assert the person is not the advisor's student
    NON_STUDENT = (ADVISOR, OTHER_FACULTY, EXTERNAL_COLLABORATOR)


class CommunityLabel:
    """Conservative NON-CANONICAL interpretation labels (issue #5)."""

    EVIDENCE_BACKED_LAB_CORE_CANDIDATE = "EVIDENCE_BACKED_LAB_CORE_CANDIDATE"
    INTERNAL_COLLABORATION_CLUSTER = "INTERNAL_COLLABORATION_CLUSTER"
    EXTERNAL_COLLABORATION_CLUSTER = "EXTERNAL_COLLABORATION_CLUSTER"
    HISTORICAL_COLLABORATION_CLUSTER = "HISTORICAL_COLLABORATION_CLUSTER"
    MIXED_CLUSTER = "MIXED_CLUSTER"
    INSUFFICIENT_RELATION_EVIDENCE = "INSUFFICIENT_RELATION_EVIDENCE"

    ALL = (
        EVIDENCE_BACKED_LAB_CORE_CANDIDATE, INTERNAL_COLLABORATION_CLUSTER,
        EXTERNAL_COLLABORATION_CLUSTER, HISTORICAL_COLLABORATION_CLUSTER,
        MIXED_CLUSTER, INSUFFICIENT_RELATION_EVIDENCE,
    )


class RelationState:
    """Coarse relation state to the target advisor.

    Two layers are kept apart on purpose:
    - `LEDGER_*`: taken from canonical `mentoring_ledger` rows (exact string,
      never re-enumerated here);
    - `NOT_ESTABLISHED`: an evidence-backed negative/absent relation statement
      recorded in Evidence prose (e.g. AMP G3 relation closure);
    - `UNRESOLVED`: nothing established in either direction.
    """

    LEDGER = "LEDGER"
    NOT_ESTABLISHED = "NOT_ESTABLISHED"
    UNRESOLVED = "UNRESOLVED"


class TemporalScope:
    """RGI-local temporal scope of an overlay assertion (never auto-derived)."""

    CURRENT = "CURRENT"
    HISTORICAL = "HISTORICAL"
    UNKNOWN = "UNKNOWN"

    ALL = (CURRENT, HISTORICAL, UNKNOWN)


# ---------------------------------------------------------------------------
# Structural / temporal terminal states
# ---------------------------------------------------------------------------


class StructuralState:
    OK = "OK"
    #: fail closed: too small / no edges - no community output is produced
    INSUFFICIENT_STRUCTURE = "INSUFFICIENT_STRUCTURE"


class TemporalState:
    OK = "OK"
    #: fail closed: a slice carries too little data to interpret
    INSUFFICIENT_TEMPORAL_EVIDENCE = "INSUFFICIENT_TEMPORAL_EVIDENCE"


class StabilityState:
    STABLE = "STABLE"
    #: the node's cluster assignment differs across sweep configurations
    COMMUNITY_UNSTABLE = "COMMUNITY_UNSTABLE"


class LineageEvent:
    """NON-CANONICAL analytical community/topic lineage events (issue #7)."""

    CONTINUE = "CONTINUE"
    SPLIT = "SPLIT"
    MERGE = "MERGE"
    EMERGE = "EMERGE"
    FADE = "FADE"
    UNRESOLVED = "UNRESOLVED"


# ---------------------------------------------------------------------------
# Internal runtime records
# ---------------------------------------------------------------------------


@dataclass
class AuthorOccurrence:
    """One author slot on one paper (source order preserved)."""

    position: int
    display_name: str
    provider_id: str | None = None
    provenance: str = Provenance.NONE


@dataclass
class PaperRecord:
    """One paper of the target-advisor corpus (runtime only)."""

    source_key: str
    title: str
    year: int | None
    venue: str = ""
    doi: str = ""
    source_record_type: str = ""
    authors: list[AuthorOccurrence] = field(default_factory=list)

    @property
    def author_count(self) -> int:
        return len(self.authors)


@dataclass
class AuthorNode:
    """One runtime author node after G1 identity projection."""

    node_key: str
    identity_basis: str
    identity_state: str
    display_names: list[str] = field(default_factory=list)
    provider_ids: list[str] = field(default_factory=list)
    may_conflate: bool = False
    occurrences: int = 0
    paper_keys: list[str] = field(default_factory=list)
    #: set only when an evidence-backed overlay entry maps this node
    canonical_person_id: str | None = None
    #: merge provenance, so every merge is auditable
    merge_reason: str = ""
    source_refs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "node_key": self.node_key,
            "identity_basis": self.identity_basis,
            "identity_state": self.identity_state,
            "display_names": sorted(self.display_names),
            "provider_ids": sorted(self.provider_ids),
            "may_conflate": self.may_conflate,
            "occurrences": self.occurrences,
            "paper_count": len(self.paper_keys),
            "canonical_person_id": self.canonical_person_id,
            "merge_reason": self.merge_reason,
            "source_refs": sorted(self.source_refs),
        }


@dataclass
class CoauthorEdge:
    """Derived coauthor projection edge (issue #3).

    `shared_paper_count` is the raw count; `collaboration_weight` is the
    Newman collaboration weight: each paper with d authors contributes
    1/(d-1) to every author pair, so a 20-author paper cannot inflate a pair's
    weight the way a raw clique would.
    """

    a: str
    b: str
    shared_paper_count: int = 0
    collaboration_weight: float = 0.0
    first_shared_year: int | None = None
    last_shared_year: int | None = None
    paper_keys: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "a": self.a,
            "b": self.b,
            "shared_paper_count": self.shared_paper_count,
            "collaboration_weight": round(self.collaboration_weight, 12),
            "first_shared_year": self.first_shared_year,
            "last_shared_year": self.last_shared_year,
            "paper_count_refs": len(self.paper_keys),
            "paper_keys": sorted(self.paper_keys),
        }


@dataclass
class OverlayEntry:
    """One evidence-backed relation/identity assertion consumed by G4.

    `amp_role != UNRESOLVED` REQUIRES non-empty `evidence_refs`; the loader
    fails closed otherwise (the tool must never invent a relation).
    """

    canonical_person_id: str
    display_name: str
    amp_role: str
    identity_state: str = IdentityState.UNRESOLVED
    relation_state: str = RelationState.UNRESOLVED
    ledger_relation: str = ""
    affiliation: str = ""
    period: str = ""
    match_pids: list[str] = field(default_factory=list)
    match_display_names: list[str] = field(default_factory=list)
    evidence_refs: list[str] = field(default_factory=list)
    temporal_scope: str = TemporalScope.UNKNOWN
    notes: str = ""
    node_keys: list[str] = field(default_factory=list)
