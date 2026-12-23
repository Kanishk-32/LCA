from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, model_validator

from ecolens.config import (
    default_energy_balance_tolerance_pct,
    default_mass_balance_tolerance_pct,
    max_diagram_edges,
    max_diagram_nodes,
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


def _current_schema_version() -> int:
    """Read the project schema version without importing ``data_io`` at module load."""
    from ecolens.data_io.migrations import CURRENT_SCHEMA_VERSION

    return CURRENT_SCHEMA_VERSION


class ProjectDiagram(BaseModel):
    """Complete JSON representation of a flow diagram and study settings."""

    project: ProjectMetadata
    nodes: list[Node] = Field(default_factory=list)
    edges: list[Edge] = Field(default_factory=list)
    parameters: list[ParameterDef] = Field(default_factory=list)
    schema_version: int = Field(default_factory=_current_schema_version)

    @model_validator(mode="before")
    @classmethod
    def _apply_schema_migrations(cls, value: Any) -> Any:
        """Upgrade a saved project written by an older EcoLens release."""
        if isinstance(value, dict):
            from ecolens.data_io.migrations import migrate_project

            return migrate_project(value)
        return value

    @model_validator(mode="after")
    def _enforce_size_caps(self) -> "ProjectDiagram":
        """Reject diagrams larger than the operator's node/edge ceilings.

        The caps bound the work a single request can ask for and the memory a
        matrix build can take, so an oversized payload fails with a clear 422
        instead of stalling a worker.
        """
        max_nodes = max_diagram_nodes()
        max_edges = max_diagram_edges()
        if len(self.nodes) > max_nodes:
            raise ValueError(
                f"Diagram has {len(self.nodes)} nodes; the limit is {max_nodes} "
                "(ECOLENS_MAX_DIAGRAM_NODES)."
            )
        if len(self.edges) > max_edges:
            raise ValueError(
                f"Diagram has {len(self.edges)} edges; the limit is {max_edges} "
                "(ECOLENS_MAX_DIAGRAM_EDGES)."
            )
        return self
