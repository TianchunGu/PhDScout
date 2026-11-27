# Admitted Student Entry Profile — HOW-only Reference

> Execution reference for `phdscout-mentoring-outcomes`（Mentoring Ledger enum、Admission Ledger schema、
> score anchors 一律读取 `99-System/` canonical 定义；本文件不复制、不新增 schema / enum / entity /
> Advisor 或 School 字段）。
>
> 本文件只回答一件事：**这个导师实际接收过的、关系已经确认的学生，在进入导师体系之前是什么背景？**
> 它是 **OBSERVED 历史样本**，不是正式招生要求。

## 0. 冻结边界

```text
FORMAL FLOOR != OBSERVED COMPETITIVE PROFILE
OBSERVED COMPETITIVE PROFILE != HARD REQUIREMENT
POST-ADMISSION ACHIEVEMENT != ENTRY PROFILE EVIDENCE
MISSING PUBLIC INFORMATION != NO ACHIEVEMENT
ONE STUDENT != ADVISOR ADMISSION PATTERN
INTERNAL PIPELINE != COMPARABLE EXTERNAL APPLICANT
ORCID MATCH != MENTORING MATCH
TARGET CYCLE NOT PUBLISHED != NO REQUIREMENT
```

输出性质：

```text
NEW_CANONICAL_SCHEMA = NO
NEW_ENUM = NO
NEW_ENTITY = NO
DIRECT_SCORE_IMPACT = NO
DIRECT_RANKING_IMPACT = NO
DIRECT_PRIORITY_IMPACT = NO
DIRECT_STATUS_IMPACT = NO
```

需要结构化表格时放进 **Comparison / Evidence body**，不改 YAML schema。

## 0.1 ORCID Identity Spine（2026-09-14 加固）

ORCID 在本流程中从"可选来源"升级为**每个 Primary student 都必须执行的 identity + academic timeline spine**。

```text
candidate student
        ↓
MINIMAL IDENTITY ANCHOR（name + institution / paper / official context）
        ↓
RELATION GATE
        ↓
ORCID DISCOVERY — MANDATORY ATTEMPT
        ↓
ORCID IDENTITY CLOSURE
        ↓
EDUCATION / EMPLOYMENT / WORKS TIMELINE
        ↓
ENTRY_CUTOFF
        ↓
DOI / PUBLISHER VALIDATION
        ↓
PRE-ADMISSION PROFILE
        ↓
ADVISOR-LEVEL AGGREGATION
```

顺序冻结：

```text
RELATION GATE FIRST.
ORCID IDENTITY SPINE SECOND.
TEMPORAL ENTRY PROFILE THIRD.

ORCID DISCOVERY ATTEMPT = MANDATORY
ORCID EXISTENCE         = NOT MANDATORY
```

### 0.1.1 Mandatory attempt

- 对 **ALL CURRENT PRIMARY STUDENTS** 必须 `ORCID_DISCOVERY_ATTEMPTED = YES`。
- 没有明显 ORCID URL **不得 silently skip**；没有找到是合法结果 `NOT_FOUND`，但必须写明查过哪些 source families。
- ORCID **不得**建立 mentoring relation：

```text
ORCID work with Advisor → student      ❌
coauthor → student                     ❌
same institution → student             ❌
```

### 0.1.2 Discovery priority

```text
Tier 1  official student / academic / institutional page directly links ORCID
Tier 2  known paper DOI → publisher-exposed author ORCID
Tier 3  known DOI → Crossref / official proceedings ORCID
Tier 4  institution repository / thesis metadata linked ORCID
Tier 5  ORCID name search（最后手段）
```

Tier 5 禁止 name-only 直接认定。**实测教训**：Tier 5 常给出 `NOT_FOUND` 或错误候选，而
Tier 2/3（DOI→Crossref/publisher）常能直接拿到出版方声明的 ORCID——先做 DOI 链，再做姓名检索。

### 0.1.3 Analytical states（HOW-only vocabulary，非 canonical enum）

```text
CONFIRMED / PROVISIONAL / NOT_FOUND / CONFLICT
```

