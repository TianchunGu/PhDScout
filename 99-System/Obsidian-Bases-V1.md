---
type: system-spec
version: 1.0
updated: 2026-09-15
tags:
  - phdscout/system
  - phdscout/obsidian
  - phdscout/read-model
---

# Obsidian Bases V1 Pilot

## 1. Frozen architecture

```text
OBSIDIAN_BASES_V1 = PILOT
CANONICAL_STORAGE = Markdown + YAML
CORE_STORAGE = Markdown + YAML + Obsidian + Git
BASES = READ_MODEL_FIRST
DATABASE_BACKEND = NONE
MIGRATION = NONE
MASS_MIGRATION = NO
NEW_CANONICAL_SCHEMA = NO
NEW_ENTITY = NO
NEW_ENUM = NO
```

Bases adds a database-like browse/filter layer only. Existing Markdown frontmatter and Evidence remain the source of truth:

- Profile → applicant facts
- School → institution and unit facts
- Evidence → sourced facts and typed ledgers
- Advisor → current advisor state
- Decision → immutable lifecycle and strategy transitions
- Deep Dive Log → completion and verification contracts
- Comparison → non-canonical snapshots

A `.base` file is not canonical state, a row is not a new entity, a view is not a decision, a formula is not a canonical fact, and a filter is not a business rule. Bases and existing DataviewJS dashboards coexist; this pilot does not replace or rewrite DataviewJS.

## 2. V1 Base files

| Base | Scope | Role |
| --- | --- | --- |
| [[00-Home/Bases/导师数据库.base]] | `03-Advisors/` Markdown with `type == "advisor"` | Advisor current-state read model |
| [[00-Home/Bases/申请执行.base]] | `03-Advisors/` Markdown with `type == "advisor"` | Application execution read model over the current non-canonical Active Set snapshot |
| [[00-Home/Bases/证据数据库.base]] | `05-Evidence/` Markdown with `type == "evidence"` | Evidence inventory and retrieval-date read model |

All three files use only the built-in `table` view type. Kanban, map, community view plugins, database backends, exports, and canonical writes are explicitly out of scope.

## 3. High-risk field safety

`status`, `priority`, `score_*`, `score_total`, `score_confidence`, `hard_blocker_status`, `veto_risk_status`, `identity_resolution_status`, and `current_conclusion` remain owned by Advisor YAML. The Advisor and Application Bases expose the relevant high-risk values through formula mirrors named with `_ro` (and `snapshot_role` for the non-canonical snapshot mapping), rather than placing direct note properties in visible table `order` lists. This is a read-model convention, not a claim that the Obsidian UI is technically immutable.

The Evidence Base likewise uses `_ro` formula mirrors for displayed metadata. No formula writes a note property or creates a new frontmatter field.

## 4. Application snapshot boundary

The Application Base maps Advisor `file.path` to the current Active Application Prep Set in:

`[[06-Comparisons/跨校与综合/申请适配与队列快照示例]]`

```text
SNAPSHOT_AS_OF = 2026-09-14
SNAPSHOT_ROLE = NONCANONICAL
SPRINT = 示例A-导师1
MAIN = 示范大学-林知行
BACKUP = 示例B-导师2
ACTIVE_SET_ROWS = 10
SPRINT_ROWS = 2
MAIN_ROWS = 5
BACKUP_ROWS = 3
TRUE_SAFETY = NOT_YET_PROVEN
BACKUP_GAP = OPEN
```

`SPRINT`, `MAIN`, and `BACKUP` are snapshot roles only. They are not written to Advisor frontmatter, are not rankings, and do not mean safe/guaranteed admission. The mapping is path-based to avoid ambiguous basename matches. If the Comparison changes, the current Comparison is authoritative and this formula mapping must be updated in the same read-model maintenance task.

## 5. View semantics

- Advisor `P1`, `准备联系`, `近期行动`, and `风险未闭合` views are browse/filter views only.
- Application `Active Set Snapshot`, `SPRINT + MAIN`, `BACKUP`, `准备联系（canonical）`, and `P1近期行动` views are non-canonical read views only.
- Evidence `Current` selects only explicit `currentness == "CURRENT"`; missing legacy `currentness` is not promoted.
- Evidence `2027 Admissions` selects only explicit `admission_cycle == "2027"`; the Base does not infer a cycle from prose.
- Evidence `最近30天` compares explicit `retrieved_at` with `today() - "30d"`, never file modification time.
- `准备联系` remains the canonical Advisor lifecycle value and never authorizes external contact.

## 6. Explicit non-goals and V2 gate

This pilot does not create `2027-Trigger.base`, `联系管理.base`, Research Group, Student, Publication, or School Bases. It does not alter Advisor, Evidence, Decision, Contact, Profile, or School files, scores, statuses, priorities, risk states, or application roles. Trigger and Contact Bases require demonstrated V1 usage value and, for Contact, a real-contact workflow need.
