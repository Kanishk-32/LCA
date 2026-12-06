from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

NodeType = Literal[
    "source",
    "process",
    "transport",
    "product",
    "environment",
    "waste",
    "boundary",
]

DataQuality = Literal["generic", "site_specific"]
LifecycleStage = Literal["cradle", "gate", "use", "grave"]
GhgScope = Literal["scope_1", "scope_2", "scope_3"]
AllocationMethod = Literal["none", "mass", "energy", "economic"]


class Node(BaseModel):
    """A visual block on the flow canvas representing a step or boundary."""

    id: str = Field(..., min_length=1)
    type: NodeType
    name: str = Field(..., min_length=1)
    x: float = 0.0
    y: float = 0.0
    width: Optional[float] = Field(default=None, gt=0.0)
    height: Optional[float] = Field(default=None, gt=0.0)
    stage: Optional[LifecycleStage] = None
    ghg_scope: Optional[GhgScope] = None
    source: Optional[str] = None
    notes: Optional[str] = None
    reference_amount: Optional[float] = Field(default=None, gt=0.0)
    reference_unit: Optional[str] = None
    data_quality: DataQuality = "generic"
    allocation_method: AllocationMethod = "none"
    sub_diagram: Optional[dict[str, Any]] = None
