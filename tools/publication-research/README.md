# PhDScout Publication Research Engine V1

Governance V1.3 Phase 6 — deterministic, local, read-only corpus processing
for the PhDScout knowledge base.

> The Publication Research Engine does not decide what the Advisor studies.
> It makes the corpus mechanically inspectable.
> Source snapshot → parse → normalize → dedupe → filter → count → compare is
> deterministic. Author identity, representative works, research identity,
> paper type, implementation depth, fit and strategy remain evidence-based
> semantic judgments (Agent + `phdscout-publication-corpus`).

## Boundaries (frozen)

- **No network access**: the engine itself never fetches the network. Inputs
  are local source snapshots / deterministic local exports obtained through
  Web Access Resilience / Agent web access.
- **No new canonical entity**: no `type: publication/paper/corpus`; canonical
  representative publication facts stay in Evidence `publication_ledger`.
- **No full-corpus dump into `publication_ledger`** — ledger stays
  representative-only.
- **No semantic author merge / no fuzzy dedupe / no LLM title correction.**
- **`source_record_type` != canonical `publication_type`** — material paper
  type requires publisher/proceedings verification by phdscout-publication-corpus.
- **No auto Evidence/Advisor write, no auto git add.** CLI never writes repo.
- **No DB / graph DB / vector DB / RAG / embeddings.**

## Install

```bash
cd tools/publication-research
uv sync --frozen
```

## Usage

Parse a local DBLP XML snapshot into a deterministic candidate corpus report:

```bash
uv run --frozen python -m phdscout_publication ingest-dblp \
  --input /path/to/dblp.xml \
  --from-year 2022 \
  --to-year 2026
```

Parse a generic normalized JSON manifest through the SAME corpus pipeline
(runtime-only, NON-CANONICAL format `phdscout-publication-normalized-v1`):

```bash
uv run --frozen python -m phdscout_publication ingest-json \
  --input /path/to/manifest.json \
  --from-year 2022 \
  --to-year 2026 \
  --scope "..."
```

Optional JSON artifact (NON-CANONICAL runtime output, never auto-committed):

```bash
uv run --frozen python -m phdscout_publication ingest-dblp \
  --input /path/to/dblp.xml --from-year 2022 --to-year 2026 \
  --json-out /tmp/corpus.json
```

Read-only comparison against canonical `publication_ledger` rows:

```bash
uv run --frozen python -m phdscout_publication compare-repo \
  --repo ../.. \
  --advisor "学校-导师" \
  --corpus-json /tmp/corpus.json
```

`compare-repo` is READ ONLY: it never writes to the repo. "not represented"
does NOT mean "must add" — representative selection stays with the Agent.

`ingest-json` has identical stdout / `--json-out` behaviour to `ingest-dblp`.
JSON output is a NON-CANONICAL runtime artifact: no auto git add, no Evidence
write, no Advisor write.

## Ordered authors (AMP OPTION_B, runtime only)

Every runtime record carries `Record.extra["authors"]` and every `--json-out`
artifact row carries `"authors": [...]`:

- `authors` = **ordered, source-declared author display names** (`authors[0]`
  is the source-declared first author); the normalized JSON manifest accepts
  an optional `"authors": [...]` transport field (strict validation:
  list of nonblank strings; absent/null → `[]`).
- The artifact always emits `authors` (`[]` when the source has no author
  metadata), so consumers never distinguish "field missing" vs "empty".
- **Runtime only / NON-CANONICAL**: not a `publication_ledger` field, not a
  dedupe key, not part of any record identity, never a derived
  `first_author` / `co_first` / `corresponding_author` truth, and **not an
  identity system** (no pid capture, no name→Advisor/student inference).
- DBLP position is NOT a co-first or corresponding-author annotation; AMP
  semantic layers resolve author identity / student relation / contribution
  metadata from Evidence, not from the engine.

## Tests

```bash
cd tools/publication-research
uv run --frozen pytest
```

Offline, deterministic, no network.

## Engine output philosophy

Engine output is a candidate corpus report. It is NOT canonical. Final
Evidence (SOURCE / SYNTHESIS with `publication_research` audit + representative
`publication_ledger`) is written by the Agent after semantic review.

