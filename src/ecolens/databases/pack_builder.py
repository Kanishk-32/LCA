from __future__ import annotations

from collections import deque
from pathlib import Path
import sqlite3
from typing import Iterable, Optional

from ecolens.config import ecospold_db_id, pack_methods, pack_seed_patterns, pack_target_geos
from ecolens.databases.product_system import _pick_provider_from_cache
from ecolens.databases.store import DatabaseStore, _SCHEMA_SQL

DEFAULT_SKIP_MERGED_DBS = frozenset({
    "federal_lca_commons-commons_merged",
    "federal_lca_commons-commons_merged_hybrid",
})


def _build_multi_db_pack(
    store: DatabaseStore,
    out_path: Path,
    method_names: tuple[str, ...],
    max_processes: int,
) -> Path:
    """Pack all unique indexed unit-process databases into a cloud-sized SQLite bundle."""
    src_conn = store._connect(read_only=True)
    dst_conn = sqlite3.connect(out_path)
    dst_conn.row_factory = sqlite3.Row
    try:
        dst_conn.executescript(_SCHEMA_SQL)
        db_rows = src_conn.execute(
            "SELECT * FROM databases WHERE format != 'lcia_xlsx' ORDER BY process_count DESC, id"
        ).fetchall()
        kept_db_ids: list[str] = []
        total_procs = 0
        for dr in db_rows:
            did = dr["id"]
            if did in DEFAULT_SKIP_MERGED_DBS:
                continue
            if dr["process_count"] <= 0:
                continue
            remaining = max(0, max_processes - total_procs)
            if remaining == 0:
                break
            rows = src_conn.execute(
                """
                SELECT db_id, process_id, name, name_lower, geography, category, sub_category,
                       unit, amount, substr(technology, 1, 120), '', substr(general_comment, 1, 120), time_period
                FROM processes WHERE db_id = ? LIMIT ?
                """,
                (did, remaining),
            ).fetchall()
            if not rows:
                continue
            kept_db_ids.append(did)
            total_procs += len(rows)
            dst_conn.executemany(
                "INSERT INTO processes VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                [tuple(r) for r in rows],
            )
            if "useeio" in did.lower():
                ex_sql = (
                    "SELECT db_id, process_id, flow_name, flow_name_lower, category, sub_category, "
                    "unit, amount, is_input, is_elementary, location "
                    "FROM exchanges WHERE db_id = ? AND (is_elementary = 1 OR abs(amount) >= 2e-3)"
                )
            elif did == "federal_lca_commons-us_electricity_baseline":
                ex_sql = (
                    "SELECT db_id, process_id, flow_name, flow_name_lower, category, sub_category, "
                    "unit, amount, is_input, is_elementary, location "
                    "FROM exchanges WHERE db_id = ? AND NOT (is_elementary = 1 AND abs(amount) < 1e-8)"
                )
            else:
                ex_sql = (
                    "SELECT db_id, process_id, flow_name, flow_name_lower, category, sub_category, "
                    "unit, amount, is_input, is_elementary, location "
                    "FROM exchanges WHERE db_id = ?"
                )
            if len(rows) == dr["process_count"]:
                ex_rows = src_conn.execute(ex_sql, (did,)).fetchall()
            else:
                picked = {r[1] for r in rows}
                ex_rows = [er for er in src_conn.execute(ex_sql, (did,)).fetchall() if er["process_id"] in picked]
            dst_conn.executemany(
                "INSERT INTO exchanges (db_id, process_id, flow_name, flow_name_lower, category, sub_category, unit, amount, is_input, is_elementary, location) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                [tuple(er) for er in ex_rows],
            )
            dst_conn.execute(
                "INSERT INTO databases (id, name, format, source_file, file_sig, process_count, method_count, category_count, note) VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    dr["id"],
                    dr["name"],
                    dr["format"],
                    out_path.name,
                    "pack",
                    len(rows),
                    0,
                    0,
                    dr["note"],
                ),
            )

        elem_flow_names = {
            row["flow_name_lower"]
            for row in dst_conn.execute("SELECT DISTINCT flow_name_lower FROM exchanges WHERE is_elementary = 1").fetchall()
        }
        wanted_lower = {m.lower() for m in method_names}
        method_rows = src_conn.execute("SELECT * FROM lcia_methods").fetchall()
        kept_methods = [
            m for m in method_rows if not wanted_lower or any(w in m["name"].lower() for w in wanted_lower)
        ] or list(method_rows[:6])

        per_db_methods: dict[str, int] = {}
        per_db_cats: dict[str, int] = {}
        for m in kept_methods:
            dst_conn.execute("INSERT INTO lcia_methods (id, db_id, name) VALUES (?, ?, ?)", (m["id"], m["db_id"], m["name"]))
            mdb_key = m["db_id"]
            per_db_methods[mdb_key] = per_db_methods.get(mdb_key, 0) + 1
            for c in src_conn.execute("SELECT * FROM lcia_categories WHERE method_id = ?", (m["id"],)).fetchall():
                per_db_cats[mdb_key] = per_db_cats.get(mdb_key, 0) + 1
                facs = src_conn.execute(
                    "SELECT category_id, flow_name_lower, flow_category_lower, unit, factor FROM lcia_factors WHERE category_id = ?",
                    (c["id"],),
                ).fetchall()
                filtered_facs = [tuple(f) for f in facs if not elem_flow_names or f["flow_name_lower"] in elem_flow_names]
                dst_conn.execute(
                    "INSERT INTO lcia_categories (id, method_id, name, unit, factor_count) VALUES (?, ?, ?, ?, ?)",
                    (c["id"], c["method_id"], c["name"], c["unit"], len(filtered_facs)),
                )
                if filtered_facs:
                    dst_conn.executemany("INSERT INTO lcia_factors VALUES (?, ?, ?, ?, ?)", filtered_facs)

        for mdb_id in set(per_db_methods):
            mdb_row = src_conn.execute("SELECT * FROM databases WHERE id = ?", (mdb_id,)).fetchone()
            existing_pack_db = dst_conn.execute("SELECT process_count FROM databases WHERE id = ?", (mdb_id,)).fetchone()
            proc_cnt = existing_pack_db["process_count"] if existing_pack_db else 0
            if mdb_row:
                dst_conn.execute(
                    "INSERT OR REPLACE INTO databases (id, name, format, source_file, file_sig, process_count, method_count, category_count, note) VALUES (?,?,?,?,?,?,?,?,?)",
                    (
                        mdb_row["id"],
                        mdb_row["name"],
                        mdb_row["format"],
                        out_path.name,
                        "pack",
                        proc_cnt,
                        per_db_methods.get(mdb_id, 0),
                        per_db_cats.get(mdb_id, 0),
                        mdb_row["note"],
                    ),
                )

        import json as _json
        bm_rows = src_conn.execute("SELECT product_key, unit, metrics_json FROM benchmarks").fetchall()
        dst_proc_keys = {
            f"{row['name_lower']} - {row['geography'].lower()}"
            for row in dst_conn.execute("SELECT name_lower, geography FROM processes").fetchall()
        }
        dst_proc_names = {row["name_lower"] for row in dst_conn.execute("SELECT DISTINCT name_lower FROM processes").fetchall()}
        kept_bms = []
        for r in bm_rows:
            pk = r["product_key"]
            if pk in dst_proc_keys or pk.rsplit(" - ", 1)[0].strip() in dst_proc_names:
                raw_metrics = _json.loads(r["metrics_json"])
                compact = {
                    k: v
                    for k, v in raw_metrics.items()
                    if ("climate" in k.lower() and ("ef 3.1" in k.lower() or "ipcc 2021" in k.lower() or "gwp" in k.lower()))
                }
                if not compact:
                    compact = {
                        k: v
                        for k, v in list(raw_metrics.items())[:4]
                    }
                kept_bms.append((pk, r["unit"], _json.dumps(compact)))
        if kept_bms:
            dst_conn.executemany("INSERT OR REPLACE INTO benchmarks VALUES (?, ?, ?)", kept_bms)

        dst_conn.commit()
        dst_conn.execute("VACUUM")
    finally:
        src_conn.close()
        dst_conn.close()

    import gzip as _gzip
    import shutil as _shutil

    gz_path = out_path.with_suffix(".sqlite.gz")
    with out_path.open("rb") as src_f, _gzip.open(gz_path, "wb", compresslevel=9) as dst_f:
        _shutil.copyfileobj(src_f, dst_f)
    out_path.unlink(missing_ok=True)
    return gz_path


