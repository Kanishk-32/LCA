from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

FlowKind = Literal["material", "energy", "emission"]


class FlowDefinition(BaseModel):
    """Canonical definition of a material, energy, or emission flow."""

    id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    kind: FlowKind
    default_unit: str = Field(..., min_length=1)
    description: Optional[str] = None
    source: Optional[str] = None
