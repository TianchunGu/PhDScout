---
type: system-spec
version: 1
updated: 2026-11-17
tags:
  - phdscout/system
  - phdscout/application-decision
---

# Application Decision Layer V1

> 本规范定义 2027 博士申请的决策视图与 trigger workflow。它是 read-model / operating workflow，不是新的 canonical state。

```text
APPLICATION_DECISION_LAYER_V1 = YES
APPLICATION_DECISION_LAYER_IS_READ_MODEL = YES
CANONICAL_STATE = NO
NEW_CANONICAL_ENTITY = NO
NEW_ADVISOR_FIELD = NO
NEW_STATUS_ENUM = NO
NEW_PRIORITY_ENUM = NO
NEW_TRIGGER_ENTITY = NO
MASS_MIGRATION = NO
AUTO_ELIGIBILITY_ENGINE = NO
DATABASE = NO
```

## 1. Purpose

把申请人侧事实、学校/学院招生制度、导师当前状态和已存在的历史决策，组织成可复核的 **申请动作队列、条件性路径、等待项和 2027 trigger watch**。目标是回答：

- 现在值得准备什么材料；
- 哪些路径必须等待 target-cycle 规则、目录、个人列名或 quota；
- 哪些路径等待申请人自己的成果、英语或 route 决策；
- 哪些事项只是到期复核，而不是自动状态变化。

本层不回答“是否录取”、不生成新的 Advisor 评分、也不替用户决定是否联系或报考。

## 2. Canonical inputs

| Input | Canonical owner | Application-layer use |
|---|---|---|
| 申请人长期事实、能力、偏好、目标周期 | `01-Profile/博士申请画像.md` | 读取当前 Profile；只引用已核实的论文成果、英语成绩、毕业时间、地域和能力等已有事实 |
| 学校、学院、培养单位层制度综合 | `02-Schools/` | 读取学校/学院适用性、target/reference cycle、route 与发布状态 |
| 来源事实、Applicability、Currentness、typed ledgers | `05-Evidence/` | 支撑招生、论文、培养、平台和风险判断；SOURCE 与 SYNTHESIS 按治理规则区分 |
| 导师当前 score/status/priority/next action/risk | `03-Advisors/` | 唯一读取当前导师 state；不从 prose 推导 current state |
| Lifecycle transition 与实质策略变化 | `07-Decisions/` | 读取历史 transition；不把 Comparison 标签写成 Decision |
| 真实联系事件或 DRAFT workspace | `09-Contacts/` | 读取已存在的 contact history；不创建第二套 lifecycle |
| 策略快照 | `06-Comparisons/`；单导师交流准备可在对应 `09-Contacts/学校/导师/` | 读取既有分析 baseline；不把 snapshot 当 current truth |

本层复用 Advisor 已有 `next_action` 与 `next_action_date`。不得增加 readiness、trigger、eligibility 或 application-state 字段。

## 3. Non-canonical outputs

### 3.1 Dashboard

`[[00-Home/2027申请决策总览]]` 是运行时 DataviewJS read-model：动态读取 Advisor/School YAML，展示当前 portfolio、申请动作、P0/P1 trigger watch、P2 selective pool 和到期复核。它不写库、不改状态、不扫描正文来猜测字段、不触发外联。

执行入口：`.agents/skills/phdscout-application-trigger/SKILL.md`（仅 HOW；不复制本规范的 canonical semantics）。

### 3.2 Comparison snapshot

`[[06-Comparisons/跨校与综合/2026-09-12_2027申请决策视图]]` 是截至指定 `as_of` 与 `baseline_head` 的人工复核快照，`canonical_state: false`。其中的 portfolio label 只属于该 snapshot，不得写回 Advisor、School、Evidence 或 Decision。

允许的 snapshot-only label：

- `PREP_NOW`：现在可准备申请材料，但不等于可以联系或报名；
- `WAIT_2027_RULE`：等待 target-cycle 章程、学院细则、目录或 route applicability；
- `WAIT_APPLICANT_TRIGGER`：等待申请人事实或策略输入；
- `WAIT_ADVISOR_AVAILABILITY`：等待导师当年招生关系、个人列名、quota 或明确 consent；
- `CONDITIONAL_ROUTE`：某一专业/学位类型/英语或成果条件满足后才可重评；
- `HOLD`：当前保留观察，不产生自动动作；
- `EXCLUDE`：当前组合分析中不继续投入，但不是 Advisor `排除` status。

这些是人类可读分析标签，不是 Validator enum、Advisor status、priority 或 score。

## 4. Trigger workflows

所有 trigger 都遵循：**SOURCE Evidence → 适用性/当前性复核 → 更新 canonical owner → 只有实质策略变化才建 Decision → 刷新 read-model**。来源不能被 trigger 本身替代。

### 4.1 Applicant trigger

适用例：核心论文正式录用、在线发表、正式发表或检索，英语/成果/毕业等事实变化，学位路线（学博/专博）选择、博士学科范围及职业偏好等申请人直接确认的策略变更。

1. 外部或材料事实变化先在 `05-Evidence/` 建立或更新 SOURCE Evidence，确认事实状态与适用口径；**用户直接确认的个人偏好/申请范围属于 Profile 自述事实**，直接由 Profile 与相应策略 Decision/变更日志记录，不为此虚构外部 SOURCE Evidence。
2. 将长期事实与直接确认的申请范围写入 Profile 的既有字段/正文；不把“可能发表”写成已发表，也不因为学位学科开放就推断跨专业报考资格已满足。
3. 定位受影响的 School/Admission route 与 Advisor；只做 targeted admission / fit / score 复核。Profile V4（2026-11-17）取消博士学科硬限制，仅授权今后有界发现与定向复核，不自动新增、重评或升降级现有导师。
4. 若 current Advisor status、priority、blocker/veto 或实质申请策略变化，更新 Advisor 并新增 `07-Decisions/`；否则只补 Evidence、Advisor synthesis 与变更日志。
5. 刷新 Dashboard 与 Comparison snapshot；不自动建 Contact、不自动发送消息。

