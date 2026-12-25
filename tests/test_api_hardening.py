"""Round 4 hardening: hosted mode, request limits, CORS, headers, rate limits, agent budget."""

from __future__ import annotations

import json
import logging

import pytest
from fastapi.testclient import TestClient

from api.index import app
from ecolens import config
from ecolens.api.limits import (
    InMemoryAgentBudget,
    InMemoryRateLimiter,
    get_agent_budget,
    set_rate_limiter,
)
from ecolens.api.middleware import BodySizeLimitMiddleware, SecurityHeadersMiddleware
from ecolens.data_io import get_template


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def _small_diagram():
    return get_template("granular_urea_boundaries").diagram.model_dump(by_alias=True)


# --- R4-1: hosted mode refuses every store mutation -------------------------


def test_hosted_mode_returns_403_for_store_mutations(client: TestClient, monkeypatch) -> None:
    monkeypatch.setenv("ECOLENS_HOSTED_MODE", "1")
    assert config.hosted_mode() is True

    upload = client.post(
        "/api/databases/upload",
        json={"filename": "x.zip", "content_base64": "UEsDBAo="},
    )
    assert upload.status_code == 403
    assert "hosted mode" in upload.json()["detail"].lower()

    download = client.post(
        "/api/databases/download-url",
        json={"url": "https://example.org/db.zip"},
    )
    assert download.status_code == 403

    create = client.post(
        "/api/databases/processes",
        json={
            "db_id": "custom_local",
            "process_id": "p1",
            "name": "Test process",
            "unit": "kg",
            "amount": 1.0,
            "exchanges": [],
        },
    )
    assert create.status_code == 403

    delete = client.delete("/api/databases/processes/custom_local/p1")
    assert delete.status_code == 403


def test_hosted_mode_keeps_read_and_calculate_routes(client: TestClient, monkeypatch) -> None:
    monkeypatch.setenv("ECOLENS_HOSTED_MODE", "1")
    assert client.get("/api/databases/catalog").status_code == 200
    assert client.get("/api/templates").status_code == 200
    calc = client.post("/api/calculate", json=_small_diagram())
    assert calc.status_code == 200
    assert calc.json()["result"]["solution"]["total_impact"] > 0


def test_a_known_hosting_platform_is_hosted_by_default(monkeypatch) -> None:
    """A forgotten variable must not leave a deployed instance writable."""
    monkeypatch.delenv("ECOLENS_HOSTED_MODE", raising=False)
    for var in ("VERCEL", "K_SERVICE", "FLY_APP_NAME", "RENDER", "DYNO"):
        monkeypatch.delenv(var, raising=False)
    assert config.hosted_mode() is False
    monkeypatch.setenv("VERCEL", "1")
    assert config.hosted_mode() is True
    # The explicit flag always wins, in both directions.
    monkeypatch.setenv("ECOLENS_HOSTED_MODE", "0")
    assert config.hosted_mode() is False


def test_hosted_platform_blocks_store_mutations_without_the_flag(client: TestClient, monkeypatch) -> None:
    monkeypatch.delenv("ECOLENS_HOSTED_MODE", raising=False)
    monkeypatch.setenv("VERCEL", "1")
    response = client.post(
        "/api/databases/upload",
        json={"filename": "x.zip", "content_base64": "UEsDBAo="},
    )
    assert response.status_code == 403


def test_preflight_requests_do_not_spend_a_rate_limit_slot(client: TestClient, monkeypatch) -> None:
    monkeypatch.setenv("ECOLENS_HOSTED_MODE", "1")
    monkeypatch.setenv("ECOLENS_RATE_LIMIT_ENABLED", "1")
    monkeypatch.setenv("ECOLENS_RATE_LIMIT_REQUESTS", "1")
    monkeypatch.setenv("ECOLENS_RATE_LIMIT_WINDOW_SECONDS", "60")
    client.options("/api/calculate", headers={"Origin": "https://example.org"})
    client.options("/api/calculate", headers={"Origin": "https://example.org"})
    diagram = _small_diagram()
    assert client.post("/api/calculate", json=diagram).status_code == 200


