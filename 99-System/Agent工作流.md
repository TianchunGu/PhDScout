---
type: system-spec
version: 1.3
updated: 2026-11-17
tags:
  - phdscout/system
  - phdscout/verification
  - phdscout/identity
---

# Agent 工作流

## 目标

用户只需要给出类似：

> 调查示范大学某位老师，判断是否值得作为博士候选导师。

Agent 应能从检索到入库形成闭环，而不是只返回聊天答案。

Governance V1.3 Phase 1 在 V1.2 之上叠加 Independent Evidence Verification；Phase 3 叠加 Structured Identity Resolution V2（§L）；Phase 4 叠加 Adaptive Deep Dive V1（§M）；Phase 5 叠加 Coverage + Discovery V1（§N）；Phase 6 叠加 Publication Research Engine V1（§O）。各 artifact 的 Source-of-Truth 与 typed enum 以 [[99-System/数据模型与字段规范]] 为唯一规范；本工作流只说明何时触发、如何收口，不复制完整 enum 表。

## A. 调查前

1. 按 `AGENTS.md` §2 识别任务类型、用户授权范围与影响对象，检查 Git 状态；只读咨询、局部维护、轻量发现、专项核验与完整 Deep Dive 不互相自动升级。
2. 涉及匹配、资格、准入、评分或联系材料时先读取 [[01-Profile/博士申请画像]] 的当前事实、约束与相关偏好；只读工具/治理维护按影响范围读取规范。
3. 检查目标 `02-Schools/`、`03-Advisors/`、`04-Research-Areas/` 与相关 Evidence、Log、Decision、Contact，防止重复建档或用历史快照覆盖当前事实。独立 verifier 按 §K.2 分阶段读取：取证前仅接收原始问题、对象与适用范围，不预读 initial 或既有综合结论。
4. 加载对应 Skill，并读取本流程、数据模型的相关章节及被引用的共通约束；涉及评分时完整读取评分规则。按章节读取不免除前置门禁或完整 Deep Dive 的全部 required/activated axes，公共读取约定见 [[99-System/Agent-Skills-Architecture]] §5。
5. 记录本次调查日期；候选准入按 `AGENTS.md` §1 区分主体准入未知与主体内的候选条件未知，不把建档等同于确认可申请。

## A1. 匿名口碑信号 Routing（ARS V1）

调查中遇到匿名 / 半匿名导师评价信息时，按来源类型路由（canonical：[[99-System/Anonymous-Reputation-Signals-V1]]；目录 `10-Reputation-Signals/`，`type: reputation-signal`，`canonical_impact: NONE` 强制）：

```text
anonymous / pseudonymous reputation（论坛、社交媒体、无法核验身份的"自称学生"、二手转述、转载）
→ 10-Reputation-Signals（REPUTATION artifact；只产出 verification question /
  reference-check question / search lead）

identified / verifiable firsthand student source（可识别且可核验的学生/毕业生第一手来源）
→ existing Evidence workflow（05-Evidence，SOURCE/SYNTHESIS）

official / objective fact（官方通报、正式文件、客观记录）
→ existing Evidence workflow（05-Evidence）
```

Reputation signal 的唯一合法下游是 `verification question → independent investigation →
new Evidence only if independently supported → existing canonical review`。禁止
evidence laundering：不得把 reputation signal（或其重复/合成）复制进 Evidence；不得让它
直接触碰 score、ranking、priority、status、hard blocker、veto 或 Decision。正面与负面
匿名信息使用完全相同的记录门槛。

用户明确要求检索拟联系导师的小红书评价时，加载
`.agents/skills/phdscout-xiaohongshu-reputation/SKILL.md`，按
[[99-System/Xiaohongshu-Contact-Reputation-Workflow]] 执行单导师有界检索、显式选读、
本地归档与阅读摘要。匿名信号仍沿用 ARS；这不是完整 Deep Dive、不自动改评分/状态、
不起草或发送邮件，也不是每封草稿的强制前置门槛。真实浏览器访问须当次授权。

## B. 搜索顺序

涉及导师目录、教师列表、招生名单等结构化网页列表时，先执行 Web Capture 和 Completeness Audit。只有 `completeness_status: PASS` 才能作“全量”“完整名单”“没有遗漏”或据此收口扫描状态的结论；`UNKNOWN`、`PARTIAL`、`FAILED` 的处理和报告口径见 [[99-System/网页抓取与完整性验证]]。

学校扩展时按 [[01-Profile/博士申请画像]] §4 同时识别历史 211 高校可核实的优势学科与对应博士培养单位，再按具体申请路线、方向和能力边界查证；此步骤不产生分数或招生资格结论。

### 第一层：招生事实

优先确认：

- 学校和学院是否有对应博士点；
- 导师是否具有博士招生资格；
- 近年是否存在招生信息；
- 学校 / 学院申请考核条件；
- 英语、成果、材料和时间节点要求。

使用**制度类 Evidence**（招生门槛、毕业要求、学位标准等）前，必须先确认三件事：

1. **Source currentness**：该来源是 CURRENT 还是仅 HISTORICAL（发布较新 ≠ 自动 CURRENT）；
2. **Admission cycle**：它对应哪个招生周期（`admission_cycle`）；
3. **Applicability**：它明确适用于目标专业（`applies_to_programs`）、目标学院/培养单位（`applies_to_units`）。没有明确证据时，禁止把规则外推给另一专业、学院、培养单位或周期。

### 第二层：研究匹配

确认：

