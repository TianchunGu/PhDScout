---
type: system-spec
version: 1.0
updated: 2026-11-15
tags:
  - phdscout/system
  - phdscout/skills
  - phdscout/identity
---

# Agent Skills Architecture（V1.3）

## 0. 目的与边界

本文件定义 PhDScout 的 repo-local Agent Skills 架构。目标：把不断增大的 Agent 操作说明拆分为**模块化、按任务加载**的执行视图（Skills），同时保持现有 Governance / canonical schema **完全不变**。

```text
SKILLS_DO_NOT_OWN_CANONICAL_STATE
SKILLS_DO_NOT_DEFINE_CANONICAL_SCHEMA
SKILLS_DO_NOT_DEFINE_NEW_ENUMS
SKILLS_DO_NOT_REPLACE_99_SYSTEM
```

## 1. Ownership（分层）

```text
AGENTS.md
= repo-level constitution / mandatory invariants / routing

99-System/数据模型与字段规范.md
= canonical schema + enums + ownership（唯一 canonical）

99-System/Agent工作流.md
= canonical cross-artifact workflow contract（何时触发、如何收口）

SKILL.md（.agents/skills/<name>/）
= task-local execution procedure（HOW only）
```

Skill 可以定义：何时激活、先读什么、执行顺序、调用哪个现有工具/子 Skill、写入哪些 artifact、提交前跑什么 QA、完成后报告什么。Skill **不得**重新定义：status/priority/doctoral_supervisor/Verification status/Deep Dive axes/Evidence mode/typed ledger enum、score anchors、currentness、Decision semantics、canonical ownership——一律引用 `99-System/` canonical 文档。

> **No second copy of frozen rules（V1.3 Phase 2 Wave 1 Hardening）**：Skill 可以提及字段名、引用 canonical 章节、把 enum 术语用于 activation cue 或纪律说明（如"不得自动确认未知"），但**不得维护任何冻结 enum 的成员列表第二副本、状态特定语义（如某状态需要几个 source_refs、哪些状态允许某终态）、或 score anchor 定义**。需要状态语义时写"使用 canonical §X 冻结的对应语义"，并指向 `99-System/数据模型与字段规范.md` 等 canonical 文档。判定某 Skill 是否 drift 属 Agent/QA review，不用 brittle 关键词 regex。

## 2. 存放路径与最小标准

- 唯一路径：`.agents/skills/<skill-name>/SKILL.md`。禁止创建 `skills/`、`.agent/skills/`、`.codex/skills/`、`.claude/skills/` 第二套路径。
- frontmatter 最少要求 `name` + `description`；name 必须与目录名一致（小写 slug）。
- SKILL.md 保持 lean（约 50–150 行）；过长内容拆 `references/`。渐进披露：启动只加载 metadata → 匹配任务后加载 SKILL.md → 需要时再读 canonical repo docs。

## 3. Drift rule

```text
如果 Skill 与 canonical 99-System 文档冲突：
canonical 99-System wins.
Skill 必须修正，不得为了 Skill 修改 canonical rule，
除非任务本身明确是 Governance migration。
```

## 4. Migration policy

```text
incremental
no mass rewrite
no automatic legacy migration
```

Phase 2 Wave 1 建立四个 active Skill；Wave 2 scope 冻结为两个 research Skill（历史 scope 与 status 见 §10）。除本文件 Active Skills 表列出的 Skill 外，不创建额外 Skill：Phase 3 授权新增 `phdscout-identity-resolution`（见 §11）；Phase 4 授权新增 `phdscout-adaptive-research`（见 §12）；后续能力按各节已授权范围执行，不提前实现未来 Skill。2026-10-18 用户批准新增 `phdscout-xiaohongshu-reputation`，仅为既有 ARS 的联系前小红书检索 execution view，不新增 canonical owner 或 schema，也不授权真实浏览器访问。

## 5. Activation / routing

```text
task intent
→ skill（见 AGENTS.md §5 任务路由与专项规范）
→ canonical references（99-System/）
→ execution
→ validator（tools/validate/）
```

公共读取约定（2026-11-14）：`AGENTS.md` §2.1 适用于所有 repo-local Skills。Skill 的“必须先读/按序、不跳步”列出资料依赖和前置顺序，不要求每次通读所有引用文件；须读取命中任务的章节及其共通约束、触发条件、例外和必要依赖，不得只看标题或凭记忆填写字段。已在当前任务读取且未变更、仍在上下文的资料可复用；出现新对象、规则变更、冲突或上下文缺失时补读。此约定不减少 Skill 指定的核验门禁，也不减少完整 Deep Dive 的 required/activated axes。

独立 verifier 的取证顺序遵循工作流 §K.2，优先于通用既有资料读取：先只接收原始问题、目标对象及适用性/时效性范围，独立记录结果后再读取 initial 与相关 Evidence。Skill handoff 只指明执行入口，不自动扩大任务或启动 Deep Dive；启动与完成后的下一步均须遵守 `AGENTS.md` §4.3 / 工作流 §I 的 Operating Gate。

根文件保持约束与路由，完整 schema/枚举/contract 继续由各 canonical owner 持有。阶段性授权、pilot 限制和结果按发生日期与任务范围读取；历史开发状态不成为当前 Advisor/Contact 事实，也不覆盖用户后续明确授权。治理调整只同步受影响入口，不批量迁移业务档案。

## 6. Skills 不承载数据

`.agents/skills/` 只保存 reusable instructions：

```text
NO YAML state stored under .agents/skills/
NO advisor data / evidence data / cached research / task progress state
```

## 7. 与 Validator 的关系

