---
type: system-spec
version: 1
updated: 2026-09-13
tags:
  - phdscout/system
  - phdscout/reputation-signals
---

# Anonymous Reputation Signals V1（ARS V1，匿名导师口碑信号 V1）

## 0. 目的与定位

ARS V1 允许 PhDScout 记录匿名 / 半匿名的导师评价信息（论坛、社交媒体、二手转述、转载存在性），
同时把它们与正式 Evidence、九维评分、排名、priority、status、hard blocker、veto risk 和
Decision 体系**彻底隔离**。

核心原则（冻结）：

```text
ANONYMOUS_INFORMATION = RECORDABLE
ANONYMOUS_INFORMATION = NOT FORMAL EVIDENCE

ARS_DIRECT_SCORE_IMPACT = NEVER
ARS_DIRECT_RANKING_IMPACT = NEVER
ARS_DIRECT_PRIORITY_IMPACT = NEVER
ARS_DIRECT_STATUS_IMPACT = NEVER
ARS_DIRECT_BLOCKER_IMPACT = NEVER
ARS_DIRECT_VETO_IMPACT = NEVER
```

匿名信息唯一允许的直接 downstream effect：

```text
VERIFICATION_QUESTION / REFERENCE_CHECK_QUESTION / SEARCH_LEAD
```

ARS 是 MLCI V1（[[06-Comparisons/跨校与综合/2026-09-13_Mentoring与LabCulture情报设计审计]]）架构的正式修正：
匿名/半匿名/二手信号不再是"lower-confidence Evidence tier"，而是 **PARALLEL NONCANONICAL
INTELLIGENCE**——独立存储、独立 schema、独立 validator 规则族，与 canonical-capable 路径
之间**没有直接 canonical edge**：

```text
Canonical-capable mentoring path
================================
Tier A Objective Authorship Mentoring Pattern（AMP）
Tier B Objective Mentoring Outcomes
Tier C Identified / Verifiable First-hand Experience
        ↓ 05-Evidence → existing canonical review gate

Parallel Reputation Intelligence path（ARS）
============================================
Anonymous / pseudonymous / second-hand signals
        ↓ 10-Reputation-Signals
        ↓ dedupe / independence clustering（人工）
        ↓ verification questions / search leads
        ↓ NO DIRECT CANONICAL EDGE
```

历史 MLCI / AMP Comparison 是 immutable snapshot，其 Tier-D 表述由本 spec supersede。

## 1. Ownership 与目录

- 唯一目录：`10-Reputation-Signals/`（新 NONCANONICAL artifact family）。
- Artifact type：`type: reputation-signal`；`canonical_state: false` 强制。
- **不是** Evidence subtype、Advisor subtype、Decision subtype 或 Contact subtype。
- 冻结：`05-Evidence != 10-Reputation-Signals`。`05-Evidence/` 承担 fact support、typed
  ledgers、score/risk evidence、Decision evidence 与 canonical synthesis inputs；ARS 承担
  unverified reputation intelligence、search lead 与 reference-check question source。
  二者不共享事实语义。
- `independence_cluster` 由人工明确记录（本轮无自动 NLP clustering）；`POST_COUNT !=
  INDEPENDENT_SOURCE_COUNT`。

## 2. Source Classes（冻结 enum）

ARS 只接受：

```text
ANONYMOUS_FIRST_HAND / PSEUDONYMOUS_FIRST_HAND / SECOND_HAND / AGGREGATED_OR_REPOST
```

不放 `IDENTIFIED_FIRST_HAND_PUBLIC / DIRECT_REFERENCE / OFFICIAL_OR_OBJECTIVE_CORROBORATION`：
这三类若符合正式 Evidence 要求，必须走 `05-Evidence` 既有工作流——这是物理边界，不是偏好。

## 3. Dimensions 与 Direction

复用 MLCI 行为 taxonomy（九维，见 MLCI Comparison）：

```text
SUPERVISION_FEEDBACK / AUTONOMY / WORKLOAD_BOUNDARIES / AUTHORSHIP_CREDIT /
PROJECT_BURDEN / GRADUATION_PRACTICE / RESPECT_CONFLICT / CAREER_SUPPORT / FINANCIAL_PRACTICE
```

- `dimensions` 必须是 list；一个 signal 可覆盖多个 dimension，但 **same source != multiple
  independent sources**。
- `direction`：`POSITIVE / NEGATIVE / MIXED / NEUTRAL`；正面与负面匿名信息使用完全相同的
  记录门槛，禁止只记录负面。
- 禁止 canonical/provisional 人格结论（"人品差/很好/变态/PUA/压榨/抢一作"）。人格化原话必须
  转换为 scoped neutral summary + dimension（例：`WORKLOAD_BOUNDARIES` + "匿名来源声称目标
  实验室存在固定周末到组要求"，source identity = unverified，canonical impact = NONE）。

## 4. Signal State（冻结 enum）

单个 reputation-signal artifact 只允许：

```text
LEAD_ONLY / SINGLE_SOURCE_SIGNAL / SERIOUS_ALLEGATION_HOLD
```

`CORROBORATED_PATTERN` / `MULTI_SOURCE_ANONYMOUS_PATTERN` 等多源状态属于未来的
**noncanonical synthesis/report**，永不写入单源 artifact。

## 5. Serious Allegation Protocol

涉及 harassment、discrimination、retaliation、academic misconduct、appropriation of student
work、illegal financial conduct、violence/threat 时：

- `signal_state = SERIOUS_ALLEGATION_HOLD`（含义 = UNVERIFIED SERIOUS SIGNAL，不是
  CONFIRMED SERIOUS MISCONDUCT）；
