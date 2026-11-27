---
name: phdscout-mentoring-outcomes
description: "Investigate advisor mentoring relationships, student rosters, doctoral training samples, graduate outcomes, and Mentoring Ledger evidence for PhDScout. Use for a Deep Dive mentoring axis, current or graduated student verification, roster completeness, outcome tracing, or score_mentoring evidence preparation."
---

# phdscout-mentoring-outcomes — 培养关系与去向调查

## 用途

为单一目标导师执行 mentoring / students / outcomes 专项调查。本 Skill 只定义可复用的调查步骤（HOW）；Mentoring Ledger、axis state、Evidence、评分与 canonical ownership 均以 `99-System/` 为准。

## 何时激活

- Deep Dive 的 mentoring axis 需要调查或重评。
- 需要核验学生/博士生/硕士生、个人培养样本、current student roster、毕业生或去向。
- Mentoring Ledger 被 canonical trigger 激活，或需要为 `score_mentoring` 准备证据。

候选发现阶段保持轻量；目标进入 Deep Dive 后再执行本 Skill。若结果构成 high-impact claim，再 use/load `phdscout-evidence-verification`。

## 必须先读

1. `99-System/数据模型与字段规范.md` §10、§11、§12.3（Evidence Mode、Completion Contract、Mentoring Ledger）。
2. `99-System/Agent工作流.md` §B/§C/§D（搜索、入库与 Deep Dive 收口）。
3. `99-System/Deep Dive证据充分性标准.md` 的 mentoring axis、Mentoring score evidence threshold、negative claim protocol。
4. `99-System/筛选与评分规则.md` 的 `score_mentoring` 维度。
5. `99-System/网页抓取与完整性验证.md`。
6. 目标 Advisor、School、Deep Dive Log 与既有 Evidence。

不要从本 Skill 记忆 enum 成员、终态语义或评分锚点；执行时读取上述 canonical 章节。

## 调查流程

```text
current official advisor homepage
→ discover mentoring-relevant subpages
→ inspect current + graduated categories
→ audit tabs / pagination / load-more / completeness
→ capture raw rows
→ deduplicate persons
→ inspect available detail pages
→ determine degree / student state / program
→ conservatively assess relation attribution
→ search graduation / destination / outcome when applicable
→ SOURCE Evidence
→ triggered Mentoring Ledger
→ optional cross-source SYNTHESIS
→ sufficiency review
→ Advisor score input / Deep Dive axis
```

## Axis-Relevant Subpage Traversal

在写 `NOT_FOUND`、`UNRESOLVED_AFTER_SEARCH` 或其他 negative/unknown 结论前，遍历导师当前 first-party homepage 上明显可发现、与培养直接相关的一级/二级子页，例如“学生信息”、students、people、members、graduates、alumni。还要检查分类 tab、分页、Load More、列表入口与详情页链接。

主页面无法访问时，按 Web Audit canonical 流程记录阻断、fallback、已查范围和复查条件；页面打不开不得转写为没有学生信息。

## Roster Completeness

对每个结构化 roster 明确记录：页面报告数量、raw rows、unique persons、duplicates、访问过的分页/tab、current/graduated 分组、未解决行、首末边界与稳定性。若页面报告数量与去重数量不一致，必须解释差异；raw count 不得冒充 verified person count。

只有在 `99-System/网页抓取与完整性验证.md` 所要求的完整性门禁成立时，才能声称 roster 完整。否则按真实覆盖范围表达。

## Relation 与 Outcomes

- relation 按 canonical Mentoring Ledger 定义逐行判定；个人主页 roster 是强 attribution signal，但不自动决定 relation，也不自动等于 canonical `PRIMARY`。
- 团队/lab roster、共同作者、获奖或论文指导均不能自动归因为个人导师的主要培养关系。
- 对公开 graduated student，核验 degree、graduation、destination/outcome 与直接来源；团队 alumni 不自动归因给个人导师。
- current roster 只证明当前公开培养信号，不能单独推出毕业质量、职业去向或完整培养体系。

## Targeted Person Relation Closure

When a named paper author / lab member / student candidate must be related back to a single
target Advisor (e.g. a paper first author surfaced by AMP), use the focused protocol in
`references/targeted-person-relation-closure.md`.

