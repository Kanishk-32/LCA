from __future__ import annotations

import os
import sys
from pathlib import Path

_SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from ecolens.api.routes_analysis import router as analysis_router
from ecolens.api.routes_calculation import router as calculation_router
from ecolens.api.routes_databases import router as databases_router
from ecolens.api.routes_library import router as library_router

app = FastAPI(
    title="EcoLens API",
    version="0.1.0",
    description="Stateless visual flow-based LCA calculation, validation, and database API.",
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

_PUBLIC_DIR = Path(__file__).resolve().parent.parent / "public"
if _PUBLIC_DIR.exists():
    app.mount("/", StaticFiles(directory=str(_PUBLIC_DIR), html=True), name="static")


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", "8000"))
    root_dir = str(Path(__file__).resolve().parent.parent)
    uvicorn.run("api.index:app", host="127.0.0.1", port=port, reload=True, app_dir=root_dir)
