from __future__ import annotations

from collections import defaultdict, deque
import numpy as np
from typing import Optional

from ecolens.config import (
    database_license,
    default_scope_id,
    geo_priority,
    natural_gas_lhv_mj_per_kg,
    natural_gas_lhv_mj_per_m3,
    water_density_kg_per_m3,
)
from ecolens.databases.schema import (
    DbExchange,
    DbProcessDetail,
    ProcessToDiagramRequest,
    ProductSystemCategoryScore,
    ProductSystemContributor,
    ProductSystemFlowResult,
    ProductSystemRequest,
    ProductSystemResult,
)
from ecolens.databases.store import DatabaseStore
from ecolens.models import ProjectDiagram
from ecolens.units import UnitError, convert


def _compartment_of(category: str) -> str:
    low = category.lower()
    if "air" in low:
        return "air"
    if "water" in low:
        return "water"
    if "soil" in low:
        return "soil"
    if "resource" in low or "raw" in low:
        return "resource"
    return "other"


def _subcompartment_of(category: str, sub_category: str = "") -> str:
    text = f"{category} {sub_category}".lower()
    if "high" in text and "pop" in text:
        return "high_pop"
    if "low" in text and "pop" in text:
        return "low_pop"
    if "stratosphere" in text or "upper troposphere" in text:
        return "stratosphere"
    if "surface water" in text or "river" in text or "lake" in text:
        return "surface_water"
    if "ground" in text:
        return "groundwater"
    if "ocean" in text or "sea" in text:
        return "ocean"
    if "agricultural" in text:
        return "agricultural"
    if "industrial" in text:
        return "industrial"
    if "forestry" in text:
        return "forestry"
    if "unspecified" in text:
        return "unspecified"
    return "other"


def _build_factor_lookup(
    raw_factors: list[tuple[str, str, str, float]],
) -> dict[tuple[str, str], list[tuple[str, str, float]]]:
    """Index LCIA factors by (flow_name_lower, compartment) -> [(subcomp, unit, factor)]."""
    lookup: dict[tuple[str, str], list[tuple[str, str, float]]] = defaultdict(list)
    for flow_name_lower, flow_cat_lower, unit, factor in raw_factors:
        comp = _compartment_of(flow_cat_lower)
        sub = _subcompartment_of(flow_cat_lower)
        lookup[(flow_name_lower, comp)].append((sub, unit, factor))
    return lookup


_ECOSPOLD_FLOW_SUFFIXES = ("/m3", "/nm3", "/kg", "/mj", "/kwh", "/l")

_DB_UNIT_ALIASES = {
    "nm3": "m3",
    "normal m3": "m3",
    "sm3": "m3",
    "l": "L",
    "litre": "L",
    "liter": "L",
    "p": "item",
    "unit": "item",
    "units": "item",
    "piece": "item",
    "pieces": "item",
    "metric ton": "t",
    "metric ton*km": "tkm",
    "kbq": "kBq",
    "bq": "Bq",
    "lb av": "lb",
    "cu ft": "ft**3",
    "gal (us liq)": "gallon",
    "oz av": "oz",
    "sh tn": "short_ton",
    "item(s)": "item",
    "usd": "USD",
    "btu": "Btu",
    "ft2": "ft**2",
    "gal (imp)": "imperial_gallon",
    "gal (us fl)": "gallon",
    "m2": "m**2",
    "m2*a": "m**2 * year",
    "m2a": "m**2 * year",
    "m3*a": "m**3 * year",
    "m3y": "m**3 * year",
    "kmy": "km * year",
    "my": "m * year",
    "p*km": "personkm",
    "personkm": "personkm",
}


