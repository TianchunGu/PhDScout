"""Offline contract tests. All notes, tokens and images here are synthetic fixtures.

These tests never contact Xiaohongshu or launch a browser. Temporary repositories
live in the configured scratch directory, never in the actual raw/wiki tree.
"""
from __future__ import annotations

import argparse
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location("phdscout_xiaohongshu", Path(__file__).resolve().parents[1] / "xiaohongshu.py")
assert SPEC and SPEC.loader
X = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(X)
ID = "0123456789abcdef01234567"
TOKEN = "SYNTHETIC-ACCESS-PARAMETER-NOT-A-REAL-TOKEN"


def fixture():
    return {
        "schema": X.CAPTURE_SCHEMA, "kind": "detail", "captured_at": "2026-10-17T01:00:00+00:00",
        "upstream_version": X.UPSTREAM_VERSION, "browser_authorized": True,
        "request": {"feed_id": ID, "xsec_token": TOKEN, "load_all_comments": False,
                    "comment_config": {"click_more_replies": False, "max_comment_items": 40}},
        "response": {"success": True, "data": {"feed_id": ID, "data": {
            "note": {"noteId": ID, "xsecToken": TOKEN, "title": "合成测试标题，不是真实考情",
                     "desc": "合成正文\n第二行。https://www.xiaohongshu.com/explore/" + ID + "?xsec_token=" + TOKEN,
                     "time": 1234567890000, "type": "normal", "ipLocation": "合成属地",
                     "user": {"userId": "synthetic-author", "nickname": "合成作者", "avatar": "https://example.com/a"},
                     "interactInfo": {"liked": True, "collected": False, "likedCount": "12", "commentCount": "9"},
                     "imageList": [{"urlDefault": "http://sns-webpic-qc.xhscdn.com/synthetic/image?sign=" + TOKEN}]},
            "comments": {"list": [{"id": "synthetic-comment", "content": "合成一级评论", "subCommentCount": "1",
                                    "userInfo": {"nickname": "合成评论者"},
                                    "subComments": [{"id": "synthetic-reply", "content": "合成回复"}]}],
                         "cursor": "synthetic-cursor", "hasMore": True}}}},
    }


def search_fixture():
    note = fixture()
    note.update(kind="search", request={"keyword": "合成测试关键词", "filters": {"sort_by": "综合"}})
    note["response"] = {"success": True, "data": {"feeds": [{"id": ID, "modelType": "note", "xsecToken": TOKEN,
        "noteCard": {"displayTitle": "合成搜索标题", "user": {"nickname": "合成作者"}}}], "count": 1}}
    return note


class TempRepo(unittest.TestCase):
    def setUp(self):
        scratch = Path(os.environ.get("BH_AGENT_WORKSPACE", os.environ.get("TMPDIR", tempfile.gettempdir())))
        scratch.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix="xhs-test-", dir=str(scratch))
        self.root = Path(self.temp.name).resolve()

    def tearDown(self):
        self.temp.cleanup()

    def advisor(self):
        path = self.root / "03-Advisors/合成大学-合成导师.md"
        path.parent.mkdir(exist_ok=True)
        if not path.exists():
            path.write_text("---\ntype: advisor\n---\n# 合成导师（仅测试）\n")
        return str(path.relative_to(self.root))

    def capture(self, data=None):
        data = deepcopy(data or fixture())
        directory = X.private_dir(self.root, "captures")
        path = directory / "synthetic.json"
        path.write_bytes(X.encoded(data))
        return path