`tools/validate/` 对 `.agents/skills/*/SKILL.md` 做**最小结构校验**（SKILL 规则族：SKILL.md 存在、name 存在、name==目录名、description 非空、frontmatter 可解析；超长仅 WARNING）。Validator **不**做语义判断（Skill 是否复制 enum、语言是否合规、是否真遵守 canonical doc）——这些属于 Agent/QA review，不做 brittle regex。

## 8. Active Skills 与 Handoff

| Skill | 激活意图 | Handoff |
| --- | --- | --- |
| `phdscout-coverage` | Phase 5 Coverage + Discovery V1：WHERE to search next / WHAT scope covered / WHAT remains / WHEN to stop（regional coverage audit & residual discovery targeting） | 选择 residual unit 后 handoff phdscout-advisor-discovery（locked unit/scope）；不重复 discovery HOW |
| `phdscout-advisor-discovery` | 候选发现/学校扩散/地区扫描/轻量初筛 / coverage-handoff unit discovery | → phdscout-deep-dive；由 coverage 调用时只完成 locked scope discovery |
| `phdscout-admission-audit` | 博士 route/目标周期招生/博导资格/quota/门槛 | 被 deep-dive 调用 |
| `phdscout-application-trigger` | 真实 applicant / institution / advisor / time trigger 的最小影响集复核与 canonical-owner routing | → phdscout-admission-audit / phdscout-deep-dive / phdscout-identity-resolution / phdscout-contact-preflight；不自动 eligibility 或外联 |
| `phdscout-deep-dive` | 完整 Deep Dive / full redo / material reassessment / Adaptive Deep Dive（编排） | 按 axis/trigger use/load focused Skills；adaptive question loop use/load phdscout-adaptive-research |
| `phdscout-adaptive-research` | Adaptive Deep Dive 下一条最有价值问题的选择 / source family / stop-or-continue（Phase 4 planner helper） | 被 deep-dive 调用；按问题类型 handoff admission-audit / publication-corpus / identity-resolution / mentoring-outcomes / evidence-verification；普通 axis research 留在 deep-dive 自身 |
| `phdscout-evidence-verification` | high-impact claim 独立复核 / reconciliation | 被 deep-dive 调用 |
| `phdscout-xiaohongshu-reputation` | 用户指定拟联系导师的小红书评价/学生体验检索（单导师有界） | 只读采集与本地归档 → 用户阅读摘要；匿名信号沿用既有 ARS；不自动评分/状态变化/联系。单独请求草稿才 handoff contact-preflight |
| `phdscout-publication-corpus` | publication corpus / research identity /代表性论文 / author disambiguation | research/publication axis 触发时被 deep-dive 调用；identity trigger 上升人级身份问题时 handoff phdscout-identity-resolution |
| `phdscout-identity-resolution` | 人级身份消解（name variants / homonym / 外部 profile 是否同一人；identity trigger） | identity trigger 激活时被 deep-dive / publication-corpus 调用或独立激活；→ 写 Evidence identity_ledger + Advisor identity current summary 四字段（status / checked_at / summary / evidence）；high-impact 归因结论 → phdscout-evidence-verification |
| `phdscout-mentoring-outcomes` | mentoring / student roster / targeted named-person → target-Advisor relation closure（AMP 一作等具名人物定向闭合，含 ORCID identity gate；references/targeted-person-relation-closure.md）/ graduation & outcomes / Mentoring Ledger / **historically admitted-student entry profile**（录取学生入学前画像，OBSERVED；references/admitted-student-entry-profile.md） | mentoring axis 触发时被 deep-dive 调用；targeted person relation closure 与 admitted-student entry profile 均为同 Skill 内执行模式（不新增 canonical owner、不建新顶层 Skill） |

Deep Dive orchestration：

```text
phdscout-deep-dive
  ├─ phdscout-adaptive-research（Phase 4 adaptive question loop 激活时）
  │    └─ 按问题类型 handoff 到 focused Skills
  ├─ phdscout-admission-audit
  ├─ phdscout-publication-corpus
  ├─ phdscout-identity-resolution（identity trigger 激活时）
  ├─ phdscout-mentoring-outcomes
  └─ phdscout-evidence-verification
```

这表示可用的 focused handoff，不表示每次机械调用全部 Skill。Discovery 继续轻量；完整 publication / mentoring 调查只在目标进入 Deep Dive 且相应 axis/trigger 激活后执行。`phdscout-adaptive-research` 只决定 next question / source family / stop，不包含任何 focused research HOW（不复制 canonical enum / schema）。

Wave 2 scope 只允许两个新 Skill（历史冻结，见 §10；Wave 2 期间未创建第三个 Skill、未提前实现 Phase 3 schema）。Phase 3 授权新增 `phdscout-identity-resolution`（Structured Identity Resolution V2 的 execution view，见 §11；canonical schema 与 Advisor identity current summary 四字段见 `99-System/数据模型与字段规范.md` §3 / §12.6 / §18）。Phase 4 授权新增 `phdscout-adaptive-research`（Adaptive Deep Dive V1 的 planner/orchestrator helper，见 §12；canonical audit block 见数据模型 §19）。Phase 5 授权新增 `phdscout-coverage`（Coverage + Discovery V1 的 coverage planner，见 §13；canonical coverage audit contract 见数据模型 §20）。Phase 7 授权新增两个 **HOW-only contact Skills**（见 §15；canonical Contact / Feedback V1 见数据模型 §22）：

