from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field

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
    steps: int = Field(default=7, ge=2, le=25)


class MonteCarloRequest(BaseModel):
    diagram: ProjectDiagram
    iterations: int = Field(default=250, ge=10, le=2000)
    default_sd_pct: float = Field(default=10.0, ge=0.0, le=200.0)
    seed: Optional[int] = None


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
    production_unit: str = Field(default="kg", min_length=1)
