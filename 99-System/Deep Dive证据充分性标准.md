---
type: system-spec
version: 1.2
updated: 2026-11-17
tags:
  - phdscout/system
  - phdscout/deep-dive
  - phdscout/evidence-governance
  - phdscout/verification
---

# Deep Dive Evidence Sufficiency Standard V1

## 0. 目的与边界

本标准是 Governance V1.2 Deep Dive Completion Contract 之上的质量约束层，回答：

> 支撑当前结论的证据，是否查得足够深？

[[99-System/数据模型与字段规范]] 第 11 节继续唯一规定 axes、state、terminal 与 COMPLETE 的结构语义；本文件唯一规定 required axis 的最低调查深度、high-impact claim threshold、4/5 分证据门槛、full-text trigger、negative claim protocol 及 Evidence-based score ceiling。两者不可互相替代。

V1.3 Phase 1 新增 Independent Evidence Verification Contract（[[99-System/数据模型与字段规范]] 第 17 节）。三者职责分离、不可互相替代：

```text
Completion:  是否查完要求的维度（axes terminal？）
Sufficiency: 强结论 / 高分是否有足够证据（evidence depth？）
Verification:高影响 claim 是否完成独立二次复核（independent re-check？）
```

Verification Contract 不得变成"有 verification 就自动允许 4/5 分"，CONFIRMED 也不自动等于 strong claim；4/5 与 strong claim 仍须通过本标准的 evidence sufficiency 与 applicability/currentness 检查。

```text
TERMINAL != SUFFICIENT_FOR_STRONG_CLAIM
SUPPORTED != AUTOMATIC_4_OR_5
COMPLETE != ALL_FACTS_KNOWN
```

一个 axis 可以用 `SUPPORTED` 支持“存在一个具名项目”，但这不自动满足 `score_funding: 5`。若 axes 均已终态而强 claim 证据不足，Deep Dive 仍可 COMPLETE；必须降低 claim、降低 score，或将具体未知保持 `UNRESOLVED` / blank。

本标准不新增 Advisor/Evidence/score required field，不新增 axis state、Evidence enum、nested per-claim reliability、numeric confidence 或 claim graph。

## 1. 核心原则

```text
SUFFICIENCY != SOURCE COUNT
```

充分性按以下链条判断：

```text
claim
→ applicability
→ currentness
→ attribution
→ evidence depth
→ source quality
```

- 一个直接、权威、明确适用的来源可以充分确认简单事实，例如 target-applicable 正式招生文件中的硬门槛。
- 多个间接或低质量来源不能叠加成强事实；主页关键词、目录措辞和论文标题不能相加推导导师当前主要研究身份。
- attribution、current research identity、platform ownership/access、mentoring 等易误判事实，原则上需要直接来源并完成必要 cross-check。
- 数量只作为最低反误判约束，不作为跨学科统一质量阈值；禁止设置“固定 10 篇论文、3 个国家项目、5 名博士或若干 CCF-A”之类规则。
- Unknown 必须保持 blank / `UNRESOLVED`，不得以 3 分填充。

## 2. High-Impact Claims

下列结论属于 `HIGH_IMPACT_CLAIMS`，必须达到本标准对应的更强证据门槛：

- `hard_blocker_status = PRESENT / CLEAR`；
- `veto_risk_status = PRESENT / CLEAR`；
- `score_research_fit >= 4`、`score_research_strength >= 4`、`score_platform_resources >= 4`、`score_mentoring >= 4`、`score_funding >= 4`、`score_graduation_safety >= 4`；
- `DIRECT_FIT = HIGH`；
- `PIVOT_COST = LOW / LOW-MEDIUM`；
- Formal Area `ADD / KEEP`；
- priority 为 `P0 / P1`，或 priority 实质升级；
- status 进入 `准备联系 / 重点候选`；
- `READY_FOR_EXPLORATORY_CONTACT = YES`。

High-impact 不等于机械要求两个来源。一个 direct authoritative source 可以闭合简单、明确、适用的 claim；涉及归因、持续研究线、培养关系或资源可用性的 claim，应由 direct source 加必要 cross-check 支撑。

