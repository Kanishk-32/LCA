from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field

from ecolens.engine import CalculationResult
from ecolens.graph import ValidationReport
from ecolens.models import LifecycleStage, NodeType, ProjectDiagram
from ecolens.provenance import ResultStamp


class LibraryProcessItem(BaseModel):
    """Starter process or building block entry from processes.csv."""

    id: str
    name: str
    node_type: NodeType
    default_unit: str
    category: str
    default_stage: Optional[LifecycleStage] = None
    description: Optional[str] = None
    source: Optional[str] = None


class ScopeItem(BaseModel):
    """System boundary scope definition loaded from scopes.csv."""

    id: str
    name: str
    included_stages: list[LifecycleStage]
    description: Optional[str] = None


class UnitItem(BaseModel):
    """Supported unit metadata entry from units.csv."""

    symbol: str
    name: str
    dimension: str
    base_unit: str


class TemplateEntry(BaseModel):
    """Project template metadata and diagram payload."""

    id: str
    name: str
    description: Optional[str] = None
    diagram: ProjectDiagram


class CompareRequest(BaseModel):
    """Request body for comparing two project scenarios."""

    baseline: ProjectDiagram
    alternative: ProjectDiagram
    grid_region: str = "global_fossil"


class CalculateResponse(BaseModel):
    """Response payload for POST /api/calculate."""

    validation: ValidationReport
    result: CalculationResult
    data_notice: str
    grid_region: str = "global_fossil"
    available_grid_regions: list[str] = Field(default_factory=list)
    stamp: Optional[ResultStamp] = None


def load_project_json(path: Path) -> ProjectDiagram:
    """Load and validate a ProjectDiagram from a JSON file."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    return ProjectDiagram.model_validate(raw)


def save_project_json(diagram: ProjectDiagram, path: Path) -> None:
    """Serialize a ProjectDiagram to formatted JSON preserving 'from'/'to' keys."""
    payload = diagram.model_dump(by_alias=True, exclude_none=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
