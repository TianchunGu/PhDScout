---
type: system-spec
version: 1.3
updated: 2026-11-27
tags:
  - phdscout/system
  - phdscout/governance
---

# Governance V1.3 架构摘要

本文件概述 PhDScout 采用的 Governance V1.3 治理契约，具体字段与枚举以 [[99-System/数据模型与字段规范]] 与 [[99-System/Agent工作流]] 为唯一权威：

1. **Phase 1 — Independent Evidence Verification Contract**：对影响关键决策的 `HIGH_IMPACT_ONLY` claim 执行独立二次核验（先检索再比对 initial），记录四态 `CONFIRMED / CORRECTED / CONFLICT / UNRESOLVED`。
2. **Phase 2 — Repo-local Agent Skills**：所有领域研究与工作流拆分为 `.agents/skills/phdscout-*/SKILL.md`（HOW-only，不重复复制 canonical schema）。
3. **Phase 3 — Structured Identity Resolution V2**：在 Evidence 中以 `identity_ledger` 记录人级消歧，在 Advisor 中仅保留四字段 summary。
4. **Phase 4 — Adaptive Deep Dive V1**：每轮只围绕一个 decision-relevant gap 提问，保留审计 trace（不存思维链），显式记录 `stop_reason` 与 `remaining_gaps`。
5. **Phase 5 — Coverage + Discovery V1**：在 `regional-scan` 中区分 `DECLARED_SET` 与 `OPEN_WORLD`，禁止伪造开放世界总分母与持久化百分比。
6. **Phase 6 — Publication Research Engine V1**：`tools/publication-research/` 提供确定性本地语料解析、去重与比对，输出纳入 SYNTHESIS Evidence `publication_research` 审计块。
7. **Phase 7 — Contact / Feedback V1**：`09-Contacts/` 严格区分 `DRAFT` 与 `ACTUAL`，草稿不改变 Advisor 状态，外部发送须人工单独授权。
