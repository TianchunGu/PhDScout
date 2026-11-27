---
type: system-spec
version: 1.0
updated: 2026-11-14
tags:
  - phdscout/system
  - phdscout/research-group-intelligence
---

# Research Group Intelligence V1（RGI V1）— Track Roadmap & Scope Freeze

## 0. 本文件状态与 ownership

本文件是 **Research Group Intelligence V1（RGI V1）** track 的唯一 roadmap 与 scope owner，
与 `99-System/Discovery-Matching-Optimization-Roadmap.md`（DM Track）平行。

它只承载 RGI 的 scope 冻结、阶段状态、issue 映射与边界语义，**不是第二套 truth system**：

- Advisor current state（score / status / priority / investigation_status / current_conclusion）唯一 canonical source 仍是 `03-Advisors/` YAML；
- 来源与事实仍由 `05-Evidence/` 持有；RGI 的 graph / text 产物默认 **NON-CANONICAL**；
- lifecycle / 申请策略 transition 仍由 `07-Decisions/` 持有；
- 申请人长期事实仍由 `01-Profile/` 持有；
- canonical schema / enums 仍唯一在 `99-System/数据模型与字段规范.md`。

**治理动机**：RGI V1 的 A+B+C 规划此前只落在 GitHub Issues 上。Issue 是执行载体，
**不是 repo canonical**——新 session 读仓库看不到它。本文件把该 track 的规划拉回 repo 内。

来源：`08-Logs/综合与其他/Idea-Inbox.md` 的 `IDEA-20260913-001`（已 PROMOTED 到本文件 + Issues）。

```text
RGI_V1_SCOPE_FROZEN = YES
RGI_V1_NAME = Research Group Intelligence V1
RGI_V1_CANONICAL_DOC = 99-System/Research-Group-Intelligence-V1.md
RGI_V1_DESIGN = COMPLETE（A: 架构判断 / B: 开源实现调研 / C: 任务分解，2026-09-13）
RGI_V1_EXECUTION_ISSUES = #2 #3 #4 #5 #6 #7 #8
RGI_V1_EPIC = #9（EPIC / milestone tracker；GitHub connector 无原生 Milestone 接口）
RGI_V1_IMPLEMENTATION = COMPLETE（G1–G7；tools/group-research/；2026-09-13）
RGI_V1_IMPLEMENTATION_AUTHORIZATION = GRANTED_BY_USER（2026-09-13 初始实现：先单导师端到端 PASS；该阶段禁止批量，后续全量另获授权见 §11）
RGI_V1_PILOT = PASS（exactly one advisor = 示例大学-示例导师；witness 全部程序化断言通过）
RGI_V1_PILOT_FINAL_HARDENING = PASS（双结构视图 + 真实追溯门禁 + 三态 evidence basis；见 §10）
RGI_V1_PORTFOLIO_WIDE_ROLLOUT = PASS_WITH_EXPLICIT_LIMITS（128/128 accounting；见 §11）
RGI_V1_PILOT_REPORT = 06-Comparisons/示例对比/RGI_V1_pilot.md
RGI_V1_PORTFOLIO_REPORT = 06-Comparisons/跨校与综合/2026-09-13_RGI_V1_Portfolio_Full_Rollout.md
RGI_V1_BATCH = EXECUTED（用户 2026-09-13 授权 FULL_ROLLOUT_AFTER_HARDENING 后完成 128 位全量；见 §11）
RGI_D1_NETWORKX_LEIDEN_DEPENDENCY = DECIDED（见 §5 D1）
RGI_D2_TOOL_LOCATION = DECIDED（见 §5 D2）
RGI_D3_SKILL_AND_PHASE = OPEN（见 §5 D3）
RGI_V1_NEXT_ACTION = 等待用户单独授权后才讨论：relation 覆盖率提升 / 摘要 enrichment / cross-case validation / D3
```

**授权适用性（2026-11-14 澄清）**：初始单导师阶段的禁止批量不否认 §11 已获用户授权并完成的那一次全量运行；§12 保存其语义修复后的结果口径。历史一次授权不自动覆盖新增批次、材料化 relation closure 队列或后续能力扩张。未获相应新授权前不执行这些任务；摘要 enrichment、跨导师 community 比较、中心性排序仍禁止。当前运行须读取 §2–4 与 §10–12 的范围和门禁，不把早期运行状态或统计当成最新结果。

