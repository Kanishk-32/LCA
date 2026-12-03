from __future__ import annotations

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


def effective_node_stage(node: Node) -> LifecycleStage:
    """Return explicit node.stage or infer a default stage from node.type."""
    if node.stage is not None:
        return node.stage
    return _DEFAULT_STAGE_BY_TYPE.get(node.type, "gate")


def apply_boundary_scope(
    diagram: ProjectDiagram,
    included_stages: set[str],
) -> ProjectDiagram:
    """Return a copy of diagram restricted to nodes inside included_stages."""
    kept_nodes: list[Node] = []
    kept_ids: set[str] = set()

    for node in diagram.nodes:
        if node.type in _ALWAYS_INCLUDED_TYPES or effective_node_stage(node) in included_stages:
            kept_nodes.append(node)
            kept_ids.add(node.id)

    kept_edges = [
        edge
        for edge in diagram.edges
        if edge.source_node in kept_ids and edge.target_node in kept_ids
    ]

    # Preserve reference capacity for included downstream steps whose upstream input was cut off.
    cut_incoming: dict[str, tuple[float, str]] = {}
    for edge in diagram.edges:
        if edge.kind == "emission":
            continue
        if edge.source_node not in kept_ids and edge.target_node in kept_ids:
            if edge.target_node not in cut_incoming and edge.amount > 0:
                cut_incoming[edge.target_node] = (edge.amount, edge.unit)

    updated_nodes: list[Node] = []
    for node in kept_nodes:
        has_kept_in = any(e.target_node == node.id and e.kind != "emission" for e in kept_edges)
        has_kept_out = any(e.source_node == node.id and e.kind != "emission" for e in kept_edges)
        if (
            node.reference_amount is None
            and not has_kept_in
            and not has_kept_out
            and node.id in cut_incoming
        ):
            ref_amt, ref_unit = cut_incoming[node.id]
            updated_nodes.append(
                node.model_copy(update={"reference_amount": ref_amt, "reference_unit": ref_unit})
            )
        else:
            updated_nodes.append(node)

    fu = diagram.project.functional_unit
    if fu.node not in kept_ids:
        downstream = [
            edge.target_node
            for edge in diagram.edges
            if edge.source_node == fu.node and edge.target_node in kept_ids and edge.kind != "emission"
        ]
        fallback_nodes = [
            n for n in updated_nodes if n.type in {"product", "process", "transport"}
        ]
        if downstream:
            fu = FunctionalUnit(node=downstream[0], amount=fu.amount, unit=fu.unit)
        elif fallback_nodes:
            fu = FunctionalUnit(node=fallback_nodes[-1].id, amount=fu.amount, unit=fu.unit)

    scoped_project = diagram.project.model_copy(update={"functional_unit": fu})
    return ProjectDiagram(project=scoped_project, nodes=updated_nodes, edges=kept_edges)
