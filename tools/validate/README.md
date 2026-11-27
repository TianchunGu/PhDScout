# PhDScout Deterministic Validator

PhDScout 知识库的 local-first、offline、read-only、deterministic 机械规则校验器。它覆盖 Governance V1.1 的基础实体规则，以及 V1.2 Phase 2B 的 typed Deep Dive Completion Contract、Comparison snapshot、Evidence mode 与 typed ledgers，V1.3 Phase 1 的 Independent Evidence Verification Contract，V1.3 Phase 2 Wave 1 的 repo-local Agent Skills 结构，V1.3 Phase 5 的 Coverage + Discovery V1 coverage audit contract（COV* 规则族 + read-only coverage report），V1.3 Phase 6 的 publication_research audit contract（PR* 规则族；Publication Research Engine 见 `tools/publication-research/`），V1.3 Phase 7 的 Contact / Feedback V1（CT* 规则族 + read-only contact report，canonical §22），DM-3 append-only screening ledger（SCR* + read-only screening report，canonical §23），以及 DM-4 deterministic screening batch planner/verify（runtime plan；canonical DM Track roadmap §15）。

DM Track（Discovery & Matching Optimization，canonical `99-System/Discovery-Matching-Optimization-Roadmap.md`）：`phdscout_validate/decision_support.py`（共享 deterministic helpers）+ `investigation_queue.py`（四段式 Investigation Queue）+ `match_quality_report.py`（Match Quality Report）提供 **derived decision support**——让既有决策状态可检查，不创建第二套 truth（无新 score、无 probability、无 ranking model；queue 不是 score、score 不是录取概率；blank 维度保持 UNKNOWN；legacy 不冒充 typed；no Verification ≠ verified；blank blocker ≠ CLEAR）。两者均 READ ONLY / OFFLINE / NO FILE WRITES。DM-1 hardened contract 还固定：P2 no-auto-promotion 始终为 `true`；Verification `claim_id` 只在单个 Log 内唯一，aggregate 保留每个 `(log_path, claim_id)` occurrence；ledger presence 按 dimension 独立识别 typed/legacy carrier；latest typed Log 使用 `assessed_at DESC, relpath ASC`；Selective P2 使用 confidence rank、score DESC、last_checked DESC、path ASC，blank score/date 后置。

## 边界

`02-Schools/`、`03-Advisors/`、`05-Evidence/`、`06-Comparisons/`、`07-Decisions/`、`08-Logs/` 和 `09-Contacts/` 递归扫描，也兼容根目录历史文件。全库和 staged 校验按 `type` 对 Comparison 执行同一 contract 检查，Contact report 只统计 `type: contact`；staged 校验读取 Git index，并对同一实体目录中唯一的同名移动比较原路径的语义字段。

Validator **能检查**：

