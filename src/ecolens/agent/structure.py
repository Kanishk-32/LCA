from __future__ import annotations

import re
from typing import Optional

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
from ecolens.models import Edge, Node, ProjectDiagram

_KNOWN_FLOW_UNITS: Optional[dict[str, tuple[str, str]]] = None


def _flow_catalog() -> dict[str, tuple[str, str]]:
    global _KNOWN_FLOW_UNITS
    if _KNOWN_FLOW_UNITS is None:
        _KNOWN_FLOW_UNITS = {f.id: (f.kind, f.default_unit) for f in load_flows()}
    return _KNOWN_FLOW_UNITS


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_") or "stage"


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
    if "heat" in stage.id or "steam" in stage.id or "thermal" in stage.id:
        return ("thermal_energy", "energy", "MJ")
    if "diesel" in stage.id or "fuel" in stage.id:
        return ("diesel", "material", "L") if "diesel" in bg_keys else ("natural_gas", "material", "m3")
    if default_flow in catalog:
        kind, unit = catalog[default_flow]
        return default_flow, kind, unit
    return ("raw_material", "material", "kg")


def _synthesize_from_plan(
    session: AgentSession,
    plan: PipelinePlan,
    archetype: ArchetypeSpec,
    outcome: ResolutionOutcome,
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

    # Default parameter-driven quantities per unit FU
    feedstock_mass = float(
        outcome.params.get(
            "PRIMARY_MATERIAL_MASS",
            outcome.params.get("FEEDSTOCK_KG_PER_KG", outcome.params.get("FEEDSTOCK_RATIO", 1.15)),
        )
    )
    elec_kwh = float(
        outcome.params.get(
            "PROCESS_ELECTRICITY",
            outcome.params.get("IT_ENERGY_KWH", 1.5),
        )
    )
    thermal_mj = float(outcome.params.get("THERMAL_ENERGY_MJ_PER_KG", 4.0))
    dist_km = float(outcome.params.get("TRANSPORT_DISTANCE", outcome.params.get("DISTANCE_KM", 120.0)))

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
        flow_id, kind, unit = _pick_stage_flow(st_spec)

        amt = 1.0 * fu_amt
        target_unit = unit
        data_src = f"{source_prefix} generic input"
        dtype = "estimated"
        if flow_id == "electricity_grid":
            target_unit = "MWh"
            amt = max(1e-5, (elec_kwh * fu_amt) / 1000.0)
            data_src = f"starter grid physics ({elec_kwh:g} kWh/FU -> MWh)"
            dtype = "calculated"
        elif flow_id == "thermal_energy":
            target_unit = "MJ"
            amt = max(1e-3, thermal_mj * fu_amt)
            data_src = f"starter thermal heat ({thermal_mj:g} MJ/FU)"
            dtype = "calculated"
        elif flow_id == "process_water" or flow_id == "water":
            target_unit = "L"
            amt = max(0.1, 2.0 * fu_amt)
            data_src = f"{source_prefix} process water estimate"
        elif kind == "material":
            amt = max(1e-4, feedstock_mass * fu_amt)
            if flow_id in bg_lci:
                data_src = f"starter background_lci ({flow_id})"
            material_sources.append((src, flow_id, kind, target_unit, amt))

        if flow_id in {"electricity_grid", "thermal_energy", "process_water", "water"} or kind != "material":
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
            tonnes_moved = max(0.001, (feedstock_mass * fu_amt) / 1000.0) if fu_unit == "kg" else 1.0
            tkm = max(0.05, tonnes_moved * dist_km)
            co2_tr = tkm * 0.095  # starter freight proxy: 0.095 kg CO2 / tkm
            edges.append(
                Edge(
                    id=f"e_tr_co2_{tr_node.id}",
                    **{"from": tr_node.id, "to": env_node.id},
                    flow="co2_fossil",
                    kind="emission",
                    amount=round(co2_tr, 6),
                    unit="kg",
                    source=f"starter:freight_transport ({dist_km:g} km x {tonnes_moved:g} t x 0.095 kg CO2/tkm)",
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
            data_type="measured",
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

    # Add direct process emission stream to environment sink when none modeled yet
    if not any(e.source_node == main_proc.id and e.target_node == env_node.id for e in edges):
        direct_co2 = float(outcome.params.get("DIRECT_CO2_KG", 0.15 * fu_amt))
        edges.append(
            Edge(
                id="e_proc_co2",
                **{"from": main_proc.id, "to": env_node.id},
                flow="co2_fossil",
                kind="emission",
                amount=round(max(0.01, direct_co2), 6),
                unit="kg",
                source=f"{source_prefix} direct site process emission estimate (replace with stack data)",
                data_type="estimated",
            )
        )

    meta = build_project_metadata(session, outcome, prod_node.id, plan.title)
    params = _parameter_defs(archetype, None, outcome)
    diagram = ProjectDiagram(project=meta, nodes=nodes, edges=edges, parameters=params)
    return assign_layout_coordinates(diagram)


def plan_to_diagram(
    session: AgentSession,
    plan: PipelinePlan,
    archetype: ArchetypeSpec,
    playbook: Optional[PlaybookSpec],
    outcome: ResolutionOutcome,
) -> ProjectDiagram:
    """Generate an editable ProjectDiagram from a PipelinePlan or specialized playbook."""
    if playbook is not None and playbook.structure.nodes:
        diagram = assemble_playbook_diagram(session, archetype, playbook, outcome)
        # Reconcile any extra stages added to session.plan beyond playbook's defaults
        existing_ids = {n.id for n in diagram.nodes}
        for st in plan.stages:
            if st.id not in existing_ids and st.node_type not in {"product", "environment"}:
                diagram, _ = apply_structure_edit(
                    diagram,
                    StructureEditRequest(operation="add_stage", stage=st),
                    data_mode=session.data_mode,
                )
        return assign_layout_coordinates(diagram)

    return _synthesize_from_plan(session, plan, archetype, outcome)


def _infer_edit_from_instruction(instruction: str) -> StructureEditRequest:
    low = (instruction or "").strip().lower()
    if any(k in low for k in ("no database", "don't use database", "strip db", "remove database", "my numbers")):
        return StructureEditRequest(instruction=instruction, operation="strip_db_links")
    if any(k in low for k in ("recycling credit", "avoided credit", "avoided burden")):
        return StructureEditRequest(instruction=instruction, operation="add_credit")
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
    return StructureEditRequest(instruction=instruction, operation="add_credit")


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
            edges.append(
                Edge(
                    id=f"e_credit_{len(edges)}",
                    **{"from": credit_id, "to": main_proc.id},
                    flow="recycled_material",
                    kind="material",
                    amount=round(0.25 * fu_amt, 6),
                    unit="kg",
                    avoided=True,
                    source="agent recycling substitution credit (-0.45 kg CO2e/kg)",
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
                    amount=max(0.01, 0.1 * fu_amt),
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
            upd["data_type"] = "measured"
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