- **CONFIRMED** 至少需要一个 direct anchor：
  `publisher assigns ORCID to this author on a known paper` / `official academic or institution page links ORCID` /
  `institution repository explicitly links person ↔ ORCID`；再检查 context consistency（known DOI、name variants、
  affiliation/history、known coauthors、research context、education/employment）。material conflict → `CONFLICT`，不得强行闭合。
  - **措辞精度（2026-09-14）**：若只直接核验了 Crossref 而未打开 publisher 页面，写
    **`publisher-deposited ORCID metadata exposed through Crossref`** 或
    **`Crossref DOI author metadata contains ORCID`**；
    **不得**在无 publisher 页面直接证据时写 `publisher page directly declares`。
  - 已知 DOI + 精确作者槽位/姓名 + ORCID metadata + context consistency 足以作为 direct identity anchor；
    只有发现 author slot mismatch / ORCID 属于另一位作者 / material context conflict 才允许降级。
- **PROVISIONAL**：只有 ORCID name search + compatible works/affiliation/coauthors，但**无** direct ORCID-person link。不得升级。
- **NOT_FOUND**：已按 Tier 1–5 检索但无可用候选；必须记录检索范围。
- **CONFLICT**：出现实质冲突（同名人竞争、互斥机构、互斥时间线）→ fail-closed。

### 0.1.4 Education / currentness boundary

```text
ORCID EDUCATION = researcher-maintained evidence
ORCID EDUCATION != official enrollment record
ORCID EDUCATION START != OFFICIAL ADMISSION DATE
```

ORCID Education/Employment 可作为时间线线索，但**不得**写成"官方入学日期"。

### 0.1.5 ENTRY_CUTOFF source hierarchy

```text
A. OFFICIAL_EXACT        official admission/enrollment date or semester
B. OFFICIAL_YEAR         official grade/year（如官方"2022 级"）
C. PROVISIONAL_ORCID     ORCID education start indicating the target degree
                         OR explicit ORCID employment/position whose role/title itself
                            clearly states PhD Student / Doctoral Student / doctoral researcher
                         + start date + compatible independent context
D. YEAR_ONLY             other reliable public year-only evidence
E. UNRESOLVED
```

**C 的精确定义（2026-09-14 最终修复）**：C 只接受两种 ORCID 锚之一——

1. ORCID **education** entry 的 `role-title` / degree 指向**目标学位本身**（如 `Ph.D.`、`PhD Student`）并给出 start date；
2. ORCID **employment/position** 的 `role-title` **本身明确写出**博士研究生身份（`PhD Student` / `Doctoral Student` /
   `doctoral researcher`）并给出 start date。

**不得**仅靠以下组合推出博士入学年份：

```text
Bachelor end = YYYY
+
generic institution employment = YYYY（role/title 为空或仅 department）
→ PhD entry = YYYY          ❌
```

`role-title = None`（只有机构名 + department）**不具备学生身份语义**，不能支撑 C。
此类情形若另有独立可信来源支持入学年 → `D.YEAR_ONLY`；否则 → `E.UNRESOLVED`。

仅分析词汇，不建 enum。**若唯一时间来源是 ORCID**：不得写 `official entry date`，必须写
`PROVISIONAL_ENTRY_CUTOFF` 并显示依据。

### 0.1.5b Student-level pre-entry publication observation vocabulary

学生级入学前产出观察只允许以下表述（HOW vocabulary，**非 canonical enum**）：

```text
YES
= confirmed pre-admission publication witness exists
  （positive 只需一个有效 witness，不要求 corpus 完整）

NOT_OBSERVED__PARTIAL_COVERAGE
= bounded search found no positive witness,
  but publication history coverage is incomplete

TEMPORALLY_AMBIGUOUS
= candidate work exists but cutoff cannot safely classify

UNKNOWN
= search/identity coverage insufficient
```

硬规则：

```text
PUBLICATION_HISTORY_COVERAGE = PARTIAL
+ no positive witness
→ NOT_OBSERVED__PARTIAL_COVERAGE

禁止 → NO
```

因为 `NOT OBSERVED != DOES NOT EXIST`。允许自然语言等价表达（如"有界检索未观察到入学前产出 witness，
coverage = PARTIAL"），但**不得**写成"无论文 / 没有论文 / no pre-admission publication"等断言式否定。

### 0.1.6 Works completeness boundary

```text
ORCID WORK LIST = publication discovery seed
ORCID WORK LIST != complete publication history
ORCID_ONLY → PUBLICATION_HISTORY_COVERAGE = PARTIAL
```

