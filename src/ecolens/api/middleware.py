"""ASGI middleware for request limits, security headers and access logging.

They are plain ASGI wrappers rather than ``BaseHTTPMiddleware`` subclasses so
the body limit can count bytes as they stream (a client is not obliged to send
``Content-Length``) and so the response headers are written exactly once.
"""

from __future__ import annotations

import json
import logging
import re
import time
import uuid
from typing import Any, Awaitable, Callable, Iterable

from ecolens import config

Scope = dict[str, Any]
Message = dict[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

access_logger = logging.getLogger("ecolens.request")


class _BodyTooLarge(Exception):
    """Raised from the wrapped ``receive`` when the body exceeds the cap."""


async def _send_json(send: Send, status: int, payload: dict[str, Any], extra_headers: Iterable[tuple[bytes, bytes]] = ()) -> None:
    body = json.dumps(payload).encode("utf-8")
    headers = [
        (b"content-type", b"application/json"),
        (b"content-length", str(len(body)).encode("ascii")),
        *extra_headers,
    ]
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})


class BodySizeLimitMiddleware:
    """Reject request bodies larger than ``max_bytes`` with HTTP 413."""

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max(1, int(max_bytes))

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        limit = self.max_bytes
        declared = None
        for name, value in scope.get("headers") or []:
            if name == b"content-length":
                try:
                    declared = int(value)
                except ValueError:
                    declared = None
                break
        if declared is not None and declared > limit:
            await self._reject(send)
            return

        received = 0
        response_started = False

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message.get("type") == "http.request":
                received += len(message.get("body") or b"")
                if received > limit:
                    raise _BodyTooLarge
            return message

        async def tracking_send(message: Message) -> None:
            nonlocal response_started
            if message.get("type") == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracking_send)
        except _BodyTooLarge:
            if not response_started:
                await self._reject(send)

    async def _reject(self, send: Send) -> None:
        limit_mb = self.max_bytes / (1024 * 1024)
        await _send_json(
            send,
            413,
            {"detail": f"Request body exceeds the {limit_mb:g} MB limit (ECOLENS_MAX_REQUEST_BODY_MB)."},
        )


class SecurityHeadersMiddleware:
    """Attach the browser hardening headers to every response.

    ``script-src`` and ``style-src`` allow ``'unsafe-inline'`` because the plain-JS
    pages carry one inline boot-fallback script (``public/app.html`` and friends) and
    React writes inline ``style`` attributes. Externalising that script would let
    ``script-src`` drop to ``'self'``; until then this is a documented weakening.
    """

    CONTENT_SECURITY_POLICY = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; "
        "font-src 'self' data:; "
        "connect-src 'self'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self'; "
        "object-src 'none'"
    )

    _HEADERS: tuple[tuple[bytes, bytes], ...] = (
        (b"x-content-type-options", b"nosniff"),
        (b"referrer-policy", b"strict-origin-when-cross-origin"),
        (b"permissions-policy", b"camera=(), microphone=(), geolocation=(), payment=()"),
        (b"x-frame-options", b"DENY"),
        (b"content-security-policy", CONTENT_SECURITY_POLICY.encode("ascii")),
    )

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message.get("type") == "http.response.start":
                headers = list(message.get("headers") or [])
                existing = {name.lower() for name, _ in headers}
                for name, value in self._HEADERS:
                    if name not in existing:
                        headers.append((name, value))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)


class RequestLoggingMiddleware:
    """Assign a request id, echo it, and write one structured access-log line."""

    def __init__(self, app: ASGIApp, *, json_logs: bool = True) -> None:
        self.app = app
        self.json_logs = json_logs

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = ""
        for name, value in scope.get("headers") or []:
            if name == b"x-request-id":
                candidate = value.decode("latin-1").strip()
                if re.fullmatch(r"[A-Za-z0-9._:-]{1,64}", candidate):
                    request_id = candidate
                break
        if not request_id:
            request_id = uuid.uuid4().hex

        started = time.perf_counter()
        status_holder = {"status": 500}

        async def send_capturing_status(message: Message) -> None:
            if message.get("type") == "http.response.start":
                status_holder["status"] = int(message.get("status", 500))
                headers = list(message.get("headers") or [])
                headers.append((b"x-request-id", request_id.encode("latin-1")))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, send_capturing_status)
        except Exception as exc:  # pragma: no cover - exercised through handlers
            self._log(scope, request_id, status_holder["status"], started, error=repr(exc))
            raise
        self._log(scope, request_id, status_holder["status"], started)

    def _log(
        self,
        scope: Scope,
        request_id: str,
        status: int,
        started: float,
        *,
        error: str = "",
    ) -> None:
        duration_ms = round((time.perf_counter() - started) * 1000.0, 2)
        client = scope.get("client") or ("", 0)
        record = {
            "request_id": request_id,
            "method": scope.get("method"),
            "path": scope.get("path"),
            "status": status,
            "duration_ms": duration_ms,
            "client": client[0] if client else "",
        }
        if error:
            record["error"] = error
        if self.json_logs:
            access_logger.info(json.dumps(record, separators=(",", ":")))
        else:
            access_logger.info(
                "%s %s %s %sms id=%s",
                record["method"],
                record["path"],
                status,
                duration_ms,
                request_id,
            )


class RateLimitMiddleware:
    """Per-client request limit on the expensive and paid routes.

    A shared store can be installed with ``ecolens.api.limits.set_rate_limiter``;
    the default counter is per process, so limits are per instance.
    """

    _CALCULATION_ROUTES = frozenset(
        {
            "/api/calculate",
            "/api/check",
            "/api/compare",
            "/api/explain",
            "/api/missing-factors",
            "/api/sensitivity",
            "/api/montecarlo",
            "/api/report",
            "/api/databases/calculate",
            "/api/databases/to-diagram",
            "/api/databases/provider-subdiagram",
        }
    )

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not config.rate_limit_enabled():
            await self.app(scope, receive, send)
            return
        # A CORS preflight is not the work being limited; counting it would let one
        # legitimate cross-origin call spend two slots and can block the OPTIONS itself.
        if scope.get("method") == "OPTIONS":
            await self.app(scope, receive, send)
            return

        path = scope.get("path") or ""
        if path.startswith("/api/agent/"):
            limit = config.agent_rate_limit_requests()
        elif path in self._CALCULATION_ROUTES:
            limit = config.rate_limit_requests()
        else:
            await self.app(scope, receive, send)
            return

        # Imported here so the module stays importable without FastAPI's Request.
        from ecolens.api.limits import get_rate_limiter, request_client_key

        client = request_client_key(scope.get("headers"), scope.get("client"))
        key = f"{client}|{path}"
        window = float(config.rate_limit_window_seconds())
        allowed, retry_after = get_rate_limiter().hit(key, limit=limit, window_seconds=window)
        if not allowed:
            await _send_json(
                send,
                429,
                {"detail": f"Rate limit exceeded: {limit} requests per {int(window)}s. Retry shortly."},
                extra_headers=[(b"retry-after", str(max(1, int(retry_after + 0.999))).encode("ascii"))],
            )
            return
        await self.app(scope, receive, send)
