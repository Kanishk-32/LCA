from __future__ import annotations

from typing import TYPE_CHECKING

from ecolens.data_io.library import load_background_lci
from ecolens.graph.parser import ParsedGraph

if TYPE_CHECKING:
    from ecolens.graph.validation import ValidationIssue

_RECYCLED_CONTENT_FLOWS = frozenset({"recycled_material", "recycled_aluminum", "glass_cullet"})

_ENERGY_CARRIER_FLOWS = frozenset(
    {
        "electricity_grid",
        "renewable_electricity",
        "steam_hp",
        "thermal_energy",
        "process_heat",
        "diesel",
        "natural_gas",
        "sweetened_natural_gas",
        "freight_transport",
    }
)
_GHG_EMISSION_FLOWS = frozenset({"co2_fossil", "ch4_fossil", "n2o"})


def check_double_counting(parsed: ParsedGraph, issues: list[ValidationIssue]) -> None:
    """Detect common LCA double-counting patterns and duplicate avoided credits."""
    from ecolens.graph.validation import ValidationIssue

    bg_keys = set(load_background_lci().keys())

    # 1. Source nodes exporting background-expanded energy carriers should not also emit direct GHGs
    #    unless explicitly modeled as combustion on the consuming process step.
    for node in parsed.diagram.nodes:
        if node.type == "source":
            outgoing = parsed.outputs_of(node.id)
            carrier_out = [
                e.flow
                for e in outgoing
                if e.kind != "emission" and (e.flow in _ENERGY_CARRIER_FLOWS or e.flow in bg_keys)
            ]
            direct_ghg = [e.flow for e in outgoing if e.kind == "emission" and e.flow in _GHG_EMISSION_FLOWS]
            if carrier_out and direct_ghg and any(f in _ENERGY_CARRIER_FLOWS for f in carrier_out):
                issues.append(
                    ValidationIssue(
                        severity="warning",
                        code="possible_double_counting",
                        message=(
                            f"Source '{node.name}' supplies background-expanded energy carrier(s) "
                            f"({', '.join(sorted(set(carrier_out)))}) and also emits direct GHG(s) "
                            f"({', '.join(sorted(set(direct_ghg)))}). Verify emissions are not counted twice."
                        ),
                        node_id=node.id,
                    )
                )

        # 2. Aggregated database sub-processes + parent utility inputs on the same node
        if node.type == "process" and node.sub_diagram is not None:
            src_low = (node.source or "").lower()
            if src_low.startswith("database:") or src_low.startswith("db:"):
                parent_energies = [
                    e.flow
                    for e in parsed.inputs_of(node.id)
                    if e.kind == "energy" or e.flow in _ENERGY_CARRIER_FLOWS
                ]
                if parent_energies:
                    issues.append(
                        ValidationIssue(
                            severity="warning",
                            code="possible_double_counting",
                            message=(
                                f"Database-linked process '{node.name}' includes an internal sub-diagram "
                                f"and also receives parent energy/carrier input(s) ({', '.join(sorted(set(parent_energies)))}). "
                                "Confirm upstream energy is not already inside the database dataset."
                            ),
                            node_id=node.id,
                        )
                    )

    # 3. Duplicate avoided credits on identical flow IDs
    avoided_counts: dict[str, int] = {}
    for edge in parsed.diagram.edges:
        if edge.avoided:
            avoided_counts[edge.flow] = avoided_counts.get(edge.flow, 0) + 1
    for flow_id, cnt in avoided_counts.items():
        if cnt > 1:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    code="duplicate_avoided_credit",
                    message=(
                        f"Avoided substitution credit on '{flow_id}' appears {cnt} times. "
                        "Verify the same recycling or energy-recovery credit is not applied twice."
                    ),
                )
            )

    # 4. Prevent mixing recycled-content inputs and end-of-life avoided credits without allocation rule
    has_recycled_input = any(
        e.flow in _RECYCLED_CONTENT_FLOWS and not e.avoided for e in parsed.diagram.edges
    )
    if has_recycled_input and avoided_counts:
        cutoff_low = (parsed.diagram.project.cut_off_criteria or "").lower()
        limits_low = (parsed.diagram.project.assumptions_limitations or "").lower()
        if not any(tok in f"{cutoff_low} {limits_low}" for tok in ("cff", "50/50", "0/100", "100/0", "recycled content")):
            issues.append(
                ValidationIssue(
                    severity="warning",
                    code="recycled_content_plus_eol_credit",
                    message=(
                        "Diagram combines recycled-content material input(s) with an avoided end-of-life credit "
                        "without documenting a 0-100/50-50/CFF allocation split; confirm recycling credits are not counted twice."
                    ),
                )
            )

    # 5. Guard against unsubstantiated 100% renewable grid claim without contractual/PPA evidence
    proj = parsed.diagram.project
    if proj.grid_region == "renewable" or proj.electricity_accounting == "market_based":
        evid_text = (proj.renewable_contract_evidence or "").strip()
        if not evid_text:
            edge_evid = any(
                "ppa" in (e.source or "").lower() or "rec" in (e.source or "").lower() or "irec" in (e.source or "").lower()
                for e in parsed.diagram.edges
                if e.flow in {"electricity_grid", "renewable_electricity"}
            )
            if not edge_evid:
                issues.append(
                    ValidationIssue(
                        severity="warning",
                        code="unsubstantiated_renewable_claim",
                        message=(
                            "Renewable or market-based electricity selected without documented PPA/REC contractual "
                            "or physical delivery evidence (record renewable_contract_evidence in Project metadata)."
                        ),
                    )
                )

    # 6. Flag transport nodes/edges lacking origin/destination or route documentation
    for idx, edge in enumerate(parsed.diagram.edges):
        src_node = parsed.nodes_by_id.get(edge.source_node)
        tgt_node = parsed.nodes_by_id.get(edge.target_node)
        is_transport = edge.flow == "freight_transport" or (
            src_node is not None and src_node.type == "transport" and edge.kind == "emission"
        )
        if not is_transport:
            continue
        meta_blob = f"{edge.source or ''} {edge.notes or ''} {src_node.notes if src_node and src_node.notes else ''} {tgt_node.notes if tgt_node and tgt_node.notes else ''}".lower()
        if not any(tok in meta_blob for tok in ("km", "origin", "destination", "route", "->")):
            issues.append(
                ValidationIssue(
                    severity="info",
                    code="unspecified_transport_route",
                    message=f"Transport flow '{edge.flow}' does not record origin, destination, or route distance.",
                    edge_index=idx,
                )
            )


def check_data_transparency(parsed: ParsedGraph, issues: list[ValidationIssue]) -> None:
    """Flag synthetic/illustrative datasets and missing provenance tiers clearly."""
    from ecolens.graph.validation import ValidationIssue

    proj = parsed.diagram.project
    if proj.data_status == "synthetic":
        issues.append(
            ValidationIssue(
                severity="info",
                code="synthetic_demo_data",
                message="Project uses illustrative/synthetic values; do not present as measured LCA performance.",
            )
        )

    illustrative_edges = [
        e.flow
        for e in parsed.diagram.edges
        if any(tok in (e.source or "").lower() for tok in ("illustrative", "placeholder", "hypothetical"))
    ]
    if illustrative_edges:
        sample = ", ".join(dict.fromkeys(illustrative_edges[:4]))
        issues.append(
            ValidationIssue(
                severity="info",
                code="illustrative_assumptions_present",
                message=f"Illustrative/assumed flow(s) present ({sample}); replace with measured or verified data before reporting.",
            )
        )
