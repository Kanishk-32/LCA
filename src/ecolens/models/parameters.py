from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator

from ecolens.config import default_uncertainty_sd_pct
from ecolens.models.dqi import DataQualityScore

DistributionKind = Literal["normal", "lognormal", "uniform", "triangular"]


class ParameterDef(BaseModel):
    """Named model parameter used in flow formulas and sensitivity sweeps."""

    name: str = Field(..., pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")
    value: float
    unit: Optional[str] = None
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    description: Optional[str] = None

    @model_validator(mode="after")
    def _check_bounds(self) -> ParameterDef:
        if (
            self.min_value is not None
            and self.max_value is not None
            and self.min_value > self.max_value
        ):
            raise ValueError(
                f"min_value ({self.min_value}) must be <= max_value ({self.max_value})."
            )
        return self


class EdgeUncertainty(BaseModel):
    """Probability distribution parameters for Monte Carlo flow sampling.

    ``sd_pct`` is the relative standard deviation (coefficient of variation) in
    percent, not a 95th-percentile GSD factor: a lognormal sample uses
    ``sigma_ln = sqrt(ln(1 + (sd_pct/100)^2))`` with the mean kept at the flow
    amount.
    """

    distribution: DistributionKind = "lognormal"
    sd_pct: Optional[float] = Field(
        default_factory=default_uncertainty_sd_pct, ge=0.0, le=200.0
    )
    min_amount: Optional[float] = Field(default=None, ge=0.0)
    max_amount: Optional[float] = Field(default=None, ge=0.0)
    dqi: Optional[DataQualityScore] = None

    @model_validator(mode="after")
    def _check_bounds(self) -> EdgeUncertainty:
        if (
            self.min_amount is not None
            and self.max_amount is not None
            and self.min_amount > self.max_amount
        ):
            raise ValueError(
                f"min_amount ({self.min_amount}) must be <= max_amount ({self.max_amount})."
            )
        return self
