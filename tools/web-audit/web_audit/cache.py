"""PhDScout Web Audit — capture cache (public captures only).

Stores raw HTML + capture metadata under the platform user cache dir
(``~/.cache/phdscout-web-audit`` on macOS/Linux). Never stores cookies, auth
headers, session ids or proxy credentials.

TTL semantics: a cache hit reuses the capture within its TTL, but a cache
hit never means the Evidence is automatically CURRENT — currentness is a
research judgement (Governance rule).
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

_CACHE_VERSION = "v1"
_SENSITIVE_KEYS = (
    "cookie",
    "authorization",
    "proxy-authorization",
    "set-cookie",
    "token",
    "secret",
    "password",
    "credential",
    "session_id",
    "sessionid",
    "api_key",
    "apikey",
)


def default_cache_dir() -> Path:
    base = os.environ.get("PHDSCOUT_WEB_AUDIT_CACHE_DIR")
    if base:
        return Path(base)
    xdg = os.environ.get("XDG_CACHE_HOME")
    root = Path(xdg) if xdg else Path.home() / ".cache"
    return root / "phdscout-web-audit"


def cache_key(url: str, selector: str | None, rendering: str) -> str:
    payload = json.dumps(
        {"url": url, "selector": selector, "rendering": rendering},
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _safe_metadata(metadata: dict) -> dict:
    """Drop any header-ish/session-ish key from cached metadata."""
    return {
        k: v
        for k, v in metadata.items()
        if not any(s in k.lower() for s in _SENSITIVE_KEYS)
    }


@dataclass
class CacheEntry:
    url: str
    final_url: str
    fetch_mode: str
    captured_at: float
    status_code: int | None
    content_type: str | None
    title: str | None
    html: str
    markdown: str
    metadata: dict
    ttl_seconds: int = 3600

    def is_fresh(self, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        return (now - self.captured_at) <= self.ttl_seconds

    def age_seconds(self, now: float | None = None) -> float:
        now = time.time() if now is None else now
        return max(0.0, now - self.captured_at)


class CaptureCache:
    def __init__(self, cache_dir: Path | str | None = None, default_ttl_seconds: int = 3600):
        self.cache_dir = Path(cache_dir) if cache_dir is not None else default_cache_dir()
        self.default_ttl_seconds = default_ttl_seconds
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _index_path(self) -> Path:
        return self.cache_dir / f"index.{_CACHE_VERSION}.json"

    def _load_index(self) -> dict[str, dict]:
        path = self._index_path()
        if not path.exists():
            return {}
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}

    def _save_index(self, index: dict[str, dict]) -> None:
        self._atomic_write_json(self._index_path(), index)

    def _atomic_write_json(self, path: Path, payload: dict) -> None:
        fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, sort_keys=True)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, path)
        finally:
            try:
                Path(temp_name).unlink(missing_ok=True)
            except OSError:
                pass

    def _blob_path(self, key: str) -> Path:
        return self.cache_dir / f"{key}.json"

    def get(self, url: str, selector: str | None, rendering: str) -> CacheEntry | None:
        key = cache_key(url, selector, rendering)
        index = self._load_index()
        record = index.get(key)
        if not record:
            return None
        if not record.get("ok"):
            return None  # never serve failed captures as hits
        blob = self._blob_path(key)
        if not blob.exists():
            return None
        try:
            payload = json.loads(blob.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return None
        entry = CacheEntry(**payload)
        if not entry.is_fresh():
            return None
        return entry

    def put(self, entry: CacheEntry) -> None:
        rendering = entry.metadata.get("_rendering") or "auto"
        selector = entry.metadata.get("_selector")
        key = cache_key(entry.url, selector if isinstance(selector, str) else None, rendering)
        # Normalize: drop internal underscore keys before persisting.
        safe_meta = _safe_metadata(entry.metadata)
        for internal in ("_selector", "_rendering"):
            safe_meta.pop(internal, None)
        payload = {
            "url": entry.url,
            "final_url": entry.final_url,
            "fetch_mode": entry.fetch_mode,
            "captured_at": entry.captured_at,
            "status_code": entry.status_code,
            "content_type": entry.content_type,
            "title": entry.title,
            "html": entry.html,
            "markdown": entry.markdown,
            "metadata": safe_meta,
            "ttl_seconds": entry.ttl_seconds,
        }
        with self._lock:
            self._atomic_write_json(self._blob_path(key), payload)
            index = self._load_index()
            index[key] = {"ok": True, "captured_at": entry.captured_at}
            # simple size guard: keep at most 2000 entries
            if len(index) > 2000:
                for old_key in sorted(
                    index, key=lambda k: index[k].get("captured_at", 0)
                )[: len(index) - 2000]:
                    index.pop(old_key, None)
                    try:
                        self._blob_path(old_key).unlink(missing_ok=True)
                    except OSError:
                        pass
            self._save_index(index)

    def clear(self) -> None:
        for path in self.cache_dir.glob(f"*.{_CACHE_VERSION}.json"):
            pass
        for path in self.cache_dir.glob("*.json"):
            try:
                path.unlink()
            except OSError:
                pass

    def close(self) -> None:
        pass
