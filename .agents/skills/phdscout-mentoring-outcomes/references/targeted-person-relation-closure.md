# Targeted Person Relation Closure — HOW-only Reference

> Execution reference for `phdscout-mentoring-outcomes`（canonical 语义见 `99-System/`：Mentoring
> Ledger enum、score anchors、relation 语义一律读取 canonical 定义，本文件不复制、不新增 schema /
> enum / lifecycle state）。本文件是 HOW-only：何时用、怎么查、哪些推理被禁止、输出什么。

## 1. Activation

典型触发（全部满足）：

```text
known target Advisor
+ known named person（paper author / lab member / award recipient /
  student candidate / graduate candidate / AMP-surfaced first author）
+ decision-relevant relation unresolved
```

不适用：目标 Advisor 本人的 person-level identity ambiguity（→ handoff
`phdscout-identity-resolution`）；泛团队 roster census（→ 主 Skill 的 roster 流程）。

## 2. Workflow（frozen order）

```text
Target person from paper/member context
        ↓
Paper-local identity anchors（title / coauthors / affiliation / year / topic）
        ↓
ORCID Gate（§4；available 时 preferred，缺失不阻塞）
        ↓
institution / DBLP / publisher / personal anchors
        ↓
PERSON IDENTITY（Layer A）
        ↓
PAPER-TIME ROLE（学生 / 教师 / 博后 / 科研人员 / 外部 / unknown）
        ↓
TARGET-ADVISOR RELATION RESEARCH（Layer B）
        ↓
relation strength review
        ↓
Mentoring / AMP mapping（最后执行）
        ↓
SOURCE Evidence
        ↓
optional SYNTHESIS
        ↓
stop
```

**Layer A = WHO IS THIS PERSON?　Layer B = WHAT IS THEIR RELATION TO TARGET ADVISOR?**
两层不得混写；identity evidence 不得静默变成 mentoring evidence。

## 3. Paper-time vs Current Role

独立记录 `PAPER_TIME_ROLE` 与 `CURRENT_ROLE`。`paper-time = student, current = unknown` 完全
合法。禁止用 current role 反投论文时期（2026 年成为教师不代表 2024 年写论文时是教师）。

## 4. ORCID Gate

- ORCID 是 **preferred identity anchor**（available/discoverable 时优先使用），**不是 mandatory
  existence requirement**——没有 ORCID 不阻塞调查。
- Discovery priority：publisher-exposed ORCID → official proceedings ORCID → paper metadata
  ORCID → institution page linked ORCID → ORCID name search。**禁止仅凭 same name 选择某 ORCID**。
- 理想闭环（多 anchor 收敛，非每项必须）：paper DOI → publisher says author ORCID = X →
  ORCID X contains same paper/DOI → name variants consistent → affiliation/employment/education
  compatible → coauthors / research context compatible。
- ORCID 可支持：same-person identity anchor、name variant anchor、publication attribution anchor、
  historical affiliation corroboration、employment/education lead。
- **ORCID 不可直接支持**：PRIMARY advisor relation、PAPER_GUIDANCE、target advisor's student、
  confirmed no mentoring relation、stale profile 下的 current role。冻结式：
  `ORCID MATCH != MENTORING MATCH`。
- Currentness：ORCID 由研究者自维护，可能不完整/过期；`ORCID lists institution X → current
  institution definitely X` 不成立，必须做时间适用性检查。
- Storage：普通 collaborator/student candidate 的 ORCID 记录在 **SOURCE Evidence body**；不因此
  给 Advisor 增 external_ids、不建 collaborator entity、不建 person database；
  `phdscout-identity-resolution` 的 Advisor-specific `identity_ledger` 语义**不得**机械套给普通
  合作者（非 Advisor 成员 = Evidence-level identity closure 即可）。

## 5. Source Priority

```text
1. university / institute official student/advisor page
2. thesis / dissertation / official degree record
3. official lab roster with clear relation semantics
4. official university news explicitly naming advisor
5. publisher/proceedings author affiliation + ORCID
6. ORCID / DBLP / institution repository
7. identified academic homepage / project page
8. index / aggregator as lead only
```

匿名来源不属于本子流程。

## 6. Relation Evidence — Positive / Weak / Negative

**可建立 target mentoring relation 的强来源**（例）："advisor: X"、"supervisor: X"、"指导教师：X"、
thesis supervisor、official student profile、advisor-owned roster with explicit semantics。

