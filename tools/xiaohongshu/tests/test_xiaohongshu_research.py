"""Share and task workflow tests. All platform responses and links are synthetic.

Only a local test HTTP server is contacted. No browser or real XHS account is used.
"""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from email.message import Message
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import subprocess
import sys
import threading
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

import test_xiaohongshu as F

X = F.X
R = X.research_module()
ID = F.ID
TOKEN = F.TOKEN
URL = "https://www.xiaohongshu.com/explore/" + ID + "?xsec_token=" + TOKEN


def redirect(url, target, code=302):
    headers = Message()
    headers["Location"] = target
    return HTTPError(url, code, "synthetic redirect", headers, io.BytesIO())


class TaskTests(F.TempRepo):
    def cli(self, *args):
        out, error = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(error):
            code = X.main(["--root", str(self.root)] + list(args))
        return code, json.loads(out.getvalue()) if out.getvalue() else {}, error.getvalue()

    def ok(self, *args):
        code, result, error = self.cli(*args)
        self.assertEqual(code, 0, error or result)
        self.assertNotIn(TOKEN, json.dumps(result))
        return result

    def init(self, *extras):
        return self.ok("research", "init", "synthetic", "--topic", "合成研究主题", "--region", "合成地域",
                       "--year", "2027", "--advisor", self.advisor(), "--purpose", "合成口碑检索", *(extras or ("--keyword", "合成关键词")))

    def discover(self):
        with patch.object(X.Client, "call", return_value=F.search_fixture()["response"]) as call:
            result = self.ok("research", "discover", "synthetic", "--allow-browser")
        self.assertEqual(call.call_count, 1)
        return result

    def select(self):
        return self.ok("research", "select", "synthetic", ID)

    def test_init_and_show_are_local_and_private(self):
        with patch.object(X.Client, "call", side_effect=AssertionError("no network")):
            result = self.init()
            result = self.ok("research", "show", "synthetic")
        self.assertEqual(result["status"], "discovery-pending")
        path = self.root / result["task_file"]
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertFalse((self.root / "raw").exists())
        self.assertFalse(result["knowledge_compiled"])

    def test_init_never_overwrites_existing_task(self):
        result = self.init()
        path = self.root / result["task_file"]
        before = path.read_bytes()
        code, _, error = self.cli("research", "init", "synthetic", "--topic", "不同主题", "--region", "x", "--year", "y", "--advisor", self.advisor(), "--purpose", "z", "--keyword", "x")
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(error)["code"], "task-exists")
        self.assertEqual(before, path.read_bytes())

    def test_advisor_target_is_existing_file_and_only_a_routing_hint(self):
        target = self.root / self.advisor()
        before = target.read_bytes()
        result = self.init("--keyword", "合成关键词")
        self.assertEqual(result["advisor"], str(target.relative_to(self.root)))
        self.assertEqual(target.read_bytes(), before)
        self.assertFalse(result["knowledge_compiled"])

    def test_nested_advisor_is_allowed_without_allowing_traversal(self):
        source = self.root / self.advisor()
        target = self.root / "03-Advisors" / "测试大学" / source.name
        target.parent.mkdir(parents=True)
        source.rename(target)
        relative = str(target.relative_to(self.root))
        self.assertEqual(R.advisor_target(self.root, relative, X), relative)
        with self.assertRaises(X.XHSError):
            R.advisor_target(self.root, "03-Advisors/../outside.md", X)

    def test_category_and_school_advisor_path_is_allowed(self):
        source = self.root / self.advisor()
        target = self.root / "03-Advisors" / "985高校" / "测试大学" / source.name
        target.parent.mkdir(parents=True)
        source.rename(target)
        relative = str(target.relative_to(self.root))
        self.assertEqual(R.advisor_target(self.root, relative, X), relative)
        with self.assertRaises(X.XHSError):
            R.advisor_target(self.root, "03-Advisors/985高校/../outside.md", X)

    def test_malformed_task_does_not_turn_into_a_traceback_or_network(self):
        result = self.init()
        path = self.root / result["task_file"]
        data = X.load_json(path)
        data["queries"][0]["state"] = "resolved"
        path.write_bytes(X.encoded(data))
        with patch.object(X.Client, "call", side_effect=AssertionError("no network")):
            code, _, error = self.cli("research", "discover", "synthetic", "--allow-browser")
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(error)["code"], "invalid-task")

    def test_task_ids_not_repaired_or_traversed(self):
        code, _, error = self.cli("research", "show", "../escape")
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(error)["code"], "invalid-task")
        self.assertEqual(list(self.root.iterdir()), [])

    def test_discover_requires_browser_consent_without_network(self):
        result = self.init()
        before = (self.root / result["task_file"]).read_bytes()
        with patch.object(X.Client, "call", side_effect=AssertionError("no network")):
            code, _, error = self.cli("research", "discover", "synthetic")
        self.assertEqual(code, 1)
        self.assertIn("未授权", error)
        self.assertEqual(before, (self.root / result["task_file"]).read_bytes())

    def test_discover_keeps_last_result_batch_and_deduplicates_notes(self):
        self.init("--keyword", "一", "--keyword", "二", "--keyword", "一")
        response = F.search_fixture()["response"]
        response["data"]["hasMore"] = False  # A nonempty final batch must still be kept.
        with patch.object(X.Client, "call", return_value=response) as call:
            # Use matching request keywords generated by core.run, not fixture request.
            result = self.ok("research", "discover", "synthetic", "--allow-browser")
        self.assertEqual(call.call_count, 2)
        self.assertEqual(result["counts"]["queries"], 2)
        self.assertEqual(result["counts"]["candidates"], 1)
        self.assertEqual(result["counts"]["selected"], 0)
        self.assertEqual(len(result["notes"][0]["origins"]), 2)
        self.assertFalse((self.root / "raw").exists())

    def test_repeated_discovery_does_not_repeat_search(self):
        self.init()
        self.discover()
        with patch.object(X.Client, "call", side_effect=AssertionError("no repeat search")):
            result = self.ok("research", "discover", "synthetic", "--allow-browser")
        self.assertEqual(result["counts"]["candidates"], 1)

    def test_run_without_write_is_pure_preview(self):
        result = self.init()
        path = self.root / result["task_file"]
        before = path.read_bytes()
        with patch.object(X.Client, "call", side_effect=AssertionError("no network")):
            preview = self.ok("research", "run", "synthetic")
        self.assertEqual(preview["status"], "dry-run")
        self.assertEqual(path.read_bytes(), before)
        self.assertFalse((self.root / "raw").exists())

    def test_selection_limit_is_atomic(self):
        self.init("--keyword", "合成关键词", "--max-notes", "1")
        response = F.search_fixture()["response"]
        extra = deepcopy(response["data"]["feeds"][0])
        extra["id"] = "abcdef0123456789abcdef01"
        response["data"]["feeds"].append(extra)
        with patch.object(X.Client, "call", return_value=response):
            self.ok("research", "discover", "synthetic", "--allow-browser")
        code, _, error = self.cli("research", "select", "synthetic", ID, extra["id"])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(error)["code"], "selection-limit")
        self.assertEqual(self.ok("research", "show", "synthetic")["counts"]["selected"], 0)

    def test_collection_does_not_read_unselected_notes(self):
        self.init()
        self.discover()
        with patch.object(X.Client, "call", side_effect=AssertionError("no unselected read")):
            result = self.ok("research", "run", "synthetic", "--write", "--allow-browser")
        self.assertEqual(result["status"], "needs-selection")
        self.assertEqual(result["counts"]["archived"], 0)
        self.assertEqual(X.check_archives(self.root)["snapshots_checked"], 1)  # search evidence only

    def test_finished_collection_resumes_without_network_or_raw_rewrites(self):
        self.init()
        self.discover()
        self.select()
        with patch.object(X.Client, "call", return_value=F.fixture()["response"]):
            first = self.ok("research", "run", "synthetic", "--write", "--allow-browser")
        self.assertEqual(first["status"], "collection-complete")
        before = {str(p): (p.read_bytes(), p.stat().st_mtime_ns) for p in (self.root / X.RAW).rglob("*") if p.is_file()}
        with patch.object(X.Client, "call", side_effect=AssertionError("no repeat read")):
            second = self.ok("research", "run", "synthetic", "--write", "--allow-browser")
        after = {str(p): (p.read_bytes(), p.stat().st_mtime_ns) for p in (self.root / X.RAW).rglob("*") if p.is_file()}
        self.assertEqual(before, after)
        self.assertEqual(second["counts"]["archived"], 1)
        self.assertFalse(second["notes"][0]["coverage"]["image_content_reviewed"])
        self.assertFalse(second["knowledge_compiled"])

    def test_resume_after_detail_checkpoint_does_not_refetch(self):
        self.init()
        self.discover()
        self.select()
        original = R.record_capture
        def checkpoint_then_interrupt(root, task, entry, capture_path, core):
            original(root, task, entry, capture_path, core)
            raise KeyboardInterrupt("synthetic interruption after persisted detail")
        with patch.object(X.Client, "call", return_value=F.fixture()["response"]), patch.object(R, "record_capture", side_effect=checkpoint_then_interrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.cli("research", "run", "synthetic", "--write", "--allow-browser")
        self.assertEqual(self.ok("research", "show", "synthetic")["notes"][0]["state"], "captured")
        with patch.object(X.Client, "call", side_effect=AssertionError("must reuse captured detail")):
            result = self.ok("research", "run", "synthetic", "--write", "--allow-browser")
        self.assertEqual(result["status"], "collection-complete")

    def test_failures_pause_and_require_explicit_retry(self):
        self.init()
        self.discover()
        self.select()
        with patch.object(X.Client, "call", side_effect=X.XHSError("合成限流，不是真实平台响应", "rate-limited")):
            code, result, error = self.cli("research", "run", "synthetic", "--write", "--allow-browser")
        self.assertEqual(code, 1, error)
        self.assertEqual(result["status"], "paused")
        self.assertEqual(result["notes"][0]["error"]["code"], "rate-limited")
        with patch.object(X.Client, "call", side_effect=AssertionError("no implicit retry")):
            code, result, _ = self.cli("research", "run", "synthetic", "--write", "--allow-browser")
        self.assertEqual(code, 1)
        with patch.object(X.Client, "call", return_value=F.fixture()["response"]):
            result = self.ok("research", "run", "synthetic", "--write", "--allow-browser", "--retry-errors")
        self.assertEqual(result["status"], "collection-complete")

    def test_skip_is_explicit_and_keeps_reason(self):
        self.init()
        self.discover()
        self.select()
        result = self.ok("research", "skip", "synthetic", ID, "--reason", "合成年份不符合")
        self.assertEqual(result["counts"]["selected"], 0)
        self.assertEqual(result["counts"]["skipped"], 1)
        self.assertEqual(result["notes"][0]["skip_reason"], "合成年份不符合")

    def test_corrupted_checkpoint_is_not_hidden_by_refetch(self):
        result = self.init()
        discovered = self.discover()
        path = self.root / discovered["queries"][0]["capture"]
        path.write_bytes(path.read_bytes() + b"\n")
        with patch.object(X.Client, "call", side_effect=AssertionError("no refetch")):
            code, result, _ = self.cli("research", "discover", "synthetic", "--allow-browser")
        self.assertEqual(code, 1)
        self.assertEqual(result["queries"][0]["error"]["code"], "capture-changed")

    def test_http_and_transport_errors_have_machine_readable_categories(self):
        for status, expected in [(401, "auth-required"), (403, "access-denied"), (404, "not-found"),
                                 (429, "rate-limited"), (500, "backend-error")]:
            with self.subTest(status=status):
                opener = Mock()
                opener.open.side_effect = HTTPError("http://127.0.0.1:18060/health", status, "synthetic", Message(), io.BytesIO())
                with patch.object(X, "no_proxy_opener", return_value=opener), self.assertRaises(X.XHSError) as caught:
                    X.Client().call("GET", "/health")
                self.assertEqual(caught.exception.code, expected)
        opener = Mock()
        opener.open.side_effect = TimeoutError("synthetic timeout")
        with patch.object(X, "no_proxy_opener", return_value=opener), self.assertRaises(X.XHSError) as caught:
            X.Client().call("GET", "/health")
        self.assertEqual(caught.exception.code, "transport-error")

    def test_task_lock_rejects_second_writer(self):
        self.init()
        with R.task_lock(self.root, "synthetic", X):
            code, _, error = self.cli("research", "select", "synthetic", ID)
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(error)["code"], "task-busy")

    def test_full_share_text_and_chinese_punctuation(self):
        self.assertEqual(X.note_reference("8 合成标题，复制打开（" + URL + "）。"), (ID, TOKEN))
        with self.assertRaises(X.XHSError):
            X.share_url(URL + " " + URL)

    def test_shortlink_requires_network_permission(self):
        with patch.object(X, "no_proxy_opener", side_effect=AssertionError("no network")):
            with self.assertRaises(X.XHSError) as caught:
                X.resolve_share("复制 https://xhslink.com/o/synthetic。")
        self.assertEqual(caught.exception.code, "network-consent-required")

    def test_shortlink_follows_once_without_credentials_or_final_page_request(self):
        opener = Mock()
        opener.open.side_effect = redirect("https://xhslink.com/o/synthetic", URL)
        with patch.object(X, "no_proxy_opener", return_value=opener):
            resolved = self.ok("resolve", "复制 https://xhslink.com/o/synthetic。", "--allow-network")
        self.assertEqual(opener.open.call_count, 1)
        request = opener.open.call_args.args[0]
        self.assertIsNone(request.get_header("Cookie"))
        self.assertIsNone(request.get_header("Authorization"))
        self.assertEqual(resolved["note_id"], ID)
        self.assertNotIn(TOKEN, json.dumps(resolved))
        capture = X.read_capture(self.root, resolved["reference_file"])
        self.assertEqual(capture["kind"], "reference")
        with self.assertRaises(X.XHSError):
            X.archive(self.root, capture, True)
        with patch.object(X.Client, "call", return_value=F.fixture()["response"]):
            result = self.ok("read", ID, "--from-reference", resolved["reference_file"], "--allow-browser")
        self.assertEqual(result["note_id"], ID)

    def test_shortlink_rejects_nonofficial_redirect(self):
        opener = Mock()
        opener.open.side_effect = redirect("https://xhslink.com/o/synthetic", "http://127.0.0.1/internal")
        with patch.object(X, "no_proxy_opener", return_value=opener), self.assertRaises(X.XHSError):
            X.resolve_share("https://xhslink.com/o/synthetic", True)
        self.assertEqual(opener.open.call_count, 1)

    def test_shortlink_loop_is_finite(self):
        opener = Mock()
        opener.open.side_effect = redirect("https://xhslink.com/o/synthetic", "https://xhslink.com/o/synthetic")
        with patch.object(X, "no_proxy_opener", return_value=opener), self.assertRaises(X.XHSError) as caught:
            X.resolve_share("https://xhslink.com/o/synthetic", True)
        self.assertEqual(caught.exception.code, "redirect-limit")
        self.assertEqual(opener.open.call_count, 1)

    def test_link_tasks_resolve_without_search_and_still_require_selection(self):
        self.init("--link", "合成分享 " + URL + "。")
        with patch.object(X.Client, "call", side_effect=AssertionError("no browser API for full link")):
            result = self.ok("research", "discover", "synthetic", "--allow-browser")
        self.assertEqual(result["counts"]["candidates"], 1)
        self.assertEqual(result["counts"]["selected"], 0)