def _convert_db_exchange_amount(
    amount: float,
    src_unit: str,
    dst_unit: str,
    flow_name: str,
    target_name: str,
) -> float:
    """Convert an exchange quantity to a provider reference unit, raising on incompatible dimensions."""
    u_src = _norm_db_unit(src_unit)
    u_dst = _norm_db_unit(dst_unit)
    if u_src == u_dst:
        return amount
    try:
        return convert(amount, u_src, u_dst)
    except UnitError as exc:
        low = flow_name.lower()
        # Handle documented physical density / calorific equivalences for water & natural gas
        if low == "water" or low.startswith("water, ") or low.startswith("water "):
            try:
                water_density = water_density_kg_per_m3()
                if u_dst == "m3":
                    return convert(amount, u_src, "kg") / water_density
                if u_dst == "kg":
                    return convert(amount, u_src, "m3") * water_density
            except UnitError:
                pass
        if low.startswith("natural gas"):
            try:
                lhv_m3 = natural_gas_lhv_mj_per_m3()
                lhv_kg = natural_gas_lhv_mj_per_kg()
                if u_dst in {"MJ", "kJ", "GJ", "kWh", "MWh"}:
                    if u_src in {"m3", "ft**3", "L"}:
                        return convert(convert(amount, u_src, "m3") * lhv_m3, "MJ", u_dst)
                    return convert(convert(amount, u_src, "kg") * lhv_kg, "MJ", u_dst)
                if u_src in {"MJ", "kJ", "GJ", "kWh", "MWh"}:
                    mj_amt = convert(amount, u_src, "MJ")
                    if u_dst in {"m3", "ft**3", "L"}:
                        return convert(mj_amt / lhv_m3, "m3", u_dst)
                    return convert(mj_amt / lhv_kg, "kg", u_dst)
            except UnitError:
                pass
        raise ValueError(
            f"Unit mismatch linking '{flow_name}' ({src_unit}) into provider '{target_name}' ({dst_unit}): {exc}"
        ) from exc


def _strip_ecospold_suffix(name_lower: str) -> str:
    for suf in _ECOSPOLD_FLOW_SUFFIXES:
        if name_lower.endswith(suf):
            return name_lower[: -len(suf)].strip()
    return name_lower


def _norm_db_unit(raw: str) -> str:
    s = (raw or "").strip()
    return _DB_UNIT_ALIASES.get(s.lower(), s)


def _match_factor(
    lookup: dict[tuple[str, str], list[tuple[str, str, float]]],
    flow_name: str,
    category: str,
    sub_category: str,
    amount: float,
    unit: str,
) -> float:
    comp = _compartment_of(category)
    sub = _subcompartment_of(category, sub_category)
    low = flow_name.lower()
    candidates = lookup.get((low, comp))
    if not candidates:
        stripped = _strip_ecospold_suffix(low)
        if stripped != low:
            candidates = lookup.get((stripped, comp))
    if not candidates:
        return 0.0

    chosen = next((c for c in candidates if c[0] == sub), None)
    if chosen is None:
        chosen = next((c for c in candidates if c[0] == "unspecified"), None)
    if chosen is None:
        chosen = candidates[0]

    _, target_unit, factor = chosen
    src_u = _norm_db_unit(unit)
    dst_u = _norm_db_unit(target_unit)
    if src_u == dst_u:
        return amount * factor
    try:
        converted = convert(amount, src_u, dst_u)
        return converted * factor
    # Handle pure-water mass <-> volume conversion.
    except UnitError as exc:
        if low == "water" or low.startswith("water, ") or low.startswith("water "):
            try:
                water_density = water_density_kg_per_m3()
                if dst_u == "m3":
                    return convert(amount, src_u, "kg") / water_density * factor
                if dst_u == "kg":
                    return convert(amount, src_u, "m3") * water_density * factor
            except UnitError:
                pass
        raise ValueError(
            f"LCIA factor unit mismatch for elementary flow '{flow_name}' ({unit} vs factor unit '{target_unit}'): {exc}"
        ) from exc


