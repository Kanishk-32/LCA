from __future__ import annotations

from typing import Optional

from ecolens.agent.calc import evaluate_formula
from ecolens.agent.resolver import ResolutionOutcome
from ecolens.agent.schemas import AgentSession, ArchetypeSpec, PlaybookSpec
from ecolens.config import default_grid_region, default_method_id, default_scope_id
import re
from ecolens.models import (
    Edge,
    FunctionalUnit,
    Node,
    ParameterDef,
    ProjectDiagram,
    ProjectMetadata,
)


def assign_layout_coordinates(diagram: ProjectDiagram) -> ProjectDiagram:
    """Assign deterministic, non-overlapping (x, y) coordinates grouped by lifecycle role."""
    col_x = {
        "source": 80.0,
        "transport": 340.0,
        "process": 620.0,
        "waste": 920.0,
        "product": 920.0,
        "environment": 620.0,
        "boundary": 40.0,
    }
    row_counts: dict[str, int] = {}
    new_nodes: list[Node] = []
    for node in diagram.nodes:
        # Leave explicit non-origin coordinates untouched unless overlapping at origin
        bucket = node.type if node.type in col_x else "process"
        if bucket in {"waste", "product"}:
            bucket = "right_sink"
        idx = row_counts.get(bucket, 0)
        row_counts[bucket] = idx + 1

        if node.x != 0.0 or node.y != 0.0:
            new_nodes.append(node)
            continue

        x = col_x.get(node.type, 620.0)
        if node.type == "environment":
            y = 440.0
        elif node.type == "waste":
            y = 80.0 + idx * 140.0
        elif node.type == "product":
            y = 260.0 + idx * 140.0
        else:
            y = 80.0 + idx * 140.0
        new_nodes.append(node.model_copy(update={"x": x, "y": y}))

    return diagram.model_copy(update={"nodes": new_nodes})


def _parameter_defs(
    archetype: ArchetypeSpec,
    playbook: Optional[PlaybookSpec],
    outcome: ResolutionOutcome,
) -> list[ParameterDef]:
    defs_in = list(archetype.parameters) + (list(playbook.parameters) if playbook else [])
    seen: set[str] = set()
    out: list[ParameterDef] = []
    # Keep playbook definitions prioritized when parameter names overlap
    for p in reversed(defs_in):
        if p.name in seen:
            continue
        seen.add(p.name)
        val = float(outcome.params.get(p.name, p.value))
        src_text, _dtype = outcome.param_sources.get(p.name, (p.source, "generic"))
        out.append(
            ParameterDef(
                name=p.name,
                value=val,
                min_value=p.min,
                max_value=p.max,
                unit=p.unit or None,
                description=p.description or src_text,
            )
        )
    out.reverse()
    return out


def build_project_metadata(
    session: AgentSession,
    outcome: ResolutionOutcome,
    fu_node_id: str,
    title: str,
) -> ProjectMetadata:
    """Build ISO 14040/44 ProjectMetadata aligned with session boundary and mode."""
    mode_label = (
        "No Database (built strictly from user inputs, formulas & starter physics)"
        if session.data_mode == "no_database"
        else "Hybrid guided LCA model"
    )
    assumptions_text = "; ".join(
        f"{a.id}: {a.value}{(' ' + a.unit) if a.unit else ''} ({a.source})"
        for a in outcome.assumptions[:8]
    )
    return ProjectMetadata(
        name=title,
        functional_unit=FunctionalUnit(
            node=fu_node_id,
            amount=float(session.functional_unit.amount),
            unit=session.functional_unit.unit,
        ),
        method=session.boundary.method or default_method_id(),
        scope=outcome.boundary_scope or session.boundary.scope or default_scope_id(),
        description=f"{mode_label} for {session.functional_unit.product}.",
        grid_region=outcome.boundary_region or session.boundary.region or default_grid_region() or "global_average",
        data_status="structural" if session.data_mode == "no_database" else "unknown",
        intended_application=session.goal.intended_application,
        reasons_for_study=session.goal.reasons_for_study or f"Model LCA of {session.functional_unit.product}",
        intended_audience=session.goal.audience,
        comparative_assertion=session.goal.comparative,
        critical_review_type="none",
        assumptions_limitations=assumptions_text or None,
    )


def _matches_condition(
    include_if_scopes: list[str],
    include_if_params: dict[str, list[object]],
    active_scope: str,
    param_env: dict[str, float],
) -> bool:
    if include_if_scopes and active_scope not in include_if_scopes:
        return False
    for param_name, allowed_values in include_if_params.items():
        cur_val = param_env.get(param_name)
        if cur_val is None:
            return False
        if not any(abs(float(cur_val) - float(a)) < 1e-9 for a in allowed_values):
            return False
    return True


