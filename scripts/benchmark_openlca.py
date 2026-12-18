"""Benchmark EcoLens internal solver consistency and local BAFU workbook checks.

Runs two benchmark suites:
1. Internal consistency (canvas vs database solver): compares EcoLens's canvas solver
   (`run_lca`), JSON-LD export (`export_diagram_jsonld`), and internal recursive database
   solver (`solve_database_process`) on identical product systems. This is an internal
   self-consistency check, not an external calculation in openLCA 2.x (see
   `scripts/export_for_openlca.py`, `docs/openlca_benchmark.md`, and
   `scripts/compare_openlca_results.py` for openLCA 2.x verification).
2. Local BAFU-2026 vs pre-computed openLCA EF v3.1 workbook values when local database
   archives are present under `data/databases/` or `data/packs/`.

Usage:
    python scripts/benchmark_openlca.py
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import zipfile

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from ecolens.data_io import export_diagram_jsonld
from ecolens.databases import DatabaseStore, ProductSystemRequest, solve_database_process
from ecolens.engine import run_lca
from ecolens.models import ImpactMethod, ProjectDiagram


def run_internal_consistency_check() -> list[tuple[str, float, float]]:
    """Verify exact numerical agreement between EcoLens canvas and internal DB solvers."""
    urea_diagram = ProjectDiagram.model_validate(
        {
            "project": {
                "name": "Internal Consistency Urea Chain",
                "functional_unit": {"node": "prod", "amount": 1.0, "unit": "kg"},
                "method": "ef31_climate_change",
            },
            "nodes": [
                {"id": "grid", "type": "source", "name": "Grid Electricity", "stage": "cradle", "reference_amount": 1.0, "reference_unit": "kWh"},
                {"id": "ammonia", "type": "process", "name": "Ammonia Synthesis", "stage": "gate", "reference_amount": 1.0, "reference_unit": "kg"},
                {"id": "urea", "type": "process", "name": "Urea Synthesis", "stage": "gate"},
                {"id": "prod", "type": "product", "name": "Granular Urea", "stage": "gate"},
                {"id": "env", "type": "environment", "name": "Environment"},
            ],
            "edges": [
                {"from": "grid", "to": "ammonia", "flow": "electricity_mv", "kind": "energy", "amount": 1.2, "unit": "kWh"},
                {"from": "grid", "to": "urea", "flow": "electricity_mv", "kind": "energy", "amount": 0.4, "unit": "kWh"},
                {"from": "grid", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 0.55, "unit": "kg"},
                {"from": "ammonia", "to": "urea", "flow": "ammonia_liq", "kind": "material", "amount": 0.58, "unit": "kg"},
                {"from": "ammonia", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 1.60, "unit": "kg"},
                {"from": "ammonia", "to": "env", "flow": "n2o", "kind": "emission", "amount": 0.002, "unit": "kg"},
                {"from": "urea", "to": "prod", "flow": "urea_granular", "kind": "material", "amount": 1.0, "unit": "kg"},
                {"from": "urea", "to": "env", "flow": "ch4_fossil", "kind": "emission", "amount": 0.01, "unit": "kg"},
            ],
        }
    )

    method = ImpactMethod(
        id="ef31_climate_change",
        name="EF v3.1 Climate Change",
        category="climate_change",
        unit="kg CO2e",
        factors={"co2_fossil": 1.0, "ch4_fossil": 29.8, "n2o": 273.0},
        factor_units={"co2_fossil": "kg", "ch4_fossil": "kg", "n2o": "kg"},
    )
    canvas_res = run_lca(urea_diagram, method)
    jsonld_doc = export_diagram_jsonld(urea_diagram)

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "data"
        db_dir = root / "databases"
        (root / "starter").mkdir(parents=True)
        db_dir.mkdir(parents=True)

        def ecospold_xml(name: str, unit: str, amount: float, exchanges: str) -> bytes:
            return f"""<?xml version="1.0" encoding="utf-8"?>
<ecoSpold xmlns="http://www.EcoInvent.org/EcoSpold01">
  <dataset number="1" generator="openlca-parity">
    <metaInformation>
      <processInformation>
        <referenceFunction name="{name}" unit="{unit}" amount="{amount}" category="Chemicals" subCategory="Parity" />
        <geography location="GLO" />
      </processInformation>
    </metaInformation>
    <flowData>
      <exchange number="1" name="{name}" unit="{unit}" meanValue="{amount}" category="Chemicals" subCategory="Parity"><outputGroup>0</outputGroup></exchange>
      {exchanges}
    </flowData>
  </dataset>