- YAML frontmatter 语法与重复 key；
- 实体 type / 字段类型 / enum 合法性；
- 九维 score 范围与 `score_total` 公式（权重冻结、不重新归一化）；
- 结构化字段的 Obsidian 链接可解析性；
- Git staged 工作流（新评分必须带 Profile binding、status 变化必须带 Decision、新 regional shadow key 禁止、新 runtime/cache 文件禁止）；
- legacy 与新规则区分（legacy 缺失 V1.1 optional 字段 → WARNING；新违规 → ERROR）。
- `08-Logs/*_Deep_Dive.md` 的 `deep-dive-log` 必需轴、轴状态、follow-up 字段、终态 Evidence 最低结构和 COMPLETE 跨文件一致性；
- Independent Evidence Verification Contract（V1.3 Phase 1）：已声明 `verification_contract` 的 Log 校验 `version==1`、`scope`、每个 claim 的 required audit fields、四态 `status ∈ {CONFIRMED, CORRECTED, CONFLICT, UNRESOLVED}`、各 status 的结构要求（CONFIRMED/CORRECTED/CONFLICT 的 initial 与 independent 都必须有 **non-empty + resolvable source_refs**——VER025，value 非空 ≠ evidence 存在；CONFLICT 双方 competing evidence 齐备；UNRESOLVED 的 `independent.source_refs` 允许为空但必须有 search_scope/searched_at/rationale）与 source_refs 可解析性；无 contract 的 legacy Log 只 WARNING；**staged 新增** 08-Logs 下 `type: deep-dive-log` 文件（structure-first，不依赖 `_Deep_Dive.md` 文件名）必须声明 `verification_contract_version: 1`（ERROR）。Validator 不检查、也不伪装能证明 LLM 是否真的先独立检索（anti-confirmation-bias 属 Agent procedure / audit responsibility）。
- `comparison` 的 snapshot contract、任意实体 subjects、40 位 baseline SHA 与 non-canonical SOT；
- `evidence_mode: SOURCE / SYNTHESIS` 及 admission/project/mentoring/publication/platform 五类 typed ledger；
- target-cycle admission SOURCE 支撑、项目日期矛盾、培养归属形状、publication type、平台归因矛盾。
- V1.3 Phase 5 Coverage audit contract（COV*）：`coverage_audit_version == 1`、block mapping、universe_kind ∈ {DECLARED_SET, OPEN_WORLD}、universe_description / search_protocol / units / stop_reason / residuals 形状、unit_name 唯一、coverage_state ∈ 六态、school/advisor/evidence refs 解析、evidence-by-state（COVERED/PARTIAL/BLOCKED/STALE 必有 evidence_refs）、OUT_OF_SCOPE 必有 note、DECLARED_SET COMPLETE guard、forbidden persisted percentage keys。模板 blank skeleton 豁免；legacy regional-scan 无 coverage audit 全 PASS（NO MASS MIGRATION）。
- V1.3 Phase 6 publication_research audit contract（PR*）：仅 SYNTHESIS advisor Evidence；`publication_research_version == 1`、assessed_at ISO、window from<=to、source_refs nonempty 且解析 SOURCE（不指向 SYNTHESIS）、identity_evidence_refs 解析 Evidence、source_scope nonblank、counts int>=0、window<=source、attributed+excluded+ambiguous==window、engine_mode==DETERMINISTIC_LOCAL_V1。legacy Evidence 无 block 全 PASS（NO MASS MIGRATION）。
- DM-3 screening ledger（SCR*）：仅 `type: regional-scan` optional block；version/event shape、canonical
  OpenAlex Author ID、source hashes、dates/Profile binding、disposition/reason enum、Evidence/Advisor refs、
  forbidden score/status fields、repo-wide event identity、append-only supersession/cycle 与 one-active-event
  invariant；SCR015 检查 disposition 必需 reason class，SCR028 独立拒绝冲突 reason class。Legacy scans
  无 block PASS；validator 不判断 screening 事实是否成立。
- Anonymous Reputation Signals V1（ARS V1，`RS*` 规则族 + firewall，canonical
  `99-System/Anonymous-Reputation-Signals-V1.md`）：`10-Reputation-Signals/` 下
  `type: reputation-signal` artifacts 的最小 schema（RS001）、目录边界（RS002）、
  `canonical_state == false`（RS003）、advisor 单向解析 03-Advisors（RS004）、
  source_url/platform/retrieved_at/published_at contract（RS005–RS007、RS016）、
  source_class / dimensions / direction / signal_state 冻结 enum（RS008–RS011）、
  independence_cluster（RS012）、`canonical_impact` 强制 `NONE`（RS013）；禁止字段
  （RS014：evidence/reliability/decision 克隆字段与全部 `score_*`/risk 字段）与数字
  口碑分字段（RS015）。firewall：Advisor `risk_evidence`/`evidence_refs` 引用
  `10-Reputation-Signals/`（含 stem-only wikilink）→ ERROR（LINK009；risk_evidence
  原有 LINK004/ADV013 质量门槛不变）；Decision `evidence` 必须解析到 05-Evidence
  evidence（LINK008/DEC006）→ reputation signal → ERROR。

