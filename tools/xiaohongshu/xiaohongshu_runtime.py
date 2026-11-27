#!/usr/bin/env python3
"""Pinned upstream runtime, separate from the agent-neutral read-only client.

install/inspect do not execute downloaded binaries. serve/login require explicit
browser authorization, use an isolated HOME/TMPDIR, and run in the foreground.
Only the audited macOS arm64 release is enabled; no environment-global installs.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile

from xiaohongshu import ROOT, PRIVATE, SERVICE_PORT, UPSTREAM_VERSION, XHSError, guarded, load_json, local_api_token, private_dir

LOCK_FILE = Path(__file__).with_name("xiaohongshu-upstream.lock.json")


def release_lock():
    lock = load_json(LOCK_FILE)
    if (lock.get("schema") != "xiaohongshu-upstream-lock-v1" or lock.get("tag") != UPSTREAM_VERSION
            or lock.get("repository") != "xpzouying/xiaohongshu-mcp"):
        raise XHSError("上游锁定清单与客户端合同不一致，需显式审查升级")
    return lock


def assets_for_host(lock):
    key = platform.system().lower() + "-" + platform.machine().lower()
    if key not in lock["platforms"]:
        raise XHSError("当前平台未审查锁定资产；本期只支持 macOS arm64 的受管后端，客户端仍可单独使用")
    return lock["platforms"][key]


def binary_path(root, asset):
    return guarded(root, PRIVATE / "runtime" / UPSTREAM_VERSION / asset["name"])


def verify_binary(path, asset):
    if path.is_symlink() or not path.is_file():
        raise XHSError("受管二进制缺失或为符号链接，请先 install")
    if path.stat().st_size != asset["size"] or hashlib.sha256(path.read_bytes()).hexdigest() != asset["sha256"]:
        raise XHSError("受管二进制哈希不匹配，停止执行且不自动覆盖")


def inspect(root):
    lock = release_lock()
    assets = assets_for_host(lock)
    installed = []
    for role, asset in assets.items():
        path = binary_path(root, asset)
        if path.exists():
            verify_binary(path, asset)
            installed.append(role)
    return {"version": lock["tag"], "upstream_commit": lock["commit"], "installed": installed,
            "expected": sorted(assets), "browser_started": False,
            "note": "此检查不启动上游进程、不下载浏览器、不检查登录"}


def install(root):
    lock = release_lock()
    assets = assets_for_host(lock)
    if not shutil.which("gh"):
        raise XHSError("下载固定 Release 需要 gh；不会自动安装全局工具")
    runtime = private_dir(root, "runtime")
    directory = guarded(root, PRIVATE / "runtime" / UPSTREAM_VERSION)
    directory.mkdir(exist_ok=True, mode=0o700)
    for asset in assets.values():
        target = binary_path(root, asset)
        if target.exists():
            verify_binary(target, asset)
            continue
        with tempfile.TemporaryDirectory(prefix="download-", dir=str(runtime)) as stage:
            command = ["gh", "release", "download", lock["tag"], "--repo", lock["repository"],
                       "--pattern", asset["name"], "--dir", stage]
            try:
                result = subprocess.run(command, capture_output=True, timeout=180)
            except (OSError, subprocess.TimeoutExpired):
                raise XHSError("固定 Release 下载失败或超时；没有执行二进制") from None
            if result.returncode:
                raise XHSError("gh Release 下载失败；请检查 GitHub 登录与网络，没有执行二进制")
            downloaded = Path(stage) / asset["name"]
            verify_binary(downloaded, asset)
            # Hard-link publication is atomic and refuses a concurrent overwrite.
            downloaded.chmod(0o500)
            try:
                os.link(str(downloaded), str(target))
            except FileExistsError:
                verify_binary(target, asset)
    return inspect(root)


def api_token(root, create=False):
    path = guarded(root, PRIVATE / "api-token")
    if not path.exists() and create:
        private_dir(root)
        try:
            fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as stream:
                stream.write(secrets.token_urlsafe(32) + "\n")
        except FileExistsError:
            pass
    return local_api_token(root)


def isolated_environment(root):
    """Do not inherit browser/profile overrides, proxies or foreign credentials."""
    work = private_dir(root, "work")
    home = private_dir(root, "home")
    temporary = private_dir(root, "tmp")
    cache = private_dir(root, "home/.cache")
    cookie = guarded(root, PRIVATE / "cookies.json")
    if cookie.exists() and cookie.stat().st_mode & 0o077:
        raise XHSError("会话文件权限过宽；应为 0600")
    env = {key: os.environ[key] for key in ["PATH", "LANG", "LC_ALL", "TERM", "DISPLAY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR"]
           if key in os.environ}
    env.update(HOME=str(home), TMPDIR=str(temporary), TMP=str(temporary), TEMP=str(temporary),
               XDG_CACHE_HOME=str(cache), COOKIES_PATH=str(cookie), DISABLE_ROD_FLAG="1",
               AUTH_TOKEN=api_token(root, create=True))
    return work, env


def check_service_port():
    """Fail before creating a session if this instance's port is occupied.

    The socket is not a service reservation; a later bind race is still possible.
    Never stop the other process or silently attach to an existing service.
    """
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind(("127.0.0.1", SERVICE_PORT))
    except OSError:
        raise XHSError("PhDScout 服务端口已占用或不可用；不接管、不关闭其他服务", "port-unavailable") from None


def execute(root, role, allow_browser):
    if not allow_browser:
        raise XHSError("启动上游可能下载浏览器/写会话或打开独立浏览器，需本次授权 --allow-browser")
    import fcntl
    lock = release_lock()
    asset = assets_for_host(lock)[role]
    target = binary_path(root, asset)
    verify_binary(target, asset)
    if role == "server":
        check_service_port()
    work, env = isolated_environment(root)
    command = [str(target)]
    if role == "server":
        command += ["-headless=true", "-port=127.0.0.1:{}".format(SERVICE_PORT)]
    run_lock = guarded(root, PRIVATE / "runtime.lock")
    with run_lock.open("a+b") as stream:
        os.chmod(run_lock, 0o600)
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise XHSError("受管服务或登录程序正在运行；请先在其终端 Ctrl+C 退出") from None
        log_dir = private_dir(root, "logs")
        log_path = guarded(root, PRIVATE / "logs" / (role + ".log"))
        descriptor = os.open(str(log_path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        os.chmod(log_path, 0o600)
        print(json.dumps({"status": "starting", "role": role, "log": str(log_path.relative_to(root)),
                          "listen": "127.0.0.1:{}".format(SERVICE_PORT) if role == "server" else None,
                          "note": "前台运行；首次可能下载约 140–190 MB 独立浏览器。日志仅本地保存。"}, ensure_ascii=False), flush=True)
        try:
            with os.fdopen(descriptor, "ab") as logfile:
                # umask applies only in the child, not the calling agent process.
                process = subprocess.Popen(command, cwd=work, env=env, stdout=logfile, stderr=logfile, umask=0o077)
                try:
                    code = process.wait()
                except KeyboardInterrupt:
                    process.terminate()
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
                    code = 130
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)
        if code:
            raise XHSError("上游进程已退出，状态 {}；请只在本地查看日志，勿粘贴 Cookie".format(code))
    return {"status": "exited", "role": role, "returncode": code}


def main(argv=None):
    parser = argparse.ArgumentParser(description="项目内固定版本运行器；不修改全局 Agent 配置")
    parser.add_argument("--root", type=Path, default=ROOT)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("install", help="只下载并校验固定二进制，不执行、不下载浏览器")
    sub.add_parser("inspect", help="校验本地安装，不启动进程或浏览器")
    for name in ["serve", "login"]:
        sub.add_parser(name, help="前台运行，需授权独立浏览器和可能的首次下载").add_argument("--allow-browser", action="store_true")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        if args.command == "install":
            result = install(root)
        elif args.command == "inspect":
            result = inspect(root)
        else:
            result = execute(root, "server" if args.command == "serve" else "login", args.allow_browser)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (XHSError, OSError, ValueError) as exc:
        message = str(exc) if isinstance(exc, XHSError) else "本地运行器处理失败，请检查权限、平台或锁定清单"
        print(json.dumps({"status": "error", "message": message}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
