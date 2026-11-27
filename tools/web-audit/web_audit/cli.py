from __future__ import annotations

import argparse
import ipaddress
import json
from pathlib import Path
from urllib.parse import urlparse

from .access_policy import HostAccessPolicy
from .cache import CaptureCache, default_cache_dir
from .capture import capture, human_report, write_artifacts
from .session import CaptureSession


def validate_public_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("仅允许公开 HTTP(S) URL")
    if parsed.username or parsed.password:
        raise ValueError("URL 不得包含账号或密码")
    hostname = parsed.hostname.rstrip(".").lower()
    if hostname == "localhost" or hostname.endswith((".localhost", ".local")):
        raise ValueError("不允许访问 localhost 或本地域名")
    try:
        address = ipaddress.ip_address(hostname)
    except ValueError:
        return url
    if not address.is_global:
        raise ValueError("不允许访问私网、回环、链路本地或保留地址")
    return url


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(
        description="抓取公开网页并生成 PhDScout Web Completeness Audit",
    )
    value.add_argument("url", nargs="?", help="公开 HTTP(S) URL")
    value.add_argument("--url", dest="url_option", help="公开 HTTP(S) URL（live smoke 兼容形式）")
    value.add_argument(
        "--mode",
        choices=("auto", "http", "browser", "crawl4ai", "scrapling"),
        default="auto",
    )
    value.add_argument("--max-pages", type=int, default=50)
    value.add_argument("--wait-ms", type=int, default=800)
    value.add_argument("--timeout", type=float, default=45.0, help="单阶段超时秒数")
    value.add_argument("--selector", help="结构化列表项 CSS selector")
    value.add_argument("--output", type=Path, default=Path(".cache/web-audit/latest"))
    value.add_argument("--json", action="store_true", help="向 stdout 输出 JSON")
    value.add_argument("--markdown", action="store_true", help="基于已抓取 HTML 本地生成 Markdown（不二次联网）")
    value.add_argument("--refresh", action="store_true", help="忽略成功缓存，强制 fresh network capture")
    value.add_argument(
        "--cache-dir",
        type=Path,
        default=None,
        help="缓存目录（默认 ~/.cache/phdscout-web-audit；测试可用临时目录）",
    )
    value.add_argument(
        "--no-cache",
        action="store_true",
        help="关闭 capture cache（host cooldown 状态仍会安全持久化）",
    )
    return value


def _build_session(args: argparse.Namespace) -> CaptureSession:
    cache_dir = args.cache_dir or default_cache_dir()
    cache = None if args.no_cache else CaptureCache(cache_dir=cache_dir)
    policy = HostAccessPolicy(state_path=cache_dir / "access-state.json")
    return CaptureSession(
        cache=cache,
        policy=policy,
        timeout_seconds=args.timeout,
    )


def main() -> int:
    args = parser().parse_args()
    url = args.url_option or args.url
    if not url:
        raise SystemExit("必须提供 URL（位置参数或 --url）")
    try:
        url = validate_public_url(url)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    if args.max_pages < 1:
        raise SystemExit("--max-pages 必须至少为 1")
    if args.wait_ms < 0:
        raise SystemExit("--wait-ms 不能为负数")

    session = _build_session(args)
    try:
        outcome = capture(
            url,
            mode=args.mode,
            selector=args.selector,
            max_pages=args.max_pages,
            wait_ms=args.wait_ms,
            timeout_seconds=args.timeout,
            markdown=args.markdown,
            refresh=args.refresh,
            session=session,
        )
    finally:
        session.close()
    write_artifacts(outcome, args.output)
    if args.json:
        value = outcome.audit.to_dict()
        if outcome.http_audit:
            value["http_initial_audit"] = outcome.http_audit.to_dict()
        print(json.dumps(value, ensure_ascii=False, indent=2))
    else:
        print(human_report(outcome))
        print(f"Artifacts: {args.output.resolve()}")
    return 0 if outcome.result.ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