**与 Governance V1.3 的关系**：本文件**不修改** `99-System/Governance-V1.3-Roadmap.md` 的
phase 边界（Phase 1–7 与 "Phase 2 Wave 3+ 未经授权" 全部保持）。RGI V1 若进入正式实施，
其治理登记方式（新的 governance phase 或独立 track 流程）由用户届时决定，本文件不预设。

## 1. 目标

把 PhDScout 从"单导师 publication / mentoring / research identity 调查"扩展到
**research-group-level intelligence**：

```text
Advisor-attributed papers
→ all ordered authors（已由 Publication Research Engine 保留有序 authors[]）
→ identity-aware Paper–Author bipartite graph
→ weighted coauthor projection
→ community / bridge / core structure
→ Evidence & Mentoring overlay
→ abstract / topic layer
→ temporal community + topic evolution
→ evidence-backed research-group profile
```

要回答的问题：哪些人长期构成稳定合作核心；哪些是学生/组内成员、哪些是同校或外部合作团队；
哪些合作簇只属于历史阶段；人员/community 变化与主题变化是否同步；课题组近年向什么方向演化。

**核心不是"画一张关系图"**，而是让"这个导师实际上由哪些研究小群体构成"成为可检验的判断。

## 2. 冻结原则（invariants）

```text
GRAPH DISCOVERS STRUCTURE
EVIDENCE EXPLAINS RELATION
CLUSTER != LAB MEMBERSHIP
COAUTHOR != STUDENT
CORRESPONDING != ADVISOR RELATION
PAPER_TIME_ROLE != CURRENT_ROLE
NO_MENTORING_EVIDENCE != CONFIRMED_NO_MENTORING_RELATION
```

图算法只能陈述结构事实（共著、边权、中心性、community）；**任何** `student / faculty /
external collaborator / historical collaborator` 标签必须来自 Evidence / Mentoring Ledger，
否则保持 `UNKNOWN`。此纪律与 `99-System/Deep Dive证据充分性标准.md` 及
`.agents/skills/phdscout-mentoring-outcomes/SKILL.md` 一致。

## 3. 架构决定

1. **双层模型**：structural graph layer（机械结构）+ Evidence relation layer（解释关系），二者不合并。
2. **二部图是分析 Source of Truth**：`Paper–Author` bipartite 为 SOT，`Author–Author` coauthor
   graph 只是派生 projection。这样每条边都能回溯到产生它的论文集合，并可按年份 / topic /
   paper type / Evidence attribution 重新切片——这是后续演化分析的前提。若只保留
   `A —5 papers— B` 就永久丢失了"哪 5 篇、哪几年、什么主题"。
3. **1-hop MVP scope**：只从目标导师**已归因** publication corpus 的论文展开全部作者；
   不递归抓取每个合作者的完整 publication corpus。
4. **全部产物 NON-CANONICAL**：graph / text artifacts 是 runtime / read-model，不自动写
   Advisor / Evidence / Decision / Contact，不自动 git add。
5. **Author node identity 与 Mentoring relation 分离**：`same person` 与
   `student / advisor / external collaborator` 是两层不同判断，任何 merge / split 必须可追溯到
   source / evidence-local ID，禁止 fuzzy-name auto merge。

## 4. Scope / NON-GOALS（冻结）

In scope（本 track 只允许）：

1. runtime-only author identity projection contract（消费现有 ordered `authors[]`，
   复用 `.agents/skills/phdscout-identity-resolution/SKILL.md`，不建第二套 canonical person DB）；
2. `Paper–Author` bipartite graph + 派生 coauthor projection（含 Newman collaboration weighting）；
3. 探索性 community / centrality / core 结构分析（fixed seed + stability report）；
4. Evidence / Mentoring overlay 与保守的 NON-CANONICAL community 关系标签；
5. abstract 保留分层（raw / runtime manifest / tracked derived topic）与 deterministic topic baseline；
6. 时间切片与 community / topic lineage（annual + rolling window）；
7. exactly one 单导师 correctness pilot（#8，示例大学-示例导师）；
8. pilot PASS 后才允许讨论 multi-advisor rollout。

