---
name: phdscout-deep-dive
description: 'Orchestrate a full PhDScout advisor Deep Dive (complete investigation, full redo, material reassessment, Tier 1 backfill, or an Adaptive Deep Dive under Governance V1.3 Phase 4). Use when a candidate warrants deep investigation beyond lightweight screening. Records the canonical execution baseline, runs the adaptive question loop when decision-relevant gaps exist, and delegates activated admission, publication, mentoring, identity and high-impact verification work to their focused skills.'
---

# phdscout-deep-dive — 完整 Deep Dive 编排

## 用途

完整深度调查 / full redo / material reassessment / Tier 1 backfill / Adaptive Deep Dive（Phase 4）。本 Skill 是 **orchestration execution view**；Completion Contract axes/state、Verification enum、typed ledger schema 与 Adaptive audit block 全部以 `99-System/` canonical 文档为准，**只引用不复制**。

## 何时激活

- 候选导师已过轻量初筛（来自 phdscout-advisor-discovery handoff），值得完整深查。
- 用户要求"完整重做某导师""material reassessment""定向 backfill"。

不要用于：候选发现（→ phdscout-advisor-discovery）、纯招生专项核验（→ phdscout-admission-audit）、纯 high-impact claim 复核（→ phdscout-evidence-verification）。

## 启动前置（必须）

先按 `AGENTS.md` §4.3 / `99-System/Agent工作流.md` §I 核对任务授权与 Operating Gate；discovery handoff 不自动授权启动，P2 扩张必须满足既有触发条件。明确获授权的具体任务按原范围执行，不重复索要同一授权。

在任何本轮研究/语义写操作发生前：

```bash
git rev-parse HEAD
```

把输出写入 Deep Dive Log 的 `baseline_head`。语义 = **本轮 Deep Dive 正式开始执行时的 repository HEAD（execution start HEAD）**，完整 40-character SHA；不是被复核历史 Log 的 baseline、不是 Evidence 建立时 commit、不是 POST_HEAD/push 后 HEAD。canonical semantic 见 `99-System/数据模型与字段规范.md` §11.0。

## 必须先读（引用 canonical，不复制）

- `99-System/数据模型与字段规范.md`：
  - §11 Deep Dive Completion Contract（required/conditional axes、axis state、terminal 语义）
  - §12 typed ledgers（admission/project/mentoring/publication/platform 触发条件与 shape）
  - §17 Verification Contract（high-impact claim、四态、VER 结构）
  - §18 Structured Identity Resolution V2（identity trigger → handoff phdscout-identity-resolution；不复制 schema）
  - §19 Adaptive Deep Dive V1（audit block；仅在启动 adaptive question loop 时）
- `99-System/Agent工作流.md`（canonical 跨 artifact 顺序；Deep Dive Completion Workflow §D；Independent Verification §K；Adaptive Deep Dive §M）
- `99-System/Deep Dive证据充分性标准.md`（axis sufficiency matrix、4/5 score anchors、full-text trigger、negative claim protocol、sufficiency gate）
- `01-Profile/博士申请画像.md`；目标学校/导师/方向既有档案与 Evidence

不要在 SKILL.md 复制以下内容：required axes 列表、conditional axes 触发条件、terminal state enum、Verification status enum、score anchors、typed ledger enum、adaptive block schema。需要时引用 canonical 章节号。

## Orchestration 流程

```text
preflight（读 Profile + 既有 artifacts）
        ↓
git rev-parse HEAD → baseline_head（写操作前）
        ↓
SOURCE research（官方优先，建立 Evidence）
        ↓
axis-relevant first-party subpage traversal（见下）
        ↓
typed ledgers（触发时才启用，放 SOURCE/SYNTHESIS Evidence）
        ↓
required + activated conditional axes（写入 Log）
        ↓
admission 子任务 → use/load phdscout-admission-audit
        ↓
research identity / publication 子任务 → use/load phdscout-publication-corpus
        ↓
identity 子任务（identity trigger 激活时）→ use/load phdscout-identity-resolution
        ↓
mentoring / students / outcomes 子任务 → use/load phdscout-mentoring-outcomes
        ↓
adaptive question loop（Phase 4；decision-relevant gaps 存在且经授权时 use/load
phdscout-adaptive-research，每轮一个问题、串行、依据上一轮答案决定下一轮）
        ↓
sufficiency gate（DEEP_DIVE_SUFFICIENCY_GATE，见充分性标准 §13）
        ↓
识别 high-impact claims
        ↓
独立验证子任务 → use/load phdscout-evidence-verification
        ↓
Advisor current synthesis 收口（score/status/priority 只在 Advisor）
        ↓
Decision（仅当 lifecycle/实质策略变化）
        ↓
Validator（full + staged）
        ↓
Git QA（精确 stage、diff 审计、commit）
```

## Adaptive question loop（Phase 4，激活时）

