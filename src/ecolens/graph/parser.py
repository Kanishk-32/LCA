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


def expand_sub_diagrams(diagram: ProjectDiagram, _depth: int = 0) -> ProjectDiagram:
    """Flatten nested node.sub_diagram models into standard nodes and edges for solving."""
    if _depth > 4 or not any(getattr(n, "sub_diagram", None) for n in diagram.nodes):
        return diagram

    new_nodes: list[Node] = []
    new_edges: list[Edge] = list(diagram.edges)
    extra_params = list(diagram.parameters)
    seen_param_names = {p.name for p in extra_params}
    parent_env_id = next((n.id for n in diagram.nodes if n.type == "environment"), None)
    parent_fu_node = diagram.project.functional_unit.node

    # Re-wire map for edges entering or leaving expanded container nodes
    entry_map: dict[str, str] = {}
    exit_map: dict[str, str] = {}
    fu_replacement: dict[str, str] = {}

    for node in diagram.nodes:
        sub = node.sub_diagram
        if not sub or not isinstance(sub, dict) or not sub.get("nodes"):
            new_nodes.append(node)
            continue

        from ecolens.models import ParameterDef

        sub_nodes_raw = [Node.model_validate(sn) for sn in sub.get("nodes", [])]
        sub_edges_raw = [Edge.model_validate(se) for se in sub.get("edges", [])]
        for raw_param in sub.get("parameters", []) or []:
            p_def = ParameterDef.model_validate(raw_param)
            if p_def.name not in seen_param_names:
                extra_params.append(p_def)
                seen_param_names.add(p_def.name)
        sub_id_map: dict[str, str] = {}
        active_sub_nodes: list[Node] = []

        # Skip dummy sink/product shells in sub-diagram when wiring into parent
        sub_prod_ids = {sn.id for sn in sub_nodes_raw if sn.type == "product"}
        sub_nodes_with_out = {se.source_node for se in sub_edges_raw}

        for sn in sub_nodes_raw:
            if sn.type in {"product", "environment", "boundary"}:
                if sn.type == "environment" and parent_env_id:
                    sub_id_map[sn.id] = parent_env_id
                elif sn.type == "environment":
                    env_pid = f"{node.id}__{sn.id}"
                    sub_id_map[sn.id] = env_pid
                    parent_env_id = env_pid
                    active_sub_nodes.append(sn.model_copy(update={"id": env_pid}))
                continue
            prefixed = f"{node.id}__{sn.id}"
            sub_id_map[sn.id] = prefixed
            updates: dict[str, object] = {"id": prefixed}
            parent_stage = node.stage or ("cradle" if node.type == "source" else "grave" if node.type == "waste" else None)
            if parent_stage is not None and (sn.stage is None or (parent_stage != "gate" and sn.stage == "gate")):
                updates["stage"] = parent_stage
            if node.ghg_scope is not None and (sn.ghg_scope is None or parent_stage != "gate"):
                updates["ghg_scope"] = node.ghg_scope
            elif node.type == "source" and sn.ghg_scope is None:
                parent_outs = [e for e in diagram.edges if e.source_node == node.id and e.kind != "emission"]
                utility_flows = {"electricity_grid", "renewable_electricity", "steam_hp", "thermal_energy", "compressed_air"}
                is_utility_source = bool(parent_outs) and all(
                    e.flow in utility_flows
                    or (e.kind == "energy" and any(k in e.flow.lower() for k in ("electricity", "steam", "power", "heat", "cooling")))
                    for e in parent_outs
                )
                updates["ghg_scope"] = "scope_2" if is_utility_source else "scope_3"
            active_sub_nodes.append(sn.model_copy(update=updates))

        # Determine entry & exit sub-nodes cleanly (including treatment waste nodes)
        sub_tech = [
            sn
            for sn in sub_nodes_raw
            if sn.id in sub_id_map
            and (sn.type in _TECHNOSPHERE_TYPES or (sn.type == "waste" and sn.id in sub_nodes_with_out))
        ]
        in_counts = {sn.id: 0 for sn in sub_tech}
        out_to_prod = None
        for se in sub_edges_raw:
            if se.target_node in in_counts and se.source_node in sub_id_map:
                in_counts[se.target_node] += 1
            if se.target_node in sub_prod_ids and se.source_node in in_counts:
                out_to_prod = se.source_node

        explicit_entry = sub.get("entry_node")
        explicit_exit = sub.get("exit_node")
        entry_orig = explicit_entry if explicit_entry in in_counts else (
            min(in_counts, key=lambda k: in_counts[k]) if in_counts else None
        )
        exit_orig = explicit_exit if explicit_exit in in_counts else (
            out_to_prod or (sub_tech[-1].id if sub_tech else None)
        )

        if entry_orig:
            entry_map[node.id] = sub_id_map[entry_orig]
        if exit_orig:
            exit_map[node.id] = sub_id_map[exit_orig]
            if parent_fu_node == node.id:
                fu_replacement[node.id] = sub_id_map[exit_orig]

        # Re-map internal edges (dropping internal links to stripped sub-product nodes)
        for se in sub_edges_raw:
            if se.target_node in sub_prod_ids:
                continue
            if se.source_node in sub_id_map and se.target_node in sub_id_map:
                new_edges.append(
                    se.model_copy(
                        update={
                            "source_node": sub_id_map[se.source_node],
                            "target_node": sub_id_map[se.target_node],
                        }
                    )
                )

        new_nodes.extend(active_sub_nodes)

    rewired_edges = []
    for e in new_edges:
        src = exit_map.get(e.source_node, e.source_node)
        dst = entry_map.get(e.target_node, e.target_node)
        rewired_edges.append(
            e.model_copy(update={"source_node": src, "target_node": dst})
            if (src != e.source_node or dst != e.target_node)
            else e
        )

    project_copy = diagram.project.model_copy(
        update={
            "functional_unit": diagram.project.functional_unit.model_copy(
                update={"node": fu_replacement.get(parent_fu_node, parent_fu_node)}
            )
        }
    )
    flattened = diagram.model_copy(
        update={"project": project_copy, "nodes": new_nodes, "edges": rewired_edges, "parameters": extra_params}
    )
    return expand_sub_diagrams(flattened, _depth=_depth + 1)
