from __future__ import annotations

import re
from typing import Optional

from ecolens.agent.bom import match_bom_recipe
from ecolens.agent.intent import IntentResult
from ecolens.agent.schemas import ArchetypeSpec, PipelinePlan, PipelineStage, PlanEdit, PlaybookSpec


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_") or "stage"


_OPERATION_SPECS: dict[str, dict[str, object]] = {
    "cold storage": {
        "id": "cold_storage",
        "name": "Cold Storage & Chilling",
        "node_type": "process",
        "stage": "use",
        "ghg_scope": "scope_2",
        "default_flows": ["electricity_grid", "refrigerant_r134a"],
        "notes": "Temperature-controlled chilling/cold-chain electricity and refrigerant leakage",
    },
    "refrigeration": {
        "id": "cold_storage",
        "name": "Cold Storage & Refrigeration",
        "node_type": "process",
        "stage": "use",
        "ghg_scope": "scope_2",
        "default_flows": ["electricity_grid", "refrigerant_r134a"],
        "notes": "Refrigerated storage electricity and fugitive cooling demand",
    },
    "recycling": {
        "id": "eol_recovery",
        "name": "Recycling & Material Recovery",
        "node_type": "waste",
        "stage": "grave",
        "ghg_scope": "scope_3",
        "default_flows": ["recycled_material"],
        "notes": "Material recovery via recycling",
    },
    "composting": {
        "id": "eol_recovery",
        "name": "Composting & Organic Recovery",
        "node_type": "waste",
        "stage": "grave",
        "ghg_scope": "scope_3",
        "default_flows": ["recycled_material"],
        "notes": "Organic recovery via composting",
    },
    "packaging": {
        "id": "packaging_stage",
        "name": "Primary & Secondary Packaging",
        "node_type": "source",
        "stage": "cradle",
        "ghg_scope": "scope_3",
        "default_flows": ["packaging_input"],
        "notes": "Protective packaging film, board, or containers",
    },
    "fermentation": {
        "id": "fermentation_step",
        "name": "Fermentation & Bioprocessing",
        "node_type": "process",
        "stage": "gate",
        "ghg_scope": "scope_1",
        "default_flows": ["electricity_grid"],
        "notes": "Bioreactor mixing, temperature control, and off-gas venting",
    },
    "distillation": {
        "id": "distillation_step",
        "name": "Distillation & Separation",
        "node_type": "process",
        "stage": "gate",
        "ghg_scope": "scope_1",
        "default_flows": ["thermal_energy"],
        "notes": "Thermal separation and condenser cooling demand",
    },
    "smelting": {
        "id": "smelting_step",
        "name": "Smelting & Reduction",
        "node_type": "process",
        "stage": "gate",
        "ghg_scope": "scope_1",
        "default_flows": ["thermal_energy"],
        "notes": "High-temperature reduction furnace fuel and process CO2",
    },
    "extrusion": {
        "id": "extrusion_step",
        "name": "Polymer Extrusion & Forming",
        "node_type": "process",
        "stage": "gate",
        "ghg_scope": "scope_2",
        "default_flows": ["electricity_grid"],
        "notes": "Screw melting, die extrusion, and cooling water",
    },
    "injection molding": {
        "id": "molding_step",
        "name": "Injection Molding",
        "node_type": "process",
        "stage": "gate",
        "ghg_scope": "scope_2",
        "default_flows": ["electricity_grid"],
        "notes": "Clamping, melting, and cycle-time molding power",
    },
    "molding": {
        "id": "molding_step",
        "name": "Molding & Shaping",
        "node_type": "process",
        "stage": "gate",
        "ghg_scope": "scope_2",
        "default_flows": ["electricity_grid"],
        "notes": "Press forming and mold heating/cooling",
    },
    "dyeing": {
        "id": "dyeing_finishing",
        "name": "Dyeing & Wet Finishing",
        "node_type": "process",
        "stage": "gate",
        "ghg_scope": "scope_1",
        "default_flows": ["thermal_energy"],
        "notes": "Hot dye bath steam, water, and finishing chemicals",
    },
    "spinning": {
        "id": "fiber_spinning",
        "name": "Fiber Spinning & Yarn Prep",
        "node_type": "process",
        "stage": "gate",
        "ghg_scope": "scope_2",
        "default_flows": ["electricity_grid"],
        "notes": "Carding, drawing, and ring/rotor spinning power",
    },
    "weaving": {
        "id": "fabric_weaving",
        "name": "Weaving & Knitting",
        "node_type": "process",
        "stage": "gate",
        "ghg_scope": "scope_2",
        "default_flows": ["electricity_grid"],
        "notes": "Loom electricity and sizing preparation",
    },
    "baking": {
        "id": "baking_oven_step",
        "name": "Baking & Thermal Curing",
        "node_type": "process",
        "stage": "gate",
        "ghg_scope": "scope_1",
        "default_flows": ["thermal_energy"],
        "notes": "Oven natural gas / electric heating and process steam",
    },
    "drying": {
        "id": "drying_step",
        "name": "Thermal Drying & Dehydration",
        "node_type": "process",
        "stage": "gate",
        "ghg_scope": "scope_1",
        "default_flows": ["thermal_energy"],
        "notes": "Evaporative moisture removal energy",
    },
    "grinding": {
        "id": "grinding_milling",
        "name": "Grinding & Comminution",
        "node_type": "process",
        "stage": "gate",
        "ghg_scope": "scope_2",
        "default_flows": ["electricity_grid"],
        "notes": "Crushing and ball/roller mill electricity",
    },
    "electrolysis": {
        "id": "electrolysis_step",
        "name": "Electrolysis Cell Stack",
        "node_type": "process",
        "stage": "gate",
        "ghg_scope": "scope_2",
        "default_flows": ["electricity_grid"],
        "notes": "Electrochemical cell electricity demand",
    },
    "pyrolysis": {
        "id": "pyrolysis_step",
        "name": "Pyrolysis & Thermal Cracking",
        "node_type": "process",
        "stage": "gate",
        "ghg_scope": "scope_1",
        "default_flows": ["thermal_energy"],
        "notes": "Oxygen-free thermal conversion and char/syngas handling",
    },
    "roasting": {
        "id": "roasting_step",
        "name": "Thermal Roasting & Conditioning",
        "node_type": "process",
        "stage": "gate",
        "ghg_scope": "scope_1",
        "default_flows": ["thermal_energy"],
        "notes": "Controlled drum/fluid-bed thermal roasting fuel and exhaust heat",
    },
    "welding": {
        "id": "welding_step",
        "name": "Welding, Joining & Sub-Assembly",
        "node_type": "process",
        "stage": "gate",
        "ghg_scope": "scope_2",
        "default_flows": ["electricity_grid"],
        "notes": "Arc/spot welding electricity, shielding gas, and consumable wire",
    },
    "casting": {
        "id": "casting_step",
        "name": "Melting & Mold Casting",
        "node_type": "process",
        "stage": "gate",
        "ghg_scope": "scope_1",
        "default_flows": ["thermal_energy"],
        "notes": "Furnace charge melting, holding, and mold pouring thermal demand",
    },
    "machining": {
        "id": "machining_step",
        "name": "CNC Machining & Material Removal",
        "node_type": "process",
        "stage": "gate",
        "ghg_scope": "scope_2",
        "default_flows": ["electricity_grid"],
        "notes": "Spindle cutting power, coolant circulation, and metal/chip scrap",
    },
    "forging": {
        "id": "forging_step",
        "name": "Hot/Cold Forging & Pressing",
        "node_type": "process",
        "stage": "gate",
        "ghg_scope": "scope_1",
        "default_flows": ["thermal_energy"],
        "notes": "Billet reheating thermal fuel and hydraulic press electricity",
    },
    "coating": {
        "id": "coating_step",
        "name": "Surface Coating & Curing",
        "node_type": "process",
        "stage": "gate",
        "ghg_scope": "scope_1",
        "default_flows": ["thermal_energy"],
        "notes": "Spray/dip surface coating, curing oven heat, and VOC capture",
    },
    "annealing": {
        "id": "annealing_step",
        "name": "Thermal Annealing & Heat Treatment",
        "node_type": "process",
        "stage": "gate",
        "ghg_scope": "scope_1",
        "default_flows": ["thermal_energy"],
        "notes": "Controlled cooling furnace thermal energy for stress relief",
    },
    "crushing": {
        "id": "crushing_step",
        "name": "Primary Crushing & Screening",
        "node_type": "process",
        "stage": "gate",
        "ghg_scope": "scope_2",
        "default_flows": ["electricity_grid"],
        "notes": "Jaw/cone crushing and vibrating screen electricity",
    },
    "refining": {
        "id": "refining_step",
        "name": "Purification & Refining",
        "node_type": "process",
        "stage": "gate",
        "ghg_scope": "scope_1",
        "default_flows": ["thermal_energy"],
        "notes": "Chemical/thermal impurity removal and polishing stages",
    },
    "bottling": {
        "id": "bottling_step",
        "name": "Filling, Bottling & Sealing",
        "node_type": "process",
        "stage": "gate",
        "ghg_scope": "scope_2",
        "default_flows": ["electricity_grid"],
        "notes": "Automated rinsing, volumetric filling, and capping line electricity",
    },
    "pasteurization": {
        "id": "pasteurization_step",
        "name": "Pasteurization & Thermal Sanitation",
        "node_type": "process",
        "stage": "gate",
        "ghg_scope": "scope_1",
        "default_flows": ["thermal_energy"],
        "notes": "Plate heat-exchanger steam heating and CIP sanitation",
    },
    "calcination": {
        "id": "calcination_step",
        "name": "High-Temperature Calcination Kiln",
        "node_type": "process",
        "stage": "gate",
        "ghg_scope": "scope_1",
        "default_flows": ["thermal_energy"],
        "notes": "Kiln fuel combustion and stoichiometric carbonate decomposition CO2",
    },
    "sterilization": {
        "id": "sterilization_step",
        "name": "Autoclave & Steam Sterilization",
        "node_type": "process",
        "stage": "gate",
        "ghg_scope": "scope_1",
        "default_flows": ["thermal_energy"],
        "notes": "Pressurized steam cycle heat and condensate handling",
    },
}


