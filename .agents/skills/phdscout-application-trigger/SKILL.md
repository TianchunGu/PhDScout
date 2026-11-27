---
name: phdscout-application-trigger
description: "Execute a real applicant, institution, advisor, or time trigger refresh for the Application Decision read-model with minimal impact-set review, canonical-owner routing, and fail-closed stop boundaries. HOW-only; never an eligibility engine or outreach executor."
---

# Application Trigger Skill

## 定位

本 Skill 是 Application Decision Layer 的执行入口，不是新的 canonical state、schema、entity、enum、评分器或资格判定器。只在用户报告或 Agent 已从现有可追溯来源发现**真实 trigger**时启用；没有事实变化时执行 time-review，不把搜索计划或猜测写成 trigger。

不负责：全国/区域 discovery、完整 Deep Dive、自动 admission eligibility、自动 ranking、自动联系或发送任何外部消息。需要这些动作时，按 handoff 停止并转交已有 Skill 或等待用户授权。

## 必读顺序

每次执行先读取：

1. `AGENTS.md`；
2. `01-Profile/博士申请画像.md`；
3. `99-System/Application-Decision-Layer.md`；
4. `99-System/数据模型与字段规范.md`；
5. `99-System/Agent工作流.md`；
6. 受影响学校/学院与培养单位档案；
7. 受影响导师档案；
8. 支撑 trigger 的现有 `05-Evidence/`；
9. 需要对照时读取现有 `06-Comparisons/`，但不把 snapshot 当 current truth。

若 trigger 涉及招生制度，必须同时确认 target/reference cycle、专业、学院/培养单位与适用性；不能把 guide、目录、学院细则、个人列名和 quota 合并成一个事实。

## 四类 trigger

- **APPLICANT**：核心在投/已录用论文、英语成绩、目标学位路线（如专博/学博 route）、毕业时间或推荐人事实发生可证实变化；用户直接确认的博士学科范围、兴趣、职业偏好等申请策略变化。
- **INSTITUTION**：目标周期章程、学院细则、专业目录、导师目录、个人列名、personal quota、英语/成果规则发布或修订。
- **ADVISOR**：官方招生/导师目录、导师研究/平台的重大 current 变化，或真实直接回复中的 material fact。
- **TIME**：既有 `next_action_date` 达到当前本地日历日期，触发人工 review；时间本身不等于新事实。

同一事件只选一个主 trigger class；其他受影响对象放入 impact set，不创建新 trigger 记录。

## 固定执行顺序

```text
确认真实事件
→ 建立或定位 SOURCE Evidence
→ review applicability / currentness
→ 找出最小 canonical impact set
→ 只更新既有 owner
→ 判断是否需要 Decision
→ refresh Dashboard / Comparison
→ 输出 handoff 或 stop reason
```

### 1. 先确认事件

记录来源 URL、来源类型、抓取日期、关键事实、可信度与真实发布日期（若有）。历史来源只能支撑历史结论；“网页发布日期较新”不自动证明 current。未找到不写成不存在，无法确认则保留 `UNKNOWN`/未决语义。

Time trigger 没有新 SOURCE Evidence 时，只能输出 `REVIEW_DUE` 和人工复核范围；不要为“到期”伪造 Evidence、Decision、Contact 或状态变化。

### 2. 申请人 trigger：论文成果变化特别纪律

申请人自报或既有 Evidence 仍可能只是 revision、未录用、未发表。未来每次状态变化都逐项核实：

- accepted：是否确已录用；
- online：是否已有正式 online publication 证据；
- published：是否正式发表；
- formally published：是否达到目标学校/学院成果目录口径；
- indexed：是否达到该 route 明确要求的检索/数据库证明。

同时核实 DOI、正式作者顺序、venue 与目标 route 的 applicability。不得把 accepted 自动写成 published，也不得因为论文状态变化自动解除英语、推荐人、导师 consent、个人 quota 或其他门槛。

