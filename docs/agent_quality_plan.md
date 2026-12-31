# EcoLens Agent Quality and Industry Readiness Plan

## Implementation Status

### Milestone 1 — Evaluation foundation (implemented)

- Added a deterministic, offline benchmark harness in `src/ecolens/agent/evaluation.py` with versioned JSON suites, per-case checks, aggregate metrics, JSON/Markdown reports and CI thresholds.
- Added the initial `agent-core v1` suite in `data/agent/benchmarks/agent_core_v1.json` covering dialogue safety, intent and parameter extraction, scientific correctness, clarification policy and workspace follow-ups.
- Added `scripts/benchmark_agent.py` and wired `--check-thresholds` into CI.
- Added structured execution traces: plan steps now record archetype, playbook, functional unit, scope, region and stage counts; solve steps record grade, gate statuses, provenance coverage, repair count and impact.
- Fixed prompt-stated region/scope values being overwritten by question defaults, and prevented already-answered region/scope questions from being asked again.
- Fixed battery manufacturing prompts being classified as electricity generation, added clarification for a bare `battery` prompt, and stripped trailing manufacturing/recycling clauses from product names.
- Fixed the `N4_AMMONIA` route so it builds an ammonia product chain instead of silently inheriting the urea chain; field application of anhydrous ammonia fails closed until its emission physics is implemented.
- Captured the baseline in `docs/agent_benchmark_baseline.md` and `docs/agent_benchmark_baseline.json`: 27/27 cases pass, 100% provenance coverage, 100% trace completeness, zero critical failures and zero unexpected citations.

All benchmark cases are currently marked `expert_reviewed: false`. The next evaluation milestone is expanding this seed suite to at least 50 expert-reviewed cases and adding result-level comparisons against expert-built models.

## Purpose

Build EcoLens's LCA agent into a reliable, transparent and reviewable assistant that can construct, validate, explain and improve lifecycle assessment models. The aim is not merely to generate plausible answers, but to produce models that sustainability professionals can inspect, reproduce and defend.

The plan keeps EcoLens's deterministic calculation engine as the source of physical and numerical truth. The language model handles understanding, planning, tool selection and explanation; Python handles dimensional validation, numerical calculations, mass and energy checks, and scientific QA gates.

## Current Foundation

EcoLens already provides several relevant building blocks:

- An offline planning agent with intent gating and multiple BOM routes.
- Composable LCA playbooks, including fertilizer-specific physics and field-emission routes.
- Automated QA gates covering background, cross-checks and fertilizer-specific checks.
- Semantic process metadata for optional local index lookup.
- Dimensional validation and mass/energy balance checks.
- A deterministic LCA calculation engine.
- Optional hosted LLM adapters alongside offline operation.

The main opportunity is to improve scientific reliability, adaptability, traceability and measurable quality rather than replacing the existing foundation.

## Recommended Architecture

Use a hybrid architecture with explicit contracts between stages. Start with one orchestrator and independent modules; do not split into multiple autonomous agents until evaluation shows that complexity is justified.

```mermaid
flowchart TD
    A[User Request] --> B[Intent and Scope Analysis]
    B --> C{Enough information?}
    C -->|No| D[Ask Clarifying Questions]
    D --> B
    C -->|Yes| E[LCA Planning Agent]
    E --> F[Knowledge Retrieval]
    F --> G[Process and Inventory Builder]
    G --> H[Scientific Validation]
    H --> I{Valid Model?}
    I -->|No| J[Diagnose and Repair]
    J --> G
    I -->|Yes| K[LCA Calculation Engine]
    K --> L[Results and Interpretation]
    L --> M[Human Review and Export]
```

Each stage should have structured inputs, structured outputs and a validation contract. Important decisions, assumptions and corrections must be recorded in an execution trace.

## Workstream 1: LCA-Aware Planning and Clarification

The agent should reason in terms of LCA concepts: functional unit, product system, system boundary, geography, technology, reference year, allocation method, impact assessment method and data quality.

For example, given:

> Build an LCA for a 75 kWh electric vehicle battery manufactured in India.

The agent should extract what is known and identify what matters:

| Parameter | Agent interpretation |
|---|---|
| Product | EV battery pack |
| Capacity | 75 kWh |
| Manufacturing geography | India |
| Battery chemistry | Requires clarification |
| Functional unit | Propose one battery pack |
| System boundary | Requires clarification |
| Electricity mix | Suggest a relevant regional dataset |
| Recycling methodology | Ask if recycling is in scope |
| Impact assessment method | Recommend based on the study goal |