def _benchmark_for_category(
    category_name: str, benchmarks: dict[str, float], scale: float
) -> Optional[float]:
    if not benchmarks:
        return None
    low = category_name.lower()
    if low in {"climate change", "climate change - global warming potential (gwp100)"}:
        for k in ("Climate change [kg CO2 eq]", "GWP 100 [kg CO2-eq]"):
            if k in benchmarks:
                return benchmarks[k] * scale
    if low == "climate change: fossil":
        for k, val in benchmarks.items():
            if "climate change (fossil)" in k.lower():
                return val * scale
    if low == "acidification":
        for k, val in benchmarks.items():
            if "acidification" in k.lower():
                return val * scale
    if low == "eutrophication: freshwater":
        for k, val in benchmarks.items():
            if "eutrophication freshwater" in k.lower():
                return val * scale
    if low == "eutrophication: marine":
        for k, val in benchmarks.items():
            if "eutrophication marine" in k.lower():
                return val * scale
    if low == "eutrophication: terrestrial":
        for k, val in benchmarks.items():
            if "eutrophication terrestrial" in k.lower():
                return val * scale
    if low == "energy resources: non-renewable":
        for k, val in benchmarks.items():
            if "resource use fossils" in k.lower():
                return val * scale
    if low == "water use":
        for k, val in benchmarks.items():
            if "water use" in k.lower():
                return val * scale
    if low == "ozone depletion":
        for k, val in benchmarks.items():
            if "ozone depletion" in k.lower():
                return val * scale
    if low == "particulate matter formation":
        for k, val in benchmarks.items():
            if "particulate matter" in k.lower():
                return val * scale
    if low == "photochemical oxidant formation: human health":
        for k, val in benchmarks.items():
            if "photochemical ozone formation" in k.lower():
                return val * scale
    return None


def _pick_provider_from_cache(
    by_name_unit: dict[tuple[str, str], list],
    flow_name: str,
    unit: str,
    preferred_geo: str,
    location_hint: Optional[str],
):
    cands = by_name_unit.get((flow_name.lower(), unit)) or by_name_unit.get((flow_name.lower(), ""))
    if not cands:
        return None
    geo_priority_list = [g for g in [location_hint, preferred_geo, *geo_priority()] if g]
    best = cands[0]
    best_rank = len(geo_priority_list) + 1
    for c in cands:
        rank = geo_priority_list.index(c.geography) if c.geography in geo_priority_list else len(geo_priority_list)
        if rank < best_rank:
            best = c
            best_rank = rank
    return best


def _pick_primary_category(categories):
    for exact in ("climate change", "climate change - global warming potential (gwp100)"):
        hit = next((c for c in categories if c.name.lower() == exact), None)
        if hit is not None:
            return hit
    hit = next(
        (
            c
            for c in categories
            if "climate change" in c.name.lower()
            and "gwp100" in c.name.lower()
            and not any(x in c.name.lower() for x in ("aircraft", "biogenic", "land use", "slcf"))
        ),
        None,
    )
    if hit is not None:
        return hit
    return next((c for c in categories if "climate change" in c.name.lower()), categories[0] if categories else None)