NON-GOALS（冻结；对应各 issue 的 Scope Guard）：

1. NO graph database / vector database / RAG / embeddings-in-engine；
2. NO global canonical Author entity / NO recursive whole-field coauthor crawl；
3. NO automatic author merge / NO name-similarity auto-merge；
4. NO automatic lab / student inference from graph topology；
5. NO automatic scoring / ranking / admission-probability from graph metrics；
6. NO Advisor score / status / priority / research-identity mutation；
7. NO provider ID（DBLP pid / ORCID / OpenAlex ID）写入 Advisor canonical state；
8. NO full-corpus abstract 复制进 canonical Evidence；
9. NO 128-advisor batch run before pilot PASS；
10. NO dashboard / Obsidian interactive visualization in V1（pilot 后再决定）；
11. NO personality / lab-culture judgement from network topology。

## 5. 实现决策（D1/D2 已于 2026-09-13 决定；D3 OPEN）

### D1 — NetworkX 与 Leiden 的依赖选择（DECIDED）

**决定：`networkx==3.6.1` + nx-native Louvain（`louvain_communities`，fixed seed）+ resolution/seed sweep；
V1 不引入 Leiden backend，也不引入任何 C 扩展依赖。**

核验事实（2026-09-13，以 pinned 版本实测，非仅读文档）：

- **stable 3.6.1**：签名 `leiden_communities(G, weight=..., resolution=..., max_level=..., seed=..., *, backend=None, **backend_kwargs)`；
  不带 backend 调用直接 `NotImplementedError: 'leiden_communities' is not implemented by
  'networkx' backend`（本机实测）。community 文档页亦写明 *"These functions do not have
  NetworkX implementations. They may only be run with an installable backend that supports them."*
- **nx-native Leiden** 出现在 3.7 dev 线（`3.7rc0.dev0` 文档已无 `backend` 参数）。
- `networkx==3.6.1` 的**必需**依赖为空（numpy/scipy/matplotlib/pandas 均仅在 `default`/`extra`
  extras 下），因此 D1 的"零新依赖"路径在依赖树层面成立。

两条路径的处置：

- **A（已采用）**：只做 nx-native Louvain（`louvain_communities`，fixed seed 决定论），
  Leiden 记为 `NOT_PROVIDED_ON_PINNED_RELEASE`；
- **B（未采用）**：引入 `leidenalg` + `python-igraph`（C 扩展）——若未来要 Leiden 且仍 pin 3.6.x，
  必须单独记录该依赖决策。

### D2 — 新工具位置与依赖边界（DECIDED）

**决定：`tools/group-research/`（包名 `phdscout_group`）**，独立于 frozen 边界的
`tools/publication-research/`（canonical 边界见 `99-System/数据模型与字段规范.md` §21）。自带 `pyproject.toml` / `uv.lock` / `tests`，
沿用 `uv run --frozen` 与只读 / 离线 / 确定性约定；CI 以 `uv sync --frozen && pytest` 运行其
回归测试。

语料输入契约：**消费 Publication Research Engine 的 runtime JSON artifact**（不重新解析 DBLP，
避免第二套 parse 逻辑），并在提供原始 DBLP author profile XML 时按 engine `source_key`
回填 author pid；join 不一致（缺 key / 多 key / 作者数不一致 / 同位置姓名不一致）一律硬失败。

### D3 — 是否升格为治理 phase 与是否建 Skill

V1 当前 **无 Skill**（`NO_SKILL_YET`）。是否建 `phdscout-group-intelligence` 类 Skill、以及
是否按 `99-System/Governance-V1.3-Roadmap.md` 的 scope freeze → static → pilot → closure 模式
登记为正式 phase，均等待用户届时决定。

## 6. Issue 映射与依赖 DAG

| Issue | 阶段 | 内容 |
|---|---|---|
| #9 | EPIC | milestone tracker（非原生 Milestone） |
| #2 | G1 | 作者身份投影与分析语料合同 |
| #3 | G2 | Paper–Author 二部图与共著投影 |
| #4 | G3 | 社区发现、中心性与结构稳定性 |
| #5 | G4 | Evidence / Mentoring 覆盖层与课题组关系解释 |
| #6 | G5 | 摘要保留、主题表示与来源治理 |
| #7 | G6 | 时间切片与研究方向演化 |
| #8 | G7 | 示例导师单导师 Pilot 与端到端验收 |