`EVID_V11_METADATA_MISSING` 对真正缺失的 V1.1 字段保留 WARNING；已显式声明的
`admission_cycle` 空值及 `applies_to_programs`、`applies_to_units`、`conflicts_with`、
`related_subjects` 的空值不视为缺失。`currentness` 和 `web_audit_status` 为空仍提示；
非空值的类型、枚举和结构化链接检查保持不变。该规则不判断具体来源是否适用、
是否应填写招生周期或是否存在未发现的冲突。

Validator **不能判断**：

- 网页 claim 是否真的成立；
- 导师是否适合申请者；
- 论文是否高质量；
- 某毕业要求是否异常；
- 例外通道是否可行；
- 某来源谁更可信；
- 某 non-status 变化是否"实质改变策略"。
- conditional axis 在语义上是否应激活；Validator 只校验已经出现的 conditional axis；
- LLM 是否真的"先独立检索再比较 initial"（Verification Contract 的 anti-confirmation-bias 属 Agent procedure / audit responsibility；Validator 只检查 audit 记录形状，不伪装证明独立执行）；
- mentoring ledger row 是否被外部统计错误折算为某个 aggregate（V1.2 不定义 aggregate schema）；
- 论文 venue 是否真的属于所填 publication type，或硬件到底归谁所有；
- Comparison 是否因 Advisor 后续更新而自动 stale（V1.2 明确不做自动 stale）；
- ARS（Anonymous Reputation Signals）：匿名 claim 是否为真、匿名作者身份是否可靠、
  `independence_cluster` 的人工归类语义是否正确、signal 是否被后续人工误用——Validator 只
  保证 shape 与 firewall，不判断匿名信息内容。

**Validator PASS 只表示知识库机械一致，不代表导师判断、Evidence 语义或申博决策一定正确。**

## 安装

独立 Python 3.13 环境（与 `tools/web-audit` 一致），不修改系统 Python，不依赖 `tools/web-audit/.venv`：

```bash
cd tools/validate
uv python install 3.13
uv sync --python 3.13
```

## 运行

全仓模式：

```bash
.venv/bin/python validate.py --repo ../..
```

staged（pre-commit）模式：

```bash
.venv/bin/python validate.py --repo ../.. --staged
```

JSON 输出（stable schema，适合机器消费）：

```bash
.venv/bin/python validate.py --repo ../.. --json
```

Coverage report（V1.3 Phase 5 read-only read-model）：

```bash
.venv/bin/python coverage_report.py --repo ../..
```

Contact report（V1.3 Phase 7 read-only read-model；deterministic `--as-of`，CI 必须显式传日期）：

```bash
.venv/bin/python contact_report.py --repo ../.. --as-of 2026-09-03
```

DM-3 Screening report（read-only；可选 DM-2 manifest 与 batch filter；manifest 模式必须显式 scope）：

```bash
.venv/bin/python screening_report.py --repo ../.. --as-of 2026-09-04
.venv/bin/python screening_report.py --repo ../.. --as-of 2026-09-04 \
  --lead-manifest /tmp/dm2-zju-leads-core-run1.json --scope-unit "浙江大学" --format json
```

DM-4 Screening batch plan / exact-set verify（read-only / offline；plan 默认 stdout，显式 output 必须
位于 repo 外；队列不是导师 ranking）：

```bash
.venv/bin/python screening_batch_plan.py plan --repo ../.. \
  --lead-manifest /tmp/dm2-zju-leads-core-run1.json \
  --policy /tmp/dm4-zju-policy.json --as-of 2026-09-04 \
  --batch-id zju-dm4-screening-priority-pilot-20260904 --format json
.venv/bin/python screening_batch_plan.py verify --repo ../.. --plan /tmp/dm4-zju-plan.json
```

Policy format 为 `phdscout-dm4-screening-policy-v1`；Profile mismatch、duplicate Author ID、invalid bucket
policy fail closed。Planner 复用 DM-3 provider+Author ID+scope active state，将 due recheck 独立列出且不占
新 batch slot。`verify` 对 selected/persisted exact sets、scope 与 batch ID 作机械比对，不判断 Evidence
真实性或导师质量。