def solve_database_process(
    store: DatabaseStore,
    req: ProductSystemRequest,
    max_processes: Optional[int] = None,
) -> ProductSystemResult:
    """Recursively link unit processes from a database and solve s = A^-1 f, g = B s, h = C g."""
    if max_processes is None:
        from ecolens.config import default_product_system_max_processes

        max_processes = default_product_system_max_processes()
    root_proc = store.get_process(req.db_id, req.process_id)
    method_info, factors_by_cat = store.load_method_factors(req.lcia_method_id)
    all_procs, by_name_unit = store.load_graph_cache(req.db_id)

    processes: dict[str, DbProcessDetail] = {root_proc.process_id: all_procs.get(root_proc.process_id, root_proc)}
    links: list[tuple[str, str, str, float, str]] = []  # (provider_id, consumer_id, flow_name, amount, unit)
    queue: deque[tuple[str, int]] = deque([(root_proc.process_id, 0)])
    visited: set[str] = set()

    while queue and len(processes) < max_processes:
        cur_id, depth = queue.popleft()
        if cur_id in visited:
            continue
        visited.add(cur_id)
        cur_proc = processes[cur_id]
        if depth >= req.max_depth:
            continue

        for ex in cur_proc.exchanges:
            if not ex.is_input or ex.is_elementary or ex.amount == 0.0:
                continue
            prov = _pick_provider_from_cache(
                by_name_unit,
                ex.flow_name,
                ex.unit,
                preferred_geo=cur_proc.geography,
                location_hint=ex.location,
            )
            if prov is None:
                continue
            if prov.process_id not in processes:
                if len(processes) >= max_processes:
                    continue
                processes[prov.process_id] = all_procs[prov.process_id]
                queue.append((prov.process_id, depth + 1))
            links.append((prov.process_id, cur_id, ex.flow_name, ex.amount, ex.unit))

    proc_ids = list(processes.keys())
    idx_map = {pid: i for i, pid in enumerate(proc_ids)}
    n = len(proc_ids)
    A = np.zeros((n, n), dtype=float)
    for i, pid in enumerate(proc_ids):
        A[i, i] = processes[pid].amount or 1.0

    for prov_id, cons_id, flow_name, amt, unit in links:
        if prov_id not in idx_map or cons_id not in idx_map:
            continue
        i = idx_map[prov_id]
        j = idx_map[cons_id]
        prov_proc = processes[prov_id]
        conv_amt = _convert_db_exchange_amount(amt, unit, prov_proc.unit, flow_name, prov_proc.name)
        A[i, j] -= conv_amt

    f = np.zeros(n, dtype=float)
    target_unit = _norm_db_unit(req.unit or root_proc.unit)
    root_u = _norm_db_unit(root_proc.unit)
    if target_unit == root_u:
        f[0] = req.amount
    else:
        try:
            f[0] = convert(req.amount, target_unit, root_u)
        except UnitError as exc:
            raise ValueError(
                f"Requested unit '{req.unit}' is incompatible with process '{root_proc.name}' unit '{root_proc.unit}': {exc}"
            ) from exc

    col_scales = np.diag(A).copy()
    if np.any(col_scales == 0.0):
        raise ValueError(f"Database product system for '{root_proc.name}' has a zero reference diagonal.")
    a_norm = A / col_scales[np.newaxis, :]
    try:
        s_norm = np.linalg.solve(a_norm, f)
    except np.linalg.LinAlgError as exc:
        raise ValueError(f"Database product system for '{root_proc.name}' is singular and cannot be solved.") from exc
    s = s_norm / col_scales
    with np.errstate(all="ignore"):
        residual = float(np.nanmax(np.abs(A @ s - f))) if n else 0.0

    primary_cat = _pick_primary_category(method_info.categories)

    lookups = {
        cat.id: _build_factor_lookup(factors_by_cat.get(cat.id, []))
        for cat in method_info.categories
    }

    cat_totals: dict[str, float] = defaultdict(float)
    proc_primary_impacts: dict[str, float] = defaultdict(float)
    elem_totals: dict[tuple[str, str, str], float] = defaultdict(float)
    elem_primary_impacts: dict[tuple[str, str, str], float] = defaultdict(float)

    for i, pid in enumerate(proc_ids):
        scale_i = float(s[i])
        if abs(scale_i) < 1e-15:
            continue
        proc = processes[pid]
        for ex in proc.exchanges:
            if not ex.is_elementary or ex.amount == 0.0:
                continue
            scaled_amt = ex.amount * scale_i
            comp = _compartment_of(ex.category)
            elem_key = (ex.flow_name, comp, ex.unit)
            elem_totals[elem_key] += scaled_amt

            for cat in method_info.categories:
                imp = _match_factor(
                    lookups[cat.id],
                    ex.flow_name,
                    ex.category,
                    ex.sub_category,
                    scaled_amt,
                    ex.unit,
                )
                if imp != 0.0:
                    cat_totals[cat.id] += imp
                    if primary_cat and cat.id == primary_cat.id:
                        proc_primary_impacts[pid] += imp
                        elem_primary_impacts[elem_key] += imp

    bm_scale = f[0] / (root_proc.amount or 1.0)
    category_scores = [
        ProductSystemCategoryScore(
            category_id=cat.id,
            category_name=cat.name,
            unit=cat.unit,
            total_impact=cat_totals.get(cat.id, 0.0),
            benchmark_impact=_benchmark_for_category(cat.name, root_proc.benchmarks, bm_scale),
        )
        for cat in method_info.categories
    ]

    primary_total = cat_totals.get(primary_cat.id, 0.0) if primary_cat else 0.0
    contributors = []
    for i, pid in enumerate(proc_ids):
        imp = proc_primary_impacts.get(pid, 0.0)
        if abs(imp) < 1e-15:
            continue
        p = processes[pid]
        contributors.append(
            ProductSystemContributor(
                process_id=pid,
                name=p.name,
                geography=p.geography,
                scaling_factor=float(s[i]),
                unit=p.unit,
                impact=imp,
                share_pct=(imp / primary_total * 100.0) if abs(primary_total) > 1e-12 else 0.0,
            )
        )
    contributors.sort(key=lambda item: abs(item.impact), reverse=True)

    top_flows = [
        ProductSystemFlowResult(
            flow_name=fname,
            compartment=comp,
            amount=amt,
            unit=unit,
            impact=elem_primary_impacts.get((fname, comp, unit), 0.0),
        )
        for (fname, comp, unit), amt in elem_totals.items()
        if abs(elem_primary_impacts.get((fname, comp, unit), 0.0)) > 1e-15
    ]
    top_flows.sort(key=lambda item: abs(item.impact), reverse=True)

    uncharacterized_primary: list[str] = []
    seen_unchar: set[str] = set()
    zero_factor_matched: list[str] = []
    seen_zero_fac: set[str] = set()
    if primary_cat:
        primary_lookup = lookups[primary_cat.id]
        for (fname, comp, _unit), amt in elem_totals.items():
            if abs(amt) <= 1e-18 or fname.lower() == "heat, waste":
                continue
            imp_val = elem_primary_impacts.get((fname, comp, _unit), 0.0)
            if abs(imp_val) <= 1e-18:
                flow_key = (fname.lower(), comp)
                stripped_key = (_strip_ecospold_suffix(fname.lower()), comp)
                has_entry = bool(primary_lookup.get(flow_key) or primary_lookup.get(stripped_key))
                if has_entry:
                    if fname not in seen_zero_fac:
                        seen_zero_fac.add(fname)
                        zero_factor_matched.append(fname)
                elif fname not in seen_unchar:
                    seen_unchar.add(fname)
                    uncharacterized_primary.append(fname)

    db_warnings: list[str] = []
    if zero_factor_matched:
        preview = ", ".join(zero_factor_matched[:4])
        more = f" (+{len(zero_factor_matched) - 4} more)" if len(zero_factor_matched) > 4 else ""
        db_warnings.append(
            f"{len(zero_factor_matched)} non-zero elementary flow(s) matched explicit 0.0 CF in '{primary_cat.name}': {preview}{more}."
        )
    if uncharacterized_primary:
        preview = ", ".join(uncharacterized_primary[:4])
        more = f" (+{len(uncharacterized_primary) - 4} more)" if len(uncharacterized_primary) > 4 else ""
        db_warnings.append(
            f"{len(uncharacterized_primary)} non-zero elementary flow(s) had no characterization factor in '{primary_cat.name}' and scored 0: {preview}{more}."
        )

    return ProductSystemResult(
        db_id=req.db_id,
        process_id=root_proc.process_id,
        process_name=root_proc.name,
        geography=root_proc.geography,
        functional_unit_amount=req.amount,
        functional_unit=target_unit,
        lcia_method_id=method_info.id,
        lcia_method_name=method_info.name,
        linked_process_count=len(proc_ids),
        residual_error=residual,
        category_scores=category_scores,
        primary_category=primary_cat.name if primary_cat else None,
        top_processes=contributors[:20],
        top_elementary_flows=top_flows[:25],
        benchmarks={k: v * bm_scale for k, v in root_proc.benchmarks.items()},
        uncharacterized_flows=(zero_factor_matched + uncharacterized_primary)[:50],
        warnings=db_warnings,
    )