申请人长期事实更新既有 Profile 字段；**直接确认的个人偏好/范围按 Profile 与策略历史记录处理，不为用户偏好凭空建立外部 SOURCE Evidence**。随后只重审受影响的 School/Admission route 与 Advisor，不做全库重算。Profile V4 开放学科不意味着跨专业资格自动满足。

### 3. 机构 trigger：发布状态拆分

分别判断 guide、college rule、catalog、advisor directory、personal listing、personal quota、English/achievement rule 的 target-cycle applicability。2027 guide 或目录发布，不自动推出个人列名、personal quota、导师接收或 route eligibility。更新 Admission Ledger 所在既有 Evidence/School owner，并把未知项继续写为未知。

### 4. 导师与时间 trigger

Advisor trigger 先确认 person-level identity。若同一人已基本确认、但 current primary employment affiliation 在当前官方来源间冲突，转 Agent工作流 §L.5 的 **Bounded Official Affiliation Resolution**：按 bounded official source order 核验，第三方仅作 secondary lead，查后仍冲突则保留 UNKNOWN/UNRESOLVED。不要把 recruiting affiliation 当 employer，不要猜 dual appointment；强证据显示机构变化时 STOP 并转现有 canonical migration / Decision discipline，不自动移动/重命名 Advisor。

真实直接回复中的 material fact 才能进入 SOURCE Evidence；礼貌回复不制造事实。

Time trigger 只围绕既有 `next_action` / `next_action_date` 做人工复核。可补充已证实的 Evidence 或调整既有 action date；禁止自动改 `status`、`priority`、`score`、`hard_blocker_status`、`veto_risk_status`、`investigation_status`，也禁止自动解除未知。

`person identity ambiguity` 仍转 `phdscout-identity-resolution`；`admission route / quota / eligibility ambiguity` 转 `phdscout-admission-audit`。归属冲突本身不创建 identity_ledger，除非同时命中真正的人级身份歧义。

## Impact set 与决策门

用最小集合列出受影响的 School、Admission route/Evidence、Advisor 与 Applicant Profile 字段。不得因为一个 trigger 进行 128 位导师的无差别重评；只有共享该事实或该 route 的对象才进入 targeted review。

只有以下情况才新增 `07-Decisions/`：Advisor lifecycle status 改变，或 priority/blocker/veto/score/研究匹配等变化实质改变申请策略。单纯补证据、修正 metadata、保持 quota 未知、刷新日期桶，不建 Decision。任何 Advisor status 变化必须保存 `from_status`、`to_status`、理由与关键 Evidence。

触发结果不会自动授权 Contact。若材料准备确有需求，交给 `phdscout-contact-preflight` 生成 DRAFT；没有用户明确授权不发送消息。真实回复才进入 `phdscout-contact-feedback` 流程。

## Handoff 与 stop

- 招生 route、quota、门槛适用性不清：`phdscout-admission-audit`；
- Advisor 的 material unknown 需要完整调查：`phdscout-deep-dive`；
- 人物/作者身份无法排除混淆：`phdscout-identity-resolution`；
- 需要准备外联草稿且用户已明确授权准备：`phdscout-contact-preflight`；
- 只得到线索、来源过时、适用性不明或影响范围无法收口：停止，保留 UNKNOWN/UNRESOLVED，不升级状态。

## No-write replay 输出

历史事件 replay 只用于验证 routing，不回写 canonical 文件。最小报告字段：

```text
TRIGGER_REPLAY = PASS|STOP
TRIGGER_CLASS = APPLICANT|INSTITUTION|ADVISOR|TIME
FACT_OWNER = existing SOURCE Evidence / Profile / School / Advisor owner
IMPACT_SET = minimal affected owners
DECISION_REQUIRED = YES|NO
CONTACT_AUTHORIZED = NO
CANONICAL_WRITE_REQUIRED_IN_REPLAY = NO
```

完成后核对 baseline HEAD、source_refs、Applicability/Currentness、无新 schema/entity、无自动 eligibility、无外联；再运行相关静态 validator。