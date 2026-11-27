---
name: phdscout-admission-audit
description: "Audit doctoral admission facts for PhDScout across China-mainland doctoral disciplines: target-cycle routes, cross-disciplinary applicant eligibility, advisor doctoral eligibility, personal listing/quota, and college English/achievement requirements. Use when verifying whether/how a target advisor admits PhDs in a given cycle. Hand off to phdscout-deep-dive for full dives."
---

# phdscout-admission-audit — 博士招生制度与适用性核验

## 用途

核验博士 route、目标周期招生、博导资格、个人列名、个人名额、学院门槛、英语/成果要求与制度 applicability。本 Skill 是 **execution view**；Admission Ledger schema、Evidence applicability/currentness 规则、`admission_applicability` axis 均以 `99-System/数据模型与字段规范.md` 为唯一 canonical 来源，**不得在本文复制其 enum**。

## 何时激活

- 用户要求核验"某导师某年是否招生/有没有名额/够不够条件"。
- Deep Dive 中 `admission_applicability` axis 的调查子任务（被 phdscout-deep-dive use/load）。
- 制度类 Evidence 的 applicability/currentness 判断。

不要用于：候选发现（→ phdscout-advisor-discovery）、完整 Deep Dive 其余轴（→ phdscout-deep-dive）、high-impact claim 复核（→ phdscout-evidence-verification）。

## 必须先读

- `99-System/数据模型与字段规范.md`（Admission Ledger 契约 §12.1、Evidence 字段 §6、Evidence Mode §10、applicability/currentness）
- `99-System/Agent工作流.md`（招生事实层搜索顺序、Evidence 触发规则）
- `99-System/Deep Dive证据充分性标准.md`（admission 轴充分性与 score anchor）
- 目标学校/学院既有档案与 Evidence

## 核心纪律（每次核验必查）

```text
target cycle > reference cycle       （target 未发布 ≠ 没有；reference 仅作参考并记录适用周期）
doctoral supervisor != personal quota（博导资格 ≠ 当年个人名额）
historical listing != current listing
program A rule != program B rule
college A rule != college B rule
degree type 必须使用 canonical Admission Ledger 中冻结的 degree_type enum；
本 Skill 不复制成员列表。
```

- **SOURCE 只能记录自己的 `admission_cycle` / `applies_to_programs` / `applies_to_units`**：只写来源明确支持的适用范围；不得因另一份来源支持某 program 就把该适用性复制到本 SOURCE（cross-source 污染）。
- 使用制度类 Evidence 前确认三件事：source currentness（发布较新 ≠ 自动 CURRENT）、admission cycle、applicability（program/unit/cycle）。
- `published_at` 只填真实发布日期；没有就留空；禁止用 retrieved_at 冒充。

## 执行步骤

1. 确认 target cycle 与 reference cycle（用户真实目标 ≠ 制度来源适用周期，两者分开记录）。
2. 逐 route 核验：unit / program / degree_type / route_status / personal_listing_status / personal_quota_status，写入 Admission Ledger 同一 `routes[]`（多条 route 不复制整个 ledger）。**route / listing / quota 各状态字段必须使用 `99-System/数据模型与字段规范.md` §12.1 冻结的对应 enum 语义，不得在本 Skill 复制成员列表或状态语义。**
3. 对照 current Profile 逐项核对前置学历/专业、跨专业报考及英语/成果门槛，按"是否明确适用目标年度、学院、专业与学位类型"记录；弹性条款（如"其他成果经学院认定"）标注尺度未知。
4. 未发布、未验证、未知等情况必须严格按 §12.1 冻结的对应状态语义归类（例如未发布 ≠ 未验证 ≠ 未知），不臆断。

## 官方目录 PDF 几何重建（反向 route/direction 核验）

需要以官方招生专业目录 PDF 为 ground truth 反向核验 person→(unit, program, direction) 时（Universe 完整性修复、队列对账）：

1. **解析方法**：PyMuPDF `get_text('dict')` 的 **block 级**重建 —— 每个 block 即一个表格**单元格**；单元格内标签行 `x0<215` 且以 2 位方向码开头、姓名行 `x0≥215`；**独立姓名块按中心 y 与标签单元格区间重叠配对**（重叠最大者；中心落在区间内直接绑定）。
2. **禁止的捷径**：表格横线分段（覆盖不足）、单一 y-center DP 绑定（跨块场景**相邻方向 off-by-one**）、程序头识别要求文本完全落在 `x<190`（长程序名如 `081404 供热、供燃气、通风及空调工程` 被截断 → 名字误挂前一 program）。
3. **采用前必做三项校验**：
   - 抽样 program 的列名人数与既有母集 Evidence 的"导师数"逐条相等；
   - 用**两条独立配对规则**互校，零分歧才采用；
   - 争议例逐例 block dump **人工目视**（例：`001/082301` 方向02 名单直接读表即判定 off-by-one 归属）。
4. **记录降级纪律**：既有 derived 视图（signal/preview 列）发现缺陷时，**新增审计 Evidence 承载完整 occurrence** + 在原文件加注指针，不静默改写他人 bucket 判断、不重写整表。
5. **常见元数据缺陷**：`applies_to_programs` 留成未填充占位 `"{PROG}"`；`archived_file` 文件名与 `raw/` 实际文件不一致（注意"研究生招生专业目录"≠"博士招生专业目录"）——核验时用 `shasum -a 256` 与 `SHA256SUMS.txt` 实算比对，不凭记忆。
6. **仓库 validator 约束**：Comparison 的 `source_refs` 只能指向 `05-Evidence/` 下的 `type: evidence` 文档（CMP009）；本地归档字段存在时原始 `url` 不得留空（ARCH005）。

## 边界（不做）

- 不做个人 quota 猜测、不做跨周期/跨学院外推、不因"没搜到负面"写 CLEAR。
- 不自动联系。

## Handoff

- 招生核验是完整 Deep Dive 的一部分时：由 **phdscout-deep-dive** 编排调用本 Skill。
- 独立招生专项核验完成 → 按 canonical 流程更新 Evidence/Advisor/Decision（如触发状态变化）。

## 提交前 QA

- Admission Ledger 结构/枚举合法（引用 canonical §12.1）；route/listing/quota 各状态所需 Evidence 以 canonical §12.1、Deep Dive 证据充分性标准与 deterministic Validator 为准，本 Skill 不维护状态特定 Evidence 要求的第二副本。
- 日期 ISO；Evidence `evidence_mode` 已声明；"未发布"未写成"不招生"。
- 精确 stage + staged validator；只提交本任务文件。

## 参考

- Admission Ledger / enums：`99-System/数据模型与字段规范.md` §12.1
- Evidence applicability/currentness：同上 §6
- Canonical workflow：`99-System/Agent工作流.md` §B
