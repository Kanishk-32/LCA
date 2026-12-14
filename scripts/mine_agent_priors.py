"""Mine empirical per-archetype carbon intensity priors (p25, median, p75) from indexed LCA databases."""
from __future__ import annotations

import json
import statistics
from pathlib import Path

from ecolens.agent.loader import load_archetypes
from ecolens.data_io.paths import get_data_dir
from ecolens.databases import DatabaseStore, ProductSystemRequest, solve_database_process

_SECTOR_ALLOWED_UNITS: dict[str, set[str]] = {
    "agriculture_and_food": {"kg"},
    "chemical_and_materials": {"kg"},
    "digital_and_service": {"kwh", "item"},
    "energy_and_electricity": {"kwh"},
    "manufacturing_product": {"kg"},
    "mining_and_metals": {"kg"},
    "transport_and_logistics": {"tkm"},
    "waste_and_combustion": {"kg"},
}

_ARCHETYPE_QUERY_SEEDS: dict[str, list[str]] = {
    "agriculture_and_food": ["wheat grain", "milk cow", "tomato", "cotton fibres", "bread", "rice"],
    "chemical_and_materials": ["CEM I cement", "ammonia, liquid", "polyethylene, high density", "polypropylene, granulate", "urea", "sulfuric acid"],
    "digital_and_service": ["electricity, medium voltage", "notebook computer", "desktop computer", "server"],
    "energy_and_electricity": ["electricity, high voltage", "electricity, medium voltage", "photovoltaic", "wind power", "natural gas, burned"],
    "manufacturing_product": ["steel, low-alloyed", "aluminium, primary", "flat glass", "corrugated board", "cotton fibres", "packaging film"],
    "mining_and_metals": ["gold, at refinery", "copper, at regional", "aluminium, primary", "steel, unalloyed", "iron ore"],
    "transport_and_logistics": ["transport, freight, lorry", "transport, freight, rail", "transport, freight, sea"],
    "waste_and_combustion": ["municipal solid waste, incineration", "landfill", "composting", "polyethylene, municipal incineration"],
}


def _quantile(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    pos = (len(sorted_vals) - 1) * q
    lo = int(pos)
    hi = min(len(sorted_vals) - 1, lo + 1)
    frac = pos - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def mine_priors(output_path: Path) -> dict[str, object]:
    store = DatabaseStore()
    methods = store.list_lcia_methods()
    ef_method = (
        next((m for m in methods if m.name == "EF v3.1"), None)
        or next((m for m in methods if "ipcc 2021" in m.name.lower()), None)
    )
    if ef_method is None:
        raise RuntimeError("No EF v3.1 or IPCC 2021 LCIA method available in DatabaseStore.")

    archetypes = load_archetypes()
    priors: dict[str, object] = {}

    for arch_id, queries in _ARCHETYPE_QUERY_SEEDS.items():
        if arch_id not in archetypes:
            continue
        samples: list[dict[str, object]] = []
        seen: set[tuple[str, str]] = set()
        allowed_units = _SECTOR_ALLOWED_UNITS.get(arch_id, {"kg"})
        seen_names: set[str] = set()
        for query in queries:
            hits = store.search_processes(q=query, limit=6)
            for hit in hits:
                key = (hit.db_id, hit.process_id)
                norm_name = hit.name.lstrip("0123456789. ").strip().lower()
                if key in seen or norm_name in seen_names:
                    continue
                seen.add(key)
                if (hit.unit or "").strip().lower() not in allowed_units:
                    continue
                seen_names.add(norm_name)
                try:
                    sol = solve_database_process(
                        store,
                        ProductSystemRequest(
                            db_id=hit.db_id,
                            process_id=hit.process_id,
                            amount=1.0,
                            lcia_method_id=ef_method.id,
                            max_depth=6,
                        ),
                    )
                    cc = next(
                        (c for c in sol.category_scores if "climate" in c.category_name.lower() or "gwp" in c.category_name.lower()),
                        None,
                    )
                    if cc is None or cc.total_impact <= 0:
                        continue
                    val = float(cc.total_impact)
                    low_u = (cc.unit or "").lower()
                    if "gram" in low_u or low_u == "g co2 eq":
                        val /= 1000.0
                    samples.append(
                        {
                            "db_id": hit.db_id,
                            "name": hit.name,
                            "unit": hit.unit,
                            "kg_co2e_per_unit": round(val, 4),
                        }
                    )
                except Exception:
                    continue
                if len(samples) >= 8:
                    break
            if len(samples) >= 8:
                break

        vals = sorted(float(s["kg_co2e_per_unit"]) for s in samples)
        if vals:
            priors[arch_id] = {
                "method": ef_method.name,
                "sample_count": len(vals),
                "p25_kg_co2e": round(_quantile(vals, 0.25), 4),
                "median_kg_co2e": round(statistics.median(vals), 4),
                "p75_kg_co2e": round(_quantile(vals, 0.75), 4),
                "exemplars": samples[:5],
            }

    payload = {
        "version": 1,
        "source_method": ef_method.name,
        "sectors": priors,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


if __name__ == "__main__":
    out = get_data_dir() / "agent" / "sector_priors.json"
    result = mine_priors(out)
    for sid, info in result["sectors"].items():
        print(f"{sid}: n={info['sample_count']} p25={info['p25_kg_co2e']} median={info['median_kg_co2e']} p75={info['p75_kg_co2e']}")
