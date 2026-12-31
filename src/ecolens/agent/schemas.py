from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from ecolens.config import default_grid_region, default_method_id, default_scope_id
from ecolens.models import ProjectDiagram

DataMode = Literal["hybrid", "no_database"]
AgentPhase = Literal["intent", "chat", "clarify", "plan", "scope", "questions", "structure", "verify", "result"]
TurnAction = Literal[
    "start",
    "chat",
    "clarify",
    "set_data_mode",
    "approve_plan",
    "edit_plan",
    "confirm_scope",
    "answer",
    "skip_default",
    "answer_batch",
    "modify_structure",
    "change_answer",
    "rebuild",
    "recheck_user_diagram",
    "calculate",
    "accept_candidate",
    "clone_scenario",
    "measure_next",
]
QuestionType = Literal["number", "choice", "multi", "text", "range"]
UnsurePolicy = Literal["use_default", "ask_followup", "block"]
ProvenanceOrigin = Literal["user", "database", "calculated", "starter", "assumption", "gap"]
EffectLevel = Literal["high", "medium", "low"]
ConfidenceGrade = Literal["A", "B", "C", "Blocked"]


class QuestionChoice(BaseModel):
    """Selectable option inside a choice/multi question card."""

    id: str = Field(..., min_length=1)
    label: str = Field(..., min_length=1)
    hint: str = ""


class QuestionDefault(BaseModel):
    """Documented default value for a question with provenance source."""

    value: Any
    unit: Optional[str] = None
    source: str = ""


class ValidRange(BaseModel):
    """Numeric sanity bounds checked softly or strictly against user answers."""

    min: Optional[float] = None
    max: Optional[float] = None
    soft: bool = True


class Question(BaseModel):
    """Single plain-language clarifying question generated for a pipeline."""

    id: str = Field(..., min_length=1)
    text: str = Field(..., min_length=1)
    term: Optional[str] = None
    why: str = ""
    type: QuestionType = "number"
    unit_options: list[str] = Field(default_factory=list)
    default: Optional[QuestionDefault] = None
    choices: list[QuestionChoice] = Field(default_factory=list)
    valid_range: Optional[ValidRange] = None
    required: bool = True
    impact_rank: int = Field(default=5, ge=1, le=20)
    affects: list[str] = Field(default_factory=list)
    unsure_policy: UnsurePolicy = "use_default"
    visible_if: dict[str, list[str]] = Field(default_factory=dict)


class PipelineStage(BaseModel):
    """Single stage inside a first-principles proposed lifecycle pipeline."""

    id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    node_type: Literal["source", "process", "transport", "waste", "product", "environment"] = "process"
    stage: Literal["cradle", "gate", "use", "grave"] = "gate"
    ghg_scope: Optional[Literal["scope_1", "scope_2", "scope_3"]] = None
    default_flows: list[str] = Field(default_factory=list)
    notes: str = ""


class PipelinePlan(BaseModel):
    """Editable multi-stage lifecycle plan proposed before/without requiring database lookups."""

    title: str
    product_name: str
    blueprint_id: str = Field(default_factory=default_scope_id)
    stages: list[PipelineStage] = Field(default_factory=list)
    approved: bool = False
    rationale: str = ""


class PlanEdit(BaseModel):
    """Plan modification submitted via UI card or chat command."""

    operation: Literal["add_stage", "remove_stage", "rename_stage", "replace_stages"]
    stage_id: Optional[str] = None
    stage: Optional[PipelineStage] = None
    new_name: Optional[str] = None
    stages: Optional[list[PipelineStage]] = None


