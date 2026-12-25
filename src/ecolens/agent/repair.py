"""Lossless normalization only. Physical changes belong in an explicit model edit."""
from __future__ import annotations

from ecolens.agent.schemas import StepLog
from ecolens.api.services import resolve_method_and_region
from ecolens.graph import ValidationReport, validate_diagram
from ecolens.models import ProjectDiagram

_UNIT_FIXES = {
    "kilogram": "kg", "kilograms": "kg", "kgs": "kg", "tonne": "t", "tonnes": "t",
    "metric ton": "t", "litre": "L", "litres": "L", "liter": "L", "liters": "L",
    "units": "item", "unit": "item", "pieces": "item", "pcs": "item",
}


def repair_diagram(
    diagram: ProjectDiagram, *, max_passes: int = 5,
) -> tuple[ProjectDiagram, ValidationReport, list[StepLog]]:
    """Normalize unambiguous synonyms, never invent quantities, links, units or evidence."""
    current = diagram.model_copy(deep=True)
    logs: list[StepLog] = []
    if max_passes > 0:
        for edge in current.edges:
            unit = _UNIT_FIXES.get(edge.unit.strip().lower())
            if unit:
                logs.append(StepLog(step="repair_unit", summary=f"{edge.flow}: {edge.unit} → {unit} (alias)."))
                edge.unit = unit
    scoped, method, *_ = resolve_method_and_region(current)
    report = validate_diagram(scoped, method=method)
    if not report.valid:
        logs.append(StepLog(step="review_required", summary="Model needs review. No physical values were guessed."))
    return current, report, logs
