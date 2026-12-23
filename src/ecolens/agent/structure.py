from __future__ import annotations

import re
from typing import Optional

from ecolens.agent import tools
from ecolens.agent.bom import match_bom_recipe
from ecolens.agent.calc import convert_agent_unit
from ecolens.agent.loader import agent_default_value
from ecolens.agent.builder import (
    _parameter_defs,
    assemble_playbook_diagram,
    assign_layout_coordinates,
    build_project_metadata,
)
from ecolens.agent.resolver import ResolutionOutcome
from ecolens.agent.schemas import (
    AgentSession,
    ArchetypeSpec,
    DataMode,
    PipelinePlan,
    PipelineStage,
    PlaybookSpec,
    StructureEditRequest,
)
from ecolens.data_io.library import load_background_lci, load_flows
from ecolens.databases import DatabaseStore
from ecolens.models import Edge, Node, ProjectDiagram

_KNOWN_FLOW_UNITS: Optional[dict[str, tuple[str, str]]] = None


def _flow_catalog() -> dict[str, tuple[str, str]]:
    global _KNOWN_FLOW_UNITS
    if _KNOWN_FLOW_UNITS is None:
        _KNOWN_FLOW_UNITS = {f.id: (f.kind, f.default_unit) for f in load_flows()}
    return _KNOWN_FLOW_UNITS


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_") or "stage"


def _name_overlap(query: str, name: str) -> bool:
    """Reject DB links whose process name shares no keyword with the component query.

    Embedding/lexical rankers sometimes return a same-unit but unrelated process
    (e.g. 'raw milk' -> 'Camembert au lait cru'). Requiring one shared content token
    keeps obviously wrong factors out of the inventory.
    """
    stop = {"with", "from", "production", "process", "plant", "supply", "market", "average", "other"}
    q = {t for t in re.findall(r"[a-z0-9]+", (query or "").lower()) if len(t) > 3 and t not in stop}
    if not q:
        return True
    n = {t for t in re.findall(r"[a-z0-9]+", (name or "").lower()) if len(t) > 3}
    return bool(q & n)


def _db_amount(amount: float, from_unit: str, to_unit: str) -> Optional[float]:
    """Convert a component quantity into the database process reference unit.

    Database processes are quoted per their own reference unit (t, kWh, hr, m3...).
    Passing a kg quantity straight in as if it were tonnes inflates impacts by 1000x.
    Returns None when the units are dimensionally incompatible so the caller can skip
    that database link instead of fabricating a factor.
    """
    src = (from_unit or "").strip()
    dst = (to_unit or "").strip()
    if not src or not dst or src.lower() == dst.lower():
        return float(amount)
    try:
        return float(convert_agent_unit(float(amount), src, dst))
    except Exception:
        return None


def _pick_stage_flow(stage: PipelineStage, default_flow: str = "raw_material") -> tuple[str, str, str]:
    catalog = _flow_catalog()
    bg_keys = set(load_background_lci().keys())
    for fid in stage.default_flows:
        if fid in catalog:
            kind, unit = catalog[fid]
            return fid, kind, unit
    # Pick characterized flow matching stage type
    if stage.node_type == "transport":
        return ("freight_transport", "material", "tkm")
    if stage.node_type == "waste":
        return ("solid_waste", "material", "kg") if "solid_waste" in catalog else ("bottom_ash", "material", "kg")
    if "elec" in stage.id or "power" in stage.id or "grid" in stage.id:
        return ("electricity_grid", "energy", "MWh")
    if "steam" in stage.id or "thermal" in stage.id or "heat" in stage.id:
        return ("thermal_energy", "energy", "MJ")
    if "diesel" in stage.id or "fuel" in stage.id:
        return ("diesel", "material", "L") if "diesel" in bg_keys else ("natural_gas", "material", "m3")
    if "water" in stage.id:
        return ("process_water", "material", "m3") if "process_water" in catalog else ("water", "material", "L")
    if default_flow in catalog:
        kind, unit = catalog[default_flow]
        return default_flow, kind, unit
    return ("raw_material", "material", "kg")


