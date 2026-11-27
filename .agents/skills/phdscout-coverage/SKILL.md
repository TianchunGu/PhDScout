---
name: phdscout-coverage
description: 'Regional coverage audit, residual discovery targeting, and bounded/open-world coverage accounting for the PhDScout vault. Use when asking WHERE to search next, WHAT scope is covered, WHAT remains, or when a scan should stop. Coverage decides where to search; hand off unit-level candidate discovery to phdscout-advisor-discovery.'
---

# phdscout-coverage — Coverage + Discovery V1（区域覆盖审计与 residual 定位）

## 用途

Phase 5（Coverage + Discovery V1）的执行层 helper。回答：

```text
WHERE should we search next?
WHAT scope is covered?
WHAT remains?
WHEN should the scan stop?
```

不回答"这个导师怎么样"（→ phdscout-deep-dive），也不回答"在这个 unit 里怎么找候选"（→ phdscout-advisor-discovery）。本 Skill 是 **HOW-only execution view**；coverage audit contract、enum、validator 语义一律以 `99-System/数据模型与字段规范.md` §20 为唯一 canonical 来源，**不得在本文复制其 enum 成员表**。

## 何时激活

- 用户要求"看看我们覆盖了哪些范围""哪里还没查""下一轮 discovery 该投哪里"。
- 对某个 regional-scan 建立 / 更新 coverage audit（`coverage_audit_version: 1` + `coverage_audit`）。
- 判断某次 discovery 何时停止（coverage stop discipline）。
- 由 `phdscout-deep-dive` / `phdscout-advisor-discovery` 之外的上层任务调用时，作为 coverage planner。

不要用于：候选导师的 HOW-to-discover（→ phdscout-advisor-discovery）、招生制度核验（→ phdscout-admission-audit）、完整 Deep Dive（→ phdscout-deep-dive）。不要把 advisor-discovery 的正文复制进本 Skill。

## 必须先读（按依赖顺序，读取相关章节）

按 `AGENTS.md` §2.1 与 `99-System/Agent-Skills-Architecture.md` §5 读取；资料依赖和完整性门禁不省略，无需重复通读所引用文件的全部历史。

1. `AGENTS.md`
2. `01-Profile/博士申请画像.md`（coverage priority 的 user-geography / pool weakness 基线）
3. `99-System/数据模型与字段规范.md` §5.1（regional-scan）+ §20（Coverage + Discovery V1，唯一 canonical）
4. `99-System/Agent工作流.md`（Phase 5 Coverage section）
5. `99-System/Governance-V1.3-Roadmap.md`（Phase 5 scope freeze / NON-GOALS）
6. target regional-scan 既有档案 + 相关 School / Advisor / Evidence

需要实际候选发现时：**use/load phdscout-advisor-discovery**（把已锁定的 region/school/unit/discovery scope 交给它）。

## 执行步骤（coverage wave workflow）

```text
read Profile / priorities / existing regional scans
        ↓
identify coverage gap
        ↓
choose exactly one target regional scan/scope（LOCK COVERAGE TARGET）
        ↓
classify universe: DECLARED_SET / OPEN_WORLD
        ↓
establish/update coverage audit（coverage_audit_version: 1 + coverage_audit）
        ↓
select highest-value residual unit（exactly one discovery wave）
        ↓
handoff phdscout-advisor-discovery（locked unit + scope + research focus）
        ↓
perform lightweight candidate discovery
        ↓
write SOURCE Evidence
        ↓
create/update lightweight Advisor artifacts as justified
        ↓
update unit coverage state / advisor_refs / evidence_refs / note
        ↓
recompute residuals + stop_reason + discovery_status
        ↓
stop current coverage wave
```

## 核心纪律

- **DECLARED_SET**：所有 declared units 必须列出，不得只列已查的 unit 来缩小 denominator；分母与收口条件按 canonical §20.3 / §20.6 执行。
- **OPEN_WORLD**：禁止计算"全省覆盖率"，不生成 100% / exhaustive / all-found 表述；停止与完成语义按 canonical §20.6–20.7 执行。
- **COVERED != 保证无漏网导师**：逐行状态与完成判定必须使用 canonical §20.4 / §20.6，不以覆盖结论推断不存在漏网导师。
- **Evidence-first**：逐行核对实际访问的 roster / directory / 访问限制来源，并按 canonical §20.5 检查每个状态的 `evidence_refs` 与 note 要求；本 Skill 不维护状态与证据要求的第二份矩阵。
- **不 persisted percentage**：禁止写 `coverage_percent / coverage_ratio / coverage_probability / completeness_probability` 到 YAML；derived fraction 只存在于 read-only report（标签 DECLARED_SCOPE_COVERAGE）。
- **不自动 Deep Dive**：Phase 5 discovery = LIGHTWEIGHT ONLY；禁止 discover → immediately Deep Dive；pilot 后不自动清空候选 backlog。
- **P2 rule 不变**：coverage 的目标是 reduce discovery blind spots，不是 manufacture more work；不自动 promote P2。
- **每 coverage wave 只选一个 residual unit**：一个 wave 完成（无论 COVERED/BLOCKED/PARTIAL/NO_CANDIDATE）后停止，其余保留在 residuals。
- **NO_CANDIDATE_FOUND_UNDER_PROTOCOL ≠ NO_RELEVANT_ADVISOR_EXISTS**。

## Coverage priority（定性，不建 numeric score）

```text
user geography preference
current candidate-pool weakness
P0/P1 concentration
research-area gaps
unscanned doctoral units
source freshness
discovery cost
known future trigger
```

禁止建立 numeric information-gain score 与"学校价值分"。

## 边界（不做）

- 不自动联系；不自动 Deep Dive；不选择第二个 regional-scan（每 wave 一个 target）；不自动改 status/priority。
- 不为 coverage 数量强行 formalize Advisor（弱线索留在 regional-scan body / Evidence）。
- 不做 web 完整性声明以外的全网完整性声明；BLOCKED 不做 aggressive retry（遵守 Web Access Resilience V1）。
- 不创建 province-specific coverage shadow YAML field。

## 提交前 QA

- `coverage_audit_version == 1`；`assessed_at` 非空 ISO（coverage audit snapshot 最近一次正式整体评估日期；非 scan_date / retrieved_at，语义见 canonical §20.2a）；universe_kind / coverage_state 合法（引用 canonical §20）；universe_description / search_protocol / stop_reason 语义符合 §20。
- 新 Evidence 有 `evidence_mode`；unit coverage state 与 evidence_refs 匹配（research states 必须有证据）。
- 精确 stage + staged validator（COV* 规则族激活）；只提交本任务文件。

## 参考

- Canonical contract / enums：`99-System/数据模型与字段规范.md` §20
- Regional-scan：同上 §5.1
- Discovery HOW：`.agents/skills/phdscout-advisor-discovery/SKILL.md`（handoff）
- Roadmap / NON-GOALS：`99-System/Governance-V1.3-Roadmap.md` §3.4
