---
type: system-spec
version: 1.0
updated: 2026-09-13
tags:
  - phdscout/system
  - phdscout/project-memory
---

# PhDScout Project Memory Workflow V1

## 1. Purpose

本工作流用于保存 PhDScout 开发和研究过程中临时出现的想法、待验证问题与下一步动作，避免它们只存在于聊天上下文或短期记忆中。

工作流只有四个动作：

```text
capture -> triage -> promote -> review
```

原则：**先记录，再整理；记录时尽量低摩擦。**

## 2. Boundary

Project Memory 是项目执行层记录，不是申请业务事实的新 owner。

- Advisor current state 仍由 `03-Advisors/` 持有；
- 来源与事实仍由 `05-Evidence/` 持有；
- lifecycle / strategic transition 仍由 `07-Decisions/` 持有；
- Deep Dive completion 仍由对应 `08-Logs/` Deep Dive Log 持有；
- System / schema / governance 仍由 `99-System/` 持有。

因此，Idea Inbox 中的判断、猜想、URL 或下一步都不能直接替代 Evidence、Advisor 或 Decision。

## 3. Files

```text
00-Home/PhDScout-项目工作台.md     # 项目执行 read-model
08-Logs/综合与其他/Idea-Inbox.md           # 唯一低摩擦捕获入口
90-Templates/项目灵感模板.md     # 插入 Inbox 的块模板
90-Templates/PhDScout-Project-Memory-Agent-提示词.md
99-System/Project-Memory-Workflow.md
```

`Idea-Inbox.md` 采用一个文件持续追加，不要求每个 Idea 单独建文件。

## 4. Idea record

Capture 时只要求：

```markdown
## IDEA-YYYYMMDD-NNN — 简短标题

- captured_at: YYYY-MM-DD
- status: INBOX
- raw_capture: |
    用户原始想法。
```

`raw_capture` 原则上保留原样。后续理解变化写在 triage 字段，不覆盖原始想法。

Triage 后可补：

```markdown
- kind: research | feature | workflow | data | qa | writing | other
- value: 为什么值得做
- next_action: 一个最小可执行下一步
- related: [[...]]
- duplicate_of: IDEA-...
- promoted_to: 正式执行或记录载体
- last_reviewed: YYYY-MM-DD
- close_reason: 完成、合并、放弃或被替代的原因
```

这些字段仅属于 Project Memory，不属于 PhDScout 申请业务 schema。

## 5. Status

Idea Inbox 只使用六个项目级状态：

| Status | Meaning |
|---|---|
| `INBOX` | 已捕获，尚未整理 |
| `NEXT` | 值得推进，已有明确下一步 |
| `ACTIVE` | 当前正在执行 |
| `PARKED` | 有价值，但当前不推进 |
| `PROMOTED` | 已提升到更正式载体 |
| `CLOSED` | 已完成、合并、放弃或被替代 |

这些状态不得映射或覆盖 Advisor lifecycle / priority / investigation status。

## 6. Capture

当用户表达“记录这个点子”“这个以后可以做”“别让我忘了”等意图时：

1. 读取 `08-Logs/综合与其他/Idea-Inbox.md`；
2. 分配唯一 Idea ID；
3. 追加最小记录；
4. capture-only 到此结束，不自动扩大当前任务范围。

ID 格式为 `IDEA-YYYYMMDD-NNN`。同一天从 `001` 递增；分配前检查当天最大已有序号，不复用旧 ID。

## 7. Triage

整理 `INBOX` 时逐项确认：

1. 它解决什么问题；
2. 是否与已有 Idea / Issue / Roadmap 重复；
3. 是否值得继续；
4. 最小下一步是什么；
5. 是否应该提升到正式载体。

捕获阶段采用保守去重：疑似重复也先保留。真正合并时保留旧记录，并用 `duplicate_of` 或 `close_reason` 指向主项。

## 8. Promote routing

| Idea 类型 | 优先去向 |
|---|---|
| 明确的软件功能 / 多步实现 | GitHub Issue 或 implementation roadmap |
| 需要搜索、验证、实验的问题 | `08-Logs/` 调查日志；形成事实后再进入 `05-Evidence/` |
| 新来源支撑的申请业务事实 | `05-Evidence/`，再按现有 owner 更新 |
| 实质申请策略 / lifecycle transition | 满足规则时进入 `07-Decisions/` |
| 系统规范、schema、Agent 架构 | `99-System/` 与现有治理流程 |
| 一次性小修 | 直接 commit，并在 Idea 中记录 `promoted_to` |

`PROMOTED` 只表示后续已有正式载体，不等于任务已经完成。

不要把每个灵感都创建为 Issue。通常至少具备明确 deliverable、多步执行、跨 session 跟踪、acceptance criteria 或依赖关系中的两项，再考虑 Issue。

## 9. Review discipline

开始一轮 PhDScout 工作前：

1. 看 `00-Home/PhDScout-项目工作台.md`；
2. 看 `ACTIVE` 与 `NEXT`；
3. 快速扫 `INBOX`；
4. 必要时复查 `PARKED`；
5. 再进入当前研究 / 编码任务。

工作过程中出现不属于当前 scope 的好点子时，不扩 scope，直接 Capture。

结束较大任务后：

- 捕获新旁支；
- 已有 Idea 若已有正式载体则标 `PROMOTED`；
- 真正完成或明确放弃则 `CLOSED`；
- 不要求每个 commit 都对应一个 Idea。

## 10. Agent discipline

- capture-only 默认不进行额外 web research，除非用户同时授权；
- capture-only 不自动创建 Evidence / Decision / Contact；
- 不把不确定猜想升级为申请业务事实；
- 不因整理 Inbox 自动执行所有 `NEXT`；
- 对 `raw_capture` 保持可追溯，不静默重写；
- 与 `AGENTS.md` 或其他 `99-System/` 规则冲突时，以现有高优先级规则为准。

## 11. Skill boundary

V1 暂不新增 `phdscout-project-memory` Skill。现有 `.agents/skills/` 属受治理的 HOW-only execution layer；Project Memory 先作为轻量 operational workflow 运行。

只有实际使用证明 capture / triage / promote / review 已形成稳定、可复用的触发模式，并按届时有效的 Governance 获得授权后，再考虑升格为 Skill。