```text
#2 Identity
 ↓
#3 Graph
 ↓
#4 Community
 ↓
#5 Evidence interpretation ─────┐
                                │
#2 → #6 Abstract/Topic → #7 Evolution
                                │
                                └────→ #8 Li Shigang Pilot
```

## 7. 与既有 owner 的接口（本 track 不改这些）

- `.agents/skills/phdscout-publication-corpus/SKILL.md` — 语义层仍由 Agent + 该 Skill 判断
  （attribution / representative / research identity / paper type / implementation depth / fit）；
  engine 只处理 evidence，不成为 evidence。
- `.agents/skills/phdscout-identity-resolution/SKILL.md` — person identity 歧义仍 handoff 该 Skill；
  RGI 的 runtime author node **不**创建 canonical identity 记录。
- `.agents/skills/phdscout-mentoring-outcomes/SKILL.md` — 图结构**不**自动新增 Mentoring Ledger row；
  只有独立 Evidence 调查才能升级 canonical relation。
- `08-Logs/综合与其他/Idea-Inbox.md` — `IDEA-20260913-001` 的 `promoted_to` 指向本文件与 Issues。

## 8. Pilot 与成功门槛

`#8` 使用示例大学-示例导师（现有最丰富的已核验作者 / 学生 / 外部合作方证据）作为
correctness pilot，必须通过的 witness 包括：Lixing Zhang 不得因同校 + 高共著误标为学生、
外部合作者 A（外部机构）保留 external collaboration、外部合作者 B（海外机构）即使示例导师为 corresponding
author 也不得推断 mentoring relation、历史 海外合作机构 阶段不得无条件解释为当前 BUPT lab structure。

PASS 门槛与后续 rollout 决策门见 `#8`；**pilot 未 PASS 时不得批量化**，
`BATCH_128_ADVISORS = NO`、`SCORE_CHANGE = NO`。

## 9. 实现与 pilot 记录（2026-09-13）

用户于本轮授权"先把 RGI V1 做到单导师端到端 PASS，再开始全量查询；不要现在直接跑全量"。
实现与 pilot 均已按此边界完成。

```text
TOOL = tools/group-research/（phdscout_group：corpus / identity / graph / community / overlay /
       topics / temporal / report / cli）
TESTS = 38 passed（合成 fixture；CI 以 uv sync --frozen && pytest 运行）
CORPUS = DBLP pid 24/6178-2，89 篇（2010–2026）；author pid 543/543；pid join EXACT
GRAPH = 179 author nodes / 543 bipartite edges / 960 coauthor edges
STRUCTURE = Louvain @1.0 → 10 communities；132/179 节点 COMMUNITY_UNSTABLE
OVERLAY = 16 declared / 15 matched / 1 unmatched（陈泽森）；relation coverage 14/179 = 7.82%
ABSTRACT_COVERAGE = 0.0（title-only token baseline；无 enrichment）
WITNESSES = PASS（pilot/check_pilot_witnesses.py 程序化断言；含确定性、可追溯性、
            Newman 权重、unknown-stays-unknown、2022 PHASE_AMBIGUOUS）
PILOT_REPORT = 06-Comparisons/示例对比/RGI_V1_pilot.md
CANONICAL_MUTATION = NONE（Advisor / School / Evidence / Decision / Contact / Profile 全部未改）
BATCH_RUN = NO
```

pilot 的两个治理结论：

1. **issue #8 的 witness 1 表述已过时**（原文要求 Lixing Zhang"应保留 external collaboration
   解释"；2026-09-13 post-audit repair 后其 canonical AMP role 已回退 `UNRESOLVED`）。
   实现按修正后的 canonical 状态执行；issue 文本尚未同步（本轮未改 GitHub Issue）。
