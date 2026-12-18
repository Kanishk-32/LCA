from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

from ecolens.config import (
    default_energy_balance_tolerance_pct,
    default_mass_balance_tolerance_pct,
)
from ecolens.models.edge import Edge
from ecolens.models.node import Node
from ecolens.models.parameters import ParameterDef


class FunctionalUnit(BaseModel):
    """Target product node and quantity that scales the LCA calculation."""

    node: str = Field(..., min_length=1)
    amount: float = Field(..., gt=0.0)
    unit: str = Field(..., min_length=1)


class ProjectMetadata(BaseModel):
    """Top-level metadata and ISO 14040/14044 goal & scope configuration."""

    name: str = Field(..., min_length=1)
    functional_unit: FunctionalUnit
    method: str = Field(..., min_length=1)
    scope: Optional[str] = None
    description: Optional[str] = None
    grid_region: Optional[str] = None
    custom_grid_co2_per_mwh: Optional[float] = Field(default=None, ge=0.0)
    custom_grid_source: Optional[str] = None
    data_status: Optional[Literal["published", "derived", "synthetic", "structural", "unknown"]] = None
    mass_balance_tolerance_pct: float = Field(
        default_factory=default_mass_balance_tolerance_pct, ge=0.0, le=100.0
    )
    energy_balance_tolerance_pct: float = Field(
        default_factory=default_energy_balance_tolerance_pct, ge=0.0, le=100.0
    )

    # ISO 14040/14044 Goal, Scope & Interpretation metadata
    intended_application: Optional[str] = None
    reasons_for_study: Optional[str] = None
    intended_audience: Optional[str] = None
    comparative_assertion: bool = False
    critical_review_type: Optional[str] = None
    cut_off_criteria: Optional[str] = None
    assumptions_limitations: Optional[str] = None
    conclusions_recommendations: Optional[str] = None
    electricity_accounting: Optional[Literal["location_based", "market_based"]] = None
    renewable_contract_evidence: Optional[str] = None

    # Optional LCIA Normalization (N_j), Weighting (W_j), and Grouping vectors by method_id
    normalization_factors: dict[str, float] = Field(default_factory=dict)
    weighting_factors: dict[str, float] = Field(default_factory=dict)
    grouping_labels: dict[str, str] = Field(default_factory=dict)


class ProjectDiagram(BaseModel):
    """Complete JSON representation of a flow diagram and study settings."""

    project: ProjectMetadata
    nodes: list[Node] = Field(default_factory=list)
    edges: list[Edge] = Field(default_factory=list)
    parameters: list[ParameterDef] = Field(default_factory=list)