风险三态同样受强门槛约束：`PRESENT` 必须由 current、applicable、可归因的直接 Evidence 确认；`CLEAR` 必须证明相关风险已在明确范围内被实际调查，并由可靠 Evidence 支持当前不存在阻断，不能由“未找到负面”推导。证据不足时保持 `UNRESOLVED`。

## 3. Required Axis Sufficiency Matrix

| Axis | Minimum Search Scope | Minimum Positive Evidence | Full-text Trigger | When `SUPPORTED` Allowed | When Must Stay Unresolved |
| --- | --- | --- | --- | --- | --- |
| `identity` | 当前 institution、unit、title、doctoral supervisor；策略依赖的行政/实验室角色也查 currentness | 当前官方教师/导师页、官方目录或近期正式招生目录；简单身份可由一个直接官方来源闭合 | 无；旧论文只可辅助历史 affiliation | 当前单位、职称、博导关系均有 current/recent direct support，且角色归因不冲突 | 只有旧论文 affiliation、旧新闻、仅历史目录，或当前单位/博导身份冲突未解 |
| `admission_applicability` | target cycle 优先；按每条 route 分开核对 unit、program、degree type、route、personal listing、quota、eligibility；target 未发布时审计正式发布面 | target-applicable 正式招生/学院文件；reference cycle 仅作参考并记录 applicability | 通常不需要论文全文；附件/PDF正文决定门槛时必须读取完整适用条款 | 目标或参考周期的 route 核心事实已按 route 分层，适用边界与未知写清；`NOT_PUBLISHED` 有正式发布面审计 | 跨专业/学位类型/学院/周期外推，个人 listing/quota 被博导身份替代，或 target 发布面未审计 |
| `current_research_identity` | 通常覆盖 2022–current 的近 3–5 年 corpus；研究转向时向前扩展；结合当前官方方向、论文与必要项目 | `PRIMARY / RECENT_PRIMARY` 通常需至少 2 项独立近期工作，并有跨时间连续性或官方方向对应；`EMERGING` 可由 1–2 项近期工作加当前方向/项目 signal | 实现深度会改变研究身份时触发第 5 节 | 能把研究线区分为 `LONG_TERM_PRIMARY / RECENT_PRIMARY / SECONDARY / EMERGING / HISTORICAL`，且当前主线不是由单篇或关键词推得 | corpus/作者归属不足、只有单篇、只有历史成果，或实现级 claim 缺全文/官方 artifact |
| `formal_area_mapping` | 对照 Formal Area 正式定义，检查当前方向、近期工作/项目与实现层证据 | `ADD / KEEP` 至少为当前官方方向 + 近期 publication/project，或至少 2 项近期独立工作形成连续线 | area 依赖 kernel/runtime/system/communication/hardware 等实现 claim 时触发 | area 有连续、当前、可归因的实质研究线；局部交集可在正文标 adjacent/emerging | 仅由 GPU/cloud/LLM/edge/networking 等关键词映射，或只有单项弱交集 |
| `funding_projects` | 具名项目、角色、周期/currentness、与目标方向关系；高分时启用 Project Ledger | 至少一个可归因具名项目；`>=4` 必须有 Project Ledger 且角色/currentness 基本清楚 | 项目技术内容会改变研究身份/fit 时，读取正式项目说明或详细报告 | 能确认项目存在及其有限语义；不得把“存在项目”升级为强 funding claim | 只有“主持多项”概括、项目未具名、角色/当前性不明而结论依赖这些信息 |
| `platform_access` | 区分 `PAPER_EXPERIMENT / LAB / TEAM / INSTITUTION / PERSONAL` 与 `ACCESS / INVENTORY / OWNERSHIP / PERSONAL_QUOTA`、currentness | 与所声称 scope/relation 对应的直接证据；高分需当前且 advisor/team/student applicability 成立 | 论文硬件会影响 platform/fit/strategy 时读取全文实验设置；ownership 需直接资产来源 | 资源事实按 scope/relation/currentness 限定，且不发生 attribution leap | paper hardware 被外推为 lab asset，学校平台被外推为团队/个人可用，或 currentness 未闭合 |
| `mentoring` | current/graduated、degree、关系、outcome；score 非空即启用 Mentoring Ledger | 至少一条可靠培养事实；只有 `PRIMARY` 进入 verified-primary aggregate | 通常不需要论文全文；作者贡献/指导关系依赖论文时读取正式作者/致谢信息但不自动推 PRIMARY | 能按 PRIMARY/SHARED/ASSISTED/PAPER_GUIDANCE/LAB_ROSTER_ONLY/STRONG_PRIMARY_CANDIDATE/UNVERIFIED 限定关系 | lab/team roster、共同作者、获奖或论文指导被外推为个人 PRIMARY，且真实关系仍未知 |
| `graduation_rules` | 分别查 university、college/program、advisor extra，并确认适用于目标培养主体/入学周期 | 当前且适用的正式制度；高分至少闭合 program-level 成果规则 | PDF附件/制度正文含实质要求时必须阅读全文，不以新闻摘要替代 | 可明确已取得哪些层级规则、哪些未知；简单校级流程可被支持但不代表高分 | 实际受学院/学科成果标准影响而该标准缺失，或导师额外要求未知却被写成安全 |
| `fit_and_score` | 对照 current Profile 的研究兴趣、`DIRECT / PARTIAL / NOT_YET_EVIDENCED` 与 Advisor current identity，核实研究起点、能力缺口及所依赖的训练安排，并审阅所有非空 score | 已充分的研究身份 Evidence + current Profile；依赖转型训练的判断须有对应支持依据；高分按第 4 节 anchor | 任一 implementation claim 会改变 fit/DIRECT_FIT/PIVOT_COST 时触发 | 整体研究适配、技术连续性与学习成本分别解释，Unknown 保留，score 可追溯 | 仅做 keyword matching，以兴趣或泛泛培养承诺替代可执行起点，target core stack 多项未证实却给低 pivot，或任何 4/5 缺证据门槛 |
| `strategy` | 综合 value/information、continuity、blocker/veto、时效、资源投入与下一步；不等同 score 排名 | 直接引用支撑策略的 Evidence/Advisor synthesis；状态变化另建 Decision | 依赖技术深度的优先级/联系理由触发相应全文规则 | 当前动作与现有证据、未知和风险一致；P0 有 time-sensitive actionable reason，P1 值得当前投入 | confirmed fatal blocker 未处理，P0 无时效动作，或 P1/联系结论只因总分/学校标签产生 |

