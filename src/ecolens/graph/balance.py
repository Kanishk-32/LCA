from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from ecolens.graph.parser import ParsedGraph
from ecolens.models import Edge
from ecolens.units import UnitError, are_compatible, convert

# Once-through cooling utilities pass through heat exchangers without entering chemical reaction mass.
_NON_REACTIVE_COOLING_FLOWS = frozenset({"ocean_cooling_water", "cooling_water"})

# Combustion / flue-gas emissions incorporate ambient atmospheric O2/N2 not drawn as input arrows.
_COMBUSTION_EMISSION_FLOWS = frozenset(
    {"co2_fossil", "co_emission", "nox", "sox", "pm", "n2o"}
)


class ProcessBalance(BaseModel):
    """Mass-balance summary for a single process node."""

    node_id: str
    node_name: str
    mass_in_kg: float
    mass_out_kg: float
    emissions_out_kg: float = 0.0
    difference_kg: float
    relative_diff_pct: Optional[float] = None
    within_tolerance: bool
    skipped_flows: list[str] = Field(default_factory=list)
    message: str


def _edge_mass_kg(edge: Edge, flow_densities: dict[str, float]) -> Optional[float]:
    try:
        if are_compatible(edge.unit, "kg"):
            return convert(edge.amount, edge.unit, "kg")
        density = flow_densities.get(edge.flow)
        if density is not None and are_compatible(edge.unit, "m3"):
            volume_m3 = convert(edge.amount, edge.unit, "m3")
            return volume_m3 * density
    except UnitError:
        return None
    return None


def _sum_inputs_kg(edges: list[Edge], flow_densities: dict[str, float]) -> tuple[float, list[str]]:
    total_kg = 0.0
    skipped: list[str] = []

    for edge in edges:
        if edge.flow in _NON_REACTIVE_COOLING_FLOWS:
            skipped.append(f"{edge.flow} (cooling utility)")
            continue
        mass = _edge_mass_kg(edge, flow_densities)
        if mass is not None:
            total_kg += mass
        else:
            skipped.append(f"{edge.flow} ({edge.unit})")

    return total_kg, skipped


def _sum_outputs_kg(edges: list[Edge], flow_densities: dict[str, float]) -> tuple[float, float, list[str]]:
    material_kg = 0.0
    combustion_kg = 0.0
    skipped: list[str] = []

    for edge in edges:
        mass = _edge_mass_kg(edge, flow_densities)
        if mass is None:
            skipped.append(f"{edge.flow} ({edge.unit})")
            continue
        if edge.kind == "emission" and edge.flow in _COMBUSTION_EMISSION_FLOWS:
            combustion_kg += mass
        else:
            material_kg += mass

    return material_kg, combustion_kg, skipped


def check_mass_balance(
    parsed: ParsedGraph,
    tolerance_pct: float = 5.0,
    flow_densities: Optional[dict[str, float]] = None,
) -> list[ProcessBalance]:
    """Check per-process material mass balance in kg against a relative percentage tolerance."""
    if flow_densities is None:
        from ecolens.data_io.library import load_flow_densities

        densities = load_flow_densities()
    else:
        densities = flow_densities
    results: list[ProcessBalance] = []

    for node in parsed.technosphere_nodes:
        if node.type != "process":
            continue

        mass_in_kg, skipped_in = _sum_inputs_kg(parsed.inputs_of(node.id), densities)
        mass_out_kg, emissions_out_kg, skipped_out = _sum_outputs_kg(parsed.outputs_of(node.id), densities)
        skipped = skipped_in + skipped_out

        if mass_in_kg == 0.0 and mass_out_kg == 0.0:
            continue

        diff_kg = abs(mass_in_kg - mass_out_kg)
        baseline = max(mass_in_kg, mass_out_kg)
        rel_pct = (diff_kg / baseline) * 100.0 if baseline > 0.0 else 0.0
        within = rel_pct <= tolerance_pct

        if within:
            message = f"{node.name}: mass balance ok (in {mass_in_kg:.2f} kg, out {mass_out_kg:.2f} kg)."
        else:
            message = (
                f"{node.name}: material mass balance off by {rel_pct:.1f}% "
                f"(in {mass_in_kg:.2f} kg, out {mass_out_kg:.2f} kg)."
            )

        results.append(
            ProcessBalance(
                node_id=node.id,
                node_name=node.name,
                mass_in_kg=round(mass_in_kg, 6),
                mass_out_kg=round(mass_out_kg, 6),
                emissions_out_kg=round(emissions_out_kg, 6),
                difference_kg=round(diff_kg, 6),
                relative_diff_pct=round(rel_pct, 2),
                within_tolerance=within,
                skipped_flows=skipped,
                message=message,
            )
        )

    return results
