from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, HTTPException

from ecolens.config import default_search_limit, max_search_limit
from ecolens.databases import (
    DatabaseStore,
    DbProcessDetail,
    DbProcessSummary,
    ProcessToDiagramRequest,
    ProductSystemRequest,
    ProductSystemResult,
    build_provider_subdiagram,
    process_to_diagram,
    solve_database_process,
)
from ecolens.models import ProjectDiagram

router = APIRouter()

_db_store: Optional[DatabaseStore] = None


def _get_db_store() -> DatabaseStore:
    """Return a lazily initialized singleton DatabaseStore."""
    global _db_store
    if _db_store is None:
        _db_store = DatabaseStore()
    return _db_store


@router.get("/api/databases")
def api_list_databases() -> dict[str, Any]:
    """List indexed LCA databases, .zolca status, and available process filters."""
    store = _get_db_store()
    dbs = store.list_databases()
    return {
        "databases": [db.model_dump() for db in dbs],
        "geographies": store.list_geographies(),
        "categories": store.list_categories(),
        "methods": [m.model_dump() for m in store.list_lcia_methods()],
    }


@router.get("/api/databases/processes", response_model=list[DbProcessSummary])
def api_search_database_processes(
    q: str = "",
    db_id: Optional[str] = None,
    geography: Optional[str] = None,
    category: Optional[str] = None,
    limit: Optional[int] = None,
    offset: int = 0,
) -> list[DbProcessSummary]:
    """Search indexed database unit processes with geography and category filters."""
    store = _get_db_store()
    requested = default_search_limit() if limit is None else limit
    return store.search_processes(
        q=q,
        db_id=db_id or None,
        geography=geography or None,
        category=category or None,
        limit=max(1, min(requested, max_search_limit())),
        offset=max(0, offset),
    )


@router.get("/api/databases/processes/{db_id}/{process_id}", response_model=DbProcessDetail)
def api_get_database_process(db_id: str, process_id: str) -> DbProcessDetail:
    """Return full exchanges and benchmarks for a single database unit process."""
    store = _get_db_store()
    try:
        return store.get_process(db_id, process_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/api/databases/methods")
def api_list_database_methods() -> list[dict[str, Any]]:
    """List indexed ecoinvent / openLCA JSON-LD LCIA methods and their categories."""
    store = _get_db_store()
    return [m.model_dump() for m in store.list_lcia_methods()]


@router.post("/api/databases/calculate", response_model=ProductSystemResult)
def api_calculate_database_process(request: ProductSystemRequest) -> ProductSystemResult:
    """Solve an openLCA-style recursive product system (A^-1 f, Bs, Cg) from indexed databases."""
    store = _get_db_store()
    try:
        return solve_database_process(store, request)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/api/databases/to-diagram", response_model=ProjectDiagram)
def api_database_process_to_diagram(request: ProcessToDiagramRequest) -> ProjectDiagram:
    """Convert a database unit process and its immediate upstream chain into an editable EcoLens ProjectDiagram."""
    store = _get_db_store()
    try:
        return process_to_diagram(store, request)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/api/databases/provider-subdiagram")
def api_database_provider_subdiagram(request: ProcessToDiagramRequest) -> dict[str, Any]:
    """Return a per-unit nested sub_diagram payload for linking a real DB provider onto a canvas node."""
    store = _get_db_store()
    try:
        return build_provider_subdiagram(store, request)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