| Skill | 激活意图 | 产出 / Handoff |
| --- | --- | --- |
| `phdscout-contact-preflight` | 准备 outreach / draft 首封联系邮件 / follow-up draft / contact preflight pilot（Advisor status=准备联系 或既有 contact 后） | 唯一 `record_state: DRAFT` Contact（含 Preflight + Draft + Send Gate）；绝不发送、不改 Advisor status、不建 Decision |
| `phdscout-contact-feedback` | 只在 user 提供真实回复 / meeting notes / phone notes / WeChat conversation 时运行 | ACTUAL Contact 记录；material fact → SOURCE Evidence（导师直接回复, A-）→ synthesis/ledger；status/strategy 变化仍由 Decision 记录；不 simulate |

这些是可用 focused handoff，不表示每次机械调用全部 Skill。Discovery 继续轻量；完整 publication / mentoring 调查只在目标进入 Deep Dive 且相应 axis/trigger 激活后执行。`phdscout-adaptive-research` 只决定 next question / source family / stop，不包含任何 focused research HOW（不复制 canonical enum / schema）。Coverage 与 Discovery 职责分离保持：coverage Skill 只决定 WHERE NEXT / scope accounting / stop，不包含 focused discovery HOW；advisor-discovery 只在该 unit 内做 lightweight discovery，不选择下一个区域。Contact Skills 是 Phase 7 独立层：不改变 Deep Dive / publication / coverage 职责；preflight 只在用户请求时激活（不自动联系、不批量起草）。

## 9. Wave 1 Battle-Test Status（2026-09-02，含 Verification Repair + Mentoring Closure）

四个 active Skill 已通过一次真实 Deep Dive（西北大学-汤战勇，见 [[08-Logs/西北大学/汤战勇/2026-09-02_西北大学_汤战勇_Deep_Dive]]）端到端验证：

- `phdscout-advisor-discovery`：PASS——从 P2 incomplete 池按 Operating Gate + 信息收益选出唯一 target，无 over-expansion；
- `phdscout-deep-dive`：PASS（含 mentoring traversal HOW 补强）——完整 orchestration；baseline_head 按 §11.0 语义于首个语义写操作前记录；axes/state 实时从 canonical §11 读取，无 Skill 内 enum 记忆。外部复审发现初次 battle test 未遍历 faculty 个人主页"学生信息"子页（mentoring axis 漏检）→ root cause = EXECUTION_MISS + SKILL_GAP（Skill 无 axis-relevant subpage traversal HOW 指导）；已在本 Skill 增加最小 traversal procedure（见 SKILL.md "Axis-Relevant Subpage Traversal"），不复制 canonical enum/score anchor；
- `phdscout-admission-audit`：PASS——admission 轴专项执行；2025/2026 官方目录 zip 双周期下载解析；reference cycle 未外推 target cycle（残余 status-specific 语义句已在 Final Micro-QA 清除，见 SKILL.md 提交前 QA）；
- `phdscout-evidence-verification`：PARTIAL → PASS（repair 后）——执行框架可用，但初次 reconciliation 暴露 Verification scope/currentness/compound-claim 语义缺陷（v2-c1 用 2025 支撑 2026、v2-c2 用历史新闻闭合 current、v2-c4 将 grant 关联等同于 PI 主持 + "五年期"错误推断），经 Verification Repair（同周期/current 独立复核、compound claim 拆分、NSFC 官方规则修正）后重新审计通过。缺陷属执行语义而非 Skill 指令缺陷；执行者需严格遵循"同一 claim_question + 同一 applicability/currentness scope"原则。

Battle-test history（不抹除）：Initial battle test → Verification defects → Verification Repair → 外部复审发现 mentoring 学生子页遍历遗漏 → **Mentoring Closure**（官方个人博士生 roster 5 unique 逐人核验，mentoring axis UNRESOLVED_AFTER_SEARCH → SUPPORTED，score 40 → 46）→ Final state。Skill 语义正确性仍属 Agent/QA review 范畴，结构由 SKILL validator 覆盖。

## 10. Wave 2 Final Status（2026-09-02）

```text
PHASE_2_WAVE_2_SCOPE_FROZEN = YES
WAVE_2_ACTIVE_SKILLS_TARGET = exactly 2
STATIC_IMPLEMENTATION = COMPLETE
IMPLEMENTATION_EXACT_HEAD_CI = PASS
REAL_BATTLE_TEST = PASS（[Pilot Advisor]；exactly one Advisor）
NEW_SKILLS_BATTLE_TEST = 2/2 PASS
RUNTIME_SKILL_PATCH_AFTER_BATTLE_START = FORBIDDEN
RUNTIME_SKILL_PATCH = NO
PHASE_2_WAVE_2_IMPLEMENTED = YES
PHASE_2_WAVE_2_BATTLE_TESTED = YES
NEXT_PHASE_AUTHORIZATION = READY_FOR_PHASE_3（以 battle-test exact-head CI success 为最终门禁）
```