DM-5 Capability Bridge report（只渲染 persisted bridge，不自动生成 mapping）：

```bash
.venv/bin/python capability_bridge_report.py --repo ../.. \
  --advisor "示范大学-林知行" --as-of 2026-09-04
.venv/bin/python capability_bridge_report.py --repo ../.. \
  --advisor "示范大学-林知行" --as-of 2026-09-04 --format json
.venv/bin/python capability_bridge_report.py --repo ../.. \
  --all --as-of 2026-09-04
```

报告为 READ ONLY / OFFLINE / DETERMINISTIC；无 bridge 时返回 `NO_CAPABILITY_BRIDGE`。它机械复算
CORE-only pivot class、显示 requirement/mapping/currentness/staleness 与 capability 使用范围，不生成
score、priority change、admission probability，不从 prose/keyword/embedding/LLM 自动匹配。

Investigation Queue（DM-1 read-only decision support；四段式 A mandatory backlog / B trigger watch / C selective P2 / D coverage residuals；`--as-of` 必填，CI 显式传日期）：

```bash
.venv/bin/python investigation_queue.py --repo ../.. --as-of 2026-09-03
.venv/bin/python investigation_queue.py --repo ../.. --as-of 2026-09-03 --format json
```

Match Quality Report（DM-1 read-only decision support；评价既有 match judgment 的质量/完整度/currentness，不是新 score）：

```bash
.venv/bin/python match_quality_report.py --repo ../.. --advisor "示范大学-林知行" --as-of 2026-09-03
.venv/bin/python match_quality_report.py --repo ../.. --all --as-of 2026-09-03
```

Deep Dive Health Report（只读 / 离线 / 确定性；只描述当前 Deep Dive artifact 与 contract 的机械状态）：

```bash
.venv/bin/python deep_dive_health_report.py --repo ../.. --as-of 2026-09-13
.venv/bin/python deep_dive_health_report.py --repo ../.. --as-of 2026-09-13 --format json
```

报告汇总 Advisor priority、`investigation_status`、typed/legacy/no-structured Deep Dive、
latest typed contract 的 active/terminal/nonterminal axes、Verification contract/claim
计数与可机械证明的 anomalies。latest typed Log 复用 `decision_support.py` 的
`assessed_at DESC`、同日 `relpath ASC` 选择规则；legacy artifact 不升级为 typed contract。
它不产生下一位导师、排序、Deep Value、re-deep recommendation、申请优先级、资格判断、
录取概率或 Deep Dive 分数。`--as-of` 只固定报告时点元数据，不读取系统时钟。
CI 门禁只检查上述 structural/algebraic invariants 与真实 mechanical anomaly，不永久锁定
2026-09-13 的 census 数字；该日期的数字仅作为 historical acceptance replay oracle。

DataviewJS Static QA（只做 JavaScript 语法门禁，不模拟 Obsidian）：

```bash
.venv/bin/python check_dataviewjs.py --repo ../..
.venv/bin/python check_dataviewjs.py --repo ../.. --format json
```

默认扫描 `00-Home/**/*.md` 中所有 `dataviewjs` fenced blocks，并将每个 block 写入系统
temporary directory 后执行 `node --check`；临时文件不会写入仓库。能检查 JavaScript
语法、未闭合括号、malformed function 与 invalid token；不能检查 Obsidian runtime、
Dataview API（如 `dv.pages`）行为、视觉渲染、CSS/layout、本地日期语义或数据正确性。
Node 不可用时返回 exit code 2（`NODE_RUNTIME_NOT_AVAILABLE`），不得静默 PASS；语法错误
返回 1，全部语法通过返回 0。因此该工具不声称 Dashboard 已完成 runtime 或 semantic
validation。

测试：

```bash
.venv/bin/pytest
```

## Local Raw Evidence Cache V1