def _slug_id(text: str) -> str:
    cleaned = "".join(ch.lower() if ch.isalnum() else "_" for ch in text).strip("_")
    while "__" in cleaned:
        cleaned = cleaned.replace("__", "_")
    return (cleaned[:32] or "step").strip("_")


def _starter_flow_id_for_exchange(ex: DbExchange) -> str:
    low = ex.flow_name.lower()
    if "carbon dioxide" in low and "fossil" in low:
        return "co2_fossil"
    if "methane" in low and "fossil" in low:
        return "ch4_fossil"
    if "dinitrogen monoxide" in low or "nitrous oxide" in low:
        return "n2o"
    if "nitrogen oxides" in low:
        return "nox"
    if "sulfur dioxide" in low or "sulphur dioxide" in low:
        return "sox"
    if low == "ammonia":
        return "nh3_vent" if ex.is_elementary else "ammonia"
    if "particulates" in low:
        return "pm"
    if "phosphate" in low:
        return "phosphate_water"
    if "ammonium" in low:
        return "ammonium_ion_water"
    if "nitrate" in low:
        return "nitrate_water"
    if "electricity" in low and ex.unit.lower() in {"kwh", "mwh", "mj", "gj"}:
        return "electricity_grid"
    if "natural gas" in low and ex.unit.lower() in {"kg", "t", "m3", "nm3", "sm3"}:
        return "natural_gas"
    if "steam" in low and ex.unit.lower() in {"kg", "t", "mj", "gj", "kwh"}:
        return "steam_hp"
    if "transport" in low and "tkm" in ex.unit.lower():
        return "freight_transport"
    return _slug_id(ex.flow_name)