class ProcessResumeTest(F.TempRepo):
    def test_new_cli_process_resumes_persisted_task_using_local_http(self):
        calls = []
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                pass
            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length", "0")))
                calls.append(self.path)
                data = F.search_fixture()["response"] if self.path.endswith("search") else F.fixture()["response"]
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(X.encoded(data))
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        def invoke(*args):
            command = [sys.executable, str(Path(X.__file__)), "--root", str(self.root), "--base-url", "http://127.0.0.1:" + str(server.server_port)] + list(args)
            result = subprocess.run(command, capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            self.assertNotIn(TOKEN, result.stdout)
            return json.loads(result.stdout)
        try:
            invoke("research", "init", "process-test", "--topic", "合成", "--region", "合成", "--year", "2027", "--advisor", self.advisor(), "--purpose", "合成", "--keyword", "合成关键词")
            invoke("research", "discover", "process-test", "--allow-browser")
            invoke("research", "select", "process-test", ID)
            first = invoke("research", "run", "process-test", "--write", "--allow-browser")
            second = invoke("research", "run", "process-test", "--write", "--allow-browser")
            self.assertEqual(first["status"], "collection-complete")
            self.assertEqual(second["counts"]["archived"], 1)
            self.assertEqual(calls, ["/api/v1/feeds/search", "/api/v1/feeds/detail"])
            self.assertEqual(X.check_archives(self.root)["snapshots_checked"], 2)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__":
    unittest.main()
