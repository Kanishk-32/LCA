from __future__ import annotations

import math
import time
from typing import Optional

from ecolens.agent.calc import convert_agent_unit
from ecolens.agent.schemas import StepLog
from ecolens.api.services import resolve_method_and_region
from ecolens.config import default_method_id, default_scope_id
from ecolens.data_io import get_scope, load_flows, load_methods
from ecolens.engine import MatrixBuildError, SolverError, run_lca
from ecolens.graph import ValidationReport, validate_diagram
from ecolens.models import Edge, Node, ProjectDiagram
from ecolens.units import UnitError, are_compatible, parse_unit

_UNIT_FIXES = {
    "kilogram": "kg",
    "kilograms": "kg",
    "kgs": "kg",
    "tonne": "t",
    "tonnes": "t",
    "metric ton": "t",
    "litre": "L",
    "litres": "L",
    "liter": "L",
    "liters": "L",
    "units": "item",
    "unit": "item",
    "pieces": "item",
    "pcs": "item",
}


def _repair_once(
    diagram: ProjectDiagram,
    report: ValidationReport,
    method_id: str,
) -> tuple[ProjectDiagram, list[str]]:
    actions: list[str] = []
    nodes = [n.model_copy(deep=True) for n in diagram.nodes]
    edges = [e.model_copy(deep=True) for e in diagram.edges]
    project = diagram.project.model_copy(deep=True)
    params = [p.model_copy(deep=True) for p in diagram.parameters]

    methods = load_methods()
    method = methods.get(method_id)
    flow_defaults = {f.id: f.default_unit for f in load_flows()}

    codes = {issue.code for issue in report.issues}

    # 1. Deduplicate node IDs
    if "duplicate_node_id" in codes:
        seen_ids: set[str] = set()
        deduped: list[Node] = []
        for n in nodes:
            if n.id in seen_ids:
                nid = f"{n.id}_{len(deduped)}"
                deduped.append(n.model_copy(update={"id": nid}))
                actions.append(f"Renamed duplicate node '{n.id}' -> '{nid}'.")
            else:
                seen_ids.add(n.id)
                deduped.append(n)
        nodes = deduped

    node_by_id = {n.id: n for n in nodes}
    main_proc = next((n for n in nodes if n.type == "process"), None) or next((n for n in nodes if n.type == "source"), None)
    prod_node = next((n for n in nodes if n.type == "product"), None)
    env_node = next((n for n in nodes if n.type == "environment"), None)

    if env_node is None and any(e.kind == "emission" for e in edges):
        env_node = Node(id="env_sink", type="environment", name="Environment", stage="gate", x=620.0, y=440.0)
        nodes.append(env_node)
        node_by_id[env_node.id] = env_node
        actions.append("Added missing Environment sink node.")

    if prod_node is None and nodes:
        prod_node = Node(
            id=project.functional_unit.node or "final_product",
            type="product",
            name="Delivered Product",
            stage="gate",
            x=920.0,
            y=260.0,
        )
        nodes.append(prod_node)
        node_by_id[prod_node.id] = prod_node
        actions.append(f"Added missing product node '{prod_node.id}'.")

    # 2. Repair edge-level errors cleanly
    drop_indices: set[int] = set()
    first_unit_by_flow: dict[str, str] = {}
    for e in edges:
        if e.flow not in first_unit_by_flow:
            try:
                parse_unit(e.unit)
                first_unit_by_flow[e.flow] = e.unit
            except UnitError:
                pass

    for idx, edge in enumerate(edges):
        if edge.source_node == edge.target_node:
            drop_indices.add(idx)
            actions.append(f"Removed self-loop edge on '{edge.source_node}'.")
            continue

        if edge.source_node not in node_by_id or edge.target_node not in node_by_id:
            if edge.kind == "emission" and edge.source_node in node_by_id and env_node is not None:
                edge.target_node = env_node.id
                actions.append(f"Rebound emission '{edge.flow}' to '{env_node.id}'.")
            else:
                drop_indices.add(idx)
                actions.append(f"Removed broken edge '{edge.flow}' referencing unknown node.")
                continue

        if not math.isfinite(edge.amount) or edge.amount < 0:
            edge.amount = abs(edge.amount) if math.isfinite(edge.amount) and edge.amount != 0 else 1e-4
            actions.append(f"Clamped invalid amount on '{edge.flow}'.")
        elif edge.amount == 0.0:
            edge.amount = 1e-4
            actions.append(f"Replaced zero amount on '{edge.flow}' with 1e-4 trace floor.")

        # Unit normalization
        low_u = edge.unit.strip().lower()
        if low_u in _UNIT_FIXES:
            edge.unit = _UNIT_FIXES[low_u]
        try:
            parse_unit(edge.unit)
        except UnitError:
            fallback_u = flow_defaults.get(edge.flow, "kg")
            edge.unit = fallback_u
            actions.append(f"Normalized unknown unit on '{edge.flow}' to '{fallback_u}'.")

        # Harmonize incompatible units for identical flow IDs
        if edge.flow in first_unit_by_flow:
            ref_u = first_unit_by_flow[edge.flow]
            try:
                if not are_compatible(ref_u, edge.unit):
                    edge.unit = ref_u
                    actions.append(f"Aligned unit of '{edge.flow}' to '{ref_u}'.")
            except UnitError:
                edge.unit = ref_u

        # Method factor unit alignment on biosphere emissions
        if method is not None and env_node is not None and edge.target_node == env_node.id:
            f_unit = method.get_factor_unit(edge.flow)
            if f_unit:
                try:
                    if not are_compatible(edge.unit, f_unit):
                        edge.unit = f_unit
                        actions.append(f"Aligned emission '{edge.flow}' unit to method unit '{f_unit}'.")
                    elif edge.unit != f_unit:
                        edge.amount = convert_agent_unit(edge.amount, edge.unit, f_unit)
                        edge.unit = f_unit
                except (UnitError, ValueError):
                    edge.unit = f_unit

        if edge.kind == "emission" and edge.target_node in node_by_id:
            tgt = node_by_id[edge.target_node]
            if tgt.type not in {"environment", "waste"} and env_node is not None:
                edge.target_node = env_node.id
                actions.append(f"Routed emission '{edge.flow}' cleanly to '{env_node.id}'.")

        if not edge.source:
            edge.source = "agent auto-repair fallback provenance"
            if not edge.data_type:
                edge.data_type = "generic"
            actions.append(f"Backfilled provenance source on '{edge.flow}'.")

    if drop_indices:
        edges = [e for i, e in enumerate(edges) if i not in drop_indices]

    # 3. Fix invalid formulas cleanly
    if "invalid_parameter_formula" in codes:
        for e in edges:
            if e.formula:
                e.formula = None
                actions.append(f"Cleared invalid formula on edge '{e.flow}' keeping numeric fallback {e.amount:g}.")

    # 4. Fix scope / stage mismatches (`no_steps_in_scope`)
    if "no_steps_in_scope" in codes:
        if project.scope:
            try:
                scope_def = get_scope(project.scope)
                valid_stage = next(iter(scope_def.included_stages), "gate")
                for n in nodes:
                    if n.type in {"source", "process", "transport"}:
                        n.stage = valid_stage  # type: ignore[assignment]
                actions.append(f"Assigned active boundary stage '{valid_stage}' to process nodes for scope '{project.scope}'.")
            except KeyError:
                project.scope = "cradle_to_gate"
                actions.append("Reset unknown scope to 'cradle_to_gate'.")
        else:
            project.scope = "cradle_to_gate"

    # 5. Repair connectivity (`unlinked_source`, `missing_inputs`, `missing_outputs`, `unlinked_product`)
    def _placeholder_mass() -> tuple[float, str]:
        """Mass placeholder that respects the functional-unit unit instead of copying it blindly."""
        unit = (project.functional_unit.unit or "").strip()
        amount = float(project.functional_unit.amount)
        if unit == "kg":
            return amount, "kg"
        if unit in {"t", "tonne", "tonnes"}:
            return amount * 1000.0, "kg"
        return 1.0, "kg"

    if main_proc is not None:
        if "unlinked_source" in codes:
            linked_sources = {e.source_node for e in edges}
            mass_amt, mass_unit = _placeholder_mass()
            for n in nodes:
                if n.type == "source" and n.id not in linked_sources:
                    edges.append(
                        Edge(
                            id=f"e_rep_src_{n.id}",
                            **{"from": n.id, "to": main_proc.id},
                            flow="raw_material",
                            kind="material",
                            amount=mass_amt,
                            unit=mass_unit,
                            source="agent auto-repair link",
                            data_type="generic",
                        )
                    )
                    actions.append(f"Linked isolated source '{n.name}' to '{main_proc.name}'.")

        if "missing_inputs" in codes:
            incoming_targets = {e.target_node for e in edges}
            for n in nodes:
                if n.type in {"process", "transport"} and n.id not in incoming_targets:
                    src = next((s for s in nodes if s.type == "source"), None)
                    if src is None:
                        src = Node(id="repair_feedstock", type="source", name="Feedstock Supply", stage="cradle", x=80.0, y=100.0)
                        nodes.insert(0, src)
                        node_by_id[src.id] = src
                    mass_amt, mass_unit = _placeholder_mass()
                    edges.append(
                        Edge(
                            id=f"e_rep_in_{n.id}",
                            **{"from": src.id, "to": n.id},
                            flow="raw_material",
                            kind="material",
                            amount=mass_amt,
                            unit=mass_unit,
                            source="agent auto-repair placeholder input",
                            data_type="generic",
                        )
                    )
                    actions.append(f"Added placeholder input to '{n.name}'.")

    if prod_node is not None and main_proc is not None and ("unlinked_product" in codes or "missing_outputs" in codes):
        if not any(e.target_node == prod_node.id for e in edges):
            fu_u = project.functional_unit.unit
            try:
                parse_unit(fu_u)
            except UnitError:
                fu_u = "kg"
                project.functional_unit.unit = "kg"
            edges.append(
                Edge(
                    id="e_rep_product_out",
                    **{"from": main_proc.id, "to": prod_node.id},
                    flow="finished_product",
                    kind="material",
                    amount=float(project.functional_unit.amount),
                    unit=fu_u,
                    source="agent auto-repair product delivery",
                    data_type="estimated",
                )
            )
            actions.append(f"Connected '{main_proc.name}' -> '{prod_node.name}'.")

    # 6. Functional unit repairs (`invalid_functional_unit`, `missing_functional_unit_node`, `functional_unit_mismatch`)
    if prod_node is not None:
        if project.functional_unit.node not in node_by_id:
            project.functional_unit.node = prod_node.id
            actions.append(f"Bound functional unit to '{prod_node.id}'.")
        try:
            parse_unit(project.functional_unit.unit)
        except UnitError:
            project.functional_unit.unit = "kg"
            actions.append("Reset invalid functional unit to 'kg'.")
        if "functional_unit_mismatch" in codes:
            prod_in = next((e for e in edges if e.target_node == prod_node.id), None)
            if prod_in is not None:
                try:
                    if not are_compatible(prod_in.unit, project.functional_unit.unit):
                        prod_in.unit = project.functional_unit.unit
                        prod_in.amount = float(project.functional_unit.amount)
                        actions.append(f"Aligned product inflow unit to FU unit '{project.functional_unit.unit}'.")
                except UnitError:
                    prod_in.unit = project.functional_unit.unit

    # 7. Comparative review flag & reference_unit check
    if "comparative_assertion_needs_review" in codes and project.comparative_assertion:
        project.comparative_assertion = False
        actions.append("Cleared unreviewed comparative_assertion flag for screening safety.")

    if "invalid_reference_unit" in codes:
        for n in nodes:
            if n.reference_unit:
                try:
                    parse_unit(n.reference_unit)
                except UnitError:
                    n.reference_unit = None
                    actions.append(f"Cleared invalid reference_unit on node '{n.id}'.")

    repaired = ProjectDiagram(project=project, nodes=nodes, edges=edges, parameters=params)
    return repaired, actions


