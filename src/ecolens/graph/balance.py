from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from ecolens.graph.parser import ParsedGraph
from ecolens.models import Edge
from ecolens.units import UnitError, are_compatible, convert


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


def _edge_mass_kg(
    edge: Edge,
    flow_densities: dict[str, float],
    areal_densities: Optional[dict[str, float]] = None,
) -> Optional[float]:
    try:
        if are_compatible(edge.unit, "kg"):
            return convert(edge.amount, edge.unit, "kg")
        density = flow_densities.get(edge.flow)
        if density is not None and are_compatible(edge.unit, "m3"):
            volume_m3 = convert(edge.amount, edge.unit, "m3")
            return volume_m3 * density
        areal = (areal_densities or {}).get(edge.flow)
        if areal is not None and are_compatible(edge.unit, "m2"):
            area_m2 = convert(edge.amount, edge.unit, "m2")
            return area_m2 * areal
    except UnitError:
        return None
    return None


def _sum_inputs_kg(
    edges: list[Edge],
    flow_densities: dict[str, float],
    flow_roles: dict[str, str],
    areal_densities: Optional[dict[str, float]] = None,
) -> tuple[float, list[str]]:
    total_kg = 0.0
    skipped: list[str] = []

    for edge in edges:
        if edge.avoided:
            skipped.append(f"{edge.flow} (avoided credit)")
            continue
        role = flow_roles.get(edge.flow)
        if role == "cooling_utility":
            skipped.append(f"{edge.flow} (cooling utility)")
            continue
        if role == "heat":
            # Steam and other heat carriers are recirculated working fluids: their
            # enthalpy, not their mass, crosses the process boundary. Counting the
            # steam mass would swamp a material closure check.
            skipped.append(f"{edge.flow} (heat carrier)")
            continue
        mass = _edge_mass_kg(edge, flow_densities, areal_densities)
        if mass is not None:
            total_kg += mass
        else:
            skipped.append(f"{edge.flow} ({edge.unit})")

    return total_kg, skipped


def _sum_outputs_kg(
    edges: list[Edge],
    flow_densities: dict[str, float],
    flow_roles: dict[str, str],
    areal_densities: Optional[dict[str, float]] = None,
) -> tuple[float, float, list[str]]:
    """Return (material_kg, emission_kg, skipped) for a node's outgoing flows.

    Emissions are returned separately so the report can show how much of the
    outgoing mass left as an emission rather than as product.
    """
    material_kg = 0.0
    emission_kg = 0.0
    skipped: list[str] = []

    for edge in edges:
        mass = _edge_mass_kg(edge, flow_densities, areal_densities)
        if mass is None:
            skipped.append(f"{edge.flow} ({edge.unit})")
            continue
        if edge.kind == "emission":
            emission_kg += mass
        else:
            material_kg += mass

    return material_kg, emission_kg, skipped


def check_mass_balance(
    parsed: ParsedGraph,
    tolerance_pct: Optional[float] = None,
    flow_densities: Optional[dict[str, float]] = None,
    flow_roles: Optional[dict[str, str]] = None,
    areal_densities: Optional[dict[str, float]] = None,
) -> list[ProcessBalance]:
    """Check per-process material mass balance in kg against a relative percentage tolerance."""
    from ecolens.data_io.library import (
        load_flow_areal_densities,
        load_flow_balance_roles,
        load_flow_densities,
    )

    tol = (
        tolerance_pct
        if tolerance_pct is not None
        else parsed.diagram.project.mass_balance_tolerance_pct
    )
    densities = flow_densities if flow_densities is not None else load_flow_densities()
    areal = areal_densities if areal_densities is not None else load_flow_areal_densities()
    roles = flow_roles if flow_roles is not None else load_flow_balance_roles()
    results: list[ProcessBalance] = []

    for node in parsed.technosphere_nodes:
        if node.type != "process":
            continue

        mass_in_kg, skipped_in = _sum_inputs_kg(
            parsed.inputs_of(node.id), densities, roles, areal
        )
        material_out_kg, emissions_out_kg, skipped_out = _sum_outputs_kg(
            parsed.outputs_of(node.id), densities, roles, areal
        )
        skipped = skipped_in + skipped_out
        # Placeholder structural blueprints omit combustion air/fuel inputs, so only
        # include emissions in closure mass for non-structural diagrams.
        mass_out_kg = (
            material_out_kg + emissions_out_kg
            if parsed.diagram.project.data_status != "structural"
            else material_out_kg
        )

        # Unit-referenced nodes (e.g. linked database sub-processes) specify inputs per reference_amount
        # while downstream edges carry the total demanded mass; scale inputs to match output basis.
        if (
            node.reference_amount is not None
            and node.reference_unit
            and mass_in_kg > 0.0
            and material_out_kg > 0.0
        ):
            try:
                if are_compatible(node.reference_unit, "kg"):
                    ref_kg = convert(node.reference_amount, node.reference_unit, "kg")
                    if ref_kg > 0.0:
                        scale = material_out_kg / ref_kg
                        mass_in_kg *= scale
            except UnitError:
                pass

        if mass_in_kg == 0.0 and mass_out_kg == 0.0:
            continue

        diff_kg = abs(mass_in_kg - mass_out_kg)
        baseline = max(mass_in_kg, mass_out_kg)
        rel_pct = (diff_kg / baseline) * 100.0 if baseline > 0.0 else 0.0
        within = rel_pct <= tol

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