def test_local_mode_keeps_mutations_enabled(client: TestClient, monkeypatch) -> None:
    monkeypatch.delenv("ECOLENS_HOSTED_MODE", raising=False)
    assert config.hosted_mode() is False
    # An empty custom-process store answers 404 rather than the hosted-mode 403.
    assert client.delete("/api/databases/processes/custom_local/p1").status_code in {200, 404}


# --- R4-1: request body size ------------------------------------------------


def test_body_limit_rejects_large_content_length(client: TestClient) -> None:
    payload = "x" * (config.max_request_body_mb() * 1024 * 1024 + 1024)
    response = client.post(
        "/api/calculate",
        content=payload,
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 413
    assert "limit" in response.json()["detail"].lower()


class _StreamingApp:
    """Minimal ASGI app that drains the body, to exercise the streaming guard."""

    async def __call__(self, scope, receive, send) -> None:  # noqa: ANN001
        while True:
            message = await receive()
            if message["type"] != "http.request" or message.get("more_body") is False:
                break
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})


def test_body_limit_counts_chunked_uploads_without_content_length() -> None:
    import asyncio

    middleware = BodySizeLimitMiddleware(_StreamingApp(), max_bytes=16)
    chunks = [b"a" * 10, b"b" * 10]

    async def receive():  # noqa: ANN202
        if chunks:
            body = chunks.pop(0)
            return {"type": "http.request", "body": body, "more_body": bool(chunks)}
        return {"type": "http.request", "body": b"", "more_body": False}

    sent: list[dict] = []

    async def send(message):  # noqa: ANN001
        sent.append(message)

    scope = {"type": "http", "method": "POST", "path": "/x", "headers": []}
    asyncio.run(middleware(scope, receive, send))
    assert sent[0]["status"] == 413


# --- R4-1: diagram, Monte Carlo and sensitivity caps ------------------------


def test_diagram_node_cap_returns_422(client: TestClient, monkeypatch) -> None:
    diagram = _small_diagram()
    assert len(diagram["nodes"]) > 3
    monkeypatch.setenv("ECOLENS_MAX_DIAGRAM_NODES", "3")
    response = client.post("/api/calculate", json=diagram)
    assert response.status_code == 422
    assert "ECOLENS_MAX_DIAGRAM_NODES" in json.dumps(response.json())


def test_diagram_edge_cap_returns_422(client: TestClient, monkeypatch) -> None:
    diagram = _small_diagram()
    monkeypatch.setenv("ECOLENS_MAX_DIAGRAM_EDGES", "2")
    response = client.post("/api/calculate", json=diagram)
    assert response.status_code == 422
    assert "ECOLENS_MAX_DIAGRAM_EDGES" in json.dumps(response.json())


def test_monte_carlo_iteration_ceiling(client: TestClient, monkeypatch) -> None:
    monkeypatch.setenv("ECOLENS_MC_MAX_ITERATIONS", "50")
    response = client.post(
        "/api/montecarlo",
        json={"diagram": _small_diagram(), "iterations": 500},
    )
    assert response.status_code == 422
    assert "iterations must be between" in json.dumps(response.json())


def test_sensitivity_step_ceiling(client: TestClient, monkeypatch) -> None:
    monkeypatch.setenv("ECOLENS_SENSITIVITY_MAX_STEPS", "3")
    response = client.post(
        "/api/sensitivity",
        json={"diagram": _small_diagram(), "steps": 7},
    )
    assert response.status_code == 422
    assert "ECOLENS_SENSITIVITY_MAX_STEPS" in json.dumps(response.json())


# --- R4-1: CORS -------------------------------------------------------------


def test_cors_defaults_to_same_origin_only(client: TestClient, monkeypatch) -> None:
    monkeypatch.delenv("ECOLENS_CORS_ORIGINS", raising=False)
    monkeypatch.delenv("ECOLENS_ENV", raising=False)
    assert config.env_name() == "production"
    assert config.cors_origins() == []

    response = client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert response.status_code == 200
    assert "access-control-allow-origin" not in {k.lower() for k in response.headers}


def test_cors_star_only_in_development(monkeypatch) -> None:
    monkeypatch.delenv("ECOLENS_CORS_ORIGINS", raising=False)
    monkeypatch.setenv("ECOLENS_ENV", "development")
    assert config.cors_origins() == ["*"]


