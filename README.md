# PhDScout

**PhDScout** 是一个面向博士申请（中国大陆高校及科研院所跨学科导师筛选场景）的 **Obsidian + Multi-Skill Local Agent + 确定性校验器** 循证研究与申请决策工作台。

它不是简单的“导师链接收藏表”，而是让申请者与本地 Coding Agent 共享同一套严格治理的知识库：

- **统一结构化档案**：学校 / 学院 / 导师 / 研究方向 / 申请画像；
- **证据链可追溯（Evidence-First）**：单来源 `SOURCE` 与多来源综合 `SYNTHESIS` 分离，支持 typed ledgers 与独立二次核验；
- **克制的评分与状态机**：9 维加权评分绑定申请画像版本，未知留空（不默认 3 分），评分不冒充录取概率；
- **防误操作外联门禁**：套磁草稿（`DRAFT`）与真实联系（`ACTUAL`）严格隔离，发送必须经人工明确授权；
- **离线确定性校验与辅助决策工具**：Python 校验器、文献语料引擎、课题组共著网络（RGI）、网页完整性审计与口碑检索工具。

## 目录结构

| 目录 | 用途 |
| --- | --- |
| `00-Home/` | Dataview / Obsidian Bases 总览工作台与日常入口 |
| `01-Profile/` | 申请者画像、硬约束与能力清单 |
| `02-Schools/` | 学校与培养单位档案、区域扫描 |
| `03-Advisors/` | 导师主档案（current score / status / priority / conclusion 的唯一权威） |
| `04-Research-Areas/` | 研究方向索引与方向定义 |
| `05-Evidence/` | 来源证据记录与 typed ledgers |
| `06-Comparisons/` | 跨校 / 跨导师对比与申请适配快照 |
| `07-Decisions/` | 不可变的生命周期状态转移与策略决策日志 |
| `08-Logs/` | Deep Dive 完成契约日志（含独立核验与自适应追踪） |
| `09-Contacts/` | 套磁草稿、真实联系记录与单导师交流准备 |
| `10-Reputation-Signals/` | 匿名/半匿名口碑信号（与 canonical 事实严格防火墙隔离） |
| `90-Templates/` | Obsidian Markdown 模板 |
| `99-System/` | 数据模型、评分规则、Agent 工作流与治理规范 |
| `.agents/skills/` | 13 个任务导向的本地 Agent Skills（`phdscout-*`） |
| `tools/` | 确定性校验器、OpenAlex 发现、DBLP 语料、RGI、网页审计等工具 |

## 仓库内置 Demo 示例

仓库开箱附带 1 组**完全虚构的示范数据**（`示范大学` + `林知行` 导师），用于展示完整工作流并直接跑通校验器：

- 申请画像：[[01-Profile/博士申请画像]]
- 示范学校：[[02-Schools/示范高校/示范大学]]
- 示范导师：[[03-Advisors/示范高校/示范大学/示范大学-林知行]]
- 示范证据：[[05-Evidence/示范大学/学校层/2026-10-01_示范大学_博士招生简章]] 等
- Deep Dive 与独立核验日志：[[08-Logs/示范大学-林知行/2026-10-01_示范大学-林知行_Deep_Dive]]

在正式用于个人申博时，可按 `01-Profile/博士申请画像.md` 填入真实背景，参考上述示范文件建立自己的学校与导师档案，并清理示范目录。

## 快速开始

### 1. 用 Obsidian 打开

将本仓库根目录作为 Obsidian Vault 打开。推荐安装 **Dataview** 插件以启用 `00-Home/` 中的动态表格，并启用核心插件 **Bases** 查看 `.base` 视图。

### 2. 运行确定性校验器

```bash
cd tools/validate
uv python install 3.13
uv sync --python 3.13
.venv/bin/python validate.py --repo ../..
```

运行全部校验器单元测试：

```bash
cd tools/validate
.venv/bin/pytest
```

### 3. 配合本地 Agent 使用

仓库根 [AGENTS.md](AGENTS.md) 与 `.agents/skills/phdscout-*/SKILL.md` 已按标准 Agent Contract 组织，可直接配合支持本地 Skills 的 Coding Agent 使用。

## 导师生命周期状态流

`待初筛 → 初筛通过 → 深度调查 → 准备联系 → 已联系 → 已回复 → 进一步沟通 → 重点候选`

任何阶段均可转入 `排除`（须在 `07-Decisions/` 留下可追溯依据）；若后续出现新证据可重新打开，且不删除历史记录。

## 核心原则

1. **事实、推断、决策分开写。**
2. **重要判断必须有可追溯来源。**
3. **未知就写未知，不为了填满表格而猜测或补中间分。**
4. **评分只用于排序，不等于录取概率。**
5. **保留历史，草稿不等于发送。**

## 许可证

本项目基于 [MIT License](LICENSE) 开源。
