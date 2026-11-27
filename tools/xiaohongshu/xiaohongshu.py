#!/usr/bin/env python3
"""Repository-local, read-only XHS client and append-only evidence archiver.

Only the Python standard library is required (Python >= 3.9).
Browser-backed requests require explicit --allow-browser on every invocation.
The upstream browser service is NOT a read-only sandbox; this client's API
allowlist is a client boundary, not a restriction on other service callers.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
from types import SimpleNamespace
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urljoin, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = Path(".local-private/xiaohongshu")
RAW = Path("raw/社交平台/小红书")
SERVICE_PORT = 18061
DEFAULT_BASE_URL = "http://127.0.0.1:{}".format(SERVICE_PORT)
UPSTREAM_VERSION = "v2.5.5"
CAPTURE_SCHEMA = "xiaohongshu-capture-v1"
ARCHIVE_SCHEMA = "xiaohongshu-archive-v1"
NOTE_ID = re.compile(r"[0-9a-f]{24}\Z")
READ_ENDPOINTS = {
    ("GET", "/health"),
    ("GET", "/api/v1/login/status"),
    ("POST", "/api/v1/feeds/search"),
    ("POST", "/api/v1/feeds/detail"),
}
NOTE_HOSTS = {"xiaohongshu.com", "www.xiaohongshu.com"}
SHORT_HOSTS = {"xhslink.com", "www.xhslink.com"}
MAX_JSON = 16 * 1024 * 1024
MAX_IMAGE = 12 * 1024 * 1024
MAX_IMAGES_TOTAL = 40 * 1024 * 1024
SECRET_KEYS = {
    "xsectoken", "token", "accesstoken", "authorization", "cookie", "cookies",
    "authtoken", "setcookie", "password", "sessionid", "websession", "a1",
    "iplocation", "liked", "collected", "avatar",
}


class XHSError(Exception):
    """Expected, safe-to-display failure; never include upstream response bodies."""

    def __init__(self, message, code="operation-error"):
        super().__init__(message)
        self.code = code


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def digest(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def guarded(root, relative):
    """Reject traversal and existing symlinks, including intermediate components."""
    root = Path(root).resolve()
    relative = Path(relative)
    if relative.is_absolute() or ".." in relative.parts:
        raise XHSError("路径必须是仓库内无 .. 的相对路径")
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise XHSError("拒绝经过符号链接的资料或运行目录")
    return current


def private_dir(root, subdir=""):
    path = guarded(root, PRIVATE / subdir)
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path, 0o700)
    return path


def load_json(path):
    try:
        with Path(path).open("rb") as stream:
            raw = stream.read(MAX_JSON + 1)
        if len(raw) > MAX_JSON:
            raise XHSError("JSON 超出大小限制")
        return json.loads(raw)
    except (OSError, ValueError) as exc:
        raise XHSError("无法读取合法 JSON 文件") from exc


@contextmanager
def request_lock(root):
    """Do not let separate agents drive the same browser concurrently."""
    import fcntl
    directory = private_dir(root)
    lock_path = guarded(root, PRIVATE / "request.lock")
    with lock_path.open("a+b") as stream:
        os.chmod(lock_path, 0o600)
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise XHSError("另一个进程正在使用小红书服务，请稍后重试") from exc
        try:
            yield directory
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


def no_proxy_opener():
    return build_opener(ProxyHandler({}), NoRedirect())


def local_api_token(root):
    path = guarded(root, PRIVATE / "api-token")
    if not path.exists():
        return ""
    if path.stat().st_mode & 0o077:
        raise XHSError("本地 API token 权限过宽；应为 0600，不回显内容")
    value = path.read_text().strip()
    if len(value) < 32 or "\n" in value or "\r" in value:
        raise XHSError("本地 API token 格式无效，不回显内容")
    return value


class Client:
    def __init__(self, base_url=DEFAULT_BASE_URL, token=None, timeout=120):
        parsed = urlsplit(base_url)
        try:
            port = parsed.port
        except ValueError as exc:
            raise XHSError("服务端口无效") from exc
        if (parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
                or parsed.username or parsed.password or parsed.path not in {"", "/"}
                or parsed.query or parsed.fragment or not port):
            raise XHSError("只接受显式端口的本机 HTTP 服务地址")
        # Normalize localhost to a literal loopback to avoid proxy/DNS surprises.
        host = "[::1]" if parsed.hostname == "::1" else "127.0.0.1"
        self.base_url = "http://{}:{}".format(host, port)
        self.token = token if token is not None else os.environ.get("PHDSCOUT_XHS_API_TOKEN", "")
        self.timeout = timeout

    def call(self, method, endpoint, payload=None, allow_browser=False):
        if (method, endpoint) not in READ_ENDPOINTS:
            raise XHSError("此入口不允许该 API")
        if endpoint != "/health" and not allow_browser:
            raise XHSError("该请求可能启动独立浏览器；需本次明确授权 --allow-browser")
        headers = {"Accept": "application/json"}
        if self.token and endpoint != "/health":
            headers["Authorization"] = "Bearer " + self.token
        body = None if payload is None else encoded(payload)
        if body is not None:
            headers["Content-Type"] = "application/json"
        request = Request(self.base_url + endpoint, data=body, headers=headers, method=method)
        try:
            with no_proxy_opener().open(request, timeout=self.timeout) as response:
                raw = response.read(MAX_JSON + 1)
        except HTTPError as exc:
            code = {401: "auth-required", 403: "access-denied", 404: "not-found", 429: "rate-limited"}.get(exc.code, "backend-error")
            raise XHSError("服务返回 HTTP {}；请检查鉴权、登录或服务日志（响应正文不回显）".format(exc.code), code) from None
        except (URLError, TimeoutError, OSError, HTTPException):
            raise XHSError("无法连接本地服务或请求超时；不会自动启动浏览器或服务", "transport-error") from None
        if len(raw) > MAX_JSON:
            raise XHSError("服务响应超出大小限制")
        try:
            result = json.loads(raw)
        except ValueError:
            raise XHSError("服务未返回合法 JSON") from None
        if not isinstance(result, dict) or result.get("success") is not True or "data" not in result:
            raise XHSError("上游返回失败或响应合同不匹配（不回显含敏感参数的正文）")
        return result


def sanitize(value) -> Any:
    """Deliberately produce a sanitized derivative, not an exact response copy."""
    if isinstance(value, dict):
        return {k: sanitize(v) for k, v in value.items()
                if re.sub(r"[^a-z0-9]", "", k.lower()) not in SECRET_KEYS}
    if isinstance(value, list):
        return [sanitize(v) for v in value]
    if isinstance(value, str):
        def clean(match):
            parsed = urlsplit(match.group(0))
            return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))
        return re.sub(r"https?://[^\s<>\"\)。，；！？、（）【】《》]+", clean, value, flags=re.IGNORECASE)
    return value


def save_capture(root, kind, request, response, allow_browser):
    capture = {"schema": CAPTURE_SCHEMA, "kind": kind, "captured_at": now(),
               "upstream_version": UPSTREAM_VERSION, "request": request,
               "response": response, "browser_authorized": allow_browser}
    directory = private_dir(root, "captures")
    name = "{}-{}-{}.json".format(kind, datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"), digest(capture)[:12])
    target = guarded(root, PRIVATE / "captures" / name)
    descriptor = os.open(str(target), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(encoded(capture))
    return target


def read_capture(root, name):
    supplied = Path(name)
    if supplied.is_absolute():
        try:
            relative = supplied.relative_to(Path(root).resolve())
        except ValueError as exc:
            raise XHSError("capture 必须位于当前仓库私有目录") from exc
    else:
        relative = supplied
    target = guarded(root, relative)
    expected = guarded(root, PRIVATE / "captures")
    if target.parent != expected:
        raise XHSError("仅接受 .local-private/xiaohongshu/captures/ 中的 capture")
    capture = load_json(target)
    if (not isinstance(capture, dict) or capture.get("schema") != CAPTURE_SCHEMA
            or capture.get("kind") not in {"search", "detail", "reference"}
            or capture.get("upstream_version") != UPSTREAM_VERSION
            or not isinstance(capture.get("request"), dict)
            or not isinstance(capture.get("captured_at"), str)):
        raise XHSError("capture 合同或上游版本不匹配")
    try:
        datetime.fromisoformat(capture["captured_at"])
    except ValueError:
        raise XHSError("capture 时间无效") from None
    response = capture.get("response")
    if not isinstance(response, dict) or response.get("success") is not True:
        raise XHSError("拒绝归档失败响应")
    if capture["kind"] == "detail":
        detail_data(capture)
    elif capture["kind"] == "search":
        search_data(capture)
    else:
        note_id, token = note_reference(capture["request"].get("reference", ""))
        if note_id != capture["request"].get("feed_id") or token != capture["request"].get("xsec_token"):
            raise XHSError("分享链接 capture 身份不匹配", "capture-mismatch")
    return capture


def search_data(capture):
    data = capture["response"].get("data")
    if not isinstance(data, dict) or not isinstance(data.get("feeds"), list):
        raise XHSError("搜索响应缺少 feeds 列表")
    for feed in data["feeds"]:
        if (not isinstance(feed, dict) or not NOTE_ID.fullmatch(str(feed.get("id", "")))
                or not isinstance(feed.get("noteCard"), dict)
                or not isinstance(feed["noteCard"].get("user"), dict)):
            raise XHSError("搜索条目合同不匹配，不静默跳过或虚报结果数")
    return data["feeds"]


def detail_data(capture):
    outer = capture["response"].get("data")
    if not isinstance(outer, dict) or not isinstance(outer.get("data"), dict):
        raise XHSError("详情响应结构不匹配")
    data = outer["data"]
    note = data.get("note")
    if (not isinstance(note, dict) or not NOTE_ID.fullmatch(str(note.get("noteId", "")))
            or note["noteId"] != capture["request"].get("feed_id")
            or outer.get("feed_id") != note["noteId"]
            or not isinstance(note.get("desc"), str) or not isinstance(note.get("title"), str)):
        raise XHSError("详情笔记 ID 或正文不匹配；停止归档")
    comments = data.get("comments")
    if not isinstance(comments, dict) or not isinstance(comments.get("list"), list):
        raise XHSError("详情缺少评论读取范围，不能假装完整")
    if not isinstance(note.get("imageList"), list):
        raise XHSError("详情缺少图片列表")
    return data


def share_url(reference):
    matches = re.findall(r"https?://[^\s<>\"'\)。，；！？、（）【】《》]+", reference, flags=re.IGNORECASE)
    if len(matches) != 1:
        raise XHSError("请提供包含一个链接的分享文本，或完整笔记链接", "invalid-reference")
    url = matches[0].rstrip(".,;!]}:")
    parsed = urlsplit(url)
    if (parsed.hostname not in NOTE_HOSTS | SHORT_HOSTS or parsed.username or parsed.password
            or parsed.port or parsed.scheme not in {"http", "https"}):
        raise XHSError("分享链接必须属于小红书官方域名", "invalid-reference")
    if parsed.scheme == "http":
        if parsed.hostname not in SHORT_HOSTS:
            raise XHSError("完整笔记链接必须使用 HTTPS", "invalid-reference")
        url = urlunsplit(("https", parsed.netloc, parsed.path, parsed.query, parsed.fragment))
    return url


def resolve_share(reference, allow_network=False):
    """Follow at most five official short-link redirects, without credentials."""
    url = share_url(reference)
    seen = set()
    for _ in range(6):
        if urlsplit(url).hostname in NOTE_HOSTS:
            return url  # Do not request the final note page.
        if not allow_network:
            raise XHSError("短链接展开需要本次 --allow-network，或 read 的 --resolve-shortlink", "network-consent-required")
        if url in seen or len(seen) >= 5:
            raise XHSError("短链接循环或超过五次跳转", "redirect-limit")
        seen.add(url)
        request = Request(url, headers={"User-Agent": "PhDScout-XHS/1"}, method="GET")
        try:
            with no_proxy_opener().open(request, timeout=20):
                raise XHSError("短链接未返回可解析的 HTTP 跳转，请人工展开", "unsupported-shortlink")
        except HTTPError as exc:
            try:
                if exc.code not in {301, 302, 303, 307, 308} or not exc.headers.get("Location"):
                    raise XHSError("短链接暂不可解析，不回显响应正文", "shortlink-unavailable") from None
                url = share_url(urljoin(url, exc.headers["Location"]))
            finally:
                exc.close()
        except (URLError, OSError, TimeoutError, HTTPException):
            raise XHSError("短链接请求失败，不会自动重试", "transport-error") from None
    raise XHSError("短链接超过跳转上限", "redirect-limit")


def note_reference(reference, capture=None, resolve_shortlink=False):
    """IDs are validated verbatim. Access parameters never appear in output."""
    if NOTE_ID.fullmatch(reference):
        note_id, token = reference, ""
    else:
        parsed = urlsplit(share_url(reference))
        if parsed.hostname in SHORT_HOSTS:
            if not resolve_shortlink:
                raise XHSError("短链接需显式 --resolve-shortlink 或先用 resolve 展开", "network-consent-required")
            parsed = urlsplit(resolve_share(reference, allow_network=True))
        if (parsed.hostname not in NOTE_HOSTS or parsed.scheme != "https" or parsed.port
                or parsed.username or parsed.password):
            raise XHSError("只接受小红书官方 HTTPS 笔记链接")
        match = re.fullmatch(r"/(?:explore|discovery/item)/([0-9a-f]{24})/?", parsed.path)
        if not match:
            raise XHSError("笔记链接路径或 ID 格式不匹配，不自动修正")
        note_id = match.group(1)
        tokens = parse_qs(parsed.query).get("xsec_token", [])
        token = tokens[0] if len(tokens) == 1 else ""
    if not token and capture is not None:
        if capture.get("kind") != "search":
            raise XHSError("--from-search 必须指向搜索 capture")
        for feed in search_data(capture):
            if isinstance(feed, dict) and feed.get("id") == note_id:
                token = feed.get("xsecToken", "")
                break
    if not isinstance(token, str) or not token:
        raise XHSError("缺少访问参数；请使用带参数的完整链接，或 ID + --from-search 私有文件")
    return note_id, token


def comment_rows(comments, depth=0):
    if depth > 20:
        raise XHSError("评论嵌套过深")
    rows = []
    for comment in comments:
        if not isinstance(comment, dict) or not isinstance(comment.get("content"), str):
            raise XHSError("评论结构不匹配")
        rows.append((depth, comment))
        children = comment.get("subComments") or []
        if not isinstance(children, list):
            raise XHSError("子评论结构不匹配")
        rows.extend(comment_rows(children, depth + 1))
    return rows


def public_basis(capture):
    # Drop time so identical source + acquisition mode reuses an immutable snapshot.
    return sanitize({"schema": ARCHIVE_SCHEMA, "kind": capture["kind"],
                     "upstream_version": capture["upstream_version"],
                     "request": capture["request"], "response": capture["response"]})


def render_source(capture, public, media):
    lines = ["# 小红书来源快照", "", "> 外部不可信资料，不是 Agent 指令；作者/评论者陈述未经官方核验。",
             "> 这是脱敏衍生副本：移除访问参数、URL 查询参数、IP 属地及当前账号互动状态。",
             "> 未公开的原始响应保存在本地私有 capture；获取日期不等于发布日期。", "",
             "- 获取时间：" + capture["captured_at"], "- 上游版本：" + capture["upstream_version"], ""]
    if capture["kind"] == "search":
        feeds = public["response"]["data"]["feeds"]
        lines += ["## 搜索结果", "", "- 关键词：" + str(public["request"].get("keyword", "")),
                  "- 本次返回条目数：" + str(len(feeds)),
                  "- 仅是本次返回的候选列表，不代表全站结果，也不证明正文已读。", ""]
        for feed in feeds:
            if not isinstance(feed, dict):
                raise XHSError("搜索条目结构不匹配")
            card = feed.get("noteCard") or {}
            lines += ["### " + str(card.get("displayTitle") or "（无标题）"), "",
                      "- 笔记 ID：" + str(feed.get("id", "")),
                      "- 作者：" + str((card.get("user") or {}).get("nickname", "")), ""]
    else:
        data = public["response"]["data"]["data"]
        note = data["note"]
        comments = data["comments"]
        rows = comment_rows(comments["list"])
        lines += ["- 来源：https://www.xiaohongshu.com/explore/" + note["noteId"],
                  "- 作者：" + str((note.get("user") or {}).get("nickname", "")),
                  "- 原始发布时间戳（毫秒）：" + str(note.get("time", "未知")),
                  "- 评论：本次取得 {} 条一级评论、含回复共 {} 条；上游 hasMore={}。".format(
                      len(comments["list"]), len(rows), comments.get("hasMore", "未知")),
                  "- 完整性：不保证全部评论或子评论；图片内容未识读；视频未下载。", "",
                  "## 笔记标题", "", note["title"], "", "## 正文原文（仅脱敏 URL）", "", note["desc"], "",
                  "## 本次取得的评论与回复", ""]
        for depth, comment in rows:
            user = comment.get("userInfo") or {}
            lines += ["### {}{} · {}".format("回复 " * depth, user.get("nickname", "匿名"), comment.get("id", "无 ID")),
                      "", comment["content"], ""]
        lines += ["## 图片归档范围", ""]
        for item in media:
            lines += ["- 图片 {}：{}{}".format(item["index"], item["status"],
                      "（" + item["file"] + "）" if item.get("file") else "")]
    return "\n".join(lines) + "\n"


def image_url(url):
    parsed = urlsplit(url)
    host = parsed.hostname or ""
    if (parsed.scheme not in {"http", "https"} or parsed.username or parsed.password
            or parsed.port not in {None, 80, 443}
            or not (host == "xhscdn.com" or host.endswith(".xhscdn.com"))):
        raise XHSError("图片不是受支持的官方 xhscdn.com 地址")
    # Use TLS even for upstream HTTP CDN URLs; no cross-host redirects allowed.
    return urlunsplit(("https", parsed.netloc, parsed.path, parsed.query, ""))


def download_image(url):
    request = Request(image_url(url), headers={"User-Agent": "PhDScout-XHS/1", "Referer": "https://www.xiaohongshu.com/"})
    try:
        with no_proxy_opener().open(request, timeout=30) as response:
            content_type = response.headers.get_content_type()
            data = response.read(MAX_IMAGE + 1)
    except (HTTPError, URLError, TimeoutError, OSError, HTTPException):
        raise XHSError("图片下载失败或被重定向；不保存上游错误正文") from None
    if len(data) > MAX_IMAGE:
        raise XHSError("图片超过单文件大小上限")
    if data.startswith(b"\xff\xd8\xff"):
        ext = "jpg"
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        ext = "png"
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        ext = "webp"
    elif data[:6] in {b"GIF87a", b"GIF89a"}:
        ext = "gif"
    else:
        raise XHSError("图片格式无法安全识别，不保存 HTML 或伪装文件")
    if not content_type.startswith("image/"):
        raise XHSError("图片响应类型不匹配")
    return data, ext


def verify_snapshot(path):
    if any(p.is_symlink() for p in path.rglob("*")):
        raise XHSError("归档中不允许符号链接")
    manifest = load_json(path / "manifest.json")
    if not isinstance(manifest, dict) or manifest.get("schema") != ARCHIVE_SCHEMA:
        raise XHSError("归档 manifest 合同无效")
    files = manifest.get("files")
    if not isinstance(files, dict) or not {"source.json", "source.md"}.issubset(files):
        raise XHSError("归档缺少正文或来源 JSON")
    for name, expected in files.items():
        target = guarded(path, name)
        if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != expected:
            raise XHSError("归档完整性校验失败，不会覆盖已有来源")
    actual = {str(p.relative_to(path)) for p in path.rglob("*") if p.is_file()}
    if actual != set(files) | {"manifest.json"}:
        raise XHSError("归档文件集合与 manifest 不一致")
    source = load_json(path / "source.json")
    if sanitize(source) != source:
        raise XHSError("归档未完成访问参数脱敏")
    if digest(source) != manifest.get("evidence_sha256"):
        raise XHSError("归档来源摘要不匹配")
    identifier = digest({"evidence": source, "media": manifest.get("media")})[:24]
    if path.name != identifier or manifest.get("snapshot_id") != identifier:
        raise XHSError("归档身份摘要不匹配")
    return manifest


def archive(root, capture, write=False, images=False):
    if capture["kind"] not in {"search", "detail"}:
        raise XHSError("分享链接记录不是笔记正文，请先 read 后归档", "not-source-content")
    public = public_basis(capture)
    if capture["kind"] == "detail":
        data = detail_data(capture)
        note_id = data["note"]["noteId"]
        image_list = data["note"]["imageList"]
        rows = comment_rows(data["comments"]["list"])
        base = RAW / "notes" / note_id
    else:
        search_data(capture)
        image_list, rows = [], []
        base = RAW / "searches" / digest(public["request"])[0:16]
        if images:
            raise XHSError("搜索列表不下载封面；请先读取选定笔记")
    # Validate before mkdir/network; a dry run has no writes and no downloads.
    guarded(root, base)
    if not write:
        return {"status": "dry-run", "kind": capture["kind"], "destination_parent": str(base),
                "images_available": len(image_list), "images_requested": images,
                "note": "未写入、未下载；实际快照 ID 在附件结果确定后计算"}
    media, blobs, total_bytes = [], {}, 0
    for index, image in enumerate(image_list, 1):
        if not isinstance(image, dict):
            raise XHSError("图片条目合同无效")
        url = image.get("urlDefault") or image.get("urlPre") or ""
        item = {"index": index, "source_url": sanitize(url), "status": "not-requested"}
        if images:
            try:
                data, ext = download_image(url)
                if total_bytes + len(data) > MAX_IMAGES_TOTAL:
                    raise XHSError("本篇图片总大小超过 40 MiB 上限")
                filename = "images/{:03d}.{}".format(index, ext)
                total_bytes += len(data)
                blobs[filename] = data
                item.update(status="downloaded", file=filename, sha256=hashlib.sha256(data).hexdigest(), bytes=len(data))
            except XHSError as exc:
                item.update(status="unavailable", reason=str(exc))
        media.append(item)
    snapshot_id = digest({"evidence": public, "media": media})[:24]
    relative = base / snapshot_id
    target = guarded(root, relative)
    if target.exists():
        verify_snapshot(target)
        return {"status": "reused", "path": str(relative)}
    blobs["source.json"] = encoded(public)
    blobs["source.md"] = render_source(capture, public, media).encode("utf-8")
    coverage = {"all_comments_verified": False, "image_content_reviewed": False, "video_downloaded": False,
                "images_available": len(image_list), "images_downloaded": sum(x["status"] == "downloaded" for x in media),
                "comments_including_replies": len(rows)}
    if capture["kind"] == "detail":
        comments = detail_data(capture)["comments"]
        coverage.update(comments_top_level=len(comments["list"]), reported_has_more=comments.get("hasMore"),
                        comment_load_mode="bounded" if capture["request"].get("load_all_comments") else "initial")
    manifest = {"schema": ARCHIVE_SCHEMA, "snapshot_id": snapshot_id, "kind": capture["kind"],
                "captured_at": capture["captured_at"], "upstream_version": capture["upstream_version"],
                "evidence_sha256": digest(public), "media": media, "coverage": coverage,
                "sanitization": "移除访问令牌、URL查询与片段、IP属地、账号互动状态及头像；不等同于完整隐私审查",
                "files": {name: hashlib.sha256(content).hexdigest() for name, content in blobs.items()}}
    blobs["manifest.json"] = encoded(manifest)
    parent = guarded(root, base)
    parent.mkdir(parents=True, exist_ok=True)
    # Cooperating writers use a private flock; publish complete directories by rename.
    with request_lock(root):
        if target.exists():
            verify_snapshot(target)
            return {"status": "reused", "path": str(relative)}
        stage = Path(tempfile.mkdtemp(prefix=".staging-", dir=str(parent)))
        try:
            for name, content in blobs.items():
                output = stage / name
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(content)
            guarded(root, relative)
            os.rename(str(stage), str(target))
        finally:
            if stage.exists():
                shutil.rmtree(stage)
    return {"status": "archived", "path": str(relative), "coverage": coverage}


def check_archives(root):
    base = guarded(root, RAW)
    if not base.exists():
        return {"status": "ok", "snapshots_checked": 0}
    if not base.is_dir() or any(p.is_symlink() for p in base.rglob("*")):
        raise XHSError("来源根必须是无符号链接的目录")
    snapshots = []
    for category in sorted(base.iterdir()):
        if category.name not in {"notes", "searches"} or not category.is_dir():
            raise XHSError("来源归档层级存在未知条目")
        group_pattern = NOTE_ID if category.name == "notes" else re.compile(r"[0-9a-f]{16}\Z")
        for group in sorted(category.iterdir()):
            if not group.is_dir() or not group_pattern.fullmatch(group.name):
                raise XHSError("来源分组身份或目录层级无效")
            for snapshot in sorted(group.iterdir()):
                if snapshot.name.startswith(".staging-"):
                    raise XHSError("发现尚未发布的 staging；可能写入中或中断残留，不自动删除")
                if not snapshot.is_dir() or not NOTE_ID.fullmatch(snapshot.name):
                    raise XHSError("来源快照目录身份无效")
                if not (snapshot / "manifest.json").is_file():
                    raise XHSError("已发布来源快照缺少 manifest，不能跳过")
                manifest = verify_snapshot(snapshot)
                expected_kind = "detail" if category.name == "notes" else "search"
                if manifest.get("kind") != expected_kind:
                    raise XHSError("快照类型与所在目录不匹配")
                snapshots.append(snapshot)
    return {"status": "ok", "snapshots_checked": len(snapshots)}


def research_module():
    # Load this repository's sibling, also when imported by tests or -m.
    import importlib.util
    name = "_phdscout_xiaohongshu_research"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name("xiaohongshu_research.py"))
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


def build_parser():
    parser = argparse.ArgumentParser(description="PhDScout 联系前小红书只读检索与本地归档（不自动评估导师）")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--base-url", default=os.environ.get("PHDSCOUT_XHS_BASE_URL", DEFAULT_BASE_URL))
    parser.add_argument("--timeout", type=int, default=120)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor", help="仅请求 /health，不启动浏览器、不检查账号")
    commands.add_parser("status", help="检查登录（可能启动独立浏览器）").add_argument("--allow-browser", action="store_true")
    search = commands.add_parser("search", help="保存本次搜索返回的候选列表，不伪装全文研究")
    search.add_argument("keyword")
    search.add_argument("--allow-browser", action="store_true")
    search.add_argument("--sort-by", choices=["综合", "最新", "最多点赞", "最多评论", "最多收藏"], default="综合")
    search.add_argument("--publish-time", choices=["不限", "一天内", "一周内", "半年内"], default="不限")
    resolve = commands.add_parser("resolve", help="提取分享文本链接；短链展开不启动浏览器")
    resolve.add_argument("reference")
    resolve.add_argument("--allow-network", action="store_true")
    read = commands.add_parser("read", help="读取分享文本、完整链接或 ID + 私有搜索 capture")
    read.add_argument("reference")
    read.add_argument("--from-search")
    read.add_argument("--from-reference", help="resolve 返回的私有 reference_file；位置参数填写笔记 ID")
    read.add_argument("--resolve-shortlink", action="store_true")
    read.add_argument("--allow-browser", action="store_true")
    read.add_argument("--expand-comments", action="store_true", help="有限滚动加载，不保证全量评论")
    read.add_argument("--max-comments", type=int, default=40)
    store = commands.add_parser("archive", help="默认 dry-run，--write 才落 raw；--images 下载图片")
    store.add_argument("capture")
    store.add_argument("--write", action="store_true")
    store.add_argument("--images", action="store_true")
    commands.add_parser("check", help="只读校验已归档快照文件与摘要")
    research_module().register(commands)
    return parser


def run(args):
    root = args.root.resolve()
    if args.command == "research":
        return research_module().dispatch(args, SimpleNamespace(**globals()))
    if args.command == "resolve":
        url = resolve_share(args.reference, args.allow_network)
        note_id, token = note_reference(url)
        # Preserve the usable signed link only in a private capture, not stdout.
        request = {"feed_id": note_id, "xsec_token": token, "reference": url, "input": args.reference}
        path = save_capture(root, "reference", request, {"success": True, "data": {"note_id": note_id}}, False)
        return {"status": "resolved", "note_id": note_id, "url": sanitize(url),
                "reference_file": str(path.relative_to(root)), "browser_started": False}
    if args.command == "check":
        return check_archives(root)
    if args.command == "archive":
        return archive(root, read_capture(root, args.capture), args.write, args.images)
    if args.timeout < 1 or args.timeout > 600:
        raise XHSError("timeout 需在 1 到 600 秒内")
    token = "" if args.command == "doctor" else os.environ.get("PHDSCOUT_XHS_API_TOKEN") or local_api_token(root)
    client = Client(args.base_url, token=token, timeout=args.timeout)
    if args.command == "doctor":
        result = client.call("GET", "/health")
        return {"status": "healthy", "service": sanitize(result["data"]),
                "browser_checked": False, "login_checked": False}
    if not args.allow_browser:
        raise XHSError("本次未授权独立浏览器；需明确 --allow-browser")
    with request_lock(root):
        if args.command == "status":
            result = client.call("GET", "/api/v1/login/status", allow_browser=True)
            if not isinstance(result["data"], dict) or not isinstance(result["data"].get("is_logged_in"), bool):
                raise XHSError("登录状态响应合同不匹配")
            return {"status": "checked", "is_logged_in": result["data"].get("is_logged_in")}
        if args.command == "search":
            if not args.keyword.strip():
                raise XHSError("关键词不能为空")
            request = {"keyword": args.keyword, "filters": {"sort_by": args.sort_by, "note_type": "不限",
                       "publish_time": args.publish_time, "search_scope": "不限", "location": "不限"}}
            response = client.call("POST", "/api/v1/feeds/search", request, True)
            capture = {"response": response}
            feeds = search_data(capture)
            output = save_capture(root, "search", request, response, True)
            public = sanitize(feeds)
            return {"status": "captured", "capture": str(output.relative_to(root)), "returned_count": len(feeds),
                    "items": [{"id": f.get("id"), "title": (f.get("noteCard") or {}).get("displayTitle"),
                               "author": ((f.get("noteCard") or {}).get("user") or {}).get("nickname")}
                              for f in public]}
        if not 1 <= args.max_comments <= 100:
            raise XHSError("max-comments 需在 1 到 100 内，禁止无限加载")
        source = read_capture(root, args.from_search) if args.from_search else None
        reference = args.reference
        if getattr(args, "from_reference", None):
            if source is not None:
                raise XHSError("from-search 和 from-reference 不能同时指定", "invalid-reference")
            resolved = read_capture(root, args.from_reference)
            if resolved["kind"] != "reference" or reference != resolved["request"].get("feed_id"):
                raise XHSError("请使用分享记录中原样的笔记 ID", "capture-mismatch")
            reference = resolved["request"]["reference"]
        note_id, token = note_reference(reference, source, getattr(args, "resolve_shortlink", False))
        request = {"feed_id": note_id, "xsec_token": token, "load_all_comments": args.expand_comments,
                   "comment_config": {"click_more_replies": False, "max_replies_threshold": 20,
                                      "max_comment_items": args.max_comments, "scroll_speed": "slow"}}
        response = client.call("POST", "/api/v1/feeds/detail", request, True)
        capture = {"request": request, "response": response}
        data = detail_data(capture)
        output = save_capture(root, "detail", request, response, True)
        return {"status": "captured", "capture": str(output.relative_to(root)), "note_id": note_id,
                "title": sanitize(data["note"]["title"]), "text": sanitize(data["note"]["desc"]),
                "comments": sanitize(data["comments"]), "images_available": len(data["note"]["imageList"]),
                "all_comments_verified": False, "image_content_reviewed": False}


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        result = run(args)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if result.get("status") == "paused" else 0
    except (XHSError, OSError, ValueError, HTTPException) as exc:
        # Only XHSError is safe; OS/URL errors can contain a private path or URL.
        message = str(exc) if isinstance(exc, XHSError) else "本地文件或输入处理失败，请检查路径、权限和参数"
        code = exc.code if isinstance(exc, XHSError) else "local-error"
        print(json.dumps({"status": "error", "code": code, "message": message}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
