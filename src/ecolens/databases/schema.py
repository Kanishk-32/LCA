from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from ecolens.config import default_method_id, default_product_system_depth


class DatabaseInfo(BaseModel):
    """Metadata and runtime availability status of a local or packed LCA database."""

    id: str
    name: str
    format: str  # "ecospold1" | "olca_jsonld" | "lcia_xlsx" | "zolca_derby" | "pack"
    source_file: str
    available: bool = True
    indexed: bool = False
    process_count: int = 0
    method_count: int = 0
    category_count: int = 0
    note: Optional[str] = None


class DbExchange(BaseModel):
    """Single technosphere or elementary exchange inside a unit process."""

    flow_name: str
    category: str = ""
    sub_category: str = ""
    unit: str
    amount: float
    is_input: bool
    is_elementary: bool
    location: Optional[str] = None
    uncertainty_type: Optional[int] = None
    sd95: Optional[float] = None
    pedigree: Optional[str] = None


class DbProcessSummary(BaseModel):
    """Searchable unit-process summary record."""

    db_id: str
    process_id: str
    name: str
    geography: str = ""
    category: str = ""
    sub_category: str = ""
    unit: str
    amount: float = 1.0


class DbProcessDetail(DbProcessSummary):
    """Full unit-process detail including exchanges, metadata, and optional benchmarks."""

    technology: str = ""
    included_processes: str = ""
    general_comment: str = ""
    time_period: str = ""
    exchanges: list[DbExchange] = Field(default_factory=list)
    benchmarks: dict[str, float] = Field(default_factory=dict)


class DbLciaCategoryInfo(BaseModel):
    """LCIA impact category metadata inside an ecoinvent / openLCA LCIA method."""

    id: str
    name: str
    unit: str
    factor_count: int = 0


class DbLciaMethodInfo(BaseModel):
    """LCIA method metadata (e.g. EF v3.1, ReCiPe 2016 Midpoint H)."""

    id: str
    db_id: str
    name: str
    categories: list[DbLciaCategoryInfo] = Field(default_factory=list)


class ProductSystemRequest(BaseModel):
    """Request to calculate a full recursive product system for a database process."""

    db_id: str
    process_id: str
    amount: float = Field(default=1.0, gt=0.0)
    unit: Optional[str] = None
    lcia_method_id: str
    max_depth: int = Field(default_factory=default_product_system_depth, ge=1, le=30)


class ProductSystemCategoryScore(BaseModel):
    """Solved impact result for one LCIA category."""

    category_id: str
    category_name: str
    unit: str
    total_impact: float
    benchmark_impact: Optional[float] = None


class ProductSystemContributor(BaseModel):
    """Top contributing unit process in the recursive product system."""

    process_id: str
    name: str
    geography: str
    scaling_factor: float
    unit: str
    impact: float
    share_pct: float


class ProductSystemFlowResult(BaseModel):
    """Aggregated elementary flow total and impact in the primary/first category."""

    flow_name: str
    compartment: str
    amount: float
    unit: str
    impact: float


class ProductSystemResult(BaseModel):
    """Complete openLCA-style product system calculation result."""

    db_id: str
    process_id: str
    process_name: str
    geography: str
    functional_unit_amount: float
    functional_unit: str
    lcia_method_id: str
    lcia_method_name: str
    linked_process_count: int
    residual_error: float
    category_scores: list[ProductSystemCategoryScore] = Field(default_factory=list)
    primary_category: Optional[str] = None
    top_processes: list[ProductSystemContributor] = Field(default_factory=list)
    top_elementary_flows: list[ProductSystemFlowResult] = Field(default_factory=list)
    benchmarks: dict[str, float] = Field(default_factory=dict)
    uncharacterized_flows: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ProcessToDiagramRequest(BaseModel):
    """Request to convert a database process (and optional upstream links) into a ProjectDiagram."""

    db_id: str
    process_id: str
    amount: float = Field(default=1.0, gt=0.0)
    upstream_depth: int = Field(default=1, ge=0, le=3)
    method: str = Field(default_factory=default_method_id)


class CustomExchangeInput(BaseModel):
    """Input or elementary emission exchange when creating a custom unit process."""

    flow_name: str = Field(min_length=1, max_length=300)
    category: str = ""
    sub_category: str = ""
    unit: str = Field(default="kg", min_length=1, max_length=60)
    amount: float = Field(gt=0.0)
    is_input: bool = True
    is_elementary: bool = False
    location: Optional[str] = None


class CreateCustomProcessRequest(BaseModel):
    """Request payload to create and persist a custom unit process in the database store."""

    name: str = Field(min_length=1, max_length=300)
    db_id: str = "custom_processes"
    geography: str = "GLO"
    category: str = "Custom Processes"
    sub_category: str = ""
    unit: str = Field(default="kg", min_length=1, max_length=60)
    amount: float = Field(default=1.0, gt=0.0)
    technology: str = ""
    general_comment: str = ""
    time_period: str = ""
    exchanges: list[CustomExchangeInput] = Field(default_factory=list)


class DatabaseUploadRequest(BaseModel):
    """Base64-encoded .zip archive upload (openLCA JSON-LD or EcoSpold v1)."""

    filename: str = Field(min_length=1, max_length=255)
    content_base64: str = Field(min_length=4)


class DatabaseDownloadRequest(BaseModel):
    """Download and index a public .zip openLCA JSON-LD or EcoSpold v1 archive by HTTPS URL."""

    url: str = Field(min_length=8, max_length=1000)
    filename: Optional[str] = None


class PublicDatabaseCatalogEntry(BaseModel):
    """Curated open-access LCA database entry shown in the Explorer Download panel."""

    id: str
    name: str
    format: str
    region: str
    processes_hint: str
    url: str
    direct_zip: bool = False
    description: str = ""
