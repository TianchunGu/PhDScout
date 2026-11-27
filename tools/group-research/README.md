# PhDScout Research Group Intelligence V1 (RGI V1)

Governance V1.3 track **RGI V1** — deterministic, local, read-only
research-group analysis built on top of the Publication Research Engine.

> Canonical scope, state and non-goals for this track live in
> `99-System/Research-Group-Intelligence-V1.md`. This README is the tool's
> execution view; if the two disagree, the canonical document wins.

## Boundaries (frozen)

- **NON-CANONICAL**: every artifact is runtime/read-model output. The tool
  never writes `03-Advisors/`, `05-Evidence/`, `07-Decisions/`, `09-Contacts/`
  or `01-Profile/`, and never runs `git add`.
- **No network**: inputs are local (a Publication Research Engine JSON
  artifact plus the raw source snapshot); nothing is fetched.
- **No graph DB / vector DB / RAG / embeddings**. NetworkX is the only new
  dependency (3.6.1, no required transitive dependencies).
- **`GRAPH DISCOVERS STRUCTURE; EVIDENCE EXPLAINS RELATION`** — relation and
  role labels are consumed from an explicit, evidence-backed overlay
  manifest. Graph topology never creates a relation fact.
- **1-hop scope**: only the target advisor's own attributed corpus. Authors of
  collaborators' other papers are never crawled.
- **Identity**: only a shared source-local provider id merges author nodes.
  There is no fuzzy or name-similarity merge anywhere.

## Portfolio rollout (`portfolio/`)

`portfolio/run_portfolio.py` runs the same pipeline for every canonical advisor
in `03-Advisors/` (Phase B, NON-CANONICAL, resumable via `checkpoint.json`).
Two properties matter for reading its output:

* **"Full rollout" means every advisor is accounted for**, not that every
  advisor yields a strong conclusion. `NO_CORPUS`, `IDENTITY_UNRESOLVED`,
  `INSUFFICIENT_STRUCTURE`, `SOURCE_BLOCKED` are first-class outcomes and are
  reported, never skipped.
* **Corpus identity is source-limited.** DBLP answers every endpoint with an
  Anubis challenge and denies automated browsers outright; OpenAlex's daily
  budget was exhausted mid-task (`Retry-After: 54067`). Acquisition therefore
  uses Crossref for anchor resolution and Semantic Scholar for
  author→papers, and a thin S2 profile is reported as a *source-coverage
  limit*, not as evidence about the size of a lab.

Identity is anchored on papers, never on a name alone: the advisor's own
`publication_ledger` titles and DOIs (harvested from existing `05-Evidence/`)
resolve to real author lists, and the anchor's author must not be a known
student. A `PROVISIONAL` verdict records an unconfirmed identity; a corpus
handle taken from a name-only S2 match is recorded as
`corpus_handle_basis = S2_NAME_ONLY`.

Overlays are derived mechanically from existing Evidence
(`mentoring_ledger`) and written to the runtime directory only. The graph never
creates a relation, and the batch never writes to `03-Advisors/`,
`05-Evidence/`, `07-Decisions/`, or `09-Contacts/`.



`structure` and `collaborator_structure` are produced for every target, plus a
`structural_views` index recording the sampling caveat and whether removing the
target changed the community interpretation.

### VIEW A — `structure` = `FULL_EGO_GRAPH`

Target advisor **plus** all collaborators. Answers: the complete ego
collaboration structure and the target ↔ collaborator relationships.

**Target-centered centrality in this view is construction-conditioned.** In a
1-hop target-attributed corpus every paper contains the target, so the target is
connected to every included author *by construction* and its degree is always
`node_count - 1`. It must not be presented as independent evidence that the
advisor is the most central researcher, nor used to rank advisors. The artifact
carries this explicitly:

```text
view                            = FULL_EGO_GRAPH
centrality_scope                = DESCRIPTIVE_WITHIN_EGO_CORPUS
target_connectivity_interpretation = CONSTRUCTION_CONDITIONED
```

### VIEW B — `collaborator_structure` = `COLLABORATOR_ONLY_GRAPH`

The target node **and all its incident edges** removed; collaborator-collaborator
edges kept. Answers: who works with whom among the collaborators themselves —
natural subgroups, the student clique, external collaboration teams, bridges.

A collaborator whose only link was the target is **kept as an isolated node**
(so `isolated_nodes` shows "this person co-authored only with the advisor")
rather than silently disappearing. `co_clustered_with_target_rate` is `None`
here because the target is not in the graph.

