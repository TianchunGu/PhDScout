"""Per-host pacing, concurrency and circuit-breaker policy for Web Audit.

The policy owns no credentials or browser state. Its optional persisted state
contains only host cooldown facts so separate CLI processes respect a block.
"""

from __future__ import annotations

import json
import os
import random
import re
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

_RATE_LIMIT_BODY = (
    re.compile(r"访问过于频繁|请求过于频繁|操作过于频繁|访问频繁|访问太频繁"),
    re.compile(r"too many requests", re.I),
    re.compile(r"rate\s*limit", re.I),
    re.compile(r"try again later", re.I),
    re.compile(r"请求次数过多|请求频率过高"),
)
_CHALLENGE_BODY = (
    re.compile(r"captcha|turnstile|verify you are human|人机验证|安全验证", re.I),
)
_LOGIN_BODY = (
    re.compile(r"登录(?:后|才|即可)?(?:查看|浏览|访问)|log\s*in|login required", re.I),
)
_PAYWALL_BODY = (
    re.compile(r"paywall|订阅(?:才能|方可)|付费(?:才能|方可)阅读", re.I),
)


class BlockCategory:
    NONE = "NONE"
    RATE_LIMITED = "RATE_LIMITED"
    ACCESS_DENIED = "ACCESS_DENIED"
    CHALLENGE = "CHALLENGE"
    LOGIN_REQUIRED = "LOGIN_REQUIRED"
    PAYWALL = "PAYWALL"
    ROBOTS_DISALLOWED = "ROBOTS_DISALLOWED"
    NETWORK_ERROR = "NETWORK_ERROR"
    DYNAMIC_CONTENT = "DYNAMIC_CONTENT"
    CONTENT_INSUFFICIENT = "CONTENT_INSUFFICIENT"


class CircuitState:
    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"


COOLDOWN_LADDER_S = (30, 60, 120, 300, 600)
_PERSISTENCE_MAX_AGE_S = 24 * 60 * 60


