from __future__ import annotations

import gzip
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile
from typing import Optional
import uuid
import zipfile
import zlib

from ecolens.config import download_timeout_seconds, ecospold_db_id, geo_priority, max_upload_mb, pack_download_url
from ecolens.data_io.importers import MAX_XML_BYTES, read_zip_member_bounded
from ecolens.data_io.paths import get_data_dir

logger = logging.getLogger(__name__)
from ecolens.databases.ecospold1 import iter_ecospold1_zip
from ecolens.databases.ilcd import iter_ilcd_processes
from ecolens.databases.lcia_results_xlsx import parse_bafu_lcia_results_zip
from ecolens.databases.olca_jsonld import iter_jsonld_lcia_methods, iter_jsonld_processes
from ecolens.databases.schema import (
    CreateCustomProcessRequest,
    DatabaseInfo,
    DbExchange,
    DbLciaCategoryInfo,
    DbLciaMethodInfo,
    DbProcessDetail,
    DbProcessSummary,
)
from ecolens.databases.zolca_reader import inspect_zolca_archive
from ecolens.databases.url_safety import read_public_archive_stream

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS databases (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    format TEXT NOT NULL,
    source_file TEXT NOT NULL,
    file_sig TEXT NOT NULL,
    process_count INTEGER NOT NULL DEFAULT 0,
    method_count INTEGER NOT NULL DEFAULT 0,
    category_count INTEGER NOT NULL DEFAULT 0,
    note TEXT
);

CREATE TABLE IF NOT EXISTS processes (
    db_id TEXT NOT NULL,
    process_id TEXT NOT NULL,
    name TEXT NOT NULL,
    name_lower TEXT NOT NULL,
    geography TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT '',
    sub_category TEXT NOT NULL DEFAULT '',
    unit TEXT NOT NULL,
    amount REAL NOT NULL DEFAULT 1.0,
    technology TEXT NOT NULL DEFAULT '',
    included_processes TEXT NOT NULL DEFAULT '',
    general_comment TEXT NOT NULL DEFAULT '',
    time_period TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (db_id, process_id)
);
CREATE INDEX IF NOT EXISTS idx_proc_name_lower ON processes(name_lower);
CREATE INDEX IF NOT EXISTS idx_proc_geo ON processes(geography);
CREATE INDEX IF NOT EXISTS idx_proc_cat ON processes(category);

CREATE TABLE IF NOT EXISTS exchanges (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    db_id TEXT NOT NULL,
    process_id TEXT NOT NULL,
    flow_name TEXT NOT NULL,
    flow_name_lower TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT '',
    sub_category TEXT NOT NULL DEFAULT '',
    unit TEXT NOT NULL,
    amount REAL NOT NULL,
    is_input INTEGER NOT NULL,
    is_elementary INTEGER NOT NULL,
    location TEXT
);
CREATE INDEX IF NOT EXISTS idx_ex_proc ON exchanges(db_id, process_id);
CREATE INDEX IF NOT EXISTS idx_ex_flow ON exchanges(flow_name_lower);

