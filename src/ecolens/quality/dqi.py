from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from ecolens.config import default_dqi_score, default_uncertainty_sd95


class DataQualityScore(BaseModel):
    """ISO / EcoSpold 5-indicator Data Quality Rating (1 = best, 5 = poorest)."""

    reliability: int = Field(default_factory=default_dqi_score, ge=1, le=5)
    completeness: int = Field(default_factory=default_dqi_score, ge=1, le=5)
    temporal: int = Field(default_factory=default_dqi_score, ge=1, le=5)
    geographical: int = Field(default_factory=default_dqi_score, ge=1, le=5)
    technological: int = Field(default_factory=default_dqi_score, ge=1, le=5)
    basic_uncertainty_sd95: float = Field(
        default_factory=default_uncertainty_sd95, ge=1.0, le=10.0
    )
    flow_label: Optional[str] = None

    @property
    def mean_score(self) -> float:
        return (
            self.reliability
            + self.completeness
            + self.temporal
            + self.geographical
            + self.technological
        ) / 5.0