`doctoral_supervisor: "yes"` 至少由当前官方导师页或近期博士招生目录支撑。某周期目录列名只证明该周期 listing，不自动证明永久个人 quota。

## 4. Score Evidence Anchors

以下 anchor 规定证据充分后的语义；没有达到高分 evidence pattern 时，使用第 9 节 ceiling。未知仍留空，不是 3。

### 4.1 Admission feasibility

- `5`：target-cycle route/personal applicability 明确；Current Profile 满足 mandatory requirements；无已知硬阻断；存在明确个人招生或 route 正面信号。
- `4`：target-cycle 核心资格基本明确且可满足；个人 route/quota 仍有一般不确定，但无重要 eligibility gap。
- `3`：路径基本合理，但 target cycle、个人名额或学院条件仍有重要未知；或 current background 有中等竞争短板。
- `2`：current/reference evidence 显示实质资格/背景风险，但 target cycle 尚无 confirmed fatal blocker。
- `1`：可靠、适用、current/target Evidence 确认严重门槛不满足或极高且明确的可行性问题。

Reference cycle 可以影响 feasibility 判断，但不得单独支持 target-cycle `hard_blocker_status: PRESENT`。

### 4.2 Research fit

自 Profile V4 起，`score_research_fit` 衡量**当前证据支持的整体研究适配**：研究兴趣与问题交集、已证明基础能承担的起始任务、关键知识缺口和训练路径共同决定。博士学科名称、技术栈相似度或兴趣强弱均不能单独决定分数；尚未完成的学习不计作已掌握能力。