def test_cors_explicit_origin_list(monkeypatch) -> None:
    monkeypatch.setenv("ECOLENS_CORS_ORIGINS", "https://ecolens.app, https://www.ecolens.app")
    assert config.cors_origins() == ["https://ecolens.app", "https://www.ecolens.app"]


# --- R4-1: security headers -------------------------------------------------


def test_security_headers_present_on_api_and_static(client: TestClient) -> None:
    for path in ("/api/health", "/app.html"):
        response = client.get(path)
        assert response.status_code == 200, path
        headers = {k.lower(): v for k, v in response.headers.items()}
        assert headers["x-content-type-options"] == "nosniff"
        assert headers["referrer-policy"] == "strict-origin-when-cross-origin"
        assert "frame-ancestors 'none'" in headers["content-security-policy"]
        assert "object-src 'none'" in headers["content-security-policy"]
        assert headers["x-frame-options"] == "DENY"
        assert "camera=()" in headers["permissions-policy"]


def test_security_headers_do_not_duplicate_an_existing_header() -> None:
    import asyncio

    class _App:
        async def __call__(self, scope, receive, send) -> None:  # noqa: ANN001
            await send(
                {
                    "type": "http.response.start",
                    "status": 200,
                    "headers": [(b"x-content-type-options", b"custom")],
                }
            )
            await send({"type": "http.response.body", "body": b""})

    sent: list[dict] = []

    async def send(message):  # noqa: ANN001
        sent.append(message)

    async def receive():  # noqa: ANN202
        return {"type": "http.request", "body": b""}

    middleware = SecurityHeadersMiddleware(_App())
    asyncio.run(middleware({"type": "http", "method": "GET", "path": "/", "headers": []}, receive, send))
    values = [v for name, v in sent[0]["headers"] if name == b"x-content-type-options"]
    assert values == [b"custom"]


# --- R4-1: request id + structured logging ---------------------------------


def test_request_id_is_echoed_and_logged(client: TestClient, caplog) -> None:
    with caplog.at_level(logging.INFO, logger="ecolens.request"):
        response = client.get("/api/health")
    assert response.status_code == 200
    assert response.headers["x-request-id"]
    records = [json.loads(r.message) for r in caplog.records if r.name == "ecolens.request"]
    assert records, "no access log line was written"
    assert records[-1]["path"] == "/api/health"
    assert records[-1]["status"] == 200
    assert records[-1]["request_id"] == response.headers["x-request-id"]
    assert records[-1]["duration_ms"] >= 0


def test_request_id_from_header_is_preserved(client: TestClient) -> None:
    response = client.get("/api/health", headers={"X-Request-ID": "abc123"})
    assert response.headers["x-request-id"] == "abc123"


def test_invalid_request_id_header_is_replaced(client: TestClient) -> None:
    response = client.get("/api/health", headers={"X-Request-ID": "bad id; injected"})
    assert response.headers["x-request-id"] != "bad id; injected"
    assert len(response.headers["x-request-id"]) == 32


# --- R4-1: rate limiting ----------------------------------------------------


def test_rate_limiter_counts_per_key_within_window() -> None:
    limiter = InMemoryRateLimiter()
    assert limiter.hit("a", limit=2, window_seconds=60)[0] is True
    assert limiter.hit("a", limit=2, window_seconds=60)[0] is True
    allowed, retry_after = limiter.hit("a", limit=2, window_seconds=60)
    assert allowed is False
    assert retry_after > 0
    # A different bucket is unaffected.
    assert limiter.hit("b", limit=2, window_seconds=60)[0] is True


def test_rate_limit_is_off_for_local_runs(monkeypatch) -> None:
    monkeypatch.delenv("ECOLENS_HOSTED_MODE", raising=False)
    monkeypatch.delenv("ECOLENS_RATE_LIMIT_ENABLED", raising=False)
    assert config.rate_limit_enabled() is False


