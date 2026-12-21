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
    return assign_layout_coordinates(diagram)
