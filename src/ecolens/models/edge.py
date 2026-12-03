from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from ecolens.models.flow import FlowKind


class Edge(BaseModel):
    """A directed material, energy, or emission flow between two nodes."""

    model_config = ConfigDict(populate_by_name=True)

    id: Optional[str] = None
    source_node: str = Field(..., alias="from", min_length=1)
    target_node: str = Field(..., alias="to", min_length=1)
    flow: str = Field(..., min_length=1)
    kind: FlowKind
    amount: float = Field(..., ge=0.0)
    unit: str = Field(..., min_length=1)
    source: Optional[str] = None
    notes: Optional[str] = None