- 近 3–5 年实际研究主题；
- 代表性论文是否与目标方向真正相关；
- 按 current Profile 核对研究兴趣、具体研究问题及已有能力可承担的起始任务；HPC / GPU 等能力衔接按其实际作用记录；
- 跨领域的关键知识缺口、训练安排和支持依据；整体研究适配、技术连续性与学习成本分别说明，评分按 [[99-System/Deep Dive证据充分性标准#4.2 Research fit]]；
- 当前团队是否仍在持续做该方向。

### 第三层：培养与资源

在有可靠来源时再记录：

- 实验室规模；
- 项目与经费；
- 计算资源；
- 学生培养；
- 毕业要求；
- 毕业去向。

### Evidence Mode 与 typed ledger 触发

- 单一公告、主页、roster、论文、项目或毕业标准：新 Evidence 使用 `evidence_mode: SOURCE`。
- Deep Dive 多来源综合：新 Evidence 使用 `evidence_mode: SYNTHESIS`。
- Admission 适用性判断必须使用 Admission Ledger，明确 target cycle 与 reference cycle；多个博士 route 在同一 `routes[]` 中逐条记录，不复制整个 ledger；`admission_cycle` 只表示 SOURCE Evidence 实际适用周期。
- project/funding 会影响结论时启用 Project Ledger；mentoring 分非空或使用 roster/count/graduation sample 时启用 Mentoring Ledger。
- 代表性论文影响 research identity/strength/Formal Area/strategy 时启用 Publication Ledger；硬件影响 platform/fit/strategy 时启用 Platform Ledger。
- identity trigger（姓名多个 romanized / 异体变体影响归因、无法排除同名人 conflation、需要 canonical"此人是谁"记录）时启用 Identity Ledger（放 SOURCE/SYNTHESIS Evidence，canonical 见 [[99-System/数据模型与字段规范]] §12.6 / §18），并按 §L handoff `phdscout-identity-resolution`。
- 完整名单类结论除 typed ledger 外，还必须激活 Deep Dive 的 `web_dataset_completeness` axis，并遵守 [[99-System/网页抓取与完整性验证]]。

Typed ledger 可存在于 SOURCE 或 SYNTHESIS Evidence：单一官方来源已经提供完整结构化信息时，优先使用 `SOURCE + ledger`，且每个 row 只能由当前来源直接支持；多来源整合时使用 `SYNTHESIS + ledger`，每个 row 用 `source_refs` 指向其 SOURCE Evidence。SOURCE 内 row 不强制 self-reference；不得为了建 ledger 机械创建重复 SYNTHESIS 文件。Advisor 只接收简洁 current synthesis，不复制完整 ledger。

## C. 入库顺序

以下是受影响对象之间的依赖顺序，**不是每次任务的全量写入清单**。局部核验只更新其影响到的实体；未触发评分、ledger、Deep Dive 或生命周期变化时，不机械执行对应步骤。触发条件以 §B 和各专项 contract 为准。

1. `05-Evidence/`：先保存 SOURCE Evidence；命中 typed ledger 触发条件时，单一来源直接支持的结构化事实放 SOURCE ledger，多来源综合再建 SYNTHESIS ledger；
2. `02-Schools/`：没有学校页则创建；
3. `04-Research-Areas/`：统一方向名称；
4. `03-Advisors/`：创建或更新导师主档案；
5. 本次需要正式评分或重评分时，按 [[99-System/筛选与评分规则]] 使用 current Profile，并记录 `score_profile_version` 与 `score_as_of`（连同 `score_confidence`）；
6. Deep Dive 时在 `08-Logs/<Deep Dive Log>` 建立 completion contract，记录 baseline、axes、证据、QA 与未解决事项；
7. 依据 `Evidence → Advisor synthesis` 更新 Advisor 当前状态、优先级、风险、score 与 next action；
8. 状态发生变化则新增 `07-Decisions/`；Decision 只记录历史 transition，不复制 current Advisor；
9. 有真实联系则按数据模型的联系路径新增至 `09-Contacts/` 对应学校和导师目录；
10. 更新 [[08-Logs/变更日志]] 的 commit-level 摘要；该日志不是 Advisor 当前事实来源。

## D. Deep Dive Completion Workflow（V1.2）

Deep Dive Completion Contract 的 canonical 位置唯一是 `08-Logs/<Deep Dive Log>`，Log 必须 `type: deep-dive-log`、`deep_dive_contract_version: 1`、`canonical_state: false`，并记录 advisor、`baseline_head`（execution start HEAD，见 §11.0 与下方操作顺序 0）、assessed_at、目标申请周期、Profile 版本与 axes。这里 `canonical_state: false` 只表示 Log 不是 Advisor current state 的 canonical source，不否定它是 Completion Contract 的 canonical source；不得把 axes 复制进 Advisor YAML。

V1.2 推荐路径为 `08-Logs/学校/导师/YYYY-MM-DD_学校_导师_Deep_Dive.md`；legacy 含 `<Priority>_Deep_Dive.md`（`P0/P1/P2/P3/PX`）继续合法，文件名中的 priority 不是 current priority。新 V1.2 Log 依赖 `type: deep-dive-log`、`advisor`、`assessed_at` 识别，不依赖 filename；legacy 可用 filename fallback。

操作顺序：

0. **记录 execution baseline（V1.3 Phase 1 Final Closure 语义）**：在任何本轮研究/语义写操作发生前执行 `git rev-parse HEAD`，将结果写入 Deep Dive Log 的 `baseline_head`（完整 40-character SHA）。`baseline_head` = 本轮 Deep Dive / reassessment / verification **正式开始执行时的 repository HEAD**（execution start HEAD）；若执行前安全 fast-forward 到较新 origin/main，则记录同步完成后的实际任务起点。它不是被复核历史 Log 的 baseline、不是 Evidence 建立时 commit、不是 POST_HEAD/push 后 HEAD。历史被复核对象的 commit 放正文 provenance / prior-log reference。详细 canonical semantic 见 [[99-System/数据模型与字段规范]] §11.0。
1. 建立 Log，并列出 required axes；
2. 根据实际使用的 publication corpus、venue/type、hardware 与完整列表声明，激活相应 conditional axes；
3. 逐轴完成搜索，把事实与 ledgers 写入 Evidence；Admission 多 route 写入同一 `admission_ledger.routes[]`，把搜索范围、状态、Evidence links、简洁原因和 next check 写入 Log；
4. 所有 required + activated conditional axes 到达合法终态后，才把 Advisor `investigation_status` 同步为 `COMPLETE`；
5. 在 COMPLETE 前按 [[99-System/Deep Dive证据充分性标准]] 执行 `DEEP_DIVE_SUFFICIENCY_GATE`；若 axis 已 terminal 但 high-impact claim Evidence 不足，允许 COMPLETE，但必须降低 claim、降低 score，或将具体未知保持 `UNRESOLVED` / blank；
6. 由 Evidence 形成简洁 Advisor current synthesis；status/priority/score 只在 Advisor 保存 current 值；
7. lifecycle 或实质策略变化按 Decision 规则记录；调查过程与当前事实不得互相代替。

Required axes：identity、admission applicability、current research identity、Formal Area mapping、funding/projects、platform access、mentoring、graduation rules、fit/score、strategy。Conditional axes：author disambiguation、publication type、hardware attribution、web dataset completeness；具体激活条件与 state enum 见 [[99-System/数据模型与字段规范]] 第 11 节。

合法终态允许 `UNRESOLVED_AFTER_SEARCH` 或 `BLOCKED_WITH_FALLBACK`，因此 COMPLETE 不等于所有事实已知或风险 CLEAR；但 `NOT_RESEARCHED / PARTIAL / CONFLICTED / STALE` 任何一个存在时都不得 COMPLETE。查后未知必须记录搜索 scope、原因与 `next_check`，不能猜答案。

### Legacy COMPLETE compatibility

- Governance V1.2 Phase 2 生效前已存在 `investigation_status: COMPLETE`、但没有 V1.2 contract 的 Advisor 是合法 legacy state；未来 full Validator 只 WARNING，不作 mass ERROR 或自动迁移。
- Phase 2 后新建或重新评估的 COMPLETE 缺少 V1.2 contract，未来 full Validator 应 ERROR。
- 重新完整 Deep Dive、明确重评 completion、从非 COMPLETE 改为 COMPLETE、实质重构 completion 关键轴或 Tier 1 定向 backfill 时，必须迁移为 V1.2 contract。
- 只修 typo、URL、email、next_action 文案等 trivial touch 不触发完整迁移；touch-on-write 指 semantic touch。

### Deep Dive 与生命周期分离

`investigation_status`（`NOT_STARTED / PARTIAL / COMPLETE / STALE`）只表达公开信息调查完成度，与 `status`（申请/联系生命周期）分离。**Deep Dive 完成不自动改变 Advisor `status`**。任何获得授权的 lifecycle `status` 变化都必须新增 Decision，不得以"变化不重要"为由省略。`status` 之外的 priority、blocker/veto、score 等变化，仅在**实质改变申请策略**时需要额外 Decision；普通分数校正、证据补全和 metadata 修正由 Evidence + Advisor + 变更日志 + Git 历史记录即可。已深度调查但尚未迁移申请状态时，合法组合如：

```yaml
status: "待初筛"
investigation_status: COMPLETE
```

Decision 的历史 score snapshot 未来仅可选 `score_total_at_decision`，默认不要求且不得成为 current score 的第二来源；本阶段不引入 `from_priority / to_priority`。Comparison 必须是 `canonical_state: false` 的 baseline snapshot，不参与 current Advisor 更新，也不自动按 `Advisor.last_checked` 判 stale。

## E. 联系导师前检查（Phase 7：phdscout-contact-preflight）

本节规定草稿准备。是否已联系以 `09-Contacts/` 实际事件为依据，当前生命周期以 Advisor 为准；旧 Roadmap 的 DRAFT-only pilot/DEFERRED 不覆盖用户后续对具体外发动作的明确授权。真实发送仍须独立获得授权并确认成功后，按数据模型 §22 记录 ACTUAL；Advisor 状态变化仍须 Decision。

进入 `准备联系` 前至少检查：

- 能用一句话解释为什么选择该导师；
- 已阅读导师近期与目标最相关的工作；
- 已确认学校基本申请门槛；
- 已准备与导师方向对应的个人经历切入点；
- 知道邮件中要询问的核心问题；
- 公开信息中没有明显致命冲突。

准备 outreach / draft → use/load `phdscout-contact-preflight`（HOW-only，DRAFT ONLY），
完成 10 问 preflight gates：Advisor 是否值得联系 / lifecycle 是否允许 draft /
recipient 是否真实已知且 source-backed / why contact / 1–2 个 safe research anchors /
current Profile 事实 / 不得当作事实的 unknowns / 首封核心 ask / 是否已联系过。
产出 = 唯一 `record_state: DRAFT` Contact（canonical §22；`contact_date`/`outcome` blank、
`result_evidence_refs` empty、`direction: outgoing`、`basis_evidence_refs` nonempty 且全解析
Evidence、正文含 Preflight + Draft + Send Gate[EXTERNAL_SEND_AUTHORIZED=NO]）。
**DRAFT ≠ 已联系**：不改 Advisor status、不建 Decision、不发送。Email blank/unverified/
conflicting → `NOT_READY`（可出内容草稿，不标 READY_TO_SEND）。禁止猜 email。

### E.1 邮件发送时间与同校联系观察期

本节是用户确认的邮件排期统一规则，适用于已授权的首封和后续邮件；不改变单独外发授权、Contact 记录和 Advisor 生命周期要求。

- **定时发送**：除用户对具体邮件另有要求外，定在发送日 **08:00，中国标准时间（北京时间）**。即使建议了发送日，也不因此获得发送或安排定时的授权。
- **立即发送**：用户明确要求立即发送时，不限制一天中的发送时刻。用户当次的具体日期、时间、发送方式或例外优先。
- **同校 2～3 天观察期**：每封发给导师的邮件都按目标学校分别计算；同校跨学院也算同校，不同学校不互相占用观察期。以实际发送时间为起点，在接下来约 2～3 天内谨慎安排同校其他导师邮件；可综合申请时限、沟通背景及已有安排选择具体间隔，或在观察期后定时排期。该观察期是灵活的审慎安排，不是禁止发送的硬门槛；用户明确要求立即发送或指定不同时间时，遵从当次指示。
- **回复与婉拒**：观察期后，无论导师是否回复，都可以继续考虑联系同校其他导师，不因无回复无限期搁置。若导师已明确婉拒或明确表示无法接收，可不等满该封邮件的观察期，直接考虑下一封同校邮件；同时核对该校其他已发送或已排定邮件并审慎安排。普通礼貌回复、未明确表态和未回复不等于婉拒。回复本身不是新一封外发邮件，不另起算；实际另发的新邮件各自计算观察期。提前考虑不自动授权发送或更改现有定时邮件。
- **排期核对**：发送或排期前核对可靠的同校实际发送记录和尚未发送的定时邮件；实际发送以可核实的送出时间为准，尚未送出的邮件只按预定时间做计划。检查同校已排邮件前后的间隔；取消或改期后按最新安排重新核对，不能把预计发送写成实际联系。没有精确发送时间时注明不确定，不虚构时刻。

## F. 收到回复后（Phase 7：phdscout-contact-feedback）

只有真实回复 / meeting notes 时运行（禁止 simulate）。use/load `phdscout-contact-feedback`：

1. 新建/更新 `record_state: ACTUAL` 联系记录（ISO `contact_date` + nonblank `outcome`；incoming/bidirectional 按真实事件；incoming reply → `reply_to` 指向原 outgoing contact，同 advisor 非 self）。事件明确改变联系进展时，按数据模型 §22.13 填写 `progress_result`。
2. 把导师直接回复中的事实与公开网页事实区分开；
3. **material fact → 新建 SOURCE Evidence**（`source_type: "导师直接回复"`，reliability A-，按实际事实调 currentness），再经 synthesis / ledger 更新；礼貌回复（谢谢/已收到/欢迎报考官网）不造 Evidence；
4. 更新导师页（仅 justified 时）；
5. 如回复改变判断（status / 实质策略）→ 新增 Decision（Contact 不自动改 status）；
6. 更新下一步和跟进日期（ACTUAL 时 `follow_up_date >= contact_date`）；
7. 不删除联系前的旧判断；
8. 区分 scope：`2027 no quota` ≠ `never recruits`；`this year unavailable` ≠ `permanent exclusion`。

## G. 定期复查

以下信息具有时效性：

- 当年招生简章；
- 导师是否招生；
- 学院申请门槛；
- 截止日期；
- 导师职位 / 单位；
- 联系方式。

默认超过 30 天未核验且即将影响行动时，应进入复查队列。总览页已提供对应 Dataview 查询。

## H. 提交前 QA

- 结构化网页列表的全量结论具有 `completeness_status: PASS`；
- YAML 可解析；
- 日期使用 `YYYY-MM-DD`；
- `status`、`priority`、`doctoral_supervisor` 使用合法枚举；
- 未知分数为空；
- 高影响结论有证据；
- 没把“未找到”写成“没有”；
- 新旧冲突没有被静默覆盖；
- new Evidence 已声明 `evidence_mode`；triggered ledgers 位于 SOURCE 或 SYNTHESIS Evidence，并符合各自 row-level source / `source_refs` 规则；
- new/reassessed COMPLETE 的 Deep Dive Log contract 与 Advisor overall `investigation_status` 一致，axes 未复制进 Advisor；legacy COMPLETE missing contract 仅作为兼容项审阅；
- new/full-redo/material-reassessment/targeted-backfill Deep Dive 已按 [[99-System/Deep Dive证据充分性标准]] 完成 sufficiency gate；terminal axis 未被误当成 4/5 或 strong claim 的自动授权；
- 新 Deep Dive / full redo / material reassessment 产生 HIGH-IMPACT CLAIM 时已按第 K 节执行 Independent Verification 并在 Log 声明 `verification_contract`（缺失 → Validator ERROR）；verification 的 `initial/independent/reconciled` 只是 audit snapshot，未在 Log 定义第二套 current score/status/priority；
- 命中 identity trigger 的 Advisor 已按 §L 处理：identity Evidence 的 `identity_ledger` 结构符合 canonical §12.6 / §18；Advisor identity current summary 四字段（`identity_resolution_status` / `identity_checked_at` / `identity_summary` / `identity_evidence`）只写 current 结论（不复制 ledger rows / system_id）；`identity_checked_at` 与最新 referenced ledger `assessed_at` 一致；无伪造 RESOLVED、无 Advisor `external_ids` / `identity_ledger` 容器 / provider-specific ID 字段；
- 启动 Adaptive Deep Dive（§M）的 Log 已按 canonical §19 声明 `adaptive_research_version` + `adaptive_research`：objective / initial_gaps / rounds / stop_reason / remaining_gaps 形状合法；round question_id 唯一、axis 全为 canonical axes、evidence_refs 可解析到 `05-Evidence/`；无 chain-of-thought、无 dynamic axis、adaptive trace 未复制进 Advisor；legacy Log 无 adaptive block 合法；
- current score/status/priority 只在 Advisor，Comparison/Decision/Log 未定义第二套 current state；
- 内部链接有效或有明确待创建目标；
- 本次 Git diff 只包含当前任务相关文件。

### H.1 Staged Deterministic Validator（机械门禁）

上面的人工/Agent QA 全部保留。在此之上，精确 stage 之后、`git commit` 之前必须运行：

```bash
cd tools/validate
.venv/bin/python validate.py --repo ../.. --staged
```

语义：

- **ERROR → 阻止 commit**。先修数据，或先确认是 Validator 误报；不得为了通过而降低已冻结的 enum、放宽规范、加 suppression baseline，也不得创建本不该存在的实体。
- **WARNING → 必须审阅，不自动阻止**。legacy V1.1 optional 字段缺失、`Evidence.subject` 软链接、legacy 地区 shadow 字段等属已知 warning，按 backfill 优先级单独排期，不在无关任务里顺手批量修。

Validator 只覆盖机械一致性（YAML / enum / score 公式 / 结构化链接 / staged 工作流）。Evidence 真实性、Applicability、currentness、研究匹配与申请策略判断仍由本文件 A–H 的人工流程负责——**Validator PASS 不等于调查结论正确**。

Validator 必须保持 offline / deterministic / read-only；未来只检查 YAML 与 typed structures，不扫描自由正文数字判断重复 current score，也不替代 mentoring/funding/Formal Area/联系策略判断。

## I. Post-Deep-Dive Operating Gate

每次导师 Deep Dive 完成后，必须先从 Advisor canonical YAML 重算以下集合，再决定下一步：

```text
P0_P1_INCOMPLETE =
priority in {P0, P1}
AND investigation_status != COMPLETE

P2_INCOMPLETE =
priority = P2
AND investigation_status != COMPLETE
```

### HIGH_PRIORITY_DEEP_DIVE

适用条件：`P0_P1_INCOMPLETE > 0`。

此模式允许根据研究匹配、申请时效、风险与信息收益选择 `NEXT_DEEP_DIVE`。选择仍须以 Advisor current state 与 Evidence 为依据，不能由旧 Comparison 或 Dashboard 手工名单决定。

### APPLICATION_PREP_AND_2027_TRIGGER_WATCH

适用条件：`P0_P1_INCOMPLETE = 0`。此时：

```text
NEXT_DEEP_DIVE = NONE
P2_INCOMPLETE = SELECTIVE_EXPANSION_POOL
```

> **Operating-Mode 标签是 derived backlog state，不是项目开发 focus。**
> Dashboard 的 `APPLICATION_PREP_AND_2027_TRIGGER_WATCH` / `HIGH_PRIORITY_DEEP_DIVE`
> 只表达"当前是否还有必须完成的 P0/P1 Deep Dive backlog"。自 2026-09-03 起，用户的
> 当前项目开发 focus 是 `DISCOVERY_AND_MATCHING`（DM Track，见 `99-System/
> Discovery-Matching-Optimization-Roadmap.md`）；`PHASE_7_CURRENT_EXECUTION = DEFERRED`、
> `REAL_ADVISOR_OUTREACH = NOT_STARTED`。二者不可混为一谈：backlog 清零 ≠ 自动进入
> 申请/联系主战场，也不授权任何真实外联。

默认工作优先级：

1. `准备联系` / `重点候选` 等主 shortlist 的申请材料准备；
2. P1 admission / quota / 2027 trigger watch；
3. `next_action` 到期事项；
4. Profile material update 后的定向重评；
5. 用户授权后才进行 selective P2 expansion。

`APPLICATION_PREP` 不等于自动联系。创建或发送联系内容仍需要用户明确授权，并继续遵守联系前检查与 Contact 记录规则。

### SELECTIVE_P2_EXPANSION

P2 默认是有价值候选池，不是 P1 backlog 清零后的 mandatory completion queue。启动任一 P2 Deep Dive 必须满足：

- 用户明确授权该轮 P2 expansion；或
- 该 P2 出现 material trigger，例如 2027 personal route / directory / quota 发布，重大 current research / project / platform 新证据，Profile material update 改变匹配度，或明确的 targeted backfill / reassessment 要求。

```text
one authorized P2
→ complete
→ return to Post-Deep-Dive Operating Gate
```

禁止 `authorized P2 A → 自动启动 P2 B → 自动启动 P2 C`，禁止 P2 backlog drain。Operating Gate 不新增业务 schema；Dashboard 只动态展示这些集合，Comparison 只保存当时 baseline 下的 operating snapshot。

## J. Migration

- 不做 mass migration；legacy 文件保持兼容。
- 真正重新调查或重构旧 Evidence 时按 semantic touch-on-write 补 `evidence_mode` 与所需 ledgers；仅修 URL / typo / email / next_action 文案不强制迁移。
- Legacy COMPLETE 不主动迁移；只有重新完整 Deep Dive、明确重评 completion、从非 COMPLETE 改为 COMPLETE、实质重构 completion 关键轴或 Tier 1 定向 backfill 才升级为 V1.2 contract。
- Tier 1（P0/P1、准备联系/已联系/重点候选、近期 next_action、核心 Comparison）定向 backfill；Tier 2 小批量或 touch-on-write；普通 P2/P3 与旧 Decision/Log/superseded Evidence 不主动迁移。
- Verification Contract 同策略：只 touch-on-write 到发生 semantic verification 的 Log；历史无 contract Log 保持合法（WARNING），不做全库回填。
- 不引入数据库、claim graph、per-file `schema_version`、新目录布局或 ad-hoc enum。

## K. Independent Evidence Verification（V1.3 Phase 1）

适用于：新 Deep Dive / full redo / material reassessment 中出现的 HIGH-IMPACT CLAIM。schema、枚举与 legacy 政策见 [[99-System/数据模型与字段规范]] 第 17 节；这里只说明流程纪律。

### K.1 何时做

- 只验证 HIGH-IMPACT CLAIM（定义见数据模型规范 17.2）——会实质影响申请资格、招生、blocker/veto、strategy、shortlist、评分、是否联系或继续调查的 claim。
- 低风险 metadata（普通 homepage URL、无争议论文标题、普通邮箱、不影响判断的页面描述）不要求独立核验。
- 无 HIGH-IMPACT CLAIM 时 `claims: []`，不机械制造 verification record。

### K.2 独立 verifier 的正确流程（anti-confirmation-bias）

本节顺序优先于 §A、`AGENTS.md` §2.1 及 Skill 的通用既有档案读取步骤。独立取证前只提供下列输入；若输入来自既有 Log，仅提取原始问题、目标对象及适用性/时效性范围，不附 initial 结论、来源提示或既有 Advisor/Evidence 综合结论。记录 independent result 后，才读取目标 Log 的 initial 与相关 Evidence 做 reconciliation。审阅既有核验记录不等于重新完成了一次独立取证。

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
reconciliation（CONFIRMED / CORRECTED / CONFLICT / UNRESOLVED）
```

**禁止**：先读取 initial answer，再围绕答案找支持材料（confirmation bias）。`independent.value` / `independent.source_refs` 必须在比较 initial 之前完成独立检索与记录。

### K.3 Reconciliation 语义

- `CONFIRMED`：独立复核得到与 initial 一致、足以支持该 claim 的结果。URL 存在 / 网页可访问 / checker 成功 ≠ CONFIRMED。**CONFIRMED/CORRECTED/CONFLICT 的 initial 与 independent 两侧都必须有 non-empty 且可解析的 `source_refs`**（Evidence-first：value 字符串本身不是来源）。
- `CORRECTED`：独立复核证明 initial 不准确并得到更可信替代值。保留 initial + independent + reconciled + rationale，不静默覆盖；若改变 Advisor current synthesis 则同步更新；若触发 `status` 变化则遵守 Decision 规则。
- `CONFLICT`：当前、适用、可信来源间无法安全消解。保留双方 competing evidence（**双方 value 与 source_refs 都必须存在**；value-only 不算 competing evidence）；不挑更有利答案、不平均、不猜测；Advisor synthesis 体现冲突或降 claim strength。
- `UNRESOLVED`：独立搜索后仍无足够证据。保留 search_scope + searched_at + rationale（必要时 next_check）；`independent.source_refs` 允许为空（确实没找到）；未找到 ≠ 没有。
- **禁止 "confirm-the-unknown"**：Verification status 描述原始事实 claim 的证据状态，不是"之前判断 Unknown 的说法是否复现"。`claim_question` 必须是原始事实问题（是否存在/是否具备/是否招生）；独立搜索后无足够证据 → `UNRESOLVED`，不得改写为「该事实是否未知？」再 CONFIRMED（见数据模型规范 17.4.1）。

### K.4 与 Completion / Sufficiency 分离

```text
axis terminal 但 verification UNRESOLVED = 允许（已真实搜索并记录）
COMPLETE != everything known
CONFIRMED != claims true forever
verification CONFIRMED 不自动给 4/5；strong claim 仍需 sufficiency + applicability/currentness
```

### K.5 记录位置与 Source of Truth

- Verification Contract 写进 `08-Logs/<Deep Dive Log>` 的 `verification_contract`（同一 frontmatter 内）；不复制进 Advisor。
- Advisor 如因 verification 被纠正，流程：`Evidence → Verification/Reconciliation → 更新 Advisor current synthesis`。历史 initial / independent / conflict 数据留在 Log / Evidence。
- `verification_contract` 中的 initial / independent / reconciled 只是 audit snapshot；current score / status / priority / conclusion 仍唯一读 Advisor。
- 独立检索产生的可作为事实的证据，若可追溯且需保留，按 Evidence 流程建立或更新 `05-Evidence/`；否则至少把 `search_scope` 记录进 claim。

### K.6 机械校验边界

Validator 只检查 required audit fields / enum / source_refs / 日期 / search scope / contract 一致性（见数据模型规范 17.5）。LLM 是否真的先独立检索属于 Agent procedure 与 audit responsibility，validator 不能证明，也不伪装成已证明。

## L. Structured Identity Resolution（V1.3 Phase 3）

适用于命中 **identity trigger** 的 Advisor；canonical schema、四态、`candidate.system` / `candidate.match_state` enum、Evidence-first 门禁与 migration 全部以 [[99-System/数据模型与字段规范]] §12.6 / §18 为唯一规范。执行层 Skill：`.agents/skills/phdscout-identity-resolution/SKILL.md`（HOW）；本节约束触发与收口纪律，不复制 enum 成员表或状态细则。

### L.1 何时做

- Advisor 姓名存在多个 romanized / 异体变体，且会影响 publication corpus、research identity、Formal Area 或 strategy 的归因（由 `phdscout-publication-corpus` handoff）；
- Deep Dive 的 `identity` axis 或已激活 `author_disambiguation` conditional axis 出现人级歧义（由 `phdscout-deep-dive` handoff）；
- 需要一个明确的"此人是谁 / 该外部 profile 是否同一人"的 canonical 记录，供 publication / deep-dive / 后续复核复用。

轻量 discovery 或单来源即可闭合的常规身份事实（当前单位、职称、博导关系——Deep Dive `identity` axis 内容）不启动 identity_ledger：按既有流程以 SOURCE Evidence 闭合即可。identity trigger 未命中时不建 identity Evidence、不给 Advisor 填 identity 四字段。

### L.2 流程与归属

```text
identity trigger 确认（记录命中哪一条）
→ 读 Profile + Advisor + 既有 Evidence / corpus / Log
→ 官方锚点 SOURCE Evidence（校方官方教师页 / 官方目录 / 个人官方主页）
→ 逐外部候选独立核验 SOURCE Evidence（DBLP / ORCID / scholar / publisher / 机构仓库…）
→ 整合 SYNTHESIS identity Evidence（identity_ledger；逐 row 判 match_state，EXCLUDED / CONFLICTED 写 note）
→ Advisor 四字段 current summary（identity_resolution_status / identity_checked_at / identity_summary / identity_evidence）
→ 归因结论会实质改变申请判断 → 按 §K 做 high-impact 独立复核
```

- 身份事实与 identity_ledger 只存于 Evidence；Advisor 只保存四个 identity current summary 字段，禁止保存 `identity_ledger` 容器、`external_ids` 或 provider-specific ID 字段（DBLP PID / ORCID iD / OpenAlex ID / Semantic Scholar ID / Google Scholar ID 只允许作为 Evidence `identity_ledger.candidates[].system_id`）。
- `system_id`（DBLP PID / ORCID iD 等）是 source-local identifier，只出现在 Evidence candidate row，不升级为 Advisor canonical field。
- 每条纳入 / 排除可追溯；"名字看起来一致"或"只有一条来源"不构成确认级结论。

### L.3 Evidence-first 门禁

- RESOLVED 属 strong claim：Evidence 条件以 canonical §18.6 为准（SYNTHESIS + 至少一个带非空可解析 `source_refs` 的 `CONFIRMED_SAME` row），并由 IDR validator 机械检查；证据不足时如实写 PROVISIONAL / CONFLICTED / UNRESOLVED，Unknown 保持 Unknown，禁止伪造 RESOLVED。
- Advisor `identity_resolution_status` 非空时 `identity_evidence` 必须非空且至少一项解析到绑定本 Advisor 的 identity Evidence；`RESOLVED` 时该 ledger 也必须是 `RESOLVED`。跨 artifact 漂移 = WARNING（IDR validator）。
- 只解决人级身份，不评估研究方向 / 是否值得申请（属 Deep Dive axes）；不改变 Deep Dive completion semantics、不新增 axis。

### L.4 收口与迁移

- 按 `TARGETED + TOUCH_ON_WRITE`：只有命中 identity trigger 的 Advisor 才建立 identity Evidence 与 Advisor 四字段；历史 Advisor 无 identity 字段合法（IDR validator 静默）。
- 不做全库身份回填、不自动 merge、不自动为所有 Advisor 补 `identity_resolution_status`；模板 identity 四字段保持 blank，未调查不填占位值。

### L.5 Bounded Official Affiliation Resolution

这是同一人已基本确认后，专门处理 **current primary employment affiliation** 在当前官方来源之间冲突的 HOW-only protocol；`AFFILIATION_CONFLICT != PERSON_IDENTITY_CONFLICT`。它不创建 affiliation entity、Skill、schema 或 enum，也不把 recruiting affiliation 自动当作雇佣关系。

**触发任一命中**：

- 同一导师同时出现在两个 institution current surfaces；
- current faculty page 与 current doctoral catalog institution 不一致；
- recruiting affiliation 与 presumed employment affiliation 不一致；
- suspected employment transition 缺少 primary personnel evidence；
- possible dual appointment 会实质影响申请 routing。

**有界官方核验顺序**：

```text
current official faculty page
→ official personnel appointment / transfer announcement
→ official current department roster
→ official doctoral supervisor / recruiting catalog
→ official institutional news naming current position
```

第三方 profile 仅作 secondary lead，不单独闭合 current employer。执行报告可使用
`CURRENT_PRIMARY_SUPPORTED`、`CURRENT_PRIMARY_UNRESOLVED`、`DUAL_AFFILIATION_SUPPORTED`、
`TRANSITION_SUPPORTED`、`CONFLICT_REMAINS` 作为 non-canonical workflow terms；不得写入 schema。

查后仍冲突时保留 `UNRESOLVED`：不得按页面新旧、招生归属或双聘可能性猜测闭合。未来若强证据确认机构变化，protocol 只输出 STOP，随后按既有 canonical migration、Advisor owner 与 Decision discipline 处理；不自动 rename、move、改 `school_ref` 或重写历史 Decisions。

路由分离：

```text
same person + current affiliation conflict → 本 protocol
person identity ambiguity → phdscout-identity-resolution
admission route / quota / eligibility ambiguity → phdscout-admission-audit
```

若本问题影响学校 routing、申请策略或 lifecycle，先建立 SOURCE Evidence，再只更新既有 Advisor affiliation/current synthesis；只有实质策略或 status 变化才进入 Decision gate。没有新证据则保持 UNKNOWN/UNRESOLVED。

## M. Adaptive Deep Dive（V1.3 Phase 4）

适用于：**new Adaptive Deep Dive**、explicitly using Phase 4 的 **full redo**、使用 Adaptive Deep Dive 的 **material reassessment** 与 **Phase 4 pilot**。canonical audit block schema 见 [[99-System/数据模型与字段规范]] §19；执行层 helper Skill：`.agents/skills/phdscout-adaptive-research/SKILL.md`（HOW）。本节约束触发与收口纪律，不复制 block 字段表或状态细则。

### M.1 何时做

- Deep Dive 进行中出现 decision-relevant gap，且下一轮公开检索可能实质改变 eligibility / blocker / veto / high-impact score / shortlist / sufficiency / next action 之一。
- 不是每次 Deep Dive 都必须 adaptive：没有 decision-relevant gap 时不启动 adaptive loop；legacy Deep Dive Log 没有 adaptive block 完全合法。

### M.2 纪律

```text
FIXED AXES + ADAPTIVE QUESTIONS + AUDITABLE STOPPING
NO NEW AXIS / NO DYNAMIC AXIS / NO LLM-created canonical fields
NO automatic score/status/priority mutation / NO autonomous contact
NO chain-of-thought persistence / NO numeric "information gain"
```

- 每轮只查一个问题；后一个问题必须允许受前一个答案影响（serial adaptive，不并行批量搜索、不在 Q1 开始时预写 Q2/Q3 最终答案）。
- 由 `phdscout-adaptive-research` 决定 NEXT QUESTION + WHICH SKILL/SOURCE FAMILY + STOP OR CONTINUE；实际检索仍由 focused Skills / 普通 axis research 完成（handoff 见 §8 表 / Skill）。不得在 adaptive Skill 内重新实现如何查 DBLP / roster / route / verification reconciliation。
- stop 时写 `stop_reason`（canonical §19.5 conceptual semantics）与 `remaining_gaps`；Unknown 继续是 Unknown。
- Adaptive stop != axis terminal；Completion / Sufficiency / Verification 仍按 §D / [[99-System/Deep Dive证据充分性标准]] / §K 各自独立判断。

### M.3 记录位置与 Source of Truth

- `adaptive_research_version` + `adaptive_research` audit block 写进 `08-Logs/<Deep Dive Log>`（同 Log 的 `canonical_state: false` 完全合适）；不复制进 Advisor、不成为 Evidence fact / Decision state。
- 每轮产生的可追溯事实仍按 Evidence 流程写入 `05-Evidence/`（SOURCE/SYNTHESIS 均可被 round evidence_refs 引用）。
- round `evidence_refs` 允许空：仅当真实 blocked / not found（`result_summary` 必须说明）。

### M.4 机械校验边界

AR 规则族只做 structure/invariant（数据模型 §19.9）；"问题是否真的最有价值"属语义判断与 Agent/QA review，不由 validator 证明。pilot / Adaptive Deep Dive 期间禁止 runtime Skill patch、schema patch 或 adaptive validator 语义修改；发现 blocking defect → 如实记录并 STOP。

## N. Coverage + Discovery（V1.3 Phase 5）

适用于：**regional coverage audit / residual discovery targeting / coverage stop decision**。canonical coverage audit contract 见 [[99-System/数据模型与字段规范]] §20；执行层 planner Skill：`.agents/skills/phdscout-coverage/SKILL.md`（HOW）；unit 内候选发现 handoff `.agents/skills/phdscout-advisor-discovery/SKILL.md`。本节约束触发与收口纪律，不复制 §20 字段表或 enum。

### N.1 何时做

- 需要回答"候选池覆盖了哪些范围 / 哪些已扫描 / 哪些部分扫描 / 哪些被阻断 / 下一轮 discovery 投哪里"。
- 对一个 `type: regional-scan` 建立/更新 coverage audit（`coverage_audit_version: 1` + `coverage_audit`），或对既有 scan 做 residual 定位。
- 决定某次 discovery wave 何时停止。

### N.2 纪律

```text
COVERED != 保证无漏网导师（只表示 protocol-complete within declared scope）
COMPLETE != internet exhausted（OPEN_WORLD 的 COMPLETE = CURRENT_DISCOVERY_WAVE_COMPLETE）
DECLARED_SET → 所有 declared units 必须列出；COMPLETE 要求 all in-scope units COVERED
OPEN_WORLD → 禁止假 denominator / "全省覆盖率"
COVERED/PARTIAL/BLOCKED/STALE 行必须有 evidence_refs；OUT_OF_SCOPE 必须有 note
NO persisted coverage percentage（只在 read-only report 输出 DECLARED_SCOPE_COVERAGE）
```

- 每 coverage wave 只选 **exactly one** target regional scan 与 **exactly one** residual unit；完成后更新 unit state / residuals / stop_reason / discovery_status，其余 residual 保留。
- 由 `phdscout-coverage` 决定 WHERE NEXT + scope accounting + stop；`phdscout-advisor-discovery` 只在该 unit 内做 lightweight discovery，不选择下一个区域。
- Phase 5 discovery = LIGHTWEIGHT ONLY：不自动 Deep Dive、不自动 promote P2、不自动改 status/priority、不自动联系；`NO_CANDIDATE_FOUND_UNDER_PROTOCOL ≠ NO_RELEVANT_ADVISOR_EXISTS`。

### N.3 收口

- coverage audit block 是 regional-scan 的 optional generic audit 记录，不复制进 Advisor/Evidence/Decision；Advisor current state 唯一 owner 不变。
- 新发现候选按既有 discovery discipline 处理（正式 Advisor 或留在 regional-scan body / Evidence），不强行为 coverage 数量 formalize。
- 机械校验由 COV 规则族（数据模型 §20.10）执行；legacy regional-scan 无 coverage audit 合法（NO MASS MIGRATION）。read-only coverage report：`tools/validate/coverage_report.py`（OFFLINE / NO NETWORK / NO FILE WRITES）。

## O. Publication Research Engine（V1.3 Phase 6）

适用于：**structured publication corpus 的确定性机械处理**（parse / normalize / dedupe / window filter / counts / repo comparison）。canonical 见 [[99-System/数据模型与字段规范]] §21；执行层 HOW 仍在 `.agents/skills/phdscout-publication-corpus/SKILL.md`（engine 是 tooling layer，不创建独立 Skill）。Engine 位置 `tools/publication-research/`。

### O.1 何时用

- structured publication source（如 DBLP author profile XML）规模足够、手工 normalization/dedupe 易错时。
- 需要对目标 Advisor 做 reproducible corpus counts / window / repo-ledger 对比。

### O.2 纪律

```text
Engine 不访问网络（输入 = local snapshot）
Engine 不自动写 Evidence / Advisor / 不 git add
source_record_type != canonical publication_type
dedupe = DOI exact / title+year deterministic；metadata conflict 不 silently merge
Engine 不选代表作、不定 research identity、不做 author merge
publication_research audit 只在 SYNTHESIS advisor Evidence（§21.6）
attributed + excluded + ambiguous == window_record_count
```

- canonical flow：research question → phdscout-publication-corpus → 识别 source → Web Access Resilience 取 local snapshot → Engine（parse/normalize/dedupe/filter/count）→ Agent semantic attribution → 若有 identity ambiguity 则 phdscout-identity-resolution → Agent 选 representative → paper type/full-text checks → SOURCE → SYNTHESIS（audit + representative ledger）→ synthesis → verification if high-impact → Advisor if justified。
- Engine 输出「not represented」≠「must add」；全 corpus 不进 publication_ledger。

### O.3 收口

- `publication_research` audit block 是 SYNTHESIS Evidence 的 optional audit 记录（不保存论文 rows）；legacy Evidence 无 block 合法（NO MASS MIGRATION）。
- 机械校验由 PR 规则族（数据模型 §21.7）执行；engine 自身 pytest 离线 deterministic（CI step）。

## P. DM Track 决策支持只读工具（DM-1）

> Track 语义、scope、状态与开源 pattern 内化 canonical 于 `99-System/Discovery-Matching-Optimization-Roadmap.md`。本节点到即止，不复制全文。

- **`investigation_queue.py`**（READ ONLY / OFFLINE / NO NETWORK / NO FILE WRITES / `--as-of` 必填）：
  回答"在既有规则下，下一位最值得 inspect 谁"。四段式输出 A（P0/P1 mandatory backlog）/
  B（material reassessment trigger watch，REASSESSMENT_CANDIDATE，不自动 Deep Dive）/
  C（selective P2，DISPLAY ORDER ONLY，绝不自动 promotion）/ D（coverage residuals 只读）。
- **`match_quality_report.py`**（同上）：回答"既有 match judgment 多可信/多完整/多 current"。
  不是新 score：不产出质量分/置信度百分比；blank 维度保持 UNKNOWN；legacy vs typed 分明；
  Verification 缺省 ≠ 已验证；blank blocker ≠ CLEAR。
- **纪律**：queue 不是 score、score 不是录取概率；P2 不会因 P1 backlog 清零而变 mandatory；
  legacy Deep Dive 不静默升级为 typed；这两个工具是 derived decision support，**不改任何
  Advisor / Evidence / Coverage / Comparison / Contact 状态**。
- **CI**：两个工具均以显式 `--as-of` 跑 offline read-only smoke；runtime derived 输出不写 repo。

## Q. DM-2 Broad Lead Discovery / OpenAlex Lead Provider V1

DM-2 只增加 discovery recall，不判断 truth。Coverage 仍拥有 WHERE NEXT；若为 coverage-driven
run，先锁定 scope，再运行 `tools/discovery/openalex_leads.py`，最后把 NON-CANONICAL leads
handoff `phdscout-advisor-discovery` 做官方来源轻量核验。

```text
explicit query manifest → network provider snapshot → offline deterministic lead manifest
→ advisor-discovery official verification → identity gate if needed → formal Advisor if justified
```

- query/snapshot/lead manifest 全是 runtime artifact，不新增 `type: lead` 或 `03-Leads/`。
- Work 以 OpenAlex Work ID 去重；Author lead 以 OpenAlex Author ID 聚合；同名不同 ID 不合并。
- 仅 target Institution ID 命中的 authorship occurrence 可形成 lead；affiliation 只称
  `MATCHED_WORK_AFFILIATION_SIGNAL`，不代表当前任职。
- repo name comparison 只做 exact normalized hint，不是 identity resolution。
- Network fetch 显式写 repo 外 snapshot；analyze OFFLINE / deterministic / repo read-only；CI 仅跑 fixture。
- 新 query manifest 必须显式 `corpus`，request/snapshot 保留；fetch 与 analyze output 都拒绝 repo 内路径。
- 不建 Advisor/Evidence/Decision/Contact、不改 coverage state、不评分/排序/推荐。
- **CI**：只跑 synthetic regression 与 fixture analyze smoke；禁止 OpenAlex network / API key。

## R. DM-3 Auditable Screening / Exclusion Ledger V1

当 `phdscout-openalex-leads-v1` handoff 给 `phdscout-advisor-discovery` 完成官方来源轻量筛选后，按
数据模型 §23 将 Evidence-backed immutable event 追加到目标 `type: regional-scan` 的唯一
`lead_screening_ledger`。Provider Author ID + scope 是 identity；name hint 不是 identity。

```text
DM-2 runtime lead → lock deterministic batch → official-source lightweight screening
→ SOURCE Evidence → append screening event → read-only screening_report
```

- `EXCLUDE_CURRENT_SCOPE` 只对当前 scope/Profile 有效；official page 未找到默认 UNRESOLVED。
- `ALREADY_TRACKED` 需要官方/identity Evidence + 可解析 formal Advisor，不能由 name hint 自动产生。
- correction 追加 superseding event，不覆盖旧 row；同一 lead/scope 只允许一个 active event。
- `screening_report.py` 只按 `(provider, OpenAlex Author ID, scope_unit)` exact compare，不做姓名/fuzzy
  matching，不采取自动行动。
- 不建 Lead entity、不评分/排优先级、不自动建 Advisor、不启动 Deep Dive/Contact。

## S. DM-4 Two-Stage Batch Discovery / Screening Priority V1

用户明确授权 DM-4 时，Stage 1 先用 `screening_batch_plan.py plan` 将 DM-2 manifest、DM-3 active
state、显式 runtime policy 与 `--as-of` 合成 repo 外 non-canonical work queue。Policy/profile 不匹配、
重复 Author ID 或 repo 内输出一律 fail closed。Bucket 与 tie-break 以 DM Track roadmap §15 为准；
队列不是 score/ranking/fit/probability。

```text
static exact-head CI → freeze runtime → deterministic double-run
→ docs-only batch lock commit + exact-head CI
→ locked leads only official-source lightweight screening
→ append exactly one DM-3 event per locked lead → verify exact set
```

- `ACTIVE_ALREADY_SCREENED` 不再进入新批次；`DUE_RECHECK` 单列且不占 batch slot。
- batch lock 后不允许 replacement；找不到充分官方证据时写 `UNRESOLVED`，不能换人。
- Stage 2 由 `phdscout-advisor-discovery` 执行，仅核验 identity/current role/role kind/doctoral route
  signal/broad research relevance/existing formal Advisor；不得扩张为完整 corpus、mentoring、funding、
  graduation、评分、priority、Deep Dive 或 Contact。
- 每条 locked lead 最终追加一条 Evidence-backed DM-3 event；Evidence 优先复用，新增 SOURCE 按网页
  source boundary 拆分，不机械“一人一条”。
- `screening_batch_plan.py verify` 必须得到 exact selected set、scope 与 batch ID 全部一致，且
  missing/extra/replaced/wrong-scope 均为 0，才可进入 pilot commit。
- 完成一个 batch 后 STOP；不得自动生成下一批或进入 DM-5。

## T. DM-5 Capability Bridge / Match Explanation V1

DM-5 只在用户明确授权后运行，用 current Profile capability inventory 与既有 Advisor Evidence 解释
“什么直接覆盖、什么可迁移、什么需新学习、什么仍未知”。Canonical contract 见数据模型 §24。

```text
static contract/report/tests exact-head CI
→ freeze DM-5 engine
→ existing Applicant Evidence → Profile capability inventory commit + CI
→ freeze inventory
→ docs-only exact pilot Advisor lock + CI
→ existing Advisor Evidence → 仅锁定 Advisor 的 capability_bridge
→ double-run deterministic reports + narrative reconciliation
→ pilot commit/CI → frozen replay → docs-only finalization/CI → STOP
```

- Profile inventory 只允许 demonstrated、Evidence-backed capability，每项必须写清“不证明什么”；
  `capability_inventory_version` 与 `profile_version` 分离，不改既有 score binding。
- Advisor requirement 是 evidence-backed current research capability need，不是招生硬条件；CORE/
  SECONDARY 与 DIRECT/TRANSFERABLE/NEW_LEARNING/UNRESOLVED 只使用 §24 冻结语义。
- pivot cost 只由 CORE mappings 机械派生；它是适配类别，不是 score、ranking、推荐或录取概率。
- Report 只渲染 persisted bridge；禁止 prose regex、keyword、embedding 或 LLM black-box 自动生成。
- Pilot 期间 runtime 与 inventory 分别在各自 exact-head CI 后冻结；发现缺口写 UNRESOLVED 或 STOP，
  不边做 bridge 边补引擎/能力清单。
- Structured bridge 与 Advisor/Comparison/Deep Dive narrative 人工对照为 CONSISTENT / MORE_PRECISE /
  CONFLICT。CONFLICT 时不改 score/status/priority，停止 closure 等待外部审核。
- 不新建 Evidence/Advisor/Decision/Comparison/Contact，不启动 Deep Dive/联网研究，不改变 coverage、
  DM-3 events、DM-4 policy 或 Phase 7 状态。

## U. Application Decision / Trigger Workflow（V1）

申请决策层只读取当前 Profile、School/Admission Ledger、Evidence、Advisor、Decision 与 Contact；规范见 [[99-System/Application-Decision-Layer]]；执行入口为 `.agents/skills/phdscout-application-trigger/SKILL.md`。它输出 Dashboard 与 `canonical_state: false` 的 Comparison snapshot，不新增 canonical 字段、实体、状态或枚举。

当 trigger 出现时按以下顺序执行：

```text
SOURCE Evidence
→ applicability/currentness review
→ targeted canonical-owner update
→ material strategy/lifecycle change? add Decision : no change? no Decision
→ refresh Dashboard / Comparison
```

- **Applicant trigger**：代表作 accepted/published、英语新成绩、学位路线（学博/专博）选择、博士学科范围或职业偏好等用户直接确认的策略变化、毕业或推荐人事实变化；更新 Profile 既有字段与策略历史，再定向重审受影响 route/Advisor。个人偏好直接确认不应伪造外部 SOURCE Evidence；Profile 学科开放不自动证明跨考资格或触发全库重评。
- **Institution trigger**：2027 章程、学院细则、目录、个人列名、quota 或英语/成果规则发布；更新 Admission Ledger，严格分离 target/reference cycle，再定向重审 School/Advisor。
- **Advisor trigger**：官方招生/导师目录、研究与平台重大 current 变化或真实直接回复；建立 SOURCE Evidence 后更新对应 Advisor。真实回复中的 material fact 进入 Evidence。
- **Time trigger**：既有 `next_action_date` 到期只显示 `REVIEW_DUE` 并进入人工复核；不得自动修改 status、priority、score、blocker/veto 或创建 Contact/Decision。

`PREP_NOW` 只表示材料准备价值，不授权 Contact；`WAIT_2027_RULE`、`WAIT_APPLICANT_TRIGGER`、`WAIT_ADVISOR_AVAILABILITY`、`CONDITIONAL_ROUTE`、`HOLD`、`EXCLUDE` 只属于 Comparison snapshot。P2 仍是 selective pool，不因 P1 backlog 清零自动升级。不得把论文 revision 写成 accepted/published，不得把预计窗口写成官方发布日期。