class EnergyBalance(BaseModel):
    """Thermal energy balance summary (MJ basis) for a single process node."""

    node_id: str
    node_name: str
    energy_in_mj: float
    energy_out_mj: float
    difference_mj: float
    relative_diff_pct: Optional[float] = None
    within_tolerance: bool
    waste_heat_untracked: bool = False
    heat_input_untracked: bool = False
    message: str


def _sum_heat_mj(edges: list[Edge], flow_roles: dict[str, str]) -> float:
    """Sum thermal carrier flows (``balance_role == "heat"``) in MJ.

    Electricity is an energy carrier, not heat: matching a process's kWh electricity
    input against a same-sized MJ ``waste_heat`` emission silently assumes a 100 %
    electricity-to-heat conversion. Only flows explicitly marked as heat carriers in
    ``data/starter/flows.csv`` take part in the thermal balance.
    """
    total_mj = 0.0
    for edge in edges:
        if edge.avoided:
            continue
        if flow_roles.get(edge.flow) != "heat":
            continue
        try:
            if are_compatible(edge.unit, "MJ"):
                total_mj += convert(edge.amount, edge.unit, "MJ")
        except UnitError:
            continue
    return total_mj


def check_energy_balance(
    parsed: ParsedGraph,
    tolerance_pct: Optional[float] = None,
    flow_roles: Optional[dict[str, str]] = None,
) -> list[EnergyBalance]:
    """Check per-process thermal energy conservation in MJ for heat carrier flows."""
    from ecolens.data_io.library import load_flow_balance_roles

    tol = (
        tolerance_pct
        if tolerance_pct is not None
        else parsed.diagram.project.energy_balance_tolerance_pct
    )
    roles = flow_roles if flow_roles is not None else load_flow_balance_roles()
    results: list[EnergyBalance] = []

    for node in parsed.technosphere_nodes:
        if node.type != "process":
            continue

        e_in = _sum_heat_mj(parsed.inputs_of(node.id), roles)
        e_out = _sum_heat_mj(parsed.outputs_of(node.id), roles)
        if e_in == 0.0 and e_out == 0.0:
            continue

        if e_in == 0.0 and e_out > 0.0:
            results.append(
                EnergyBalance(
                    node_id=node.id,
                    node_name=node.name,
                    energy_in_mj=0.0,
                    energy_out_mj=round(e_out, 6),
                    difference_mj=round(e_out, 6),
                    relative_diff_pct=None,
                    within_tolerance=True,
                    waste_heat_untracked=False,
                    heat_input_untracked=True,
                    message=(
                        f"{node.name}: {e_out:.2f} MJ thermal output (heat input not tracked; "
                        "electricity and fuel carriers are excluded from the thermal balance)."
                    ),
                )
            )
            continue

        if node.reference_amount is not None and node.reference_unit and e_in > 0.0 and e_out > 0.0:
            try:
                if are_compatible(node.reference_unit, "MJ"):
                    ref_mj = convert(node.reference_amount, node.reference_unit, "MJ")
                    if ref_mj > 0.0:
                        e_in *= e_out / ref_mj
            except UnitError:
                pass

        if e_in > 0.0 and e_out == 0.0:
            results.append(
                EnergyBalance(
                    node_id=node.id,
                    node_name=node.name,
                    energy_in_mj=round(e_in, 6),
                    energy_out_mj=0.0,
                    difference_mj=round(e_in, 6),
                    relative_diff_pct=None,
                    within_tolerance=True,
                    waste_heat_untracked=True,
                    message=f"{node.name}: {e_in:.2f} MJ heat input (waste heat output not explicitly tracked).",
                )
            )
            continue

        diff = abs(e_in - e_out)
        baseline = max(e_in, e_out)
        rel_pct = (diff / baseline) * 100.0 if baseline > 0.0 else 0.0
        within = rel_pct <= tol
        msg = (
            f"{node.name}: energy balance ok (in {e_in:.2f} MJ, out {e_out:.2f} MJ)."
            if within
            else f"{node.name}: energy balance off by {rel_pct:.1f}% (in {e_in:.2f} MJ, out {e_out:.2f} MJ)."
        )
        results.append(
            EnergyBalance(
                node_id=node.id,
                node_name=node.name,
                energy_in_mj=round(e_in, 6),
                energy_out_mj=round(e_out, 6),
                difference_mj=round(diff, 6),
                relative_diff_pct=round(rel_pct, 2),
                within_tolerance=within,
                waste_heat_untracked=False,
                message=msg,
            )
        )

    return results