def assemble_playbook_diagram(
    session: AgentSession,
    archetype: ArchetypeSpec,
    playbook: PlaybookSpec,
    outcome: ResolutionOutcome,
) -> ProjectDiagram:
    """Materialize a PlaybookSpec template into a ParameterDef-evaluated ProjectDiagram."""
    active_scope = outcome.boundary_scope or session.boundary.scope or default_scope_id()
    param_env = dict(outcome.params)

    kept_templates = [
        n
        for n in playbook.structure.nodes
        if _matches_condition(n.include_if_scopes, n.include_if_params, active_scope, param_env)
    ]
    nodes = [
        Node(
            id=n.id,
            type=n.type,
            name=n.name,
            stage=n.stage,
            ghg_scope=n.ghg_scope,
            data_quality=n.data_quality,
            allocation_method=n.allocation_method,
            notes=n.notes or None,
            source=n.source or f"playbook:{playbook.id}@{playbook.version}",
        )
        for n in kept_templates
    ]
    active_node_ids = {n.id for n in nodes}

    edges: list[Edge] = []
    for i, e in enumerate(playbook.structure.edges):
        if e.from_node not in active_node_ids or e.to_node not in active_node_ids:
            continue
        if not _matches_condition(e.include_if_scopes, e.include_if_params, active_scope, param_env):
            continue
        amt = evaluate_formula(e.formula, param_env) if e.formula else float(e.amount)
        src = e.source or f"playbook:{playbook.id}@{playbook.version}"
        dtype = e.data_type
        for name in sorted(set(re.findall(r"[A-Za-z_]\w*", e.formula or ""))):
            ref, quality = outcome.param_sources.get(name, ("", "generic"))
            if ref.startswith(("Measured ", "User estimate ")) or "placeholder" in ref.lower():
                src += f"; {name}: {ref}"
                # A formula derived from a measurement isn't itself a meter reading.
                if quality == "estimated":
                    dtype = "estimated"
        edges.append(
            Edge(
                id=f"e_{playbook.id}_{i}",
                **{"from": e.from_node, "to": e.to_node},
                flow=e.flow,
                kind=e.kind,
                amount=max(0.0, amt),
                unit=e.unit,
                formula=e.formula,
                avoided=e.avoided,
                source=src,
                data_type=dtype,
                notes=e.notes or None,
            )
        )

    fu_node = next((n.id for n in nodes if n.type == "product"), "final_product")
    meta = build_project_metadata(session, outcome, fu_node, playbook.title)
    params = _parameter_defs(archetype, playbook, outcome)

    diagram = ProjectDiagram(project=meta, nodes=nodes, edges=edges, parameters=params)
    # The fertilizer_nitrogen playbook template is granular urea (46% N). When the user asks
    # for Ammonium Nitrate (AN) or Calcium Ammonium Nitrate (CAN), adapt stoichiometry, product
    # flow, and field emissions instead of silently returning a urea model with hydrolysis CO2.
    if playbook.id == "fertilizer_nitrogen":
        diagram = _adapt_nitrogen_playbook_for_an_can(session, diagram, active_scope)
        diagram = _adapt_nitrogen_playbook_for_ammonia(session, diagram, active_scope, outcome)
    return assign_layout_coordinates(diagram)