**Weak signals（不得单独决定 mentoring relation）**：same university、same lab/team、paper
coauthor、target is corresponding author、target is last author、student-like age/career、
same topic、award together。

**Negative Relation Protocol（最高优先级 guard）**：

```text
ABSENCE OF TARGET RELATION EVIDENCE
DOES NOT PROVE ABSENCE OF TARGET RELATION
```

只是搜不到 → `RELATION = UNRESOLVED`（NOT ESTABLISHED）；不得写 `NO_RELATION_CONFIRMED`。
同样：`TARGET_ADVISOR_NOT_CORRESPONDING != NOT_TARGET_ADVISOR_STUDENT`；
`OTHER SENIOR COAUTHOR IS CORRESPONDING != THAT PERSON IS THE STUDENT'S ADVISOR`。

**Alternative relation**：若能正向闭合 explicit different advisor / different lab / paper-time
external institutional role，可支持 external collaboration interpretation——但仍须区分
paper-role classification 与 absolute historical mentoring relation（ETH student + BUPT target
coauthor → paper role 可为 EXTERNAL_COLLABORATOR，但不证明"target advisor never mentored this
person in any capacity"）。

**Reasoning states（非 canonical，仅执行词汇；NOT YAML ENUM / NOT STORED AS SCHEMA）**：

```text
TARGET_RELATION_ESTABLISHED
ALTERNATIVE_RELATION_ESTABLISHED
TARGET_RELATION_NOT_ESTABLISHED
CONFLICT
```

## 7. AMP Mapping（最后执行）

被 AMP 调用时，最后才做：`identity + paper-time role + relation evidence → AMP role`。不得先定
AMP role 再找证据。证据不足 → `UNRESOLVED`。AMP role 映射按 AMP V1 冻结规则（PRIMARY →
VERIFIED_STUDENT；PAPER_GUIDANCE / STRONG_PRIMARY_CANDIDATE → PROBABLE_STUDENT；explicit faculty
→ OTHER_FACULTY；可合理确认外部归属且无 target 学生关系证据 → EXTERNAL_COLLABORATOR；其余 →
UNRESOLVED）。LAB_ROSTER_ONLY 不自动成为 PROBABLE_STUDENT。

## 8. Regression Examples（HOW example，非 schema）

### Lixing Zhang（CoLa / ParamSpMM）

```text
Known: BUPT affiliation；Yingxia Shao corresponding；Shigang Li coauthor
Not known: student/faculty role；advisor relation
Correct:   RELATION UNRESOLVED（NOT ESTABLISHED）；AMP role UNRESOLVED
Incorrect: "Shao student"；"Li non-student"；"EXTERNAL collaborator"
```

### Junyu Gu（ParGNN）

```text
Known: CNIC / UCAS；CNIC-dominated collaboration team；BUPT target is collaborating author
Correct paper-role: EXTERNAL_COLLABORATOR
Relation wording: target mentoring relation not established
Do not write: "proved no mentoring relationship ever existed"
```

### Jinfan Chen（AutoDDL）

```text
Known: ETH CS student at paper time（official student email）；target Advisor = corresponding
       author（official footnote）；cross-institution publication
Correct: paper-role = EXTERNAL_COLLABORATOR
Guard:   corresponding author != automatic advisor relation
```

## 9. Conditional Metric QA

子流程 handoff 回 AMP analysis 时的 QA：

```text
P(A | B) != P(B | A)
```

所有比例必须写 numerator / denominator / **conditioning set**。例：
`student-first → Li corresponding = 4/4`；`Li-corresponding → student-first = 4/6`。不得交换。

## 10. Search Stop 与输出纪律

单人调查满足以下之一即停：identity sufficient + relation sufficient；或高质量 source families
exhausted → `UNRESOLVED_AFTER_SEARCH`。不得为强行提高 role coverage 无限搜索。

输出：SOURCE Evidence（按 person + source family 归档，不一 URL 一文件）→ optional SYNTHESIS →
Mentoring Ledger row **only when canonical trigger truly satisfied**。不能为表示"非学生"创建伪
mentoring row——**如果某人不是目标导师培养对象：zero mentoring_ledger rows 完全合法**。

## 11. 与其他 Skill 的边界

- `phdscout-publication-corpus`：提供论文 / authorship 上下文（本子流程的上游输入）；
- `phdscout-identity-resolution`：仅当问题升级为 **target Advisor 本人的** person-level identity
  ambiguity 时 handoff；非 Advisor 成员不做 Advisor identity ledger；
- 本子流程不创建新顶层 Skill、不改变 canonical ownership。
