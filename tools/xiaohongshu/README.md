# PhDScout 小红书只读检索工具

用途：针对用户明确指定、已有档案的导师，检索联系前口碑，读取选定笔记和有限评论，保存本地来源，供用户人工评估。**不自动判断导师好坏，不评分、不改状态、不发邮件。**

业务执行与摘要要求见 [联系前口碑工作流](../../99-System/Xiaohongshu-Contact-Reputation-Workflow.md)；Agent 入口见 [项目 skill](../../.agents/skills/phdscout-xiaohongshu-reputation/SKILL.md)。匿名信号沿用 ARS，不新增 Evidence subtype 或评分模型。

## 来源与维护

- 从 `其他本地参考仓库` 的 `scripts/xiaohongshu*.py` 及四份测试定向移植，源提交 `e4106d016a9f8aba8523df8d3b8ea01da2dc0d39`。本仓库可独立运行，不调用另一仓库的绝对路径。
- 固定后端由同目录 `xiaohongshu-upstream.lock.json` 定义：`xpzouying/xiaohongshu-mcp`，`v2.5.5`，commit `a5c8f7799980ba1fdd501999843eb2d17e4c9a9f`。二进制大小与 SHA-256 校验；不追随 latest。
- 客户端只需 Python 3.9+ 标准库；受管二进制仅支持清单中的 macOS arm64。测试使用标准库 unittest，不需要安装新的 Python 依赖。运行器仅按下列直接脚本命令调用，不承诺包式 `python -m` 入口。
- 本地适配：仓库根定位、独立端口/环境变量、导师绑定任务 schema、默认不限发布时间、PhDScout 工作流与测试。更新时先比较源代码变化，同步测试、锁清单和操作说明；不复制源仓库会话。

## 独立实例与隐私

- PhDScout 默认 `127.0.0.1:18061`；其他本地参考仓库 原实例为 `18060`。客户端和运行器使用同一端口常量；运行器启动前检查占用，冲突停止，不关闭或接管其他服务。检查不能消除随后发生的端口竞争，启动后仍需核 PID/监听。
- `.local-private/xiaohongshu/` 存 capture、任务、二进制、独立 HOME/TMP、Cookie、token 和日志，根级 Git 忽略；`raw/社交平台/小红书/` 为追加式脱敏来源缓存，沿用 PhDScout 的 **LOCAL ONLY / NON-GIT / NON-CANONICAL** 边界。
- 不复制 其他本地参考仓库 的 Cookie、token 或任务，不导入日常 Chrome profile，不修改其他 Hermes profile，不注册上游全量 MCP。
- 同仓库读请求、归档与运行实例有各自独占锁；不同仓库的锁不互通。**不支持把两个仓库指向同一个浏览器服务。**如将来需要共享，必须先设计共同的服务级鉴权与请求锁，不能只配置相同 URL。
- `--base-url`（全局参数）或 `PHDSCOUT_XHS_BASE_URL` 仅用于显式配置的独立 loopback 服务/离线测试；相应 token 使用 `PHDSCOUT_XHS_API_TOKEN`，默认从本仓库私有文件读取。忽略 GWY 的 `XHS_BASE_URL` / `XHS_API_TOKEN`，避免串用。运行器不受 URL 环境变量控制，始终使用固定端口；不在源码、命令参数或聊天中传递 token。
- 子进程显式独立 HOME/TMP/Cookie/cache、`umask 077`、loopback、headless，移除外部代理和浏览器覆盖参数；用户扫码窗口例外为可见窗口。日志和正文仍可能包含私人信息，不粘贴整份到聊天或 Git。
- 客户端只允许 health、login status、search、detail 四个读取端点。**上游服务仍有写能力，这不是后端只读权限或完整 OS 沙箱。**禁止绕过入口调用发布、评论、点赞、收藏、通知、删除会话等接口。

## 安装与启动

在 PhDScout 根目录执行。安装只下载并校验固定服务/登录二进制，需要已有 `gh`，**不执行二进制、不下载浏览器、不检查登录**：

```bash
python3 tools/xiaohongshu/xiaohongshu_runtime.py install
python3 tools/xiaohongshu/xiaohongshu_runtime.py inspect
```

以下命令仅是使用说明，不构成浏览器授权。取得用户本次明确授权后，先人工扫码登录，退出登录程序，再在前台启动服务：

```bash
python3 tools/xiaohongshu/xiaohongshu_runtime.py login --allow-browser
python3 tools/xiaohongshu/xiaohongshu_runtime.py serve --allow-browser
```

首次运行可能下载约 140–190 MB 的独立浏览器、挂载 DMG、解压及处理 quarantine；授权须覆盖这些动作。浏览器归档未另行锁定哈希，不宣称完整供应链锁定。用户自行扫码/验证，不在聊天中提供密码、验证码或 Cookie。服务不安装 launchd、不自启动；在其终端 Ctrl+C 退出。

另一个终端检查已有服务：

```bash
lsof -nP -iTCP:18061 -sTCP:LISTEN
python3 tools/xiaohongshu/xiaohongshu.py doctor
```

仅 `doctor` 的 `/health` 不启动浏览器、不检查账号，也不证明服务身份。首次真实启动要确认 PID 属于本次受管程序且只监听 `127.0.0.1:18061`。`status --allow-browser`、搜索、读取都可能启动独立浏览器，必须当次授权。验证码、拒绝访问、登录失效、限流时停止，交用户处理；不绕过、不自动循环重试。