- 触发：本 Deep Dive 为 new Adaptive Deep Dive / explicitly using Phase 4 的 full redo / 使用 Adaptive Deep Dive 的 material reassessment / Phase 4 pilot，且存在 ≥1 个 decision-relevant gap。
- 行为：current gaps → 选一个最值钱的问题 → 查 → 写 Evidence → 记录 round → 重估 gaps → 依据上一轮答案选下一个问题（每轮一问，串行）→ 直到 legal stop。
- 不改变 required/conditional axes、terminal/state 语义、score anchors 或 Verification；adaptive 只决定 next question / source family / stop。
- 使用 `phdscout-adaptive-research`（planner helper）并按其 stopping discipline 收口；写 `adaptive_research_version` + `adaptive_research` audit block 到本 Log（canonical §19）。
- 注意：adaptive stop != axis terminal；COMPLETE 判定仍按 canonical §11，sufficiency 与 verification 独立进行。

## Axis-Relevant Subpage Traversal（必须，Wave 1 battle-test finding）

在任何 required axis 写 `NOT_FOUND / UNRESOLVED_AFTER_SEARCH / SCOPED_NEGATIVE` 之前，必须检查 target 的 **current first-party homepage 中与该 axis 直接相关的可发现子页**（faculty/个人主页的一级/二级导航；学院页/团队页同理）：

```text
mentoring           → students / 学生信息 / people / 培养（个人级，非仅团队页）
funding / projects  → projects / 科研项目
research identity   → publications / 论文成果 / research
admission           → 招生信息（与 phdscout-admission-audit 协同）
platform            → lab / facilities（如存在）
```

这是 traversal procedure（HOW），**不新增 canonical field/enum、不复制 axis state 语义或 score anchor**；"某状态需要什么证据"仍以 canonical §11/§12 与 Deep Dive 充分性标准为准。若子页被平台限流/封禁，按 canonical Web Audit fallback 记录（冷却重试、记录访问限制），不得把"页面打不开"写成"无此信息"。

不要把每个子流程全文复制进本 SKILL.md；按实际 axis/trigger use/load 对应 Skill，不要求每次机械调用全部子 Skill。

### Current Affiliation Conflict Handoff

当同一导师的人级身份已基本确认，但 current primary employment affiliation 在两个或多个当前官方页面之间冲突时，使用 Agent工作流 §L.5 的 **Bounded Official Affiliation Resolution**。这不是 `phdscout-identity-resolution` 的扩权：后者只处理 person-level identity ambiguity。

按 §L.5 的官方来源顺序做有界核验；第三方 profile 只作线索。报告 terms 是 non-canonical
workflow output，不写入 YAML/schema。若仍冲突，保留 UNKNOWN/UNRESOLVED，不选择看似更新的页面、不把 recruiting institution 当 employer、不猜 dual appointment。若强证据显示机构变化，停止并转既有 canonical migration / Decision discipline，不自动移动或重命名 Advisor。

## 完成纪律

- 每次完成后重新扫描 Advisor canonical YAML 并回到 Operating Gate；一个获授权的 P2 任务不自动串行启动下一位。
- **COMPLETE 判定必须依据 `99-System/数据模型与字段规范.md` §11 当前冻结的 terminal / non-terminal semantics**，机械核对全部 required + activated conditional axes 是否都达到合法终态；本 Skill 不保存状态成员列表（哪些允许/禁止 COMPLETE 由 canonical §11 实时定义，不以本文件为准）。
- COMPLETE ≠ everything known；axis terminal ≠ verification CONFIRMED。
- Unknown 保持 blank / 查后未知语义（见 canonical）；未找到 ≠ 没有。
- 状态变化必须新增 Decision（from/to status + 理由 + 关键 Evidence）；普通分数校正由 Evidence + Advisor + Log + Git 记录即可。

## 边界（不做）

- 不自动联系；不在编排内 inline 实现 Identity Resolution V2（identity trigger 激活时 use/load `phdscout-identity-resolution`，由该 Skill 写 Evidence identity_ledger 与 Advisor identity current summary 四字段，见 canonical §18）；不在编排内 inline 实现 adaptive 规划逻辑（use/load `phdscout-adaptive-research`，canonical §19）。Coverage / Discovery / Publication Engine 复用已有 Skill/工具入口，不在编排内重新实现，也不因能力存在自动扩张任务。
- 不把完整 ledgers/axes/Verification history/adaptive trace 复制进 Advisor（Advisor 只收简洁 synthesis）。

## 提交前 QA

- Log contract 与 Advisor `investigation_status` 一致；axes 未复制进 Advisor。
- Verification claims 结构合法（引用 §17 + phdscout-evidence-verification）；新 Evidence 有 `evidence_mode`。
- Adaptive Deep Dive 时：`adaptive_research_version` + `adaptive_research` block 符合 canonical §19（objective/initial_gaps/rounds/stop_reason/remaining_gaps；round question_id 唯一；axis 全为 canonical axes；无 chain-of-thought）；round evidence_refs 可解析到 `05-Evidence/`。
- full + staged validator 0 errors；diff 只含本任务文件。

## 参考

- `99-System/数据模型与字段规范.md` §11/§12/§17/§19
- `99-System/Agent工作流.md` §D/§K/§M
- `99-System/Deep Dive证据充分性标准.md`
- `.agents/skills/phdscout-adaptive-research/SKILL.md`（Phase 4 planner helper）
