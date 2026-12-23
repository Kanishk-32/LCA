from __future__ import annotations

from typing import Optional

from ecolens.agent.calc import evaluate_formula
from ecolens.agent.resolver import ResolutionOutcome
from ecolens.agent.schemas import AgentSession, ArchetypeSpec, PlaybookSpec
from ecolens.engine.parameters import ParameterFormulaError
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
        method=session.boundary.method or "gwp100_ar6",
        scope=outcome.boundary_scope or session.boundary.scope or "cradle_to_gate",
        description=f"{mode_label} for {session.functional_unit.product}.",
        grid_region=outcome.boundary_region or session.boundary.region or "global_average",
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
    active_scope = outcome.boundary_scope or session.boundary.scope or "cradle_to_gate"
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
        amt = float(e.amount)
        if e.formula:
            try:
                amt = evaluate_formula(e.formula, param_env)
            except ParameterFormulaError:
                amt = float(e.amount)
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
                source=e.source or f"playbook:{playbook.id}@{playbook.version}",
                data_type=e.data_type,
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
    return assign_layout_coordinates(diagram)


def _adapt_nitrogen_playbook_for_an_can(
    session: AgentSession,
    diagram: ProjectDiagram,
    active_scope: str,
) -> ProjectDiagram:
    """Adapt the urea template in fertilizer_nitrogen to AN (35% N) or CAN (27% N) when requested."""
    import re

    from ecolens.agent.intent import fertilizer_profile_from_prompt
    from ecolens.engine.fertilizer_physics import field_emission_parameters

    profile = fertilizer_profile_from_prompt(session.prompt)
    if profile is None or profile.route != "N2_AN_CAN":
        return diagram

    prompt_low = (session.prompt or "").lower()
    is_can = bool(
        "calcium ammonium nitrate" in prompt_low
        or re.search(r"\bCAN\b", session.prompt or "")
        or re.search(r"\bcan\s+(?:fertiliz|fertilis|granul|nitrogen|crop|soil)", prompt_low)
    )
    n_pct = 27.0 if is_can else 35.0
    label = "Calcium Ammonium Nitrate (27% N)" if is_can else "Ammonium Nitrate (35% N)"
    # Stoichiometry: 2 NH3 (34.062) -> 1 NH4NO3 (80.043) => 0.4255 t NH3 / t pure AN.
    an_fraction = (n_pct / 35.0)
    nh3_per_t = round(0.4255 * an_fraction, 4)
    # Uncaptured SMR ammonia CO2 (~1.8 t CO2 / t NH3; screening average without urea capture).
    smr_co2_kg = round(nh3_per_t * 1800.0, 2)
    ng_m3 = round(nh3_per_t * 1050.0, 2)
    # Screening-grade nitric-acid abatement N2O (~1.5 kg N2O / t pure AN; wide range across plants).
    nitric_n2o_kg = round(1.5 * an_fraction, 4)
    # IPCC (2019) Vol. 4 Ch. 11 field emissions using ammonium_nitrate (FracGASF=0.05, no hydrolysis CO2).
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
                source="CAN formulation (~230 kg CaCO3/t for 27% N)",
            ),
        )

    new_edges: list[Edge] = []
    for edge in diagram.edges:
        if edge.source_node == "ng_supply" and edge.target_node == "ammonia_plant":
            new_edges.append(edge.model_copy(update={"amount": ng_m3, "source": "SMR natural gas scaled for AN/CAN NH3 demand (screening)"}))
        elif edge.source_node == "ammonia_plant" and edge.target_node == "urea_plant" and edge.flow == "ammonia":
            new_edges.append(edge.model_copy(update={"amount": nh3_per_t, "source": "AN/CAN stoichiometry: 2 NH3 -> NH4NO3 (0.4255 t NH3/t AN)"}))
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
                amount=round(1000.0 * (1.0 - an_fraction), 2),
                unit="kg",
                source="CAN CaCO3 filler balance (~228.6 kg/t for 27% N)",
                data_type="estimated",
            )
        )

    title = f"{label} ({active_scope.replace('_', '-')})"
    meta = diagram.project.model_copy(update={"name": title, "data_status": "derived"})
    return diagram.model_copy(update={"project": meta, "nodes": new_nodes, "edges": new_edges})