- `canonical_impact = NONE` 强制；
- 正文不得复制长篇煽动性原话，只保留"存在未核实的严重风险指控，需要独立强证据后方可用于
  正式判断"级别的中性记录；
- 该 protocol 同时保护学生隐私与目标导师不被未核实指控传播。

## 6. Frontmatter Schema（冻结最小集）

```yaml
type: reputation-signal
canonical_state: false
advisor: "[[学校-导师]]"
source_url: ""
platform: ""
published_at:
retrieved_at:
source_class:
dimensions: []
direction:
signal_state:
independence_cluster: ""
canonical_impact: NONE
tags: [phdscout/reputation-signal]
```

真实 artifact 的 `advisor`、`source_url`、`platform`、`retrieved_at`、
`source_class`、`dimensions`、`direction`、`signal_state`、
`independence_cluster` 与 `canonical_impact` 必须满足非空/解析/枚举约束；
模板允许这些业务占位字段留空。`retrieved_at` 与非空 `published_at` 使用 ISO
`YYYY-MM-DD` 字符串；`platform` 与 `independence_cluster` 必须是非空字符串。

禁止字段（validator RS014/RS015 ERROR）：`evidence_mode`、`reliability`、`source_refs`、
`status`、`priority`、全部 `score_*` 与 `score_total/confidence/profile_version/as_of`、
`hard_blocker_status`、`veto_risk_status`、`risk_evidence`、`decision_date`、`from_status`、
`to_status`、`reputation_score`、`culture_score`、`negative_count_score`、`risk_probability`、
`sentiment_score`、`score_delta`。

明确：**reliability A/B/C/D 是 Evidence 系统语义，不复制进 ARS**；不新增 Advisor/School
backlink 字段（关联经 `reputation-signal.advisor` 单向建立）；Advisor / School schema
UNCHANGED。

## 7. Canonical Impact

```text
canonical_impact: NONE   # 唯一合法值
```

不存在 LOW/MEDIUM/HIGH，不存在 score_delta / risk_weight / confidence_weight。

## 8. Firewalls（validator 机械执行）

| Firewall | 规则 | 语义 |
| --- | --- | --- |
| Score | RS014 / RS015 | ARS artifact 携带任何 score/risk/decision 字段 → ERROR |
| Advisor risk | LINK009（+既有 LINK004） | `Advisor.risk_evidence` / `Advisor.evidence_refs` 引用 `10-Reputation-Signals/` → ERROR；risk_evidence 的 PRESENT/CLEAR 质量门槛照旧（05-Evidence + evidence type + A/A-/B reliability） |
| Decision | LINK008 / DEC006 | `Decision.evidence` 必须解析到 `05-Evidence` 的 `type: evidence`；reputation-signal 引用 → ERROR |
| Evidence | 既有 LEDGER* / CMP009 / VER* / CT* 等 | 全部 structured refs 已用 `type_filter="evidence", allowed_dirs=["05-Evidence"]` → reputation-signal 天然不可作为 formal Evidence reference |
| Type | RS001–RS013 | schema / 目录 / canonical_state / advisor 解析 / enum contract |

现有 Validator 已天然拒绝的结构化引用（审计结论，无重复代码）：Evidence SYNTHESIS
source_refs 与 typed ledger source_refs（LEDGER004）、Comparison source_refs（CMP009）、
Deep Dive typed axes / verification source_refs、Contact result/basis evidence refs、
Identity ledger source_refs、screening/coverage/publication audit refs。正文 wiki link
（"另见 anonymous signal，作为 future verification question"）不扫描、不禁止——正文提及
不构成正式依据。

## 9. Evidence Laundering 禁止（最高优先级 invariant）

```text
FORBIDDEN:
Reputation Signal → copy into SYNTHESIS Evidence → become formal Evidence

ONLY legal path:
Reputation Signal → verification question → independent new investigation
→ NEW independent source → 05-Evidence → existing canonical review
```

新的 Evidence 必须由独立来源本身直接支持。**禁止**"因为三个匿名帖子都这样说，所以建立
B/C Evidence"。匿名信号不能靠重复或合成洗白成 Evidence
（`ANONYMOUS SIGNAL CANNOT BE LAUNDERED INTO EVIDENCE BY REPETITION OR SYNTHESIS`）。

## 10. Privacy / Reputational Safety

- 只保留最小必要信息；不保存可识别个人的无关资料、截图原件、聊天导出。
- 不因一次记录创建学生实体、Contact 记录或 Advisor 状态变化。
- 不建立 negative-signal ranking、blacklist、good/bad-review rate、reputation score。
- 未来任何 ARS report 均不得输出上述排名形态（§17 Ranking Firewall 的延伸）。

## 11. Validator 边界（RS* 规则族）

Validator **能检查**：ARS artifact schema、目录边界、`canonical_state == false`、
`canonical_impact == NONE`、advisor 解析、source/date/dimension/state enum、forbidden
fields、Advisor/Decision evidence-support 字段的 reputation-signal 引用禁止。

Validator **不能判断**：匿名 claim 是否为真、匿名作者身份是否可靠、independence cluster
的人工归类语义是否正确、signal 是否被后续人工误用。

## 12. Future Verification Handoff

```text
Anonymous Reputation Signal
        ↓ question / lead only
        ↓ independent investigation
        ↓ new formal Evidence if independently supported
        ↓ existing canonical review
```

verification / reference-check 问题生成与独立复核执行分别遵循 MLCI 的 Reference Check
Questionnaire 与 `phdscout-evidence-verification` 既有纪律；ARS 本身不执行调查、不联系学生、
不访问网络。