- `phdscout-publication-corpus`：HOW-only source discovery、corpus window、best-effort author disambiguation、material paper-type/full-text checks 与 research identity synthesis；source-local identifier 不升级为 Phase 3 canonical identity schema。
- `phdscout-mentoring-outcomes`：HOW-only 个人主页 mentoring 子页遍历、roster completeness、保守 relation attribution、graduation/outcome 查证与 Mentoring Ledger evidence preparation。
- `phdscout-mentoring-outcomes` 新增第二个 references：`admitted-student-entry-profile.md`（2026-09-14）——录取学生**入学前**画像调查 HOW：relation gate、ENTRY_CUTOFF、pre/post admission 分离、internal/external pipeline 分离、denominator 纪律、missingness 与 user comparison 边界。**FORMAL RULE OWNER 仍为 `phdscout-admission-audit`**，该 reference 不复制 Admission Ledger schema，不把 observed profile 反写为硬要求，不改 score/status/priority。
- 两者均只写入/更新现有 canonical artifacts；不持有 task state，不复制 enum、axis state、Verification semantics 或 score anchors。
- Static validator 由现有通用 Skill discovery 自动覆盖；只增加两个 valid-skill regression case，不增加 brittle semantic regex。
- `phdscout-publication-corpus`：PASS——对[Pilot Advisor]完成 DBLP/ORCID/出版社与机构仓储的 corpus 构建、作者消歧、recent-window 统计及 material paper 类型/全文复核；形成“AI + 系统安全 + 轨道/关键基础设施智能化”的 current identity，并明确 GPU/HPC 非连续主线，没有把 PID/ORCID 升格为 Advisor canonical identity 字段。
- `phdscout-mentoring-outcomes`：PASS——遍历个人页、师资页、站内学生/答辩/学位/去向入口并执行保守归因；未取得个人博士 roster/PRIMARY 或 SHARED 指导关系/outcome，且正确排除赵金伟页面的实验室去向，结论保持 `UNRESOLVED_AFTER_SEARCH`、score 留空、未触发 Mentoring Ledger。
- 4 个 Wave 1 Skill 同步按真实职责执行：discovery 只选出该唯一 P2 target；deep-dive 编排并按 execution-start HEAD 记录 `baseline_head`；admission-audit 保持 2026 reference 与 2027 target、数学与计算机 route 的 applicability 边界；evidence-verification 对 5 个 high-impact claim 完成 3 CONFIRMED + 2 UNRESOLVED reconciliation。
- Completion / Sufficiency / Verification 各自收口；全部 required/activated axes 达到 canonical 合法终态，未知没有被强行确认。无 blocking Skill defect、无 canonical drift、无 runtime Skill patch、无第二 Advisor。
- Battle-test commit 的 `READY_FOR_PHASE_3` 只在该 exact HEAD CI success 后最终生效；本任务没有实施 Phase 3。

## 11. Phase 3 Status（Structured Identity Resolution V2，2026-09-03）

```text
PHASE_3_SCOPE_FROZEN = YES（scope freeze / NON-GOALS 见 99-System/Governance-V1.3-Roadmap.md §3.2）
STATIC_IMPLEMENTATION = PASS
PHASE_3_IMPLEMENTED = YES
REAL_PILOT = PASS（2026-09-03 浙江大学-王总辉，exactly one real Advisor，结果 PROVISIONAL）
PHASE_3_PILOTED = YES
FINAL_SEMANTIC_CLOSURE = PASS（P3-F1…F9，2026-09-03；identity_checked_at 四字段 additive hardening）
PHASE_3_FORMALLY_CLOSED = YES
PHASE3_RUNTIME_SKILL_PATCH = NO
PHASE3_POST_PILOT_HARDENING = YES
NEXT_PHASE_AUTHORIZATION = READY_FOR_PHASE_4（closure commit exact-head CI success 后生效）
```

- 新增 active Skill：`phdscout-identity-resolution`——identity trigger（姓名多变体影响归因 / homonym conflation 无法闭合 / 需要 canonical"此人是谁"记录）激活时被 `phdscout-publication-corpus` / `phdscout-deep-dive` handoff，或独立执行。HOW-only：identity_ledger、四态 resolution_status、`candidate.system` / `candidate.match_state` enum、Evidence-first 门禁与 NON-GOALS 全部引用 canonical `99-System/数据模型与字段规范.md` §12.6 / §18，不在 Skill 内复制成员表或状态细则。
- 该 Skill 不持有 canonical state：身份事实只存于 Evidence identity Evidence（SOURCE 锚点 / 候选核验 / SYNTHESIS identity_ledger）；Advisor 只收 §3 四个 identity current summary 字段（`identity_resolution_status` / `identity_checked_at` / `identity_summary` / `identity_evidence`）；禁止 Advisor `external_ids` / `identity_ledger` 容器与 provider-specific ID 字段（source-local `system_id` 不升级为 Advisor canonical field）。
- 结构化 schema 位于数据模型 §3 / §12.6 / §18；机械校验由 IDR 规则族（`tools/validate/phdscout_validate/identity_resolution.py`）执行；模板 identity 四字段 blank，Advisor 无 identity 字段合法（IDR validator 静默，TARGETED + TOUCH_ON_WRITE）。
- Validator 只检查结构（required keys / enum / ISO date / source_refs 可解析 / SYNTHESIS 追溯 / `identity_checked_at` 与最新 ledger `assessed_at` 一致性 / 跨 artifact 一致性）；"是否真的独立跨源核验"属 Agent procedure / audit responsibility，不伪装成机械可证。
- Pilot 后 post-pilot hardening（非 runtime patch）：P3-F2 将 Advisor identity summary 由三字段正式调整为四字段（新增 `identity_checked_at`），P3-F5 扩展 provider-ID exact-field guard，P3-F6 以两份 publisher SOURCE Evidence 强化 EXCLUDED rows，P3-F7 identity SYNTHESIS reliability A-→B；无 Skill 语义漂移。

## 12. Phase 4 Status（Adaptive Deep Dive V1，2026-09-03）