def _operation_stage(op: str, _product_name: str) -> Optional[PipelineStage]:
    spec = _OPERATION_SPECS.get(op.lower())
    if not spec:
        return None
    return PipelineStage(**spec)  # type: ignore[arg-type]


def _energy_route_stages(intent: IntentResult) -> Optional[list[PipelineStage]]:
    """Specialise the generic energy archetype into a concrete generation route."""
    low = f"{intent.product_name} {intent.prompt}".lower()

    def st(sid: str, name: str, node_type: str, stage: str, scope: str, flows: list[str], notes: str) -> PipelineStage:
        return PipelineStage(
            id=sid,
            name=name,
            node_type=node_type,  # type: ignore[arg-type]
            stage=stage,  # type: ignore[arg-type]
            ghg_scope=scope,  # type: ignore[arg-type]
            default_flows=flows,
            notes=notes,
        )

    if any(k in low for k in ("solar", "photovoltaic", " pv")):
        return [
            st("pv_module_supply", "Solar PV Module & BOS Supply", "source", "cradle", "scope_3", ["solar_pv_module"], "Panel, inverter, mounting and cabling supply"),
            st("pv_generation", "Photovoltaic Generation & Inverter Losses", "process", "gate", "scope_2", ["electricity_grid"], "Irradiance-to-electricity conversion and inverter efficiency"),
            st("pv_grid_connection", "Grid Connection & Metering", "process", "gate", "scope_2", ["electricity_grid"], "Transformer, protection and metering losses"),
        ]
    if any(k in low for k in ("wind", "turbine")):
        return [
            st("wind_turbine_supply", "Wind Turbine, Tower & Foundation Supply", "source", "cradle", "scope_3", ["steel", "copper_wire"], "Nacelle, blades, tower, foundation and cabling"),
            st("wind_generation", "Wind Generation & Availability Losses", "process", "gate", "scope_2", ["electricity_grid"], "Rotor-to-electricity conversion and curtailment"),
            st("wind_grid_connection", "Collector System & Grid Connection", "process", "gate", "scope_2", ["electricity_grid"], "Array cabling, substation and export losses"),
        ]
    if any(k in low for k in ("hydro", "hydropower")):
        return [
            st("hydro_civil_supply", "Reservoir, Dam & Turbine Supply", "source", "cradle", "scope_3", ["concrete", "steel"], "Civil works, penstock, turbine and generator"),
            st("hydro_generation", "Hydro Turbine Generation", "process", "gate", "scope_2", ["electricity_grid"], "Potential-energy-to-electricity conversion"),
            st("hydro_grid_connection", "Transmission & Grid Connection", "process", "gate", "scope_2", ["electricity_grid"], "Substation and line losses"),
        ]
    if any(k in low for k in ("nuclear", "uranium")):
        return [
            st("nuclear_fuel_supply", "Uranium Mining, Enrichment & Fuel Fabrication", "source", "cradle", "scope_3", ["raw_material"], "Front-end nuclear fuel cycle"),
            st("nuclear_generation", "Reactor Operation & Steam Cycle", "process", "gate", "scope_2", ["electricity_grid"], "Fission heat, turbine and cooling"),
            st("nuclear_backend", "Spent Fuel Handling & Decommissioning Reserve", "waste", "grave", "scope_3", ["solid_waste"], "Back-end fuel cycle and plant decommissioning"),
        ]
    if any(k in low for k in ("coal", "lignite")):
        return [
            st("coal_fuel_supply", "Coal Mining, Washing & Transport", "source", "cradle", "scope_3", ["coal"], "Fuel extraction, beneficiation and delivery"),
            st("coal_combustion", "Coal Boiler Combustion & Flue Gas", "process", "gate", "scope_1", ["thermal_energy"], "Boiler efficiency, SOx/NOx/PM and CO2"),
            st("coal_steam_cycle", "Steam Turbine & Generator", "process", "gate", "scope_2", ["electricity_grid"], "Rankine cycle and auxiliary power"),
        ]
    if any(k in low for k in ("natural gas", "gas power", "gas turbine", "ccgt")):
        return [
            st("gas_fuel_supply", "Natural Gas Extraction & Transmission", "source", "cradle", "scope_3", ["natural_gas"], "Upstream gas and pipeline transport"),
            st("gas_combustion", "Gas Turbine / Boiler Combustion", "process", "gate", "scope_1", ["thermal_energy"], "Combustion efficiency and NOx"),
            st("gas_steam_cycle", "Steam / Combined Cycle & Generator", "process", "gate", "scope_2", ["electricity_grid"], "Heat recovery and auxiliary power"),
        ]
    if any(k in low for k in ("biomass", "biogas", "wood power")):
        return [
            st("biomass_fuel_supply", "Biomass / Biogas Feedstock Supply", "source", "cradle", "scope_3", ["raw_material"], "Residue collection, drying and transport"),
            st("biomass_combustion", "Biomass Combustion / Anaerobic Digestion", "process", "gate", "scope_1", ["thermal_energy"], "Conversion efficiency and biogenic CO2"),
            st("biomass_power_cycle", "Steam / Gas Engine & Generator", "process", "gate", "scope_2", ["electricity_grid"], "Power cycle and auxiliary load"),
        ]
    if any(k in low for k in ("electricity", "grid", "power", "kwh", "mwh")):
        return [
            st("grid_fuel_mix", "Generation Fuel & Capacity Mix", "source", "cradle", "scope_3", ["raw_material"], "Regional generation mix, fuel supply and plant capacity"),
            st("grid_generation", "Power Plant Generation & Conversion", "process", "gate", "scope_1", ["thermal_energy"], "Thermal / renewable conversion and direct emissions"),
            st("grid_td", "Transmission, Distribution & Losses", "process", "gate", "scope_2", ["electricity_grid"], "T&D losses and grid infrastructure"),
        ]
    return None