- `5`：申请人有明确兴趣，与导师 current primary/strong secondary 存在实质问题交集；已证明基础足以承担具体研究起始任务，关键补栈路径及必要支持已有可追溯依据，未决项不动摇研究起点可行性，整体高度适配。
- `4`：兴趣、问题交集和具体起始任务明确；已证明能力可直接使用或有具体迁移机制，重要知识缺口有依据充分的训练安排；仍有可界定的学习负担或适配限制，整体较强。
- `3`：真实问题交集与可迁移基础已确认，起始任务和补栈方案有依据，但已知学习负担或适配限制使研究路径仅基本可行。
- `2`：已核实的研究需求与现有基础存在显著差距，虽有局部兴趣或方法交集，现有训练安排不足以支撑预期研究起点。
- `1`：已确认的兴趣与实际研究问题明显不一致，或已核实的关键能力/训练约束使合理研究起点无法成立。
- 留空：具体兴趣、研究任务、已有基础或关键训练支持的证据不足以判断。学科开放仅允许调查，不能替代对具体问题的兴趣确认；缺材料不自动记 1–3 分。

**4/5 分证据门槛**：

1. 兴趣来自 current Profile 或申请人明确陈述；导师当前研究问题由本标准要求的近期论文、项目或官方方向等 Evidence 支撑。兴趣自述只证明兴趣，不证明技术能力。
2. 说明“已证明能力 → 具体研究起始任务”的迁移机制，区分可以现在承担的工作与需要训练后承担的工作。直接连续路径与跨领域转型均按此检查。
3. 若结论依赖补栈，须列明关键缺口、学习先后与可核验的训练支持，例如与缺口对应的课程/培养安排、团队实际训练材料或导师具体回复。仅有“欢迎跨专业”、泛泛表示愿意指导或推测申请人能学会，不足以满足门槛。关键支持尚未确认时不支持 4/5；能否给较低分仍须按已有事实判断，否则留空。

整体匹配分不改变技术连续性与转型成本的独立含义：`DIRECT_FIT = HIGH` 同时要求 core research problem overlap 与 core implementation/method overlap；`PIVOT_COST = LOW / LOW-MEDIUM` 时，不得存在多个 target core stack 为 `NOT_YET_EVIDENCED`。研究匹配 4/5 不自动意味着 DIRECT_FIT 高或 PIVOT_COST 低，也不替代招生资格、导师培养、毕业安全和职业发展维度的独立证据。结构化 capability bridge 继续使用数据模型 §24 的既有规则，不由本节反推改写。

### 4.3 Research strength

- `5`：近 3–5 年持续、多年份、高质量且 advisor attribution 清楚的 current corpus，不是单一爆点。
- `4`：current corpus 较强、连续且有多项可靠高质量成果，但规模、持续性或归因略弱于 5。
- `3`：有稳定科研产出，质量与连续性基本可接受。
- `2`：近期产出弱、方向漂移大或高质量证据有限。
- `1`：明显缺乏近期可靠科研证据。

学校名气、总论文数或跨学科统一 CCF-A 数量阈值均不能替代 currentness、continuity、quality、advisor attribution 与 research-line relevance。

### 4.4 Platform/resources

- `5`：target-relevant current LAB/TEAM inventory + actual ACCESS 已确认，或有明确 dedicated quota/privileged resource。
- `4`：强 current institution/lab/team platform，且 advisor/team/student access 有实际证据；dedicated inventory/quota 可尚未完全闭合。
- `3`：强 institution platform 存在但 advisor/team applicability unresolved；或有真实 historical paper testbed 加 current institution environment。
- `2`：target-specific resource 弱，或证据主要为历史 paper environment。
- `1`：可靠证据显示明显缺乏研究所需资源。

Institution inventory only 通常 ceiling 为 3。

### 4.5 Mentoring

- `5`：多个 verified PRIMARY 样本，且除 current roster 外存在毕业、成果、去向或获奖等结果链；或官方个人主页提供足够完整的个人 current + graduated 培养体系。
- `4`：至少一个 verified PRIMARY 博士样本，并有额外 current/graduated/outcome Evidence，个人归因较强但覆盖未完整。
- `3`：至少一个可靠 PRIMARY 样本或较强个人培养 Evidence，但系统性毕业/去向/结果覆盖有限。
- `2`：主要是 team/lab roster、shared 或间接培养信号。
- `1`：存在可靠、适用的明显负面培养 Evidence。