class PlaybookParameter(BaseModel):
    """Documented numeric parameter defined inside an archetype or specialized playbook."""

    name: str = Field(..., pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")
    value: float
    min: Optional[float] = None
    max: Optional[float] = None
    unit: str = ""
    source: str = Field(..., min_length=1)
    data_status: Optional[Literal["derived", "assumption", "literature"]] = None
    description: str = ""


class DbSeedRule(BaseModel):
    """Database search hints used when data_mode permits optional DB linking/cross-checks."""

    role: str
    queries: list[str] = Field(default_factory=list)
    prefer: dict[str, Any] = Field(default_factory=dict)


class SanityBand(BaseModel):
    """Plausibility range with documented physical/literature basis."""

    category: str = "climate_change"
    unit: str
    min: float
    max: float
    basis: str = Field(..., min_length=1)


class CrossCheckSpec(BaseModel):
    """Cross-check rule comparing diagram result vs database product-system solve."""

    db_role: str
    tolerance_pct: float = Field(default=25.0, ge=1.0, le=500.0)


class StructureNodeTemplate(BaseModel):
    """Node blueprint inside an archetype/playbook template."""

    id: str
    type: Literal["source", "process", "transport", "product", "environment", "waste"]
    name: str
    stage: Literal["cradle", "gate", "use", "grave"] = "gate"
    ghg_scope: Optional[Literal["scope_1", "scope_2", "scope_3"]] = None
    data_quality: Literal["generic", "site_specific"] = "generic"
    allocation_method: Literal["none", "mass", "energy", "economic"] = "none"
    notes: str = ""
    source: str = ""
    include_if_scopes: list[str] = Field(default_factory=list)
    include_if_params: dict[str, list[Any]] = Field(default_factory=dict)


class StructureEdgeTemplate(BaseModel):
    """Parameterized edge blueprint inside an archetype/playbook template."""

    from_node: str = Field(..., alias="from")
    to_node: str = Field(..., alias="to")
    flow: str
    kind: Literal["material", "energy", "emission"] = "material"
    amount: float = 1.0
    unit: str = "kg"
    formula: Optional[str] = None
    avoided: bool = False
    source: str = ""
    data_type: Literal["measured", "calculated", "estimated", "generic"] = "generic"
    notes: str = ""
    include_if_scopes: list[str] = Field(default_factory=list)
    include_if_params: dict[str, list[Any]] = Field(default_factory=dict)

    model_config = {"populate_by_name": True}


class StructureTemplate(BaseModel):
    """Nodes and edges defining a domain structure."""

    nodes: list[StructureNodeTemplate] = Field(default_factory=list)
    edges: list[StructureEdgeTemplate] = Field(default_factory=list)


class ArchetypeDefaults(BaseModel):
    """Default functional unit, boundary scope, impact method, and grid region."""

    functional_unit_amount: float = 1.0
    functional_unit_unit: str = "kg"
    functional_unit_product: str = "product output"
    scope: str = Field(default_factory=default_scope_id)
    method: str = Field(default_factory=default_method_id)
    headline_category: str = "climate_change"
    grid_region: str = Field(default_factory=lambda: default_grid_region() or "global_average")


class ArchetypeSpec(BaseModel):
    """Universal domain lifecycle archetype (loads from data/agent/archetypes/*.json)."""

    id: str = Field(..., min_length=1)
    version: int = 1
    title: str = Field(..., min_length=1)
    description: str = ""
    blueprint_id: str = Field(default_factory=default_scope_id)
    triggers: list[str] = Field(default_factory=list)
    defaults: ArchetypeDefaults = Field(default_factory=ArchetypeDefaults)
    default_stages: list[PipelineStage] = Field(default_factory=list)
    parameters: list[PlaybookParameter] = Field(default_factory=list)
    questions: list[Question] = Field(default_factory=list)
    db_seeds: list[DbSeedRule] = Field(default_factory=list)
    advice: list[str] = Field(default_factory=list)


class PlaybookSpec(BaseModel):
    """Specialized engineering scenario playbook (loads from data/agent/playbooks/*.json)."""

    id: str = Field(..., min_length=1)
    version: int = 1
    title: str = Field(..., min_length=1)
    archetype_id: str = "manufacturing_product"
    triggers: list[str] = Field(default_factory=list)
    defaults: ArchetypeDefaults = Field(default_factory=ArchetypeDefaults)
    parameters: list[PlaybookParameter] = Field(default_factory=list)
    questions: list[Question] = Field(default_factory=list)
    default_stages: list[PipelineStage] = Field(default_factory=list)
    structure: StructureTemplate = Field(default_factory=StructureTemplate)
    db_seeds: list[DbSeedRule] = Field(default_factory=list)
    sanity_bands: list[SanityBand] = Field(default_factory=list)
    crosscheck: Optional[CrossCheckSpec] = None
    advice: list[str] = Field(default_factory=list)


class GoalDraft(BaseModel):
    """Plain-language study goal mapped onto ISO 14040/44 metadata."""

    intended_application: str = "Internal hotspot screening and process modeling"
    audience: str = "Engineering and sustainability team"
    reasons_for_study: str = ""
    comparative: bool = False


class FunctionalUnitDraft(BaseModel):
    """Functional unit specification inside an AgentSession."""

    amount: float = Field(default=1.0, gt=0.0)
    unit: str = "kg"
    product: str = "product"


class BoundaryDraft(BaseModel):
    """System boundary and calculation configuration."""

    scope: str = Field(default_factory=default_scope_id)
    region: str = Field(default_factory=lambda: default_grid_region() or "global_average")
    method: str = Field(default_factory=default_method_id)
    headline_category: str = "climate_change"


class Answer(BaseModel):
    """Recorded user or default answer to a question."""

    qid: str
    value: Any
    unit: Optional[str] = None
    origin: Literal["user", "default", "unsure"] = "user"
    evidence: str = Field(default="", max_length=300)
    measured: bool = False
    ts: str = ""


class Assumption(BaseModel):
    """Audited assumption recorded in the session ledger."""

    id: str
    text: str
    value: Any
    unit: str = ""
    why: str = ""
    source: str
    effect: EffectLevel = "medium"


class ResolvedFlow(BaseModel):
    """Flow quantity resolution provenance entry."""

    flow: str
    amount: float
    unit: str
    origin: ProvenanceOrigin
    ref: str = ""


class DbCandidate(BaseModel):
    """Ranked unit-process match surfaced from DatabaseStore."""

    db_id: str
    process_id: str
    name: str
    geography: str = ""
    unit: str = ""
    category: str = ""
    score: float = Field(ge=0.0, le=1.0)
    reason: str = ""


class QaGateResult(BaseModel):
    """Single deterministic QA gate check outcome."""

    id: str
    status: Literal["pass", "warn", "fail", "na"]
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class QaSummary(BaseModel):
    """Aggregated quality, completeness, and confidence grade summary."""

    valid: bool = False
    completeness_pct: float = 0.0
    grade: ConfidenceGrade = "Blocked"
    reasons: list[str] = Field(default_factory=list)
    gates: list[QaGateResult] = Field(default_factory=list)


class StepLog(BaseModel):
    """Observability trace entry surfaced in 'How I built this'."""

    step: str
    summary: str
    ms: int = 0
    phase: str = ""
    status: Literal["info", "ok", "warn", "fail"] = "info"
    details: dict[str, Any] = Field(default_factory=dict)


class AgentMessage(BaseModel):
    """Single message emitted into the Agent chat stream."""

    role: Literal["agent", "user", "system"] = "agent"
    text: str


class AgentSession(BaseModel):
    """Stateless client-persisted LCA Agent session payload."""

    session_id: str
    phase: AgentPhase = "intent"
    data_mode: DataMode = "hybrid"
    prompt: str = ""
    archetype_id: str = "manufacturing_product"
    playbook_id: Optional[str] = None
    playbook_version: Optional[int] = None
    goal: GoalDraft = Field(default_factory=GoalDraft)
    functional_unit: FunctionalUnitDraft = Field(default_factory=FunctionalUnitDraft)
    boundary: BoundaryDraft = Field(default_factory=BoundaryDraft)
    plan: Optional[PipelinePlan] = None
    answers: list[Answer] = Field(default_factory=list)
    assumptions: list[Assumption] = Field(default_factory=list)
    resolved: list[ResolvedFlow] = Field(default_factory=list)
    db_candidates: list[DbCandidate] = Field(default_factory=list)
    selected_db_ref: Optional[DbCandidate] = None
    diagram: Optional[ProjectDiagram] = None
    qa: Optional[QaSummary] = None
    log: list[StepLog] = Field(default_factory=list)
    pending_question: Optional[Question] = None
    dynamic_questions: list[Question] = Field(default_factory=list)
    multihop_exchanges: list[dict[str, Any]] = Field(default_factory=list)
    clarify_options: list[str] = Field(default_factory=list)
    interaction_kind: str = "lca_build"
    llm_usage: dict[str, Any] = Field(default_factory=dict)
    scenarios: list[dict[str, Any]] = Field(default_factory=list)


class StructureEditRequest(BaseModel):
    """Explicit structure modification instruction."""

    instruction: str = ""
    operation: Optional[Literal["add_stage", "remove_stage", "rename_stage", "set_scope", "add_credit", "strip_db_links"]] = None
    stage: Optional[PipelineStage] = None
    stage_id: Optional[str] = None
    scope: Optional[str] = None
    new_name: Optional[str] = None
    recovered_kg: Optional[float] = Field(default=None, gt=0, allow_inf_nan=False)
    substitution_ratio: Optional[float] = Field(default=None, gt=0, le=1)
    displaced_flow: Optional[str] = None
    evidence: str = Field(default="", max_length=300)


class AgentTurnRequest(BaseModel):
    """Main turn request for POST /api/agent/turn."""

    session: Optional[AgentSession] = None
    user_input: Optional[str] = None
    answer: Optional[Answer] = None
    answers_batch: list[Answer] = Field(default_factory=list)
    action: TurnAction = "start"
    data_mode: Optional[DataMode] = None
    plan_edit: Optional[PlanEdit] = None
    structure_edit: Optional[StructureEditRequest] = None
    candidate: Optional[DbCandidate] = None
    diagram: Optional[ProjectDiagram] = None


class AgentTurnResponse(BaseModel):
    """Structured turn response returned by POST /api/agent/turn."""

    session: AgentSession
    messages: list[AgentMessage] = Field(default_factory=list)
    question: Optional[Question] = None
    diagram: Optional[ProjectDiagram] = None
    qa: Optional[QaSummary] = None
    explanation: Optional[dict[str, Any]] = None
    done: bool = False
    diagram_changed: bool = False
    review_questions: list[Question] = Field(default_factory=list)
    measurements: list[dict[str, Any]] = Field(default_factory=list)


class AgentCatalogItem(BaseModel):
    """Summary entry for an archetype or specialized playbook."""

    id: str
    title: str
    version: int


class AgentStatusResponse(BaseModel):
    """Capability status returned by GET /api/agent/status."""

    llm: str = "none"
    model: str = ""
    archetypes: list[AgentCatalogItem] = Field(default_factory=list)
    playbooks: list[AgentCatalogItem] = Field(default_factory=list)


class AgentSuggestRequest(BaseModel):
    """Free-text suggestion lookup for landing/workspace prompt preview."""

    prompt: str = Field(..., min_length=1, max_length=2000)
    data_mode: DataMode = "hybrid"


class AgentSuggestResponse(BaseModel):
    """Ranked domain archetypes/playbooks and planned stage preview for a prompt."""

    prompt: str
    detected_data_mode: DataMode
    archetype_id: str
    archetype_title: str
    playbook_id: Optional[str] = None
    plan_preview: PipelinePlan
    db_matches: list[DbCandidate] = Field(default_factory=list)
