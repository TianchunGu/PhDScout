# PhDScout Agent Contract

本文件规定仓库级约束、任务入口与交付门禁。更高层级系统/用户指令优先；用户当次要求优先于历史任务安排。
使用简体中文回答，代码、命令、专有名词和用户要求保留的原文除外。

## 1. 范围与准入

PhDScout 用于**博士招生单位及导师的循证调研、跨学科匹配评估与申请跟踪**。默认优先评估导师、研究内容、科研平台、培养质量与职业发展前景。调查必须关联学校、学院/培养单位、实际招生学科和学位类型、导师、研究方向，且 Evidence 可追溯。

- 正式候选单位必须有明确博士招生/培养资格和目标领域博士培养主体。
- **主体准入未知**：尚不能确认该单位具有相应博士培养资格，或其招生对象限制是否允许申请人进入时，保留线索、Evidence 与 Future Watch 语义，不建普通导师档案。
- **候选申请条件未知**：主体准入已确认后，导师博士招生/培养关系、目标周期英语/成果条件、个人列名或名额仍待核验，可在有可追溯依据的候选档案中明确保留未知；建档不等于确认可申请、当年招生或有名额。已证实不符合的条件不得写成未知或已满足。
- 不把已确认仅为硕导者、企业岗位或非博士招生主体混入普通候选库；背景材料放 Evidence。
- **跨学科范围**以当前 `01-Profile/博士申请画像.md` 为准：每校/学院/专业/学位类型的跨专业报名资格、培养与就业影响仍需逐项核实，未知不当作已满足。

## 2. 任务分流与读取

先识别用户请求的任务类型和影响对象，再加载 §5 对应入口。局部核验、只读咨询、材料准备与完整 Deep Dive 各按自身范围执行；不因“调查”一词自动启动全部工作流。

### 2.1 读取规则

1. 开始时检查 Git 状态与目标文件；保留已有未提交修改，不混入本任务提交。
2. 凡涉及申请者匹配、申请资格、候选准入、正式评分或联系材料，先读取 `01-Profile/博士申请画像.md` 的当前事实、约束与相关偏好；不得跳过画像直接评价“适不适合”，不得把 projected Profile 当 current Profile。
3. 读取目标学校、导师、研究方向、Evidence 及相关历史记录，先查重、再查证。历史快照不替代当前权威对象。**独立 verifier 例外**：先仅接收原始 `claim_question`、目标对象与适用性/时效性范围，独立检索并记录结果后才读 initial 及既有结论；不得用本条通用读取要求覆盖工作流 §K.2 的顺序。
4. 根据任务读取 `99-System/数据模型与字段规范.md` 的共通约束和涉及实体/contract 章节；使用或修改评分时，读取 `99-System/筛选与评分规则.md` 的完整评分规则。不得从记忆推断枚举、触发条件或评分锚点。
5. 读取对应 Skill、`99-System/Agent工作流.md` 的相关流程及被引用的依赖章节。Skill 的“必读/按序”清单表示必须满足资料依赖，允许读取相关章节，**不要求重复通读全部大文件**；指定的门禁、例外与前置顺序仍须满足。完整 Deep Dive 必须覆盖全部 required/activated axes 的规范。

### 2.2 写入顺序与范围

按 `99-System/Agent工作流.md` §A–C、对应任务章节执行：查重 → 官方取证 → Evidence → 必要的 School/研究方向/Advisor 综合 → 触发时的 Log/Decision/Contact → 变更日志 → 校验与 Git。
只更新本次事实或策略变化影响到的对象。

## 3. 证据与权威归属

### 3.1 规则及数据的唯一权威

| 对象 | 权威职责与读取入口 |
| --- | --- |
| `AGENTS.md` | 仓库级约束、任务路由、授权和交付门禁 |
| `99-System/数据模型与字段规范.md` | schema、枚举、实体归属、contract 与兼容规则的唯一规范；§0 规定 Source of Truth |
| `99-System/Agent工作流.md` | 跨文件触发与收口；Skills 只提供 HOW，冲突时 canonical 规范优先 |
| Profile | 申请者当前事实、能力、偏好及周期；不复制学校/导师动态事实 |
| School / Evidence | School 持有学校/学院层制度综合；Evidence 持有来源、事实、适用性、时效性、ledger 与冲突；不持有 Advisor 当前生命周期或排名 |
| Advisor | current score / status / priority / conclusion 的唯一权威；只存简洁综合，不复制完整 ledger 或执行史 |
| Decision / Contact | Decision 保存不可变的历史策略与状态变化；Contact 保存草稿/真实联系事件，不成为 Evidence 或第二套 Advisor lifecycle |
| Deep Dive Log / Comparison | Log 是 Completion/Verification/Adaptive audit 的权威；Comparison 是指定 baseline 的分析快照；两者 `canonical_state: false` 仅表示不是 Advisor current state 的权威 |