```text
PHASE_4_SCOPE_FROZEN = YES（scope freeze / NON-GOALS 见 99-System/Governance-V1.3-Roadmap.md §3.3）
PHASE_4_NAME = Adaptive Deep Dive V1
STATIC_IMPLEMENTATION = PASS（exact-head CI success = run 33673871607, head 046abec7）
PHASE_4_IMPLEMENTED = YES
REAL_PILOT = PASS（2026-09-03 [Pilot Advisor A]，exactly one real Advisor；3 serial rounds，无 blocking defect；pilot commit exact-head CI success = run 33675367874, head 0a346788）
PHASE_4_PILOTED = YES
FINAL_SEMANTIC_CLOSURE = PASS（2026-09-03：Q1 排他性机制 overclaim 修正 + Q1 admission handoff execution miss 记录[ROOT_CAUSE=EXECUTION_MISS] + phdscout-admission-audit use/load 复核 + graduation currentness micro-hardening；无 Skill/schema/validator patch）
PHASE_4_FORMALLY_CLOSED = YES（以 closure commit remote exact-head CI success 为最终生效门禁）
RUNTIME_ADAPTIVE_SKILL_PATCH = NO
RUNTIME_ADAPTIVE_SCHEMA_PATCH = NO
NEXT_PHASE_AUTHORIZATION = READY_FOR_PHASE_5（用户本轮已授权；closure commit remote exact-head CI success 后生效）
```

- 新增 active Skill：`phdscout-adaptive-research`——Adaptive Deep Dive V1 的 planner/orchestrator helper：根据当前证据缺口 + 决策相关性 + 上一轮搜索结果，选择下一条最有价值的问题、来源族 / focused Skill，并决定 stop-or-continue。HOW-only：canonical audit block schema 见数据模型 §19，Skill 不复制 axis/enum/score anchor/Verification/identity 成员表或状态细则。
- 该 Skill 不持有 canonical state：adaptive trace 只作为 execution/audit trace 存在于 Deep Dive Log（`adaptive_research_version` + `adaptive_research`，`canonical_state: false` 的 Log 完全合适），不是 Advisor current state / Evidence fact / Decision state。
- 核心纪律：每轮只查一个问题；后一个问题必须允许受前一个答案影响；fixed canonical axes 不变（NO NEW AXIS / NO DYNAMIC AXIS）；qualitative question priority（不计算 numeric information gain）；stopping discipline 防"research forever"；不存 chain-of-thought。
- 机械校验由 AR 规则族（`tools/validate/phdscout_validate/adaptive_research.py`）执行：只做 structure/invariant（block shape、version==1、required keys、question_id 唯一、axis ∈ canonical axes、source_plan / evidence_refs / gaps 形状、evidence_refs 可解析）；无 semantic/keyword 规则。legacy Deep Dive Log 无 adaptive block 仍合法（NO MASS MIGRATION）。
- `phdscout-deep-dive` 保持 top-level orchestrator；Adaptive Skill 只做 what-next / which-skill / stop，不取代 deep-dive，也不重新实现任何 focused research Skill（handoff 见 §8 表）。

## 13. Phase 5 Status（Coverage + Discovery V1，2026-09-03）

```text
PHASE_5_SCOPE_FROZEN = YES（scope freeze / NON-GOALS 见 99-System/Governance-V1.3-Roadmap.md §3.4）
PHASE_5_NAME = Coverage + Discovery V1
PHASE_5_STATIC_IMPLEMENTATION = PASS（exact-head CI success = run 33722138606, head 336b322）
PHASE_5_IMPLEMENTED = YES
PHASE_5_REAL_PILOT = PASS（2026-09-03 浙江省高校初筛 DECLARED_SET coverage/discovery pilot：13/13 units COVERED、exactly one residual wave[中国计量大学]、NEW_ADVISORS=NONE；pilot commit remote exact-head CI success = run 33722706322, head d2833bf）
PHASE_5_PILOTED = YES（同上 run 已核验）
PHASE_5_FINAL_SEMANTIC_CLOSURE = PASS（2026-09-03：assessed_at currentness anchor + Zhejiang protocol-COVERED alignment + Roadmap pilot CI finalize + reliability micro-QA；无 runtime patch）
PHASE_5_FORMALLY_CLOSED = YES（以 closure commit remote exact-head CI success 为最终生效门禁）
```

- 新增 active Skill：`phdscout-coverage`——Phase 5 Coverage + Discovery V1 的 coverage planner：根据 Profile/priorities/既有 regional scans 识别 coverage gap、锁定 exactly one target regional scan、分类 universe（DECLARED_SET / OPEN_WORLD）、建立/更新 coverage audit（canonical 数据模型 §20）、选择最高价值 residual unit、handoff phdscout-advisor-discovery、更新 unit state / residuals / stop_reason / discovery_status。HOW-only：不复制 coverage enum / schema 第二副本，不包含 focused discovery HOW。
- Coverage 不持有 canonical current state：coverage audit contract 只作为 optional generic audit block 存在于 `type: regional-scan`；Advisor/Evidence/Decision 的 current state 唯一 owner 不变。`discovery_status` 语义（§5.1）不变；`COVERED != exhaustive`、OPEN_WORLD 无 denominator。
- 机械校验由 COV 规则族（`tools/validate/phdscout_validate/coverage.py`）执行：只做 structure/invariant（version==1、block mapping、universe_kind、universe_description、search_protocol、units 形状与 unique unit_name、coverage_state ∈ canonical six、school/advisor/evidence refs 解析、evidence-by-state、DECLARED_SET COMPLETE guard、forbidden persisted percentage keys）；无 semantic/keyword 规则。legacy regional-scan 无 coverage audit 仍合法（NO MASS MIGRATION）。
- Read-only coverage report：`tools/validate/coverage_report.py`（OFFLINE / NO NETWORK / NO FILE WRITES；DECLARED_SET 只输出 DECLARED_SCOPE_COVERAGE fraction，OPEN_WORLD 输出 N/A）。