普通 `validate.py`（full / staged / CI）只检查 Evidence 可选 `archived_file` / `archived_sha256` /
`archived_size_bytes` 的 metadata。它不读取 `raw/`，不要求本地文件存在，也不比较 hash/size。
缺失/空字段不报错、不触发 legacy migration；非空路径须为 `raw/` 下的 repo-relative POSIX 文件
路径，禁止 absolute/dot/traversal/空路径段、反斜杠、冒号和控制字符。SHA-256 须为完整 64 位小写
十六进制；size 须为非负整数（排除 bool/float/string）。有路径仍须保留来源 URL。
上述三个字段只属于 Evidence；root raw 文件被 Git 跟踪时 `REPO003` ERROR（full 与 staged）。

显式本地检查（在 `tools/validate` 运行）：

```bash
uv run --frozen python local_archive_check.py --repo ../..
uv run --frozen python local_archive_check.py --repo ../.. --json
```

此 CLI 复用 frontmatter parser、Finding 与输出格式，递归读取 `05-Evidence/` 的非空归档引用，
检查路径/存在性/regular file/实际 SHA-256/size；拒绝全部符号链接组件（包括 raw 根、内部链接、
外部链接及 dangling link）。按块计算 hash，不改 raw 或 Markdown，不下载、不修复。
只在缓存无并发修改时执行。缺 expected hash/size 时仍输出实际值，但不声称完成对应 expected-value
比对。`archives_read=0` 表示未读取任何归档，不表示历史来源已归档。

退出码 0 = 无错误；1 = 显式 local FAIL（含 missing、hash/size mismatch、非法 metadata）；
2 = 用法/仓库访问错误。raw 不存在且没有归档引用时 PASS；引用缺失文件时 local FAIL。
这个显式结果不改变 normal validator/CI 语义；CI 不运行真实 raw 检查，pytest 使用 `tmp_path` 合成
文件并覆盖 full/staged 与 raw 不存在、损坏、符号链接状态的解耦。
命名、SHA-256 命令、原字节/版本保留、隐私与未来使用示例见
`99-System/本地原始证据缓存规范.md`；不提供 downloader / archive-add helper。

## 本地门禁校验

本开源模板默认不启用远程 GitHub Actions CI。提交前请在本地运行 `--staged` Validator 与相关 `pytest` 回归测试，确保知识库结构与工具状态一致。
## Exit Code

```text
0 = validation completed, ERROR count = 0
1 = validation completed, ERROR count > 0
2 = operational / usage failure
```

WARNING 不导致非零退出码，但会显示并统计。

## 使用约定

对准备提交的改动：**先精确 stage，再运行 staged validator**。ERROR 阻止 commit；WARNING 必须人工/Agent 审阅但不自动阻止。

Validator 是补充，不是替代：Evidence 真实性、适用性、currentness 与导师匹配判断仍由 Agent/用户完成。

## Rule Families

