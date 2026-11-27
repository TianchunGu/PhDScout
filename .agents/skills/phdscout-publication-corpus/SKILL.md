---
name: phdscout-publication-corpus
description: "Build a source-backed publication corpus for a PhDScout advisor, including best-effort author disambiguation, recent research, representative papers, material paper-type checks, and research-identity synthesis. Use for Deep Dive publication or research-identity work, HPC/GPU/systems relevance, and Publication Ledger evidence preparation."
---

# phdscout-publication-corpus — 论文语料与研究身份调查

## 用途

为单一目标导师建立足以回答当前研究问题的 publication corpus，并从事实形成 research identity synthesis。本 Skill 是 HOW-only execution view；Publication Ledger、conditional axes、Evidence、Formal Area 与评分语义仍由 `99-System/` 唯一规定。

## 何时激活

- Deep Dive 的 current research identity / publication axis 需要调查或重评。
- 需要代表性论文、近期研究、author disambiguation、HPC/GPU/systems relevance 或 material paper-type confirmation。
- 代表性论文会影响 research identity、research strength、Formal Area、fit 或 strategy，触发 canonical Publication Ledger。
- 姓名歧义上升到人级身份问题（identity trigger）→ handoff `phdscout-identity-resolution`（见 Identity Boundary）。

不要在轻量 discovery 阶段机械构造完整 corpus；候选进入 Deep Dive 后按问题所需范围执行。

## 必须先读

1. `99-System/数据模型与字段规范.md` §10、§11、§12.4（Evidence Mode、Completion Contract、Publication Ledger）；人级身份 handoff 时另读 §12.6 / §18。
2. `99-System/Agent工作流.md` §B/§C/§D。
3. `99-System/Deep Dive证据充分性标准.md` 的 current research identity、author disambiguation、publication type、bibliographic integrity、full-text trigger 与 score ceiling。
4. `99-System/筛选与评分规则.md` 的 research fit / strength 维度。
5. `99-System/网页抓取与完整性验证.md`（使用结构化 publication list 或完整性结论时）。
6. 目标 Advisor、School、Research Area、Deep Dive Log 与既有 Evidence。

不要从本 Skill 记忆 publication enum、axis state 或评分锚点；执行时读取 canonical 章节。

## Identity Boundary（V1.3 Phase 3 handoff）

Corpus 内常规 author attribution 消歧在本 Skill 完成（官方 publication list、coauthor + affiliation、主题连续性、source-local identifier 交叉）。当歧义上升到**人级身份问题**（identity trigger：姓名多个 romanized / 异体变体影响归因、无法排除同名人 conflation、需要 canonical"此人是谁 / 该外部 profile 是否同一人"记录）时，handoff 到 `.agents/skills/phdscout-identity-resolution/SKILL.md`；不在本 Skill 内建 ad-hoc 候选集 / 冲突状态 / identity schema。DBLP PID / ORCID / OpenAlex ID / Semantic Scholar ID 等 source-local identifier 仍只作为来源内 fact 与 corpus 交叉依据记录，不写成 Advisor canonical identity 字段；identity_ledger 与 Advisor identity current summary 四字段的 schema 与 Evidence-first 门禁按 canonical `99-System/数据模型与字段规范.md` §12.6 / §18 执行。

## Source Discovery

按研究问题选择最有效的来源组合，通常从以下顺序开始：

1. 官方教师 publication 页面或个人学术主页；
2. 官方实验室/团队页面；
3. DBLP、ORCID 等可靠学术索引；
4. publisher 页面、official proceedings；
5. paper PDF；
6. 论文明确链接的官方 project / repository / artifact。

不要求机械穷举所有来源。记录 assessment date、目标 recent window 与选择依据；通常观察近 3–5 年，但窗口应随任务、方向转移和发表节奏调整，不把固定年数升级为 canonical 规则。

## Corpus 与 Author Disambiguation

1. 从官方页面和可靠索引收集候选条目，保留正式题名、年份、venue 与 URL。
2. 使用姓名、当前/历史 affiliation、共同作者网络、主题连续性、官方 publication list、论文作者单位、主页交叉链接及可用 source-local identifier 做归属判断。
3. 高同名风险时增加独立 disambiguator；无法排除 conflation 的条目保持 UNKNOWN/排除出可归因 corpus，不因同名自动计入。
4. 对每篇候选判断：是否为目标作者、年份、venue、canonical publication type、主题、source；若用于研究身份，再判断是否 recent、representative、与当前研究直接相关。
5. 记录纳入项与排除的 false positives 及理由。Corpus 以 sufficiency 为目标，不为测试或数量指标机械收集 N 篇。

若使用结构化 publication list 或声称 corpus/list 完整，必须检查分页、tab、Load More、reported/raw/unique count 与稳定性，并满足 Web Audit 的相应完整性门禁；否则只报告实际获得范围。

