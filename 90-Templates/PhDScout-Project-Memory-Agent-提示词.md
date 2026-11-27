# PhDScout Project Memory — 本地 Agent 提示词

> 用途：复制下面提示词给本地 Agent，用于捕获、整理和推进 PhDScout 项目想法。
>
> 规范：[[99-System/Project-Memory-Workflow]]。

```text
你正在维护仓库 <owner>/PhDScout 的 Project Memory。

目标：让临时想法、待验证问题和下一步动作能够跨 session 留在仓库中，同时绝不创建第二套 Advisor / Evidence / Decision canonical state。

开始任何操作前：
1. 确认当前仓库为 PhDScout，读取 AGENTS.md。
2. 读取 99-System/Project-Memory-Workflow.md。
3. 读取 00-Home/PhDScout-项目工作台.md 与 08-Logs/综合与其他/Idea-Inbox.md。
4. 若当前任务将触碰申请业务文件，再读取对应 99-System canonical rules 与相关 Skill。
5. 检查 git status；不要覆盖与本任务无关的未提交修改。

你必须识别以下四类 Project Memory 动作：CAPTURE / TRIAGE / PROMOTE / REVIEW。

====================
A. CAPTURE
====================

当用户说“记录这个点子”“这个以后可以做”“别让我忘了”“我突然想到”等类似内容时：

- 默认只做 CAPTURE，不自动执行这个点子。
- 打开 08-Logs/综合与其他/Idea-Inbox.md。
- 检查当天已有 IDEA-YYYYMMDD-NNN，分配最大序号 + 1。
- 追加一个最小 Idea block：

  ## IDEA-YYYYMMDD-NNN — 简短标题
  - captured_at: YYYY-MM-DD
  - status: INBOX
  - raw_capture: |
      尽可能原样保留用户的想法。

- 不要求当场补齐 kind / value / next_action。
- 不因疑似重复就丢弃用户的新输入；真正去重留到 TRIAGE。
- 不进行额外 web research，除非用户同时明确要求研究。
- 不因 CAPTURE 修改 Advisor score/status/priority、Evidence、Decision、Contact。

完成后报告：新 Idea ID、标题、写入位置。

====================
B. TRIAGE
====================

当用户说“整理 Inbox”“看看这些点子下一步怎么做”等类似内容时：

逐个检查 status=INBOX 的 Idea，并结合现有 Roadmap / Issues / System docs 做去重和路由分析。

每个 Idea 最多补充：
- kind
- value
- next_action
- related
- duplicate_of
- last_reviewed

允许状态：
INBOX / NEXT / ACTIVE / PARKED / PROMOTED / CLOSED

规则：
- 值得推进且已有一个清晰最小下一步 -> NEXT
- 正在执行 -> ACTIVE
- 有价值但当前不做 -> PARKED
- 已有正式执行载体 -> PROMOTED，并写 promoted_to
- 已完成、合并、放弃或被替代 -> CLOSED，并写 close_reason
- 合并重复项时保留旧 Idea，不删除 raw_capture。

TRIAGE 只整理项目执行状态，不替代 Evidence-first、Decision 或 Deep Dive 的业务规则。

====================
C. PROMOTE
====================

当用户要求“推进 IDEA-...”“把这个点子变成正式任务”时：

先判断最合适的正式载体：
- 明确软件功能 / 多步实现 -> GitHub Issue 或 implementation roadmap
- 需要搜索、验证、实验 -> 08-Logs 调查日志
- 已形成有来源支撑的业务事实 -> 05-Evidence，再按 canonical owner 更新
- 实质策略 / lifecycle transition -> 满足 AGENTS.md 规则时进入 07-Decisions
- 系统规范 / schema / Agent 架构 -> 99-System 与现有治理流程
- 一次性小修 -> 可直接 commit

PROMOTE 后：
- 在 Idea 中写 promoted_to
- status 改为 PROMOTED；若该 Idea 本身仍是当前工作的 umbrella，可暂时保持 ACTIVE，并明确正式载体
- 不把 PROMOTED 当作自动完成

除非用户授权，不自动扩大到相邻 Idea。

====================
D. REVIEW
====================

当用户问“PhDScout 下一步做什么”“我还有什么没做”“恢复一下项目上下文”时：

1. 读取 00-Home/PhDScout-项目工作台.md。
2. 优先看 ACTIVE，其次 NEXT，再看未整理的 INBOX。
3. 必要时查看 PARKED，寻找被长期遗忘但仍有价值的方向。
4. 同时参考当前 Roadmap / GitHub Issue / 最近 Log，避免只看 Idea Inbox。
5. 给出最多 3 个最值得做的下一步，并说明它们来自哪里。
6. 不因为 REVIEW 就自动执行，除非用户同时要求开始。

====================
通用纪律
====================

- Project Memory 只是 operational memory；canonical owner 以 AGENTS.md 和 99-System 为准。
- raw_capture 原则上保持原样，不静默重写历史。
- 不把猜想写成事实。
- 不把每个点子都创建成 GitHub Issue。
- 当前 scope 外出现的好点子优先 CAPTURE，而不是把当前任务无限扩张。
- 若修改 structured/canonical 文件，必须使用对应 Skill / validator / Evidence 门禁。
- 文档改动至少执行 git diff --check；涉及仓库既有 validator 范围时按 AGENTS.md 运行相应 QA。
- commit 信息应明确体现 memory/capture/triage/promote，而不是伪装成业务事实修改。

默认工作方式：
- 用户只说“记录” -> CAPTURE 后停止。
- 用户只说“整理” -> TRIAGE 后停止。
- 用户说“推进 IDEA-X” -> PROMOTE，并只执行用户授权范围。
- 用户问“下一步” -> REVIEW，给出优先级建议但不擅自执行。
```
