from __future__ import annotations

import json
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel

from ecolens.models import LifecycleStage, NodeType, ProjectDiagram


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
    """System boundary scope definition loaded from scopes.csv.

    ``loop_closure`` distinguishes a linear boundary from a closed-loop one that
    keeps end-of-life recovery steps but drops final disposal.
    """

    id: str
    name: str
    included_stages: list[LifecycleStage]
    loop_closure: Literal["open", "closed"] = "open"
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
    data_status: str = "unknown"  # "published" | "derived" | "synthetic" | "structural" | "unknown"
    is_demo: bool = False
    diagram: ProjectDiagram


def load_project_json(path: Path) -> ProjectDiagram:
    """Load, upgrade and validate a ProjectDiagram from a JSON file."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    return ProjectDiagram.model_validate(raw)


def save_project_json(diagram: ProjectDiagram, path: Path) -> None:
    """Serialize a ProjectDiagram to formatted JSON preserving 'from'/'to' keys."""
    payload = diagram.model_dump(by_alias=True, exclude_none=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
