from __future__ import annotations

from typing import Literal, Optional

from ecolens.models import FunctionalUnit, LifecycleStage, Node, ProjectDiagram

_ALWAYS_INCLUDED_TYPES = frozenset({"environment", "boundary"})
_DEFAULT_STAGE_BY_TYPE: dict[str, LifecycleStage] = {
    "source": "cradle",
    "process": "gate",
    "transport": "gate",
    "product": "gate",
    "waste": "grave",
    "environment": "gate",
    "boundary": "gate",
}

_RECOVERY_FLOW_PREFIX = "recycled"


def effective_node_stage(node: Node) -> LifecycleStage:
    """Return explicit node.stage or infer a default stage from node.type."""
    if node.stage is not None:
        return node.stage
    return _DEFAULT_STAGE_BY_TYPE.get(node.type, "gate")


def _closed_loop_recovery_ids(diagram: ProjectDiagram) -> set[str]:
    """Return node ids that recover material or energy back into the technosphere.

    A recovery step (materials-recovery facility, remanufacturer) sits in the grave
    stage of a linear model but belongs to the cradle of the next product cycle, so
    a closed-loop boundary keeps it and re-attributes it to ``cradle``.
    """
    tech_ids = {
        node.id
        for node in diagram.nodes
        if node.type not in _ALWAYS_INCLUDED_TYPES and node.type != "waste"
    }
    recovered: set[str] = set()
    for edge in diagram.edges:
        if edge.kind == "emission" or edge.target_node not in tech_ids:
            continue
        if edge.flow.startswith(_RECOVERY_FLOW_PREFIX):
            recovered.add(edge.source_node)
    return recovered


def _is_disposal_sink(node: Node, diagram: ProjectDiagram) -> bool:
    """Return True for a waste node that only receives material (final disposal)."""
    if node.type != "waste":
        return False
    tech_ids = {
        other.id
        for other in diagram.nodes
        if other.type not in _ALWAYS_INCLUDED_TYPES and other.type != "waste"
    }
    return not any(
        edge.source_node == node.id and edge.kind != "emission" and edge.target_node in tech_ids
        for edge in diagram.edges
    )


def apply_boundary_scope(
    diagram: ProjectDiagram,
    included_stages: set[str],
    loop_closure: Literal["open", "closed"] = "open",
) -> ProjectDiagram:
    """Return a copy of diagram restricted to nodes inside included_stages.

    With ``loop_closure="closed"`` end-of-life recovery steps are treated as the
    cradle of the next cycle and are therefore kept even when their stage is
    excluded, while pure disposal sinks are always dropped. That is what makes
    cradle-to-cradle differ from cradle-to-grave rather than repeating it.
    """
    closed_loop_recovery = _closed_loop_recovery_ids(diagram) if loop_closure == "closed" else set()

    kept_nodes: list[Node] = []
    kept_ids: set[str] = set()

    for node in diagram.nodes:
        stage = effective_node_stage(node)
        in_scope = (
            node.type in _ALWAYS_INCLUDED_TYPES
            or stage in included_stages
            or node.id in closed_loop_recovery
        )
        if in_scope and loop_closure == "closed" and _is_disposal_sink(node, diagram):
            in_scope = False
        if in_scope:
            kept_nodes.append(node)
            kept_ids.add(node.id)

    kept_edges = [
        edge
        for edge in diagram.edges
        if edge.source_node in kept_ids and edge.target_node in kept_ids
    ]

    # Preserve reference capacity for included downstream steps whose upstream input was cut off.
    # Prefer product/process/transport inputs over auxiliary energy/utility sources.
    nodes_by_id = {n.id: n for n in diagram.nodes}
    cut_incoming: dict[str, tuple[int, float, str]] = {}
    for edge in diagram.edges:
        if edge.kind == "emission" or edge.amount <= 0:
            continue
        if edge.source_node not in kept_ids and edge.target_node in kept_ids:
            src_node = nodes_by_id.get(edge.source_node)
            priority = 0 if (src_node and src_node.type in {"product", "process", "transport"}) else 1
            existing = cut_incoming.get(edge.target_node)
            if existing is None or priority < existing[0]:
                cut_incoming[edge.target_node] = (priority, edge.amount, edge.unit)

    sink_node_ids = {n.id for n in diagram.nodes if n.type in _ALWAYS_INCLUDED_TYPES or n.type == "waste"}
    updated_nodes: list[Node] = []
    for node in kept_nodes:
        has_kept_in = any(e.target_node == node.id and e.kind != "emission" for e in kept_edges)
        has_kept_out = any(
            e.source_node == node.id and e.kind != "emission" and e.target_node not in sink_node_ids
            for e in kept_edges
        )
        if (
            node.reference_amount is None
            and not has_kept_in
            and not has_kept_out
            and node.id in cut_incoming
        ):
            _, ref_amt, ref_unit = cut_incoming[node.id]
            updated_nodes.append(
                node.model_copy(update={"reference_amount": ref_amt, "reference_unit": ref_unit})
            )
        else:
            updated_nodes.append(node)

    fu = diagram.project.functional_unit
    if fu.node not in kept_ids:
        # Walk downstream from the original FU node along non-emission edges to find a kept target.
        visited: set[str] = set()
        queue: list[tuple[str, float, str]] = [(fu.node, fu.amount, fu.unit)]
        matched_target: Optional[tuple[str, float, str]] = None
        while queue:
            cur_id, cur_amt, cur_unit = queue.pop(0)
            if cur_id in visited:
                continue
            visited.add(cur_id)
            if cur_id != fu.node and cur_id in kept_ids:
                kept_match = next((n for n in updated_nodes if n.id == cur_id), None)
                if kept_match and kept_match.type in {"product", "process", "transport", "waste"}:
                    matched_target = (cur_id, cur_amt, cur_unit)
                    break
            outgoing = [
                e for e in diagram.edges if e.source_node == cur_id and e.kind != "emission"
            ]
            for edge in outgoing:
                next_amt = edge.amount if edge.amount > 0 else cur_amt
                next_unit = edge.unit if edge.amount > 0 else cur_unit
                queue.append((edge.target_node, next_amt, next_unit))

        if matched_target is not None:
            fu = FunctionalUnit(
                node=matched_target[0],
                amount=matched_target[1],
                unit=matched_target[2],
            )
        else:
            fallback_nodes = [
                n for n in updated_nodes if n.type in {"product", "process", "transport"}
            ]
            if fallback_nodes:
                fu = FunctionalUnit(node=fallback_nodes[-1].id, amount=fu.amount, unit=fu.unit)

    scoped_project = diagram.project.model_copy(update={"functional_unit": fu})
    return diagram.model_copy(
        update={
            "project": scoped_project,
            "nodes": updated_nodes,
            "edges": kept_edges,
        }
    )
