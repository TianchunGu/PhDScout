"""Small resumable research task coordinator; no extra crawler or model service.

The caller supplies the existing client module so all reads and archives retain
one implementation. Mutable task state stays local-only; published raw is never
edited. Collection completion does not mean images were read or knowledge built.
"""
from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
import hashlib
import os
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
from urllib.parse import urlencode

SCHEMA = "phdscout-xiaohongshu-research-v1"
TASK_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}\Z")



def register(commands):
    research = commands.add_parser("research", help="跨 Agent 主题任务：发现、选择、采集、断点恢复")
    sub = research.add_subparsers(dest="research_action", required=True)
    init = sub.add_parser("init", help="仅创建本地任务，不联网")
    init.add_argument("task_id")
    init.add_argument("--advisor", required=True, help="已有 03-Advisors/类别/学校/<学校-导师>.md；只绑定检索对象，不修改导师")
    init.add_argument("--year", required=True, help="人工评估的目标周期；不是平台的年份过滤条件")
    init.add_argument("--topic", default="导师联系前口碑检索")
    init.add_argument("--region", default="中国大陆")
    init.add_argument("--purpose", default="供用户人工评估并整理待核验问题")
    init.add_argument("--keyword", action="append", default=[])
    init.add_argument("--link", action="append", default=[])

    init.add_argument("--max-notes", type=int, default=10)
    init.add_argument("--images", action="store_true")
    init.add_argument("--expand-comments", action="store_true")
    init.add_argument("--max-comments", type=int, default=40)
    init.add_argument("--sort-by", choices=["综合", "最新", "最多点赞", "最多评论", "最多收藏"], default="最新")
    init.add_argument("--publish-time", choices=["不限", "一天内", "一周内", "半年内"], default="不限")
    sub.add_parser("show", help="只读查看任务和交接状态").add_argument("task_id")
    for name in ["discover", "run"]:
        command = sub.add_parser(name, help="发现候选" if name == "discover" else "只采集显式选择的笔记，重入即恢复")
        command.add_argument("task_id")
        command.add_argument("--allow-browser", action="store_true")
        command.add_argument("--retry-errors", action="store_true")
        if name == "run":
            command.add_argument("--write", action="store_true", help="不加时仅预览；加后才采集并归档")
    select = sub.add_parser("select", help="显式选择候选，可多次追加；不会自动按热度选")
    select.add_argument("task_id")
    select.add_argument("note_ids", nargs="+")
    skip = sub.add_parser("skip", help="记录不相关或无需处理的笔记，不删除证据")
    skip.add_argument("task_id")
    skip.add_argument("note_id")
    skip.add_argument("--reason", required=True)


def task_path(root, task_id, core):
    if not TASK_ID.fullmatch(task_id):
        raise core.XHSError("任务 ID 只接受 1–64 位小写字母、数字、下划线和连字符", "invalid-task")
    return core.guarded(root, core.PRIVATE / "tasks" / (task_id + ".json"))


@contextmanager
def task_lock(root, task_id, core):
    import fcntl
    core.private_dir(root, "tasks")
    path = core.guarded(root, core.PRIVATE / "tasks" / (task_id + ".lock"))
    with path.open("a+b") as stream:
        os.chmod(path, 0o600)
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise core.XHSError("该研究任务正由另一个 Agent 使用", "task-busy") from None
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


def save_task(root, task, core):
    path = task_path(root, task["task_id"], core)
    task["updated_at"] = core.now()
    descriptor, name = tempfile.mkstemp(prefix=".task-", dir=str(path.parent))
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(core.encoded(task))
            stream.flush()
            os.fsync(stream.fileno())
        core.guarded(root, path.relative_to(root))
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def advisor_target(root, target, core):
    """Bind exactly one existing Advisor; the path does not verify a post's identity."""
    if not isinstance(target, str):
        raise core.XHSError("advisor 必须指向已有导师 Markdown 文件", "invalid-task")
    path = Path(target)
    if (len(path.parts) not in (2, 3, 4) or path.parts[0] != "03-Advisors" or path.suffix != ".md"
            or path.name == "README.md" or not core.guarded(root, target).is_file()):
        raise core.XHSError("advisor 必须指向 03-Advisors 下已有的导师 Markdown 文件", "invalid-task")
    return target