2. **结构性发现：cluster 与 lab 在本语料上完全分离**——目标 author 几乎与所有节点共著
   （degree 178/178、betweenness 0.846），Louvain 未把其有证据支撑的学生放进他的社区，
   学生形成更密的独立 clique；目标自身 `membership_stability = 0.333`。这构成
   `CLUSTER != LAB MEMBERSHIP` 的真实语料级证明，也说明 **relation 覆盖率（7.82%）而非图算法
   才是"课题组群体分析"的瓶颈**。

## 10. Pilot Final Hardening（2026-09-13）

```text
RGI_V1_PILOT_FINAL_HARDENING = PASS
HARDENING_BASELINE = 4623040df1b887b3439a85aecdbc97aa697db0b2
EVIDENCE_BASIS_THRESHOLD_FIX = PASS
REAL_TRACEABILITY_WITNESS = PASS（新增 phdscout_group/checks.py；pilot 由 no-op 改为真实断言）
TRACEABLE_EDGES = 960 / 960      UNTRACEABLE_EDGES = 0
DUAL_STRUCTURAL_VIEWS = IMPLEMENTED
TARGET_CONSTRUCTION_BIAS_DISCLOSED = YES
ISSUE_8_LIXING_WITNESS_SYNC = PASS（ISSUE_8_CANONICAL_DRIFT = REPAIRED）
TESTS = 56 passed
```

冻结语义（本轮固化，全量沿用）：

1. **evidence basis 三态**：`coverage == 0 → NO_RELATION_EVIDENCE`；
   `0 < coverage < 0.50 → LABEL_DESCRIBES_EVIDENCE_BACKED_SUBSET_ONLY`；
   `coverage >= 0.50 → LABEL_DESCRIBES_MAJORITY_EVIDENCE`。**`confidence` 是独立轴**
   （0.50 / 0.30 阈值），不得与 `basis_state` 互相替代；`< 50%` 禁止 majority 措辞。
2. **真实追溯门禁**（`phdscout_group/checks.py`，pilot witness 与测试共用）：每条共著边必须
   `paper_keys` 非空、为 corpus universe 子集、无重复、且 `shared_paper_count == len(set(keys))`。
   全量同样运行该门禁。
3. **双结构视图**（artifact 同时输出，backward compatible）：
   - `structure` = `FULL_EGO_GRAPH`（含 target）；`centrality_scope =
     DESCRIPTIVE_WITHIN_EGO_CORPUS`；`target_connectivity_interpretation =
     CONSTRUCTION_CONDITIONED`。**1-hop corpus 中 target degree ≡ node_count-1（pilot 实测
     178 = 179-1），属采样构造性质，不得作为"团队中心性"或跨导师排序证据。**
   - `collaborator_structure` = `COLLABORATOR_ONLY_GRAPH`（移除 target 节点及其全部关联边；
     仅与 target 合作过的协作者保留为 isolate 而非消失）；`co_clustered_with_target_rate = None`。
   - `structural_views.community_interpretation_changed_after_target_removal` 记录两视图
     label multiset 是否改变（pilot = YES）。
4. **视图切换不得改变 Evidence-backed role**：role 一律来自 overlay，与结构视图无关。
5. 视图 B 是全量中解释"小群体结构"的主视图；视图 A 只用于 target↔collaborator 关系。

pilot 实证：移除 target 后，Hoefler 从目标社区转入外部合作簇（C2），而 8 名有证据学生仍稳定
聚在同一个 lab-core 簇（C4，coverage 40%）——说明该簇是协作者之间的真实共同发表结构，而不是
导师吸附造成的假象。**pilot 中没有任何社区达到 50% coverage，故全部标签均为 SUBSET_ONLY。**

## 11. Portfolio-Wide Full Rollout（2026-09-13）