`SUFFICIENT` 至少要求 **ORCID + one independent broad corpus source**
（DBLP / OpenAlex / Semantic Scholar / official or public academic CV publication list / institution repository）。
`DBLP = blocked` 或 `OpenAlex = budget/rate blocked` 时如实记 `SOURCE_BLOCKED` 并继续下一来源，
**不得**为达到 SUFFICIENT 降低门槛。

### 0.1.7 Publication verification chain 与日期权威

```text
ORCID work → DOI → publisher/proceedings → Crossref → (DBLP / OpenAlex / S2 where useful)
```

最终确认 title / authors / publication date / venue / DOI / person identity。
日期权威优先 **publisher / proceedings / Crossref authoritative metadata**；ORCID work date 只是 discovery metadata。
日期冲突须记录，**不得**自动选择有利于 pre-admission 的日期。

### 0.1.8 Denominator discipline

```text
POSITIVE CLAIM NEEDS A VALID WITNESS.
NEGATIVE CLAIM NEEDS COVERAGE.
```

- 找到一篇已确认属于该人的 pre-admission paper → `PRE_ADMISSION_PUBLICATION_POSITIVE = YES`，**不要求** corpus 完整。
- `NO pre-admission work found` 且 `PUBLICATION_HISTORY_COVERAGE = PARTIAL` → **不得**进入"无入学前论文"负向 denominator，
  只能写 `NO_PUBLIC_PRE_ADMISSION_PUBLICATION_FOUND / AFTER_BOUNDED_SEARCH`。

```text
PRE_ADMISSION_PUBLICATION_POSITIVE_RATE
= positive students / students with SUFFICIENT publication-history coverage
```

同时另报 `PRE_ADMISSION_PUBLICATION_POSITIVE_WITNESSES`，避免低 coverage 隐藏已知 positive。

### 0.1.9 Secondary students

Secondary 允许执行 ORCID discovery，**但只用于 identity / conflict investigation**：

```text
SECONDARY != PRIMARY DENOMINATOR
```

ORCID 闭合身份**不**升级 mentoring relation；只有独立强关系 Evidence（explicit advisor/supervisor、
thesis supervisor、official clear advisor relation）新发现才允许升级，且必须单独记录新 relation Evidence。

### 0.1.10 Regression examples

**(a) ORCID 0000-0000-0000-000X — Author A（中英文倒装同名消歧） ambiguity（RGI relation work 已证明）**

```text
same transliterated name != same person
```

罗马化姓名相同不构成同一人证据；必须靠 direct anchor（publisher ORCID、官方主页直链、
机构仓储 person↔ORCID 链接）+ context consistency 才能闭合。本 witness 的业务结论不变。

**(b) Author B homonym（同名异人论文消歧示例）**

聚合型作者页（Scilit / DBLP-style）把一条 一篇跨机构/跨领域的会议或期刊论文
（所属外部机构与目标生源不连续）并入 "Author B"。该文未出现在本人 ORCID works 中，机构与学科均不连续 →
`HOMONYM_REJECTED = YES`，**不得**因为姓名一致重新纳入，也不得作为"该生有入学前论文"的正面证据。

## 1. Activation

全部满足：

```text
known target Advisor
+ 需要回答"这个导师过去实际接收的学生是什么画像"
+ 不是在建正式招生门槛（那是 admission-audit 的职责）
```

不适用：

- 学校 / 学院 / 项目 / route 的**正式要求** → handoff `phdscout-admission-audit`；
- 目标 Advisor 本人的 person-level identity ambiguity → handoff `phdscout-identity-resolution`；
- 泛团队 roster census → 主 Skill 的 roster 流程；
- 论文语料 / 署名结构 → `phdscout-publication-corpus`。

典型调用者：Admission Competitiveness Profile（三层结构中的 Layer B）、Deep Dive 中"实际竞争画像"
子问题、申请人定位分析。

## 2. Ownership Handoff（与 admission-audit 的边界）

```text
SCHOOL / COLLEGE / PROGRAM / ROUTE 正式要求
→ phdscout-admission-audit / canonical Admission Evidence / School

OBSERVED STUDENT ENTRY PROFILE
→ 本文件（HOW-only 分析），落到 Evidence body + Comparison
```

```text
FORMAL RULE OWNER        = phdscout-admission-audit
OBSERVED PROFILE OWNER   = phdscout-mentoring-outcomes（本文件，HOW-only）
```