## 14. Phase 6 Status（Publication Research Engine V1，2026-09-03）

```text
PHASE_6_SCOPE_FROZEN = YES（scope freeze / NON-GOALS 见 99-System/Governance-V1.3-Roadmap.md §3.5）
PHASE_6_NAME = Publication Research Engine V1
PHASE_6_STATIC_IMPLEMENTATION = PASS（exact-head CI success = run 33726463632, head fb54aa0）
PHASE_6_IMPLEMENTED = YES
PHASE_6_REAL_PILOT = PASS（2026-09-03 [Pilot Advisor B] DBLP corpus pilot：window 2022-2026 = 13 records[attributed 12 / ambiguous 1 / excluded 0]，engine deterministic + read-only compare 验证，SOURCE + SYNTHESIS[publication_research audit] Evidence，research identity 无变化；pilot commit remote exact-head CI success = run 33727208380, head 29210a0）
PHASE_6_PILOTED = YES（同上 run 已核验）
PHASE_6_ENGINE_HARDENING = PASS（2026-09-03 P6-F1..F5：normalized-title dedupe / booktitle venue / ee-DOI extraction / conservative repo compare / nested XML text；engine tests 24 → 47；hardening commit remote exact-head CI success = run 33751592243, head 89cb3f9）
PHASE_6_REAL_PILOT_REPLAY = PASS（2026-09-03 same-target [Pilot Advisor B] replay：HISTORICAL snapshot SHA256 676e2f50…；DOI 0→13；deterministic run1=run2（818acdae…）；attribution invariant PASS；repo compare old 5 → new 0 审计记录（trailing-period boundary）；TACO 2026 finding 保持；replay commit remote exact-head CI success = run 33752055423, head da18029 已核验）
PHASE_6_ENGINE_CONTRACT = PASS（Final Engine Contract Closure，2026-09-03）
PHASE_6_GENERIC_JSON_MANIFEST = PASS（P6-F6 ingest-json；同一 corpus pipeline）
PHASE_6_REPO_COMPARE_YEAR_SEMANTICS = PASS（P6-F7 互斥 buckets + 多 candidate 保守解析）
PHASE_6_PARSE_WARNING_AUDITABILITY = PASS（P6-F8 typed warnings → stdout + JSON）
PHASE_6_TRAILING_PERIOD_NORMALIZATION = PASS（P6-F9 单一路径 terminal period）
PHASE_6_RAW_SOURCE_COUNT_SEMANTICS = PASS（P6-F10 raw == source >= unique）
PHASE_6_FINAL_ENGINE_HARDENING = PASS（engine tests 47 → 81；run 33758316907 head e5df94a + run 33758688862 head 412643c；engine frozen at 412643c）
PHASE_6_FINAL_REPLAY = PASS（2026-09-03 same-target final replay [Pilot Advisor B]：SAME_HISTORICAL_SNAPSHOT（676e2f50…）/ DBLP double-run byte-identical（a355a453…）/ generic JSON equivalence YES（f5a927af…）/ compare-repo ledger 6 / overlap 5（P6-F9 后真实恢复）/ not-represented 8 / mismatch 0 / attribution 12+0+1 invariant PASS；replay commit remote exact-head CI success = run 33759163518, head ab47eca）
PHASE_6_FINAL_SEMANTIC_CLOSURE = PASS（defect history P6-F1..F10 保留；frozen engine 无 runtime patch）
PHASE_6_FORMALLY_CLOSED = YES（governance closure commit remote exact-head CI success 为最终生效门禁）
NEXT_PHASE_AUTHORIZATION = READY_FOR_PHASE_7（用户本轮显式授权：Phase 6 closure CI PASS 后立即进入 Phase 7 — Contact / Feedback V1）
```

- Phase 6 是 **tooling layer**，不是新 Skill 层：默认**不创建** `phdscout-publication-engine` Skill（phdscout-publication-corpus 已拥有 publication research HOW）；仅在 Architecture 审计证明独立 Skill 有不可替代职责时才允许提出（需 STOP + report design reason，不自行扩 scope）。
- Publication Research Engine（`tools/publication-research/`）：deterministic local corpus tool（parse/normalize/dedupe/window/counts/read-only repo compare）。Engine 不持有 canonical state、不自动写 Evidence/Advisor、不访问网络；`publication_research` audit contract 只存在于 SYNTHESIS advisor Evidence（数据模型 §21.6）；机械校验由 PR 规则族（`tools/validate/phdscout_validate/publication_research.py`）执行。
- Engine hardening（2026-09-03, commit `89cb3f9`）：normalized-title/year fallback dedupe 单一路径（normalization feeds dedupe）；DBLP venue 按真实 schema（article→journal, inproceedings/incollection→booktitle）；DOI 从 `<doi>` 与确定性 `<ee>` DOI URL 提取（bare lowercase；多不同 DOI → warning 不 silent）；repo compare 仅 exact normalized title（无 substring auto-match）；nested XML text 用 itertext() 保留。
- Phase 6 Final Engine Contract（2026-09-03, commits `e5df94a` + `412643c`，engine frozen at `412643c`）：generic normalized JSON manifest（`ingest-json`，runtime-only `phdscout-publication-normalized-v1`，与 DBLP 共用同一 Record/corpus pipeline——无第二套 corpus logic）；repo compare year buckets 互斥 + ledger 多 candidate 列表式保守解析（same title + 双 year 已知且不同 = METADATA_MISMATCH ONLY，不再同时计入 overlap）；typed parse warnings（MISSING_TITLE / INVALID_YEAR / INVALID_EXPLICIT_DOI / MULTIPLE_DISTINCT_DOI）暴露于 stdout + JSON `parse_warnings`；单一路径剥除一个 terminal ASCII period（`..`/`...`/`?`/`!`/`:`/`;` 保留）——原 trailing-period exact-title overlap=0 boundary 已由 P6-F9 闭合（final replay overlap 5 真实恢复）；parser 不 silent source-key drop，`source_record_count == raw_entry_count >= normalized_unique_count`；DBLP `<person>` author 实体不计 raw count。
- Skill 边界保持：phdscout-publication-corpus = semantic publication HOW（attribution / representative / identity handoff / paper type / full-text / synthesis）；phdscout-identity-resolution = person-level ambiguity；Engine = deterministic processing only。`source_record_type` ≠ canonical `publication_type`。