class ArchiveTests(TempRepo):
    def test_dry_run_writes_nothing_and_downloads_nothing(self):
        with patch.object(X, "download_image", side_effect=AssertionError("no network")):
            result = X.archive(self.root, fixture(), images=True)
        self.assertEqual(result["status"], "dry-run")
        self.assertEqual(list(self.root.iterdir()), [])

    def test_raw_secrets_removed_body_and_comments_preserved(self):
        result = X.archive(self.root, fixture(), write=True)
        target = self.root / result["path"]
        text = (target / "source.md").read_text()
        all_bytes = b"".join(p.read_bytes() for p in target.rglob("*") if p.is_file())
        self.assertNotIn(TOKEN.encode(), all_bytes)
        self.assertNotIn(b"xsecToken", all_bytes)
        self.assertIn("第二行", text)
        self.assertIn("合成一级评论", text)
        self.assertIn("合成回复", text)
        self.assertIn("未经官方核验", text)
        manifest = X.verify_snapshot(target)
        self.assertEqual(manifest["coverage"]["comments_including_replies"], 2)
        self.assertEqual(manifest["coverage"]["comments_top_level"], 1)
        self.assertFalse(manifest["coverage"]["all_comments_verified"])
        self.assertFalse(manifest["coverage"]["image_content_reviewed"])
        self.assertEqual(X.check_archives(self.root)["snapshots_checked"], 1)

    def test_same_evidence_deduplicates_despite_capture_time(self):
        first = X.archive(self.root, fixture(), True)
        path = self.root / first["path"]
        before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in path.iterdir()}
        later = fixture()
        later["captured_at"] = "2026-10-18T01:00:00+00:00"
        second = X.archive(self.root, later, True)
        self.assertEqual(first["path"], second["path"])
        self.assertEqual(second["status"], "reused")
        self.assertEqual(before, {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in path.iterdir()})

    def test_changed_source_appends_and_preserves_original(self):
        one = X.archive(self.root, fixture(), True)
        changed = fixture()
        changed["response"]["data"]["data"]["note"]["desc"] += "\n新增合成内容"
        two = X.archive(self.root, changed, True)
        self.assertNotEqual(one["path"], two["path"])
        self.assertEqual(X.check_archives(self.root)["snapshots_checked"], 2)

    def test_tampered_archive_is_never_overwritten(self):
        result = X.archive(self.root, fixture(), True)
        target = self.root / result["path"] / "source.md"
        target.write_text("tampered")
        with self.assertRaises(X.XHSError):
            X.archive(self.root, fixture(), True)
        self.assertEqual(target.read_text(), "tampered")

    def test_extra_file_detected(self):
        result = X.archive(self.root, fixture(), True)
        (self.root / result["path"] / "extra.txt").write_text("extra")
        with self.assertRaises(X.XHSError):
            X.check_archives(self.root)

    def test_parent_symlink_rejected_before_write(self):
        (self.root / "raw").symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(X.XHSError):
            X.archive(self.root, fixture(), True)
        self.assertFalse((self.root / "社交平台").exists())

    def test_invalid_note_id_stops_without_raw(self):
        capture = fixture()
        capture["response"]["data"]["data"]["note"]["noteId"] = "../escape"
        with self.assertRaises(X.XHSError):
            X.archive(self.root, capture, True)
        self.assertFalse((self.root / "raw").exists())

    def test_missing_comment_scope_rejected(self):
        capture = fixture()
        del capture["response"]["data"]["data"]["comments"]
        with self.assertRaises(X.XHSError):
            X.archive(self.root, capture, True)

    def test_failed_response_rejected(self):
        capture = fixture()
        capture["response"]["success"] = False
        path = self.capture(capture)
        with self.assertRaises(X.XHSError):
            X.read_capture(self.root, path)

    def test_local_capture_only(self):
        outside = self.root / "outside.json"
        outside.write_bytes(X.encoded(fixture()))
        with self.assertRaises(X.XHSError):
            X.read_capture(self.root, outside)
        target = self.capture()
        self.assertEqual(X.read_capture(self.root, target)["kind"], "detail")

    def test_symlink_capture_rejected(self):
        path = self.capture()
        link = path.parent / "link.json"
        link.symlink_to(path)
        with self.assertRaises(X.XHSError):
            X.read_capture(self.root, link)

    def test_images_download_and_hash(self):
        image = b"\xff\xd8\xffsynthetic-image-only"
        with patch.object(X, "download_image", return_value=(image, "jpg")):
            result = X.archive(self.root, fixture(), True, True)
        target = self.root / result["path"]
        manifest = X.verify_snapshot(target)
        self.assertEqual((target / "images/001.jpg").read_bytes(), image)
        self.assertEqual(manifest["coverage"]["images_downloaded"], 1)
        self.assertEqual(manifest["media"][0]["sha256"], hashlib.sha256(image).hexdigest())

    def test_image_failure_is_explicit_and_later_retry_appends(self):
        with patch.object(X, "download_image", side_effect=X.XHSError("合成下载失败")):
            first = X.archive(self.root, fixture(), True, True)
        manifest = X.verify_snapshot(self.root / first["path"])
        self.assertEqual(manifest["media"][0]["status"], "unavailable")
        with patch.object(X, "download_image", return_value=(b"synthetic", "jpg")):
            second = X.archive(self.root, fixture(), True, True)
        self.assertNotEqual(first["path"], second["path"])

    def test_image_budget_is_enforced(self):
        capture = fixture()
        capture["response"]["data"]["data"]["note"]["imageList"] *= 2
        with patch.object(X, "MAX_IMAGES_TOTAL", 3), patch.object(X, "download_image", return_value=(b"12", "jpg")):
            result = X.archive(self.root, capture, True, True)
        manifest = X.verify_snapshot(self.root / result["path"])
        self.assertEqual(manifest["coverage"]["images_downloaded"], 1)
        self.assertEqual(manifest["media"][1]["status"], "unavailable")

    def test_search_archive_keeps_candidate_not_body_claim(self):
        result = X.archive(self.root, search_fixture(), True)
        text = (self.root / result["path"] / "source.md").read_text()
        self.assertIn("不证明正文已读", text)
        self.assertNotIn(TOKEN, text)
        with self.assertRaises(X.XHSError):
            X.archive(self.root, search_fixture(), True, True)

    def test_manifest_traversal_rejected(self):
        result = X.archive(self.root, fixture(), True)
        directory = self.root / result["path"]
        manifest = X.load_json(directory / "manifest.json")
        manifest["files"]["../../escape"] = "f" * 64
        (directory / "manifest.json").write_bytes(X.encoded(manifest))
        with self.assertRaises(X.XHSError):
            X.verify_snapshot(directory)

    def test_lock_serializes_agents(self):
        with X.request_lock(self.root):
            with self.assertRaises(X.XHSError):
                with X.request_lock(self.root):
                    pass

    def test_private_capture_mode(self):
        path = X.save_capture(self.root, "detail", fixture()["request"], fixture()["response"], True)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)


