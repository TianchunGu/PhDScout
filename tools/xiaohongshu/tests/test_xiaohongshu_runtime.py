"""Offline runtime safety tests; synthetic assets are never executed."""
from __future__ import annotations

from contextlib import redirect_stdout
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

from test_xiaohongshu import TempRepo, X

SPEC = importlib.util.spec_from_file_location("phdscout_xhs_runtime", Path(__file__).resolve().parents[1] / "xiaohongshu_runtime.py")
assert SPEC and SPEC.loader
R = importlib.util.module_from_spec(SPEC)
with patch.dict(sys.modules, {"xiaohongshu": X}):
    SPEC.loader.exec_module(R)


class RuntimeTests(TempRepo):
    def test_lock_matches_client_version_and_commit_format(self):
        lock = R.release_lock()
        self.assertEqual(lock["tag"], X.UPSTREAM_VERSION)
        self.assertRegex(lock["commit"], r"^[0-9a-f]{40}$")
        for asset in lock["platforms"]["darwin-arm64"].values():
            self.assertRegex(asset["sha256"], r"^[0-9a-f]{64}$")
            self.assertGreater(asset["size"], 0)

    def test_unsupported_platform_is_explicit(self):
        with patch.object(R.platform, "system", return_value="Linux"), patch.object(R.platform, "machine", return_value="aarch64"):
            with self.assertRaisesRegex(X.XHSError, "未审查"):
                R.assets_for_host(R.release_lock())

    def test_no_authorization_no_execution_or_files(self):
        with patch.object(R.subprocess, "Popen") as launch:
            for role in ["server", "login"]:
                with self.assertRaisesRegex(X.XHSError, "授权"):
                    R.execute(self.root, role, False)
            launch.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_inspect_no_process_or_file_writes(self):
        with patch.object(R.platform, "system", return_value="Darwin"), patch.object(R.platform, "machine", return_value="arm64"), patch.object(R.subprocess, "Popen") as launch:
            result = R.inspect(self.root)
            self.assertEqual(result["installed"], [])
            self.assertFalse(result["browser_started"])
            launch.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_api_token_generated_private_and_reused(self):
        token = R.api_token(self.root, create=True)
        self.assertGreaterEqual(len(token), 32)
        self.assertEqual(X.local_api_token(self.root), token)
        path = self.root / X.PRIVATE / "api-token"
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        path.chmod(0o644)
        with self.assertRaisesRegex(X.XHSError, "权限过宽"):
            X.local_api_token(self.root)

    def test_child_environment_isolated(self):
        with patch.dict(os.environ, {"HOME": "/synthetic-global-home", "AUTH_TOKEN": "synthetic-foreign-token",
                                    "HTTP_PROXY": "http://foreign.example", "ROD_BROWSER_BIN": "/synthetic/chrome",
                                    "GOOGLE_CHROME_BIN": "/synthetic/chrome", "COOKIES_PATH": "/synthetic/foreign-cookies"}):
            work, env = R.isolated_environment(self.root)
        self.assertEqual(work, self.root / X.PRIVATE / "work")
        for key in ["HOME", "TMPDIR", "TMP", "TEMP", "COOKIES_PATH", "XDG_CACHE_HOME"]:
            self.assertTrue(Path(env[key]).is_relative_to(self.root / X.PRIVATE), key)
        self.assertEqual(env["DISABLE_ROD_FLAG"], "1")
        self.assertNotIn("HTTP_PROXY", env)
        self.assertNotIn("ROD_BROWSER_BIN", env)
        self.assertNotEqual(env["AUTH_TOKEN"], "synthetic-foreign-token")
        self.assertNotIn("GOOGLE_CHROME_BIN", env)

    def test_binary_mismatch_and_symlink_stop(self):
        asset = {"size": 9, "sha256": hashlib.sha256(b"synthetic").hexdigest()}
        path = self.root / "asset"
        path.write_bytes(b"synthetic")
        R.verify_binary(path, asset)
        path.write_bytes(b"corrupted")
        with self.assertRaises(X.XHSError):
            R.verify_binary(path, asset)
        link = self.root / "link"
        link.symlink_to(path)
        with self.assertRaises(X.XHSError):
            R.verify_binary(link, asset)

    def test_foreground_command_loopback_umask_and_private_logs(self):
        process = Mock()
        process.wait.return_value = 0
        out = io.StringIO()
        with patch.object(R, "verify_binary"), patch.object(R, "check_service_port"), patch.object(R, "assets_for_host", return_value={"server": {"name": "synthetic-server"}}), patch.object(R.subprocess, "Popen", return_value=process) as launch, redirect_stdout(out):
            result = R.execute(self.root, "server", True)
        argv = launch.call_args.args[0]
        self.assertEqual(argv[1:], ["-headless=true", "-port=127.0.0.1:18061"])
        self.assertEqual(launch.call_args.kwargs["umask"], 0o077)
        self.assertEqual(launch.call_args.kwargs["env"]["DISABLE_ROD_FLAG"], "1")
        self.assertNotIn(launch.call_args.kwargs["env"]["AUTH_TOKEN"], out.getvalue())
        self.assertEqual(result["status"], "exited")
        self.assertEqual((self.root / X.PRIVATE / "logs/server.log").stat().st_mode & 0o777, 0o600)

    def test_install_download_verifies_but_never_runs_synthetic_asset(self):
        data = b"synthetic-nonexecutable-unit-test-asset"
        asset = {"name": "synthetic-server", "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        lock = {"repository": "xpzouying/xiaohongshu-mcp", "tag": X.UPSTREAM_VERSION}
        def fake_download(argv, **kwargs):
            directory = Path(argv[argv.index("--dir") + 1])
            (directory / asset["name"]).write_bytes(data)
            return Mock(returncode=0)
        with patch.object(R, "release_lock", return_value=lock), patch.object(R, "assets_for_host", return_value={"server": asset}), patch.object(R.shutil, "which", return_value="/synthetic/gh"), patch.object(R.subprocess, "run", side_effect=fake_download) as download, patch.object(R, "inspect", return_value={"installed": ["server"]}), patch.object(R.subprocess, "Popen") as launch:
            self.assertEqual(R.install(self.root)["installed"], ["server"])
            self.assertEqual(R.binary_path(self.root, asset).read_bytes(), data)
            self.assertEqual(download.call_count, 1)
            R.install(self.root)
            self.assertEqual(download.call_count, 1)
            launch.assert_not_called()

    def test_governance_entry_and_existing_reputation_owner(self):
        root = Path(__file__).resolve().parents[3]
        agents = (root / "AGENTS.md").read_text()
        workflow = (root / "99-System/Xiaohongshu-Contact-Reputation-Workflow.md").read_text()
        skill = root / ".agents/skills/phdscout-xiaohongshu-reputation/SKILL.md"
        self.assertIn("phdscout-xiaohongshu-reputation", agents)
        self.assertIn("10-Reputation-Signals/", workflow)
        self.assertIn("Anonymous-Reputation-Signals-V1", workflow)
        self.assertTrue(skill.is_file())
        self.assertTrue((root / "tools/xiaohongshu/README.md").is_file())


if __name__ == "__main__":
    unittest.main()