def _synthesize_from_plan(
    session: AgentSession,
    plan: PipelinePlan,
    archetype: ArchetypeSpec,
    outcome: ResolutionOutcome,
    *,
    store: Optional[DatabaseStore] = None,
) -> ProjectDiagram:
    """Build a valid connected multi-stage ProjectDiagram directly from a generic PipelinePlan."""
    nodes: list[Node] = []
    edges: list[Edge] = []
    bg_lci = load_background_lci()

    source_prefix = (
        f"agent:{archetype.id}@no_db" if session.data_mode == "no_database" else f"agent:{archetype.id}"
    )

    for st in plan.stages:
        nodes.append(
            Node(
                id=st.id,
                type=st.node_type,
                name=st.name,
                stage=st.stage,
                ghg_scope=st.ghg_scope,
                notes=st.notes or None,
                source=source_prefix,
            )
        )

    # Filter active technosphere stages strictly to boundary scope so e.g. 'use' doesn't hijack 'cradle_to_gate'
    from ecolens.data_io import get_scope

    active_scope_id = outcome.boundary_scope or session.boundary.scope or "cradle_to_gate"
    try:
        included_stages = set(get_scope(active_scope_id).included_stages)
    except KeyError:
        included_stages = {"cradle", "gate", "use", "grave"}

    # Ensure cold_storage / added process steps remain inside active scope if user asked for them on cradle_to_gate
    for n in nodes:
        if n.id == "cold_storage" and n.stage not in included_stages and "gate" in included_stages:
            n.stage = "gate"

    def _in_scope(node: Node) -> bool:
        return (node.stage or "gate") in included_stages

    # Ensure core process, product sink, and environment sink exist in active scope
    core_procs = [n for n in nodes if n.type == "process" and _in_scope(n)]
    if not core_procs:
        core = Node(
            id="core_process",
            type="process",
            name=f"{plan.product_name} Core Operations",
            stage="gate" if "gate" in included_stages else next(iter(included_stages)),  # type: ignore[arg-type]
            ghg_scope="scope_1",
            source=source_prefix,
        )
        nodes.insert(max(0, len(nodes) - 2), core)
        core_procs = [core]
    main_proc = core_procs[0]

    prod_node = next((n for n in nodes if n.type == "product" and _in_scope(n)), None)
    if prod_node is None:
        prod_node = next((n for n in nodes if n.type == "product"), None)
        if prod_node is not None and not _in_scope(prod_node):
            prod_node.stage = main_proc.stage
    if prod_node is None:
        prod_node = Node(
            id="final_product",
            type="product",
            name=f"{plan.product_name}",
            stage=main_proc.stage or "gate",
            source=source_prefix,
        )
        nodes.append(prod_node)

    env_node = next((n for n in nodes if n.type == "environment"), None)
    if env_node is None:
        env_node = Node(
            id="env_sink",
            type="environment",
            name="Environment",
            stage=main_proc.stage or "gate",
            source=source_prefix,
        )
        nodes.append(env_node)

    stage_by_id = {st.id: st for st in plan.stages}
    fu_amt = float(session.functional_unit.amount)
    fu_unit = session.functional_unit.unit

    recipe = match_bom_recipe(session.prompt, session.functional_unit.product)
    comp_map = {c.id: c for c in recipe.components} if recipe is not None else {}

    # Scale BOM quantities cleanly when user FU unit differs from the recipe default unit:
    # - convertible units (e.g. '1 t' vs 'kg' -> 1000x; '500 g' vs 'kg' -> 0.5x; '1 MWh' vs 'kWh' -> 1000x)
    # - mass FU ('1 kg') against whole-item / area / volume recipes (e.g. 12 kg bicycle, 12 kg/m2 PV panel, 550 kg/m3 timber)
    recipe_unit_factor = 1.0
    if recipe is not None and fu_unit.lower() != recipe.default_unit.lower():
        try:
            recipe_unit_factor = float(convert_agent_unit(1.0, fu_unit, recipe.default_unit))
        except Exception:
            if fu_unit.lower() in {"kg", "g", "t"} and recipe.default_unit.lower() in {"item", "m2", "m3"}:
                try:
                    kg_per_fu = float(convert_agent_unit(1.0, fu_unit, "kg"))
                except Exception:
                    kg_per_fu = 1.0
                item_mass = 0.0
                for c in recipe.components:
                    cu = c.unit.lower()
                    if cu in {"kg", "g", "t"}:
                        try:
                            item_mass += float(convert_agent_unit(c.amount_per_unit, c.unit, "kg"))
                        except Exception:
                            item_mass += float(c.amount_per_unit)
                    elif cu == "m3":
                        item_mass += float(c.amount_per_unit) * 1000.0
                if item_mass > 0:
                    recipe_unit_factor = kg_per_fu / item_mass
    mh_map = {
        str(ex["stage_id"]): ex
        for ex in (session.multihop_exchanges or [])
        if isinstance(ex, dict) and ex.get("stage_id")
    }
    user_answered_qids = {a.qid for a in session.answers if a.origin == "user"}
    anchor_unit = (session.selected_db_ref.unit if session.selected_db_ref else "") or ""
    mh_fu_factor = _db_amount(1.0, fu_unit, anchor_unit) if anchor_unit else 1.0
    if mh_fu_factor is None or mh_fu_factor <= 0.0:
        mh_fu_factor = 1.0

    energy_kwh_per_fu = 1.0
    if archetype.id == "energy_and_electricity":
        converted_kwh = _db_amount(1.0, fu_unit, "kWh")
        if converted_kwh is not None and converted_kwh > 0.0:
            energy_kwh_per_fu = converted_kwh
        elif fu_unit.lower() == "mwh":
            energy_kwh_per_fu = 1000.0

    # Default parameter-driven quantities per unit FU across all 8 archetypes
    feedstock_mass = float(
        outcome.params.get(
            "PRIMARY_MATERIAL_MASS",
            outcome.params.get(
                "FEEDSTOCK_KG_PER_KG",
                outcome.params.get("FEEDSTOCK_RATIO", 1.15),
            ),
        )
    )
    if not comp_map and "ORE_TONNES_PER_KG" in outcome.params and outcome.params["ORE_TONNES_PER_KG"] > 0:
        feedstock_mass = float(outcome.params["ORE_TONNES_PER_KG"]) * 1000.0

    recycled_share = float(outcome.params.get("RECYCLED_SHARE", 0.0))
    if "IT_ENERGY_KWH" in outcome.params:
        pue = float(outcome.params.get("PUE", 1.0))
        elec_kwh = float(outcome.params["IT_ENERGY_KWH"]) * pue
    else:
        elec_kwh = float(
            outcome.params.get(
                "PROCESS_ELECTRICITY",
                agent_default_value("structure_default", "DEFAULT_PROCESS_ELECTRICITY_KWH", 1.5)
                if archetype.id != "energy_and_electricity"
                else 0.02 * energy_kwh_per_fu,
            )
        )

    if "CONVERSION_EFFICIENCY" in outcome.params and archetype.id == "energy_and_electricity":
        eff = max(0.05, float(outcome.params["CONVERSION_EFFICIENCY"]))
        base_mj_per_kwh = float(outcome.params["THERMAL_ENERGY_MJ_PER_KG"]) / 3.6 if "THERMAL_ENERGY_MJ_PER_KG" in outcome.params else (3.6 / eff)
        if "THERMAL_ENERGY_MJ_PER_KG" in outcome.params and float(outcome.params["THERMAL_ENERGY_MJ_PER_KG"]) == 0.0:
            thermal_mj = 0.0
        else:
            thermal_mj = (3.6 / eff) * energy_kwh_per_fu if "THERMAL_ENERGY_MJ_PER_KG" not in outcome.params else float(outcome.params["THERMAL_ENERGY_MJ_PER_KG"]) * energy_kwh_per_fu
        _ = base_mj_per_kwh
    else:
        thermal_mj = float(
            outcome.params.get(
                "THERMAL_ENERGY_MJ_PER_KG",
                agent_default_value("structure_default", "DEFAULT_THERMAL_ENERGY_MJ_PER_KG", 4.0),
            )
        )

    elec_user_override = "plant_electricity_kwh" in user_answered_qids or "service_electricity_kwh" in user_answered_qids
    co2_user_override = "direct_process_co2" in user_answered_qids

    dist_km = float(
        outcome.params.get(
            "TRANSPORT_DISTANCE",
            outcome.params.get(
                "DISTANCE_KM",
                agent_default_value("structure_default", "DEFAULT_TRANSPORT_DISTANCE_KM", 120.0),
            ),
        )
    )
    freight_ef = float(
        outcome.params.get(
            "FREIGHT_EF_PER_TKM",
            agent_default_value("structure_default", "DEFAULT_FREIGHT_EF_PER_TKM", 0.095),
        )
    )
    energy_recovery = float(outcome.params.get("ENERGY_RECOVERY", 0.0))

    # Wire multi-process sequence if user defined >1 process step
    for idx in range(len(core_procs) - 1):
        edges.append(
            Edge(
                id=f"e_chain_{idx}",
                **{"from": core_procs[idx].id, "to": core_procs[idx + 1].id},
                flow="intermediate_material",
                kind="material",
                amount=fu_amt,
                unit=fu_unit if fu_unit in {"kg", "t", "item", "MWh", "kWh", "MJ", "m3", "L"} else "kg",
                source=f"{source_prefix} stage sequence",
                data_type="estimated",
            )
        )

    # Wire upstream sources & transports into primary process step (scoped cleanly!)
    transports = [n for n in nodes if n.type == "transport" and _in_scope(n)]
    sources = [n for n in nodes if n.type == "source" and _in_scope(n)]

    material_sources: list[tuple[Node, str, str, str, float]] = []
    for src in sources:
        st_spec = stage_by_id.get(src.id) or PipelineStage(id=src.id, name=src.name, node_type="source")
        comp = comp_map.get(src.id)
        # Freight plans keep the archetype's `fuel_supply` node, but its diesel/kerosene demand
        # is described by the recipe component (L or kWh per tkm), not by the generic feedstock ratio.
        if comp is None and recipe is not None and src.id == "fuel_supply" and recipe.components:
            comp = recipe.components[0]
        mh = mh_map.get(src.id)
        if mh is not None:
            flow_id = str(mh.get("flow_id") or "raw_material")
            kind = str(mh.get("kind") or "material")
            unit = str(mh.get("unit") or "kg")
        elif comp is not None:
            flow_id = comp.flow_id
            kind = "material"
            unit = comp.unit
        elif src.id == "fuel_steam_supply" and recipe is not None and thermal_mj > 0:
            # Wire BOM thermal_mj cleanly as MJ thermal_energy instead of falling back to FEEDSTOCK_RATIO m3 natural gas.
            flow_id, kind, unit = "thermal_energy", "energy", "MJ"
        else:
            flow_id, kind, unit = _pick_stage_flow(st_spec)

        amt = 1.0 * fu_amt
        target_unit = unit
        data_src = f"{source_prefix} generic input"
        dtype = "estimated"
        if mh is not None:
            dyn_key = f"DYN_{str(mh['qid']).upper()}"
            user_answered = mh["qid"] in user_answered_qids
            scale_to_fu = 1.0 if user_answered else mh_fu_factor
            per_fu_val = float(outcome.params.get(dyn_key, mh.get("amount", 1.0))) * scale_to_fu
            if flow_id == "electricity_grid" and unit.lower() == "kwh":
                target_unit = "MWh"
                amt = max(1e-6, (per_fu_val * fu_amt) / 1000.0)
            else:
                target_unit = unit
                amt = max(1e-6, per_fu_val * fu_amt)
            data_src = f"multihop DB exchange ({mh.get('name', flow_id)})"
            dtype = "measured" if user_answered else "calculated"
            if kind == "material":
                material_sources.append((src, flow_id, kind, target_unit, amt))
        elif comp is not None:
            amt = max(1e-6, float(comp.amount_per_unit) * fu_amt * recipe_unit_factor)
            target_unit = comp.unit
            if comp.flow_id == "electricity_grid" and target_unit.lower() == "kwh":
                target_unit = "MWh"
                amt = amt / 1000.0
            data_src = f"BOM: {recipe.title} ({comp.name})" if recipe else f"{source_prefix} BOM input"
            if flow_id in bg_lci:
                data_src = f"starter background_lci ({flow_id}, {comp.name})"
            material_sources.append((src, flow_id, kind, target_unit, amt))
        elif flow_id == "electricity_grid":
            target_unit = "MWh"
            unit_scale = 1.0 if elec_user_override else recipe_unit_factor
            amt = max(1e-6, (elec_kwh * fu_amt * unit_scale) / 1000.0)
            data_src = f"starter grid physics ({elec_kwh * unit_scale:g} kWh/FU -> MWh)"
            dtype = "measured" if elec_user_override else "calculated"
        elif flow_id == "thermal_energy":
            target_unit = "MJ"
            amt = max(1e-3, thermal_mj * fu_amt * recipe_unit_factor)
            data_src = f"starter thermal heat ({thermal_mj * recipe_unit_factor:g} MJ/FU)"
            dtype = "calculated"
        elif flow_id == "process_water" or flow_id == "water":
            target_unit = "L"
            amt = max(0.1, 2.0 * fu_amt)
            data_src = f"{source_prefix} process water estimate"
        elif kind == "material":
            if archetype.id == "energy_and_electricity":
                if any(k in src.id for k in ("pv_", "solar")):
                    # ~40 g CO2e/kWh amortized PV module + BOS equipment
                    pv_infra = agent_default_value(
                        "structure_default", "AMORTIZED_PV_EQUIPMENT_KG_PER_KWH", 0.022
                    )
                    amt = max(1e-5, pv_infra * energy_kwh_per_fu * fu_amt)
                    data_src = f"amortized solar PV equipment ({pv_infra * energy_kwh_per_fu:g} kg/FU)"
                elif any(k in src.id for k in ("wind_", "hydro_", "nuclear_")):
                    # ~14 g CO2e/kWh amortized wind/hydro/nuclear infrastructure
                    lc_infra = agent_default_value(
                        "structure_default", "AMORTIZED_LOWCARBON_INFRA_KG_PER_KWH", 0.008
                    )
                    amt = max(1e-5, lc_infra * energy_kwh_per_fu * fu_amt)
                    data_src = f"amortized low-carbon infrastructure ({lc_infra * energy_kwh_per_fu:g} kg/FU)"
                else:
                    plant_amort = agent_default_value(
                        "structure_default", "PLANT_AMORTIZATION_KG_PER_KWH", 0.025
                    )
                    amt = max(1e-5, plant_amort * energy_kwh_per_fu * fu_amt)
                    data_src = f"fuel supply / plant amortization ({plant_amort * energy_kwh_per_fu:g} kg/FU)"
            elif src.id == "amortized_hardware" and archetype.id == "digital_and_service":
                amt = max(
                    1e-4,
                    agent_default_value("structure_default", "DIGITAL_HARDWARE_KG_PER_FU", 0.02) * fu_amt,
                )
                data_src = f"{source_prefix} amortized hardware allocation"
            elif flow_id == "packaging_input":
                pkg_share = agent_default_value(
                    "structure_default", "PACKAGING_SHARE_OF_FEEDSTOCK", 0.05
                )
                amt = max(0.005, pkg_share * feedstock_mass * fu_amt)
            else:
                amt = max(1e-4, feedstock_mass * fu_amt)
            if flow_id in bg_lci and not data_src.startswith(("amortized", "fuel supply")):
                data_src = f"starter background_lci ({flow_id})"
            material_sources.append((src, flow_id, kind, target_unit, amt))

        if flow_id in {"electricity_grid", "thermal_energy", "process_water", "water"} or kind != "material":
            target_proc = main_proc
            if flow_id == "thermal_energy":
                heat_proc = next(
                    (
                        p
                        for p in core_procs
                        if any(k in f"{p.id} {p.name}".lower() for k in ("kiln", "furnace", "oven", "boiler", "smelt", "roast", "calcination"))
                    ),
                    None,
                )
                if heat_proc is not None:
                    target_proc = heat_proc
            edges.append(
                Edge(
                    id=f"e_src_{src.id}",
                    **{"from": src.id, "to": target_proc.id},
                    flow=flow_id,
                    kind=kind,  # type: ignore[arg-type]
                    amount=round(amt, 6),
                    unit=target_unit,
                    source=data_src,
                    data_type=dtype,  # type: ignore[arg-type]
                )
            )
        elif not transports:
            edges.append(
                Edge(
                    id=f"e_src_{src.id}",
                    **{"from": src.id, "to": main_proc.id},
                    flow=flow_id,
                    kind=kind,  # type: ignore[arg-type]
                    amount=round(amt, 6),
                    unit=target_unit,
                    source=data_src,
                    data_type=dtype,  # type: ignore[arg-type]
                )
            )

    # Route material sources through transport stage(s) when present
    if transports:
        tr = transports[0]
        if material_sources:
            src, flow_id, kind, target_unit, amt = material_sources[0]
            edges.append(
                Edge(
                    id=f"e_mat_tr_{src.id}",
                    **{"from": src.id, "to": tr.id},
                    flow=flow_id,
                    kind="material",
                    amount=round(amt, 6),
                    unit=target_unit,
                    source=f"{source_prefix} inbound feedstock",
                    data_type="estimated",
                )
            )
            edges.append(
                Edge(
                    id=f"e_tr_main_{tr.id}",
                    **{"from": tr.id, "to": main_proc.id},
                    flow=flow_id,
                    kind="material",
                    amount=round(amt, 6),
                    unit=target_unit,
                    source=f"{source_prefix} delivered material",
                    data_type="estimated",
                )
            )
            for extra_src, efid, ekind, eu, eamt in material_sources[1:]:
                edges.append(
                    Edge(
                        id=f"e_src_{extra_src.id}",
                        **{"from": extra_src.id, "to": main_proc.id},
                        flow=efid,
                        kind=ekind,  # type: ignore[arg-type]
                        amount=round(eamt, 6),
                        unit=eu,
                        source=f"{source_prefix} supplementary material",
                        data_type="estimated",
                    )
                )
        for tr_node in transports:
            # Model freight transport service CO2 via diesel combustion / EF (tkm)
            mh_tr = mh_map.get(tr_node.id)
            if mh_tr is not None:
                dyn_key = f"DYN_{str(mh_tr['qid']).upper()}"
                tr_scale = 1.0 if mh_tr["qid"] in user_answered_qids else mh_fu_factor
                tkm = max(0.0005, float(outcome.params.get(dyn_key, mh_tr.get("amount", 0.05))) * tr_scale * fu_amt)
                tonnes_moved = max(0.0002, tkm / max(1.0, dist_km))
            else:
                if comp_map and material_sources:
                    kg_mass = sum(a for _s, _f, _k, u, a in material_sources if u.lower() == "kg")
                    tonnes_moved = max(0.0002, (kg_mass if kg_mass > 0 else feedstock_mass * fu_amt) / 1000.0)
                elif fu_unit == "t":
                    tonnes_moved = max(0.001, feedstock_mass * fu_amt)
                elif fu_unit in {"tkm", "km"}:
                    tonnes_moved = 1.0
                else:
                    tonnes_moved = max(0.0002, (feedstock_mass * fu_amt) / 1000.0)
                tkm = max(0.001, tonnes_moved * dist_km)
            co2_tr = tkm * freight_ef
            edges.append(
                Edge(
                    id=f"e_tr_co2_{tr_node.id}",
                    **{"from": tr_node.id, "to": env_node.id},
                    flow="co2_fossil",
                    kind="emission",
                    amount=round(co2_tr, 6),
                    unit="kg",
                    source=f"starter:freight_transport ({dist_km:g} km x {tonnes_moved:g} t x {freight_ef:g} kg CO2/tkm)",
                    data_type="calculated",
                )
            )
            if not any(e.target_node == tr_node.id for e in edges) and not any(e.source_node == tr_node.id and e.kind != "emission" for e in edges):
                edges.append(
                    Edge(
                        id=f"e_tr_service_{tr_node.id}",
                        **{"from": tr_node.id, "to": main_proc.id},
                        flow="freight_transport",
                        kind="material",
                        amount=round(tkm, 6),
                        unit="tkm",
                        source=f"{source_prefix} distribution haulage",
                        data_type="calculated",
                    )
                )

    # Chain transport segments (loading -> line-haul -> unloading) so every segment has a
    # physical upstream input. Otherwise the validator flags 'missing_inputs' and the
    # auto-repair inserts 1 kg raw-material placeholders that dominate freight footprints.
    for idx in range(len(transports) - 1):
        upstream, downstream = transports[idx], transports[idx + 1]
        if any(e.source_node == upstream.id and e.target_node == downstream.id for e in edges):
            continue
        edges.append(
            Edge(
                id=f"e_tr_chain_{idx}",
                **{"from": upstream.id, "to": downstream.id},
                flow="freight_transport",
                kind="material",
                amount=round(max(0.001, fu_amt), 6),
                unit="tkm",
                source=f"{source_prefix} transport segment hand-off",
                data_type="calculated",
            )
        )

    # Wire last process -> final product (matching FunctionalUnit amount & unit)
    last_proc = core_procs[-1]
    edges.append(
        Edge(
            id="e_product_out",
            **{"from": last_proc.id, "to": prod_node.id},
            flow="finished_product",
            kind="material",
            amount=fu_amt,
            unit=fu_unit,
            source=f"{source_prefix} functional unit delivery",
            data_type="calculated",
        )
    )

    # Wire waste stages inside active scope from last_proc with balanced scrap fraction
    waste_nodes = [n for n in nodes if n.type == "waste" and _in_scope(n)]
    for wn in waste_nodes:
        wst_spec = stage_by_id.get(wn.id) or PipelineStage(id=wn.id, name=wn.name, node_type="waste")
        wfid, _wkind, wunit = _pick_stage_flow(wst_spec, "solid_waste")
        scrap_amt = max(0.05, round(max(0.0, feedstock_mass - 1.0) * fu_amt, 4)) if wunit == "kg" else 0.1
        edges.append(
            Edge(
                id=f"e_waste_{wn.id}",
                **{"from": last_proc.id, "to": wn.id},
                flow=wfid,
                kind="material",
                amount=scrap_amt,
                unit=wunit,
                source=f"{source_prefix} process residue / waste balance",
                data_type="estimated",
            )
        )

    # Model recycled content avoided credit if user supplied recycled_share_pct > 0
    if recycled_share > 0.0 and material_sources:
        credit_amt = round(recycled_share * feedstock_mass * fu_amt, 6)
        src_mat = material_sources[0][0]
        edges.append(
            Edge(
                id="e_recycled_share_credit",
                **{"from": src_mat.id, "to": main_proc.id},
                flow="recycled_material",
                kind="material",
                amount=credit_amt,
                unit="kg",
                avoided=True,
                source=f"recycled content substitution ({recycled_share * 100:.0f}% recycled share)",
                data_type="calculated",
            )
        )

    # Model waste-treatment / energy recovery avoided credit when ENERGY_RECOVERY > 0
    if energy_recovery > 0.0 and archetype.id == "waste_and_combustion":
        credit_id = "wte_energy_recovery_credit"
        nodes.insert(
            0,
            Node(
                id=credit_id,
                type="source",
                name="Displaced Grid Electricity (WtE Recovery)",
                stage="grave" if active_scope_id in {"cradle_to_grave", "circular_recycling"} else "gate",
                ghg_scope="scope_2",
                source=f"{source_prefix} avoided energy recovery",
            ),
        )
        mwh_offset = round(max(0.0001, (energy_recovery * 3.0 * fu_amt) / 1000.0), 6)
        edges.append(
            Edge(
                id="e_wte_recovery_credit",
                **{"from": credit_id, "to": main_proc.id},
                flow="electricity_grid",
                kind="energy",
                amount=mwh_offset,
                unit="MWh",
                avoided=True,
                source=f"waste-to-energy grid displacement ({energy_recovery * 100:.0f}% recovery)",
                data_type="calculated",
            )
        )

    # Add direct process emission stream to environment sink when none modeled yet
    if not any(e.source_node == main_proc.id and e.target_node == env_node.id for e in edges):
        if "FOSSIL_CARBON_FRACTION" in outcome.params:
            c_frac = float(outcome.params["FOSSIL_CARBON_FRACTION"])
            direct_co2 = c_frac * (44.01 / 12.011) * fu_amt
            co2_src = f"stoichiometric fossil carbon oxidation ({c_frac * 100:.1f}% C x 44.01/12.011)"
        elif "FUEL_CO2_PER_MJ" in outcome.params and thermal_mj > 0:
            direct_co2 = float(outcome.params["FUEL_CO2_PER_MJ"]) * thermal_mj * fu_amt
            co2_src = f"fuel combustion factor ({outcome.params['FUEL_CO2_PER_MJ']} kg CO2/MJ x {thermal_mj:g} MJ)"
        else:
            default_direct = (
                agent_default_value("structure_default", "DEFAULT_DIRECT_CO2_KG_MINING", 2.4)
                if archetype.id == "mining_and_metals"
                else (
                    agent_default_value("structure_default", "DEFAULT_DIRECT_CO2_KG_DIGITAL", 0.05)
                    if archetype.id == "digital_and_service"
                    else agent_default_value("structure_default", "DEFAULT_DIRECT_CO2_KG_OTHER", 0.15)
                )
            )
            co2_scale = 1.0 if co2_user_override else (
                (energy_kwh_per_fu / 1000.0) if (archetype.id == "energy_and_electricity" and recipe is None) else recipe_unit_factor
            )
            direct_co2 = float(outcome.params.get("DIRECT_CO2_KG", default_direct)) * fu_amt * co2_scale
            co2_src = outcome.param_sources.get("DIRECT_CO2_KG", (f"{source_prefix} direct site process estimate", "estimated"))[0]
        direct_flow = outcome.emission_flows.get("FUEL_CO2_PER_MJ", "co2_fossil")
        edges.append(
            Edge(
                id="e_proc_co2",
                **{"from": main_proc.id, "to": env_node.id},
                flow=direct_flow,
                kind="emission",
                amount=round(max(1e-6, direct_co2), 6),
                unit="kg",
                source=co2_src,
                data_type="calculated" if ("FOSSIL_CARBON_FRACTION" in outcome.params or "FUEL_CO2_PER_MJ" in outcome.params) else "estimated",
            )
        )

    # Link verified database upstream inventory per component (when BOM matches) or selected_db_ref in hybrid mode
    linked_from_db = False
    if session.data_mode == "hybrid" and material_sources:
        db_store = store or DatabaseStore()
        methods = []
        ef_m = None
        try:
            methods = db_store.list_lcia_methods()
            ef_m = (
                next((m for m in methods if m.name == "EF v3.1"), None)
                or next((m for m in methods if "ipcc 2021" in m.name.lower()), None)
                or (methods[0] if methods else None)
            )
        except Exception:
            ef_m = None

        if (mh_map or comp_map) and ef_m is not None:
            from ecolens.agent.dbmatch import rank_db_candidates

            for mat_src, _fid, _k, mat_unit, mat_amt in material_sources:
                mh_item = mh_map.get(mat_src.id)
                comp = comp_map.get(mat_src.id)
                cref = None
                db_amt: Optional[float] = float(mat_amt)
                if mh_item and isinstance(mh_item.get("db_ref"), dict):
                    from ecolens.agent.schemas import DbCandidate

                    cref = DbCandidate.model_validate(mh_item["db_ref"])
                    db_amt = _db_amount(mat_amt, mat_unit, cref.unit)
                elif comp is not None and comp.db_query:
                    try:
                        cands = rank_db_candidates(
                            [comp.db_query],
                            data_mode="hybrid",
                            prefer_unit=mat_unit,
                            store=db_store,
                            limit=6,
                        )
                        for cand in cands:
                            if cand.score < 0.60:
                                continue
                            if not _name_overlap(comp.db_query, cand.name) and cand.score < 0.90:
                                continue
                            converted = _db_amount(mat_amt, mat_unit, cand.unit)
                            if converted is None:
                                continue
                            cref = cand
                            db_amt = converted
                            break
                    except Exception:
                        cref = None
                if cref is None or db_amt is None:
                    continue
                try:
                    db_sol = tools.solve_db_reference(
                        cref.db_id,
                        cref.process_id,
                        lcia_method_id=ef_m.id,
                        amount=max(1e-9, db_amt),
                        data_mode="hybrid",
                        store=db_store,
                    )
                    cc = next(
                        (c for c in db_sol.category_scores if "climate" in c.category_name.lower() or "gwp" in c.category_name.lower()),
                        db_sol.category_scores[0] if db_sol.category_scores else None,
                    )
                    if cc is not None and float(cc.total_impact) > 0.0:
                        edges.append(
                            Edge(
                                id=f"e_db_upstream_{mat_src.id}",
                                **{"from": mat_src.id, "to": env_node.id},
                                flow="co2_fossil",
                                kind="emission",
                                amount=round(float(cc.total_impact), 6),
                                unit="kg",
                                source=f"db:{cref.db_id}/{cref.process_id} ({cref.name}, {ef_m.name})",
                                data_type="calculated",
                            )
                        )
                        mat_src.source = f"db:{cref.db_id}/{cref.process_id} ({cref.name})"
                        linked_from_db = True
                except Exception:
                    continue

    if session.data_mode == "hybrid" and not linked_from_db and outcome.selected_db_ref is not None and material_sources:
        ref = outcome.selected_db_ref
        db_store = store or DatabaseStore()
        target_src = material_sources[0][0]
        db_amt = _db_amount(material_sources[0][4], material_sources[0][3], ref.unit)
        try:
            sub = tools.db_provider_subdiagram(ref.db_id, ref.process_id, data_mode=session.data_mode, store=db_store)
            sub_unit = str((sub.get("provider_meta") or {}).get("unit") or "").lower()
            mat_unit = material_sources[0][3].lower()
            if db_amt is not None and sub.get("nodes") and (sub_unit == mat_unit or (sub_unit == "kg" and mat_unit == "kg")):
                candidate_node = target_src.model_copy(
                    update={"sub_diagram": sub, "source": f"db:{ref.db_id}/{ref.process_id} ({ref.name})"}
                )
                probe_diag = ProjectDiagram(
                    project=build_project_metadata(session, outcome, prod_node.id, plan.title),
                    nodes=[candidate_node if n.id == target_src.id else n for n in nodes],
                    edges=edges,
                    parameters=_parameter_defs(archetype, None, outcome),
                )
                probe_res = tools.calculate_project(probe_diag)
                if probe_res.result.solution.total_impact > 0:
                    nodes = [candidate_node if n.id == target_src.id else n for n in nodes]
                    linked_from_db = True
        except Exception:
            linked_from_db = False

        if not linked_from_db and db_amt is not None:
            try:
                methods = db_store.list_lcia_methods()
                ef_m = (
                    next((m for m in methods if m.name == "EF v3.1"), None)
                    or next((m for m in methods if "ipcc 2021" in m.name.lower()), None)
                    or (methods[0] if methods else None)
                )
                if ef_m is not None:
                    db_sol = tools.solve_db_reference(
                        ref.db_id,
                        ref.process_id,
                        lcia_method_id=ef_m.id,
                        amount=max(1e-9, db_amt),
                        data_mode=session.data_mode,
                        store=db_store,
                    )
                    cc = next(
                        (c for c in db_sol.category_scores if "climate" in c.category_name.lower() or "gwp" in c.category_name.lower()),
                        db_sol.category_scores[0] if db_sol.category_scores else None,
                    )
                    if cc is not None and float(cc.total_impact) > 0.0:
                        edges.append(
                            Edge(
                                id=f"e_db_upstream_{target_src.id}",
                                **{"from": target_src.id, "to": env_node.id},
                                flow="co2_fossil",
                                kind="emission",
                                amount=round(float(cc.total_impact), 6),
                                unit="kg",
                                source=f"db:{ref.db_id}/{ref.process_id} ({ref.name}, {ef_m.name})",
                                data_type="calculated",
                            )
                        )
                        target_src.source = f"db:{ref.db_id}/{ref.process_id} ({ref.name})"
                        linked_from_db = True
            except Exception:
                pass

    meta = build_project_metadata(session, outcome, prod_node.id, plan.title)
    if linked_from_db:
        meta = meta.model_copy(update={"data_status": "derived"})
    params = _parameter_defs(archetype, None, outcome)
    diagram = ProjectDiagram(project=meta, nodes=nodes, edges=edges, parameters=params)
    return assign_layout_coordinates(diagram)


