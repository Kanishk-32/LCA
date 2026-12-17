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

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from ecolens.api.routes_agent import router as agent_router
from ecolens.api.routes_analysis import router as analysis_router
from ecolens.api.routes_calculation import router as calculation_router
from ecolens.api.routes_databases import router as databases_router
from ecolens.api.routes_library import router as library_router

app = FastAPI(
    title="EcoLens API",
    version="2.0.0",
    description="Stateless visual flow-based LCA calculation, validation, and database API.",
    redirect_slashes=False,
)


@app.middleware("http")
async def _no_cache_static_assets(request, call_next):
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store, max-age=0"
    return response


_raw_origins = os.environ.get("ECOLENS_CORS_ORIGINS", "*")
_cors_origins = [origin.strip() for origin in _raw_origins.split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(library_router)
app.include_router(calculation_router)
app.include_router(analysis_router)
app.include_router(databases_router)
app.include_router(agent_router)

_PUBLIC_DIR = Path(
    os.environ.get("ECOLENS_PUBLIC_DIR")
    or Path(__file__).resolve().parent.parent / "public"
)
if _PUBLIC_DIR.exists():
    app.mount("/", StaticFiles(directory=str(_PUBLIC_DIR), html=True), name="static")


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", "8000"))
    root_dir = str(Path(__file__).resolve().parent.parent)
    uvicorn.run("api.index:app", host="127.0.0.1", port=port, reload=True, app_dir=root_dir)
