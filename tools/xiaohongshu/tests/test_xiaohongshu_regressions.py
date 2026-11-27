"""Independent-review regressions; all inputs are synthetic, no real platform IO."""
from contextlib import redirect_stderr, redirect_stdout
from http.client import BadStatusLine, IncompleteRead
import hashlib
import io
import json
import unittest
from unittest.mock import MagicMock, Mock, patch

from test_xiaohongshu import ID, TOKEN, TempRepo, X, fixture, search_fixture


class ReviewRegressions(TempRepo):
    def cli(self, *args):
        out, error = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(error):
            code = X.main(["--root", str(self.root)] + list(args))
        return code, out.getvalue(), error.getvalue()

    def test_protocol_case_variants_are_sanitized(self):
        for scheme in ["https", "HTTPS", "hTtPs", "HTTP", "hTtP"]:
            with self.subTest(scheme=scheme):
                text = scheme + "://www.xiaohongshu.com/explore/" + ID + "?xsec_token=" + TOKEN
                self.assertNotIn(TOKEN, X.sanitize(text))

    def test_uppercase_url_cannot_leak_through_read_or_both_source_files(self):
        search_path = self.capture(search_fixture())
        response = fixture()["response"]
        response["data"]["data"]["note"]["desc"] = "HTTPS://www.xiaohongshu.com/explore/" + ID + "?xsec_token=" + TOKEN
        with patch.object(X.Client, "call", return_value=response):
            code, output, error = self.cli("read", ID, "--from-search", str(search_path), "--allow-browser")
        self.assertEqual(code, 0, error)
        self.assertNotIn(TOKEN, output)
        captured = json.loads(output)["capture"]
        code, output, error = self.cli("archive", captured, "--write")
        self.assertEqual(code, 0, error)
        directory = self.root / json.loads(output)["path"]
        for name in ["source.json", "source.md", "manifest.json"]:
            self.assertNotIn(TOKEN, (directory / name).read_text())
        X.verify_snapshot(directory)

    def test_legacy_uppercase_secret_archive_is_rejected(self):
        result = X.archive(self.root, fixture(), True)
        directory = self.root / result["path"]
        source = X.load_json(directory / "source.json")
        source["response"]["data"]["data"]["note"]["desc"] = "HTTPS://www.xiaohongshu.com/explore/" + ID + "?xsec_token=" + TOKEN
        data = X.encoded(source)
        (directory / "source.json").write_bytes(data)
        manifest = X.load_json(directory / "manifest.json")
        manifest["files"]["source.json"] = hashlib.sha256(data).hexdigest()
        (directory / "manifest.json").write_bytes(X.encoded(manifest))
        with self.assertRaisesRegex(X.XHSError, "脱敏"):
            X.verify_snapshot(directory)

    def test_missing_manifest_is_not_silently_skipped(self):
        result = X.archive(self.root, fixture(), True)
        (self.root / result["path"] / "manifest.json").unlink()
        with self.assertRaisesRegex(X.XHSError, "缺少 manifest"):
            X.check_archives(self.root)

    def test_staging_is_reported_and_preserved(self):
        stage = self.root / X.RAW / "notes" / ID / ".staging-synthetic"
        stage.mkdir(parents=True)
        (stage / "source.md").write_text("synthetic partial source")
        with self.assertRaisesRegex(X.XHSError, "staging"):
            X.check_archives(self.root)
        self.assertTrue((stage / "source.md").is_file())

    def test_bad_http_status_does_not_escape_or_disclose_exception(self):
        opener = Mock()
        opener.open.side_effect = BadStatusLine(TOKEN)
        with patch.object(X, "no_proxy_opener", return_value=opener):
            code, output, error = self.cli("doctor")
        self.assertEqual(code, 1)
        self.assertEqual(output, "")
        self.assertEqual(json.loads(error)["status"], "error")
        self.assertNotIn(TOKEN, error)
        self.assertNotIn("Traceback", error)

    def test_truncated_http_read_has_safe_error(self):
        opener = MagicMock()
        opener.open.return_value.__enter__.return_value.read.side_effect = IncompleteRead(TOKEN.encode())
        with patch.object(X, "no_proxy_opener", return_value=opener):
            code, _, error = self.cli("doctor")
        self.assertEqual(code, 1)
        self.assertNotIn(TOKEN, error)
        self.assertEqual(json.loads(error)["status"], "error")

    def test_image_protocol_error_becomes_unavailable_without_token(self):
        opener = Mock()
        opener.open.side_effect = BadStatusLine(TOKEN)
        with patch.object(X, "no_proxy_opener", return_value=opener):
            result = X.archive(self.root, fixture(), True, True)
        directory = self.root / result["path"]
        manifest = X.verify_snapshot(directory)
        self.assertEqual(manifest["media"][0]["status"], "unavailable")
        for path in directory.iterdir():
            self.assertNotIn(TOKEN, path.read_text())

    def test_malformed_search_entries_are_not_dropped_from_declared_count(self):
        capture = search_fixture()
        capture["response"]["data"]["feeds"].append(None)
        with self.assertRaisesRegex(X.XHSError, "不静默跳过"):
            X.search_data(capture)

    def test_malformed_login_data_is_safe_error(self):
        with patch.object(X.Client, "call", return_value={"success": True, "data": None}):
            code, output, error = self.cli("status", "--allow-browser")
        self.assertEqual(code, 1)
        self.assertEqual(output, "")
        self.assertIn("响应合同", json.loads(error)["message"])


if __name__ == "__main__":
    unittest.main()
