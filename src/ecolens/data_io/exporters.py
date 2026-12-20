from __future__ import annotations

import csv
import io
from typing import Any
import uuid

from ecolens.data_io.library import load_flows, load_methods
from ecolens.engine.parameters import resolve_diagram_parameters
from ecolens.graph import expand_sub_diagrams
from ecolens.models import ProjectDiagram


def _deterministic_uuid(namespace: str, key: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"ecolens://{namespace}/{key}"))


def export_diagram_jsonld(diagram: ProjectDiagram) -> dict[str, Any]:
    """Export an EcoLens ProjectDiagram as an openLCA olca-schema JSON-LD document."""
    diagram = resolve_diagram_parameters(expand_sub_diagrams(diagram))
    flows_lib = {f.id: f for f in load_flows()}
    methods_lib = load_methods()
    method_obj = methods_lib.get(diagram.project.method)

    # Collect unique flows referenced by diagram edges
    flow_entities: list[dict[str, Any]] = []
    seen_flows: set[str] = set()
    for edge in diagram.edges:
        if edge.flow in seen_flows:
            continue
        seen_flows.add(edge.flow)
        fdef = flows_lib.get(edge.flow)
        ftype = "ELEMENTARY_FLOW" if edge.kind == "emission" else "PRODUCT_FLOW"
        flow_entities.append(
            {
                "@type": "Flow",
                "@id": _deterministic_uuid("flow", edge.flow),
                "name": fdef.name if fdef else edge.flow,
                "flowType": ftype,
                "category": (fdef.ghg_category or edge.kind) if fdef else edge.kind,
                "description": (fdef.description if fdef else edge.notes) or "",
            }
        )

    nodes_by_id = {n.id: n for n in diagram.nodes}
    edges_out_by_node: dict[str, list] = {}
    edges_in_by_node: dict[str, list] = {}
    for edge in diagram.edges:
        edges_out_by_node.setdefault(edge.source_node, []).append(edge)
        edges_in_by_node.setdefault(edge.target_node, []).append(edge)

    process_entities: list[dict[str, Any]] = []
    for node in diagram.nodes:
        if node.type in {"environment", "boundary"}:
            continue
        exchanges: list[dict[str, Any]] = []
        internal_id = 1

        # Inputs (negative or positive in exchange list with isInput=True)
        for edge in edges_in_by_node.get(node.id, []):
            ex_obj: dict[str, Any] = {
                "@type": "Exchange",
                "internalId": internal_id,
                "isInput": True,
                "isQuantitativeReference": False,
                "amount": edge.amount,
                "unit": {"@type": "Unit", "name": edge.unit},
                "flow": {
                    "@type": "Flow",
                    "@id": _deterministic_uuid("flow", edge.flow),
                    "name": flows_lib[edge.flow].name if edge.flow in flows_lib else edge.flow,
                    "flowType": "ELEMENTARY_FLOW" if edge.kind == "emission" else "PRODUCT_FLOW",
                },
                "description": edge.source or "",
            }
            if edge.avoided:
                ex_obj["isAvoidedProduct"] = True
            if edge.formula:
                ex_obj["amountFormula"] = edge.formula
            if edge.uncertainty:
                ex_obj["uncertainty"] = edge.uncertainty.model_dump()
            exchanges.append(ex_obj)
            internal_id += 1

        # Outputs
        outs = edges_out_by_node.get(node.id, [])
        first_product_assigned = False
        for edge in outs:
            is_ref = (edge.kind != "emission") and not first_product_assigned
            if is_ref:
                first_product_assigned = True
            ex_obj = {
                "@type": "Exchange",
                "internalId": internal_id,
                "isInput": False,
                "isQuantitativeReference": is_ref,
                "amount": edge.amount,
                "unit": {"@type": "Unit", "name": edge.unit},
                "flow": {
                    "@type": "Flow",
                    "@id": _deterministic_uuid("flow", edge.flow),
                    "name": flows_lib[edge.flow].name if edge.flow in flows_lib else edge.flow,
                    "flowType": "ELEMENTARY_FLOW" if edge.kind == "emission" else "PRODUCT_FLOW",
                },
                "description": edge.source or "",
            }
            if edge.avoided:
                # openLCA reads a negative / avoided output from isAvoidedProduct; without
                # it the substitution credit in papers/openlca_exports is booked as a burden.
                ex_obj["isAvoidedProduct"] = True
            if edge.formula:
                ex_obj["amountFormula"] = edge.formula
            if edge.uncertainty:
                ex_obj["uncertainty"] = edge.uncertainty.model_dump()
            exchanges.append(ex_obj)
            internal_id += 1

        # Product nodes without outgoing flows still represent final reference product
        if node.type == "product" and not outs and edges_in_by_node.get(node.id):
            first_in = edges_in_by_node[node.id][0]
            exchanges.append(
                {
                    "@type": "Exchange",
                    "internalId": internal_id,
                    "isInput": False,
                    "isQuantitativeReference": True,
                    "amount": diagram.project.functional_unit.amount,
                    "unit": {"@type": "Unit", "name": diagram.project.functional_unit.unit},
                    "flow": {
                        "@type": "Flow",
                        "@id": _deterministic_uuid("flow", first_in.flow),
                        "name": flows_lib[first_in.flow].name if first_in.flow in flows_lib else first_in.flow,
                        "flowType": "PRODUCT_FLOW",
                    },
                }
            )

        proc_doc: dict[str, Any] = {
            "@type": "Process",
            "@id": _deterministic_uuid("process", node.id),
            "name": node.name,
            "processType": "UNIT_PROCESS",
            "category": node.stage or node.type,
            "description": node.notes or "",
            "defaultAllocationMethod": (
                node.allocation_method.upper() if node.allocation_method != "none" else "NO_ALLOCATION"
            ),
            "exchanges": exchanges,
        }
        if diagram.project.grid_region:
            proc_doc["location"] = {"@type": "Location", "name": diagram.project.grid_region}
        process_entities.append(proc_doc)

    fu_node = nodes_by_id.get(diagram.project.functional_unit.node)
    ps_id = _deterministic_uuid("product_system", diagram.project.name)
    product_system = {
        "@type": "ProductSystem",
        "@id": ps_id,
        "name": diagram.project.name,
        "description": diagram.project.description or "",
        "referenceProcess": {
            "@type": "Process",
            "@id": _deterministic_uuid("process", diagram.project.functional_unit.node),
            "name": fu_node.name if fu_node else diagram.project.functional_unit.node,
        },
        "targetAmount": diagram.project.functional_unit.amount,
        "targetUnit": {"@type": "Unit", "name": diagram.project.functional_unit.unit},
        "processes": [{"@type": "Process", "@id": p["@id"], "name": p["name"]} for p in process_entities],
        "processLinks": [
            {
                "@type": "ProcessLink",
                "@id": _deterministic_uuid(
                    "process_link", f"{edge.source_node}->{edge.target_node}:{edge.flow}"
                ),
                "provider": {
                    "@type": "Process",
                    "@id": _deterministic_uuid("process", edge.source_node),
                },
                "process": {
                    "@type": "Process",
                    "@id": _deterministic_uuid("process", edge.target_node),
                },
                "flow": {
                    "@type": "Flow",
                    "@id": _deterministic_uuid("flow", edge.flow),
                    "name": flows_lib[edge.flow].name if edge.flow in flows_lib else edge.flow,
                },
            }
            for edge in diagram.edges
            if edge.source_node in nodes_by_id
            and nodes_by_id[edge.source_node].type not in {"environment", "boundary"}
            and edge.target_node in nodes_by_id
            and nodes_by_id[edge.target_node].type not in {"environment", "boundary"}
            and edge.kind != "emission"
            and not edge.avoided
        ],
        "parameterSets": [
            {
                "name": "Project Parameters",
                "parameters": [
                    {"@type": "Parameter", "name": p.name, "value": p.value, "description": p.description or ""}
                    for p in diagram.parameters
                ],
            }
        ]
        if diagram.parameters
        else [],
    }

    impact_methods_out: list[dict[str, Any]] = []
    if method_obj:
        impact_methods_out.append(
            {
                "@type": "ImpactMethod",
                "@id": _deterministic_uuid("impact_method", method_obj.id),
                "name": method_obj.name,
                "source": method_obj.source or "",
                "impactCategories": [
                    {
                        "@type": "ImpactCategory",
                        "@id": _deterministic_uuid("impact_category", method_obj.id),
                        "name": method_obj.category,
                        "refUnit": method_obj.unit,
                        "impactFactors": [
                            {
                                "@type": "ImpactFactor",
                                "value": val,
                                "flow": {"@type": "Flow", "@id": _deterministic_uuid("flow", fid), "name": fid},
                                "unit": {"@type": "Unit", "name": method_obj.get_factor_unit(fid) or "kg"},
                            }
                            for fid, val in method_obj.factors.items()
                        ],
                    }
                ],
            }
        )

    return {
        "@context": "https://greendelta.github.io/olca-schema/context.jsonld",
        "schemaVersion": 5,
        "productSystem": product_system,
        "processes": process_entities,
        "flows": flow_entities,
        "impactMethods": impact_methods_out,
    }


