---
name: phdscout-advisor-discovery
description: 'Discover and triage China-mainland cross-disciplinary PhD advisor candidates for the PhDScout vault. Use for school/region expansion, candidate discovery, shortlist seeding, "who is next" scans, and lightweight first-pass advisor screening. Hand off to phdscout-deep-dive once a candidate warrants a full Deep Dive.'
---

# phdscout-advisor-discovery — 候选导师发现与轻量初筛

## 用途

在 PhDScout 知识库中发现与初筛中国大陆跨学科博士导师候选（包括计算机、控制、嵌入式及其他符合 Profile 的培养学科）：学校/地区扩散、下一位候选、轻量判断是否值得建档或进入正式调查。本 Skill 是 **execution view**；canonical 规则一律以 `99-System/` 为准（见「必须先读」）。

## 何时激活

- 用户要求"继续找某省/某地区高收益候选""扩展某校""下一批候选""看看还有谁值得查"。
- 需要判断某导师是否值得从线索升级为正式 Advisor 档案 / Deep Dive。
- 区域扫描、学校母集扩散、导师目录浏览。
- **由 phdscout-coverage handoff**（Phase 5）：coverage planner 已锁定 region/school/unit/discovery scope，本 Skill 只在该 scope 内做 lightweight discovery。

不要用于：完整 Deep Dive（→ phdscout-deep-dive）、招生制度专项核验（→ phdscout-admission-audit）、high-impact claim 独立复核（→ phdscout-evidence-verification）、coverage/residual 决策（→ phdscout-coverage）。

## 必须先读（按依赖顺序，读取相关章节）

按 `AGENTS.md` §2.1 与 `99-System/Agent-Skills-Architecture.md` §5 读取；不重复通读全部大文件，不跳过任务适用的门禁、例外与依赖。

1. `AGENTS.md`
2. `01-Profile/博士申请画像.md`（匹配基线 = "适不适合当前的我"）
3. `99-System/筛选与评分规则.md`（初筛相关约束；若使用或修改评分，完整读取评分规则）
4. `99-System/数据模型与字段规范.md`（共通约束及本次涉及实体/ledger 的章节；**不得在本文复制 enum**）
5. `99-System/Agent工作流.md`（§A–C 及命中的 discovery/screening 流程）
6. `99-System/网页抓取与完整性验证.md`（涉及结构化列表时读取相应完整性规则）

## 执行步骤

1. **查重**：搜索 `02-Schools/`、`03-Advisors/`、`04-Research-Areas/`、`05-Evidence/` 既有档案，防重复建档。
2. **确定 discovery scope**：地区/学校/学科范围与 discovery_mode；按 current Profile V4 不以非计算机学科自动排除，并按 Profile §4 同时识别 211 高校有依据的优势学科及对应培养单位，不局限于计算机学院；必须核对目标专业博士培养主体与计算机硕士跨专业报考适用性。新增控制/嵌入式线索仍按既有 P2 selective gate，不自动 Deep Dive、升级或联系；需要"完整名单"类结论时先做 Web Capture + Completeness Audit（`completeness_status: PASS` 才可声称全量）。
3. **优先官方来源**：研究生院/招生网/学院官网/官方导师目录；低等级来源只作线索，不单独支撑高影响判断。
4. **建立 Evidence**：新证据声明 `evidence_mode: SOURCE/SYNTHESIS`；记录 URL、retrieved_at、reliability、currentness、最小必要摘录。SOURCE 只记录自己直接支持的适用范围，不得 cross-source 污染。
5. **必要时更新 Regional Scan**（`type: regional-scan` 契约见数据模型规范 §5.1）。
6. **轻量判断**：是否值得进入正式 Advisor / Deep Dive；`doctoral_supervisor` 未知时保持其 canonical 三值枚举中的未知语义（引用 `99-System/数据模型与字段规范.md`，不在本 Skill 复制成员值），不臆断。

## 边界（不做）

- 不做完整 Deep Dive / 完整 publication corpus / 正式独立 Verification。
- 不在本 Skill 内实现结构化 Identity Resolution；命中人级身份 trigger 时 handoff 既有 `phdscout-identity-resolution`，不因 handoff 扩大当前任务范围。
- 不自动联系（任何联系需用户明确授权）。

## Handoff