具体字段、冻结枚举、评分锚点只在既有 canonical 文档维护；Skill 不新增 schema、实体或枚举，架构见 `99-System/Agent-Skills-Architecture.md`。

### 3.2 取证纪律

- 来源优先级：招生网/研究生院/学院正式文件 → 导师校内主页/实验室官网 → 官方项目数据库、论文原文、出版社/可靠索引 → 官方新闻 → 第三方/社交平台。低等级来源不能单独支撑招生名额、毕业要求、导师风格、经费或录取难度等高影响判断。
- 凡影响博导/招生、研究、门槛、论文项目、培养毕业、经费平台、可行性、排除或升降级的判断，必须建立或引用 `05-Evidence/`。记录 URL、来源类型、抓取日期、最小事实摘要、可信度；不大段复制网页。
- **制度适用性必须确认**：目标专业、学院/培养单位、招生周期均匹配；不得跨专业、跨学院或跨周期外推。Current 与 Historical 分开，发布日期较新不等于 CURRENT。
- `published_at` 只写来源真实发布日期，没有就留空；抓取日期不冒充发布日期。导师页区分已确认事实、分析与匹配、风险与未知、当前结论。
- “未找到”不等于“没有”；未知分数留空，不按 3 分补齐；未发现负面不等于风险 CLEAR。不得编造来源、招生名额、联系方式、论文、项目、经费、毕业要求或回复。
- 新 Evidence 声明 `evidence_mode`：单来源事实用 SOURCE，多来源综合用 SYNTHESIS；Deep Dive 综合用 SYNTHESIS。命中 `99-System/Agent工作流.md` §B 与数据模型 §12/§18 的触发条件时，必须使用对应 typed ledger；不给所有 Evidence 机械加 ledger。
- 匿名/半匿名口碑按 `99-System/Anonymous-Reputation-Signals-V1.md` 进入 `10-Reputation-Signals/`；不得转洗为 Evidence 或直接改变分数、状态、优先级、blocker/veto。官方/可核验第一手事实另走 Evidence 流程。
- 目录/名单完整性按 `99-System/网页抓取与完整性验证.md` 核验；有界覆盖不等于不存在漏网导师，开放世界不造总分母或“全省覆盖率”。

### 3.3 原始材料与隐私

- 对高影响 claim 有价值的官方可下载材料，实际可行时按 `99-System/本地原始证据缓存规范.md` 原字节保存至 `raw/`；不覆盖旧版本，记录官方 URL、实际 SHA-256/size 和路径。
- `raw/` 与 `.local-private/` 均为 LOCAL ONLY / NON-CANONICAL / NON-GIT，严禁提交到版本库。

## 4. 生命周期、调查门禁与授权

### 4.1 状态、评分与兼容

- 状态/风险/评分字段使用数据模型 §3 与评分规则的冻结定义。`doctoral_supervisor` 必须是带引号字符串（如 `"yes"`），不得写成 YAML 布尔值。
- **任何 Advisor `status` 变化必须新增 `07-Decisions/`**，记录 `from_status`、`to_status`、理由、关键 Evidence。其他字段仅在实质改变申请策略时新增 Decision。
- `status` 是申请/联系生命周期；`investigation_status` 是调查完成度。风险 CLEAR 与 PRESENT 都需可追溯 Evidence。
- 分数用于排序，不是录取概率。新建/重评分且 `score_total` 非空时，记录 `score_profile_version`、`score_as_of` 和相应置信度；Profile 版本不一致须复核，不自动判旧分错误或批量重算。

### 4.2 Deep Dive 与独立核验

- 正式 Deep Dive 开始、任何本轮研究/语义写操作之前，执行 `git rev-parse HEAD`；完整 SHA 作为 Log `baseline_head`，遵循数据模型 §11.0。
- Completion 以最新 Deep Dive Log 的 contract 为准：全部 required 与已激活 conditional axes 达到合法终态，才可 COMPLETE。
- 完整 Deep Dive 同时遵守 `99-System/Deep Dive证据充分性标准.md`。
- 在数据模型 §17、工作流 §K 规定的适用任务内，HIGH-IMPACT CLAIM 必须独立二次核验：独立重新检索并记录结果后再与 initial 比较。禁止先读 initial 结论再找支持；禁止把“该事实是否未知”包装为可确认 claim。
- Adaptive 每轮只查一个可影响下一轮的问题；不新增 axes/字段、不保存 chain-of-thought，停止时记录 `stop_reason` 与 `remaining_gaps`。