Roster 数量大不自动支持 5。

### 4.6 Graduation safety

- `5`：current applicable school/program rules 与关键成果标准透明，且有证据支持未存在额外高风险要求。
- `4`：至少闭合 program-level current rules，关键要求可评估，重要额外风险没有未解决缺口。
- `3`：当前适用规则基本可评估但仍有一般不确定；不得用学校名气或“未搜到负面”生成。
- `2`：已知要求偏严、透明度较低或存在实质但未致命风险。
- `1`：可靠适用 Evidence 确认异常高要求或重大毕业风险。

若实际受学院/学科具体成果标准影响而该标准未取得，原则上 blank。

### 4.7 Funding/projects

- `5`：多项 current/recent 高价值具名项目且 lead role 有直接 Evidence；或一项重大/重点 lead 加其他持续项目/产业合作，形成明显持续优势。
- `4`：至少一项 current/recent 具名重点项目或多项具名项目，角色和 currentness 基本清楚。
- `3`：项目存在且相关，但规模、角色或 currentness 有限/部分未知。
- `2`：证据弱、历史为主或与目标方向联系有限。
- `1`：可靠证据显示资源明显不足或缺乏相关项目。

`score_funding >= 4` 必须有 Project Ledger；`DATE_UNKNOWN_PAGE_LISTED` 不得冒充 `DATE_VERIFIED_CURRENT`。

### 4.8 Career

- `5`：有 advisor/team 明确毕业去向、产业/学术网络，以及与用户目标相关的实际发展路径；不能只靠名校或大实验室。
- `4`：有多项可归因的去向/合作/发展信号，且与用户目标相关，但个人覆盖尚不完整。
- `3`：institution/team 环境具备一般发展价值，advisor-specific outcomes 有限。
- `2`：可验证的发展路径较弱、相关性有限或主要依赖 institution reputation。
- `1`：可靠证据显示与用户目标严重不匹配或存在明显发展风险。

不得把整个团队 alumni 自动归因给个人导师。

## 5. Full-Text Trigger

下列实现级 claim 不能只依赖论文 title/abstract：

```text
custom CUDA implementation
kernel optimization
runtime/framework implementation
system architecture
scheduler implementation
memory hierarchy optimization
communication primitive
RDMA/RoCE/NCCL/collective
GPU cluster implementation
real hardware deployment
performance bottleneck attribution
profiling methodology
kernel fusion
hardware ownership
production serving
real multi-node system
```

当这些 claim 会改变 research identity、Formal Area、research fit、DIRECT_FIT、platform score 或 strategy 时，至少读取 full paper、official artifact/repository 或 official detailed technical report 之一。若均不可取得，只能降为 topic-level Evidence、`EMERGING` 或 `UNRESOLVED`，不得推测 implementation depth。

## 6. Conditional Axis Sufficiency

### 6.1 Author disambiguation

使用 publication corpus 时，普通姓名至少以 DBLP PID/ORCID 加 affiliation、稳定 coauthor network 或 current official page 形成闭合。高同名风险至少使用两个独立 disambiguator；无法排除 conflation 时不得把完整 corpus 归因给目标导师。

当歧义上升到**人级身份问题**（identity trigger：姓名多个 romanized / 异体变体影响归因、无法排除同名人 conflation、需要 canonical"此人是谁 / 该外部 profile 是否同一人"记录）时，按 [[99-System/数据模型与字段规范]] §18 触发 Structured Identity Resolution V2：身份事实与 identity_ledger 只存于 Evidence（canonical §12.6 / §18），Advisor 只收四个 identity current summary 字段（`identity_resolution_status` / `identity_checked_at` / `identity_summary` / `identity_evidence`）；`RESOLVED` 属 strong claim，Evidence-first 门禁见 canonical §18.6，证据不足时只能 PROVISIONAL / CONFLICTED / UNRESOLVED。author disambiguation 的 corpus 归因消费该 identity Evidence 做闭合，不各自发明第三套身份字段。执行层见 `.agents/skills/phdscout-identity-resolution/SKILL.md` 与 [[99-System/Agent工作流]] §L。