达到 Deep Dive trigger（存在实质匹配 + 足够线索值得深查）→ 提出 **`phdscout-deep-dive` handoff**。这只是后续入口，不授权立即启动；先按 `AGENTS.md` §4.3 / 工作流 §I 核对任务授权与 Operating Gate，P2 不因发现线索或 handoff 自动扩张。Coverage wave 仍以轻量 discovery 收口。不要把 deep-dive 全流程复制进本 Skill。

## Coverage handoff 契约（Phase 5）

当由 **phdscout-coverage** 调用时：

```text
接受：已锁定的 region / school / unit / discovery scope（coverage planner 已定 WHERE NEXT）
只完成：该 scope 内的 lightweight discovery
返回：
  - discovered candidate(s)
  - excluded scoped leads
  - Evidence（SOURCE；记录访问过的官方页面/rosters、发现线索、排除线索、访问限制）
  - residual uncertainty
```

不要让 advisor-discovery 继续选择下一个区域 / 下一个 unit；**coverage planner 才拥有 WHERE NEXT**。coverage 相关 unit state / residuals / stop 更新由 phdscout-coverage 负责（见 `99-System/数据模型与字段规范.md` §20），本 Skill 不写 coverage audit block。

## DM-2 OpenAlex handoff

可接受 `phdscout-openalex-leads-v1` **NON-CANONICAL runtime lead manifest** 作为 discovery 线索，
但 provider data 只说明研究者在有界 Works 查询中被发现。必须重新核验官方教师页、当前单位、
博士招生/培养关系与研究方向；identity ambiguity 继续保持 unresolved，并在触发时 handoff
`phdscout-identity-resolution`。禁止因 OpenAlex hit 或 exact repo-name hint 自动创建 Advisor、确认身份、
写入 provider ID、推断教授/博导/当前任职或赋予 score/priority。

完成官方来源轻量筛选后，若线索来自 DM-2，则按 canonical 数据模型 §23 向目标 Regional Scan
追加一条 Evidence-backed DM-3 screening event；更正只能追加 supersession，不覆盖历史。本 Skill
不复制 schema/enum，也不以姓名代替 provider identity。

## DM-4 locked-batch handoff

若输入来自 `phdscout-dm4-screening-plan-v1`，先核对 batch ID、scope、Profile version、plan/source/policy
hashes 与 roadmap 中的 batch lock。只处理 `selected` exact Author ID set，不得按姓名合并、重排、补位
或替换；due rechecks 不属于新批次 slot。

每条 lead 仅回答 identity、current role、role kind、doctoral route signal、broad research relevance 与
是否已有可解析 formal Advisor。优先学校/学院/实验室官方页；未找到不是否定证据，无法收口时写
UNRESOLVED。禁止扩张为完整 publication corpus、funding、mentoring、graduation、评分/priority、
Deep Dive 或 Contact。完成后每条 selected lead 必须恰有一条同 batch/scope 的 DM-3 event，并运行
DM-4 exact-set verify；Skill 不自行启动下一批或 DM-5。

## DM-5 Capability Bridge handoff boundary

Capability Bridge 只面向已经存在的 formal Advisor，并由 canonical `99-System/Agent工作流.md` §T 与
`99-System/数据模型与字段规范.md` §24 管理。Advisor Discovery 可以产出 Evidence-backed formal
Advisor/Deep Dive handoff，但不创建 Profile capability inventory、不提炼 canonical requirement、不写
DIRECT/TRANSFERABLE/NEW_LEARNING/UNRESOLVED mapping，也不计算 pivot class。

若用户另行授权 DM-5，必须退出本 discovery workflow，使用 repo 已有 Applicant/Advisor Evidence 做
结构化 match explanation；不得把 provider hit、name hint、research keyword 或本 Skill 的轻量结论直接
变成 capability bridge。DM-5 不反向授权新 discovery、联网补证据、Deep Dive、评分/priority/status
变化或 Contact。

## 提交前 QA

- YAML 可解析；日期 ISO；status/priority/doctoral_supervisor 合法枚举（引用 canonical 文档，不自行定义）。
- 新 Evidence 有 `evidence_mode`；高影响结论有证据；"未找到"≠"没有"。
- Git 提交前精确 stage + 运行 staged validator；只提交本任务文件。

## 参考

- Canonical schema/enums：`99-System/数据模型与字段规范.md`
- Canonical workflow：`99-System/Agent工作流.md`
- 评分：`99-System/筛选与评分规则.md`
- Web 完整性：`99-System/网页抓取与完整性验证.md`