def load_task(root, task_id, core):
    task = core.load_json(task_path(root, task_id, core))
    if (not isinstance(task, dict) or task.get("schema") != SCHEMA or task.get("task_id") != task_id
            or not isinstance(task.get("queries"), list) or not isinstance(task.get("links"), list)
            or not isinstance(task.get("notes"), dict) or not isinstance(task.get("settings"), dict)):
        raise core.XHSError("研究任务合同损坏，不重新采集以掩盖损坏", "invalid-task")
    settings = task["settings"]
    if (not isinstance(settings.get("max_notes"), int) or not 1 <= settings["max_notes"] <= 30
            or not isinstance(settings.get("max_comments"), int) or not 1 <= settings["max_comments"] <= 100):
        raise core.XHSError("研究任务采集上限无效", "invalid-task")
    advisor_target(root, task.get("advisor"), core)
    if (any(not isinstance(task.get(k), str) or not task[k].strip() for k in ["topic", "region", "year", "purpose"])
            or any(not isinstance(settings.get(k), bool) for k in ["images", "expand_comments"])
            or settings.get("sort_by") not in {"综合", "最新", "最多点赞", "最多评论", "最多收藏"}
            or settings.get("publish_time") not in {"不限", "一天内", "一周内", "半年内"}):
        raise core.XHSError("研究任务范围或参数损坏", "invalid-task")
    for note_id, item in task["notes"].items():
        if (not core.NOTE_ID.fullmatch(note_id) or not isinstance(item, dict)
                or item.get("state") not in {"pending", "captured", "archived", "error", "skipped"} or not isinstance(item.get("selected"), bool)
                or not isinstance(item.get("reference"), str)):
            raise core.XHSError("研究任务笔记状态损坏", "invalid-task")
    for entries, field, states in [(task["queries"], "keyword", {"pending", "captured", "archived", "error"}),
                                    (task["links"], "input", {"pending", "resolved", "error"})]:
        for item in entries:
            if (not isinstance(item, dict) or item.get("state") not in states
                    or not isinstance(item.get(field), str) or not item[field].strip()):
                raise core.XHSError("研究任务发现阶段损坏", "invalid-task")
    if sum(x["selected"] and x["state"] != "skipped" for x in task["notes"].values()) > settings["max_notes"]:
        raise core.XHSError("任务选定数量超过限制", "invalid-task")
    for item in task["queries"] + list(task["notes"].values()):
        if item["state"] in {"captured", "archived"} or item.get("capture"):
            if (not isinstance(item.get("capture"), str)
                    or not re.fullmatch(r"[0-9a-f]{64}", str(item.get("capture_sha256", "")))):
                raise core.XHSError("任务检查点缺少来源路径或摘要", "invalid-task")
        if item["state"] == "archived" and not isinstance(item.get("snapshot"), str):
            raise core.XHSError("任务归档路径缺失", "invalid-task")
    return task


def summary(root, task, core):
    notes = task["notes"]
    entries = task["queries"] + task["links"] + list(notes.values())
    failed = sum(x["state"] == "error" for x in entries)
    selected = [x for x in notes.values() if x["selected"] and x["state"] != "skipped"]
    discovery_done = all(x["state"] in {"captured", "archived", "resolved"} for x in task["queries"] + task["links"])
    complete = bool(selected) and discovery_done and all(x["state"] == "archived" for x in selected)
    status = "paused" if failed else "collection-complete" if complete else "needs-selection" if discovery_done else "discovery-pending"
    return core.sanitize({
        "status": status, "task_id": task["task_id"], "task_file": str(task_path(root, task["task_id"], core).relative_to(root)),
        "topic": task["topic"], "region": task["region"], "year": task["year"], "purpose": task["purpose"],
        "advisor": task["advisor"],
        "counts": {"queries": len(task["queries"]), "candidates": len(notes), "selected": len(selected),
                   "captured": sum(bool(x.get("capture")) for x in notes.values()),
                   "archived": sum(x["state"] == "archived" for x in notes.values()),
                   "skipped": sum(x["state"] == "skipped" for x in notes.values()), "errors": failed},
        "queries": [{k: v for k, v in x.items() if k not in {"reference", "input"}} for x in task["queries"]],
        "links": [{k: v for k, v in x.items() if k not in {"reference", "input"}} for x in task["links"]],
        "notes": [{"id": key, **{k: v for k, v in item.items() if k != "reference"}} for key, item in notes.items()],
        "knowledge_compiled": False, "image_content_reviewed": False,
        "note": "完成仅表示选定材料已在本地归档；同名消歧、图片识读和口碑摘要仍需人工审阅，不改变导师评分、状态或发送邮件。",
    })