def host_of(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def classify_block(
    *,
    status_code: int | None,
    headers: dict[str, str] | None = None,
    body: str = "",
    title: str | None = None,
    method: str = "fetch",
) -> tuple[str, str | None]:
    """Return ``(BlockCategory, retry_after_seconds_or_None)``."""
    headers = headers or {}
    text = f"{title or ''} {body or ''}"[:4_000]
    lower = {k.lower(): v for k, v in headers.items()}
    retry_after = next(
        (
            lower[key]
            for key in (
                "retry-after",
                "retry_after",
                "x-ratelimit-reset",
                "x-retry-after",
            )
            if lower.get(key)
        ),
        None,
    )
    try:
        retry_seconds = float(retry_after) if retry_after is not None else None
    except ValueError:
        retry_seconds = None

    retry_value = str(int(retry_seconds)) if retry_seconds is not None else None
    body_len = len(body or "")
    if status_code == 429:
        return BlockCategory.RATE_LIMITED, retry_value
    if status_code == 403:
        if any(pattern.search(text) for pattern in _RATE_LIMIT_BODY) and body_len < 60_000:
            return BlockCategory.RATE_LIMITED, retry_value
        if any(pattern.search(text) for pattern in _CHALLENGE_BODY):
            return BlockCategory.CHALLENGE, None
        if any(pattern.search(text) for pattern in _LOGIN_BODY):
            return BlockCategory.LOGIN_REQUIRED, None
        if any(pattern.search(text) for pattern in _PAYWALL_BODY):
            return BlockCategory.PAYWALL, None
        return BlockCategory.ACCESS_DENIED, None
    if status_code == 401:
        return BlockCategory.LOGIN_REQUIRED, None
    if status_code is not None and 200 <= status_code < 500:
        if any(pattern.search(text) for pattern in _RATE_LIMIT_BODY) and body_len < 60_000:
            return BlockCategory.RATE_LIMITED, retry_value
        if any(pattern.search(text) for pattern in _CHALLENGE_BODY):
            return BlockCategory.CHALLENGE, None
        if any(pattern.search(text) for pattern in _LOGIN_BODY) and body_len < 60_000:
            return BlockCategory.LOGIN_REQUIRED, None
        if any(pattern.search(text) for pattern in _PAYWALL_BODY) and body_len < 60_000:
            return BlockCategory.PAYWALL, None
    return BlockCategory.NONE, None


@dataclass
class HostAccessState:
    host: str
    next_allowed_at: float = 0.0
    circuit: str = CircuitState.CLOSED
    circuit_open_until: float = 0.0
    consecutive_blocks: int = 0
    last_block_category: str = BlockCategory.NONE
    half_open_probe_in_flight: bool = False
    updated_at_wall: float = 0.0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _slots: threading.BoundedSemaphore | None = field(default=None, repr=False)

    def wait_time(self, now: float | None = None) -> float:
        now = time.monotonic() if now is None else now
        return max(0.0, self.next_allowed_at - now)


@dataclass
class RequestLease:
    policy: "HostAccessPolicy"
    state: HostAccessState
    acquired: bool
    reason: str | None = None
    wait_seconds: float = 0.0
    circuit_state: str = CircuitState.CLOSED
    _released: bool = False

    def release(self) -> None:
        if self.acquired and not self._released:
            assert self.state._slots is not None
            self.state._slots.release()
            self._released = True

    def __enter__(self) -> "RequestLease":
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        self.release()


@dataclass
class HostAccessPolicy:
    min_delay: float = 1.0
    max_delay: float = 10.0
    jitter: float = 0.3
    backoff_factor: float = 2.0
    max_cooldown: float = 600.0
    default_concurrency: int = 1
    state_path: Path | str | None = None

    _states: dict[str, HostAccessState] = field(default_factory=dict, repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def __post_init__(self) -> None:
        if self.default_concurrency < 1:
            raise ValueError("default_concurrency must be at least 1")
        if self.state_path is not None:
            self.state_path = Path(self.state_path)
            self._load_persisted_state()

    def _state(self, host: str) -> HostAccessState:
        with self._lock:
            state = self._states.get(host)
            if state is None:
                state = HostAccessState(host=host)
                state._slots = threading.BoundedSemaphore(self.default_concurrency)
                self._states[host] = state
            elif state._slots is None:
                state._slots = threading.BoundedSemaphore(self.default_concurrency)
            return state

    @staticmethod
    def _transition_expired_open(state: HostAccessState, now: float) -> None:
        if state.circuit == CircuitState.OPEN and now >= state.circuit_open_until:
            state.circuit = CircuitState.HALF_OPEN
            state.half_open_probe_in_flight = False

    def circuit_state(self, host: str) -> str:
        state = self._state(host)
        with state._lock:
            self._transition_expired_open(state, time.monotonic())
            return state.circuit

    def can_fetch(self, host: str, now: float | None = None) -> tuple[bool, str | None]:
        """Compatibility check; callers must use ``acquire`` for enforcement."""
        now = time.monotonic() if now is None else now
        state = self._state(host)
        with state._lock:
            self._transition_expired_open(state, now)
            if state.circuit == CircuitState.OPEN:
                return False, "CIRCUIT_OPEN"
            if state.circuit == CircuitState.HALF_OPEN and state.half_open_probe_in_flight:
                return False, "CIRCUIT_HALF_OPEN_BUSY"
            return True, None

    def acquire(self, host: str) -> RequestLease:
        """Acquire the per-host slot, circuit probe and pacing reservation."""
        state = self._state(host)
        probe_reserved = False
        with state._lock:
            self._transition_expired_open(state, time.monotonic())
            if state.circuit == CircuitState.OPEN:
                return RequestLease(
                    self, state, False, "CIRCUIT_OPEN", circuit_state=state.circuit
                )
            if state.circuit == CircuitState.HALF_OPEN and state.half_open_probe_in_flight:
                return RequestLease(
                    self,
                    state,
                    False,
                    "CIRCUIT_HALF_OPEN_BUSY",
                    circuit_state=state.circuit,
                )
            if state.circuit == CircuitState.HALF_OPEN:
                state.half_open_probe_in_flight = True
                probe_reserved = True

        assert state._slots is not None
        state._slots.acquire()
        with state._lock:
            now = time.monotonic()
            self._transition_expired_open(state, now)
            if state.circuit == CircuitState.OPEN:
                state._slots.release()
                return RequestLease(
                    self, state, False, "CIRCUIT_OPEN", circuit_state=state.circuit
                )
            if state.circuit == CircuitState.HALF_OPEN:
                if state.half_open_probe_in_flight and not probe_reserved:
                    state._slots.release()
                    return RequestLease(
                        self,
                        state,
                        False,
                        "CIRCUIT_HALF_OPEN_BUSY",
                        circuit_state=state.circuit,
                    )
                state.half_open_probe_in_flight = True
            wait_seconds = max(0.0, state.next_allowed_at - now)

        if wait_seconds:
            time.sleep(wait_seconds)

        with state._lock:
            started = time.monotonic()
            delay = min(self.max_delay, self.min_delay + random.uniform(0, self.jitter))
            state.next_allowed_at = started + delay
            circuit = state.circuit
        return RequestLease(
            self,
            state,
            True,
            wait_seconds=wait_seconds,
            circuit_state=circuit,
        )

    def record_success(self, host: str) -> None:
        state = self._state(host)
        with state._lock:
            clear_persisted_block = (
                state.last_block_category != BlockCategory.NONE
                or bool(state.updated_at_wall)
            )
            state.consecutive_blocks = 0
            state.circuit = CircuitState.CLOSED
            state.circuit_open_until = 0.0
            state.half_open_probe_in_flight = False
            state.last_block_category = BlockCategory.NONE
            state.updated_at_wall = 0.0
        if clear_persisted_block:
            self._persist_state()

    def record_failure(self, host: str) -> None:
        """A failed HALF_OPEN probe reopens; ordinary technical failures do not."""
        state = self._state(host)
        with state._lock:
            reopen = state.circuit == CircuitState.HALF_OPEN
            category = state.last_block_category or BlockCategory.NETWORK_ERROR
            state.half_open_probe_in_flight = False
        if reopen:
            self.record_block(host, category)

    def record_block(self, host: str, category: str, retry_after: str | None = None) -> None:
        state = self._state(host)
        now = time.monotonic()
        wall_now = time.time()
        with state._lock:
            state.consecutive_blocks += 1
            state.last_block_category = category
            if retry_after is not None:
                try:
                    seconds = min(max(float(retry_after), 1.0), self.max_cooldown)
                except ValueError:
                    seconds = self.max_cooldown
            else:
                index = min(state.consecutive_blocks - 1, len(COOLDOWN_LADDER_S) - 1)
                seconds = min(COOLDOWN_LADDER_S[index], self.max_cooldown)
            state.next_allowed_at = now + seconds
            state.circuit = CircuitState.OPEN
            state.circuit_open_until = now + seconds
            state.half_open_probe_in_flight = False
            state.updated_at_wall = wall_now
        self._persist_state()

    def host_delay_seconds(self, host: str) -> float:
        state = self._state(host)
        with state._lock:
            return state.wait_time()

    def _load_persisted_state(self) -> None:
        assert isinstance(self.state_path, Path)
        try:
            payload = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, OSError, json.JSONDecodeError, TypeError):
            return
        now_wall = time.time()
        now_mono = time.monotonic()
        hosts = payload.get("hosts", {}) if isinstance(payload, dict) else {}
        if not isinstance(hosts, dict):
            return
        for host, record in hosts.items():
            if not isinstance(host, str) or not isinstance(record, dict):
                continue
            updated_at = float(record.get("updated_at", 0) or 0)
            cooldown_until = float(record.get("cooldown_until", 0) or 0)
            if updated_at and now_wall - updated_at > _PERSISTENCE_MAX_AGE_S:
                continue
            remaining = max(0.0, cooldown_until - now_wall)
            state = HostAccessState(
                host=host,
                next_allowed_at=now_mono + remaining,
                circuit=CircuitState.OPEN if remaining else CircuitState.HALF_OPEN,
                circuit_open_until=now_mono + remaining,
                consecutive_blocks=max(
                    1, int(record.get("consecutive_blocks", 1) or 1)
                ),
                last_block_category=str(
                    record.get("last_block_category") or BlockCategory.NONE
                ),
                updated_at_wall=updated_at,
            )
            state._slots = threading.BoundedSemaphore(self.default_concurrency)
            self._states[host] = state

    def _persist_state(self) -> None:
        if not isinstance(self.state_path, Path):
            return
        now_wall = time.time()
        now_mono = time.monotonic()
        hosts: dict[str, dict[str, object]] = {}
        with self._lock:
            states = list(self._states.values())
        for state in states:
            with state._lock:
                if (
                    state.last_block_category == BlockCategory.NONE
                    or not state.updated_at_wall
                ):
                    continue
                remaining = max(0.0, state.circuit_open_until - now_mono)
                hosts[state.host] = {
                    "cooldown_until": now_wall + remaining,
                    "consecutive_blocks": state.consecutive_blocks,
                    "last_block_category": state.last_block_category,
                    "updated_at": state.updated_at_wall,
                }
        payload = {"version": 1, "hosts": hosts}
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(
            prefix=f".{self.state_path.name}.", dir=self.state_path.parent
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, sort_keys=True)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, self.state_path)
        finally:
            try:
                Path(temp_name).unlink(missing_ok=True)
            except OSError:
                pass

    def reset(self) -> None:
        with self._lock:
            self._states.clear()

    def close(self) -> None:
        self.reset()
