# PhDScout Web Audit

PhDScout 的公开网页抓取与完整性验证工具。它把“成功打开网页”和“已经证明内容抓取完整”分开记录，默认使用 HTTP 快路径，并按失败原因选择 static Scrapling transport 或 Playwright 动态渲染。

## 安装

本工具使用独立 Python 3.13 环境，不修改系统 Python。依赖已固定在 `pyproject.toml` 和 `uv.lock`。

```bash
cd tools/web-audit
uv python install 3.13
uv sync --python 3.13
.venv/bin/python -m playwright install chromium
.venv/bin/crawl4ai-setup
.venv/bin/crawl4ai-doctor
```

版本选择依据：Crawl4AI 官方 PyPI 当前稳定版及其 Python 3.10–3.13 声明、Playwright 官方 Python 安装文档、Scrapling 0.4.15（PyPI stable，BSD-3-Clause，`requires-python >=3.10` 含 3.13；仅装 `[fetchers]` extra，不装 MCP/agent-skill/shell/proxy extras）。浏览器只安装 Chromium。macOS 默认把 Playwright 浏览器放在 `~/Library/Caches/ms-playwright/`，不会写入仓库。

- Crawl4AI 安装文档：https://docs.crawl4ai.com/core/installation/
- Crawl4AI PyPI：https://pypi.org/project/Crawl4AI/
- Playwright Python 文档：https://playwright.dev/python/docs/library
- Playwright 浏览器缓存说明：https://playwright.dev/python/docs/browsers
- Scrapling：https://pypi.org/project/scrapling/ （`scrapling[fetchers]==0.4.15`）

## 抓取架构（V1 — Web Access Resilience）

```text
Capture Cache（~/.cache/phdscout-web-audit，public captures only）
        ↓
Host Access Policy（per-host lease + concurrency=1 + pacing + persistent cooldown）
        ↓
Persistent HTTP Fast Path（复用 httpx.Client session）
        ↓
按失败原因路由
  ├─ 完整静态内容           → Completeness Audit（可选本地 Markdown）
  ├─ transport/TLS/header   → 复用 Scrapling FetcherSession（static）
  ├─ dynamic/JS/SPA         → 复用 ephemeral Playwright browser/context/page
  └─ access block           → STOP（不 cascade）
        ↓
Completeness Audit
```

- **HTTP 仍是第一 fast path**；Scrapling / Playwright / Crawl4AI 都是 transport backend，不改变 Evidence 的 source URL，也不产生第二套 read-model（统一 `FetchResult` / `AuditReport`）。
- **RATE_LIMITED / ACCESS_DENIED / CHALLENGE / LOGIN_REQUIRED / PAYWALL** 会立即停止 backend cascade（429 后绝不换 Scrapling/Playwright 继续打）。
- **Markdown 默认基于已抓取 HTML 本地转换**（`markdownify`），不为 Markdown 二次联网；Crawl4AI 仅作为显式专用抓取/转换后端保留（`--mode crawl4ai`）。
- 默认 `concurrency=1`、保守 pacing；**自动 proxy rotation 默认 OFF**；CAPTCHA/login/paywall 一律停止不绕过。

`web_audit/` 是站点无关核心；`web_audit/extractors/` 是可插拔站点 extractor。当前 UESTC extractor 只负责解析官方目录的全局序号、导师代码和姓名，不包含预期人数常量。

## Resilience 组件

| 模块 | 职责 |
| --- | --- |
| `web_audit/access_policy.py` | per-host request lease、真实 concurrency=1、pacing、block 分类、CLOSED/OPEN/HALF_OPEN 单 probe、跨 CLI non-sensitive cooldown（30s→60s→120s→300s→600s，`Retry-After` 优先） |
| `web_audit/cache.py` | 成功抓取缓存（`~/.cache/phdscout-web-audit`，TTL 默认 3600s，key=URL+selector+requested mode）；atomic write、corruption-as-miss、敏感 metadata 过滤；`cache hit ≠ Evidence CURRENT` |
| `web_audit/session.py` | `CaptureSession`：显式 open/use/close；惰性复用 `httpx.Client`、Scrapling `FetcherSession`、ephemeral Playwright browser/context/page；每个 backend 都受 host lease 保护 |

## CLI

默认 auto（cache → HTTP → 按原因选择 Scrapling static 或 Playwright）：

```bash
cd tools/web-audit
.venv/bin/python capture.py \
  "https://example.edu/page" \
  --mode auto \
  --output /tmp/result
```

普通静态网页：

```bash
.venv/bin/python capture.py "https://example.edu/teacher" --mode http
```

动态网页与自定义列表：

```bash
.venv/bin/python capture.py "https://example.edu/list" \
  --mode browser \
  --selector ".teacher-card" \
  --max-pages 50 \
  --wait-ms 800
```

Crawl4AI Markdown：

```bash
.venv/bin/python capture.py "https://example.edu/page" \
  --mode crawl4ai \
  --markdown
```

Scrapling 显式后端（HTTP/TLS-fingerprint transport）：

```bash
.venv/bin/python capture.py "https://example.edu/page" \
  --mode scrapling
```

强制 fresh capture（忽略成功缓存）：

```bash
.venv/bin/python capture.py "https://example.edu/page" \
  --mode auto --refresh
```

显式关闭 capture cache（host cooldown 仍安全持久化）：

```bash
.venv/bin/python capture.py "https://example.edu/page" --no-cache
```

