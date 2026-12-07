from __future__ import annotations

from pathlib import Path
import pytest

from ecolens.databases import DatabaseStore, ProductSystemRequest, solve_database_process
from scripts.benchmark_openlca import run_shared_product_system_parity

_HAS_LOCAL_DBS = any((Path(__file__).resolve().parents[1] / "data" / "databases").glob("*.zip"))


def test_shared_product_system_parity_with_openlca_solver() -> None:
    results = run_shared_product_system_parity()
    assert results
    for _label, canvas_val, db_val in results:
        assert canvas_val > 0.0
        assert canvas_val == pytest.approx(db_val, rel=1e-9)


@pytest.mark.skipif(not _HAS_LOCAL_DBS, reason="Local gitignored BAFU/ecoinvent archives not present in CI")
def test_openlca_bafu_ef31_benchmark_suite() -> None:
    store = DatabaseStore()
    ef_method = next(m for m in store.list_lcia_methods() if m.name == "EF v3.1")
    targets = [
        ("urea, as n, at regional storehouse", "RER"),
        ("ammonia, liquid, at regional storehouse", "RER"),
        ("steel, converter, low-alloyed, at plant", "RER"),
        ("polyethylene, hdpe, granulate, at plant", "RER"),
    ]
    checked_cats = {
        "Climate change: fossil",
        "Acidification",
        "Eutrophication: terrestrial",
        "Eutrophication: freshwater",
        "Energy resources: non-renewable",
    }

    verified = 0
    for query, geo in targets:
        hits = store.search_processes(q=query, db_id="bafu_2026", geography=geo, limit=1)
        assert hits, f"Expected BAFU benchmark process for {query} ({geo})"
        res = solve_database_process(
            store,
            ProductSystemRequest(
                db_id="bafu_2026",
                process_id=hits[0].process_id,
                amount=1.0,
                lcia_method_id=ef_method.id,
            ),
        )
        assert res.residual_error < 1e-10
        assert res.warnings  # Zero-scored elementary flows are warned transparently
        for cat in res.category_scores:
            if cat.category_name in checked_cats and cat.benchmark_impact and cat.benchmark_impact > 0:
                assert cat.total_impact == pytest.approx(cat.benchmark_impact, rel=0.01), (
                    f"{hits[0].name} / {cat.category_name}: {cat.total_impact} != {cat.benchmark_impact}"
                )
                verified += 1

    assert verified >= 16
