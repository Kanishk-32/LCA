from __future__ import annotations

import base64
import ipaddress
from pathlib import Path
import socket
from typing import Any, Optional
import urllib.error
import urllib.parse
import urllib.request

from fastapi import APIRouter, HTTPException

from ecolens.config import (
    default_search_limit,
    download_timeout_seconds,
    max_download_mb,
    max_search_limit,
)
from ecolens.databases import (
    CreateCustomProcessRequest,
    DatabaseDownloadRequest,
    DatabaseInfo,
    DatabaseStore,
    DatabaseUploadRequest,
    DbProcessDetail,
    DbProcessSummary,
    ProcessToDiagramRequest,
    ProductSystemRequest,
    ProductSystemResult,
    PublicDatabaseCatalogEntry,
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


_PUBLIC_DATABASE_CATALOG: tuple[PublicDatabaseCatalogEntry, ...] = (
    PublicDatabaseCatalogEntry(
        id="zenodo-sodium_ion_battery_lca",
        name="Sodium-Ion & Li-Ion Battery LCI (Zenodo 4742246)",
        format="olca_jsonld",
        region="RER / GLO",
        processes_hint="46 battery unit processes",
        url="https://zenodo.org/api/records/4742246/files/SIB-LCA-Update_2021_JSON-LD-Export_ei371_2021-08-15.zip/content",
        direct_zip=True,
        description="CC-BY 4.0 peer-reviewed openLCA JSON-LD export for Sodium-Ion (SIB) & electrode precursors.",
    ),
    PublicDatabaseCatalogEntry(
        id="zenodo-fusion_gold_foreground_lca",
        name="Fusion Blanket Gold Foreground LCI (Zenodo 24760070)",
        format="olca_jsonld",
        region="GLO",
        processes_hint="10 unit processes (nested JSON-LD)",
        url="https://www.lcacommons.gov/lca-collaboration/search",
        direct_zip=False,
        description="CC-BY 4.0 openLCA model (already bundled in EcoLens Full Pack & local workspace).",
    ),
    PublicDatabaseCatalogEntry(
        id="federal_lca_commons",
        name="Federal LCA Commons (USLCI, NIST, USEPA, DOE)",
        format="olca_jsonld",
        region="US",
        processes_hint="15,000+ open unit processes",
        url="https://www.lcacommons.gov/lca-collaboration/search",
        direct_zip=False,
        description="Browse US agency repositories and export as JSON-LD (.zip), then upload directly here.",
    ),
    PublicDatabaseCatalogEntry(
        id="openlca_nexus_elcd",
        name="ELCD 3.2 — European Reference Life Cycle Data (Nexus)",
        format="olca_jsonld",
        region="EU",
        processes_hint="500+ EU energy, materials & transport",
        url="https://nexus.openlca.org/database/ELCD",
        direct_zip=False,
        description="Free European Commission JRC dataset on openLCA Nexus (free account -> export JSON-LD .zip -> upload).",
    ),
    PublicDatabaseCatalogEntry(
        id="openlca_nexus_ozlci",
        name="OzLCI 2019 — Australian Life Cycle Inventory (Nexus)",
        format="olca_jsonld",
        region="AU",
        processes_hint="Australia energy & materials",
        url="https://nexus.openlca.org/database/OzLCI2019",
        direct_zip=False,
        description="Free Australian national LCI repository via openLCA Nexus (export JSON-LD .zip -> upload here).",
    ),
    PublicDatabaseCatalogEntry(
        id="openlca_nexus_agribalyse",
        name="Agribalyse 3.2 Core — Agri-Food LCI (ADEME / Nexus)",
        format="olca_jsonld",
        region="FR / EU",
        processes_hint="2,500+ food & farming processes",
        url="https://nexus.openlca.org/database/Agribalyse",
        direct_zip=False,
        description="Free French ADEME agricultural & food LCI database on openLCA Nexus (export JSON-LD .zip -> upload).",
    ),
    PublicDatabaseCatalogEntry(
        id="oekobaudat",
        name="ÖKOBAUDAT — German Sustainable Construction Portal",
        format="olca_jsonld / ILCD",
        region="DE / EU",
        processes_hint="1,400+ construction & EPD datasets",
        url="https://www.oekobaudat.de/en/service/downloads.html",
        direct_zip=False,
        description="German Federal Ministry construction materials database (convert to openLCA JSON-LD .zip to import).",
    ),
)


def _validate_public_https_url(url: str) -> urllib.parse.ParseResult:
    parsed = urllib.parse.urlparse(url.strip())
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise ValueError("Only valid https:// URLs are permitted for remote database downloads.")
    host = parsed.hostname.lower()
    if host in {"localhost", "localhost.localdomain"}:
        raise ValueError("Localhost URLs are not permitted.")
    try:
        infos = socket.getaddrinfo(host, parsed.port or 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError(f"Could not resolve host '{host}': {exc}") from exc
    for info in infos:
        ip_str = info[4][0]
        ip_obj = ipaddress.ip_address(ip_str)
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            raise ValueError("Refused connection to non-public IP address.")
    return parsed


@router.get("/api/databases/catalog", response_model=list[PublicDatabaseCatalogEntry])
def api_database_catalog() -> list[PublicDatabaseCatalogEntry]:
    """Return curated open-access LCA databases available for direct download or upload."""
    return list(_PUBLIC_DATABASE_CATALOG)


@router.post("/api/databases/processes", response_model=DbProcessDetail, status_code=201)
def api_create_custom_process(request: CreateCustomProcessRequest) -> DbProcessDetail:
    """Create and persist a new custom unit process with technosphere inputs and elementary emissions."""
    store = _get_db_store()
    try:
        return store.create_custom_process(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.delete("/api/databases/processes/{db_id}/{process_id}")
def api_delete_custom_process(db_id: str, process_id: str) -> dict[str, Any]:
    """Delete a user-authored custom unit process."""
    store = _get_db_store()
    try:
        deleted = store.delete_custom_process(db_id, process_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Custom process store is empty.")
        return {"deleted": True, "db_id": db_id, "process_id": process_id}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/api/databases/upload", response_model=DatabaseInfo)
def api_upload_database(request: DatabaseUploadRequest) -> DatabaseInfo:
    """Upload and index an openLCA JSON-LD or EcoSpold v1 .zip archive."""
    store = _get_db_store()
    raw_b64 = request.content_base64.split(",", 1)[-1].strip()
    try:
        raw_bytes = base64.b64decode(raw_b64, validate=True)
    except Exception as exc:
        raise HTTPException(status_code=422, detail="Invalid base64 archive payload.") from exc
    try:
        return store.import_zip_bytes(request.filename, raw_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/api/databases/download-url", response_model=DatabaseInfo)
def api_download_database_url(request: DatabaseDownloadRequest) -> DatabaseInfo:
    """Download a public HTTPS .zip openLCA JSON-LD or EcoSpold v1 database archive and index it live."""
    store = _get_db_store()
    try:
        parsed = _validate_public_https_url(request.url)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    download_limit_mb = max_download_mb()
    max_bytes = download_limit_mb * 1024 * 1024
    req = urllib.request.Request(
        request.url.strip(),
        headers={"User-Agent": "EcoLens-LCA/1.0"},
    )
    chunks: list[bytes] = []
    total = 0
    try:
        with urllib.request.urlopen(req, timeout=download_timeout_seconds()) as resp:
            cd = resp.headers.get("Content-Disposition") or ""
            inferred_name = request.filename
            if not inferred_name and "filename=" in cd:
                inferred_name = cd.split("filename=", 1)[-1].strip().strip('"').strip("'")
            if not inferred_name:
                tail = Path(parsed.path).name
                if tail and tail.lower() != "content":
                    inferred_name = tail
                else:
                    parts = [p for p in Path(parsed.path).parts if p not in {"/", "content"}]
                    inferred_name = parts[-1] if parts else "downloaded_database.zip"
            if not inferred_name.lower().endswith(".zip"):
                inferred_name = f"{inferred_name}.zip"

            while True:
                buf = resp.read(256 * 1024)
                if not buf:
                    break
                total += len(buf)
                if total > max_bytes:
                    raise ValueError(f"Remote archive exceeds the {download_limit_mb} MB download limit.")
                chunks.append(buf)
    except urllib.error.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Remote server returned HTTP {exc.code}.") from exc
    except urllib.error.URLError as exc:
        raise HTTPException(status_code=502, detail=f"Failed to download remote database: {exc.reason}") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    try:
        return store.import_zip_bytes(inferred_name, b"".join(chunks))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
