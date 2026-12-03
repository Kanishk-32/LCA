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
    difference_kg: float
    relative_diff_pct: Optional[float] = None
    within_tolerance: bool
    skipped_flows: list[str] = Field(default_factory=list)
    message: str


def _sum_mass_kg(edges: list[Edge]) -> tuple[float, list[str]]:
    total_kg = 0.0
    skipped: list[str] = []

    for edge in edges:
        try:
            if are_compatible(edge.unit, "kg"):
                total_kg += convert(edge.amount, edge.unit, "kg")
            else:
                skipped.append(f"{edge.flow} ({edge.unit})")
        except UnitError:
            skipped.append(f"{edge.flow} ({edge.unit})")

    return total_kg, skipped


def check_mass_balance(
    parsed: ParsedGraph,
    tolerance_pct: float = 5.0,
) -> list[ProcessBalance]:
    """Check per-process mass balance in kg against a relative percentage tolerance."""
    results: list[ProcessBalance] = []

    for node in parsed.technosphere_nodes:
        if node.type != "process":
            continue

        mass_in_kg, skipped_in = _sum_mass_kg(parsed.inputs_of(node.id))
        mass_out_kg, skipped_out = _sum_mass_kg(parsed.outputs_of(node.id))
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
                f"{node.name}: mass balance off by {rel_pct:.1f}% "
                f"(in {mass_in_kg:.2f} kg, out {mass_out_kg:.2f} kg)."
            )

        results.append(
            ProcessBalance(
                node_id=node.id,
                node_name=node.name,
                mass_in_kg=round(mass_in_kg, 6),
                mass_out_kg=round(mass_out_kg, 6),
                difference_kg=round(diff_kg, 6),
                relative_diff_pct=round(rel_pct, 2),
                within_tolerance=within,
                skipped_flows=skipped,
                message=message,
            )
        )

    return results
