---
name: phdscout-contact-preflight
description: 'Contact preflight discipline for the PhDScout vault: prepare a personalized, evidence-backed outreach DRAFT (never send) for an Advisor at status 准备联系 (or a follow-up draft after an existing contact). Use when the user asks to prepare outreach, draft a first contact email, or draft a follow-up, or for a Phase 7 contact-preflight pilot. Drafting is NOT contacting: this skill only ever produces record_state DRAFT material and never sends messages or changes Advisor status.'
---

# phdscout-contact-preflight — Contact Preflight（HOW-only，DRAFT ONLY）

Phase 7（Contact / Feedback V1）的执行层 helper。**HOW-only**：本 Skill 只教如何准备一份
真实、个性化、可追溯的 outreach DRAFT；**绝不发送、绝不改 Advisor status、绝不创建
Decision**。`type: contact` 的 record_state=DRAFT 是唯一产出物（canonical 数据模型 §22；
validator CT* 规则族）。

## 激活条件

```text
user asks to prepare outreach / draft a first contact email / draft a follow-up
Advisor.status = 准备联系（或既有 contact 后的 follow-up draft）
contact preflight pilot
```

## 必读（保持最小作用域，不重做完整 Deep Dive）

先读 `99-System/数据模型与字段规范.md` §22.2 / §22.4–22.8 的字段、DRAFT 门禁与生命周期兼容规则，并使用 `90-Templates/联系记录模板.md`；Skill 不维护第二份 schema、枚举或兼容矩阵。邮件时间和同校联系观察期读取 `99-System/Agent工作流.md` §E.1；按该节核对实际联系与已排定邮件，不自行复制排期规则或扩大授权。

用户单独要求查小红书口碑时，先 handoff `phdscout-xiaohongshu-reputation`；它是可选阅读
环节，不是所有草稿的新增强制门槛，也不授权真实检索或推进 Advisor status。
未核实匿名评价/指控不得当作事实写入联系邮件；检索完成不自动启动本 Skill。

```text
01-Profile/博士申请画像.md        （已确认的当前事实及第 3.6 节套磁邮件措辞）
target Advisor 档案               （status / priority / email / next_action）
latest applicable Evidence        （研究 fit / 当前角色与招生相关 / 最近一条具体线）
latest Deep Dive Log（若存在）
relevant Decision（若存在）
existing Contact history（09-Contacts/；确认是否已 ACTUAL 联系过）
```

必要时可 use/load `phdscout-publication-corpus` / `phdscout-admission-audit` 只用于确认
message 中 material claim——不重做完整 Deep Dive。

## Preflight gates（10 问，逐条回答）

```text
1. Advisor currently worth contacting?
2. lifecycle status allows drafting?（逐项按数据模型 §22.5 / §22.7 核对）
3. recipient email/contact channel is actually known?
4. recipient contact info is source-backed?
5. why contact this person?
6. what 1-2 research points are safe to mention?
7. what applicant facts are safe / current?
8. what unknowns must NOT be presented as facts?
9. what specific ask should the first message make?
10. has this Advisor already been contacted?
```

## Recipient / email 纪律（禁止）

```text
NO guess email
NO construct email from naming convention
NO assume outdated homepage email is current
NO invent recipient channel
```

如果 email blank / unverified / conflicting：

```text
preflight result = NOT_READY
仍可生成 content draft（无 recipient address），
但不得标 READY_TO_SEND / 不得创建 ACTUAL contact。
```

## Draft 写作纪律

首封 exploratory contact 应该：concise / specific / personalized / evidence-backed。
常用结构：

```text
subject
brief self-introduction
1-2 specific fit anchors（target-specific research anchor）
current relevant work / skills（applicant-specific fit anchor）
one clear exploratory question / request
polite close
```

禁止：长篇论文综述、过度吹捧、虚构阅读全部论文、「您的方向与我完全一致」、
虚构项目能力、虚构 paper acceptance、虚构 2027 名额、过度承诺。

## Profile 纪律

只使用 `current_profile` 已确认事实。projected Profile（计划成果）如提及必须明确
`planned / expected`——绝不把 future paper acceptance / future 成果写成 current fact。

写入邮件正文的成果与署名表述须遵循 [博士申请画像第 3.6 节](../../../01-Profile/博士申请画像.md#36-成果口径说明) 的套磁邮件措辞。草稿交付前按该节核对。

## DRAFT factual traceability

DRAFT Contact body 至少包含（便于用户人工 review）：

```markdown
## Contact Preflight
- Why this Advisor:
- Recipient/channel verification:
- Evidence used:
- Unknowns intentionally not claimed:

## Draft
### Subject
...
### Body
...

## Send Gate
EXTERNAL_SEND_AUTHORIZED = NO
RECORD_STATE = DRAFT
READY_FOR_USER_REVIEW = YES / NO
Reason: ...
```

## DRAFT 记录与 QA

从 `90-Templates/联系记录模板.md` 填写草稿，按 canonical §22.2 / §22.4–22.8 逐项检查字段、日期/结果、方向、证据引用、reply_to 与 Advisor 生命周期兼容性；不以模板示例或本 Skill 的写作建议替代 canonical 门禁。`basis_evidence_refs` 选择支撑正文实质 claim 的必要 Evidence，不为凑数量添加无关引用。

新草稿按数据模型的联系路径存入对应学校、导师目录；查重时同时检查根目录中的历史记录。

交付前检查 Send Gate 与实际草稿一致，再精确 stage 并运行 staged validator（CT*）；机械通过不证明 recipient 或正文事实真实。

## 铁律

```text
DRAFT != 已联系
DRAFT 创建 = Advisor status 不变 = 无 Decision
不以起草日期冒充真实联系日期；字段约束按 canonical §22.5
EXTERNAL_SEND_AUTHORIZED = NO 是最终默认
首个 Phase 7 pilot 的终态是 READY_FOR_USER_REVIEW，不是 MESSAGE_SENT
```

本 Skill 的 DRAFT-only 边界不撤销用户对具体发送动作的另行明确授权；若已获该授权，结束草稿流程后按 `AGENTS.md` §4.4 / 工作流 §E–F 执行与记录，不能把草稿或 READY_FOR_USER_REVIEW 当作真实发送证据。
