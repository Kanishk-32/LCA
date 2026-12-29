"""Per-client rate limiting and the agent's daily request budget.

The implementations here keep their counters in this process's memory. That is
exactly right for a laptop or a single container, but on a serverless platform
every instance has its own counters, so limits are per instance rather than
global. A deployment that needs a shared limit installs its own implementation
through :func:`set_rate_limiter` (see ``docs/configuration.md`` and
``docs/RUNBOOK.md``).
"""

from __future__ import annotations

import threading
import time
from collections import deque
from typing import Protocol, runtime_checkable

from fastapi import Request

from ecolens import config


@runtime_checkable
class RateLimiter(Protocol):
    """Minimal counter interface a shared store (e.g. Redis) has to implement."""

    def hit(self, key: str, *, limit: int, window_seconds: float) -> tuple[bool, float]:
        """Record one hit and return ``(allowed, retry_after_seconds)``."""


class InMemoryRateLimiter:
    """Sliding-window counter held in this process (per-instance limits)."""

    _PRUNE_INTERVAL_SECONDS = 60.0
    _PRUNE_KEY_THRESHOLD = 1024
    _PRUNE_MIN_INTERVAL_SECONDS = 1.0

    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = {}
        self._windows: dict[str, float] = {}
        self._last_prune: float = time.monotonic()
        self._lock = threading.Lock()

    def _prune_locked(self, now: float) -> None:
        stale = [
            key
            for key, events in self._events.items()
            if not events or events[-1] <= now - self._windows.get(key, 0.0)
        ]
        for key in stale:
            self._events.pop(key, None)
            self._windows.pop(key, None)
        self._last_prune = now

    def hit(self, key: str, *, limit: int, window_seconds: float) -> tuple[bool, float]:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            since_last_prune = now - self._last_prune
            if since_last_prune >= self._PRUNE_INTERVAL_SECONDS or (
                len(self._events) >= self._PRUNE_KEY_THRESHOLD
                and since_last_prune >= self._PRUNE_MIN_INTERVAL_SECONDS
            ):
                self._prune_locked(now)
            self._windows[key] = max(self._windows.get(key, 0.0), window_seconds)
            events = self._events.get(key)
            if events is None:
                events = deque()
                self._events[key] = events
            while events and events[0] <= cutoff:
                events.popleft()
            if len(events) >= limit:
                if not events:
                    self._events.pop(key, None)
                    self._windows.pop(key, None)
                    return False, max(0.0, window_seconds)
                return False, max(0.0, window_seconds - (now - events[0]))
            events.append(now)
            return True, 0.0

    def reset(self) -> None:
        with self._lock:
            self._events.clear()
            self._windows.clear()
            self._last_prune = time.monotonic()


@runtime_checkable
class AgentBudget(Protocol):
    """Daily allowance that the agent routes draw from."""

    def consume(self, limit: int) -> tuple[bool, int]:
        """Record one agent request; return ``(allowed, requests_used_today)``."""


class InMemoryAgentBudget:
    """Per-day request counter, reset at UTC midnight (per instance)."""

    def __init__(self) -> None:
        self._day = self._today()
        self._used = 0
        self._lock = threading.Lock()

    @staticmethod
    def _today() -> str:
        return time.strftime("%Y-%m-%d", time.gmtime())

    def consume(self, limit: int) -> tuple[bool, int]:
        with self._lock:
            today = self._today()
            if today != self._day:
                self._day = today
                self._used = 0
            if limit and self._used >= limit:
                return False, self._used
            self._used += 1
            return True, self._used

    def reset(self) -> None:
        with self._lock:
            self._day = self._today()
            self._used = 0


_rate_limiter: RateLimiter = InMemoryRateLimiter()
_agent_budget: AgentBudget = InMemoryAgentBudget()


def get_rate_limiter() -> RateLimiter:
    """Return the active rate limiter (in-memory unless one was installed)."""
    return _rate_limiter


def set_rate_limiter(limiter: RateLimiter) -> None:
    """Install a rate limiter backed by a shared store for multi-instance hosts."""
    global _rate_limiter
    _rate_limiter = limiter


def get_agent_budget() -> AgentBudget:
    """Return the active agent daily budget."""
    return _agent_budget


def set_agent_budget(budget: AgentBudget) -> None:
    """Install an agent budget backed by a shared store."""
    global _agent_budget
    _agent_budget = budget


def reset_limits() -> None:
    """Clear counters and restore the in-memory implementations (used by tests)."""
    global _rate_limiter, _agent_budget
    _rate_limiter = InMemoryRateLimiter()
    _agent_budget = InMemoryAgentBudget()


def request_client_key(headers, client) -> str:
    """Derive the rate-limit bucket key from raw ASGI headers and peer address.

    ``X-Forwarded-For`` is honoured only when ``ECOLENS_TRUST_PROXY`` is set,
    because an untrusted caller can otherwise choose its own bucket.
    """
    if config.trust_proxy_headers():
        for name, value in headers or []:
            if name == b"x-forwarded-for":
                first = value.decode("latin-1").split(",")[0].strip()
                if first:
                    return first
    if client:
        return client[0] or "unknown"
    return "unknown"


def client_key(request: Request) -> str:
    """Derive the rate-limit bucket key for a Starlette request."""
    return request_client_key(request.headers.raw, request.client)
