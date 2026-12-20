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
    density_kg_per_m3: Optional[float] = None
    areal_density_kg_per_m2: Optional[float] = None
    ghg_category: Optional[str] = None
    balance_role: Optional[str] = None
    description: Optional[str] = None
    source: Optional[str] = None


class BackgroundLciFactor(BaseModel):
    """Per-unit cradle emission factor for a background supply flow."""

    flow_id: str
    flow_unit: str
    emission_flow: str
    emission_unit: str
    factor: float
    source: Optional[str] = None