## Paper Type 与 Full Text

- 当 venue/type 会改变 strength、research identity、Formal Area 或 strategy 时，使用 publisher、official proceedings 或 conference source 核验；DBLP 条目本身不能自动决定 paper type。
- presentation format 不等于 publication type。typed bibliography 使用来源正式题名，不使用自拟简称。
- 若 implementation-level claim 会影响身份、fit、platform 或 strategy，按充分性标准的 full-text trigger 阅读论文全文、official artifact/repository 或正式技术报告；拿不到时降到来源真实支持的 topic-level/unknown 结论。

## Research Identity Synthesis

将可归因事实按时间和研究线整理，输出：近期主导主题、次要主题、方向连续性/转向、systems/HPC/GPU relevance、代表性论文与剩余不确定性。

必须保持 `FACT → SYNTHESIS`：单篇论文、标题关键词、某次 GPU 实验或硬件使用，不能自动升级为导师的当前主要研究身份。涉及 official code、GPU implementation、hardware 或 system artifact 时，独立检查论文指向的 project、作者 repository、artifact、README 或源码，只陈述直接支持的归因范围。

## Evidence 与输出

- 为直接来源建立必要的 `SOURCE Evidence`；多来源研究身份整合写入 `SYNTHESIS Evidence`，并按 canonical `source_refs` 规则追溯。
- 代表性论文达到 canonical trigger 时写 Publication Ledger；不结构化全部论文，不创建 Publication Engine。
- 更新 Deep Dive 的 research-identity 及实际激活的 conditional axes，并向 Advisor 写入简洁 research synthesis；完整 corpus/ledger 不复制进 Advisor。
- 若研究身份会形成 high-impact claim，再 use/load `phdscout-evidence-verification` 做独立复核。

## Publication Research Engine 集成（V1.3 Phase 6）

当 structured publication source（如 DBLP author profile XML）规模足够、手工 normalization/dedupe 容易出错时，使用 **Publication Research Engine V1**（`tools/publication-research/`，canonical 见 `99-System/数据模型与字段规范.md` §21）：

```text
source snapshot（Web Access Resilience fetch/cache 的 local 文件）
→ deterministic engine（parse → normalize → dedupe → window filter → counts）
→ candidate corpus（runtime report；NON-CANONICAL）
→ Agent semantic attribution（ATTRIBUTED / EXCLUDED / AMBIGUOUS）
→ 若有 person-level identity ambiguity: phdscout-identity-resolution
→ Agent 选择 representative/material works
→ paper type / full-text checks as required
→ SOURCE Evidence → SYNTHESIS Evidence（publication_research audit + representative Publication Ledger）
```

```bash
cd tools/publication-research
uv run --frozen python -m phdscout_publication ingest-dblp --input <snapshot.xml> \
  --from-year <Y1> --to-year <Y2> --json-out /tmp/corpus.json
uv run --frozen python -m phdscout_publication compare-repo \
  --repo ../.. --advisor "<学校-导师>" --corpus-json /tmp/corpus.json   # READ ONLY
```

Engine 边界（保持）：
- Engine 只做 parsing/normalization/dedupe/window/counts/comparison；**不决定研究身份、不代表 paper 真伪、不选代表作、不写 canonical Evidence**。
- Engine runtime output 中的 ordered `authors`（AMP OPTION_B）= **source-declared display names 的 runtime metadata**：只表达"该来源记录的作者顺序"，不是 co-first / corresponding / 学生身份 / 署名公平性事实；identity / relation / role 归因一律由 Agent 基于 Evidence 语义层完成。
- `source_record_type`（DBLP article/inproceedings/...）≠ canonical `publication_type`——material paper type 仍需 publisher/proceedings 复核。
- Engine 输出「not represented」≠「must add to ledger」。
- Engine 的 dedupe 是 deterministic（DOI exact / title+year）；metadata conflict 不 silently merge；**不得**用 engine 结果自动做 author merge 或 research-identity 结论。
- Corpus sufficiency 不等于 collect N papers；DBLP ≠ all publications；title keyword ≠ current research identity。

## 完成前 QA

- assessment date、corpus window、来源范围、纳入/排除与 disambiguation 均有记录。
- material paper type 有正式来源；implementation claim 满足 full-text trigger 或已降级。
- 无同名误归因、关键词→方向、paper hardware→lab/platform leap。
- Publication Ledger、axis 与评分只使用当前 canonical 语义；无 enum/score-anchor/schema 第二副本。
- full + staged validator 0 errors；diff 只包含当前任务文件。

## 参考

- `99-System/数据模型与字段规范.md` §10/§11/§12.4
- `99-System/Agent工作流.md` §B/§C/§D
- `99-System/Deep Dive证据充分性标准.md`
- `99-System/筛选与评分规则.md`
- `99-System/网页抓取与完整性验证.md`