def plan_to_diagram(
    session: AgentSession,
    plan: PipelinePlan,
    archetype: ArchetypeSpec,
    playbook: Optional[PlaybookSpec],
    outcome: ResolutionOutcome,
    *,
    store: Optional[DatabaseStore] = None,
) -> ProjectDiagram:
    """Generate an editable ProjectDiagram from a PipelinePlan or specialized playbook."""
    if playbook is not None and playbook.structure.nodes:
        diagram = assemble_playbook_diagram(session, archetype, playbook, outcome)
        # Reconcile only stages explicitly added by the user beyond the playbook's own defaults;
        # playbook default_stages describe the pipeline abstractly and use different IDs from
        # playbook.structure.nodes (re-adding them creates duplicate orphan nodes and breaks the graph).
        default_stage_ids = {s.id for s in playbook.default_stages}
        existing_ids = {n.id for n in diagram.nodes}
        for st in plan.stages:
            if (
                st.id not in existing_ids
                and st.id not in default_stage_ids
                and st.node_type not in {"product", "environment"}
            ):
                diagram, _ = apply_structure_edit(
                    diagram,
                    StructureEditRequest(operation="add_stage", stage=st),
                    data_mode=session.data_mode,
                )
        return assign_layout_coordinates(diagram)

    return _synthesize_from_plan(session, plan, archetype, outcome, store=store)