def export_results_csv(diagram: ProjectDiagram, calc_payload: dict[str, Any]) -> str:
    """Serialize solved hotspots, scopes, LCI inventory, and scaled flows to CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf)

    res = calc_payload.get("result", {})
    sol = res.get("solution", {})
    contribs = res.get("contributions", {})
    stamp = calc_payload.get("stamp") or {}

    writer.writerow(["Section", "Key / ID", "Name / Flow", "Value", "Unit", "Share / Scope", "Source / Quality"])
    writer.writerow(["Meta", "project", diagram.project.name, res.get("functional_unit_amount", ""), res.get("functional_unit_unit", ""), "", stamp.get("project_hash", "")])
    writer.writerow(["Meta", "method", sol.get("method_name", ""), sol.get("total_impact", ""), sol.get("impact_unit", ""), "", stamp.get("method_source", "")])
    if calc_payload.get("grid_region"):
        writer.writerow(["Meta", "grid_region", calc_payload["grid_region"], "", "", "", stamp.get("grid_source", "")])
    writer.writerow(["Meta", "engine_version", stamp.get("engine_version", ""), stamp.get("calculated_at_utc", ""), "", "", stamp.get("disclaimer", "")])

    for box in contribs.get("by_box", []):
        writer.writerow(
            [
                "Box Hotspot",
                box.get("node_id", ""),
                box.get("node_name", ""),
                box.get("impact", ""),
                sol.get("impact_unit", ""),
                f"{float(box.get('share_pct') or 0):.2f}% ({box.get('ghg_scope') or ''})",
                f"scale={box.get('scaling_factor', '')}",
            ]
        )

    scopes = res.get("climate_scopes") or res.get("scope_breakdown")
    if scopes:
        u = scopes.get("impact_unit", "")
        writer.writerow(["GHG Scope", "scope_1", "Direct On-Site", scopes.get("scope_1_impact", ""), u, f"{scopes.get('scope_1_share_pct', 0):.2f}%", ""])
        writer.writerow(["GHG Scope", "scope_2", "Purchased Energy", scopes.get("scope_2_impact", ""), u, f"{scopes.get('scope_2_share_pct', 0):.2f}%", ""])
        writer.writerow(["GHG Scope", "scope_3", "Value Chain", scopes.get("scope_3_impact", ""), u, f"{scopes.get('scope_3_share_pct', 0):.2f}%", ""])

    inv_units = sol.get("inventory_units", {})
    for flow_id, amt in (sol.get("inventory") or {}).items():
        writer.writerow(["Inventory", flow_id, flow_id, amt, inv_units.get(flow_id, ""), "", ""])

    for flow in contribs.get("by_flow", []):
        writer.writerow(
            [
                "Scaled Flow",
                f"{flow.get('source_node', '')}->{flow.get('target_node', '')}",
                flow.get("flow", ""),
                flow.get("scaled_amount", ""),
                flow.get("unit", ""),
                f"{flow.get('impact', 0)} {sol.get('impact_unit', '')}",
                flow.get("kind", ""),
            ]
        )

    for missing in sol.get("uncharacterized_flows", []):
        writer.writerow(["Missing Factor", missing, missing, "", sol.get("inventory_units", {}).get(missing, ""), "", "No characterization factor"])

    return buf.getvalue()
