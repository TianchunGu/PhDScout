# PhDScout DM-2 OpenAlex Lead Provider V1

本工具以显式、有限的 OpenAlex Works 查询扩大候选发现 recall。输出是
**NON-CANONICAL runtime lead**，不是 Advisor、教授/博导证明、当前任职证明、推荐或排名。

## 三层 runtime contract

1. `phdscout-openalex-query-v1`：显式 Institution IDs、年份、query IDs/strings、分页上限。
2. `phdscout-openalex-snapshot-v1`：网络 fetch 的最小必要规范化 Works 快照。
3. `phdscout-openalex-leads-v1`：同一快照离线、确定性分析得到的 Author leads。

网络查询随 OpenAlex 数据变化，**不保证 network byte reproducibility**。确定性契约仅是：

```text
same normalized provider snapshot + same repository names
→ byte-identical lead manifest
```

## 安装与测试

```bash
cd tools/discovery
uv sync --frozen
uv run --frozen pytest
```

测试与 CI 只使用 synthetic fixture，绝不访问 OpenAlex。

## Query manifest

```json
{
  "format": "phdscout-openalex-query-v1",
  "corpus": "core",
  "institution_ids": ["https://openalex.org/I..."],
  "from_year": 2022,
  "to_year": 2026,
  "queries": [
    {"id": "gpu", "search": "GPU computing"},
    {"id": "hpc", "search": "high performance computing"}
  ],
  "per_page": 100,
  "max_pages_per_query": 5
}
```

`corpus` 必须显式为 `core`、`expansion` 或 `all`；新 manifest 不接受空值、`auto` 或隐式
provider default。Institution 必须是人工核验后的 canonical OpenAlex ID；V1 不做名称猜测或
fuzzy resolver。
Query 只含公开 topic、机构 ID 与年份，不上传申请者 Profile、CV、邮箱、私有笔记或策略。

## Fetch（唯一联网层）

```bash
uv run --frozen python openalex_leads.py fetch \
  --query /tmp/dm2-query.json \
  --snapshot-out /tmp/dm2-snapshot.json
```

- `--snapshot-out` 必须显式给出，且默认拒绝写入 PhDScout repo。
- 可选凭据只从 `OPENALEX_API_KEY` 环境变量读取，并放入 Bearer header；不写 URL、manifest、
  snapshot 或日志。
- cursor pagination、timeout、429/5xx/transport bounded retry 均内置。
- 达到 `max_pages_per_query` 且仍有 `next_cursor` 时，输出 `truncated=true` 与
  `TRUNCATED_QUERY`。它只说明 bounded request traversal，不证明人物全集或 OpenAlex 完整性。
- snapshot 仅保存最小必要 Work/authorship 字段，不保存完整 API response。

## Analyze（OFFLINE / deterministic / repo read-only）

```bash
uv run --frozen python openalex_leads.py analyze \
  --snapshot /tmp/dm2-snapshot.json \
  --repo ../.. \
  --format json
```

可用 `--format text` 输出可读报告，或以 `--output /tmp/leads.json` 显式写 runtime artifact；
`--output` 位于 PhDScout repo 内时会被拒绝，与 fetch 的外部写入边界一致。
Analyzer 不联网、不改 repo、不建 Advisor/Evidence/Decision/Contact。

- Work 仅按 OpenAlex Work ID 去重，保留 `matched_query_ids` 并集。
- Lead 仅按 OpenAlex Author ID 聚合；同名不同 ID 保留两条，无 ID occurrence 跳过并 warning。
- 只有 `authorship.institutions` 与 query target Institution IDs 相交的 occurrence 才进入 leads；
  外部合作者不进入。
- Institution 只称 `MATCHED_WORK_AFFILIATION_SIGNAL`，不是当前任职证明。
- repo 比对只做 Unicode NFC + trim/collapse whitespace + casefold 后的 exact name hint；
  不做 substring/fuzzy/pinyin/翻译/embedding/LLM identity match。
- 输出顺序是 normalized display name、Author ID 升序：
  `ORDER IS DETERMINISTIC DISPLAY ORDER, NOT FIT RANKING.`

后续若获授权处理 unseen lead，必须 handoff `phdscout-advisor-discovery`，重新核验官方教师页、
博士招生关系与研究方向；必要时再进入 identity resolution。OpenAlex hit 不能直接建 Advisor、
分配 priority/score 或推断教授/博导/当前任职。

## Warning codes

V1 有限 warning 集：`TRUNCATED_QUERY`、`MISSING_WORK_ID`、`MISSING_AUTHOR_ID`、
`MALFORMED_AUTHORSHIP`、`TARGET_INSTITUTION_FILTER_MISMATCH`、
`DUPLICATE_DISPLAY_NAME_MULTIPLE_AUTHOR_IDS`、`INVALID_YEAR`、
`UNEXPECTED_PROVIDER_SHAPE`。Warnings 在 snapshot/JSON/text 中可见且确定性排序。

## Provider / dependency decision（2026-09-04）

- OpenAlex API base：`https://api.openalex.org`。
- Works corpus 必须显式发送：`core | expansion | all`；截至 2026-09-04 provider 默认仍为
  `core`，但本工具不依赖默认值。`corpus` 可与 search/filter/cursor/select 组合。
- anonymous keyless access 可用；free key 提升预算，可选 key 由环境变量提供。
- Works search 使用 explicit search/filter；cursor 从 `*` 开始并追随 `meta.next_cursor`。
- OpenAlex 数据为 CC0；authorship/institution resolution 是 provider-level signal，可能有误。
- 每个 Work 的 embedded `authorships` 仅保留前 100 位作者，可能造成 lead recall false negative；
  V1 不做 consortium/backfill repair。
- PyAlex 当前为 MIT，但 V1 只有一个透明的 Works endpoint client；为降低依赖和保留请求、
  pagination、retry、snapshot 的可审计性，`PYALEX_USED=NO`。
- `CODE_COPIED_FROM_EXTERNAL_PROJECTS=NO`；未摄取 ProfScout/CSRankings 数据。

Canonical ownership 与阶段状态见
`99-System/Discovery-Matching-Optimization-Roadmap.md`。本工具不创建 canonical Lead entity。