Both views run the same Louvain + resolution/seed sweep, stability metrics,
betweenness / core numbers and conservative community labelling, and both fail
closed with `INSUFFICIENT_STRUCTURE` when too small. Neither view can change an
Evidence-backed role: swapping views never turns a cluster into a lab, a student
or an external collaborator.

## Pipeline

```
engine JSON artifact (+ raw DBLP XML for author pids)
  -> G1 identity projection      phdscout_group/identity.py
  -> G2 bipartite + projection   phdscout_group/graph.py
  -> G3 communities/metrics      phdscout_group/community.py
  -> G4 evidence overlay         phdscout_group/overlay.py
  -> G5 title/abstract layer     phdscout_group/topics.py
  -> G6 slices + lineage         phdscout_group/temporal.py
  -> G7 artifacts                phdscout_group/report.py, cli.py
```

## Install

```bash
cd tools/group-research
uv sync --frozen
```

## Usage

```bash
uv run --frozen python -m phdscout_group build \
  --corpus  <engine-artifact.json> \
  --dblp-xml <raw dblp author profile.xml> \
  --overlay pilot/<advisor>_person_overlay.json \
  --phases  pilot/<advisor>_phases.json \
  --target-pid 24/6178-2 \
  --target-person-id 示范大学-林知行 \
  --as-of 2026-09-13 \
  --out /tmp/rgi-out \
  --graphml
```

`--out` is the only place anything is written. `--graphml` additionally emits
a GraphML file for external viewers (e.g. Gephi).

### D1 decision (recorded)

NetworkX is pinned at **3.6.1**. On that release `leiden_communities` has **no
NetworkX implementation** — it requires an installable backend
(`NotImplementedError: 'leiden_communities' is not implemented by 'networkx'
backend`) — so V1 uses the **native Louvain** implementation
(`louvain_communities`, fixed seed) and records the resolution/seed sweep.
Dropping in `leidenalg`/`python-igraph` (a C-extension dependency) or moving to
NetworkX 3.7+ for native Leiden is a later, separately recorded decision.

## Input contracts

**Corpus** — the engine's runtime JSON artifact
(`tools/publication-research`, `ingest-dblp --json-out`). RGI consumes it
instead of re-parsing DBLP, so the frozen engine stays the single corpus path.
Any `--dblp-xml` join mismatch (missing/extra keys, author-count mismatch, or
a display-name mismatch at the same position) is a hard error.

**Overlay manifest** (`pilot/<advisor>_person_overlay.json`) — the Agent's
projection of existing canonical Evidence onto runtime nodes. Rules enforced
by the loader:

| rule | behaviour |
|---|---|
| `amp_role != UNRESOLVED` with empty `evidence_refs` | hard error |
| `relation_state == LEDGER` with empty `evidence_refs` | hard error |
| invalid `amp_role` / `identity_state` / `relation_state` / `temporal_scope` | hard error |
| duplicate `canonical_person_id` | hard error |
| neither `match_pids` nor `match_display_names` | hard error |
| declared person matched by no node | recorded in `unmatched_people` |
| one node matched by two people | hard error |

**Phases** (`pilot/<advisor>_phases.json`) — career/institution phases must be
declared with `evidence_refs`; phase names are never derived from year ranges.
Overlapping declarations surface as `PHASE_AMBIGUOUS` rather than being
silently assigned.

## Pilot

```bash
uv run --frozen python pilot/check_pilot_witnesses.py \
  --corpus <engine-artifact.json> \
  --dblp-xml <raw dblp author profile.xml> \
  --as-of 2026-09-13
```

Exits non-zero on any witness failure. It asserts, on the real corpus:
determinism across two runs; `Coauthor A` stays `UNRESOLVED` (neither student
nor external collaborator); `External Coauthor B` stays external and his external cluster is
not upgraded to a lab core; `Collaborator C`'s corresponding-author role creates
no mentoring relation; the evidence-backed students form lab-core clusters with
zero external collaborators; team junior faculty stay `OTHER_FACULTY`; the
`Hoefler`/`Höfler` variant merge happens only through the shared provider id;
everything outside the overlay stays unknown; edge traceability and Newman
weighting hold; the ETH/BUPT boundary year stays `PHASE_AMBIGUOUS`; abstract
coverage is reported honestly.

## Tests

```bash
uv run --frozen pytest
```