def create(args, root, core):
    path = task_path(root, args.task_id, core)
    if path.exists():
        raise core.XHSError("任务已存在，使用 show/discover/run 恢复，不覆盖", "task-exists")
    if not 1 <= args.max_notes <= 30 or not 1 <= args.max_comments <= 100:
        raise core.XHSError("max-notes 为 1–30，max-comments 为 1–100", "invalid-task")
    if not args.keyword and not args.link:
        raise core.XHSError("任务至少需要一个关键词或分享链接", "invalid-task")
    advisor_target(root, args.advisor, core)
    for value in [args.topic, args.region, args.year, args.purpose] + args.keyword:
        if not value.strip():
            raise core.XHSError("主题、地域、年份、研究目的及关键词不能为空", "invalid-task")
    for link in args.link:
        core.share_url(link)  # Validate syntax only: no network while creating a task.
    task = {"schema": SCHEMA, "task_id": args.task_id, "topic": args.topic, "region": args.region,
            "year": args.year, "purpose": args.purpose, "advisor": args.advisor, "created_at": core.now(),
            "settings": {k: getattr(args, k) for k in ["max_notes", "images", "expand_comments", "max_comments", "sort_by", "publish_time"]},
            "queries": [{"keyword": word, "state": "pending"} for word in dict.fromkeys(args.keyword)],
            "links": [{"input": link, "state": "pending"} for link in dict.fromkeys(args.link)], "notes": {}}
    with task_lock(root, args.task_id, core):
        if path.exists():
            raise core.XHSError("任务已由另一个进程创建", "task-exists")
        save_task(root, task, core)
    return summary(root, task, core)


def candidate(task, note_id, reference, title, origin, core):
    note = task["notes"].setdefault(note_id, {"reference": reference, "title": core.sanitize(title),
         "origins": [], "selected": False, "state": "pending"})
    if origin not in note["origins"]:
        note["origins"].append(origin)
    # A later search can supply a refreshed access parameter, without rereading a finished note.
    if note["state"] != "archived":
        note["reference"] = reference


def stored_capture(root, entry, core):
    capture = core.read_capture(root, entry["capture"])
    path = core.guarded(root, entry["capture"])
    if hashlib.sha256(path.read_bytes()).hexdigest() != entry.get("capture_sha256"):
        raise core.XHSError("任务引用的 capture 已改变，停止恢复", "capture-changed")
    return capture


def record_capture(root, task, entry, capture_path, core):
    entry.update(capture=capture_path, capture_sha256=hashlib.sha256(core.guarded(root, capture_path).read_bytes()).hexdigest(), state="captured")
    save_task(root, task, core)


def command_args(args, command, **values):
    return SimpleNamespace(root=args.root, base_url=args.base_url, timeout=args.timeout, command=command,
                           allow_browser=True, **values)


def failed(root, task, entry, exc, core):
    entry.update(state="error", error={"code": exc.code, "message": str(exc)})
    save_task(root, task, core)
    return summary(root, task, core)


def retry_entries(task):
    for entry in task["queries"] + task["links"] + list(task["notes"].values()):
        if entry["state"] == "error":
            entry["state"] = "captured" if entry.get("capture") else "pending"
            entry.pop("error", None)


def discover(args, root, task, core):
    for index, query in enumerate(task["queries"]):
        if query["state"] == "archived":
            continue
        try:
            if query["state"] == "pending":
                result = core.run(command_args(args, "search", keyword=query["keyword"], sort_by=task["settings"]["sort_by"],
                                               publish_time=task["settings"]["publish_time"]))
                record_capture(root, task, query, result["capture"], core)
            capture = stored_capture(root, query, core)
            if capture["kind"] != "search" or capture["request"].get("keyword") != query["keyword"]:
                raise core.XHSError("搜索 capture 与任务关键词不一致", "capture-mismatch")
            for feed in core.search_data(capture):
                note_id, token = core.note_reference(feed["id"], capture)
                ref = "https://www.xiaohongshu.com/explore/" + note_id + "?" + urlencode({"xsec_token": token})
                candidate(task, note_id, ref, feed["noteCard"].get("displayTitle", ""), "query:" + str(index), core)
            # Keep captured state: search raw publication happens only in run --write.
            save_task(root, task, core)
        except core.XHSError as exc:
            return failed(root, task, query, exc, core)
    for index, link in enumerate(task["links"]):
        if link["state"] == "resolved":
            continue
        try:
            ref = core.resolve_share(link["input"], allow_network=True)
            note_id, _ = core.note_reference(ref)
            candidate(task, note_id, ref, "", "link:" + str(index), core)
            link.update(state="resolved", note_id=note_id)
            save_task(root, task, core)
        except core.XHSError as exc:
            return failed(root, task, link, exc, core)
    return summary(root, task, core)