</ecoSpold>""".encode("utf-8")

        with zipfile.ZipFile(db_dir / "parity_db.zip", "w") as z:
            z.writestr(
                "ecoSpold files/process_0001.xml",
                ecospold_xml(
                    "electricity_mv",
                    "kWh",
                    1.0,
                    '<exchange number="2" name="Carbon dioxide, fossil" unit="kg" meanValue="0.55" category="air" subCategory="unspecified"><outputGroup>4</outputGroup></exchange>',
                ),
            )
            z.writestr(
                "ecoSpold files/process_0002.xml",
                ecospold_xml(
                    "ammonia_liq",
                    "kg",
                    1.0,
                    '<exchange number="2" name="electricity_mv" unit="kWh" meanValue="1.2" category="Energy"><inputGroup>5</inputGroup></exchange>'
                    '<exchange number="3" name="Carbon dioxide, fossil" unit="kg" meanValue="1.60" category="air" subCategory="unspecified"><outputGroup>4</outputGroup></exchange>'
                    '<exchange number="4" name="Dinitrogen monoxide" unit="kg" meanValue="0.002" category="air" subCategory="unspecified"><outputGroup>4</outputGroup></exchange>',
                ),
            )
            z.writestr(
                "ecoSpold files/process_0003.xml",
                ecospold_xml(
                    "urea_granular",
                    "kg",
                    1.0,
                    '<exchange number="2" name="ammonia_liq" unit="kg" meanValue="0.58" category="Chemicals"><inputGroup>5</inputGroup></exchange>'
                    '<exchange number="3" name="electricity_mv" unit="kWh" meanValue="0.4" category="Energy"><inputGroup>5</inputGroup></exchange>'
                    '<exchange number="4" name="Methane, fossil" unit="kg" meanValue="0.01" category="air" subCategory="unspecified"><outputGroup>4</outputGroup></exchange>',
                ),
            )

        with zipfile.ZipFile(db_dir / "parity_methods.zip", "w") as z:
            z.writestr("openlca.json", json.dumps({"schemaVersion": 5}))
            z.writestr(
                "lcia_categories/cat-cc.json",
                json.dumps(
                    {
                        "@id": "cat-cc",
                        "name": "Climate change",
                        "refUnit": "kg CO2-Eq",
                        "impactFactors": [
                            {"value": 1.0, "flow": {"name": "Carbon dioxide, fossil", "category": "Emission to air/unspecified"}, "unit": {"name": "kg"}},
                            {"value": 29.8, "flow": {"name": "Methane, fossil", "category": "Emission to air/unspecified"}, "unit": {"name": "kg"}},
                            {"value": 273.0, "flow": {"name": "Dinitrogen monoxide", "category": "Emission to air/unspecified"}, "unit": {"name": "kg"}},
                        ],
                    }
                ),
            )
            z.writestr(
                "lcia_methods/method-ef.json",
                json.dumps(
                    {
                        "@id": "method-ef",
                        "name": "EF v3.1 (Parity)",
                        "impactCategories": [{"@id": "cat-cc", "name": "Climate change"}],
                    }
                ),
            )

        store = DatabaseStore(data_dir=root)
        urea_proc = store.search_processes(q="urea_granular")[0]
        methods = store.list_lcia_methods()
        db_res = solve_database_process(
            store,
            ProductSystemRequest(
                db_id=urea_proc.db_id,
                process_id=urea_proc.process_id,
                amount=1.0,
                lcia_method_id=methods[0].id,
            ),
        )
        assert len(jsonld_doc["processes"]) >= 3
        return [
            (
                "Shared Urea Chain (GWP100)",
                canvas_res.solution.total_impact,
                db_res.category_scores[0].total_impact,
            )
        ]


def run_local_bafu_benchmark() -> list[tuple[str, str, float, float, float]]:
    """Compare EcoLens `solve_database_process` against local openLCA/BAFU EF 3.1 results."""
    store = DatabaseStore()
    ef_method = next((m for m in store.list_lcia_methods() if m.name == "EF v3.1"), None)
    if ef_method is None:
        return []

    targets = [
        ("urea, as n, at regional storehouse", "RER"),
        ("ammonia, liquid, at regional storehouse", "RER"),
        ("steel, converter, low-alloyed, at plant", "RER"),
        ("polyethylene, hdpe, granulate, at plant", "RER"),
    ]
    benchmark_cats = {
        "Climate change: fossil",
        "Acidification",
        "Eutrophication: terrestrial",
        "Eutrophication: freshwater",
        "Energy resources: non-renewable",
    }

    rows: list[tuple[str, str, float, float, float]] = []
    for query, geo in targets:
        hits = store.search_processes(q=query, db_id="bafu_2026", geography=geo, limit=1)
        if not hits:
            continue
        res = solve_database_process(
            store,
            ProductSystemRequest(
                db_id="bafu_2026",
                process_id=hits[0].process_id,
                amount=1.0,
                lcia_method_id=ef_method.id,
            ),
        )
        for cat in res.category_scores:
            if cat.category_name in benchmark_cats and cat.benchmark_impact and cat.benchmark_impact > 0:
                rel_pct = ((cat.total_impact - cat.benchmark_impact) / cat.benchmark_impact) * 100.0
                rows.append((hits[0].name, cat.category_name, cat.total_impact, cat.benchmark_impact, rel_pct))
    return rows


def run_shared_product_system_parity() -> list[tuple[str, float, float]]:
    """Backwards-compatible alias for `run_internal_consistency_check`."""
    return run_internal_consistency_check()


def main() -> None:
    print("=== 1. Internal consistency (canvas vs database solver) ===")
    for label, canvas_val, db_val in run_internal_consistency_check():
        diff_pct = ((canvas_val - db_val) / db_val * 100.0) if db_val else 0.0
        print(f"  {label:<32} canvas={canvas_val:.6f}  db_solver={db_val:.6f}  delta={diff_pct:+.6f}%")

    print("\n=== 2. BAFU-2026 vs openLCA EF 3.1 Workbook Benchmark ===")
    try:
        rows = run_local_bafu_benchmark()
    except FileNotFoundError:
        rows = []
    if not rows:
        print("  (Skipped: local BAFU/ecoinvent database archives not present)")
        return
    for proc_name, cat_name, calc_v, bench_v, rel in rows:
        print(f"  {proc_name[:38]:<38} | {cat_name:<32} | calc={calc_v:>10.5g} | openLCA={bench_v:>10.5g} | {rel:+.3f}%")


if __name__ == "__main__":
    main()