### 6.2 Publication type 与 bibliography

Publication Ledger 必须保存 publisher、DBLP 或 official proceedings 的正式 bibliographic `title`、`year`、`venue`、`publication_type`，以及可靠可得时的 `pages`。正文可用简称，typed ledger 禁止使用自拟/概括标题。

```text
presentation format != publication type
```

Poster session、oral presentation 或 showcase 形式不能单独决定 `POSTER / MAIN_FULL / JOURNAL`。

### 6.3 Hardware attribution

硬件影响 score/fit 时必须确认 `resource / scope / relation / currentness`。论文实验环境只支持 `PAPER_EXPERIMENT + ACCESS` 范围；LAB/TEAM inventory、ownership 与 personal quota 各需对应直接证据。

### 6.4 Web dataset completeness

声称 complete/all/none/not published/no listing 时，必须记录 scope、pagination、pages visited、raw items、deduplicated items、first/last、stability 与 fallback，并遵守 [[99-System/网页抓取与完整性验证]]。没有 PASS 时只能使用与事实相符的 `PARTIAL / UNKNOWN / BLOCKED_WITH_FALLBACK / NOT_VERIFIED` 等口径。

## 7. Negative Claim Protocol

允许使用 `NOT_FOUND_IN_SCOPED_EVIDENCE` 或 `SCOPED_NEGATIVE`，前提是记录：

- search scope；
- time range；
- sources；
- keywords/query；
- fallback 与访问限制。

Negative claim 只对已记录范围成立：没搜到 NCCL 不等于不做 NCCL；没看到 GPU 不等于没有 GPU；没看到 2027 目录不等于 2027 不招生。未完成足够范围的检索时使用 `UNRESOLVED_AFTER_SEARCH`、`BLOCKED_WITH_FALLBACK` 或普通未知语义，不写绝对否定。

## 8. Reliability、Attribution 与 Bibliographic Integrity

继续使用 [[99-System/数据模型与字段规范]] 的 frozen taxonomy：

- `A`：正式招生/制度文件、政府或学校正式数据库；
- `A-`：导师/实验室官方页、导师直接回复；
- `B`：论文、出版社、可靠索引、学校官方新闻；
- `C/D`：第三方或线索来源，不能单独支撑 high-impact claim。

“official”不是自动 `A`：学校官方新闻仍通常为 `B`。Mixed SYNTHESIS 使用保守的 document-level reliability；不同 claim 质量差异足以改变决策时，应拆分 Evidence 或在 Claim Matrix 明确边界。正式 bibliography 必须使用来源中的正式题名，不得用 Agent 自拟简称代替。

## 9. Evidence-Based Score Ceiling

Score ceiling 是语义规则，不新增 YAML 字段：证据深度未达到相应 anchor 时，即使 narrative 看似合理也不得给 4/5。

- 只有学校级 GPU 集群且 advisor/team access unresolved：platform 通常 ceiling = 3。
- 只有一个 current PRIMARY 学生、无毕业/outcome 链：mentoring 不能给 5。
- 只有一篇 AI Systems 工作、其余 current primary 完全不同：不足以支持 research fit = 5，也不足以把该方向写成成熟 primary。
- Target-cycle 规则未发布：不得由 reference-cycle `NOT_MET` 推导 target `hard_blocker_status: PRESENT`。
- 只有校级一般答辩流程、缺 program-level 成果标准：graduation 原则上 blank，不得给 4/5。
- 项目仅“页面列为在研”且缺日期/角色：不得用 `DATE_UNKNOWN_PAGE_LISTED` 推导 funding = 5。

Ceiling 不表示低分事实已成立；若缺的是关键事实，仍应 blank。

## 10. Strategy Threshold

Priority 不等于 score 排序。`P1` 至少要求 high information/value、有依据的研究适配或值得定向核验的转型路径、没有 confirmed fatal blocker，且当前值得投入调查/申请资源。路径可以基于已有能力连续性，也可以基于明确兴趣、具体研究问题及训练支持线索；待核验内容必须保留为未知，调查价值不能替代 §4.2 的高分证据门槛。`P0` 还必须有 deadline、contact window、application trigger 等 time-sensitive actionable reason。高分本身不能自动产生 P0/P1。