def test_calculation_routes_are_rate_limited_in_hosted_mode(client: TestClient, monkeypatch) -> None:
    monkeypatch.setenv("ECOLENS_HOSTED_MODE", "1")
    monkeypatch.setenv("ECOLENS_RATE_LIMIT_ENABLED", "1")
    monkeypatch.setenv("ECOLENS_RATE_LIMIT_REQUESTS", "2")
    monkeypatch.setenv("ECOLENS_RATE_LIMIT_WINDOW_SECONDS", "60")

    diagram = _small_diagram()
    assert client.post("/api/calculate", json=diagram).status_code == 200
    assert client.post("/api/calculate", json=diagram).status_code == 200
    blocked = client.post("/api/calculate", json=diagram)
    assert blocked.status_code == 429
    assert "rate limit" in blocked.json()["detail"].lower()
    assert int(blocked.headers["retry-after"]) >= 1
    # A different route keeps its own bucket.
    assert client.get("/api/templates").status_code == 200


def test_rate_limiter_is_replaceable_for_a_shared_store(client: TestClient, monkeypatch) -> None:
    seen: list[str] = []

    class RecordingLimiter:
        def hit(self, key: str, *, limit: int, window_seconds: float):
            seen.append(key)
            return True, 0.0

    set_rate_limiter(RecordingLimiter())
    monkeypatch.setenv("ECOLENS_HOSTED_MODE", "1")
    monkeypatch.setenv("ECOLENS_RATE_LIMIT_ENABLED", "1")
    assert client.post("/api/calculate", json=_small_diagram()).status_code == 200
    assert seen and seen[0].endswith("/api/calculate")


# --- R4-1: agent kill switch and daily budget -------------------------------


def test_agent_kill_switch_disables_agent_routes(client: TestClient, monkeypatch) -> None:
    monkeypatch.setenv("ECOLENS_AGENT_ENABLED", "0")
    assert client.get("/api/agent/status").status_code == 403
    for path in ("/api/agent/suggest", "/api/agent/turn"):
        response = client.post(path, json={"prompt": "1 t urea"})
        assert response.status_code == 403, path
        assert "disabled" in response.json()["detail"].lower()
    # Calculation routes are unaffected by the agent switch.
    assert client.post("/api/calculate", json=_small_diagram()).status_code == 200


def test_agent_daily_budget_is_enforced(client: TestClient, monkeypatch) -> None:
    monkeypatch.setenv("ECOLENS_AGENT_ENABLED", "1")
    monkeypatch.setenv("ECOLENS_AGENT_DAILY_LIMIT", "2")
    assert client.get("/api/agent/status").status_code == 200
    assert client.get("/api/agent/status").status_code == 200
    turn = {"action": "start", "user_input": "hi", "data_mode": "no_database"}
    assert client.post("/api/agent/turn", json=turn).status_code == 200
    assert client.post("/api/agent/turn", json=turn).status_code == 200
    blocked = client.post("/api/agent/turn", json=turn)
    assert client.get("/api/agent/status").status_code == 200
    assert blocked.status_code == 429
    assert "daily budget" in blocked.json()["detail"].lower()


def test_agent_daily_budget_resets_on_a_new_day() -> None:
    budget = InMemoryAgentBudget()
    assert budget.consume(1) == (True, 1)
    assert budget.consume(1)[0] is False
    budget._day = "1970-01-01"  # simulate the clock rolling past UTC midnight
    assert budget.consume(1) == (True, 1)


def test_agent_budget_defaults_to_finite_only_when_hosted(monkeypatch) -> None:
    monkeypatch.delenv("ECOLENS_AGENT_DAILY_LIMIT", raising=False)
    monkeypatch.delenv("ECOLENS_HOSTED_MODE", raising=False)
    assert config.agent_daily_limit() == 0
    monkeypatch.setenv("ECOLENS_HOSTED_MODE", "1")
    assert config.agent_daily_limit() > 0
    assert get_agent_budget() is not None


# --- R4-3: readiness --------------------------------------------------------


def test_ready_reports_checks(client: TestClient) -> None:
    response = client.get("/api/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["checks"] == {"data_dir": True, "templates": True, "methods": True}


def test_ready_fails_when_templates_cannot_load(client: TestClient, monkeypatch) -> None:
    def _boom():
        raise FileNotFoundError("templates missing")

    monkeypatch.setattr("ecolens.api.routes_library.load_templates", _boom)
    response = client.get("/api/ready")
    assert response.status_code == 503
    assert response.json()["checks"]["templates"] is False