## 15. Phase 7 Status（Contact / Feedback V1，2026-09-03）

```text
PHASE_7_SCOPE_FROZEN = YES（scope freeze / NON-GOALS 见 99-System/Governance-V1.3-Roadmap.md §3.6）
PHASE_7_NAME = Contact / Feedback V1
PHASE_7_STATIC_IMPLEMENTATION = PASS（canonical 数据模型 §22 + tools/validate/phdscout_validate/
  contact_feedback.py（CT* 规则族）+ tests + tools/validate/contact_report.py（--as-of,
  read-only）+ phdscout-contact-preflight / phdscout-contact-feedback Skills + 模板/索引/文档/CI；
  static commit remote exact-head CI success = run 33761072795, head 59c8c5c）
PHASE_7_IMPLEMENTED = YES（static exact-head CI success 已核验）
PHASE_7_CONTACT_PREFLIGHT_PILOT = PASS（2026-09-03 exactly one real Advisor preflight pilot：
  [Pilot Advisor C]，DRAFT ONLY；pilot commit remote exact-head CI success = run 33761639844, head 702628e）
PHASE_7_PREFLIGHT_PILOTED = YES（preflight pilot；≠ 完整 Contact/Feedback battle-test）
PHASE_7_EXTERNAL_SEND = NOT_AUTHORIZED
PHASE_7_ACTUAL_CONTACT_BATTLE_TEST = NOT_RUN
PHASE_7_FEEDBACK_BATTLE_TEST = NOT_RUN
PHASE_7_FORMALLY_CLOSED = NO（首封 DRAFT 等待用户 review + 授权发送）
NEXT_PHASE_AUTHORIZATION = HOLD_FOR_USER_REVIEW_AND_SEND（governance finalization exact-head CI PASS = STOP）
```

- Phase 7 复用既有 `type: contact`（`09-Contacts/`；canonical §22）；不创建第二套 Advisor
  lifecycle（Contact.status/priority/score FORBIDDEN）。DRAFT vs ACTUAL 分离：DRAFT = 已准备
  未发送（blank contact_date/outcome、empty result_evidence_refs、outgoing-only、basis Evidence
  必填、不改 Advisor、不建 Decision）；ACTUAL = 真实联系事件（ISO contact_date + nonblank
  outcome）。Contact 不是 Evidence；真实回复 material fact → SOURCE Evidence（导师直接回复,
  A-）；status change 仍要求 Decision。
- Validator 边界：`tools/validate/phdscout_validate/contact_feedback.py` 只做 structure/invariant
  （record_state/channel/direction enum、DRAFT/ACTUAL invariants、dates、reply_to 同 advisor 非
  self、forbidden keys、Advisor current-status 生命周期兼容——只读咨询，不改 Advisor）；不判断
  邮件真实性、不判断回复真假（属 Agent/user 义务）。Read-only `contact_report.py --as-of` 把
  DRAFT 明确标 NOT SENT；CI 显式传 `--as-of`。
- Skill 边界：preflight/feedback 都是 HOW-only execution views，不持有 canonical state、不定义
  canonical schema、不创建 enum；与 phdscout-admission-audit / publication-corpus / identity-resolution
  等既有 focused Skills 只在核实 message 中 material claim 时 use/load（不重做完整 Deep Dive）。

## 16. DM Track Status（Discovery & Matching Optimization，DM-1，2026-09-03 历史快照）

本节记录 DM-1 当时的开发 focus 与外联状态；当前联系事件读取 `09-Contacts/`，后续授权适用性见 DM Roadmap §0，不将本节 NOT_STARTED/DEFERRED 当作持续禁令。

- Track roadmap / scope / 状态 canonical 于 `99-System/Discovery-Matching-Optimization-Roadmap.md`；本文件只记架构关系。
- DM-1 不是新 Skill，也不是新实体 schema：新增的 `phdscout_validate/decision_support.py`、
  `investigation_queue.py`、`match_quality_report.py` 属于 **deterministic read-only 决策支持模块**
  （与 validator 同一 local-first/offline 纪律，无网络、无写入、无新 DB/graph/vector/RAG）。
- 定位 = 让既有决策状态可检查（derived decision support），不持有 canonical state、不定义 Advisor
  新字段、不替换 phdscout-* 调查 Skills 的 execution view，也不修改任何 Contact/Feedback 能力。
- 当前 focus：`CURRENT_PROJECT_FOCUS = DISCOVERY_AND_MATCHING`；`PHASE_7_CURRENT_EXECUTION = DEFERRED`；
  `REAL_ADVISOR_OUTREACH = NOT_STARTED`。

## 17. DM-2 Provider Layer（OpenAlex Lead Provider V1，2026-09-04）

- DM-2 是 `tools/discovery/` provider/tool layer，不创建 `phdscout-openalex-discovery` Skill，也不持有
  canonical state；三层 runtime artifact = query manifest / provider snapshot / lead manifest。