### 4.3 Post-Deep-Dive Operating Gate（下一位导师与扩张边界）

每次 Deep Dive 完成后重新扫描 Advisor canonical YAML，按工作流 §I 执行 Post-Deep-Dive Operating Gate：

1. **P0_P1_INCOMPLETE**：存在 priority 为 P0/P1 且 `investigation_status != COMPLETE` 的导师时，默认继续高优先级 Deep Dive，可按信息收益选择下一位。
2. **APPLICATION_PREP_AND_2027_TRIGGER_WATCH**：否则默认进入当前周期申请准备与 trigger watch，`NEXT_DEEP_DIVE = NONE`；P2 incomplete 仅为 selective expansion pool，**禁止 P2 backlog drain**（不自动连续清空 P2）。
3. **SELECTIVE_P2_EXPANSION**：P2 仅在用户明确授权扩张，或出现与该导师相关的 material trigger 时启动。完成一个后必须 **return to Post-Deep-Dive Operating Gate**，不自动串行启动其他 P2。

### 4.4 联系与发送授权

- 起草不等于发送，发送不等于回复，回复不自动改变策略。准备草稿用 `phdscout-contact-preflight`；真实反馈用 `phdscout-contact-feedback`。
- **真实外部发送必须有用户单独明确授权**，涵盖邮件/微信/电话/浏览器等渠道。无发送授权只准备 `DRAFT`，不填实际发送日期/结果，不改为已联系、不建状态变化 Decision。
- 确认真实发送后才记录 `ACTUAL` 和 `已联系`；真实回复包含 material fact 才转 SOURCE Evidence（导师直接回复，A-）。不得猜邮箱或模拟回复。

## 5. 任务路由与专项规范

Repo-local Skills 位于 `.agents/skills/<name>/SKILL.md`，匹配任务时加载；只加载命中的流程及必要依赖。

| 任务意图 | 执行入口 |
| --- | --- |
| 区域覆盖、残差目标、扫描停止 | `.agents/skills/phdscout-coverage/SKILL.md` |
| 候选发现、区域扩展、轻量初筛 | `.agents/skills/phdscout-advisor-discovery/SKILL.md` |
| 招生 route、资格、列名、名额、门槛 | `.agents/skills/phdscout-admission-audit/SKILL.md` |
| applicant/institution/advisor/time 真实触发刷新 | `.agents/skills/phdscout-application-trigger/SKILL.md`；`99-System/Application-Decision-Layer.md` |
| 完整 Deep Dive、重做、实质重评、Tier 1 backfill | `.agents/skills/phdscout-deep-dive/SKILL.md` |
| Deep Dive 内 adaptive 下一问规划 | `.agents/skills/phdscout-adaptive-research/SKILL.md` |
| 论文 corpus、研究身份、代表作与类型 | `.agents/skills/phdscout-publication-corpus/SKILL.md` |
| 人级身份、同名、姓名变体、外部 profile 归属 | `.agents/skills/phdscout-identity-resolution/SKILL.md` |
| 同一人 current employment affiliation 冲突 | `99-System/Agent工作流.md` §L.5 |
| 培养关系、具名作者关系闭合、学生去向 | `.agents/skills/phdscout-mentoring-outcomes/SKILL.md` |
| 高影响 claim 独立核验与 reconciliation | `.agents/skills/phdscout-evidence-verification/SKILL.md` |
| 联系草稿 / 真实联系反馈 | `.agents/skills/phdscout-contact-preflight/SKILL.md` / `.agents/skills/phdscout-contact-feedback/SKILL.md` |
| 小红书导师口碑、联系前学生体验 | `.agents/skills/phdscout-xiaohongshu-reputation/SKILL.md`；`99-System/Xiaohongshu-Contact-Reputation-Workflow.md` |
| 课题组、共著网络、community、研究演化 | `99-System/Research-Group-Intelligence-V1.md` |

## 6. 验证与提交

提交前：

1. 审阅事实依据、适用性/时效性、未知与结论边界，检查 YAML、链接、枚举、评分绑定、contract 与必要 Decision。
2. 更新 `08-Logs/变更日志.md`（若启用）；审阅 diff 并精确 stage 本任务文件（禁止 `git add .` / `git add -A`）。
3. **精确 stage 后运行 staged deterministic validator**；ERROR 不得提交，WARNING 必须审阅。

从仓库根目录执行：

```bash
git diff --check
git diff --cached --check
tools/validate/.venv/bin/python tools/validate/validate.py --repo . --staged
```

全库机械复核：`tools/validate/.venv/bin/python tools/validate/validate.py --repo .`；归档核验：`tools/validate/local_archive_check.py`。