CREATE TABLE IF NOT EXISTS lcia_methods (
    id TEXT PRIMARY KEY,
    db_id TEXT NOT NULL,
    name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS lcia_categories (
    id TEXT PRIMARY KEY,
    method_id TEXT NOT NULL,
    name TEXT NOT NULL,
    unit TEXT NOT NULL,
    factor_count INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_cat_method ON lcia_categories(method_id);

CREATE TABLE IF NOT EXISTS lcia_factors (
    category_id TEXT NOT NULL,
    flow_name_lower TEXT NOT NULL,
    flow_category_lower TEXT NOT NULL,
    unit TEXT NOT NULL,
    factor REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_fac_cat_flow ON lcia_factors(category_id, flow_name_lower);

CREATE TABLE IF NOT EXISTS benchmarks (
    product_key TEXT NOT NULL,
    unit TEXT NOT NULL,
    metrics_json TEXT NOT NULL,
    PRIMARY KEY (product_key, unit)
);
"""


def _file_sig(path: Path) -> str:
    st = path.stat()
    return f"{st.st_size}:{int(st.st_mtime)}"


def _detect_zip_format(zip_path: Path) -> str:
    if "documentation" in zip_path.name.lower():
        return "unknown"
    try:
        with zipfile.ZipFile(zip_path) as z:
            names = z.namelist()
    except Exception:
        return "unknown"
    if (
        "openlca.json" in names
        or "meta.info" in names
        or "context.json" in names
        or any(n.startswith(("processes/", "lcia_methods/")) and n.endswith(".json") for n in names)
    ):
        return "olca_jsonld"
    if any(n.startswith("ecoSpold files/") and n.endswith(".xml") for n in names) or any(
        n.endswith(".xml") and "process_" in n for n in names
    ):
        return "ecospold1"
    if any(("processes/" in n and n.endswith(".xml")) or n.startswith("ILCD/") for n in names):
        return "ilcd"
    if any(n.endswith(".xlsx") for n in names):
        return "lcia_xlsx"
    return "unknown"


class DatabaseStore:
    """Manages SQLite-indexed EcoSpold v1, openLCA JSON-LD, XLSX benchmarks, and compact packs."""

    def __init__(self, data_dir: Optional[Path] = None) -> None:
        self.data_root = get_data_dir(data_dir)
        self.databases_dir = self.data_root / "databases"
        self.packs_dir = self.data_root / "packs"
        self.index_path = self.databases_dir / ".index" / "ecolens_db.sqlite"
        # Pack location is configurable so deployments can ship any project-specific
        # subset without baking a client name into the codebase.
        pack_name = (os.environ.get("ECOLENS_PACK_NAME") or "ecolens_pack.sqlite").strip()
        if pack_name.lower().endswith(".gz"):
            pack_name = pack_name[:-3]
        pack_path_env = (os.environ.get("ECOLENS_PACK_PATH") or "").strip()
        if pack_path_env:
            resolved = Path(pack_path_env).expanduser()
            # Accept either the plain .sqlite master or the compressed .sqlite.gz.
            if resolved.suffix.lower() == ".gz":
                resolved = resolved.with_suffix("")
            self.pack_path = resolved
        else:
            self.pack_path = self.packs_dir / (pack_name or "ecolens_pack.sqlite")
        self._initialized = False
        self._custom_dir_cache: Optional[Path] = None
        self._graph_cache: dict[str, tuple[dict[str, DbProcessDetail], dict[tuple[str, str], list[DbProcessSummary]]]] = {}

    def _custom_index_dir(self) -> Path:
        """Return a writable directory for user custom processes and uploaded DB overlays."""
        if self._custom_dir_cache is not None:
            return self._custom_dir_cache
        candidate = self.databases_dir / ".index"
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            probe = candidate / ".write_probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
            self._custom_dir_cache = candidate
            return candidate
        except OSError:
            fallback = Path(tempfile.gettempdir()) / "ecolens_custom"
            fallback.mkdir(parents=True, exist_ok=True)
            self._custom_dir_cache = fallback
            return fallback

    def _custom_sqlite_path(self) -> Path:
        return self._custom_index_dir() / "custom_processes.sqlite"

    def _connect_custom(self, read_only: bool = True) -> Optional[sqlite3.Connection]:
        cpath = self._custom_sqlite_path()
        if read_only:
            if not cpath.exists():
                return None
            conn = sqlite3.connect(f"{cpath.resolve().as_uri()}?mode=ro", uri=True)
            conn.row_factory = sqlite3.Row
            return conn
        cpath.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(cpath)
        conn.row_factory = sqlite3.Row
        conn.executescript(_SCHEMA_SQL)
        return conn

    def _read_connections(self) -> list[sqlite3.Connection]:
        conns: list[sqlite3.Connection] = []
        try:
            if self._active_sqlite_path() is not None:
                conns.append(self._connect(read_only=True))
            custom = self._connect_custom(read_only=True)
            if custom is not None:
                conns.append(custom)
            return conns
        except Exception:
            for conn in conns:
                conn.close()
            raise

    def _active_sqlite_path(self) -> Optional[Path]:
        if self.databases_dir.exists() and any(
            p.suffix.lower() == ".zip" for p in self.databases_dir.iterdir()
        ):
            return self.index_path
        if self.pack_path.exists():
            return self.pack_path
        gz_pack = self.pack_path.with_suffix(".sqlite.gz")
        if gz_pack.exists():
            st = gz_pack.stat()
            path_tag = hashlib.sha1(str(gz_pack.resolve()).encode("utf-8")).hexdigest()[:8]
            tmp_pack = Path(tempfile.gettempdir()) / f"ecolens_pack_{path_tag}_{st.st_size}_{int(st.st_mtime)}.sqlite"
            if not tmp_pack.exists():
                fd, raw_tmp = tempfile.mkstemp(prefix="ecolens_pack_", suffix=".tmp", dir=str(tmp_pack.parent))
                os.close(fd)
                tmp_tmp = Path(raw_tmp)
                try:
                    with gzip.open(gz_pack, "rb") as src_f, tmp_tmp.open("wb") as dst_f:
                        shutil.copyfileobj(src_f, dst_f)
                    tmp_tmp.replace(tmp_pack)
                except Exception:
                    tmp_tmp.unlink(missing_ok=True)
                    raise
            return tmp_pack

        remote_url = pack_download_url()
        if remote_url:
            # Same https-only / public-IP rule as the in-app archive download route:
            # ECOLENS_PACK_URL is operator supplied, so it must not be able to reach
            # http:// or the loopback / private network.
            return self._fetch_remote_pack(remote_url.strip())
        return None

    def _fetch_remote_pack(self, url: str) -> Path:
        """Stream-download and decompress a remote SQLite/gzip pack into temp storage once per instance."""
        url_tag = hashlib.sha1(url.encode("utf-8")).hexdigest()[:12]
        tmp_pack = Path(tempfile.gettempdir()) / f"ecolens_remote_pack_{url_tag}.sqlite"
        if tmp_pack.exists() and tmp_pack.stat().st_size > 0:
            return tmp_pack

        fd, raw_tmp = tempfile.mkstemp(prefix="ecolens_remote_", suffix=".tmp", dir=str(tmp_pack.parent))
        os.close(fd)
        tmp_tmp = Path(raw_tmp)
        timeout_s = max(download_timeout_seconds(), 25)
        try:
            resp, _final_url = read_public_archive_stream(url, timeout=float(timeout_s))
            with resp, tmp_tmp.open("wb") as dst_f:
                first_chunk = resp.read(256 * 1024)
                if first_chunk:
                    is_gzip = first_chunk[:2] == b"\x1f\x8b"
                    if is_gzip:
                        dec = zlib.decompressobj(16 + zlib.MAX_WBITS)
                        dst_f.write(dec.decompress(first_chunk))
                        while True:
                            chunk = resp.read(256 * 1024)
                            if not chunk:
                                break
                            dst_f.write(dec.decompress(chunk))
                        dst_f.write(dec.flush())
                    else:
                        dst_f.write(first_chunk)
                        while True:
                            chunk = resp.read(256 * 1024)
                            if not chunk:
                                break
                            dst_f.write(chunk)
            if tmp_tmp.stat().st_size <= 0:
                raise ValueError("Downloaded remote database pack is empty.")
            tmp_tmp.replace(tmp_pack)
            return tmp_pack
        except Exception:
            tmp_tmp.unlink(missing_ok=True)
            raise

    def _connect(self, read_only: bool = False) -> sqlite3.Connection:
        db_path = self._active_sqlite_path()
        if db_path is None:
            raise FileNotFoundError("No LCA database or pack found under data/databases or data/packs.")
        if read_only or db_path != self.index_path:
            conn = sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)
        else:
            db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _index_zip_archive(
        self,
        conn: sqlite3.Connection,
        zp: Path,
        db_id: str,
        fmt: str,
        sig: str,
    ) -> None:
        """Index one validated EcoSpold v1, openLCA JSON-LD, or LCIA XLSX archive into conn."""
        conn.execute("DELETE FROM databases WHERE id = ?", (db_id,))
        if fmt == "ecospold1":
            conn.execute("DELETE FROM processes WHERE db_id = ?", (db_id,))
            conn.execute("DELETE FROM exchanges WHERE db_id = ?", (db_id,))
            proc_rows = []
            ex_rows = []
            for proc in iter_ecospold1_zip(zp):
                proc_rows.append(
                    (
                        db_id,
                        proc.process_id,
                        proc.name,
                        proc.name.lower(),
                        proc.geography,
                        proc.category,
                        proc.sub_category,
                        proc.unit,
                        proc.amount,
                        proc.technology,
                        proc.included_processes,
                        proc.general_comment,
                        proc.time_period,
                    )
                )
                for ex in proc.exchanges:
                    ex_rows.append(
                        (
                            db_id,
                            proc.process_id,
                            ex.flow_name,
                            ex.flow_name.lower(),
                            ex.category,
                            ex.sub_category,
                            ex.unit,
                            ex.amount,
                            1 if ex.is_input else 0,
                            1 if ex.is_elementary else 0,
                            ex.location,
                        )
                    )
            conn.executemany(
                "INSERT OR REPLACE INTO processes VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                proc_rows,
            )
            conn.executemany(
                "INSERT INTO exchanges (db_id, process_id, flow_name, flow_name_lower, category, sub_category, unit, amount, is_input, is_elementary, location) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                ex_rows,
            )
            conn.execute(
                "INSERT INTO databases VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    db_id,
                    f"{db_id} (EcoSpold v1)",
                    "ecospold1",
                    zp.name,
                    sig,
                    len(proc_rows),
                    0,
                    0,
                    "Unit-process LCI library indexed from an EcoSpold archive",
                ),
            )

        elif fmt == "olca_jsonld":
            old_methods = [
                r["id"]
                for r in conn.execute("SELECT id FROM lcia_methods WHERE db_id = ?", (db_id,)).fetchall()
            ]
            for mid in old_methods:
                old_cats = [
                    r["id"]
                    for r in conn.execute("SELECT id FROM lcia_categories WHERE method_id = ?", (mid,)).fetchall()
                ]
                for cid in old_cats:
                    conn.execute("DELETE FROM lcia_factors WHERE category_id = ?", (cid,))
                conn.execute("DELETE FROM lcia_categories WHERE method_id = ?", (mid,))
            conn.execute("DELETE FROM lcia_methods WHERE db_id = ?", (db_id,))
            conn.execute("DELETE FROM processes WHERE db_id = ?", (db_id,))
            conn.execute("DELETE FROM exchanges WHERE db_id = ?", (db_id,))

            m_count = 0
            c_count = 0
            for bundle in iter_jsonld_lcia_methods(zp, db_id=db_id):
                m_count += 1
                conn.execute(
                    "INSERT OR REPLACE INTO lcia_methods VALUES (?,?,?)",
                    (bundle.method.id, db_id, bundle.method.name),
                )
                for cat in bundle.categories:
                    cat_row_id = f"{bundle.method.id}::{cat.id}"
                    c_count += 1
                    conn.execute(
                        "INSERT OR REPLACE INTO lcia_categories VALUES (?,?,?,?,?)",
                        (cat_row_id, bundle.method.id, cat.name, cat.unit, cat.factor_count),
                    )
                fac_by_cid: dict[str, list[tuple[str, str, str, str, float]]] = {}
                for fac in bundle.factors:
                    cat_row_id = f"{bundle.method.id}::{fac.category_id}"
                    fac_by_cid.setdefault(cat_row_id, []).append(
                        (
                            cat_row_id,
                            fac.flow_name.lower(),
                            fac.flow_category.lower(),
                            fac.unit,
                            fac.factor,
                        )
                    )
                for rows in fac_by_cid.values():
                    conn.executemany(
                        "INSERT INTO lcia_factors VALUES (?,?,?,?,?)",
                        rows,
                    )

            p_count = 0
            proc_rows = []
            ex_rows = []
            for proc in iter_jsonld_processes(zp, db_id=db_id):
                p_count += 1
                proc_rows.append(
                    (
                        db_id,
                        proc.process_id,
                        proc.name,
                        proc.name.lower(),
                        proc.geography,
                        proc.category,
                        proc.sub_category,
                        proc.unit,
                        proc.amount,
                        proc.technology,
                        proc.included_processes,
                        proc.general_comment,
                        proc.time_period,
                    )
                )
                for ex in proc.exchanges:
                    ex_rows.append(
                        (
                            db_id,
                            proc.process_id,
                            ex.flow_name,
                            ex.flow_name.lower(),
                            ex.category,
                            ex.sub_category,
                            ex.unit,
                            ex.amount,
                            1 if ex.is_input else 0,
                            1 if ex.is_elementary else 0,
                            ex.location,
                        )
                    )
            if proc_rows:
                conn.executemany(
                    "INSERT OR REPLACE INTO processes VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    proc_rows,
                )
                conn.executemany(
                    "INSERT INTO exchanges (db_id, process_id, flow_name, flow_name_lower, category, sub_category, unit, amount, is_input, is_elementary, location) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    ex_rows,
                )

            if p_count > 0 and m_count > 0:
                olca_note = "openLCA JSON-LD unit-process LCI & LCIA characterization library"
            elif p_count > 0:
                olca_note = "openLCA JSON-LD unit-process LCI library"
            else:
                olca_note = "openLCA JSON-LD LCIA methods & elementary characterization factors"
            conn.execute(
                "INSERT INTO databases VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    db_id,
                    zp.stem,
                    "olca_jsonld",
                    zp.name,
                    sig,
                    p_count,
                    m_count,
                    c_count,
                    olca_note,
                ),
            )

        elif fmt == "ilcd":
            conn.execute("DELETE FROM processes WHERE db_id = ?", (db_id,))
            conn.execute("DELETE FROM exchanges WHERE db_id = ?", (db_id,))
            proc_rows = []
            ex_rows = []
            for proc in iter_ilcd_processes(zp, db_id=db_id):
                proc_rows.append(
                    (
                        db_id,
                        proc.process_id,
                        proc.name,
                        proc.name.lower(),
                        proc.geography,
                        proc.category,
                        proc.sub_category,
                        proc.unit,
                        proc.amount,
                        proc.technology,
                        proc.included_processes,
                        proc.general_comment,
                        proc.time_period,
                    )
                )
                for ex in proc.exchanges:
                    ex_rows.append(
                        (
                            db_id,
                            proc.process_id,
                            ex.flow_name,
                            ex.flow_name.lower(),
                            ex.category,
                            ex.sub_category,
                            ex.unit,
                            ex.amount,
                            1 if ex.is_input else 0,
                            1 if ex.is_elementary else 0,
                            ex.location,
                        )
                    )
            if proc_rows:
                conn.executemany(
                    "INSERT OR REPLACE INTO processes VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    proc_rows,
                )
                conn.executemany(
                    "INSERT INTO exchanges (db_id, process_id, flow_name, flow_name_lower, category, sub_category, unit, amount, is_input, is_elementary, location) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    ex_rows,
                )
            conn.execute(
                "INSERT INTO databases VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    db_id,
                    zp.stem,
                    "ilcd",
                    zp.name,
                    sig,
                    len(proc_rows),
                    0,
                    0,
                    "ILCD XML unit-process LCI library",
                ),
            )

        elif fmt == "lcia_xlsx":
            conn.execute("DELETE FROM benchmarks")
            parsed_bm = parse_bafu_lcia_results_zip(zp)
            bm_rows = [
                (prod_key.lower(), unit, json.dumps(metrics))
                for (prod_key, unit), metrics in parsed_bm.items()
            ]
            conn.executemany(
                "INSERT OR REPLACE INTO benchmarks VALUES (?,?,?)",
                bm_rows,
            )
            conn.execute(
                "INSERT INTO databases VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    db_id,
                    f"{db_id} LCIA Benchmarks",
                    "lcia_xlsx",
                    zp.name,
                    sig,
                    len(bm_rows),
                    3,
                    0,
                    "Pre-computed LCIA results for cross-checking",
                ),
            )

    def ensure_indexed(self) -> None:
        """Lazily build or update the SQLite index from files in data/databases/."""
        if self._initialized:
            return
        if not self.databases_dir.exists():
            self._initialized = True
            return

        zip_files = sorted(p for p in self.databases_dir.iterdir() if p.suffix.lower() == ".zip")
        if not zip_files:
            self._initialized = True
            return

        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.index_path)
        try:
            conn.row_factory = sqlite3.Row
            conn.executescript(_SCHEMA_SQL)

            existing = {
                row["id"]: row["file_sig"]
                for row in conn.execute("SELECT id, file_sig FROM databases").fetchall()
            }

            used_ecospold_primary = False
            for zp in zip_files:
                fmt = _detect_zip_format(zp)
                if fmt == "unknown":
                    continue
                if fmt == "ecospold1" and not used_ecospold_primary:
                    db_id = ecospold_db_id()
                    used_ecospold_primary = True
                else:
                    db_id = zp.stem.lower().replace(" ", "_")
                sig = _file_sig(zp)
                if existing.get(db_id) == sig:
                    continue
                self._index_zip_archive(conn, zp, db_id, fmt, sig)

            conn.commit()
        finally:
            conn.close()
        self._initialized = True

    def list_databases(self) -> list[DatabaseInfo]:
        self.ensure_indexed()
        seen: dict[str, DatabaseInfo] = {}
        conns = self._read_connections()
        try:
            for conn in conns:
                for r in conn.execute("SELECT * FROM databases ORDER BY name").fetchall():
                    seen[r["id"]] = DatabaseInfo(
                        id=r["id"],
                        name=r["name"],
                        format=r["format"],
                        source_file=r["source_file"],
                        available=True,
                        indexed=True,
                        process_count=r["process_count"],
                        method_count=r["method_count"],
                        category_count=r["category_count"],
                        note=r["note"],
                    )
        finally:
            for conn in conns:
                conn.close()

        items = sorted(seen.values(), key=lambda d: d.name.lower())
        if self.databases_dir.exists():
            for p in sorted(self.databases_dir.iterdir()):
                if p.suffix.lower() == ".zolca":
                    items.append(inspect_zolca_archive(p))
        return items

    def list_geographies(self) -> list[str]:
        self.ensure_indexed()
        geos: set[str] = set()
        conns = self._read_connections()
        try:
            for conn in conns:
                rows = conn.execute(
                    "SELECT DISTINCT geography FROM processes WHERE geography != '' ORDER BY geography"
                ).fetchall()
                geos.update(r["geography"] for r in rows)
            return sorted(geos)
        finally:
            for conn in conns:
                conn.close()

    def list_categories(self) -> list[str]:
        self.ensure_indexed()
        cats: set[str] = set()
        conns = self._read_connections()
        try:
            for conn in conns:
                rows = conn.execute(
                    "SELECT DISTINCT category FROM processes WHERE category != '' ORDER BY category"
                ).fetchall()
                cats.update(r["category"] for r in rows)
            return sorted(cats)
        finally:
            for conn in conns:
                conn.close()

    def search_processes(
        self,
        q: str = "",
        db_id: Optional[str] = None,
        geography: Optional[str] = None,
        category: Optional[str] = None,
        limit: Optional[int] = None,
        offset: int = 0,
    ) -> list[DbProcessSummary]:
        from ecolens.config import default_search_limit, max_search_limit

        limit = default_search_limit() if limit is None else limit
        limit = max(1, min(limit, max_search_limit()))
        self.ensure_indexed()
        conns = self._read_connections()
        if not conns:
            return []
        try:
            clauses = ["1=1"]
            params: list[object] = []
            if q.strip():
                for token in q.strip().lower().split():
                    clauses.append("(name_lower LIKE ? OR category LIKE ? OR geography LIKE ?)")
                    like = f"%{token}%"
                    params.extend([like, like, like])
            if db_id:
                clauses.append("db_id = ?")
                params.append(db_id)
            if geography:
                clauses.append("geography = ?")
                params.append(geography)
            if category:
                clauses.append("category = ?")
                params.append(category)

            if len(conns) == 1:
                sql = (
                    f"SELECT db_id, process_id, name, geography, category, sub_category, unit, amount "
                    f"FROM processes WHERE {' AND '.join(clauses)} ORDER BY name LIMIT ? OFFSET ?"
                )
                rows = conns[0].execute(sql, [*params, limit, offset]).fetchall()
                return [DbProcessSummary(**dict(r)) for r in rows]

            merged: list[DbProcessSummary] = []
            fetch_cap = offset + limit
            sql = (
                f"SELECT db_id, process_id, name, geography, category, sub_category, unit, amount "
                f"FROM processes WHERE {' AND '.join(clauses)} ORDER BY name LIMIT ?"
            )
            for conn in conns:
                rows = conn.execute(sql, [*params, fetch_cap]).fetchall()
                merged.extend(DbProcessSummary(**dict(r)) for r in rows)
            merged.sort(key=lambda p: (p.name.lower(), p.db_id, p.process_id))
            return merged[offset : offset + limit]
        finally:
            for conn in conns:
                conn.close()

    def get_process(self, db_id: str, process_id: str) -> DbProcessDetail:
        self.ensure_indexed()
        conns = self._read_connections()
        try:
            # Prefer custom/overlay records first when reading by exact key.
            for conn in reversed(conns):
                row = conn.execute(
                    "SELECT * FROM processes WHERE db_id = ? AND process_id = ?",
                    (db_id, process_id),
                ).fetchone()
                if row is None:
                    continue

                ex_rows = conn.execute(
                    "SELECT flow_name, category, sub_category, unit, amount, is_input, is_elementary, location "
                    "FROM exchanges WHERE db_id = ? AND process_id = ? ORDER BY is_input DESC, is_elementary ASC, flow_name",
                    (db_id, process_id),
                ).fetchall()
                exchanges = [
                    DbExchange(
                        flow_name=er["flow_name"],
                        category=er["category"],
                        sub_category=er["sub_category"],
                        unit=er["unit"],
                        amount=er["amount"],
                        is_input=bool(er["is_input"]),
                        is_elementary=bool(er["is_elementary"]),
                        location=er["location"],
                    )
                    for er in ex_rows
                ]

                bm_key = f"{row['name']} - {row['geography']}".lower() if row["geography"] else row["name"].lower()
                bm_row = conn.execute(
                    "SELECT metrics_json FROM benchmarks WHERE product_key = ? AND unit = ?",
                    (bm_key, row["unit"]),
                ).fetchone()
                benchmarks = json.loads(bm_row["metrics_json"]) if bm_row else {}

                if self.databases_dir.exists() and db_id == ecospold_db_id():
                    src_zip = next(
                        (
                            p
                            for p in self.databases_dir.iterdir()
                            if p.suffix.lower() == ".zip" and "ecospold" in p.name.lower()
                        ),
                        None,
                    )
                    if src_zip is not None:
                        try:
                            from ecolens.databases.ecospold1 import parse_ecospold1_xml

                            with zipfile.ZipFile(src_zip) as z:
                                entry_name = f"ecoSpold files/process_{process_id}.xml"
                                if entry_name in z.namelist():
                                    raw_xml = read_zip_member_bounded(
                                        z, entry_name, max_member_bytes=MAX_XML_BYTES
                                    )
                                    parsed_xml = parse_ecospold1_xml(
                                        raw_xml, process_id, db_id=db_id
                                    )
                                    if parsed_xml:
                                        exchanges = parsed_xml.exchanges
                        except Exception as exc:
                            logger.warning(
                                "Failed reading EcoSpold XML for process '%s' from '%s': %s",
                                process_id,
                                src_zip.name,
                                exc,
                            )

                return DbProcessDetail(
                    db_id=row["db_id"],
                    process_id=row["process_id"],
                    name=row["name"],
                    geography=row["geography"],
                    category=row["category"],
                    sub_category=row["sub_category"],
                    unit=row["unit"],
                    amount=row["amount"],
                    technology=row["technology"],
                    included_processes=row["included_processes"],
                    general_comment=row["general_comment"],
                    time_period=row["time_period"],
                    exchanges=exchanges,
                    benchmarks=benchmarks,
                )
            raise KeyError(f"Process '{process_id}' not found in database '{db_id}'.")
        finally:
            for conn in conns:
                conn.close()

    def list_lcia_methods(self) -> list[DbLciaMethodInfo]:
        self.ensure_indexed()
        conns = self._read_connections()
        if not conns:
            return []
        methods_by_id: dict[str, DbLciaMethodInfo] = {}
        try:
            for conn in conns:
                m_rows = conn.execute("SELECT id, db_id, name FROM lcia_methods ORDER BY name").fetchall()
                c_rows = conn.execute(
                    "SELECT id, method_id, name, unit, factor_count FROM lcia_categories ORDER BY name"
                ).fetchall()
                cats_by_method: dict[str, list[DbLciaCategoryInfo]] = {}
                for cr in c_rows:
                    cats_by_method.setdefault(cr["method_id"], []).append(
                        DbLciaCategoryInfo(
                            id=cr["id"],
                            name=cr["name"],
                            unit=cr["unit"],
                            factor_count=cr["factor_count"],
                        )
                    )
                for mr in m_rows:
                    methods_by_id[mr["id"]] = DbLciaMethodInfo(
                        id=mr["id"],
                        db_id=mr["db_id"],
                        name=mr["name"],
                        categories=cats_by_method.get(mr["id"], []),
                    )
            return sorted(methods_by_id.values(), key=lambda m: m.name.lower())
        finally:
            for conn in conns:
                conn.close()

    def load_method_factors(self, method_id: str) -> tuple[DbLciaMethodInfo, dict[str, list[tuple[str, str, str, float]]]]:
        """Return method info and {category_id: [(flow_name_lower, flow_category_lower, unit, factor)]}."""
        self.ensure_indexed()
        conns = self._read_connections()
        try:
            for conn in conns:
                mr = conn.execute(
                    "SELECT id, db_id, name FROM lcia_methods WHERE id = ?",
                    (method_id,),
                ).fetchone()
                if mr is None:
                    continue
                c_rows = conn.execute(
                    "SELECT id, name, unit, factor_count FROM lcia_categories WHERE method_id = ? ORDER BY name",
                    (method_id,),
                ).fetchall()
                cats = [DbLciaCategoryInfo(**dict(cr)) for cr in c_rows]
                cat_ids = [c.id for c in cats]
                factors_by_cat: dict[str, list[tuple[str, str, str, float]]] = {cid: [] for cid in cat_ids}
                if cat_ids:
                    placeholders = ",".join("?" for _ in cat_ids)
                    f_rows = conn.execute(
                        f"SELECT category_id, flow_name_lower, flow_category_lower, unit, factor "
                        f"FROM lcia_factors WHERE category_id IN ({placeholders})",
                        cat_ids,
                    ).fetchall()
                    for fr in f_rows:
                        factors_by_cat[fr["category_id"]].append(
                            (fr["flow_name_lower"], fr["flow_category_lower"], fr["unit"], fr["factor"])
                        )
                return (
                    DbLciaMethodInfo(id=mr["id"], db_id=mr["db_id"], name=mr["name"], categories=cats),
                    factors_by_cat,
                )
            raise KeyError(f"Unknown LCIA method '{method_id}'.")
        finally:
            for conn in conns:
                conn.close()

    def find_provider(
        self,
        db_id: str,
        flow_name: str,
        unit: str,
        preferred_geo: str = "",
        location_hint: Optional[str] = None,
    ) -> Optional[DbProcessSummary]:
        """Find best matching unit-process provider in SQLite for a technosphere input."""
        self.ensure_indexed()
        conns = self._read_connections()
        try:
            rows = []
            for conn in reversed(conns):
                rows = conn.execute(
                    "SELECT db_id, process_id, name, geography, category, sub_category, unit, amount "
                    "FROM processes WHERE db_id = ? AND name_lower = ? AND unit = ?",
                    (db_id, flow_name.lower(), unit),
                ).fetchall()
                if not rows:
                    rows = conn.execute(
                        "SELECT db_id, process_id, name, geography, category, sub_category, unit, amount "
                        "FROM processes WHERE db_id = ? AND name_lower = ?",
                        (db_id, flow_name.lower()),
                    ).fetchall()
                if rows:
                    break
            if not rows:
                return None

            geo_order = [
                g for g in [location_hint, preferred_geo, *geo_priority()] if g
            ]
            best = rows[0]
            best_rank = len(geo_order) + 1
            for r in rows:
                g = r["geography"]
                rank = geo_order.index(g) if g in geo_order else len(geo_order)
                if rank < best_rank:
                    best = r
                    best_rank = rank
            return DbProcessSummary(**dict(best))
        finally:
            for conn in conns:
                conn.close()

    def load_graph_cache(
        self, db_id: str
    ) -> tuple[dict[str, DbProcessDetail], dict[tuple[str, str], list[DbProcessSummary]]]:
        """Load all processes and exchanges for db_id into an in-memory lookup for fast solving."""
        self.ensure_indexed()
        if db_id in self._graph_cache:
            return self._graph_cache[db_id]

        conns = self._read_connections()
        try:
            procs: dict[str, DbProcessDetail] = {}
            by_name_unit: dict[tuple[str, str], list[DbProcessSummary]] = {}
            for conn in conns:
                for r in conn.execute("SELECT * FROM processes WHERE db_id = ?", (db_id,)).fetchall():
                    detail = DbProcessDetail(
                        db_id=r["db_id"],
                        process_id=r["process_id"],
                        name=r["name"],
                        geography=r["geography"],
                        category=r["category"],
                        sub_category=r["sub_category"],
                        unit=r["unit"],
                        amount=r["amount"],
                        technology=r["technology"],
                        included_processes=r["included_processes"],
                        general_comment=r["general_comment"],
                        time_period=r["time_period"],
                        exchanges=[],
                    )
                    procs[detail.process_id] = detail
                    summary = DbProcessSummary(
                        db_id=detail.db_id,
                        process_id=detail.process_id,
                        name=detail.name,
                        geography=detail.geography,
                        category=detail.category,
                        sub_category=detail.sub_category,
                        unit=detail.unit,
                        amount=detail.amount,
                    )
                    by_name_unit.setdefault((r["name_lower"], detail.unit), []).append(summary)
                    by_name_unit.setdefault((r["name_lower"], ""), []).append(summary)

                for er in conn.execute(
                    "SELECT process_id, flow_name, category, sub_category, unit, amount, is_input, is_elementary, location "
                    "FROM exchanges WHERE db_id = ?",
                    (db_id,),
                ).fetchall():
                    p = procs.get(er["process_id"])
                    if p is not None:
                        p.exchanges.append(
                            DbExchange(
                                flow_name=er["flow_name"],
                                category=er["category"],
                                sub_category=er["sub_category"],
                                unit=er["unit"],
                                amount=er["amount"],
                                is_input=bool(er["is_input"]),
                                is_elementary=bool(er["is_elementary"]),
                                location=er["location"],
                            )
                        )

            self._graph_cache[db_id] = (procs, by_name_unit)
            return procs, by_name_unit
        finally:
            for conn in conns:
                conn.close()

    def create_custom_process(self, req: CreateCustomProcessRequest) -> DbProcessDetail:
        """Create and persist a custom unit process into the writable overlay SQLite database."""
        name = req.name.strip()
        if not name:
            raise ValueError("Process name is required.")
        db_id = re.sub(r"[^a-z0-9_-]+", "_", (req.db_id or "custom_processes").strip().lower()).strip("_")
        if not db_id:
            db_id = "custom_processes"
        process_id = f"custom_{uuid.uuid4().hex[:12]}"

        conn = self._connect_custom(read_only=False)
        assert conn is not None
        try:
            conn.execute(
                "INSERT OR REPLACE INTO processes VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    db_id,
                    process_id,
                    name,
                    name.lower(),
                    req.geography.strip() or "GLO",
                    req.category.strip() or "Custom Processes",
                    req.sub_category.strip(),
                    req.unit.strip() or "kg",
                    float(req.amount),
                    req.technology.strip(),
                    "",
                    req.general_comment.strip(),
                    req.time_period.strip(),
                ),
            )
            ex_rows = [
                (
                    db_id,
                    process_id,
                    ex.flow_name.strip(),
                    ex.flow_name.strip().lower(),
                    ex.category.strip(),
                    ex.sub_category.strip(),
                    ex.unit.strip() or "kg",
                    float(ex.amount),
                    1 if ex.is_input else 0,
                    1 if ex.is_elementary else 0,
                    (ex.location or "").strip() or None,
                )
                for ex in req.exchanges
                if ex.flow_name.strip() and ex.amount > 0
            ]
            if ex_rows:
                conn.executemany(
                    "INSERT INTO exchanges (db_id, process_id, flow_name, flow_name_lower, category, sub_category, unit, amount, is_input, is_elementary, location) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    ex_rows,
                )

            proc_count = conn.execute("SELECT COUNT(*) FROM processes WHERE db_id = ?", (db_id,)).fetchone()[0]
            conn.execute(
                "INSERT OR REPLACE INTO databases VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    db_id,
                    "Custom User Processes" if db_id == "custom_processes" else db_id,
                    "custom",
                    "custom_processes.sqlite",
                    "custom",
                    proc_count,
                    0,
                    0,
                    "User-authored unit processes created in EcoLens Explorer",
                ),
            )
            conn.commit()
        finally:
            conn.close()

        self._graph_cache.pop(db_id, None)
        return self.get_process(db_id, process_id)

    def delete_custom_process(self, db_id: str, process_id: str) -> bool:
        """Delete a user-authored custom unit process from the overlay SQLite database."""
        conn = self._connect_custom(read_only=False)
        if conn is None:
            return False
        try:
            cur = conn.execute(
                "DELETE FROM processes WHERE db_id = ? AND process_id = ?",
                (db_id, process_id),
            )
            if cur.rowcount == 0:
                raise KeyError(f"Custom process '{process_id}' not found in '{db_id}'.")
            conn.execute(
                "DELETE FROM exchanges WHERE db_id = ? AND process_id = ?",
                (db_id, process_id),
            )
            proc_count = conn.execute("SELECT COUNT(*) FROM processes WHERE db_id = ?", (db_id,)).fetchone()[0]
            if proc_count == 0:
                conn.execute("DELETE FROM databases WHERE id = ? AND format = 'custom'", (db_id,))
            else:
                conn.execute("UPDATE databases SET process_count = ? WHERE id = ?", (proc_count, db_id))
            conn.commit()
        finally:
            conn.close()
        self._graph_cache.pop(db_id, None)
        return True

    def _purge_archive_index_rows(self, source_file: str) -> None:
        """Remove committed index rows for a live archive that failed to import."""
        if not self.index_path.exists():
            return
        conn = sqlite3.connect(self.index_path)
        try:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT id, format FROM databases WHERE source_file = ?", (source_file,)
            ).fetchall()
            if not rows:
                return
            had_lcia_xlsx = False
            for row in rows:
                db_id = row["id"]
                if row["format"] == "lcia_xlsx":
                    had_lcia_xlsx = True
                old_methods = [
                    r["id"]
                    for r in conn.execute(
                        "SELECT id FROM lcia_methods WHERE db_id = ?", (db_id,)
                    ).fetchall()
                ]
                for mid in old_methods:
                    old_cats = [
                        r["id"]
                        for r in conn.execute(
                            "SELECT id FROM lcia_categories WHERE method_id = ?", (mid,)
                        ).fetchall()
                    ]
                    for cid in old_cats:
                        conn.execute("DELETE FROM lcia_factors WHERE category_id = ?", (cid,))
                    conn.execute("DELETE FROM lcia_categories WHERE method_id = ?", (mid,))
                conn.execute("DELETE FROM lcia_methods WHERE db_id = ?", (db_id,))
                conn.execute("DELETE FROM processes WHERE db_id = ?", (db_id,))
                conn.execute("DELETE FROM exchanges WHERE db_id = ?", (db_id,))
                conn.execute("DELETE FROM databases WHERE id = ?", (db_id,))
            if had_lcia_xlsx:
                # Benchmarks are archived globally; force surviving LCIA workbooks to reindex.
                conn.execute("DELETE FROM benchmarks")
                conn.execute("DELETE FROM databases WHERE format = 'lcia_xlsx'")
            conn.commit()
        except Exception as exc:
            logger.warning("Could not purge index rows for rejected archive '%s': %s", source_file, exc)
        finally:
            conn.close()

    def import_zip_bytes(self, filename: str, raw_bytes: bytes) -> DatabaseInfo:
        """Validate and index an uploaded or downloaded .zip LCA archive (openLCA JSON-LD or EcoSpold v1)."""
        safe_name = Path((filename or "").replace("\\", "/")).name.strip()
        if not safe_name or safe_name in {".", ".."} or not safe_name.lower().endswith(".zip"):
            raise ValueError("Database archive must be a .zip file (openLCA JSON-LD or EcoSpold v1).")
        if not raw_bytes:
            raise ValueError("Uploaded archive is empty.")
        upload_limit_mb = max_upload_mb()
        if len(raw_bytes) > upload_limit_mb * 1024 * 1024:
            raise ValueError(f"Uploaded archive exceeds the {upload_limit_mb} MB in-app upload limit.")

        with tempfile.TemporaryDirectory(prefix="ecolens_zip_") as tmpdir:
            tmp_zip = Path(tmpdir) / safe_name
            tmp_zip.write_bytes(raw_bytes)
            fmt = _detect_zip_format(tmp_zip)
            if fmt == "unknown":
                raise ValueError(
                    "Unsupported .zip layout: expected an openLCA JSON-LD archive "
                    "(processes/, lcia_methods/, openlca.json, meta.info) or EcoSpold v1 XML zip."
                )

            db_id = re.sub(r"[^a-z0-9_.-]+", "_", tmp_zip.stem.lower()).strip("_") or "imported_database"
            # Preserve full local databases/*.zip index if actively running in full local index mode
            active_path = self._active_sqlite_path()
            dest_zip: Optional[Path] = None
            backup_zip: Optional[Path] = None
            tmp_live: Optional[Path] = None
            if active_path == self.index_path:
                candidate = self.databases_dir / safe_name
                try:
                    self.databases_dir.mkdir(parents=True, exist_ok=True)
                    tmp_live = self.databases_dir / f".{safe_name}.{uuid.uuid4().hex}.tmp"
                    tmp_live.write_bytes(raw_bytes)
                    if candidate.exists():
                        backup_zip = self.databases_dir / f".{safe_name}.{uuid.uuid4().hex}.bak"
                        os.replace(candidate, backup_zip)
                    os.replace(tmp_live, candidate)
                    tmp_live = None
                    dest_zip = candidate
                except OSError:
                    if tmp_live is not None:
                        tmp_live.unlink(missing_ok=True)
                    if backup_zip is not None and backup_zip.exists() and not candidate.exists():
                        try:
                            os.replace(backup_zip, candidate)
                        except OSError as restore_exc:
                            logger.warning(
                                "Could not restore '%s' after failed archive write: %s",
                                candidate.name,
                                restore_exc,
                            )
                    backup_zip = None
                    dest_zip = None

            if dest_zip is not None:
                self._initialized = False
                self._graph_cache.clear()
                try:
                    self.ensure_indexed()
                    dbs = self.list_databases()
                    matched = next((d for d in dbs if d.source_file == safe_name or d.id == db_id), None)
                except Exception:
                    # Never leave a rejected archive in the live databases folder:
                    # it would make every later ensure_indexed() retry the same failure.
                    try:
                        dest_zip.unlink(missing_ok=True)
                        if backup_zip is not None and backup_zip.exists():
                            os.replace(backup_zip, dest_zip)
                    except OSError as restore_exc:
                        logger.warning(
                            "Could not restore '%s' after failed archive import: %s",
                            dest_zip.name,
                            restore_exc,
                        )
                    self._purge_archive_index_rows(safe_name)
                    self._initialized = False
                    self._graph_cache.pop(db_id, None)
                    raise
                if backup_zip is not None and backup_zip.exists():
                    backup_zip.unlink(missing_ok=True)
                if matched:
                    return matched

            sig = hashlib.sha1(raw_bytes[:65536]).hexdigest()[:16]
            conn = self._connect_custom(read_only=False)
            assert conn is not None
            try:
                self._index_zip_archive(conn, tmp_zip, db_id, fmt, sig)
                conn.commit()
            finally:
                conn.close()
            self._graph_cache.pop(db_id, None)
            dbs = self.list_databases()
            matched = next((d for d in dbs if d.id == db_id), None)
            if matched is None:
                raise ValueError("Archive contained no recognizable processes or LCIA methods.")
            return matched
