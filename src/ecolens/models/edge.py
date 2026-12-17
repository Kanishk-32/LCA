from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from ecolens.models.flow import FlowKind
from ecolens.models.parameters import EdgeUncertainty

DataType = Literal["measured", "calculated", "estimated", "generic"]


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
    data_type: Optional[DataType] = None
    license: Optional[str] = None
    notes: Optional[str] = None
    geography: Optional[str] = None
    technology: Optional[str] = None
    reference_year: Optional[str] = None
    basis: Optional[str] = None
    formula: Optional[str] = None
    allocation_factor: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    economic_value: Optional[float] = Field(default=None, ge=0.0)
    avoided: bool = False
    uncertainty: Optional[EdgeUncertainty] = None