Ask only high-impact questions. For lower-impact gaps, propose editable assumptions and explain their effect on the result. Every assumption should have an owner, status and source.

### Deliverables

- Structured request parser and scope model.
- Clarification policy that distinguishes blocking from non-blocking uncertainty.
- Editable assumption register.
- Explicit representation of functional unit, boundary and allocation choices.
- Regression tests for ambiguous and incomplete prompts.

## Workstream 2: Evidence-Backed Knowledge Retrieval

LCA quality depends on inventory quality. Combine the existing semantic metadata with stronger retrieval and dataset ranking.

Retrieval should consider:

- Keyword and semantic matching.
- Geographic and temporal representativeness.
- Technology and production-route compatibility.
- Functional-unit and unit compatibility.
- Dataset quality, documentation and source ranking.
- Licensed background database access where permitted.
- Scientific literature and verified industry references.

Every generated numerical input should carry provenance:

| Field | Example |
|---|---|
| Parameter | Manufacturing electricity |
| Value | Illustrative value |
| Source | Dataset or publication reference |
| Geography | India |
| Reference year | 2024 |
| Data type | Secondary data |
| Uncertainty | Source-supported distribution |
| Verification | Pending review |

**Guardrail:** the LLM must never silently invent emission factors or present estimated inventory values as measured data. `no_database` mode can remain a useful screening mode only when estimated inputs are clearly distinguished from verified inventory data.

### Deliverables

- Ranked retrieval results with match reasons.
- Source and provenance fields on numerical inputs.
- Explicit estimated-versus-verified classification.
- Dataset licence and redistribution checks.
- Retrieval evaluation set with expert-verified expected matches.

## Workstream 3: Scientific Validation and Controlled Repair

Extend the existing QA gates into a validation and bounded repair loop.

| Validation | What it should detect |
|---|---|
| Mass balance | Unexplained material losses or gains |
| Energy balance | Physically implausible energy flows |
| Unit consistency | Incompatible dimensions and conversions |
| Boundary completeness | Missing required lifecycle stages |
| Double counting | Duplicate background processes or emissions |
| Geographic consistency | Inappropriate regional datasets |
| Technology consistency | Incorrect manufacturing routes |
| Allocation | Unsupported allocation assumptions |
| Characterization | Missing impact factors |
| Result plausibility | Significant deviation from comparable studies |

On failure, the agent should diagnose the cause, propose a correction, rerun validation and record the change. Cap automatic repair at two or three iterations. Escalate unresolved scientific issues to the user rather than hiding them.

### Deliverables

- Machine-readable validation findings.
- Root-cause categories and repair suggestions.
- Bounded repair loop with rollback and full trace.
- Clear separation between warnings, blocking errors and expert-review items.
- Tests containing deliberately corrupted models.

## Workstream 4: Workspace-Aware Conversation and Scenario Editing

The agent should understand the live graph, selected processes, inventory, assumptions, results and prior decisions. This is a strong differentiator for EcoLens.

Supported examples:

- "Replace coal-based electricity with renewable electricity."
- "Why does aluminium contribute 42% of my carbon footprint?"
- "Find missing upstream processes."
- "Compare this model with 80% recycled aluminium."
- "Reduce the carbon footprint by 20% without changing product performance."
- "Show me which assumptions have the highest uncertainty."

The agent should preview proposed graph changes, calculate the impact difference and let users accept, reject or undo changes.

### Deliverables

- Read access to current workspace state.
- Structured edit operations rather than free-form graph rewriting.
- Preview, accept, reject and undo flow.
- Scenario comparison with assumptions held constant where appropriate.
- Audit history linking each change to the originating request.

## Workstream 5: Transparent Data Quality and Uncertainty

Avoid a generic AI confidence percentage. Display measurable quality indicators with definitions and improvement guidance.

Example assessment:

| Quality indicator | Result |
|---|---:|
| Inventory coverage against expected processes | 94% |
| Source traceability | 88% |
| Geographic representativeness | 82% |
| Temporal representativeness | 90% |
| Physical validation | Passed |
| Missing characterization factors | 3 |
| Unverified assumptions | 7 |
| Review status | Requires expert review |