| 前缀 | 范围 |
| --- | --- |
| YAML | frontmatter 语法、重复 key |
| TYP | 未知 / 禁止 type |
| ADV | Advisor 字段、enum、doctoral_supervisor 引号、risk evidence |
| SCORE | 单维范围、score_total 公式、confidence |
| EVID | Evidence 字段、enum、日期、URL、list 类型 |
| ARCH | 可选 archive metadata：Evidence owner、repo-relative raw path、SHA-256、size、来源 URL 保留（static only） |
| LARCH | 仅显式本地检查：symlink/逃逸、存在性/可读 regular file、hash/size mismatch |
| LINK | 结构化链接解析（dangling / ambiguous），见下节 severity 分层 |
| DEC | Decision 结构、filename topic |
| REG | Regional Scan enum、legacy shadow 聚合 warning（结构判定，非地区白名单） |
| TPL | Template 安全（无假默认、无 deferred schema） |
| REPO | 仓库卫生（tracked runtime/cache） |
| DATE | ISO 日期 |
| URL | URL 语法（offline，不请求） |
| PROF | Profile legacy warning |
| CAP | DM-5 Profile Capability Inventory：contract/version/date、唯一 slug、Evidence refs、非空能力边界、禁止 score/ranking 字段 |
| CBR | DM-5 Advisor Capability Bridge：inventory binding、Evidence-backed requirements、exact mapping coverage、transfer enum、capability refs、CORE-only pivot 复算、staleness |
| DD | Deep Dive contract、axis、terminal 与 COMPLETE 一致性 |
| VER | Independent Evidence Verification Contract（V1.3 Phase 1/1-Hardening）：`verification_contract` shape、claim fields、四态 status、Evidence-first source_refs 门禁（VER025）、legacy warning、staged new-log gate（structure-first） |
| SKILL | Repo-local Agent Skills（V1.3 Phase 2 Wave 1）结构校验：`.agents/skills/<name>/SKILL.md` 存在、frontmatter name 存在、name==目录名、description 非空、frontmatter 可解析；超长仅 WARNING |
| CMP | Comparison snapshot contract 与 legacy compatibility |
| LEDGER | Evidence mode / source_refs 通用约束 |
| ADM / PRJ / MENT / PUB / PLAT | 五类 typed ledger 的冻结 shape、enum 与机械矛盾 |
| CT | Contact / Feedback V1（V1.3 Phase 7）：`record_state` DRAFT/ACTUAL 分离、channel/direction enum、DRAFT invariants（blank contact_date/outcome/result、outgoing-only、basis Evidence 必填）、ACTUAL invariants（ISO contact_date、nonblank outcome）、follow_up >= contact_date、reply_to 同 advisor 不 self、forbidden second-lifecycle keys（status/priority/score_total/...）、Advisor current-status lifecycle 兼容（只读咨询，不改 Advisor） |
| SCR | DM-3 Screening Ledger：Regional Scan optional event contract、OpenAlex Author ID、Evidence/Profile/source-hash binding、disposition/reason、append-only supersession/cycle、one active event；report exact provider-ID compare |
| SOT | non-canonical artifact 禁止复制 Advisor current-state YAML |

## LINK severity 分层（重要，勿回归）

`99-System/数据模型与字段规范.md` §5 对 YAML 实体关联字段写的是"**优先**保存为 Obsidian 链接"，不是"必须"。Validator **不得**把"优先"擅自升级为"必须"。因此 LINK 家族按字段的关系强度分成两层。

### 软主体关系：`Evidence.subject`（`LINK005`，WARNING）

| 情形 | 结果 | Rule |
| --- | --- | --- |
| Obsidian 链接，唯一解析到正式实体 | 链接检查 PASS；继续校验 `subject_type` 一致性 | — |
| Obsidian 链接，解析不到正式实体 | **WARNING** `unresolved-link` | `LINK005` |
| 普通字符串（无论背后实体是否存在） | **WARNING** `plain-string-preferred-link` / `plain-string-unresolved` | `LINK005` |
| 已解析实体，但 `subject_type` ≠ 该实体 `type` | **ERROR** | `EVID010` |

`LINK005` 的 severity 恒为 WARNING，`details.subject_link_case` 区分具体情形。

设计理由：Evidence 允许合法地指向**尚未建档的主体**——例如硕士生导师、Future Watch 对象、仅作背景参考的人物。按 `AGENTS.md`，这类主体只能作为 Evidence 背景存在，**不得**为其创建正式 Advisor 档案。

> **禁止为了消除 `LINK005` warning 而创建本不该存在的实体，或改写 Evidence 数据。**
> 冻结的 enum / type mismatch（如 `regional_scan` vs `regional-scan`）仍然必须硬失败。

### 强结构化关系：仍然严格 ERROR

以下字段声明的是显式结构化实体关系，dangling / 类型不符一律 **ERROR**，不随 `Evidence.subject` 放宽：

| 字段 | Rule |
| --- | --- |
| `Advisor.school`（须 `type: school`） | `LINK001` |
| `Advisor.research_areas[]`（每项须 `type: research-area`） | `LINK002` |
| `Advisor.risk_evidence[]` | `LINK004` |
| `Evidence.related_subjects[]` / `Evidence.conflicts_with[]` | `LINK006` |
| `Decision.advisor` | `LINK007` |
| `Contact.advisor` | `CT016`（Phase 7 Contact V1；同时校验 advisor current-status 生命周期兼容性 `CT023`） |