def process_to_diagram(store: DatabaseStore, req: ProcessToDiagramRequest) -> ProjectDiagram:
    """Convert a database unit process (and optional upstream links) into an editable ProjectDiagram."""
    from ecolens.data_io import load_units

    known_units = {u.symbol: u.symbol for u in load_units()}
    known_units_lower = {k.lower(): k for k in known_units}

    def norm_unit(raw: str) -> Optional[str]:
        s = _norm_db_unit(raw)
        if s in known_units:
            return s
        low = s.lower()
        if low in known_units_lower:
            return known_units_lower[low]
        return None

    root = store.get_process(req.db_id, req.process_id)
    root_unit = norm_unit(root.unit) or "kg"
    scale = req.amount / (root.amount or 1.0)

    nodes: list[dict] = []
    edges: list[dict] = []
    used_ids: set[str] = set()

    def unique(base: str) -> str:
        cid = _slug_id(base)
        if cid not in used_ids:
            used_ids.add(cid)
            return cid
        idx = 2
        while f"{cid}_{idx}" in used_ids:
            idx += 1
        final = f"{cid}_{idx}"
        used_ids.add(final)
        return final

    env_id = unique("environment")
    nodes.append(
        {
            "id": env_id,
            "type": "environment",
            "name": "Environment",
            "x": 620,
            "y": 420,
            "stage": "gate",
            "data_quality": "generic",
        }
    )

    root_node_id = unique(root.name)
    nodes.append(
        {
            "id": root_node_id,
            "type": "process",
            "name": f"{root.name} ({root.geography})" if root.geography else root.name,
            "x": 540,
            "y": 200,
            "stage": "gate",
            "source": f"{req.db_id}: {root.process_id}",
            "data_quality": "generic",
        }
    )

    prod_node_id = unique(f"{root.name}_product")
    nodes.append(
        {
            "id": prod_node_id,
            "type": "product",
            "name": root.name,
            "x": 860,
            "y": 200,
            "stage": "gate",
            "data_quality": "generic",
        }
    )

    out_flow_id = _slug_id(root.name)
    edges.append(
        {
            "from": root_node_id,
            "to": prod_node_id,
            "flow": out_flow_id,
            "kind": "material",
            "amount": req.amount,
            "unit": root_unit,
            "source": f"{req.db_id} reference output",
        }
    )

    def _unc_from_exchange(ex_obj: DbExchange) -> Optional[dict]:
        if not ex_obj.sd95 or ex_obj.sd95 <= 1.0:
            return None
        import math

        # EcoSpold standardDeviation95 is GSD^2 -> sigma_ln = ln(sd95)/2 -> rel CV
        sigma_ln = math.log(ex_obj.sd95) / 2.0
        sd_pct = min(200.0, round(math.sqrt(max(0.0, math.exp(sigma_ln * sigma_ln) - 1.0)) * 100.0, 2))
        dist = {1: "lognormal", 2: "normal", 3: "triangular", 4: "uniform"}.get(
            ex_obj.uncertainty_type or 1, "lognormal"
        )
        return {"distribution": dist, "sd_pct": sd_pct}

    # Add direct elementary emissions of root process
    for ex in root.exchanges:
        if ex.is_elementary and not ex.is_input and ex.amount > 0:
            # Skip uncharacterized heat_waste noise unless small number of emissions
            if ex.flow_name.lower() == "heat, waste":
                continue
            ex_unit = norm_unit(ex.unit)
            if not ex_unit:
                continue
            flow_id = _starter_flow_id_for_exchange(ex)
            edges.append(
                {
                    "from": root_node_id,
                    "to": env_id,
                    "flow": flow_id,
                    "kind": "emission",
                    "amount": ex.amount * scale,
                    "unit": ex_unit,
                    "source": f"{req.db_id} ({root.geography})",
                    "data_type": "generic",
                    "license": database_license(req.db_id),
                    "notes": f"Pedigree DQI: ({ex.pedigree})" if ex.pedigree else None,
                    "uncertainty": _unc_from_exchange(ex),
                }
            )

    _upstream_key_flows = frozenset({
        "co2_fossil", "ch4_fossil", "n2o", "nox", "sox", "nh3_vent", "pm",
        "co_emission", "voc", "phosphate_water", "nitrate_water", "waste_heat",
    })

    from ecolens.units import are_compatible

    seen_tech_flow_units: dict[str, str] = {}

    # Link upstream tier processes recursively up to req.upstream_depth (capped for readability)
    def _expand_upstream(target_node_id: str, parent_proc: DbProcessDetail, parent_scale: float, depth: int, x_pos: float, y_base: float) -> None:
        t_inputs = [
            ex for ex in parent_proc.exchanges if ex.is_input and not ex.is_elementary and ex.amount > 0
        ][: (10 if depth == 1 else 4)]
        for r_idx, tex in enumerate(t_inputs):
            tex_unit = norm_unit(tex.unit)
            if not tex_unit or len(nodes) >= 28:
                continue
            prov = (
                store.find_provider(
                    req.db_id,
                    tex.flow_name,
                    tex.unit,
                    preferred_geo=parent_proc.geography,
                    location_hint=tex.location,
                )
                if req.upstream_depth >= depth
                else None
            )
            can_recurse = prov is not None and req.upstream_depth > depth and len(nodes) < 22
            child_type = "process" if can_recurse else "source"
            child_stage = "cradle"
            child_id = unique(tex.flow_name)
            is_e = "electricity" in tex.flow_name.lower() or tex_unit.lower() in {"kwh", "mwh", "mj", "gj"}
            tflow_id = _starter_flow_id_for_exchange(tex)
            prev_unit = seen_tech_flow_units.get(tflow_id)
            if prev_unit is not None:
                try:
                    compat = are_compatible(prev_unit, tex_unit)
                except UnitError:
                    compat = prev_unit == tex_unit
                if not compat:
                    tflow_id = f"{tflow_id}_{_slug_id(tex_unit)}"
            seen_tech_flow_units.setdefault(tflow_id, tex_unit)
            nodes.append(
                {
                    "id": child_id,
                    "type": child_type,
                    "name": f"{prov.name} ({prov.geography})" if (can_recurse and prov.geography) else tex.flow_name,
                    "x": x_pos,
                    "y": y_base + r_idx * (105 if depth == 1 else 80),
                    "stage": child_stage,
                    "source": f"{req.db_id} upstream input",
                    "data_quality": "generic",
                }
            )
            edges.append(
                {
                    "from": child_id,
                    "to": target_node_id,
                    "flow": tflow_id,
                    "kind": "energy" if is_e else "material",
                    "amount": tex.amount * parent_scale,
                    "unit": tex_unit,
                    "source": f"{req.db_id} ({parent_proc.geography})",
                }
            )
            if prov is None:
                continue
            prov_detail = store.get_process(req.db_id, prov.process_id)
            ex_in_prov = _convert_db_exchange_amount(
                tex.amount * parent_scale,
                tex.unit,
                prov_detail.unit,
                tex.flow_name,
                prov_detail.name,
            )
            prov_scale = ex_in_prov / (prov_detail.amount or 1.0)
            for pex in prov_detail.exchanges:
                if pex.is_elementary and not pex.is_input and pex.amount > 0:
                    if pex.flow_name.lower() == "heat, waste":
                        continue
                    pex_unit = norm_unit(pex.unit)
                    if not pex_unit:
                        continue
                    pflow_id = _starter_flow_id_for_exchange(pex)
                    if pflow_id in _upstream_key_flows:
                        edges.append(
                            {
                                "from": child_id,
                                "to": env_id,
                                "flow": pflow_id,
                                "kind": "emission",
                                "amount": pex.amount * prov_scale,
                                "unit": pex_unit,
                                "source": f"{prov_detail.name} ({prov_detail.geography})",
                            }
                        )
            if can_recurse:
                _expand_upstream(child_id, prov_detail, prov_scale, depth + 1, max(40.0, x_pos - 260.0), y_base + r_idx * 90)

    _expand_upstream(root_node_id, root, scale, 1, 220.0 if req.upstream_depth > 1 else 120.0, 80.0)
    return ProjectDiagram.model_validate(
        {
            "project": {
                "name": f"{root.name} ({root.geography})" if root.geography else root.name,
                "functional_unit": {"node": prod_node_id, "amount": req.amount, "unit": root_unit},
                "method": req.method,
                "scope": default_scope_id(),
                "description": f"Imported from {req.db_id} ({root.process_id}). {root.included_processes}".strip(),
            },
            "nodes": nodes,
            "edges": edges,
        }
    )