```text
RGI_V1_PORTFOLIO_WIDE_ROLLOUT = PASS_WITH_EXPLICIT_LIMITS
TOTAL_ADVISORS = 128   ACCOUNTED_ADVISORS = 128   accounting_identity = 128
RGI_FULL_PASS = 35     RGI_PARTIAL = 0     NOT_ANALYSABLE = 93
  IDENTITY_UNRESOLVED = 80 / CORPUS_UNAVAILABLE = 13 / FAIL_CLOSED = 0 / INSUFFICIENT_STRUCTURE = 0
TOTAL_PAPERS_ANALYZED = 2217   TOTAL_AUTHOR_NODES = 5221   MEDIAN_PROVIDER_ID_RATE = 0.9916
MEDIAN_RELATION_COVERAGE = 0.0164（P25 0.0057 / P75 0.0314）   MEDIAN_ABSTRACT_COVERAGE = 0.0
ADVISORS_WITH_FULL_EGO_STRUCTURE = 35   ADVISORS_WITH_COLLABORATOR_ONLY_STRUCTURE = 35
ADVISORS_WHERE_TARGET_REMOVAL_MATERIALLY_CHANGED_COMMUNITY_INTERPRETATION = 35
MEDIAN_COMMUNITY_UNSTABLE_RATE = 0.8095   HIGH_INSTABILITY_ADVISORS = 33
MATERIAL_RELATION_GAPS_FOUND = 411   TARGETED_PERSON_RELATION_CLOSURES_EXECUTED = 0
TRACEABILITY_FAILURES_TOTAL = 0
BATCH_RUN = YES（用户 2026-09-13 授权 FULL_ROLLOUT_AFTER_HARDENING）
```

报告全文：`06-Comparisons/跨校与综合/2026-09-13_RGI_V1_Portfolio_Full_Rollout.md`。

**"全量"= 128 位导师全部 accounting（0 silent skip），不等于 128 位都得到强结论。**
93 位以显式 fail-closed 状态记录；未知保持未知。

### 11.1 数据源实测结论（与预设不同，必须记录）

- **DBLP = `SOURCE_BLOCKED`**：全部端点返回 Anubis 挑战页；Anubis v1.27.0 对自动化浏览器
  直接 `拒绝访问：错误代码 4d1dbaddfcc0f385` 且不下发 cookie。绕过访问控制超出授权 → 记录阻断。
- **OpenAlex = `SOURCE_BLOCKED__BUDGET_EXHAUSTED`**：`HTTP 429` + `Insufficient budget ...
  Resets at midnight UTC` + `Retry-After: 54067`。不是限速，是每日预算仅数百次请求。
- **可用来源**：Crossref（锚点解析：标题/DOI → 有序作者 + ORCID + affiliation；
  **`query.author` 是相关性全文检索，不能枚举作者作品**）与 Semantic Scholar
  （`author/{id}/papers` → 有序作者 + 稳定 authorId + 摘要 + DBLP/DOI externalIds）。
- 本机代理出口 IP 共享且被限流（S2/arXiv/OpenAlex 均 429，直连成功）→ API 读取绕开代理。

### 11.2 全量强化的纪律落点

1. **身份锚在论文上**：DOI（22 位）/ 标题（15 位）优先，纯姓名 S2 回退仅 11 位且记 PROVISIONAL；
   语料句柄来自纯姓名匹配时显式记 `corpus_handle_basis = S2_NAME_ONLY`；已知学生永不入选。
2. **`< 50%` 不得使用 majority 措辞**：全量 35 位中**无任何 community 达到 50%**。
3. **不稳定性必须同屏**：median unstable rate = 0.8095，33/35 高不稳定 → 禁止跨导师比较
   community 数量、禁止"某 cluster 即其课题组"。
4. **语料偏薄是来源覆盖限制**：S2 作者合并不完整（示例导师 S2 11 篇 vs DBLP 89 篇），
   不得读作"课题组小"。
5. **abstract 层**：S2 摘要已存 runtime sidecar，但 Engine manifest 契约不含 abstract 且
   rollout 期间禁止改 Engine → `ABSTRACT_ENRICHMENT_DEFERRED`，title-only baseline 照常。
6. **material gap 队列已落盘但未执行**：411 个 gap 远超单轮取证预算；执行
   Targeted Person Relation Closure 需要新的单独授权。

### 11.3 全量暴露并修掉的真实缺陷（工具层）

`authorships: null` 崩溃；Evidence `subject` 为 Wikilink 导致 32 位导师锚点全丢；
引擎去重后 author-id sidecar 键集不一致（fail-closed 正确触发 → 改为按引擎实际键集剪枝）；
同一学生多行 `mentoring_ledger` 导致 overlay `duplicate canonical_person_id`。

## 12. Portfolio Semantic Repair → Resume → Refreeze（2026-09-13）