- **禁止**在本文件复制 Admission Ledger schema 或 enum。
- **禁止**把学生历史画像反写为"导师要求 / 学校要求"。
- 每位 Advisor 的最终表达必须保持两栏：

```text
FORMAL BASELINE（官方允许什么）
OBSERVED ADVISOR ENTRY SAMPLE（历史样本实际是什么样）
```

## 3. Workflow（frozen order）

```text
target advisor
        ↓
Layer A：formal baseline（引用/复用 admission-audit Evidence；缺失才触发新调查）
        ↓
candidate student discovery（官方 roster / 学位论文 / 官方新闻 / 主页 / 论文署名链）
        ↓
MINIMAL IDENTITY ANCHOR（name + institution / paper / official context）
        ↓
RELATION GATE（§4）— 未过门者不进 sample
        ↓
ORCID DISCOVERY — MANDATORY ATTEMPT（§0.1；每个 Primary student 必做）
        ↓
PERSON IDENTITY（同名不 merge；ORCID 只做 identity/时间线 anchor）
        ↓
ENTRY_CUTOFF（§5 + §0.1.5 层级 A–E）— 最高优先级门禁
        ↓
PRE/POST ADMISSION SEPARATION（§6）
        ↓
INTERNAL / EXTERNAL PIPELINE 分类（§7）
        ↓
entry profile 字段采集（§8）
        ↓
missingness 表达（§9）
        ↓
advisor-level aggregation（§10，写 numerator/denominator）
        ↓
observed pattern 定性措辞（§11，NON-CANONICAL）
        ↓
user comparison（§12，不改 score）
        ↓
stop（§13）
```

## 4. Relation Gate（学生样本准入）

只有在**先**回答"此人是否真的进入目标导师的指导/培养关系"之后，才可进入 entry-profile sample。

**Primary Sample 准入**（强关系证据，任选其一）：

```text
explicit official advisor / supervisor 文本（"指导教师：X" / "advisor: X" / "supervisor: X"）
official thesis / dissertation supervisor
canonical Mentoring Ledger relation = PRIMARY
official advisor-owned student profile with clear semantics
```

**不得**直接放入 primary admission denominator：

```text
PAPER_GUIDANCE
LAB_ROSTER_ONLY
same lab / same university
coauthor
first author
corresponding-author inference
```

**SECONDARY_SENSITIVITY_SAMPLE**：较强候选关系但未完全闭合（如 `STRONG_PRIMARY_CANDIDATE`、
`SHARED`、`ASSISTED`）。必须与 Primary Sample **分开统计、分开表述**，不得混入 primary denominator。

禁止推理链：

```text
coauthor          → admitted student      ❌
first author      → admitted student      ❌
lab member        → personal advisor admission  ❌
corresponding     → supervisor            ❌
```

## 5. ENTRY_CUTOFF（最高优先级门禁）

每名学生必须建立 `ENTRY_CUTOFF`。来源层级见 **§0.1.5**（A. OFFICIAL_EXACT / B. OFFICIAL_YEAR /
C. PROVISIONAL_ORCID / D. YEAR_ONLY / E. UNRESOLVED）。时间粒度优先级：

```text
1. exact official enrollment / admission date
2. official enrollment semester / date
3. admission year only
```

关键补充：**ORCID Education/Employment 属 researcher-maintained evidence**，
不得写成"官方入学日期"；只有 ORCID 提供时间时写 `PROVISIONAL_ENTRY_CUTOFF`（§0.1.4、§0.1.5）。

只有年份时：

```text
publication year <  admission year  → safely pre-admission
publication year >  admission year  → post-admission
publication year == admission year  → TEMPORALLY_AMBIGUOUS
```

- **同年成果不得自动算作入学前成果**。
- 无入学年份 → `ENTRY_YEAR_UNRESOLVED`，该生不进入任何依赖 entry cutoff 的 numerator/denominator。

**Accepted paper 时间**：只有存在明确 `accepted date < entry cutoff` 时才可记
`PRE_ADMISSION_ACCEPTED_OUTPUT`，且必须与 `PRE_ADMISSION_PUBLISHED_OUTPUT` **分开**记录。
Submission date 只有来源明确时才使用。
**禁止**由"入学后发表"反推论文工作在入学前完成。

## 6. Pre / Post Admission Separation

每个 output 必须打时间标签：