def build_provider_subdiagram(
    store: DatabaseStore,
    req: ProcessToDiagramRequest,
) -> dict:
    """Build a per-unit nested sub_diagram payload ready to embed inside a canvas node."""
    unit_req = req.model_copy(update={"amount": 1.0})
    diag = process_to_diagram(store, unit_req)
    dumped = diag.model_dump(by_alias=True, exclude_none=True)

    root_proc = store.get_process(req.db_id, req.process_id)
    root_unit = _norm_db_unit(root_proc.unit) or "kg"

    prod_ids = {n["id"] for n in dumped["nodes"] if n.get("type") == "product"}
    root_node = next((n for n in dumped["nodes"] if n.get("type") == "process"), None)

    kept_nodes = [n for n in dumped["nodes"] if n["id"] not in prod_ids]
    kept_edges = [
        e for e in dumped["edges"] if e.get("to") not in prod_ids and e.get("from") not in prod_ids
    ]

    if root_node is not None:
        root_node["reference_amount"] = 1.0
        root_node["reference_unit"] = root_unit
        if not any(
            e.get("to") == root_node["id"] and e.get("kind") != "emission" for e in kept_edges
        ):
            # Primary extraction/resource processes without upstream technosphere inputs act as sources
            root_node["type"] = "source"
            root_node["stage"] = "cradle"

    return {
        "nodes": kept_nodes,
        "edges": kept_edges,
        "entry_node": root_node["id"] if root_node else None,
        "exit_node": root_node["id"] if root_node else None,
        "provider_meta": {
            "db_id": req.db_id,
            "process_id": req.process_id,
            "name": root_proc.name,
            "geography": root_proc.geography,
            "unit": root_unit,
        },
    }