独立复核判定上一轮结果 `STRUCTURALLY_VALID_BUT_SEMANTICALLY_NEEDS_REPAIR`。本轮修复并收口：

```text
RGI_V1_PORTFOLIO_SEMANTIC_REPAIR = PASS
FIRST_AUTHOR_INDEX_FIX = PASS          （FIRST AUTHOR = POSITION 0，不兼容读 "1"）
PROVISIONAL_IDENTITY_PASS_FIX = PASS   （PASS REQUIRES CONFIRMED TARGET IDENTITY）
VISIBLE_128_ROW_ACCOUNTING = PASS      （Table A 53 + Table B 75 = 128）
ISSUE_9_BODY_SYNC = PASS

TOTAL_ADVISORS = 128   ACCOUNTED = 128   VISIBLE_ROWS = 128   accounting_consistent = true
RGI_FULL_PASS = 23   RGI_PARTIAL = 30   NOT_ANALYSABLE = 75
  IDENTITY_UNRESOLVED = 69 / CORPUS_UNAVAILABLE = 3 / INSUFFICIENT_STRUCTURE = 3 / FAIL_CLOSED = 0
PASS_WITH_PROVISIONAL_IDENTITY = 0     PASS_WITH_INCOHERENT_HANDLE = 0
CONFIRMED = 28   PROVISIONAL = 31   UNRESOLVED = 69
TOTAL_PAPERS_ANALYZED = 6088（Initial 2217）   TOTAL_AUTHOR_NODES = 15430（Initial 5221）
MEDIAN_PROVIDER_ID_RATE = 0.9712   MEDIAN_RELATION_COVERAGE = 0.0042
MATERIAL_RELATION_GAPS_AFTER_FIRST_AUTHOR_FIX = 13912
  RECENT_FIRST_AUTHOR = 1861 / STRUCTURAL = 13695 / BOTH = 1644
SOURCE_AUTHOR_ENTITY_INCONSISTENCY_ADVISORS = 2（均已 PARTIAL，OpenAlex author-entity 分裂）
```

### 12.1 本轮冻结的三条规则（跨任务有效）

```text
PASS REQUIRES CONFIRMED TARGET IDENTITY
FIRST AUTHOR = POSITION 0
EVERY ADVISOR MUST BE VISIBLE IN ACCOUNTING,
BUT NOT EVERY ADVISOR MUST HAVE A STRONG CONCLUSION
STRUCTURE MAY PRIORITISE RESEARCH.
STRUCTURE MAY NOT CREATE RELATION FACTS.
```

### 12.2 数据源状态（运行时探测，不推测）

来源状态按 `SOURCE_BLOCKED_ACCESS_CONTROL` / `SOURCE_BLOCKED_BUDGET` / `SOURCE_RATE_LIMITED` / `SOURCE_AVAILABLE` / `SOURCE_NOT_ATTEMPTED` 区分；不得把预算耗尽写成限速，也不得从单次预算响应推断每日总容量。以下是本次语义修复时的运行快照，新任务须重新探测，不能直接沿用。

```text
OPENALEX        = SOURCE_AVAILABLE（预算恢复；OPENALEX_TOTAL_DAILY_CAPACITY = NOT_INFERRED）
SEMANTIC_SCHOLAR = SOURCE_RATE_LIMITED
CROSSREF        = SOURCE_AVAILABLE
DBLP            = SOURCE_BLOCKED_ACCESS_CONTROL（Anubis 以 HTTP 200 返回挑战页）
```

DBLP 的分类修复本身是一个真实缺陷：挑战页 HTTP 200 → 原分类器误判为 AVAILABLE，
现按响应体判定 `SOURCE_BLOCKED_ACCESS_CONTROL`。

### 12.3 语料来源与口径

OpenAlex 恢复后作为**首选语料来源**（按 ORCID 精确锚定 / 标题锚定 / 姓名+机构过滤），
Semantic Scholar 与 Crossref 回退。OpenAlex author id 是 **source-local handle，不是
canonical identity**。报告中 `REPO_WRITE = NONE` 已被三分法取代：
`CANONICAL_REPO_WRITE` / `TRACKED_RUNTIME_ARTIFACT_WRITE` / `RAW_CACHE_WRITE`。