支持 `--mode auto|http|browser|crawl4ai|scrapling`、`--max-pages`、`--wait-ms`、`--timeout`、`--selector`、`--output`、`--json`、`--markdown`、`--refresh`、`--cache-dir`、`--no-cache`。CLI 仅接受公开 `http://` 或 `https://` URL，并拒绝显式私网、回环、本地域名以及含账号密码的 URL。

## 完整性验证

审计输出至少包括：抓取模式、动态信号、分页类型、遍历页数、raw/unique/duplicate 数量、页面声明总量、首末项、稳定性、API 分页候选和完整性状态。

- `PASS`：已获得足以证明完成的证据，例如无分页的完整静态响应、分页末尾闭合、Load More 消失、滚动稳定或 API 总量闭合。
- `PARTIAL`：明确仍有下一页、达到 `max-pages`，或实际数量小于页面声明总量。
- `UNKNOWN`：网页可读，但无法证明没有遗漏。
- `FAILED`：HTTP、超时、浏览器或提取失败；空列表不得解释为零条记录。

结构化列表只有 `PASS` 才能支持“全量”“完整名单”“没有遗漏”。`UNKNOWN` 只能报告“本轮获取到 N 条公开记录，但页面完整性尚未证明”。

## UESTC live smoke

实时数量必须由官方页面获得，不能在代码或文档中写预期人数：

```bash
.venv/bin/python capture.py \
  --url "https://yzbm.uestc.edu.cn/zsml/showssDs?id=20250102421008081200" \
  --mode auto \
  --json \
  --output /tmp/phdscout-uestc
```

需要验证浏览器渲染时改用 `--mode browser`，连续运行两次并比较 `deduplicated_items`、`first_item`、`last_item` 和 `completeness_status`。该 live smoke 不属于 pytest/CI 的强制依赖。

## PDF 边界

PDF URL 或 `Content-Type: application/pdf` 会返回 `resource_type: pdf`、响应元数据和下载链接。工具不会把 PDF 当 HTML 交给 Crawl4AI；后续正文读取交给 PhDScout 已有 PDF 流程。

## 输出与缓存

指定目录中可能生成：

```text
raw.html / rendered.html
content.md
links.json
audit.json
```

这些都是临时调试产物。成功抓取默认缓存到用户级 `~/.cache/phdscout-web-audit/`（TTL 默认 3600s）；auto 模式始终使用同一个 requested-mode key，最终由 HTTP、Scrapling 或 browser 成功都能供下一次 auto 零网络复用。`--refresh` 跳过本次读取但会更新 cache，只有 `--no-cache` 才关闭 capture cache。默认目录 `.cache/web-audit/`、`.venv/`、Python cache 和 pytest cache 已被 Git 忽略。**缓存只保存 public HTML/响应元数据，不保存 cookie、token、登录 session、credential、代理凭据或 API secret**，并用 atomic replace 避免半写；损坏 index 按 miss 处理。工具不使用持久 browser profile。缓存命中不代表 Evidence 自动 CURRENT——时效性判断仍由研究流程负责。

## 常见失败

- `HTTP_429` / `BLOCK_RATE_LIMITED`：host circuit 立即 OPEN，停止该 host 请求（含 Scrapling/Playwright/Crawl4AI cascade）。`Retry-After` 优先于本地默认冷却。冷却状态写入 `~/.cache/phdscout-web-audit/access-state.json`，下一 CLI 进程同样遵守；冷却阶梯 30s→60s→120s→300s→600s，`HALF_OPEN` 只允许一个 probe。
- 中文软限流页面（`访问过于频繁` / `请求过于频繁` / `操作过于频繁` / `访问频繁` 等，常伴随 403/200 短响应）：分类为 `RATE_LIMITED`，同样停止 cascade。
- 通用 403（无限流特征）→ `ACCESS_DENIED`：默认不换 backend 重试。
- CAPTCHA / Turnstile / 登录墙 / paywall / robots 明确禁止：停止，不尝试绕过（本工具不实现任何 solver / credential replay / proxy rotation）。
- `HTTP_5xx`：查看结构化错误，不把空 items 当零。
- `TIMEOUT`：适当增加 `--timeout`，同时保留 `UNKNOWN/FAILED` 状态。
- selector 不存在：结构化列表提取为空会 `FAILED`。
- browser crash：重新执行 `.venv/bin/python -m playwright install chromium`，再运行 `crawl4ai-doctor`。
- SOCKS/HTTP 代理：依赖已启用 `httpx[socks]`，httpx 默认 `trust_env=True`，会遵循标准 `HTTP_PROXY` / `HTTPS_PROXY` / `ALL_PROXY` 环境变量（仅限用户显式配置，不会写入输出/缓存）。

默认单 host 并发=1（真实 semaphore enforcement）、每次 backend 请求前保守 pacing + jitter。顺序任务应复用同一 `CaptureSession`：HTTP、Scrapling 和 Playwright 生命周期都只构造一次并在 session close 时统一关闭。识别限流后按服务器指示停止——**一个 resilient crawler 知道何时不该抓**。

## 测试与清理

```bash
cd tools/web-audit
.venv/bin/python -m pytest
```

清理临时结果：

```bash
rm -rf .cache/web-audit
```

删除用户级 Playwright 浏览器前，先确认没有其他项目复用该缓存；本项目本身不要求日常清理浏览器缓存。