论文成果的当前状态统一读取 [[01-Profile/博士申请画像|申请画像]]。使用论文判断申请条件时，按目标学校、学院和周期分别核对认可的论文阶段、DOI 或检索证明、作者顺序、论文语言及发表载体。

### 4.2 Institution trigger

适用例：2027 章程、学院申请考核办法、专业目录、导师目录、个人列名、quota、英语或成果规则发布/修订。

1. 在 `05-Evidence/` 建立 SOURCE Evidence，记录真实发布日期、target-cycle、适用学校/学院/培养单位和 route。
2. 更新对应 `Admission Ledger`；current 2027 与 historical/reference cycle 分开。
3. 只重审受影响 School 与 Advisor；检查导师个人列名、招生关系和 quota，不能由学校级规则外推个人可招生。
4. 根据新证据更新 Advisor 的现有 blocker/veto、next action、current conclusion 或评分；实质改变申请策略时新增 Decision。
5. 刷新 Dashboard 与 Comparison；未发布不是负面事实，不得写成已排除。

### 4.3 Advisor trigger

适用例：导师官方主页/目录变化、正式招生确认、研究/项目/平台发生 material current change、导师直接回复或公开 consent。

1. 以官方或导师直接来源建立 SOURCE Evidence；身份冲突时先走 identity resolution。若 person-level identity 已基本确认、但 current primary employment affiliation 在官方来源间冲突，先走 Agent工作流 §L.5 bounded official affiliation protocol；recruiting affiliation 不等于 employer，查后未知保持 UNKNOWN/UNRESOLVED。
2. 仅更新该 Advisor 的 current synthesis 与已有字段；高影响 claim 遵守 Independent Evidence Verification。若确认机构变化，先 STOP 并按既有 canonical migration / Decision discipline 处理，不自动移动或重命名 Advisor。
3. status 变化必须有对应 `07-Decisions/`；普通证据补全不机械创建 Decision。
4. 刷新 Dashboard/Comparison；真实 contact 仍受 Phase 7 约束。

### 4.4 Time trigger

当既有 `Advisor.next_action_date` 到期，只生成 `REVIEW_DUE` 的 read-model 显示并排入人工复核队列。时间本身不能自动修改事实、status、priority、score、blocker/veto、Contact 或 Decision。复核后按 Applicant/Institution/Advisor trigger 分流；没有新证据就保持未知。

## 5. Trigger matrix and calendar rules

至少持续覆盖以下 trigger family：

| Trigger family | 典型影响 | 必须重新确认 |
|---|---|---|
| 论文成果状态 | 英语替代、成果门槛、材料评议 | accepted/published、作者顺序、英文/venue、目标学校口径 |
| English result | 资格入口 | 成绩、有效期/考试类型、具体学院/route applicability |
| 2027 target-cycle rules | 申请资格、报名时间、英语/成果门槛 | 章程、学院细则、专业目录、发布日期与当前性 |
| personal listing / quota | 当年导师可申请性 | 个人列名、导师博士资格、quota/计划、培养单位 |
| consent / recommendation | 联系与部分 route 前置条件 | 真实联系事件、导师直接回复、推荐条件；不得模拟 |
| professional route | 学术学位与专业学位等路线差异 | degree type、program code、route-specific rules 与 Profile route choice |

日期窗口可来自既有 Evidence/Comparison 的监控窗口，但预测窗口必须标为预计，不得伪造官方发布日期。

## 6. Decision and Contact boundary

- `Decision` 只记录历史 Advisor lifecycle transition 或实质申请策略变化；Comparison label 不是 Decision，普通到期也不是 Decision。
- `Contact` 是 DRAFT workspace 或真实 chronological contact event。`PREP_NOW` 只表示材料准备价值，不授权发送；没有用户单独授权不得真实外联。
- 真实消息发出前不得把 Advisor 移到 `已联系`；真实回复中的 material fact 先进入 SOURCE Evidence，不自动改变 Advisor。

## 7. Refresh protocol

1. 固定 `as_of`、Git `baseline_head` 和 Profile version。
2. 读取当前 Profile、School/Admission Ledger、Evidence、Advisor、Decision、Contact；确认 canonical owner。
3. 重新计算 Dashboard runtime view；生成 Comparison 时只保存最小、可追溯的分析快照。
4. 审阅 label 的 WHY、TRIGGER、SOURCE_REFS、NEXT_REVIEW；每个 label 都必须能回到证据或 canonical field。
5. 检查 scope guards：无 Advisor/Decision/Contact 意外变更、无 schema/migration 变更、无自动 Contact。
6. 对治理/知识库提交执行精确 stage 与 staged deterministic validator；Dashboard 动态渲染另做实际 surface smoke check。

## 8. Non-goals

- 不新增 YAML schema、canonical entity、Advisor 字段、status、priority、typed ledger 或 trigger entity；
- 不把标签转成 eligibility engine、录取概率、ranking 或 recommendation；
- 不自动修改 Advisor、School、Evidence、Decision、Contact、Profile；
- 不做 mass migration、数据库、claim graph 或全文正文 regex 分类；
- 不自动 Deep Dive、P2 promote、联系、发信或模拟回复；
- 不把开放世界 discovery HOLD 写成全国发现完成，不把 `P2` 变成强制 backlog。