def collect(args, root, task, core):
    if any(x["state"] not in {"captured", "archived", "resolved"} for x in task["queries"] + task["links"]):
        raise core.XHSError("先完成 research discover，再选择和采集", "discovery-required")
    for entry in task["queries"]:
        try:
            if entry["state"] == "archived":
                core.verify_snapshot(core.guarded(root, entry["snapshot"]))
                continue
            capture = stored_capture(root, entry, core)
            entry.update(snapshot=core.archive(root, capture, write=True)["path"], state="archived")
            save_task(root, task, core)
        except core.XHSError as exc:
            return failed(root, task, entry, exc, core)
    for note_id, entry in task["notes"].items():
        if not entry["selected"] or entry["state"] == "skipped":
            continue
        try:
            if entry["state"] == "archived":
                core.verify_snapshot(core.guarded(root, entry["snapshot"]))
                continue
            if entry["state"] == "pending":
                result = core.run(command_args(args, "read", reference=entry["reference"], from_search=None,
                    expand_comments=task["settings"]["expand_comments"], max_comments=task["settings"]["max_comments"], resolve_shortlink=False))
                record_capture(root, task, entry, result["capture"], core)
            capture = stored_capture(root, entry, core)
            if capture["kind"] != "detail" or capture["request"].get("feed_id") != note_id:
                raise core.XHSError("笔记 capture 与任务 ID 不一致", "capture-mismatch")
            result = core.archive(root, capture, write=True, images=task["settings"]["images"])
            manifest = core.verify_snapshot(core.guarded(root, result["path"]))
            entry.update(snapshot=result["path"], state="archived", coverage=manifest["coverage"],
                         title=core.sanitize(core.detail_data(capture)["note"]["title"]))
            save_task(root, task, core)
        except core.XHSError as exc:
            return failed(root, task, entry, exc, core)
    return summary(root, task, core)


def dispatch(args, core):
    root = args.root.resolve()
    task_path(root, args.task_id, core)  # Validate before any mkdir.
    if args.research_action == "init":
        return create(args, root, core)
    task = load_task(root, args.task_id, core)
    if args.research_action == "show":
        return summary(root, task, core)
    if args.research_action == "run" and not args.write:
        result = summary(root, task, core)
        result.update(status="dry-run", note="未联网、未写入；--allow-browser --write 才执行采集归档")
        return result
    if args.research_action in {"discover", "run"} and not args.allow_browser:
        raise core.XHSError("本次未授权独立浏览器，任务不会联网", "browser-consent-required")
    with task_lock(root, args.task_id, core):
        task = load_task(root, args.task_id, core)
        if args.research_action == "select":
            updated = deepcopy(task)
            for note_id in args.note_ids:
                if note_id not in updated["notes"] or not core.NOTE_ID.fullmatch(note_id):
                    raise core.XHSError("只能选择任务中原样存在的笔记 ID", "invalid-selection")
                note = updated["notes"][note_id]
                if note["state"] == "skipped":
                    raise core.XHSError("已跳过的笔记不隐式恢复；请新建范围明确的任务", "invalid-selection")
                note["selected"] = True
            if sum(x["selected"] and x["state"] != "skipped" for x in updated["notes"].values()) > task["settings"]["max_notes"]:
                raise core.XHSError("选择数量超过本任务 max-notes", "selection-limit")
            task = updated
            save_task(root, task, core)
        elif args.research_action == "skip":
            if args.note_id not in task["notes"] or not args.reason.strip():
                raise core.XHSError("跳过需要真实候选 ID 和非空原因", "invalid-selection")
            task["notes"][args.note_id].update(state="skipped", selected=False, skip_reason=args.reason)
            task["notes"][args.note_id].pop("error", None)
            save_task(root, task, core)
        else:
            if summary(root, task, core)["status"] == "paused":
                if not args.retry_errors:
                    return summary(root, task, core)
                retry_entries(task)
                save_task(root, task, core)
            return discover(args, root, task, core) if args.research_action == "discover" else collect(args, root, task, core)
    return summary(root, task, core)