Use established methods such as pedigree matrices, sensitivity analysis and Monte Carlo propagation where supported by data. Users should be able to click any score to see why it was assigned and what would improve it.

### Deliverables

- Versioned metric definitions.
- Per-parameter quality metadata.
- Sensitivity and uncertainty outputs linked to assumptions.
- UI explanations and remediation suggestions.
- Expert validation of the scoring approach.

## Workstream 6: Agent Evaluation Framework

This is the first engineering priority. Build a benchmark before optimizing prompts or models so improvements are measurable.

Start with 50 expert-reviewed cases and expand toward 500–1,000 prompts. Cover batteries, cement, steel, fertilizers, agriculture, electronics, packaging, energy, transport and unfamiliar products outside existing playbooks. Include both straightforward and deliberately ambiguous requests.

### Metrics

| Metric | Proposed production target |
|---|---:|
| Intent recognition accuracy | ≥ 98% |
| Functional-unit extraction | ≥ 98% |
| System-boundary extraction | ≥ 95% |
| Correct dataset matching in top 5 | ≥ 95% |
| Valid executable graph generation | ≥ 98% |
| Fabricated citations | 0 |
| Undisclosed estimated inputs | 0 |
| Critical validation failures in approved models | 0 |
| Expert acceptance with minor or no edits | ≥ 90% |

These are proposed targets, not measured results. Establish a baseline before finalizing thresholds.

Compare generated models against expert-built openLCA models using identical databases, boundaries, allocation rules and assessment methods. Evaluate intermediate inventories as well as final impact results, because modelling errors can cancel numerically.

Run the benchmark automatically whenever the agent, prompts, retrieval system or model changes.

### Deliverables

- Versioned benchmark dataset and expected outcomes.
- Automated scoring for deterministic and semantic metrics.
- Expert review workflow and inter-reviewer calibration.
- Regression dashboard with latency, cost and quality trends.
- CI gates for critical safety and scientific constraints.

## Workstream 7: Production and Enterprise Readiness

| Capability | Recommendation |
|---|---|
| Reproducibility | Version every model, dataset, prompt and calculation configuration |
| Audit trail | Record agent decisions, assumptions and modifications |
| Privacy | Preserve local processing and explicit hosted-model opt-in |
| Reliability | Timeouts, bounded retries, cancellation and recovery |
| Observability | Track latency, failures, cost and validation outcomes by stage |
| Collaboration | Role-based access and reviewer approval workflows |
| Data governance | Enforce database licensing and redistribution permissions |
| Standards | Support ISO 14040/44 documentation and relevant product carbon footprint workflows |
| Model independence | Maintain interchangeable offline and hosted LLM adapters |

Automated validation supports professional review. Passing software checks alone does not establish ISO conformity or third-party verification.

## Roadmap

| Phase | Focus | Preliminary effort |
|---|---|---|
| Phase 1 | Benchmark suite, baseline metrics and execution traces | 2–3 weeks |
| Phase 2 | Structured planning, clarification and assumption management | 2–3 weeks |
| Phase 3 | Hybrid retrieval, dataset ranking and source provenance | 3–4 weeks |
| Phase 4 | Scientific review, automatic repair and uncertainty analysis | 3–4 weeks |
| Phase 5 | Workspace-aware editing and scenario comparison | 3–4 weeks |
| Phase 6 | Enterprise controls, performance and expert validation | 4–6 weeks |

Effort estimates are preliminary and depend on a deeper implementation review and availability of expert-reviewed data.

## Priority Order

1. Agent evaluation and regression testing.
2. Source-backed inventory generation.
3. Intelligent clarification and structured planning.
4. Automatic scientific validation and repair.
5. Conversational editing of existing LCA models.

## Definition of Done for Industry Readiness

- Agent changes are measured against a stable, expert-reviewed benchmark.
- Critical scientific errors and fabricated sources are blocked by automated gates.
- Every numerical input is traceable to a source, assumption or clearly labelled estimate.
- Models are reproducible from a versioned configuration.
- Users can inspect why the agent made each decision and reverse proposed changes.
- Expert reviewers can complete a structured review and approval workflow.
- Quality, latency, cost and failure modes are observable in production.
- Database licensing and privacy requirements are enforced.

## Main Tradeoff

Improving agent quality this way requires more domain engineering and expert-reviewed data than simply upgrading the underlying language model. In return, EcoLens can produce models that sustainability professionals can inspect, reproduce and defend during review.
