from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse

from ecolens import config
from ecolens.config import get_data_dir
from ecolens.data_io import (
    TemplateEntry,
    get_blueprint,
    get_template,
    load_blueprints,
    load_flows,
    load_grid_factors,
    load_methods,
    load_processes,
    load_scopes,
    load_templates,
    load_units,
)
from ecolens.data_io.grid import UnknownRegionError, fetch_live_grid_intensity

router = APIRouter()


@router.get("/api/health")
def health() -> dict[str, str]:
    """Liveness check for local development and serverless deployment."""
    return {"status": "ok"}


@router.get("/api/ready")
def ready() -> JSONResponse:
    """Readiness check: the data directory is readable and the templates load."""
    checks: dict[str, bool] = {}
    data_dir = get_data_dir()
    checks["data_dir"] = data_dir.is_dir() and os.access(data_dir, os.R_OK)
    try:
        checks["templates"] = len(load_templates()) > 0
    except (FileNotFoundError, ValueError):
        checks["templates"] = False
    try:
        checks["methods"] = len(load_methods()) > 0
    except (FileNotFoundError, ValueError):
        checks["methods"] = False

    ok = all(checks.values())
    return JSONResponse(
        status_code=200 if ok else 503,
        content={"status": "ready" if ok else "not_ready", "checks": checks, "data_dir": str(data_dir)},
    )


@router.get("/api/config")
def read_runtime_config() -> dict[str, Any]:
    """Expose the env-driven defaults the UI should use for new projects."""
    return {
        "default_method": config.default_method_id(),
        "default_scope": config.default_scope_id(),
        "default_unit": config.default_unit(),
        "grid_region": config.default_grid_region(),
        "mass_balance_tolerance_pct": config.default_mass_balance_tolerance_pct(),
        "energy_balance_tolerance_pct": config.default_energy_balance_tolerance_pct(),
        "dqi_score": config.default_dqi_score(),
        "uncertainty_sd95": config.default_uncertainty_sd95(),
        "uncertainty_sd_pct": config.default_uncertainty_sd_pct(),
        "infra_facilities": config.default_infrastructure_facilities(),
        "infra_annual_production": config.default_infrastructure_annual_production(),
        "infra_lifetime_years": config.default_infrastructure_lifetime_years(),
        "mc_iterations": config.default_mc_iterations(),
        "mc_min_iterations": config.min_mc_iterations(),
        "mc_max_iterations": config.max_mc_iterations(),
        "sensitivity_steps": config.default_sensitivity_steps(),
        "sensitivity_swing_pct": config.default_sensitivity_swing_pct(),
        "search_limit": config.default_search_limit(),
        "max_search_limit": config.max_search_limit(),
        "max_upload_mb": config.max_upload_mb(),
        "product_system_depth": config.default_product_system_depth(),
        "product_system_max_processes": config.default_product_system_max_processes(),
        "pack_max_processes": config.default_pack_max_processes(),
        "pack_max_depth": config.default_pack_max_depth(),
        "desktop_dmg_filename": config.desktop_dmg_filename(),
        "desktop_dmg_url": config.desktop_dmg_url(),
        "desktop_win_filename": config.desktop_win_filename(),
        "desktop_win_url": config.desktop_win_url(),
    }


@router.get("/api/library/grid-live")
def read_live_grid_factor(target: str = "GB_LIVE") -> dict[str, Any]:
    """Fetch live or latest published electricity carbon intensity for a country or GB_LIVE."""
    try:
        return fetch_live_grid_intensity(target)
    except UnknownRegionError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Live grid fetch failed: {exc}") from exc