def _recover_solver_error(diagram: ProjectDiagram, err_msg: str) -> tuple[ProjectDiagram, list[str]]:
    nodes = [n.model_copy(deep=True) for n in diagram.nodes]
    edges = [e.model_copy(deep=True) for e in diagram.edges]
    actions: list[str] = []

    prod_id = diagram.project.functional_unit.node
    prod_edge = next((e for e in edges if e.target_node == prod_id), None)
    main_proc = next((n for n in nodes if prod_edge and n.id == prod_edge.source_node), None) or next(
        (n for n in nodes if n.type == "process"), None
    )

    if main_proc is not None and main_proc.reference_amount is None:
        main_proc.reference_amount = float(diagram.project.functional_unit.amount)
        main_proc.reference_unit = diagram.project.functional_unit.unit
        actions.append(f"Set explicit reference_amount on '{main_proc.id}' to break solver singularity.")
    if "no outgoing product or energy flow" in err_msg.lower() or "no reference unit" in err_msg.lower():
        for n in nodes:
            if n.type in {"source", "process", "transport"} and n.reference_unit is None:
                out_e = next((e for e in edges if e.source_node == n.id and e.kind != "emission"), None)
                if out_e is not None:
                    n.reference_amount = max(1e-6, float(out_e.amount))
                    n.reference_unit = out_e.unit
                    actions.append(f"Set explicit reference_unit='{out_e.unit}' on '{n.id}'.")
    if not actions and ("cycle" in err_msg.lower() or "singular" in err_msg.lower()):
        # Cut non-primary self-referencing technosphere back-edge on main process
        tech_ids = {n.id for n in nodes if n.type in {"source", "process", "transport"}}
        for idx in range(len(edges) - 1, -1, -1):
            e = edges[idx]
            if e.target_node == main_proc.id if main_proc else False:
                if e.source_node in tech_ids and e.kind == "material" and e.target_node != prod_id:
                    edges.pop(idx)
                    actions.append(f"Cut cycle back-edge '{e.flow}' after solver failure.")
                    break

    return diagram.model_copy(update={"nodes": nodes, "edges": edges}), actions