```text
PRE_ADMISSION_PUBLISHED_OUTPUT
PRE_ADMISSION_ACCEPTED_OUTPUT
TEMPORALLY_AMBIGUOUS_OUTPUT   （排除，不进 numerator/denominator）
POST_ADMISSION_OUTPUT         （排除）
```

硬性计数要求：

```text
POST_ADMISSION_LEAKAGE = 0
TEMPORALLY_AMBIGUOUS_OUTPUTS_USED_AS_ENTRY_EVIDENCE = 0
```

## 7. Internal vs External Pipeline

必须单独分类：

```text
same university（本校本硕 → 本校博士）
same lab / same advisor 的硕士 → 博士（direct continuation）
master→PhD under same advisor
external master applicant（外校考入 / 申请考核进入）
```

```text
INTERNAL PIPELINE STUDENT != COMPARABLE EXTERNAL APPLICANT SAMPLE
```

用户比较必须分两栏：

```text
PRIMARY EXTERNAL-COMPARABLE SAMPLE
INTERNAL PIPELINE SAMPLE
```

联合培养（joint-training）单独标注：既不是纯 internal，也不是纯 external。

## 8. Entry Profile 字段（每名 Primary student）

至少调查：

```text
person / target advisor / relation evidence
admission or enrollment year
admission route if public
pre-admission bachelor institution
pre-admission master institution
pre-admission major / degree
internal vs external pipeline
pre-admission publications
pre-admission first-author publications
pre-admission accepted outputs
pre-admission research direction
research continuity with target advisor
public academic awards
public research / project experience
prior relation with advisor or group before admission
coverage / unknowns
```

来源优先级：

```text
1. official advisor/student roster with explicit relation
2. thesis / dissertation
3. official university student profile / news
4. student academic homepage / public CV
5. ORCID（identity anchor only，见 §5 ORCID 边界）
6. publisher
7. DBLP / OpenAlex / Semantic Scholar
8. institutional repository
```

**Publication identity**：严格 person identity；同名风险未解决 → `UNRESOLVED`，不得靠姓名 merge。

**不追私人数据**：电话、私人微信、家庭、健康、私人成绩、私人 CV、私人截图、非公开申请材料。
GPA / ranking / language score 只有本人公开学术 CV 或官方公开来源明确写出时才记录。

## 9. Missingness Discipline

```text
NOT FOUND != DOES NOT EXIST
```

没有找到入学前论文时写：

```text
NO_PUBLIC_PRE_ADMISSION_PUBLICATION_FOUND / AFTER_BOUNDED_SEARCH
```

或：

```text
PUBLIC_EVIDENCE_INSUFFICIENT
```

**禁止**直接写 `NO PUBLICATIONS`，除非存在足够强的完整 publication record 支持负向判断。

```text
MISSING_TO_NEGATIVE_INFERENCE = 0
```

## 10. Aggregation（denominator 纪律）

只在 denominator 清楚时计算。至少报告：

```text
CONFIRMED_STUDENT_SAMPLE_N
ENTRY_YEAR_RESOLVED_N
ROUTE_RESOLVED_N
EXTERNAL_ENTRY_N
INTERNAL_PIPELINE_N
PRE_ADMISSION_PROFILE_SUFFICIENT_N
PRE_ADMISSION_PUBLICATION_POSITIVE_N
PRE_ADMISSION_FIRST_AUTHOR_POSITIVE_N
RESEARCH_CONTINUITY_POSITIVE_N
```

每个 rate 必须写 **numerator / denominator**（以及适用时的 conditioning set）。

```text
PRE_ADMISSION_PUBLICATION_POSITIVE_RATE
= positive evidence / profiles with sufficient publication-history coverage
```

**不要把公开信息缺失的人放进"无论文" denominator**。同时单独报告：

```text
PUBLICATION_HISTORY_COVERAGE_RATE
```

ORCID 加固后另需报告（见 §0.1.6 / §0.1.8）：

