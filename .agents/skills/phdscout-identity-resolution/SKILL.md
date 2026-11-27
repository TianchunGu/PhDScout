---
name: phdscout-identity-resolution
description: "Resolve a PhDScout advisor person-level identity across sources (official anchor, DBLP/ORCID/scholar profiles, name variants, homonym disambiguation) and record the identity_ledger Evidence plus the Advisor identity summary fields. Use when an identity trigger fires: romanized/alternate name variants affect corpus attribution, author disambiguation cannot exclude conflation, or the Deep Dive identity / author_disambiguation axis needs person-level resolution. Execution layer for the V1.3 Phase 3 Structured Identity Resolution V2."
---

# phdscout-identity-resolution — 人级身份消解执行

## 用途

Structured Identity Resolution V2 的 **execution view**：回答「Advisor 作为"人"的身份是否已消解」——canonical 姓名与异体/romanized 变体、外部身份记录（校方官方页、DBLP author profile、ORCID 等）指向的是同一人还是同名人（homonym）、跨机构历史如何关联。本 Skill 是 HOW-only；schema、resolution_status 四态、`candidate.system` / `candidate.match_state` enum、Evidence-first 门禁、migration 与 NON-GOALS 全部以 `99-System/数据模型与字段规范.md` §12.6 / §18 为准，**只引用不复制**。

## 何时激活（identity trigger 任一命中）

- Advisor 姓名存在多个 romanized / 异体变体，且会影响 publication corpus、research identity、Formal Area 或 strategy 的归因（常见于 `phdscout-publication-corpus` handoff）；
- 存在跨机构历史或与同名人碰撞风险，best-effort corpus 内 author disambiguation 无法闭合；
- Deep Dive 的 `identity` axis 或已激活 `author_disambiguation` conditional axis 出现人级歧义（由 `phdscout-deep-dive` handoff）；
- 需要一个明确的"此人是谁 / 该外部 profile 是否同一人"的 canonical 记录，供 publication / deep-dive / 后续复核复用。

不要用于：完整 publication corpus 构建（→ `phdscout-publication-corpus`）、招生制度核验（→ `phdscout-admission-audit`）、纯 metadata 查证（直接建 SOURCE Evidence 即可，不启动 identity_ledger）。corpus 内常规 author attribution 消歧留在 publication-corpus；只有上升到人级身份问题时才 handoff 到本 Skill。

## 必须先读（引用 canonical，不复制）

- `99-System/数据模型与字段规范.md` **§12.6**（identity_ledger shape 与触发）与 **§18**（18.1–18.8：四态语义、match_state、Evidence-first 门禁、NON-GOALS、migration）
- `99-System/Agent工作流.md` **§L**（identity resolution 触发与收口纪律）
- `99-System/Governance-V1.3-Roadmap.md` §3.2（Phase 3 scope freeze）
- `01-Profile/博士申请画像.md`、目标 Advisor / School / 既有 Evidence / publication corpus 与 Deep Dive Log

不要在 SKILL.md 复制 identity_ledger required-keys 成员列表、四态 / `system` / `match_state` 的完整 enum 成员表、或"某状态需要什么证据"的细则（RESOLVED 需要哪些 source_refs、CONFLICTED/EXCLUDED 何时必须 note 等）——执行时读 canonical §12.6 / §18，机械部分由 IDR validator 检查。

## 执行流程

```text
identity trigger 确认（记录命中哪一条）
        ↓
读 Profile + Advisor + 既有 Evidence / corpus / Log
        ↓
官方锚点 SOURCE Evidence（校方官方教师页 / 官方目录 / 个人官方主页）
        ↓
逐外部候选独立核验（DBLP / scholar / publisher / 机构仓库…）→ 必要时各建 SOURCE Evidence
        ↓
整合 SYNTHESIS identity Evidence（identity_ledger，逐 row 判 match_state + note + source_refs）
        ↓
Advisor 四字段 current summary（`identity_resolution_status` / `identity_checked_at` / `identity_summary` / `identity_evidence`）
        ↓
high-impact（改变申请判断的归因结论）→ use/load phdscout-evidence-verification
        ↓
Validator（full + staged，IDR 规则族）+ Git QA
```

## 关键纪律

- **官方优先**：校方官方页 / 官方目录是锚点；DBLP / ORCID / scholar / publisher 等外部索引作候选来源核验，索引条目本身不自动等于真相。
- **source-local 标识不升级**：`system_id`（DBLP PID / ORCID iD 等）只允许出现在 Evidence `identity_ledger.candidates[].system_id`；Advisor 禁止保存 `identity_ledger` / `external_ids`（§18 NON-GOALS，机械性由 IDR validator 检查）。
- **每条纳入 / 排除都可追溯**：判为同一人的纳入项与排除的 false positives 都要有依据；逐候选按 canonical §18.4 / §18.6 核对 note 与来源要求。
- **禁止伪造 RESOLVED**：仅姓名一致或索引命中不足以确认身份；strong claim 必须通过 canonical §18.3 / §18.6 的状态语义与 Evidence-first 门禁。证据不足时按该规范保留不确定性，不为了收口强行确认。
- **只解决人级身份**：不评估研究方向 / 是否值得申请（属 Deep Dive axes），不改变 Deep Dive completion semantics，不新增 axis，不与 `identity` required axis 混淆。

## 输出

- 官方锚点 SOURCE Evidence（必要时）+ 外部候选核验 SOURCE Evidence + 整合 SYNTHESIS identity Evidence（含 `identity_ledger`）；逐 row 的来源追溯严格执行 canonical §10 / §18.6。
- Advisor 四个 identity current summary 字段（`identity_resolution_status` / `identity_checked_at` / `identity_summary` / `identity_evidence`）；写入前逐项核对 canonical §3 / §18.6–18.7 的来源绑定、状态一致性与日期要求，不在本 Skill 复制状态特定门槛。
- 若 identity 结论会实质改变申请判断（如把某外部 corpus 排除 / 纳入归因），按 canonical §18.5 走 high-impact 路径 use/load `phdscout-evidence-verification`

## 完成前 QA

- 记录了命中哪条 identity trigger；官方锚点与逐候选核验均可追溯；note 与状态匹配（canonical §18.4）。
- identity Evidence 的 `identity_ledger` 结构符合 canonical §12.6（required keys、enum、ISO date、source_refs）；Advisor 四字段只写 current 结论，不复制 ledger rows / system_id。
- 无伪造 RESOLVED；无 Advisor `external_ids` / `identity_ledger` 容器。
- full + staged validator 0 errors（IDR 规则族 + 通用规则）；diff 只包含本任务文件。

## 参考

- `99-System/数据模型与字段规范.md` §3 / §12.6 / §18
- `99-System/Agent工作流.md` §L
- `99-System/Governance-V1.3-Roadmap.md` §3.2
- `99-System/Deep Dive证据充分性标准.md` §6.1