def _infer_edit_from_instruction(instruction: str) -> StructureEditRequest:
    low = (instruction or "").strip().lower()
    if any(k in low for k in ("no database", "don't use database", "strip db", "remove database", "my numbers")):
        return StructureEditRequest(instruction=instruction, operation="strip_db_links")
    if any(k in low for k in ("recycling credit", "avoided credit", "avoided burden")):
        return StructureEditRequest(instruction=instruction, operation="add_credit")
    if any(k in low for k in ("cradle to gate", "cradle-to-gate", "factory gate")):
        return StructureEditRequest(instruction=instruction, operation="set_scope", scope="cradle_to_gate")
    if "cradle to grave" in low or "cradle-to-grave" in low:
        return StructureEditRequest(instruction=instruction, operation="set_scope", scope="cradle_to_grave")
    if "gate to gate" in low or "gate-to-gate" in low:
        return StructureEditRequest(instruction=instruction, operation="set_scope", scope="gate_to_gate")
    if "circular" in low or "recycling" in low:
        return StructureEditRequest(instruction=instruction, operation="set_scope", scope="circular_recycling")
    if low.startswith(("add ", "include ", "insert ")):
        label = re.sub(r"^(add|include|insert)\s+(a\s+|an\s+|the\s+)?", "", instruction.strip(), flags=re.I).strip(" .")
        nid = _slug(label)
        ntype = "transport" if "transport" in low else ("waste" if any(w in low for w in ("waste", "landfill", "incinerat", "compost")) else "process")
        return StructureEditRequest(
            instruction=instruction,
            operation="add_stage",
            stage=PipelineStage(
                id=nid,
                name=label.title() or "Added Process Step",
                node_type=ntype,  # type: ignore[arg-type]
                stage="gate",
                ghg_scope="scope_1" if ntype == "process" else "scope_3",
            ),
        )
    if low.startswith(("remove ", "delete ", "drop ")):
        target = re.sub(r"^(remove|delete|drop)\s+(the\s+)?", "", instruction.strip(), flags=re.I).strip(" .")
        return StructureEditRequest(instruction=instruction, operation="remove_stage", stage_id=_slug(target))
    # Never silently mutate the diagram on an unrecognised instruction.
    return StructureEditRequest(instruction=instruction, operation=None)