进入 `准备联系 / 重点候选` 或写 `READY_FOR_EXPLORATORY_CONTACT = YES` 时，必须能用 Evidence 说明：为何匹配、哪条申请 route 可行、哪些风险已解决、哪些未知将在联系中确认，以及当前行动为何值得。

## 11. Legacy Compatibility

```text
NO MASS REOPEN
NO MASS RESCORE
NO MASS BACKFILL
```

本标准自 2026-08-30 起适用于 future new Deep Dive、future full Deep Dive redo、material Profile-triggered reevaluation 与 explicit targeted backfill。既有 COMPLETE 保持合法，不因新标准自动变为 STALE；只有未来发生 material semantic reassessment 时，才按 touch-on-write 应用本标准。Typos、URL、email、next_action 文案等 trivial touch 不触发重开或重评分。

2026-11-17 对齐 Profile V4 的 §3、§4.2 与 §10 自本次修订起用于新评分和定向重评；历史分数及其 Profile/日期绑定保留，实际比较或申请动作需要时复核，不批量重算。此修订不改变九维权重、其他维度 anchors、Verification Contract 或 capability inventory。

## 12. Anti-Patterns

| Code | 禁止推理 |
| --- | --- |
| `KEYWORD_TO_AREA` | GPU → HPC |
| `KEYWORD_TO_SYSTEM` | LLM → AI Systems |
| `PAPER_HARDWARE_TO_LAB` | paper A100 → lab A100 |
| `TEAM_TO_PERSON` | lab student → advisor PRIMARY |
| `REFERENCE_TO_TARGET` | 2026 → 2027 |
| `PRESENTATION_TO_PUBLICATION` | poster session → POSTER publication |
| `OFFICIAL_TO_A` | official page → reliability A |
| `PARAPHRASE_TO_BIBLIOGRAPHY` | 自拟论文简称 → typed ledger title |
| `NOT_FOUND_TO_NONE` | 没找到 → 没有 |

## 13. Pre-COMPLETE Sufficiency Gate

每个新建、完整重做、material re-evaluation 或 targeted backfill 的 Deep Dive，在写入 COMPLETE 前必须逐项审阅 `DEEP_DIVE_SUFFICIENCY_GATE`：

1. Required axes terminal？
2. Activated conditional axes terminal？
3. High-impact claims satisfy stronger evidence threshold？
4. Target/reference cycle separated？
5. Current/historical research separated？
6. Any implementation claim requiring full text？
7. Any hardware attribution leap？
8. Any team→person mentoring leap？
9. Any Formal Area based on keywords only？
10. Any 4/5 score without sufficient evidence？
11. Any negative claim without documented search scope？
12. Typed bibliography uses official titles？
13. Reliability taxonomy correct？
14. Unknown preserved as blank/UNRESOLVED？
15. Current Advisor synthesis matches Evidence？

全部完成人工/Agent 审阅后，才允许提交新的 COMPLETE Deep Dive。Validator 只校验可机械确定的 YAML/typed structure，不能替代上述语义 gate。

## 14. Adaptive Deep Dive 与 Sufficiency 的关系（V1.3 Phase 4）

Governance V1.3 Phase 4（Adaptive Deep Dive V1，canonical 见 [[99-System/数据模型与字段规范]] §19）只改变 research ordering / question selection / source selection / handoff / stop decision，**不改变**本标准的任何 sufficiency 语义：

- Adaptive stop（"不再继续查下一个问题"）**不等于** axis terminal；`DEEP_DIVE_SUFFICIENCY_GATE` 照常在 COMPLETE 前独立执行。
- Strong claim / 4/5 分仍必须满足本标准的 evidence depth 与 applicability/currentness 检查；adaptive 找到的证据不自动升级 claim。
- Negative claim protocol（第 7 节）、full-text trigger（第 5 节）与 score ceiling（第 9 节）对 adaptive rounds 产出的证据同样适用。
- Adaptive 每轮选问题时可参考本标准的 sufficiency matrix 定位缺口，但问题选择的质量（是否 decision-relevant）是 Agent/QA 语义判断，不由 validator 证明。