def _adapt_nitrogen_playbook_for_ammonia(
    session: AgentSession,
    diagram: ProjectDiagram,
    active_scope: str,
    outcome: Optional[ResolutionOutcome] = None,
) -> ProjectDiagram:
    """Adapt the urea template to anhydrous ammonia for the N4_AMMONIA route.

    The nitrogen playbook is built around urea (urea plant, urea output and field
    hydrolysis). Returning that graph for an ammonia request silently models the
    wrong molecule. For standalone ammonia, retain only the ammonia synthesis
    train and route ammonia directly to the functional unit.
    """
    from ecolens.agent.intent import fertilizer_profile_from_prompt

    profile = fertilizer_profile_from_prompt(session.prompt)
    if profile is None or profile.route != "N4_AMMONIA":
        return diagram

    user_answers = {a.qid: a for a in session.answers if a.origin == "user"}
    h2_ans = user_answers.get("h2_feedstock")
    h2_feedstock = str(h2_ans.value) if h2_ans is not None else profile.h2_feedstock
    if h2_feedstock == "coal":
        raise ValueError("Coal-gasification ammonia is not yet supported by the built-in nitrogen playbook.")
    if active_scope in {"cradle_to_grave", "cradle_to_cradle"}:
        # Field application and end-of-life pathways for anhydrous ammonia have different
        # emission physics than the urea template. Do not silently drop them or inherit urea.
        raise ValueError(
            "Field application and end-of-life ammonia models are not yet supported; "
            "use cradle-to-gate for ammonia production."
        )

    electrolysis = h2_feedstock == "electrolysis"
    blue = h2_feedstock == "blue_ccs"
    has_user_elec = (
        "plant_electricity_kwh" in user_answers
        and outcome is not None
        and "ELECTRICITY_KWH_PER_T" in outcome.params
    )
    has_user_co2 = (
        "direct_process_co2" in user_answers
        and outcome is not None
        and "NH3_CO2_VENT_KG_PER_T" in outcome.params
    )

    ng_m3 = 0.0 if electrolysis else 1050.0
    if has_user_elec and outcome is not None:
        electricity_kwh = float(outcome.params["ELECTRICITY_KWH_PER_T"])
        elec_source, elec_dtype = outcome.param_sources.get(
            "ELECTRICITY_KWH_PER_T",
            ("User-provided ammonia plant electricity", "estimated"),
        )
    else:
        electricity_kwh = 9500.0 if electrolysis else 110.0
        elec_source = (
            "Electrolytic ammonia electricity (~9,500 kWh/t NH3, screening average)"
            if electrolysis
            else "Ammonia plant electricity (~110 kWh/t NH3, screening average)"
        )
        elec_dtype = "estimated"

    if has_user_co2 and outcome is not None:
        direct_co2_kg = float(outcome.params["NH3_CO2_VENT_KG_PER_T"])
        co2_source, co2_dtype = outcome.param_sources.get(
            "NH3_CO2_VENT_KG_PER_T",
            ("User-provided ammonia plant CO2 vent", "estimated"),
        )
    else:
        direct_co2_kg = 0.0 if electrolysis else 1800.0
        co2_source = "SMR ammonia CO2 without urea capture (~1.8 t CO2/t NH3, screening)"
        if blue:
            co2_source += "; no CCS capture credit applied — verify capture rate"
        co2_dtype = "estimated"

    keep_ids = {"grid_power", "ammonia_plant", "product_out", "env_sink"}
    if not electrolysis:
        keep_ids.add("ng_supply")

    new_nodes: list[Node] = []
    for node in diagram.nodes:
        if node.id not in keep_ids:
            continue
        if node.id == "product_out":
            new_nodes.append(node.model_copy(update={"name": "Anhydrous Ammonia (NH3)"}))
        elif node.id == "ammonia_plant" and electrolysis:
            new_nodes.append(node.model_copy(update={"name": "Ammonia Synthesis (Electrolysis + Haber-Bosch)"}))
        else:
            new_nodes.append(node)

    new_edges: list[Edge] = []
    for edge in diagram.edges:
        if edge.source_node not in keep_ids or edge.target_node not in keep_ids:
            continue
        if edge.source_node == "ng_supply" and edge.target_node == "ammonia_plant":
            new_edges.append(
                edge.model_copy(
                    update={
                        "amount": ng_m3,
                        "formula": "NG_M3_PER_T",
                        "source": "SMR natural gas for ammonia (~1,050 m3/t NH3, screening average)",
                        "data_type": "estimated",
                    }
                )
            )
        elif edge.source_node == "grid_power" and edge.target_node == "ammonia_plant":
            new_edges.append(
                edge.model_copy(
                    update={
                        "amount": electricity_kwh,
                        "formula": "ELECTRICITY_KWH_PER_T",
                        "source": elec_source,
                        "data_type": elec_dtype,
                    }
                )
            )
        elif edge.source_node == "ammonia_plant" and edge.target_node == "env_sink" and edge.flow == "co2_fossil":
            if electrolysis and not has_user_co2:
                continue
            new_edges.append(
                edge.model_copy(
                    update={
                        "amount": direct_co2_kg,
                        "formula": "NH3_CO2_VENT_KG_PER_T",
                        "source": co2_source,
                        "data_type": co2_dtype,
                    }
                )
            )
        else:
            new_edges.append(edge)

    new_edges.append(
        Edge(
            id="e_fertilizer_nitrogen_ammonia_product",
            **{"from": "ammonia_plant", "to": "product_out"},
            flow="ammonia",
            kind="material",
            amount=1.0,
            unit="t",
            source="Functional unit output (anhydrous ammonia)",
            data_type="calculated",
        )
    )

    overrides = {
        "NG_M3_PER_T": ng_m3,
        "ELECTRICITY_KWH_PER_T": electricity_kwh,
        "NH3_CO2_VENT_KG_PER_T": direct_co2_kg,
    }
    params = [
        p.model_copy(
            update={
                "value": overrides[p.name],
                "min_value": None,
                "max_value": None,
                "description": f"Ammonia synthesis screening basis: {p.name}",
            }
        )
        if p.name in overrides
        else p
        for p in diagram.parameters
    ]
    project_name = (
        "Ammonia Synthesis (Electrolysis + Haber-Bosch)"
        if electrolysis
        else "Ammonia Synthesis (SMR + Haber-Bosch)"
    )
    meta = diagram.project.model_copy(update={"name": project_name})
    return diagram.model_copy(update={"project": meta, "nodes": new_nodes, "edges": new_edges, "parameters": params})