class ReferenceTests(unittest.TestCase):
    def test_id_plus_private_search(self):
        self.assertEqual(X.note_reference(ID, search_fixture()), (ID, TOKEN))

    def test_full_url_with_token(self):
        url = "https://www.xiaohongshu.com/explore/" + ID + "?xsec_token=" + TOKEN
        self.assertEqual(X.note_reference(url), (ID, TOKEN))

    def test_missing_token_or_malformed_id_not_repaired(self):
        for value in [ID, ID.upper(), " " + ID, "../" + ID, "https://evil.example/explore/" + ID]:
            with self.subTest(value=value), self.assertRaises(X.XHSError):
                X.note_reference(value)

    def test_shortlink_needs_manual_expansion(self):
        with self.assertRaisesRegex(X.XHSError, "短链接"):
            X.note_reference("https://xhslink.com/o/synthetic")

    def test_url_sanitizing_does_not_swallow_following_chinese_sentence(self):
        value = "链接 https://a.example/p?xsec_token=" + TOKEN + "。这是后续正文。"
        self.assertEqual(X.sanitize(value), "链接 https://a.example/p。这是后续正文。")

    def test_image_host_allowlist(self):
        for value in ["http://127.0.0.1/a", "https://evil.example/a", "https://xhscdn.com.evil.example/a", "file:///etc/passwd"]:
            with self.subTest(value=value), self.assertRaises(X.XHSError):
                X.image_url(value)
        self.assertEqual(X.image_url("http://sns.xhscdn.com/a"), "https://sns.xhscdn.com/a")

    def test_sanitize_nested_fields_and_body_urls(self):
        value = {"Cookie": "secret", "xsec_token": TOKEN, "child": [{"XsecToken": TOKEN, "likedCount": "1"}],
                 "desc": "body https://a.example/p?xsec_token=" + TOKEN}
        public = X.sanitize(value)
        self.assertEqual(public["child"], [{"likedCount": "1"}])
        self.assertNotIn(TOKEN, json.dumps(public))
        self.assertEqual(X.sanitize(public), public)