回归测试锚点：`tests/test_rules_entities.py::test_subject_unresolved_link_is_warning_only`、`::test_subject_plain_string_is_warning_only`、`::test_resolved_subject_type_mismatch_is_error`、`::test_evidence_conflicts_with_dangling_stays_error`。把 `Evidence.subject` 改回"必须解析"会立即打破这些测试。

## Staged 特殊规则

- 新增 Advisor 或已存在 Advisor 的 staged diff 改变任一 score 字段 / score_total → 必须同时有 `score_profile_version` / `score_as_of` / `score_confidence`（legacy 未触碰的旧评分只 WARNING）。
- 已存在 Advisor 的 staged YAML `status` 改变 → staged files 中必须存在匹配 Decision（advisor 指向、from/to 匹配、文件名主题 = to_status）。
- 新增 Regional Scan 含任何 Regional shadow status key → ERROR；既有 Regional Scan 仅 staged **新增** shadow key → ERROR（历史 shadow key 保持 WARNING）。
- 新 staged runtime/cache 文件（`.DS_Store`、`.venv*`、`__pycache__` 等）→ ERROR。
- 新 Evidence 缺 `evidence_mode` → ERROR；existing legacy Evidence 仅因普通修改不会被强制迁移；
- 新 Comparison 缺 `type: comparison` → ERROR；legacy Comparison 在 full mode 仅 WARNING；
- 新 staged `08-Logs/*.md` 中 `type: deep-dive-log` 的**新增**文件（`--diff-filter=A`，structure-first——不依赖 `_Deep_Dive.md` 文件名）必须声明 `verification_contract_version: 1`（V1.3 Phase 1，`VER_STAGED_NEW_LOG_NO_CONTRACT`）；非 deep-dive-log 的普通日志（如 变更日志.md）不受影响；`*_Deep_Dive.md` 文件名但缺 `type: deep-dive-log` → `DD_STAGED_TYPE` ERROR；修改既有 legacy Log 不强制补 contract（保持 legacy WARNING 兼容）；
- staged `.agents/skills/` 文件按 **Git index next-commit tree** 校验（V1.3 Phase 2 Wave 1 Hardening）：staged SKILL.md 用 index blob 校验（unstaged 工作树改动不影响）；受影响 skill 目录的存活与 SKILL.md 存在性由 `git ls-files` 判定——新目录只 stage notes.md 无 SKILL.md、或删除 SKILL.md 但目录其他内容仍在 index → `SKILL001` ERROR；整目录删除 → 合法；
- typed Deep Dive Log 的 `SUPPORTED / SCOPED_NEGATIVE / UNRESOLVED_AFTER_SEARCH / BLOCKED_WITH_FALLBACK` axis 必须有非空 Evidence；`NOT_APPLICABLE` 可无 Evidence 但必须有非空 note；
- 新建 Advisor 或从非 COMPLETE 转为 COMPLETE 时，Git index next-commit snapshot 中必须存在对应 terminal typed Deep Dive Log；未 stage/untracked Log 不能补救；
- 已存在 typed contract 时，COMPLETE Advisor 的 latest contract 非终态 → ERROR。
- DM-5 bridge 的 `capability_inventory_version` 与 current Profile inventory 不一致：full mode 为
  `CBR005` WARNING；staged 修改该 Advisor 时为 ERROR。Legacy Profile/Advisor 没有 DM-5 block 合法。

## V1.2 latest contract 与兼容策略

同一 Advisor 的 typed Deep Dive Log 按 `assessed_at DESC` 选择 latest；同日多份时产生 `DD_AMBIGUOUS_LATEST_CONTRACT` WARNING，并以文件名作稳定 tie-break。Phase 2B 前的 untyped Deep Dive Logs 保持合法。已有 `investigation_status: COMPLETE` 但尚无 typed contract 的 Advisor 在 full mode 产生聚合迁移提示 WARNING，不阻断提交。