- 架构 ownership：Coverage = WHERE NEXT；DM-2 = broad non-canonical lead generation；
  `phdscout-advisor-discovery` = official-source lightweight screening；identity ambiguity =
  `phdscout-identity-resolution`；Advisor/Evidence/Deep Dive 继续拥有各自既有 truth。
- `phdscout-advisor-discovery` 仅增加最小 handoff：接受 NON-CANONICAL leads，但不因 provider hit、
  publication affiliation 或 exact name hint 自动建 Advisor、确认身份/任职/博导资格、评分或排优先级。
- OpenAlex client 是唯一联网层且只显式写 repo 外 snapshot；analyzer OFFLINE / deterministic /
  repo read-only；GitHub CI 只使用 synthetic fixture，无 API key、无 OpenAlex network。
- DM-2 自身不持有 canonical state；provider hardening 后 query/request/snapshot 显式 `corpus`，fetch
  与 analyze runtime output 均拒绝 repo 内路径。

## 18. DM-3 Screening Audit Layer（2026-09-04）

- DM-3 不创建新 Skill 或 Lead entity；canonical screening history 是 `type: regional-scan` 上 optional
  append-only `lead_screening_ledger`（数据模型 §23）。Evidence 支撑事实，Advisor current truth 不变。
- `phdscout-advisor-discovery` 继续拥有 official-source lightweight screening HOW；若线索来自 DM-2，
  完成后按 §23 追加 event。identity ambiguity 仍 handoff `phdscout-identity-resolution`，不内联造状态。
- SCR* validator + `screening_report.py` 属 deterministic read-only tooling；provider+ID+scope exact matching
  防重复筛选，但不排序下一位 lead，不执行自动排除/建档/Deep Dive/联系。
- DM-3 不实现 batch sequencing；DM-5 Capability Bridge 继续未授权。

## 19. DM-4 Screening Priority Orchestration Layer（2026-09-04）

- DM-4 不新增 Skill、Lead entity 或 canonical business schema。`screening_batch_plan.py` 与
  `phdscout_validate/screening_priority.py` 是 offline/read-only deterministic orchestration；plan 是 repo 外
  runtime artifact，canonical DM-3 event 仍只在 Regional Scan ledger。
- `screening_state.py` 只共享 DM-3 active/supersession exact tuple resolution；不得改变 SCR* contract。
- Stage 1 由 planner 锁定 next batch；Stage 2 仍由 `phdscout-advisor-discovery` 负责 official-source
  lightweight screening HOW。Planner 不能替 Skill 作事实判断，Skill 不能在 batch lock 后换人或重排。
- identity ambiguity 仍可 handoff `phdscout-identity-resolution`，但本 pilot 对无法轻量收口者优先保留
  UNRESOLVED；不借 handoff 启动 full Deep Dive。
- DM-4 plan/verify 不写 Advisor/Evidence/Regional Scan，不产生 score/ranking/probability；实际写入只在
  Agent official-source 研究后，通过既有 DM-3 Evidence-backed event contract 完成。
- static exact-head CI 后 runtime 冻结；batch-lock CI 后才可联网；pilot 期间禁止 runtime patch。
  Pilot 完成并 finalization 后 STOP，DM-5 仍需另行授权。

## 20. DM-5 Capability Bridge Layer（2026-09-04）

- DM-5 不新增 Skill 或 canonical entity。Profile 持有 demonstrated capability inventory；Advisor 持有
  current capability bridge；Evidence 继续支撑 applicant facts 与 Advisor requirements。
- 当前 `.agents/skills/phdscout-advisor-discovery` 仅增加 handoff boundary：formal Advisor 创建/Deep Dive
  后如需结构化 match explanation，交回 canonical DM-5 workflow；discovery Skill 不生成 bridge。
- `phdscout_validate/capability_bridge.py` 的 CAP*/CBR* 与 `capability_bridge_report.py` 是 deterministic
  mechanical layer，不承担 DIRECT/TRANSFERABLE 等 semantic judgment，不从 narrative/keyword 自动匹配。
- `profile_version` 与 `capability_inventory_version` 独立；bridge 绑定后者。Legacy Advisor/Profile 无
  block 合法，按 targeted + touch-on-write，只写用户授权的 pilot 对象。
- Pivot 只由 CORE mappings 机械派生，SECONDARY 不参与；pivot class 不用于排名、score、priority、
  status、申请推荐或联系决策。
- DM-5 pilot 只使用 repo 现有 Evidence，不激活 admission/publication/mentoring/identity 等联网执行 Skill；
  Evidence 不足保持 UNRESOLVED。Static/runtime、inventory、pilot Advisors 分阶段冻结，不得边跑边 patch。

## 21. Application Decision / Trigger Skill（V1.1，2026-09-12）

- 本轮明确授权 `.agents/skills/phdscout-application-trigger/SKILL.md` 作为 Application Decision Layer 的执行入口；Active Skills 表同步记录该入口。
- Skill 只承载 HOW：确认真实 trigger、读取既有 canonical owner、建立/定位 SOURCE Evidence、做 applicability/currentness review、收敛最小 impact set、决定是否需要既有 Decision，并 handoff 到 focused Skill。
- Skill 不拥有 canonical state，不新增 schema/entity/enum，不复制申请资格判定，不执行自动 eligibility、ranking、Deep Dive 或 Contact。
- Application Decision Layer 仍是 read-model；Dashboard / Comparison 仍只读，不因 Skill 执行自动写回。时间 trigger 只产生人工 `REVIEW_DUE` 复核入口。