## 导师任务：先筛选，后读取

以下均为**占位命令说明**，将导师路径、关键词、任务 ID、笔记 ID 替换为真实存在且原样验证的值，不创建假导师或假来源：

```bash
python3 tools/xiaohongshu/xiaohongshu.py research init contact-reputation-task \
  --advisor '03-Advisors/<学校类别>/<学校>/<学校-导师>.md' --year 2027 \
  --keyword '<学校> <姓名>' --keyword '<学校> <姓名> 读博' \
  --keyword '<学校> <姓名> 指导 毕业' --max-notes 5
python3 tools/xiaohongshu/xiaohongshu.py research show contact-reputation-task
```

`init` 只写私有任务，不联网；导师路径只绑定检索对象，不确认帖子中的同名人物就是目标导师。`year/region/topic/purpose` 是人工审阅范围，不是平台年份/地域筛选条件。`--publish-time` 默认不限，避免漏掉历史培养体验；旧帖仍须明确其时间边界。默认按最新排序；可显式改变条件，不按热度全收，不保证搜索穷尽。

当次授权后：

```bash
python3 tools/xiaohongshu/xiaohongshu.py research discover contact-reputation-task --allow-browser
python3 tools/xiaohongshu/xiaohongshu.py research show contact-reputation-task
python3 tools/xiaohongshu/xiaohongshu.py research select contact-reputation-task <原样笔记ID>
python3 tools/xiaohongshu/xiaohongshu.py research skip contact-reputation-task <原样笔记ID> --reason '同名但非目标导师'
python3 tools/xiaohongshu/xiaohongshu.py research run contact-reputation-task
python3 tools/xiaohongshu/xiaohongshu.py research run contact-reputation-task --allow-browser --write
python3 tools/xiaohongshu/xiaohongshu.py check
```

- 每关键词只取后端本次返回的一批；跨关键词按笔记 ID 去重。`discover` 保存私有 capture，不读正文；用户分享的链接也不默认选中。由 Agent 根据目标身份与相关性显式选择，存在歧义则交用户确认。
- `run` 不加 `--write` 为纯预览；加后先归档已发现的搜索 capture，再读取选定笔记。即使未选正文，也可能产生搜索快照；不把它报告成已读笔记。
- 相同任务重入复用检查点，已归档快照校验后不重读、不覆盖。失败状态暂停，只有用户处理原因且显式 `--retry-errors` 才重试；不声称 exactly-once。
- 默认初始评论；需要有限扩展时在 init 指定 `--expand-comments --max-comments 40`（1–100 的一级评论加载目标，不是含回复的严格总量上限）；不点击更多回复。报告实际一级评论数、含回复数与 hasMore，不能据此断言全量。
- 图片只有 init 显式 `--images` 才下载，不自动 OCR/识读；不下载视频或动态部分。单图最多 12 MiB，每篇图片合计最多 40 MiB；失败保留缺口，正文仍可归档。图片下载/短链解析属于网络行为，不因不启动浏览器而变成离线。
- `collection-complete` 仅表示所选材料本地归档，不表示身份、评价、图片已核验；`knowledge_compiled` / `image_content_reviewed` 不自动变为真。

## 单次读取、短链与归档

```bash
python3 tools/xiaohongshu/xiaohongshu.py search '<学校> <姓名>' --publish-time 不限 --allow-browser
python3 tools/xiaohongshu/xiaohongshu.py read <原样笔记ID> --from-search <私有capture路径> --allow-browser
python3 tools/xiaohongshu/xiaohongshu.py resolve '<包含一个官方短链的分享文本>' --allow-network
python3 tools/xiaohongshu/xiaohongshu.py read <原样笔记ID> --from-reference <私有reference_file路径> --allow-browser
python3 tools/xiaohongshu/xiaohongshu.py archive <详情capture路径>
python3 tools/xiaohongshu/xiaohongshu.py archive <详情capture路径> --write
```

全局参数必须位于子命令前，例如 `--timeout 180 search ...`。笔记 ID 必须原样为 24 位小写十六进制，不修复大小写/空格；不把带访问参数的完整 URL 复制进报告。`resolve` 最多跟随五次官方短链跳转，不请求最终笔记页、不传 Cookie、不启动浏览器；即使完整链接无需网络，它仍会写私有 reference capture。

raw 是移除访问参数、URL 查询/片段、IP 属地、头像及账号互动状态后的**衍生副本**，不等于原始响应。原始响应只留私有 capture。去重追加、完整性校验和自动脱敏不能证明正文真实、作者独立或全部 PII 已去除；不得提交缓存，也不大段复制评价到可提交摘要。

## 离线验证

```bash
python3 -m unittest discover -s tools/xiaohongshu/tests -p 'test_*.py' -v
python3 tools/xiaohongshu/xiaohongshu.py check
python3 tools/xiaohongshu/xiaohongshu_runtime.py inspect
```

测试只用明确标记的合成 fixture、临时目录和 loopback HTTP 测试服务，不登录、不访问小红书、不启动浏览器、不执行下载的二进制。临时文件跟随 `TMPDIR`（Hermes 运行时显式指向其 scratch）。CI 只跑离线测试，不安装 macOS 二进制或触发真实采集。离线 PASS 不等于真实登录/检索可用；后者仍需独立授权和真实验收。
