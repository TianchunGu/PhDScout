---
type: dashboard
updated: 2026-10-18
tags:
  - phdscout/dashboard
  - phdscout/project-memory
---

# PhDScout 项目工作台

> 本页是 **project execution read-model**，用于恢复“做到哪里、下一步是什么、还有哪些想法没处理”。它不保存或覆盖 Advisor / Evidence / Decision 的 canonical state。
>
> Project Memory 规范：[[99-System/Project-Memory-Workflow]]。

## 快速入口

- [[08-Logs/综合与其他/Idea-Inbox|Idea Inbox]] — 临时想法统一入口
- [[90-Templates/项目灵感模板|项目灵感模板]]
- [[90-Templates/PhDScout-Project-Memory-Agent-提示词|本地 Agent 提示词]]
- [[00-Home/申请决策总览|申请决策总览]]
- [[09-Contacts/00-联系记录索引|联系记录与进展]]
- [[00-Home/导师筛选总览|导师筛选总览]]
- [[00-Home/深度调查导师总览|深度调查导师总览]]
- [[99-System/Discovery-Matching-Optimization-Roadmap|Discovery / Matching Roadmap]]
- [[99-System/Governance-V1.3-Roadmap|Governance V1.3 Roadmap]]
- [[99-System/Research-Group-Intelligence-V1|Research Group Intelligence V1（RGI）]]
- [[99-System/Xiaohongshu-Contact-Reputation-Workflow|联系前小红书导师口碑检索]] — 用户指定对象后选读；不自动改评分/状态，不联系。

## 数据库视图（Obsidian Bases）

- [[00-Home/Bases/导师数据库.base|导师数据库]]
- [[00-Home/Bases/申请执行.base|申请执行]]
- [[00-Home/Bases/证据数据库.base|证据数据库]]

> 以上 Base 均为 read-model，不替代 Advisor / Evidence / Decision Source of Truth；视图筛选和公式不会授权联系、改变状态或写入 canonical 数据。

## Idea Inbox 状态

```dataviewjs
const path = "08-Logs/综合与其他/Idea-Inbox.md";
const text = await dv.io.load(path);

if (!text) {
  dv.paragraph("Idea Inbox 未找到。");
} else {
  const blocks = text
    .split(/\n(?=## IDEA-\d{8}-\d{3}\s+—\s+)/g)
    .filter((x) => /^## IDEA-\d{8}-\d{3}\s+—\s+/m.test(x));

  const readField = (block, key) => {
    const m = block.match(new RegExp(`^- ${key}:\\s*(.*)$`, "m"));
    return m ? m[1].trim() : "";
  };

  const items = blocks.map((block) => {
    const first = block.split("\n")[0].trim();
    const m = first.match(/^## (IDEA-\d{8}-\d{3})\s+—\s+(.+)$/);
    return {
      id: m ? m[1] : "UNKNOWN",
      title: m ? m[2] : first,
      status: readField(block, "status") || "INBOX",
      next: readField(block, "next_action") || "—",
      reviewed: readField(block, "last_reviewed") || "—"
    };
  });

  const counts = {};
  for (const item of items) counts[item.status] = (counts[item.status] || 0) + 1;

  const order = ["INBOX", "NEXT", "ACTIVE", "PARKED", "PROMOTED", "CLOSED"];
  dv.paragraph(order.map((s) => `**${s}** ${counts[s] || 0}`).join(" · "));

  const open = new Set(["INBOX", "NEXT", "ACTIVE", "PARKED"]);
  const rows = items
    .filter((x) => open.has(x.status))
    .sort((a, b) => {
      const rank = { ACTIVE: 0, NEXT: 1, INBOX: 2, PARKED: 3 };
      return (rank[a.status] ?? 9) - (rank[b.status] ?? 9) || b.id.localeCompare(a.id);
    })
    .map((x) => [x.id, x.title, x.status, x.next, x.reviewed]);

  if (rows.length) {
    dv.table(["Idea", "标题", "状态", "下一步", "最近复盘"], rows);
  } else {
    dv.paragraph("当前没有未关闭 Idea。");
  }
}
```

## 每次开始工作时

1. 先看上面的 `ACTIVE` 与 `NEXT`；
2. 快速扫 `INBOX`，防止刚记录的好点子被忘掉；
3. 当前任务之外出现新旁支时，立即写进 Idea Inbox，不扩当前 scope；
4. 真正开始执行某个 Idea 时，再进入对应 Skill / Roadmap / Issue / Log。

## 每次结束较大任务时

- 新旁支是否都 Capture 了？
- 当前 Idea 是否应从 `NEXT` 改成 `ACTIVE`，或从 `ACTIVE` 改成 `PROMOTED / CLOSED`？
- 是否已经产生正式 Issue / Log / Evidence / Decision，需要回填 `promoted_to`？
- 下一次打开仓库时，是否能仅靠本工作台恢复上下文？