def _adapt_nitrogen_playbook_for_an_can(
    session: AgentSession,
    diagram: ProjectDiagram,
    active_scope: str,
) -> ProjectDiagram:
    """Adapt the urea template in fertilizer_nitrogen to AN (35% N) or CAN (27% N) when requested."""
    import re

    from ecolens.agent.intent import fertilizer_profile_from_prompt
    from ecolens.engine.fertilizer_physics import (
        AN_N_FRACTION, AN_NH3_PER_T, CAN_AN_PER_T, CAN_LIME_PER_T, CAN_N_FRACTION, field_emission_parameters,
    )

    profile = fertilizer_profile_from_prompt(session.prompt)
    if profile is None or profile.route != "N2_AN_CAN":
        return diagram

    prompt_low = (session.prompt or "").lower()
    is_can = bool(
        "calcium ammonium nitrate" in prompt_low
        or re.search(r"\bCAN\b", session.prompt or "")
        or re.search(r"\bcan\s+(?:fertiliz|fertilis|granul|nitrogen|crop|soil)", prompt_low)
    )
    n_pct = 100 * (CAN_N_FRACTION if is_can else AN_N_FRACTION)
    product = "Calcium Ammonium Nitrate" if is_can else "Ammonium Nitrate"
    label = f"{product} ({n_pct:g}% N)"
    an_fraction = CAN_AN_PER_T if is_can else 1.0
    nh3_per_t = AN_NH3_PER_T * an_fraction
    # Uncaptured SMR ammonia CO2 (~1.8 t CO2 / t NH3; screening average without urea capture).
    smr_co2_kg = round(nh3_per_t * 1800.0, 2)
    ng_m3 = round(nh3_per_t * 1050.0, 2)
    # Screening-grade nitric-acid abatement N2O (~1.5 kg N2O / t pure AN; wide range across plants).
    nitric_n2o_kg = round(1.5 * an_fraction, 4)
    # IPCC (2019) Vol. 4 Ch. 11 field emissions using ammonium_nitrate (FracGASF=0.05, no hydrolysis CO2).
    can_limestone_kg_per_t = round(1000.0 * CAN_LIME_PER_T, 2)
    field_vals = field_emission_parameters(
        n_applied_kg=n_pct * 10.0,
        climate_zone=profile.climate_zone,
        fertilizer_form="ammonium_nitrate",
        urea_applied_kg=0.0,
        inhibitor_mode=profile.inhibitor_mode,
    )

    new_nodes: list[Node] = []
    for node in diagram.nodes:
        if node.id == "urea_plant":
            new_nodes.append(
                node.model_copy(
                    update={
                        "name": "Nitric Acid & Neutralization Plant (AN/CAN)",
                        "notes": "NH3 oxidation to HNO3 + neutralization to NH4NO3 (no urea synthesis or CO2 capture).",
                    }
                )
            )
        elif node.id == "product_out":
            new_nodes.append(node.model_copy(update={"name": label}))
        else:
            new_nodes.append(node)

    if is_can and not any(n.id == "limestone_filler" for n in new_nodes):
        new_nodes.insert(
            0,
            Node(
                id="limestone_filler",
                type="source",
                name="Crushed Limestone Filler (CaCO3)",
                stage="cradle",
                ghg_scope="scope_3",
                source=f"CAN formulation (~{can_limestone_kg_per_t:g} kg CaCO3/t, mass closure)",
            ),
        )

    # Update the controlling parameters too: the solver evaluates formulas afresh.
    overrides = {
        "NG_M3_PER_T": ng_m3,
        "UREA_NH3_T_PER_T": nh3_per_t,
        "N_CONTENT_FRAC": n_pct / 100.0,
        **field_vals,
    }
    if not any(a.qid == "direct_process_co2" and a.origin == "user" for a in session.answers):
        overrides["NH3_CO2_VENT_KG_PER_T"] = smr_co2_kg
    params = [p.model_copy(update={"value": overrides[p.name], "min_value": None, "max_value": None,
                                  "description": f"{product} screening basis: {p.name}"})
              if p.name in overrides else p for p in diagram.parameters]
    env = {p.name: p.value for p in params}
    new_edges: list[Edge] = []
    for edge in diagram.edges:
        if edge.formula:
            edge = edge.model_copy(update={"amount": evaluate_formula(edge.formula, env)})
        if edge.source_node == "ng_supply" and edge.target_node == "ammonia_plant":
            new_edges.append(edge.model_copy(update={"amount": ng_m3, "source": "SMR natural gas scaled for AN/CAN NH3 demand (screening)"}))
        elif edge.source_node == "ammonia_plant" and edge.target_node == "urea_plant" and edge.flow == "ammonia":
            new_edges.append(edge.model_copy(update={"amount": nh3_per_t, "source": f"AN/CAN stoichiometry: NH3 neutralization + Ostwald HNO3 ({AN_NH3_PER_T:.4f} t NH3/t AN)"}))
        elif edge.source_node == "ammonia_plant" and edge.target_node == "env_sink" and edge.flow == "co2_fossil":
            new_edges.append(edge.model_copy(update={"amount": smr_co2_kg, "source": "SMR ammonia CO2 without urea capture (~1.8 t CO2/t NH3, screening)", "data_type": "estimated"}))
        elif edge.source_node == "urea_plant" and edge.target_node == "env_sink" and edge.flow == "co2_fossil":
            # Replace urea steam CO2 with nitric acid process N2O below.
            continue
        elif edge.flow == "urea":
            new_edges.append(edge.model_copy(update={"flow": "ammonium_nitrate", "source": f"{label} flow"}))
        elif edge.source_node == "field_app" and edge.target_node == "env_sink":
            if edge.flow in {"co2_fossil", "co2_biogenic"}:
                # AN/CAN does NOT undergo urea hydrolysis CO2 emission.
                continue
            if edge.flow == "n2o":
                tot_n2o = (
                    field_vals["FIELD_DIRECT_N2O_KG_PER_T"]
                    + field_vals["FIELD_N2O_INDIRECT_VOL_KG_PER_T"]
                    + field_vals["FIELD_N2O_INDIRECT_LEACH_KG_PER_T"]
                )
                new_edges.append(
                    edge.model_copy(
                        update={
                            "amount": round(tot_n2o, 6),
                            "formula": None,
                            "source": "IPCC (2019) Vol. 4 Ch. 11 (ammonium_nitrate FracGASF=0.05; no urea hydrolysis)",
                        }
                    )
                )
            elif edge.flow == "nh3_vent":
                new_edges.append(
                    edge.model_copy(
                        update={
                            "amount": round(field_vals["FIELD_NH3_KG_PER_T"], 6),
                            "formula": None,
                            "source": "IPCC (2019) Vol. 4 Ch. 11 FracGASF=0.05 (ammonium_nitrate)",
                        }
                    )
                )
            elif edge.flow == "nitrate_water":
                new_edges.append(
                    edge.model_copy(
                        update={
                            "amount": round(field_vals["FIELD_NITRATE_KG_PER_T"], 6),
                            "formula": None,
                            "source": "IPCC (2019) Vol. 4 Ch. 11 FracLEACH=0.24",
                        }
                    )
                )
            else:
                new_edges.append(edge)
        else:
            new_edges.append(edge)

    new_edges.append(
        Edge(
            id="e_nitric_acid_n2o",
            **{"from": "urea_plant", "to": "env_sink"},
            flow="n2o",
            kind="emission",
            amount=nitric_n2o_kg,
            unit="kg",
            source="Screening assumption: nitric acid plant N2O (~1.5 kg N2O/t AN; varies widely with abatement catalyst)",
            data_type="estimated",
        )
    )
    if is_can:
        new_edges.append(
            Edge(
                id="e_can_limestone",
                **{"from": "limestone_filler", "to": "urea_plant"},
                flow="lime_caco3",
                kind="material",
                amount=can_limestone_kg_per_t,
                unit="kg",
                source=f"CAN CaCO3 filler balance ({can_limestone_kg_per_t:g} kg/t screening)",
                data_type="estimated",
            )
        )

    title = f"{label} ({active_scope.replace('_', '-')})"
    meta = diagram.project.model_copy(update={"name": title, "data_status": "derived"})
    return diagram.model_copy(update={"project": meta, "nodes": new_nodes, "edges": new_edges, "parameters": params})
