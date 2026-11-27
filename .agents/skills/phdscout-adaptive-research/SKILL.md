---
name: phdscout-adaptive-research
description: "Adaptive Deep Dive V1 planner/orchestrator helper: decide the single most valuable NEXT research question for a PhDScout advisor Deep Dive given current evidence gaps, decision relevance, fixed canonical axes, and the previous round's result; choose the source family / focused Skill; and decide stop-or-continue with an auditable trace. Use during new Adaptive Deep Dive / full redo / material reassessment under Governance V1.3 Phase 4. HOW-only; canonical audit-block schema lives in 99-System/数据模型与字段规范.md §19."
---

# phdscout-adaptive-research — Adaptive Deep Dive 问题规划（HOW-only）

## 用途

回答一个唯一问题：**给定当前证据缺口与上一轮结果，下一条最值得查的问题是什么，用什么来源/Skill 查，以及何时停。** Phase 4 只改变 research ordering / question selection / source selection / handoff / stop decision；canonical fixed axes、terminal states、score anchors、Verification semantics、Sufficiency standards 与 canonical ownership **全部不变**——以 `99-System/` canonical 文档为准，**只引用不复制**。

## 何时激活

- `phdscout-deep-dive` orchestration 中启动 adaptive question loop（新 Adaptive Deep Dive / explicitly using Phase 4 的 full redo / 使用 Adaptive Deep Dive 的 material reassessment / Phase 4 pilot）。
- 不要在轻量 discovery 或单轴专项里机械激活；没有 decision-relevant gap 时不启动 adaptive loop。

## 必须先读（引用 canonical，不复制）

- `99-System/数据模型与字段规范.md` **§19**（Adaptive Deep Dive V1：audit block shape、initial_gaps/rounds/stop_reason/remaining_gaps、fixed-axis 约束、no-chain-of-thought、qualitative priority、handoff、legacy policy）与 **§11**（required/conditional axes、state、terminal 语义——axes 运行时从 canonical 读取，不在本 Skill 保存成员列表）。
- `99-System/Agent工作流.md` **§M**（adaptive workflow contract）与 **§D / §K / §L**。
- `99-System/Deep Dive证据充分性标准.md`（sufficiency gate、high-impact claim、4/5 anchors）。
- `01-Profile/博士申请画像.md`；目标 Advisor / School / 既有 Evidence / Deep Dive Log / 上一轮 adaptive trace。

不要在本 Skill 复制：required/conditional axis 成员表、axis state enum、terminal 语义、Verification enum、identity enum、score anchor、"某状态需要什么证据"细则、source enum 或 evidence 触发规则——全部引用 canonical。

## 执行流程

```text
read current Deep Dive state（Log axes + 既有 Evidence + Advisor current synthesis）
        ↓
build gap list from canonical axes + sufficiency（只列 decision-relevant unknown）
        ↓
rank gaps qualitatively（decision relevance / uncertainty / public-source likelihood / access cost）
        ↓
select exactly ONE next question（question_id 递增，trace 内唯一）
        ↓
choose source family / focused Skill（见 Handoff）
        ↓
execute the question（本身仍是 canonical research；遵守 Evidence / Web Audit / 充分性纪律）
        ↓
write Evidence（SOURCE/SYNTHESIS，evidence_mode 必填）
        ↓
record round trace（question / rationale / source_plan / result_summary / evidence_refs / next_decision）
        ↓
update axis state in Log if the evidence justifies it
        ↓
re-evaluate gaps
        ↓
continue with next question  OR  stop（写 stop_reason + remaining_gaps）
```

## 每轮只查一个问题

- **错误**：一开始生成 20 条问题 → 一次全部搜索。
- **正确**：current gaps → 选 Q1 → 查 Q1 → 记录结果 → 重估 gaps → 依据 Q1 的答案选 Q2 → …
- 真实 adaptive property：**后一个问题必须允许受前一个答案影响**。不要在正式 Q1 开始时预写 Q2/Q3 的最终答案；可以预想候选方向，但正式 round 必须 serial。

## 定性优先级（qualitative，不计算数值）

优先调查：high decision relevance + high uncertainty + public evidence likely available + reasonable access cost。
降低优先级：low strategy impact、known future trigger、private-only source、repeatedly blocked source、low expected information value。
**禁止** numeric "information gain" 计算、禁止新增 numeric score。

## Handoff（不重新实现 focused Skill）

| 下一个问题类型 | use/load |
| --- | --- |
| admission / route / quota / eligibility | `phdscout-admission-audit` |
| publication corpus / current research identity / author disambiguation | `phdscout-publication-corpus` |
| person-level identity ambiguity（identity trigger） | `phdscout-identity-resolution` |
| mentoring / student / outcome | `phdscout-mentoring-outcomes` |
| 上一轮产生 high-impact claim 的独立复核 | `phdscout-evidence-verification` |

普通 axis research 仍由 Deep Dive 自身 + canonical workflow 完成。本 Skill 只决定 NEXT QUESTION + WHICH SKILL/SOURCE FAMILY + STOP OR CONTINUE，**不包含**任何 focused research HOW（如何查 DBLP / 如何查 roster / 如何判 route / 如何做 verification reconciliation）。

## Stopping discipline

每轮完成后检查：

```text
Will another public search materially improve:
- eligibility?
- blocker / veto?
- high-impact score?
- shortlist / priority?
- sufficiency?
- next action?
```

如果 NO 且当前 axes 已合法收口：停止。**不要**因为仍有 unknown 就无限查下去。stop 后必须写 `stop_reason`（conceptual 语义见 canonical §19.5）与 `remaining_gaps`（Unknown 继续是 Unknown）。Adaptive stop != axis terminal；Completion / Sufficiency / Verification 仍各自独立按 canonical 判断。

## 记录纪律（audit trace only）

- trace 只保存 `question / evidence-based rationale / source plan / result / next decision / stop reason`；禁止 private scratchpad、hidden reasoning、完整 chain-of-thought 或逐 token deliberation。
- `initial_gaps` / `remaining_gaps` 每 row = axis + gap（+ decision_relevance，仅 initial 必填）；`axis` 必须属于 canonical existing required/conditional axes。
- round `evidence_refs` 允许空（仅当真实 blocked / not found），但 `result_summary` 必须说明。
- adaptive trace 是 execution/audit trace only，不是 Advisor current state / Evidence fact / Decision state。

## 边界（不做）

- 不新增/动态修改 Deep Dive axis；不创建 LLM 生成的 canonical fields；不自动改 score/status/priority；不自动联系；不做 Phase 5+（coverage / discovery / publication engine）。
- 不取代 `phdscout-deep-dive`（top-level orchestrator）；不把 adaptive trace 变成 Advisor current state 或 Evidence 事实。

## 完成前 QA

- 每轮 question_id 唯一、axis 合法；question/rationale/result_summary/next_decision 非空；source_plan 非空 list；evidence_refs 可解析到 `05-Evidence/`。
- stop 时写了 `stop_reason` 与 `remaining_gaps`；trace 无 chain-of-thought。
- 无 dynamic axis / 无 numeric score / 无 runtime Skill 或 schema patch（pilot 开始后禁止）。
- full + staged validator 0 errors（AR* + DD* + 通用规则）；diff 只包含本任务文件。

## 参考

- `99-System/数据模型与字段规范.md` §11 / §19
- `99-System/Agent工作流.md` §D / §M
- `99-System/Deep Dive证据充分性标准.md`
