from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from ecolens.models.edge import Edge
from ecolens.models.node import Node


class FunctionalUnit(BaseModel):
    """Target product node and quantity that scales the LCA calculation."""

    node: str = Field(..., min_length=1)
    amount: float = Field(..., gt=0.0)
    unit: str = Field(..., min_length=1)


class ProjectMetadata(BaseModel):
    """Top-level metadata for an EcoLens project."""

    name: str = Field(..., min_length=1)
    functional_unit: FunctionalUnit
    method: str = Field(..., min_length=1)
    scope: Optional[str] = None
    description: Optional[str] = None


class ProjectDiagram(BaseModel):
    """Complete JSON representation of a flow diagram and study settings."""

    project: ProjectMetadata
    nodes: list[Node] = Field(default_factory=list)
    edges: list[Edge] = Field(default_factory=list)
