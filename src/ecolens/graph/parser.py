from __future__ import annotations

from dataclasses import dataclass, field

from ecolens.models import Edge, Node, ProjectDiagram

_TECHNOSPHERE_TYPES = frozenset({"source", "process", "transport"})
_SINK_TYPES = frozenset({"environment", "waste"})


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
        return [edge for edge in self.outputs_of(node_id) if not is_biosphere_edge(edge, self.nodes_by_id)]

    def emissions_of(self, node_id: str) -> list[Edge]:
        """Return outgoing emission/biosphere edges for a node ID."""
        return [edge for edge in self.outputs_of(node_id) if is_biosphere_edge(edge, self.nodes_by_id)]


def is_biosphere_edge(edge: Edge, nodes_by_id: dict[str, Node]) -> bool:
    """Return True if an edge represents an environmental exchange (biosphere flow)."""
    if edge.kind == "emission":
        return True
    target = nodes_by_id.get(edge.target_node)
    return target is not None and target.type in _SINK_TYPES


def parse_diagram(diagram: ProjectDiagram) -> ParsedGraph:
    """Parse a ProjectDiagram into indexed node/edge lookups and technosphere/biosphere sets."""
    graph = ParsedGraph(diagram=diagram)

    for node in diagram.nodes:
        if node.id in graph.nodes_by_id:
            if node.id not in graph.duplicate_node_ids:
                graph.duplicate_node_ids.append(node.id)
            continue

        graph.nodes_by_id[node.id] = node
        graph.incoming[node.id] = []
        graph.outgoing[node.id] = []

        if node.type in _TECHNOSPHERE_TYPES:
            graph.technosphere_nodes.append(node)
        elif node.type == "product":
            graph.product_nodes.append(node)
        elif node.type in _SINK_TYPES:
            graph.environment_nodes.append(node)

    for edge in diagram.edges:
        if edge.source_node in graph.outgoing:
            graph.outgoing[edge.source_node].append(edge)
        if edge.target_node in graph.incoming:
            graph.incoming[edge.target_node].append(edge)

        if is_biosphere_edge(edge, graph.nodes_by_id):
            graph.biosphere_edges.append(edge)
        else:
            graph.technosphere_edges.append(edge)

    return graph