## Hardened parser behaviour (Phase 6 Engine Hardening, 2026-09-03)

- **Dedupe semantics (single path)**: DOI exact (normalized bare DOI) first;
  no DOI → `(normalize_title(title) + year)` fallback. Normalization *feeds*
  dedupe — raw-title keys no longer exist (`Record.dedupe_key` ≡
  `dedupe.title_year_key`). No fuzzy / substring / semantic merge.
- **DOI normalization**: `normalize_doi()` strips `https://doi.org/`,
  `http(s)://dx.doi.org/` and returns a lowercase bare DOI; anything not
  starting with `10.` is rejected.
- **DOI extraction from DBLP XML**: explicit `<doi>` first; otherwise ALL
  `<ee>` elements are inspected and only deterministic DOI URLs are accepted.
  Multiple *distinct* DOI ee URLs are NOT silently resolved — they produce a
  parse warning and an empty DOI (ambiguous).
- **Venue mapping**: DBLP emits `<journal>` for `article` and `<booktitle>`
  for `inproceedings`/`incollection`; the parser reads them accordingly.
  `source_record_type` remains a DBLP element name — never upgraded to
  canonical `publication_type`.
- **Nested XML text**: titles / booktitles / pages are read via
  `''.join(element.itertext())` so inline markup (`<i>`, `<sub>`, ...) text is
  preserved in order.
- **Parse warnings (P6-F8)**: anomalies are recorded as typed runtime rows
  (`code` / `source_key` / `message`) in the parse snapshot and preserved in
  every corpus report: stdout prints `parse warnings: N` with concise rows when
  N > 0, and the JSON artifact always exposes `parse_warnings`. Minimum codes:
  `MISSING_TITLE`, `INVALID_YEAR`, `INVALID_EXPLICIT_DOI`,
  `MULTIPLE_DISTINCT_DOI`. Missing titles are counted as raw entries and
  warned, never silently dropped. `Record.extra.doi_warnings` remains only a
  legacy per-record projection — the runtime audit SOT is the snapshot /
  `parse_warnings` rows.
- **Raw source count semantics (P6-F10)**: `raw_entry_count` = publication
  entries the parser encountered BEFORE corpus dedupe; `source_record_count`
  equals it; `normalized_unique_count` is measured after deterministic dedupe,
  so `source_record_count >= normalized_unique_count`. The parser no longer
  silently drops repeated `source_key` entries — duplicates / metadata
  conflicts are seen and reported by the engine. DBLP `<person>` author-entity
  records are NOT publication entries and never inflate the raw count or emit
  a spurious MISSING_TITLE warning.
- **Generic normalized JSON manifest (P6-F6)**: `ingest-json` accepts
  runtime-only `phdscout-publication-normalized-v1` manifests
  (`format` + `records[]`; required `source_key`/`title`, optional
  `year`/`venue`/`pages`/`source_record_type`/`doi`/`url`). Rows map 1:1 onto
  the same `Record` runtime model and run through the exact same
  normalize/dedupe/window/count pipeline as DBLP — there is no second corpus
  logic. Structural violations are hard deterministic errors.
- **Repo compare year semantics (P6-F7)**: buckets are mutually exclusive —
  title mismatch → `not_represented`; same normalized title + compatible year
  (same year OR one side unknown) → `overlap`; same title + both years known +
  years differ → `metadata_mismatch_candidates` ONLY (never double-counted as
  overlap). Multiple canonical ledger candidates for one normalized title are
  held as a list: exact same-year → overlap; only unknown-year candidates →
  overlap; only conflicting known-year candidates → mismatch; non-uniquely
  explainable sets are reported conservatively as mismatch rows.
- **Terminal period normalization (P6-F9)**: exactly ONE trailing ASCII period
  is stripped in the single shared normalization path (DBLP `"Title."` ≡
  ledger `"Title"`). `..`/`...` and `?`/`!`/`:`/`;` endings are preserved —
  no fuzzy / substring / token / embedding matching is introduced.
- **Conservative repo comparison**: only *exact normalized title* counts as
  overlap (`Fast SVD` vs `Fast SVD on GPU Architectures` never auto-overlap).
  Substring auto-match is removed. No fuzzy auto-hit.