@router.get("/api/library/{kind}")
def read_library(kind: str) -> Any:
    """Return starter processes, flows, units, impact methods, scopes, blueprints, or grid regions."""
    loaders: dict[str, Callable[[], Any]] = {
        "processes": load_processes,
        "flows": load_flows,
        "units": load_units,
        "blueprints": load_blueprints,
        "methods": lambda: list(load_methods().values()),
        "scopes": load_scopes,
        "grid_regions": lambda: [
            {
                "region": g.region,
                "co2_per_mwh": g.co2_per_mwh,
                "boundary": g.boundary,
                "source": g.source,
                "data_type": g.data_type,
                "license": g.license,
                "emission_factors": g.emission_factors,
            }
            for g in load_grid_factors().values()
        ],
    }
    loader = loaders.get(kind)
    if loader is None:
        raise HTTPException(
            status_code=404,
            detail=(
                f"Unknown library kind '{kind}'. Choose processes, flows, units, "
                "blueprints, methods, scopes, or grid_regions."
            ),
        )
    try:
        return loader()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/api/blueprints", response_model=list[TemplateEntry])
def read_blueprints() -> list[TemplateEntry]:
    """Return generic lifecycle starting blueprints for any LCA use case."""
    try:
        return load_blueprints()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/api/blueprints/{blueprint_id}", response_model=TemplateEntry)
def read_blueprint(blueprint_id: str) -> TemplateEntry:
    """Return a single generic starting blueprint by ID."""
    try:
        return get_blueprint(blueprint_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/api/templates", response_model=list[TemplateEntry])
def read_templates() -> list[TemplateEntry]:
    """Return available starter project templates."""
    try:
        return load_templates()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/api/templates/{template_id}", response_model=TemplateEntry)
def read_template(template_id: str) -> TemplateEntry:
    """Return a single starter project template by ID."""
    try:
        return get_template(template_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/api/docs/glossary")
def api_get_glossary() -> list[dict[str, str]]:
    """Return LCA glossary terms parsed directly from docs/glossary.md."""
    candidates = [
        get_data_dir().parent / "docs" / "glossary.md",
        Path(__file__).resolve().parents[3] / "docs" / "glossary.md",
    ]
    glossary_path = next((p for p in candidates if p.exists()), None)
    if glossary_path is None:
        return []
    entries: list[dict[str, str]] = []
    for raw_line in glossary_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line.startswith("|") or line.startswith("| Term") or line.startswith("|---"):
            continue
        cells = [c.strip().strip("*") for c in line.strip("|").split("|")]
        if len(cells) >= 3 and cells[0]:
            entries.append({"term": cells[0], "meaning": cells[1], "mapping": cells[2]})
    return entries


def _serve_desktop_download(
    local_path: Optional[Path],
    remote_url: str,
    media_type: str,
    missing_detail: str,
) -> Any:
    """Serve a locally built desktop installer or redirect to a configured remote release URL."""
    if local_path is not None:
        return FileResponse(
            path=str(local_path),
            filename=local_path.name,
            media_type=media_type,
        )
    if remote_url and remote_url.startswith(("http://", "https://")):
        return RedirectResponse(url=remote_url, status_code=302)
    raise HTTPException(status_code=404, detail=missing_detail)


@router.get("/api/downloads/desktop-dmg")
def api_download_desktop_dmg() -> Any:
    """Serve the built local macOS DMG installer or redirect to ECOLENS_DMG_URL."""
    return _serve_desktop_download(
        local_path=config.desktop_dmg_path(),
        remote_url=config.desktop_dmg_url(),
        media_type="application/x-apple-diskimage",
        missing_detail="Desktop DMG installer is not available on this host. Set ECOLENS_DMG_URL or build desktop/dist/*.dmg.",
    )


@router.get("/api/downloads/desktop-win")
def api_download_desktop_win() -> Any:
    """Serve the built local Windows EXE installer or redirect to ECOLENS_WIN_URL."""
    return _serve_desktop_download(
        local_path=config.desktop_win_path(),
        remote_url=config.desktop_win_url(),
        media_type="application/vnd.microsoft.portable-executable",
        missing_detail="Windows EXE installer is not available on this host. Set ECOLENS_WIN_URL or build desktop/dist/*.exe.",
    )
