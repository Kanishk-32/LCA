from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class ImpactMethod(BaseModel):
    """Characterization factors mapping emission flow IDs to impact units."""

    id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    category: str = Field(..., min_length=1)
    unit: str = Field(..., min_length=1)
    source: Optional[str] = None
    factors: dict[str, float] = Field(default_factory=dict)
    factor_units: dict[str, str] = Field(default_factory=dict)

    def get_factor(self, flow_id: str) -> float:
        """Return characterization factor for a flow ID, or 0.0 if uncharacterized."""
        return self.factors.get(flow_id, 0.0)

    def get_factor_unit(self, flow_id: str) -> Optional[str]:
        """Return expected reference unit for a flow's characterization factor, if declared."""
        return self.factor_units.get(flow_id)
