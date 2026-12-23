from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator

from ecolens.config import (
    default_mc_iterations,
    default_sensitivity_steps,
    default_unit,
    default_uncertainty_sd_pct,
    max_mc_iterations,
    max_sensitivity_steps,
    min_mc_iterations,
)
from ecolens.engine import CalculationResult
from ecolens.graph import ValidationReport
from ecolens.models import ProjectDiagram
from ecolens.provenance import ResultStamp


class CompareRequest(BaseModel):
    """Request body for comparing two project scenarios."""

    baseline: ProjectDiagram
    alternative: ProjectDiagram
    grid_region: Optional[str] = None


class CalculateResponse(BaseModel):
    """Response payload for POST /api/calculate."""

    validation: ValidationReport
    result: CalculationResult
    data_notice: str
    grid_region: Optional[str] = None
    available_grid_regions: list[str] = Field(default_factory=list)
    stamp: Optional[ResultStamp] = None


class SensitivityRequest(BaseModel):
    diagram: ProjectDiagram
    param_names: Optional[list[str]] = None
    steps: int = Field(default_factory=default_sensitivity_steps, ge=2, le=25)

    @field_validator("steps")
    @classmethod
    def _validate_steps(cls, value: int) -> int:
        ceiling = max_sensitivity_steps()
        if value > ceiling:
            raise ValueError(f"steps must be {ceiling} or fewer (ECOLENS_SENSITIVITY_MAX_STEPS)")
        return value


class MonteCarloRequest(BaseModel):
    """Request body for POST /api/monte-carlo.

    The iteration bounds follow ``ECOLENS_MC_MIN_ITERATIONS`` /
    ``ECOLENS_MC_MAX_ITERATIONS`` so an operator who raises the cap does not
    have to edit the schema.
    """

    diagram: ProjectDiagram
    iterations: int = Field(default_factory=default_mc_iterations)
    default_sd_pct: float = Field(
        default_factory=default_uncertainty_sd_pct, ge=0.0, le=200.0
    )
    seed: Optional[int] = None

    @field_validator("iterations")
    @classmethod
    def _validate_iterations(cls, value: int) -> int:
        lo = min_mc_iterations()
        hi = max_mc_iterations()
        if not (lo <= value <= hi):
            raise ValueError(f"iterations must be between {lo} and {hi}")
        return value


class TabularImportRequest(BaseModel):
    filename: str = Field(..., min_length=1)
    content_base64: Optional[str] = None
    text: Optional[str] = None
    diagram: Optional[ProjectDiagram] = None


class ParameterImportRequest(BaseModel):
    filename: str = Field(..., min_length=1)
    content_base64: Optional[str] = None
    text: Optional[str] = None
    diagram: ProjectDiagram


class ParameterImportResponse(BaseModel):
    diagram: ProjectDiagram
    parameters_read: int
    parameters_updated: int
    parameters_added: int
    warnings: list[str] = Field(default_factory=list)


class CsvExportRequest(BaseModel):
    diagram: ProjectDiagram
    calculation: dict[str, Any]


class InfrastructureAmortizationRequest(BaseModel):
    facilities: float = Field(default=1.0, gt=0.0)
    annual_production: float = Field(..., gt=0.0)
    lifetime_years: float = Field(..., gt=0.0)
    production_unit: str = Field(default_factory=default_unit, min_length=1)


class PvGenerationRequest(BaseModel):
    irradiation_kwh_m2_yr: float = Field(..., gt=0.0)
    module_area_m2: float = Field(..., gt=0.0)
    module_efficiency: float = Field(..., gt=0.0, le=1.0)
    active_area_factor: float = Field(..., gt=0.0, le=1.0)
    performance_ratio: float = Field(..., gt=0.0, le=1.0)
    lifetime_years: float = Field(..., gt=0.0)
    degradation_pct_per_yr: float = Field(default=0.0, ge=0.0, lt=10.0)
    cradle_to_gate_gwp_kg_co2e: Optional[float] = None


class FreightCalculationRequest(BaseModel):
    distance_km: float = Field(..., ge=0.0)
    emission_factor: float = Field(..., ge=0.0)
    basis: str = "tonne_km"
    mass_tonnes: Optional[float] = Field(default=None, gt=0.0)
    mode: str = "road_truck"
    direction: str = "outbound"
    origin: str = ""
    destination: str = ""
    includes_packaging: bool = True
    load_factor: float = Field(default=1.0, gt=0.0, le=1.0)
    empty_return_factor: float = Field(default=1.0, ge=1.0, le=2.0)
    is_estimate: bool = False