```text
ORCID_DISCOVERY_ATTEMPTED / CONFIRMED / PROVISIONAL / NOT_FOUND / CONFLICT
ENTRY_CUTOFF_OFFICIAL(A) / PROVISIONAL_ORCID(C) / YEAR_ONLY(B+D) / UNRESOLVED(E)
PUBLICATION_HISTORY_SUFFICIENT / PARTIAL / UNKNOWN
PRE_ADMISSION_PUBLICATION_POSITIVE_WITNESSES   （不要求 coverage，避免隐藏已知 positive）
NOT_OBSERVED__PARTIAL_COVERAGE_COUNT / TEMPORALLY_AMBIGUOUS_STUDENT_COUNT
ORCID_WORK_RECORDS_OBSERVED / ORCID_WORK_RECORDS_NEWLY_OBSERVED
PRE_ADMISSION_WORKS_NEWLY_CONFIRMED
```

**ORCID work 计数字段语义（2026-09-14 收紧）**：

```text
ORCID_WORK_RECORDS_OBSERVED          = 通过 ORCID 观察到的作品记录条数
ORCID_WORK_RECORDS_NEWLY_OBSERVED    = 其中此前未记录在本流程/本 repo 中的条数
record observed through ORCID != globally novel publication
```

`ORCID_WORK_RECORDS_NEWLY_OBSERVED` 与 `PRE_ADMISSION_WORKS_NEWLY_CONFIRMED`
**不得混用**：前者是"通过 ORCID 新看到"，后者是"新确认为入学前产出"（要求 cutoff 分类安全）。

要求 `ORCID_DISCOVERY_ATTEMPTED == PRIMARY_STUDENTS`。

## 11. Advisor-level Pattern（NON-CANONICAL）

第一版**不创建 canonical enum**。允许自然语言分析措辞，例如：

```text
research-experience-heavy observed sample
mixed entry profile
internal-pipeline-heavy
external-entry-friendly signal
insufficient sample
```

解释强度随样本变化（分析指导，不是 enum）：

```text
N = 1     → anecdotal only
N = 2     → weak signal
N = 3–4   → provisional observed pattern
N >= 5    → stronger observed pattern
```

同时考虑非独立性：same admission route / same institution pipeline / same source dependence。

明写：

```text
NON-CANONICAL / NOT SCORE / NOT REQUIREMENT
```

## 12. User Comparison（不改 score）

读取 current canonical Profile，不从提示词硬编码用户状态。论文状态严格区分
`revision / accepted / published / indexed`（`Major Revision != accepted`）。

比较维度（只比有证据支持的）：

```text
Formal eligibility
Academic institution background
Pre-admission research output
First-author research signal
Research continuity
Internal/external applicant comparability
English / formal language gate
Engineering / system experience where relevant
```

允许表述（例）：

```text
formal rule appears satisfied
conditional on 2027 rule
within observed public sample range
research stronger than some observed samples
institutional background weaker than observed sample
not comparable because sample is internal pipeline
insufficient evidence
```

**禁止**：

```text
admission probability / 录取概率百分比
70% chance / high probability / 稳录 / 基本没戏
```

## 13. Stop Rule

**Per student** 达到以下即停：

```text
relation confirmed
+ entry year resolved or explicitly unresolved
+ academic background reasonably searched
+ pre-admission publication search completed
```

高质量 source families 穷尽 → `UNRESOLVED_AFTER_SEARCH`；不要无限查询。

**Per advisor** 满足：

```text
formal baseline obtained
+ >= 2 usable student profiles
```

即可形成结果。若 `usable student profiles < 2` → `INSUFFICIENT_OBSERVED_SAMPLE`，停止，
**不得为凑数降低 relation gate**。

## 14. Evidence 与输出纪律

- 直接来源事实 → `SOURCE Evidence`；跨来源整合 → `SYNTHESIS Evidence`。
- 不一 URL 一文件；按 **advisor + student entry-profile source family** 合理归档。
- 复用 repo 既有 Admission Evidence；只有缺失或 outdated 时才新增。
- 本流程**不**修改 Advisor score / status / priority / blocker / veto，不建 Decision，不联系任何人。
- 不联系学生、不联系导师；不使用匿名论坛、私人社交媒体、私信、付费墙绕过。

## 15. 与其他 Skill 的边界

- `phdscout-admission-audit`：正式门槛 owner（本流程的 Layer A 上游）；
- `phdscout-publication-corpus`：论文语料与署名上下文（本流程的上游输入之一）；
- `phdscout-identity-resolution`：仅当升级为 **target Advisor 本人**的 person-level identity 问题；
- `phdscout-evidence-verification`：若某 observed-profile high-impact claim 需要独立复核；
- 本文件不创建新顶层 Skill、不改变 canonical ownership。