def apply_structure_edit(
    diagram: ProjectDiagram,
    edit: StructureEditRequest,
    *,
    data_mode: DataMode = "hybrid",
) -> tuple[ProjectDiagram, list[str]]:
    """Apply conversational or UI structure edits while preserving solvability and provenance."""
    req = edit if edit.operation is not None else _infer_edit_from_instruction(edit.instruction)
    nodes = [n.model_copy(deep=True) for n in diagram.nodes]
    edges = [e.model_copy(deep=True) for e in diagram.edges]
    project = diagram.project.model_copy(deep=True)
    changes: list[str] = []

    main_proc = next((n for n in nodes if n.type == "process"), None) or next((n for n in nodes if n.type == "source"), None)
    prod_node = next((n for n in nodes if n.type == "product"), None)

    if req.operation == "strip_db_links":
        stripped = 0
        for n in nodes:
            if n.sub_diagram is not None:
                n.sub_diagram = None
                stripped += 1
            if n.source and n.source.startswith("db "):
                n.source = "foreground model (database link stripped)"
        for e in edges:
            if e.source and e.source.startswith("db "):
                e.source = "foreground entry (no database link)"
                e.data_type = "estimated"
        project.data_status = "structural"
        changes.append(f"Removed {stripped} database sub-diagram links and switched to standalone foreground flows.")

    elif req.operation == "set_scope" and req.scope:
        project.scope = req.scope
        changes.append(f"Changed system boundary scope to '{req.scope}'.")

    elif req.operation == "add_credit":
        credit_id = "avoided_recycling_credit"
        if not any(n.id == credit_id for n in nodes):
            nodes.insert(
                0,
                Node(
                    id=credit_id,
                    type="source",
                    name="Avoided Virgin Material / Grid Credit",
                    stage="grave" if project.scope in {"cradle_to_grave", "circular_recycling"} else "gate",
                    ghg_scope="scope_3",
                    source="agent avoided-burden credit",
                ),
            )
        if main_proc is not None and not any(e.source_node == credit_id for e in edges):
            fu_amt = float(project.functional_unit.amount)
            credit_factors = load_background_lci().get("recycled_material") or []
            credit_factor = (
                float(credit_factors[0].factor)
                if credit_factors
                else agent_default_value("structure_default", "DEFAULT_AVOIDED_CREDIT_FACTOR", 0.45)
            )
            credit_src = credit_factors[0].source if credit_factors else "starter recycled feedstock proxy"
            edges.append(
                Edge(
                    id=f"e_credit_{len(edges)}",
                    **{"from": credit_id, "to": main_proc.id},
                    flow="recycled_material",
                    kind="material",
                    amount=round(
                        agent_default_value("structure_default", "AVOIDED_CREDIT_SHARE", 0.25) * fu_amt, 6
                    ),
                    unit="kg",
                    avoided=True,
                    source=f"agent recycling substitution credit (-{credit_factor:g} kg CO2e/kg; {credit_src})",
                    data_type="estimated",
                )
            )
        changes.append("Added avoided substitution credit node (-25% FU recycled recovery placeholder).")

    elif req.operation == "add_stage" and req.stage is not None:
        st = req.stage
        existing = {n.id for n in nodes}
        nid = st.id if st.id not in existing else f"{_slug(st.id)}_{len(nodes) + 1}"
        node_stage = st.stage
        if project.scope == "gate_to_gate" and node_stage not in {"gate"}:
            node_stage = "gate"
        new_node = Node(
            id=nid,
            type=st.node_type,
            name=st.name,
            stage=node_stage,
            ghg_scope=st.ghg_scope,
            notes=st.notes or None,
            source=f"agent user-added stage ({data_mode})",
        )
        nodes.insert(max(0, len(nodes) - 2), new_node)
        flow_id, kind, unit = _pick_stage_flow(st)
        fu_amt = float(project.functional_unit.amount)

        if st.node_type in {"source", "transport"} and main_proc is not None:
            edges.append(
                Edge(
                    id=f"e_add_{nid}",
                    **{"from": nid, "to": main_proc.id},
                    flow=flow_id,
                    kind=kind,  # type: ignore[arg-type]
                    amount=max(
                        0.01,
                        agent_default_value("structure_default", "DEFAULT_ADDED_STAGE_MASS", 0.1) * fu_amt,
                    ),
                    unit=unit,
                    source="agent added stage default",
                    data_type="estimated",
                )
            )
        elif st.node_type == "waste" and main_proc is not None:
            edges.append(
                Edge(
                    id=f"e_add_{nid}",
                    **{"from": main_proc.id, "to": nid},
                    flow=flow_id,
                    kind="material",
                    amount=max(0.05, 0.05 * fu_amt),
                    unit=unit,
                    source="agent added waste stage",
                    data_type="estimated",
                )
            )
        elif st.node_type == "process" and main_proc is not None and prod_node is not None:
            # Wire new process upstream of final product cleanly without breaking existing chain
            rebound = False
            for edge in edges:
                if edge.target_node == prod_node.id:
                    edge.source_node = nid
                    rebound = True
                    break
            edges.append(
                Edge(
                    id=f"e_chain_{nid}",
                    **{"from": main_proc.id, "to": nid},
                    flow="intermediate_material",
                    kind="material",
                    amount=fu_amt,
                    unit=project.functional_unit.unit,
                    source="agent inserted process chain",
                    data_type="estimated",
                )
            )
            if not rebound:
                edges.append(
                    Edge(
                        id=f"e_out_{nid}",
                        **{"from": nid, "to": prod_node.id},
                        flow="finished_product",
                        kind="material",
                        amount=fu_amt,
                        unit=project.functional_unit.unit,
                        source="agent added process output",
                        data_type="estimated",
                    )
                )
        changes.append(f"Added stage '{st.name}' ({st.node_type}).")

    elif req.operation == "remove_stage" and req.stage_id:
        needle = req.stage_id.lower()
        target_node = next(
            (n for n in nodes if n.id.lower() == needle or needle in n.id.lower() or needle in n.name.lower()),
            None,
        )
        if target_node is not None and target_node.type not in {"product", "environment"}:
            incoming = [e for e in edges if e.target_node == target_node.id]
            outgoing = [e for e in edges if e.source_node == target_node.id]
            nodes = [n for n in nodes if n.id != target_node.id]
            edges = [e for e in edges if e.source_node != target_node.id and e.target_node != target_node.id]
            # Splice single-input/single-output chain when removing an intermediate step
            if target_node.type == "process" and incoming and outgoing:
                for inc in incoming:
                    if inc.kind == "material":
                        edges.append(
                            inc.model_copy(update={"id": f"{inc.id}_splice", "target_node": outgoing[0].target_node})
                        )
            changes.append(f"Removed stage '{target_node.name}'.")

    elif req.operation == "rename_stage" and req.stage_id and req.new_name:
        for n in nodes:
            if n.id == req.stage_id:
                n.name = req.new_name.strip()
                changes.append(f"Renamed '{req.stage_id}' to '{n.name}'.")

    updated = ProjectDiagram(project=project, nodes=nodes, edges=edges, parameters=diagram.parameters)
    return assign_layout_coordinates(updated), changes


def reingest_user_diagram(session: AgentSession, diagram: ProjectDiagram) -> ProjectDiagram:
    """Normalize a user-edited ProjectDiagram from the canvas without discarding user edits."""
    cleaned_edges: list[Edge] = []
    for e in diagram.edges:
        upd: dict[str, object] = {}
        if not e.source:
            upd["source"] = "user canvas edit"
        if not e.data_type:
            upd["data_type"] = "estimated"
        cleaned_edges.append(e.model_copy(update=upd) if upd else e)

    proj_upd: dict[str, object] = {}
    if session.data_mode == "no_database":
        cleaned_nodes = [
            n.model_copy(update={"sub_diagram": None}) if n.sub_diagram is not None else n
            for n in diagram.nodes
        ]
    else:
        cleaned_nodes = list(diagram.nodes)

    updated = diagram.model_copy(update={"nodes": cleaned_nodes, "edges": cleaned_edges})
    if proj_upd:
        updated = updated.model_copy(update={"project": updated.project.model_copy(update=proj_upd)})
    return assign_layout_coordinates(updated)
