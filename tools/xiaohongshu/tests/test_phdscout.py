"""PhDScout-only regressions; synthetic fixtures, no platform/browser/real profiles."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from unittest.mock import Mock, patch

import test_xiaohongshu as F
import test_xiaohongshu_runtime as RT

X = F.X
R = X.research_module()


class PhDScoutTests(F.TempRepo):
    def cli(self, *args):
        out, error = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(error):
            code = X.main(["--root", str(self.root)] + list(args))
        return code, json.loads(out.getvalue()) if out.getvalue() else {}, error.getvalue()

    def test_default_root_port_and_foreign_environment_are_isolated(self):
        self.assertEqual(X.ROOT, Path(__file__).resolve().parents[3])
        self.assertEqual(X.DEFAULT_BASE_URL, "http://127.0.0.1:18061")
        with patch.dict(os.environ, {"XHS_BASE_URL": "http://127.0.0.1:18060",
                                     "XHS_API_TOKEN": "SYNTHETIC-FOREIGN-CREDENTIAL"}, clear=True):
            self.assertEqual(X.build_parser().parse_args(["doctor"]).base_url, X.DEFAULT_BASE_URL)
            self.assertEqual(X.Client().token, "")
        self.assertEqual(RT.R.SERVICE_PORT, X.SERVICE_PORT)

    def test_advisor_path_validation_is_offline_and_precedes_task_write(self):
        self.advisor()
        for target in ["03-Advisors/不存在.md", "raw/合成.md", "../03-Advisors/合成.md",
                       str(self.root / self.advisor()), "03-Advisors/README.md"]:
            with self.subTest(target=target), patch.object(X.Client, "call", side_effect=AssertionError("no network")):
                code, _, error = self.cli("research", "init", "invalid", "--advisor", target,
                                          "--year", "2027", "--keyword", "合成关键词")
                self.assertEqual(code, 1)
                self.assertIn("error", error)
                self.assertFalse((self.root / X.PRIVATE).exists())
        target = self.root / "03-Advisors/符号链接.md"
        target.symlink_to(self.root / self.advisor())
        code, _, _ = self.cli("research", "init", "symlink", "--advisor", str(target.relative_to(self.root)),
                              "--year", "2027", "--keyword", "合成关键词")
        self.assertEqual(code, 1)
        self.assertFalse((self.root / X.PRIVATE).exists())

    def test_task_uses_phdscout_schema_and_unrestricted_publication_default(self):
        advisor = self.advisor()
        code, result, error = self.cli("research", "init", "phdscout-task", "--advisor", advisor,
                                       "--year", "2027", "--keyword", "合成大学 合成导师")
        self.assertEqual(code, 0, error)
        task = X.load_json(self.root / result["task_file"])
        self.assertEqual(task["schema"], "phdscout-xiaohongshu-research-v1")
        self.assertEqual(task["advisor"], advisor)
        self.assertEqual(task["settings"]["publish_time"], "不限")
        self.assertNotIn("exam", task)
        self.assertNotIn("wiki_targets", task)
        self.assertIn("人工", result["purpose"])
        task["advisor"] = "05-Evidence/not-an-advisor.md"
        (self.root / result["task_file"]).write_bytes(X.encoded(task))
        with patch.object(X.Client, "call", side_effect=AssertionError("no network")):
            code, _, _ = self.cli("research", "discover", "phdscout-task", "--allow-browser")
        self.assertEqual(code, 1)

    def test_port_collision_does_not_launch_or_create_private_state(self):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            with patch.object(RT.R, "SERVICE_PORT", listener.getsockname()[1]), \
                    patch.object(RT.R, "verify_binary"), \
                    patch.object(RT.R, "assets_for_host", return_value={"server": {"name": "synthetic"}}), \
                    patch.object(RT.R.subprocess, "Popen") as launch:
                with self.assertRaises(X.XHSError) as caught:
                    RT.R.execute(self.root, "server", True)
                self.assertEqual(caught.exception.code, "port-unavailable")
                launch.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_repository_ignore_covers_all_private_and_raw_families(self):
        repo = Path(__file__).resolve().parents[3]
        paths = [".local-private/xiaohongshu/cookies.json", ".local-private/xiaohongshu/api-token",
                 ".local-private/xiaohongshu/tasks/synthetic.json", ".local-private/xiaohongshu/captures/synthetic.json",
                 "raw/社交平台/小红书/notes/synthetic/source.json"]
        result = subprocess.run(["git", "check-ignore", "--stdin", "-z"], cwd=repo,
                                input="\0".join(paths) + "\0", text=True, capture_output=True, check=True)
        self.assertEqual(set(result.stdout.rstrip("\0").split("\0")), set(paths))

    def test_full_collection_leaves_all_canonical_files_byte_identical(self):
        advisor = self.advisor()
        for directory in ["01-Profile", "05-Evidence", "07-Decisions", "09-Contacts", "10-Reputation-Signals"]:
            path = self.root / directory / "synthetic-sentinel.md"
            path.parent.mkdir()
            path.write_text("# Synthetic sentinel; never a real business artifact\n")
        before = {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.assertEqual(self.cli("research", "init", "no-canonical-write", "--advisor", advisor,
                                  "--year", "2027", "--keyword", "合成大学 合成导师")[0], 0)
        with patch.object(X.Client, "call", return_value=F.search_fixture()["response"]):
            self.assertEqual(self.cli("research", "discover", "no-canonical-write", "--allow-browser")[0], 0)
        self.assertEqual(self.cli("research", "select", "no-canonical-write", F.ID)[0], 0)
        with patch.object(X.Client, "call", return_value=F.fixture()["response"]):
            code, result, error = self.cli("research", "run", "no-canonical-write", "--allow-browser", "--write")
        self.assertEqual(code, 0, error)
        self.assertEqual(result["status"], "collection-complete")
        for path, content in before.items():
            self.assertEqual((self.root / path).read_bytes(), content)
        after = {p.relative_to(self.root) for p in self.root.rglob("*") if p.is_file()}
        for path in after - set(before):
            self.assertIn(path.parts[0], {"raw", ".local-private"})
        self.assertFalse((self.root / "wiki").exists())
        self.assertEqual(X.check_archives(self.root)["snapshots_checked"], 2)
        self.assertFalse(result["knowledge_compiled"])