class HTTPTests(TempRepo):
    def setUp(self):
        super().setUp()
        self.requests = []
        test = self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                pass

            def handle_request(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length)) if length else None
                test.requests.append((self.command, self.path, body, self.headers.get("Authorization")))
                if self.path == "/health":
                    result = {"success": True, "data": {"status": "healthy", "service": "synthetic-offline-server"}}
                elif self.path == "/api/v1/login/status":
                    result = {"success": True, "data": {"is_logged_in": False}}
                elif self.path == "/api/v1/feeds/search":
                    result = search_fixture()["response"]
                elif self.path == "/api/v1/feeds/detail":
                    result = fixture()["response"]
                else:
                    self.send_response(302)
                    self.send_header("Location", "http://evil.example/")
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(X.encoded(result))
            do_GET = handle_request
            do_POST = handle_request
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = "http://127.0.0.1:" + str(self.server.server_port)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        super().tearDown()

    def cli(self, *args):
        out, error = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(error):
            code = X.main(["--root", str(self.root), "--base-url", self.url] + list(args))
        return code, out.getvalue(), error.getvalue()

    def test_doctor_only_health_no_private_writes(self):
        code, out, error = self.cli("doctor")
        self.assertEqual(code, 0, error)
        self.assertFalse(json.loads(out)["login_checked"])
        self.assertEqual([r[1] for r in self.requests], ["/health"])
        self.assertEqual(list(self.root.iterdir()), [])

    def test_browser_commands_require_explicit_consent_before_network(self):
        for args in [("status",), ("search", "合成关键词"), ("read", ID)]:
            code, _, error = self.cli(*args)
            self.assertEqual(code, 1)
            self.assertIn("未授权", error)
        self.assertEqual(self.requests, [])
        self.assertEqual(list(self.root.iterdir()), [])

    def test_write_endpoint_not_exposed(self):
        client = X.Client(self.url)
        for endpoint in ["/api/v1/publish", "/api/v1/feeds/comment", "/api/v1/feeds/like", "/mcp", "/api/v1/login/qrcode"]:
            with self.assertRaises(X.XHSError):
                client.call("POST", endpoint, {}, True)
        self.assertEqual(self.requests, [])

    def test_real_http_roundtrip_synthetic_search_read_archive(self):
        code, out, error = self.cli("search", "合成关键词", "--allow-browser")
        self.assertEqual(code, 0, error)
        search_path = json.loads(out)["capture"]
        self.assertNotIn(TOKEN, out)
        code, out, error = self.cli("read", ID, "--from-search", search_path, "--allow-browser", "--expand-comments", "--max-comments", "20")
        self.assertEqual(code, 0, error)
        detail = json.loads(out)
        self.assertNotIn(TOKEN, out)
        sent = self.requests[-1][2]
        self.assertEqual(sent["xsec_token"], TOKEN)
        self.assertTrue(sent["load_all_comments"])
        self.assertFalse(sent["comment_config"]["click_more_replies"])
        self.assertEqual(sent["comment_config"]["max_comment_items"], 20)
        code, out, error = self.cli("archive", detail["capture"], "--write")
        self.assertEqual(code, 0, error)
        self.assertEqual(json.loads(out)["status"], "archived")
        code, out, error = self.cli("check")
        self.assertEqual(code, 0, error)
        self.assertEqual(json.loads(out)["snapshots_checked"], 1)

    def test_api_token_only_in_authorization(self):
        client = X.Client(self.url, token="synthetic-api-secret")
        client.call("GET", "/api/v1/login/status", allow_browser=True)
        self.assertEqual(self.requests[-1][3], "Bearer synthetic-api-secret")
        client.call("GET", "/health")
        self.assertIsNone(self.requests[-1][3])

    def test_remote_base_urls_rejected(self):
        for url in ["http://evil.example:18060", "https://127.0.0.1:18060", "http://127.0.0.1:18060/evil", "http://a:b@127.0.0.1:18060"]:
            with self.subTest(url=url), self.assertRaises(X.XHSError):
                X.Client(url)

    def test_invalid_comment_limit_no_request(self):
        code, _, error = self.cli("read", ID, "--allow-browser", "--max-comments", "0")
        self.assertEqual(code, 1)
        self.assertIn("1 到 100", error)
        self.assertEqual(self.requests, [])

    def test_connection_failure_no_exception_leak(self):
        client = X.Client("http://127.0.0.1:1", timeout=1)
        with self.assertRaisesRegex(X.XHSError, "无法连接"):
            client.call("GET", "/health")


if __name__ == "__main__":
    unittest.main()
