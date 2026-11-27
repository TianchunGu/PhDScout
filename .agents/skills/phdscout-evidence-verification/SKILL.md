---
name: phdscout-evidence-verification
description: 'Execute Independent Evidence Verification for PhDScout high-impact claims (independent re-search, reconciliation, CORRECTED/CONFLICT/UNRESOLVED review). Use when a high-impact claim must be independently re-checked or when reviewing verification records on Deep Dive Logs. Execution layer for the V1.3 Phase 1 Verification Contract.'
---

# phdscout-evidence-verification — 高影响 claim 独立验证执行

## 用途

Independent Evidence Verification：对 high-impact claim 做独立二次复核、reconciliation、CORRECTED / CONFLICT / UNRESOLVED 审阅。本 Skill 是 V1.3 Phase 1 Verification Contract 的 **execution layer**；全部 enum 与语义以 canonical 文档为准，**不得在本文复制定义**。

## 何时激活

- 用户要求"独立复核某 funding/招生/培养 claim"。
- Deep Dive 中的 high-impact claim 独立验证子任务（被 phdscout-deep-dive use/load）。
- 审阅既有 Verification Log 的 reconciliation 记录。

不要用于：候选发现（→ phdscout-advisor-discovery）、招生制度专项核验（→ phdscout-admission-audit）、完整 Deep Dive 其余轴（→ phdscout-deep-dive）。

## 必须先读（引用 canonical，不复制）

- `99-System/数据模型与字段规范.md` **§17**（Verification Contract V1：schema、high-impact 语义、四态冻结、§17.4.1 confirm-the-unknown 禁令、legacy 政策）
- `99-System/Agent工作流.md` **§K**（独立 verifier 流程纪律）
- `99-System/Deep Dive证据充分性标准.md`（Completion/Sufficiency/Verification 三者分离）
- 独立取证阶段：仅接收原始 `claim_question`、目标对象与 required applicability/currentness scope；输入来自目标 Log 时也只提取这些内容，不预读 initial、来源提示或既有综合结论。
- reconciliation 阶段：完成并记录 independent result 后，再读取目标 Deep Dive Log 的 initial 与相关 Evidence。该顺序优先于通用“先读既有档案”要求（工作流 §K.2）。只审阅既有记录时可读取全文，但不得把记录审阅宣称为一次新的独立取证。

不要在 SKILL.md 重复整套 `CONFIRMED/CORRECTED/...` enum 定义。最多写：

```text
Use the frozen reconciliation enum and semantics from §17.4.
```

## Anti-confirmation-bias 流程（强制）

```text
claim_question
+
target entity
+
required applicability / currentness scope
        ↓
独立重新检索（不先读 initial 结论）
        ↓
记录 independent result（value + source_refs + search_scope + searched_at）
        ↓
完成独立取证后
        ↓
再与 initial claim 比较
        ↓
reconciliation
```

- **禁止**先读 initial answer 再围绕答案找支持材料。
- **confirm-the-unknown 禁止**：Verification status 描述原始事实 claim 的证据状态；`claim_question` 必须是原始事实问题（是否存在/是否具备/是否招生），查后未知不得改写为"该事实是否未知？"再当作已确认。详细语义引用 canonical `99-System/数据模型与字段规范.md` §17.4.1。

## Evidence-first 纪律

- 每个 reconciliation 状态的具体 Evidence 要求（哪一侧需要 non-empty 可解析 `source_refs`、哪一侧允许为空、需保留哪些 audit 字段）由 canonical §17.4–17.5 与 deterministic Validator（VER 规则族）冻结并机械执行；**本 Skill 不复制各状态的 source_refs 规则**。
- 不要求 initial 与 independent 引用两个不同 URL——"独立"指研究过程独立。

## 执行步骤

1. 确认 high-impact 核验范围，仅接收原始问题、目标对象与适用性/时效性范围，不接收 initial answer 或其来源提示。
2. 独立检索（官方优先：研究生院/学院官网/导师主页/官方项目库/论文原文/可靠索引）。
3. 记录 independent 块（含 search_scope、searched_at）。
4. 完成后才读取目标 Log 的 initial 与相关 Evidence → 按 canonical §17.4 冻结语义做 reconciliation。
5. 若修正会改变 Advisor current synthesis：按 `Evidence → Verification/Reconciliation → 更新 Advisor synthesis`；触发 status 变化则走 Decision 规则。
6. 复核结果写回 Log 的 `verification_contract`（audit record）；历史 initial/independent/conflict 保留，不覆盖。

## 边界（不做）

- 不为了凑齐 reconciliation 状态分布制造结果；不新增第五态 enum；不复制 Verification history 进 Advisor。
- 不做完整 publication corpus / Identity Resolution。

## 提交前 QA

- 运行 `tools/validate/` 的 VER 规则族校验（claim_id 唯一、impact、状态合法、source_refs 可解析、日期、各状态结构要求均由 deterministic Validator 机械检查），并引用 canonical §17 人工复核 reconciliation 语义。
- full + staged validator 0 errors；diff 只含本任务文件。

## 参考

- `99-System/数据模型与字段规范.md` §17
- `99-System/Agent工作流.md` §K
- `99-System/Deep Dive证据充分性标准.md`