Resolve identity before relation, and distinguish paper-time role from current role. Use ORCID
as a preferred identity anchor when available/discoverable — **ORCID solves identity questions;
it does not by itself solve mentoring-relation questions**. Same institution, coauthorship,
corresponding-author position, or team membership are signals, not sufficient mentoring
attribution; and **absence of mentoring evidence is never a confirmed negative relation** —
report `relation NOT ESTABLISHED / UNRESOLVED` instead.

For non-Advisor people this remains Evidence-level identity work; do not create Advisor identity
ledgers for them. If the ambiguity is about the target Advisor's own person-level identity, hand
off to `phdscout-identity-resolution`.

## Admitted Student Entry Profile

调查"该导师历史上实际接收的学生，在**进入**导师体系之前是什么画像"。这是 **OBSERVED** 历史样本，
**不是**正式招生要求。执行 HOW 见 `references/admitted-student-entry-profile.md`。

关键 guards（完整版在 reference）：

```text
FORMAL FLOOR != OBSERVED COMPETITIVE PROFILE
OBSERVED COMPETITIVE PROFILE != HARD REQUIREMENT
POST-ADMISSION ACHIEVEMENT != ENTRY PROFILE EVIDENCE
MISSING PUBLIC INFORMATION != NO ACHIEVEMENT
ONE STUDENT != ADVISOR ADMISSION PATTERN
INTERNAL PIPELINE != COMPARABLE EXTERNAL APPLICANT
COAUTHOR / FIRST AUTHOR / LAB MEMBER != ADMITTED STUDENT
```

- **Formal requirement owner = `phdscout-admission-audit` / canonical Admission Evidence**。本 Skill
  不复制 Admission Ledger schema，不把正式门槛写进 observed profile，也不把 observed profile
  反写为硬要求；需要 school / college / program / route 正式规则时 handoff 或引用既有 Evidence。
- 每名学生必须先回答"是否真的进入目标导师的指导/培养关系"，通过后才可进入 entry-profile sample。
- **ENTRY_CUTOFF 是最高优先级门禁**：只认入学前的公开产出；入学同年成果一律
  `TEMPORALLY_AMBIGUOUS`，不得算作入学前成果。
- 只接受公开学术信息；不追私人数据（电话、私人微信、家庭、健康、私人成绩、私人 CV/截图）。
- **Every Primary student must undergo an ORCID discovery attempt; ORCID absence does not block the profile, and ORCID match does not establish mentoring.**（每位 Primary student 必须执行一次 ORCID discovery；没有 ORCID 不阻塞画像，ORCID 命中也不建立师承关系。）
- 输出是 **NON-CANONICAL 分析**：不改 score / status / priority / blocker / veto，不建新 enum。

## Evidence 与输出

- 单一网页直接支持的事实先写 `SOURCE Evidence`；SOURCE ledger row 只能包含当前来源直接支持的内容。
- 多来源整合确有必要时再写 `SYNTHESIS Evidence`，并按 canonical row-level `source_refs` 规则追溯 SOURCE。
- 按 canonical trigger 写入 Mentoring Ledger；不要为了结构化而复制 Evidence。
- 更新 Deep Dive mentoring axis 与 Advisor 的简洁 research/score input；Skill 自身不保存数据，完整 ledger 不复制进 Advisor。
- 若证据不足，保留 blank / 查后未知，并记录 search scope、限制与 next check；不要为得到分数而补默认值。

## 完成前 QA

- 子页、tab、分页、详情页与 fallback 已按实际可发现范围检查。
- raw/unique/duplicate/reported count 没有混淆；relation 与 outcome 没有 team→person leap。
- Mentoring Ledger、axis state 与评分只使用当前 canonical 语义；没有复制 enum 或 score anchor。
- 新 Evidence 的 mode、来源、日期、currentness、引用均可追溯。
- full + staged validator 0 errors；diff 只包含当前任务文件。

## 参考

- `99-System/数据模型与字段规范.md` §10/§11/§12.3
- `99-System/Agent工作流.md` §B/§C/§D
- `99-System/Deep Dive证据充分性标准.md`
- `99-System/筛选与评分规则.md`
- `99-System/网页抓取与完整性验证.md`
- `references/admitted-student-entry-profile.md`（Admitted Student Entry Profile HOW）