def build_pipeline_plan(
    intent: IntentResult,
    archetype: ArchetypeSpec,
    playbook: Optional[PlaybookSpec] = None,
) -> PipelinePlan:
    """Draft a multi-stage lifecycle PipelinePlan without requiring database hits."""
    base_stages = list(playbook.default_stages if (playbook and playbook.default_stages) else archetype.default_stages)
    recipe = match_bom_recipe(intent.prompt, intent.product_name) if playbook is None else None
    if playbook is None and recipe is None and archetype.id == "energy_and_electricity":
        energy_route = _energy_route_stages(intent)
        if energy_route:
            base_stages = energy_route
    emitted_stage_labels: list[str] = []
    stages: list[PipelineStage] = []
    seen_ids: set[str] = set()
    prod_title = intent.product_name.strip().title()
    recipe_route_emitted = False

    for st in base_stages:
        if recipe is not None and st.node_type == "source" and st.id in {
            "raw_feedstock",
            "crop_or_substrate_input",
            "feedstock_supply",
            "fuel_or_equipment_supply",
            "amortized_hardware",
            "blasting_reagents",
            "waste_feedstock",
        }:
            for comp in recipe.components:
                if comp.id not in seen_ids:
                    stages.append(
                        PipelineStage(
                            id=comp.id,
                            name=comp.name,
                            node_type="source",
                            stage="cradle",
                            ghg_scope=comp.ghg_scope,
                            default_flows=[comp.flow_id],
                            notes=comp.notes,
                        )
                    )
                    emitted_stage_labels.append(f"{comp.id} {comp.name}".lower())
                    seen_ids.add(comp.id)
            continue

        # Skip archetype fuel/packaging sources that duplicate a matched BOM's energy/packaging flows.
        # Keep fuel_steam_supply when the BOM specifies thermal_mj > 0 and no component provides fuel/heat.
        if recipe is not None and st.node_type == "source":
            has_thermal_comp = any(
                c.flow_id in {"thermal_energy", "natural_gas", "process_heat", "diesel"}
                for c in recipe.components
            )
            if st.id == "mining_diesel":
                continue
            if st.id == "fuel_steam_supply" and (recipe.thermal_mj <= 0 or has_thermal_comp):
                continue
            if st.id == "packaging_supply" and (
                any(c.flow_id == "packaging_input" for c in recipe.components)
                or recipe.id in {
                    "flat_glass",
                    "insulation_mineral_wool",
                    "asphalt",
                    "concrete_structure",
                    "steel_ingot",
                    "steel_structural",
                    "aluminium_ingot",
                    "copper_cathode",
                    "copper_wire",
                    "timber_sawn",
                    "hydrogen_electrolysis",
                    "freight_truck",
                    "freight_rail",
                    "freight_ship",
                    "air_freight",
                }
            ):
                continue

        # Materialise the recipe's product-specific process route (e.g. spinning -> weaving -> dyeing)
        # instead of collapsing every product into the archetype's single generic core process.
        # Keep non-logistics inbound_transport untouched so manufacturing process steps never become trucks.
        is_target_route_slot = (
            (st.node_type == "process")
            or (archetype.id == "transport_and_logistics" and st.node_type == "transport")
        )
        if recipe is not None and recipe.process_steps and is_target_route_slot:
            if not recipe_route_emitted:
                route_node_type = "transport" if archetype.id == "transport_and_logistics" else "process"
                for ps in recipe.process_steps:
                    if ps.id in seen_ids:
                        continue
                    stages.append(
                        PipelineStage(
                            id=ps.id,
                            name=ps.name,
                            node_type=route_node_type,
                            stage=ps.stage,  # type: ignore[arg-type]
                            ghg_scope=ps.ghg_scope,  # type: ignore[arg-type]
                            default_flows=ps.default_flows,
                            notes=ps.notes or f"{recipe.title} unit operation",
                        )
                    )
                    emitted_stage_labels.append(f"{ps.id} {ps.name}".lower())
                    seen_ids.add(ps.id)
                recipe_route_emitted = True
            continue

        copy = st.model_copy(deep=True)
        base_lbl = f"{st.id} {st.name}".lower()
        # Personalize stage titles & contextual notes cleanly across all 8 sectors when no specialized playbook
        if playbook is None:
            if copy.node_type == "product":
                copy.name = f"{intent.product_name} ({intent.functional_unit.amount:g} {intent.functional_unit.unit})"
            elif copy.node_type == "process" and copy.id in {
                "core_manufacturing",
                "processing_and_cooking",
                "reaction_and_separation",
                "service_delivery",
                "energy_conversion",
                "ore_extraction_and_processing",
                "treatment_plant",
            }:
                proc_label = recipe.process_name if recipe else copy.name
                copy.name = f"{prod_title}: {proc_label}"
                base_lbl = f"{st.id} {proc_label}".lower()
                if not recipe:
                    copy.notes = f"{copy.notes} tailored for {intent.product_name}".strip()
            elif copy.node_type == "transport" and copy.id == "haulage_operation":
                copy.name = f"{prod_title}: {copy.name}"
            elif copy.node_type == "source" and copy.id in {
                "raw_feedstock",
                "crop_or_substrate_input",
                "feedstock_supply",
                "fuel_or_equipment_supply",
                "waste_feedstock",
                "blasting_reagents",
                "amortized_hardware",
            }:
                copy.name = f"{prod_title} — {copy.name}"
        stages.append(copy)
        if copy.node_type not in {"product", "environment"}:
            emitted_stage_labels.append(base_lbl)
        seen_ids.add(copy.id)

    # Inject prompt-specific operational stages (e.g., cold storage, packaging, recycling) before final sinks
    insert_at = max(0, next((i for i, s in enumerate(stages) if s.node_type in {"product", "environment"}), len(stages)))
    for op in intent.operations:
        extra = _operation_stage(op, intent.product_name)
        if extra is None or extra.id in seen_ids:
            continue
        # Skip only if an emitted non-sink stage's domain label already models this operation
        if any(op in lbl for lbl in emitted_stage_labels):
            continue
        stages.insert(insert_at, extra)
        emitted_stage_labels.append(f"{extra.id} {extra.name}".lower())
        seen_ids.add(extra.id)
        insert_at += 1

    # Ensure both functional product sink and environment emission sink exist
    if not any(s.node_type == "product" for s in stages):
        stages.append(
            PipelineStage(
                id="final_product",
                name=f"{intent.product_name} ({intent.functional_unit.amount:g} {intent.functional_unit.unit})",
                node_type="product",
                stage="gate",
                default_flows=["finished_product"],
            )
        )
    if not any(s.node_type == "environment" for s in stages):
        stages.append(
            PipelineStage(
                id="env_sink",
                name="Environment",
                node_type="environment",
                stage="gate",
                default_flows=["co2_fossil"],
            )
        )

    title = playbook.title if playbook else (
        f"{intent.product_name.title()} — {recipe.title}" if recipe else f"{intent.product_name.title()} ({archetype.title})"
    )
    route = f" and the '{recipe.title}' product-family route" if recipe else ""
    if intent.data_mode == "no_database":
        rationale = (
            f"Planned directly from {archetype.title} engineering stages{route} for '{intent.product_name}' "
            "with database lookup disabled. All quantities will come from your answers, formulas, and starter physics."
        )
    else:
        rationale = (
            f"Planned {len(stages)} lifecycle stages using {playbook.title if playbook else archetype.title}{route} "
            f"for '{intent.product_name}' ({intent.scope.replace('_', ' ')})."
        )

    return PipelinePlan(
        title=title,
        product_name=intent.product_name,
        blueprint_id=intent.scope or archetype.blueprint_id,
        stages=stages,
        approved=False,
        rationale=rationale,
    )


def apply_plan_edit(plan: PipelinePlan, edit: PlanEdit) -> PipelinePlan:
    """Apply user stage additions, removals, renames, or full replacements to PipelinePlan."""
    stages = [s.model_copy(deep=True) for s in plan.stages]

    if edit.operation == "replace_stages" and edit.stages is not None:
        stages = [s.model_copy(deep=True) for s in edit.stages]
    elif edit.operation == "add_stage" and edit.stage is not None:
        new_st = edit.stage.model_copy(deep=True)
        existing_ids = {s.id for s in stages}
        if new_st.id in existing_ids:
            new_st.id = f"{_slug(new_st.id)}_{len(stages) + 1}"
        insert_at = max(0, next((i for i, s in enumerate(stages) if s.node_type in {"product", "environment"}), len(stages)))
        stages.insert(insert_at, new_st)
    elif edit.operation == "remove_stage" and edit.stage_id:
        stages = [s for s in stages if s.id != edit.stage_id]
    elif edit.operation == "rename_stage" and edit.stage_id and edit.new_name:
        for s in stages:
            if s.id == edit.stage_id:
                s.name = edit.new_name.strip()

    return plan.model_copy(update={"stages": stages})