def build_compact_pack(
    store: DatabaseStore,
    output_path: Optional[Path] = None,
    db_id: Optional[str] = None,
    seed_patterns: Optional[Iterable[str]] = None,
    target_geos: Optional[set[str]] = None,
    method_names: Optional[Iterable[str]] = None,
    max_processes: Optional[int] = None,
    max_depth: Optional[int] = None,
) -> Path:
    """Create a self-contained compact SQLite deployment pack with full upstream closures."""
    from ecolens.config import default_pack_max_depth, default_pack_max_processes

    if max_processes is None:
        max_processes = default_pack_max_processes()
    if max_depth is None:
        max_depth = default_pack_max_depth()
    store.ensure_indexed()
    out_path = output_path or store.pack_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.exists():
        out_path.unlink()

    method_names_tup = tuple(method_names or pack_methods())
    if db_id is None and seed_patterns is None and target_geos is None:
        return _build_multi_db_pack(store, out_path, method_names_tup, max_processes)

    db_id = db_id or ecospold_db_id()
    all_procs, by_name_unit = store.load_graph_cache(db_id)

    seed_patterns = tuple(seed_patterns or pack_seed_patterns())
    target_geos = set(target_geos or pack_target_geos())
    method_names = tuple(method_names or pack_methods())
    patterns = tuple(p.lower() for p in seed_patterns)

    # Seed with fertilizer/energy/chemical unit processes across target geographies.
    queue: deque[tuple[str, int]] = deque()
    selected: set[str] = set()
    seeds: set[str] = set()

    for pid, proc in all_procs.items():
        name_l = proc.name.lower()
        if any(pat in name_l for pat in patterns):
            if not target_geos or proc.geography in target_geos:
                selected.add(pid)
                seeds.add(pid)
                queue.append((pid, 0))

    # Fallback if exact geography filter was too strict (e.g. small test fixture)
    if not selected:
        for pid, proc in all_procs.items():
            if any(pat in proc.name.lower() for pat in patterns):
                selected.add(pid)
                seeds.add(pid)
                queue.append((pid, 0))

    # BFS through upstream technosphere exchanges so product systems solve without missing links.
    while queue and len(selected) < max_processes:
        pid, depth = queue.popleft()
        if depth >= max_depth:
            continue
        proc = all_procs[pid]
        for ex in proc.exchanges:
            if not ex.is_input or ex.is_elementary:
                continue
            prov = _pick_provider_from_cache(by_name_unit, ex.flow_name, ex.unit, proc.geography, ex.location)
            if prov is None or prov.process_id in selected:
                continue
            selected.add(prov.process_id)
            queue.append((prov.process_id, depth + 1))
            if len(selected) >= max_processes:
                break

    src_conn = store._connect(read_only=True)
    dst_conn = sqlite3.connect(out_path)
    dst_conn.row_factory = sqlite3.Row
    try:
        dst_conn.executescript(_SCHEMA_SQL)

        selected_list = sorted(selected)
        # Copy selected processes & their exchanges
        for pid in selected_list:
            row = src_conn.execute(
                "SELECT * FROM processes WHERE db_id = ? AND process_id = ?",
                (db_id, pid),
            ).fetchone()
            if row:
                rdict = dict(row)
                if pid not in seeds:
                    rdict["included_processes"] = rdict["included_processes"][:240]
                    rdict["general_comment"] = rdict["general_comment"][:240]
                dst_conn.execute(
                    """
                    INSERT INTO processes (
                        db_id, process_id, name, name_lower, geography, category, sub_category,
                        unit, amount, technology, included_processes, general_comment, time_period
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        rdict["db_id"],
                        rdict["process_id"],
                        rdict["name"],
                        rdict["name_lower"],
                        rdict["geography"],
                        rdict["category"],
                        rdict["sub_category"],
                        rdict["unit"],
                        rdict["amount"],
                        rdict["technology"][:240] if pid not in seeds else rdict["technology"],
                        rdict["included_processes"],
                        rdict["general_comment"],
                        rdict["time_period"],
                    ),
                )
            ex_rows = src_conn.execute(
                """
                SELECT db_id, process_id, flow_name, flow_name_lower, category, sub_category,
                       unit, amount, is_input, is_elementary, location
                FROM exchanges WHERE db_id = ? AND process_id = ?
                """,
                (db_id, pid),
            ).fetchall()
            dst_conn.executemany(
                """
                INSERT INTO exchanges (
                    db_id, process_id, flow_name, flow_name_lower, category, sub_category,
                    unit, amount, is_input, is_elementary, location
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [tuple(r) for r in ex_rows],
            )

        # Copy database metadata rows
        src_db_row = src_conn.execute("SELECT * FROM databases WHERE id = ?", (db_id,)).fetchone()
        if src_db_row:
            dst_conn.execute(
                """
                INSERT INTO databases (id, name, format, source_file, file_sig, process_count, method_count, category_count, note)
                VALUES (?, ?, ?, ?, ?, ?, 0, 0, ?)
                """,
                (
                    src_db_row["id"],
                    f"{src_db_row['name']} (Compact Pack)",
                    src_db_row["format"],
                    out_path.name,
                    "pack",
                    len(selected_list),
                    "Self-contained fertilizer/energy/chemical subset pack for cloud deployment.",
                ),
            )

        # Collect elementary flow names present in selected processes to keep lcia_factors compact.
        elem_flow_names = {
            row["flow_name_lower"]
            for row in dst_conn.execute("SELECT DISTINCT flow_name_lower FROM exchanges WHERE is_elementary = 1").fetchall()
        }

        wanted_methods = {m.lower() for m in method_names}
        method_rows = src_conn.execute("SELECT * FROM lcia_methods").fetchall()
        kept_methods = [m for m in method_rows if not wanted_methods or m["name"].lower() in wanted_methods]
        if not kept_methods:
            kept_methods = list(method_rows[:4])

        method_db_ids_seen: set[str] = set()
        total_cat_count = 0
        per_db_methods: dict[str, int] = {}
        per_db_cats: dict[str, int] = {}
        for m in kept_methods:
            dst_conn.execute(
                "INSERT INTO lcia_methods (id, db_id, name) VALUES (?, ?, ?)",
                (m["id"], m["db_id"], m["name"]),
            )
            mdb_key = m["db_id"]
            method_db_ids_seen.add(mdb_key)
            per_db_methods[mdb_key] = per_db_methods.get(mdb_key, 0) + 1
            cats = src_conn.execute("SELECT * FROM lcia_categories WHERE method_id = ?", (m["id"],)).fetchall()
            for c in cats:
                total_cat_count += 1
                per_db_cats[mdb_key] = per_db_cats.get(mdb_key, 0) + 1
                facs = src_conn.execute(
                    "SELECT category_id, flow_name_lower, flow_category_lower, unit, factor FROM lcia_factors WHERE category_id = ?",
                    (c["id"],),
                ).fetchall()
                filtered_facs = [
                    tuple(f) for f in facs if not elem_flow_names or f["flow_name_lower"] in elem_flow_names
                ]
                dst_conn.execute(
                    "INSERT INTO lcia_categories (id, method_id, name, unit, factor_count) VALUES (?, ?, ?, ?, ?)",
                    (c["id"], c["method_id"], c["name"], c["unit"], len(filtered_facs)),
                )
                if filtered_facs:
                    dst_conn.executemany(
                        "INSERT INTO lcia_factors (category_id, flow_name_lower, flow_category_lower, unit, factor) VALUES (?, ?, ?, ?, ?)",
                        filtered_facs,
                    )

        for mdb_id in method_db_ids_seen:
            mdb_row = src_conn.execute("SELECT * FROM databases WHERE id = ?", (mdb_id,)).fetchone()
            if mdb_row:
                existing_db = dst_conn.execute(
                    "SELECT process_count FROM databases WHERE id = ?", (mdb_id,)
                ).fetchone()
                proc_count = int(existing_db["process_count"]) if existing_db is not None else 0
                dst_conn.execute(
                    """
                    INSERT OR REPLACE INTO databases (id, name, format, source_file, file_sig, process_count, method_count, category_count, note)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        mdb_row["id"],
                        f"{mdb_row['name']} (Pack)",
                        mdb_row["format"],
                        out_path.name,
                        "pack",
                        proc_count,
                        per_db_methods.get(mdb_id, 0),
                        per_db_cats.get(mdb_id, 0),
                        "Compact LCIA method subset for cloud deployment.",
                    ),
                )

        # Copy matching benchmarks for selected processes (compact EF/IPCC metrics)
        if selected_list:
            import json as _json
            bm_rows = src_conn.execute("SELECT product_key, unit, metrics_json FROM benchmarks").fetchall()
            dst_proc_keys = {
                f"{row['name_lower']} - {row['geography'].lower()}": True
                for row in dst_conn.execute("SELECT name_lower, geography FROM processes").fetchall()
            }
            dst_proc_names = {
                row["name_lower"] for row in dst_conn.execute("SELECT DISTINCT name_lower FROM processes").fetchall()
            }
            kept_bms_exact = []
            for r in bm_rows:
                pk = r["product_key"]
                if pk in dst_proc_keys or pk.rsplit(" - ", 1)[0].strip() in dst_proc_names:
                    raw_metrics = _json.loads(r["metrics_json"])
                    compact = {
                        k: v
                        for k, v in raw_metrics.items()
                        if "ef 3.1" in k.lower() or "ipcc 2021" in k.lower() or "gwp" in k.lower()
                    }
                    kept_bms_exact.append((pk, r["unit"], _json.dumps(compact or raw_metrics)))
            if kept_bms_exact:
                dst_conn.executemany(
                    "INSERT OR REPLACE INTO benchmarks (product_key, unit, metrics_json) VALUES (?, ?, ?)",
                    kept_bms_exact,
                )

        dst_conn.commit()
        dst_conn.execute("VACUUM")
    finally:
        src_conn.close()
        dst_conn.close()

    import gzip as _gzip
    import shutil as _shutil

    gz_path = out_path.with_suffix(".sqlite.gz")
    with out_path.open("rb") as src_f, _gzip.open(gz_path, "wb", compresslevel=9) as dst_f:
        _shutil.copyfileobj(src_f, dst_f)
    out_path.unlink(missing_ok=True)
    return gz_path


def merge_archives_into_pack(
    pack_gz_path: Path,
    archives: list[tuple[str, Path, Optional[str]]],
) -> Path:
    """Merge additional .zip archives (JSON-LD, ILCD, or EcoSpold v1) directly into an existing .sqlite.gz pack."""
    import gzip as _gzip
    import shutil as _shutil
    import tempfile as _tempfile

    from ecolens.databases.store import _detect_zip_format, _file_sig

    store = DatabaseStore(data_dir=pack_gz_path.parent.parent)
    with _tempfile.TemporaryDirectory(prefix="ecolens_merge_pack_") as td:
        work_sqlite = Path(td) / "pack_work.sqlite"
        if pack_gz_path.exists():
            with _gzip.open(pack_gz_path, "rb") as src_f, work_sqlite.open("wb") as dst_f:
                _shutil.copyfileobj(src_f, dst_f)

        conn = sqlite3.connect(work_sqlite)
        conn.row_factory = sqlite3.Row
        conn.executescript(_SCHEMA_SQL)
        try:
            for db_id, zp, display_name in archives:
                fmt = _detect_zip_format(zp)
                if fmt == "unknown":
                    continue
                sig = _file_sig(zp)
                store._index_zip_archive(conn, zp, db_id, fmt, sig)
                if display_name:
                    conn.execute(
                        "UPDATE databases SET name = ?, source_file = ? WHERE id = ?",
                        (display_name, pack_gz_path.name, db_id),
                    )
                else:
                    conn.execute(
                        "UPDATE databases SET source_file = ? WHERE id = ?",
                        (pack_gz_path.name, db_id),
                    )
            conn.commit()
            conn.execute("VACUUM")
        finally:
            conn.close()

        tmp_gz = Path(td) / "pack_out.sqlite.gz"
        with work_sqlite.open("rb") as src_f, _gzip.open(tmp_gz, "wb", compresslevel=9) as dst_f:
            _shutil.copyfileobj(src_f, dst_f)
        pack_gz_path.parent.mkdir(parents=True, exist_ok=True)
        _shutil.move(str(tmp_gz), str(pack_gz_path))
    return pack_gz_path


if __name__ == "__main__":
    store = DatabaseStore()
    pack = build_compact_pack(store)
    size_mb = pack.stat().st_size / (1024 * 1024)
    print(f"Built pack at {pack} ({size_mb:.2f} MB)")
