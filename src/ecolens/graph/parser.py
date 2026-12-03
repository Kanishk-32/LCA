from __future__ import annotations

from dataclasses import dataclass, field

from ecolens.models import Edge, Node, ProjectDiagram

_TECHNOSPHERE_TYPES = frozenset({"source", "process", "transport"})
_SINK_TYPES = frozenset({"environment", "waste"})
_WASTE_FLOW_IDS = frozenset({"wastewater", "solid_waste"})


@dataclass
class ParsedGraph:
    """Indexed representation of a ProjectDiagram for validation and LCA matrix construction."""

    diagram: ProjectDiagram
    nodes_by_id: dict[str, Node] = field(default_factory=dict)
    duplicate_node_ids: list[str] = field(default_factory=list)
    incoming: dict[str, list[Edge]] = field(default_factory=dict)
    outgoing: dict[str, list[Edge]] = field(default_factory=dict)
    technosphere_nodes: list[Node] = field(default_factory=list)
    product_nodes: list[Node] = field(default_factory=list)
    environment_nodes: list[Node] = field(default_factory=list)
    sink_node_ids: set[str] = field(default_factory=set)
    technosphere_edges: list[Edge] = field(default_factory=list)
    biosphere_edges: list[Edge] = field(default_factory=list)

    def inputs_of(self, node_id: str) -> list[Edge]:
        """Return all incoming edges for a node ID."""
        return self.incoming.get(node_id, [])

    def outputs_of(self, node_id: str) -> list[Edge]:
        """Return all outgoing edges for a node ID."""
        return self.outgoing.get(node_id, [])

    def technosphere_outputs_of(self, node_id: str) -> list[Edge]:
        """Return non-emission outgoing edges for a node ID."""
        return [
            edge
            for edge in self.outputs_of(node_id)
            if not is_biosphere_edge(edge, self.nodes_by_id, self.sink_node_ids)
        ]

    def emissions_of(self, node_id: str) -> list[Edge]:
        """Return outgoing emission/biosphere edges for a node ID."""
        return [
            edge
            for edge in self.outputs_of(node_id)
            if is_biosphere_edge(edge, self.nodes_by_id, self.sink_node_ids)
        ]


def is_biosphere_edge(
    edge: Edge,
    nodes_by_id: dict[str, Node],
    sink_node_ids: set[str] | None = None,
) -> bool:
    """Return True if an edge represents an environmental exchange (biosphere flow)."""
    if edge.kind == "emission":
        return True
    if sink_node_ids is not None:
        return edge.target_node in sink_node_ids
    target = nodes_by_id.get(edge.target_node)
    return target is not None and target.type in _SINK_TYPES


def is_waste_treatment_edge(
    edge: Edge,
    nodes_by_id: dict[str, Node],
    sink_node_ids: set[str] | None = None,
) -> bool:
    """Return True when a technosphere process sends waste to a downstream treatment step."""
    if is_biosphere_edge(edge, nodes_by_id, sink_node_ids):
        return False
    src = nodes_by_id.get(edge.source_node)
    dst = nodes_by_id.get(edge.target_node)
    if src is None or dst is None:
        return False
    if src.type == "product" or src.stage == "grave":
        return False
    if dst.type == "waste":
        return True
    if dst.stage == "grave" and src.stage != "grave":
        return True
    return edge.flow in _WASTE_FLOW_IDS or edge.flow.endswith("_waste")


def parse_diagram(diagram: ProjectDiagram) -> ParsedGraph:
    """Parse a ProjectDiagram into indexed node/edge lookups and technosphere/biosphere sets."""
    graph = ParsedGraph(diagram=diagram)
    nodes_with_outgoing = {edge.source_node for edge in diagram.edges}

    for node in diagram.nodes:
        if node.id in graph.nodes_by_id:
            if node.id not in graph.duplicate_node_ids:
                graph.duplicate_node_ids.append(node.id)
            continue

        graph.nodes_by_id[node.id] = node
        graph.incoming[node.id] = []
        graph.outgoing[node.id] = []

        # A 'waste' node with outgoing edges models a treatment process (e.g. landfill/WWTP);
        # a 'waste' node with no outgoing edges acts as an environmental sink.
        is_treatment_waste = node.type == "waste" and node.id in nodes_with_outgoing
        if node.type in _TECHNOSPHERE_TYPES or is_treatment_waste:
            graph.technosphere_nodes.append(node)
        elif node.type == "product":
            graph.product_nodes.append(node)
        elif node.type in _SINK_TYPES:
            graph.environment_nodes.append(node)
            graph.sink_node_ids.add(node.id)

    for edge in diagram.edges:
        if edge.source_node in graph.outgoing:
            graph.outgoing[edge.source_node].append(edge)
        if edge.target_node in graph.incoming:
            graph.incoming[edge.target_node].append(edge)

        if is_biosphere_edge(edge, graph.nodes_by_id, graph.sink_node_ids):
            graph.biosphere_edges.append(edge)
        else:
            graph.technosphere_edges.append(edge)

    return graph
