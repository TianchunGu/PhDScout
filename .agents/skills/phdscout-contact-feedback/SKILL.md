---
name: phdscout-contact-feedback
description: 'Inbound contact feedback discipline for the PhDScout vault: record a REAL reply / meeting / phone / WeChat interaction as an ACTUAL contact, route material facts into SOURCE Evidence (advisor direct reply), reconcile ledgers and Advisor synthesis only when justified, and plan follow-ups. Use ONLY when the user supplies an actual reply or real meeting notes. Never simulate a reply or invent advisor feedback.'
---

# phdscout-contact-feedback — Contact Feedback（HOW-only，只在真实回复时运行）

Phase 7（Contact / Feedback V1）的 inbound 处理 helper。**HOW-only**；本 Skill 只在用户提供真实沟通材料时运行，不在 reusable instructions 中保存某次任务的反馈/pilot 状态。

## 激活条件（用户提供以下任一真实材料）

```text
user supplies actual reply
real meeting notes
real phone notes
real WeChat conversation
```

```text
禁止 simulate reply
禁止 invent advisor feedback
```

## 必读

- `99-System/数据模型与字段规范.md` §22.2 / §22.4 / §22.6–22.9（ACTUAL 字段、兼容矩阵、来源与回复处理），涉及 material fact 时同时读 §6 / §10 及命中的 ledger 章节。
- `99-System/Agent工作流.md` §F、目标 Advisor、既有 Contact 与相关 Evidence；使用 `90-Templates/联系记录模板.md`，不复制 schema/枚举/状态特定门槛。
- 涉及重新评分、申请资格或匹配判断时按 `AGENTS.md` §2.1 读取 current Profile 与完整评分规则。

## Feedback workflow

```text
actual communication
→ create/update ACTUAL Contact（09-Contacts/，record_state: ACTUAL）
→ extract factual claims
→ material fact?
     yes → SOURCE Evidence（导师直接回复，reliability A-，按实际事实调 currentness）
     no  → Contact only（courtesy reply；不造 Evidence）
→ reconcile existing Evidence
→ update Admission / Project / ... ledger if justified
→ re-evaluate score if a fact changes a dimension
→ Advisor current synthesis
→ status / strategy change?
     yes → Decision（Contact 不自动改 status）
→ next_action / follow_up
```

## Direct-reply Evidence 形态（material fact 时）

material fact 例如：2027 是否招生、是否有名额、是否接受跨校背景、需要何种准备、
团队项目/方向、毕业或培养要求。

按数据模型 §6 / §10 / §22.9 建立 SOURCE Evidence，记录真实来源、日期、适用对象和周期；导师直接回复按既有 A- 口径处理。`currentness` 按具体事实判断，不能因“刚收到回复”就预填 CURRENT 或把历史事实升级为当前事实。

## Contact != Evidence

```text
Contact 文件存在 ≠ 直接改 Advisor score
正确链：actual reply → Contact record → material fact → SOURCE Evidence
      → synthesis / ledger → Advisor（若 justified）
```

## Courtesy reply

只有「谢谢 / 已收到 / 欢迎报考官网」且无新 material fact：

只记录真实 Contact，不造 Evidence；引用字段按 canonical §22.8–22.9 填写。

## Negative / qualified reply 纪律

高价值 A- Evidence，但必须区分 scope，禁止过度推广：

```text
2027 no personal quota    ≠ never recruits PhD
this year unavailable     ≠ permanent exclusion
方向不合适（今年）         ≠ 永不合适 / 永久排除
```

## ACTUAL 记录与 QA

从 `90-Templates/联系记录模板.md` 填写实际事件，按 canonical §22.2 / §22.4 / §22.6–22.8 核对真实日期、渠道与方向、结果、follow-up、reply_to、Evidence 引用和 Advisor 生命周期兼容性。模板中的邮件示例不预设本次事件渠道或方向，会议/电话按真实事件记录。

新事件按数据模型的联系路径存入对应学校、导师目录；查找既有记录时兼顾根目录历史文件。

更新前后核对 Advisor 差异；任何 status 变化以及实质策略变化均按既有 Decision 规则处理，不由 Contact 自动推导。精确 stage 后运行 staged validator（CT*）；校验通过不证明沟通确已发生。

## 铁律

```text
receiving a reply is not automatically changing the Advisor decision
status change（已联系 → 已回复 / 进一步沟通）仍要求 Decision
Advisor = current state；Evidence = fact；Contact = history/workspace；Decision = change
无真实沟通材料 → 本 Skill 不运行
```