Deep Dive Log 是 Completion Contract 的 canonical source；其 `canonical_state: false` 表示它不是 Advisor current-state 的 canonical source。Deep Dive Log 与 Comparison 均不得在 YAML 中复制 Advisor 的 current status、priority、score、blocker 或 next action；正文中的历史 snapshot 数字不会被扫描。

Evidence 缺 `evidence_mode` 的历史文件在 full mode 为 WARNING。SOURCE row 的 `source_refs` 可为空；SYNTHESIS row 必须直接引用至少一份 Evidence，且明确标为 SYNTHESIS 的 Evidence 不能再作为 direct source。引用 mode 缺失的 legacy Evidence 仅 WARNING。

staged 模式下**被校验的文档**取 Git index 中的 staged blob（pre-commit 语义）；**链接解析索引与 Profile 基线**取**完整 Git index snapshot**（`git ls-files -z` + `git show :path`），即真正下一次 commit 的 tree 状态——而不是"整个工作树 + staged 覆盖"。因此：

- unstaged / untracked 工作树文件**不存在于 index**，不能"救活"一个 staged Advisor 的 dangling school/research-area 链接（例如 untracked School 不进入 commit，staged Advisor 指向它必须 ERROR）；
- unstaged 工作树修改**不会污染**依赖解析（例如工作树把 School 的 `type` 改成 `evidence` 但未 stage，index 仍按 `type: school` 解析）；
- staged 新增文件**存在于 index**，可正常参与解析（staged School + staged Advisor 一起提交 → PASS）；
- Profile 版本也来自 index snapshot：unstaged 的 working-tree Profile 变更不影响 staged 的 `score_profile_version` 比较，staged 的 Profile 变更会被采用。

单独提交一个 Advisor（不同时 stage 其 School / Research Area，但两者已在 HEAD/index 中）是正常实践，此时 `LINK001` / `LINK002` 不应误报；真正 dangling 的链接仍然 ERROR（见 `tests/test_git_checks.py::test_staged_dangling_link_still_error` 与 `tests/test_hardening_v11.py::test_a2_unstaged_untracked_school_must_not_rescue_staged_advisor`）。

## Regional shadow 检测（结构判定，future-proof）

V1.1 Governance 禁止"省份/区域专属 YAML 状态字段"（如 `ANHUI_CORE_SCAN_STATUS`）。Validator 的检测基于**字段结构**，不是已知地区前缀白名单：

```text
is_regional_shadow_status_key(key) := uppercase snake-case 且以 STATUS 结尾
```

因此扫描任何新地区（`HUNAN_*`、`ZHEJIANG_*`、`TOTALLY_NEW_REGION_*`）都无需更新 Validator；无害的 uppercase 非状态 key（如 `API_URL`）不会误报。legacy 既有 shadow key 在 full 模式保持 `REG004` WARNING；新 scan 或 staged diff 新增 shadow key 为 `REG_STAGED_NEW_SHADOW` ERROR；模板含 shadow key 为 `TPL006` ERROR。

## Score 鲁棒性

单维 score 必须是 int 1–5（或留空）。非法值（字符串 `"4"`、float `4.0`、boolean `true` 等）产生 `SCORE001` ERROR 且**不会被 coercion 参与算术**：`compute_score_total()` 遇到任一非法非空维度直接返回不可靠（None），因此不会基于坏输入产生误导性的 `SCORE003` mismatch cascade，Validator 也不会 crash——CLI 正常完成并以 exit code `1` 结束（而非操作失败 `2`）。合法 score 的公式（`score / 5 × weight`，未知不贡献、不 renormalize）保持不变。

## 只读保证

Validator 只读取仓库文件与 Git index/HEAD，不修改任何 Markdown、不联网、不调用 Web Audit / Playwright / Crawl4AI。运行前后 `git status` 应完全一致。