def repair_diagram(
    diagram: ProjectDiagram,
    *,
    max_passes: int = 5,
) -> tuple[ProjectDiagram, ValidationReport, list[StepLog]]:
    """Iteratively validate, repair (covering all 25 codes + SolverError), and verify solvability."""
    t0 = time.perf_counter()
    current = diagram.model_copy(deep=True)
    logs: list[StepLog] = []
    report = ValidationReport(valid=False, issues=[])

    for attempt in range(max_passes):
        try:
            scoped, method, _all_m, region, _grid = resolve_method_and_region(current)
        except Exception:
            current = current.model_copy(
                update={
                    "project": current.project.model_copy(
                        update={
                            "method": default_method_id(),
                            "scope": default_scope_id(),
                            "grid_region": "global_average",
                        }
                    )
                }
            )
            scoped, method, _all_m, region, _grid = resolve_method_and_region(current)
            logs.append(StepLog(step=f"repair_pass_{attempt + 1}", summary="Reset invalid project boundary/method/grid to defaults."))

        report = validate_diagram(scoped, method=method)
        has_fixable_issues = any(
            i.severity == "error"
            or i.code in {"missing_data_source", "zero_amount", "emission_not_to_environment", "unlinked_source", "missing_inputs", "missing_outputs", "self_loop"}
            for i in report.issues
        )
        if not has_fixable_issues:
            # Verify full linear solve passes too
            try:
                run_lca(scoped, method, region=region)
                logs.append(
                    StepLog(
                        step="repair_complete",
                        summary=f"Diagram valid and solvable in {attempt} repair pass(es).",
                        ms=int((time.perf_counter() - t0) * 1000),
                    )
                )
                return current, report, logs
            except (MatrixBuildError, SolverError) as exc:
                current, sol_actions = _recover_solver_error(current, str(exc))
                if not sol_actions:
                    logs.append(StepLog(step=f"solver_error_{attempt + 1}", summary=f"Unresolved solver error: {exc}"))
                    return current, report, logs
                logs.append(StepLog(step=f"solver_repair_{attempt + 1}", summary="; ".join(sol_actions)))
                continue

        repaired, actions = _repair_once(current, report, current.project.method)
        if not actions:
            break
        current = repaired
        logs.append(StepLog(step=f"repair_pass_{attempt + 1}", summary="; ".join(actions[:6])))

    # Final validation check
    try:
        scoped, method, _all_m, _region, _grid = resolve_method_and_region(current)
        report = validate_diagram(scoped, method=method)
    except Exception:
        report = validate_diagram(current)
    logs.append(
        StepLog(
            step="repair_final",
            summary=f"Final validation valid={report.valid} ({len(report.issues)} issues).",
            ms=int((time.perf_counter() - t0) * 1000),
        )
    )
    return current, report, logs
