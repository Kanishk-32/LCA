from __future__ import annotations

import os
import sys
from pathlib import Path

_ROOT_DIR = Path(__file__).resolve().parent.parent
for _src_candidate in (_ROOT_DIR / "src", Path.cwd() / "src"):
    if _src_candidate.exists() and str(_src_candidate) not in sys.path:
        sys.path.insert(0, str(_src_candidate))

_DATA_DIR = _ROOT_DIR / "data"
if _DATA_DIR.exists() and not os.environ.get("ECOLENS_DATA_DIR"):
    os.environ["ECOLENS_DATA_DIR"] = str(_DATA_DIR)


def _load_local_env_file(env_path: Path) -> None:
    """Load simple KEY=VALUE lines from a local .env file without overriding real env vars."""
    if not env_path.is_file() or "pytest" in sys.modules or os.environ.get("PYTEST_CURRENT_TEST"):
        return
    try:
        for raw in env_path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val
    except OSError:
        return


_load_local_env_file(_ROOT_DIR / ".env")

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from ecolens import config
from ecolens.api.middleware import (
    BodySizeLimitMiddleware,
    RateLimitMiddleware,
    RequestLoggingMiddleware,
    SecurityHeadersMiddleware,
)
from ecolens.api.routes_agent import router as agent_router
from ecolens.api.routes_analysis import router as analysis_router
from ecolens.api.routes_calculation import router as calculation_router
from ecolens.api.routes_databases import router as databases_router
from ecolens.api.routes_library import router as library_router

logging.basicConfig(
    level=getattr(logging, config.log_level(), logging.INFO),
    format="%(message)s",
)

_sentry_dsn = config.sentry_dsn()
if _sentry_dsn:
    try:  # Optional: error tracking stays off unless the SDK is installed.
        import sentry_sdk

        sentry_sdk.init(dsn=_sentry_dsn, traces_sample_rate=0.0, send_default_pii=False)
    except ImportError:  # pragma: no cover - depends on the deployment image
        logging.getLogger("ecolens").warning(
            "SENTRY_DSN is set but sentry-sdk is not installed; error reporting disabled."
        )

app = FastAPI(
    title="EcoLens API",
    version="2.2.0",
    description="Stateless visual flow-based LCA calculation, validation, and database API.",
    redirect_slashes=False,
)


@app.middleware("http")
async def _no_cache_static_assets(request, call_next):
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store, max-age=0"
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=config.cors_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Accept", "X-Request-ID"],
)

app.include_router(library_router)
app.include_router(calculation_router)
app.include_router(analysis_router)
app.include_router(databases_router)
app.include_router(agent_router)

# Added last = outermost: the body limit runs before anything reads the payload,
# the rate limiter before the work starts, and logging wraps the whole stack.
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(BodySizeLimitMiddleware, max_bytes=config.max_request_body_mb() * 1024 * 1024)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(RequestLoggingMiddleware, json_logs=config.log_json())

_PUBLIC_DIR = Path(
    os.environ.get("ECOLENS_PUBLIC_DIR")
    or Path(__file__).resolve().parent.parent / "public"
)
if _PUBLIC_DIR.exists():
    app.mount("/", StaticFiles(directory=str(_PUBLIC_DIR), html=True), name="static")


if __name__ == "__main__":
    import uvicorn

    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    reload_enabled = os.environ.get("RELOAD", "").strip().lower() in {"1", "true", "yes", "on"}
    root_dir = str(Path(__file__).resolve().parent.parent)
    uvicorn.run("api.index:app", host=host, port=port, reload=reload_enabled, app_dir=root_dir)
