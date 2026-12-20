# EcoLens LCA Agent — Product & Engineering Specification

| | |
|---|---|
| **Document type** | Implementation specification |
| **Target repo** | `Kanishk-32/LCA` (EcoLens) |
| **Feature name** | **LCA Agent** ("Universal Pipeline Planner & Guided LCA Builder") |
| **Status** | Implemented (`v2.0`). All core phases (`P1`–`P8`) are active in `src/ecolens/agent/` and tested offline/CI. |
| **Licence note** | Open source under **Apache License 2.0 (`Apache-2.0`)**. See `LICENSE`. |

---

## 0. Rules for Implementation

1. Read Sections 1–4 first to understand the universal planning workflow, database-optional mode, and verified codebase boundaries.
2. Build in the phase order of Section 15 without skipping verification gates.
3. **Hard engineering rules**
   - **Do not modify the LCA solver or matrix maths** (`src/ecolens/engine/solver.py`, `matrices.py`). The agent *builds valid inputs (`ProjectDiagram`)* for the existing engine; it never re-implements calculation.
   - **Never require a database hit to build a valid pipeline.** Whether a product is absent from the database *or* the user explicitly forbids using database data (`data_mode = "no_database"`), the agent must plan the lifecycle stages, ask relevant foreground questions, construct the editable `ProjectDiagram`, and calculate using user + starter physics/stoichiometry/grid factors.
   - **Do not invent hidden numeric emissions.** Every numeric value placed in a diagram must carry an explicit `source` and `data_type` provenance (Section 8.2).
   - Keep the existing stack: Python 3.9+ / FastAPI / Pydantic backend, ES-module workspace scripts (`public/js/`) paired with React 19 / TypeScript / Tailwind CSS v4 (`frontend/src/` -> `public/app-dist/`) UI islands and landing site.
   - New backend modules live in `src/ecolens/agent/`; new routes in `src/ecolens/api/routes_agent.py`, registered in `api/index.py` alongside the existing routers.
   - New config settings belong in `src/ecolens/config.py` and `.env.example` (no hardcoded magic constants scattered across modules).
   - Every new Python function needs type hints; every new endpoint needs pytest coverage in `tests/`; the existing test suite must remain green.
   - **Zero-key & offline resilience:** The app must plan, ask questions, build a generic LCA pipeline, and calculate valid results even with **`ECOLENS_AGENT_PROVIDER=none`** (no LLM API key configured).
   - **No custom ML model training:** Do not add PyTorch, TensorFlow, scikit-learn models, or local LLM weights (unnecessary for LCA synthesis and incompatible with serverless limits; see Section 11.3).

---

## 1. Goal: Universal DB-Optional Pipeline Planner & LCA Builder

A user with **no prior LCA knowledge** can enter **any product, material, industrial process, energy system, agricultural product, waste treatment, or service**, for example:

> *"Build an LCA of combustion of polyethylene"*
> *"Build an LCA of gold mining"*
> *"Build an LCA of a cotton T-shirt"*
> *"Build an LCA of algae-based bioplastic packaging — don't use the database"*
> *"Build an LCA of a vertical mushroom farm"*

and the agent:

1. **Understands the request and honors data preferences** (`auto/hybrid` vs. explicit **`no_database`** *"build from my answers only"* mode — selectable in the UI or triggered directly from phrases like *"don't use the database"* / *"no database data"*).
2. **Plans a custom multi-stage lifecycle pipeline first** (`planner.py`) — decomposing *any* product or process into logical stages (raw materials/feedstocks, pre-processing, core manufacturing/conversion/operation, utilities/energy, transport/packaging, optional use & end-of-life, and emissions/credits), **without needing the topic to exist in any database**.
3. **Asks targeted, product-relevant questions** tailored to that planned pipeline (with sensible defaults, unit pickers, *"Why am I asked this?"*, and *"Not sure"* handling).
4. **Builds and renders the live generic `ProjectDiagram`** on the SVG canvas so **the user can inspect and modify the structure at any moment** — either conversationally (*"add a recycling step"*, *"split heating and assembly"*, *"remove packaging"*) or directly on the visual canvas.
5. **Resolves quantities respecting `data_mode`:**
   - In **`no_database`** mode (or when not found in DB): resolves strictly from `user answers` → `parametric formulas / stoichiometry` → `starter fuels/electricity/transport physics` (`background_lci.csv` & `grid_factors.csv`) → `clearly-tagged generic assumptions or user gaps`. **Zero database answers are inserted.**
   - In **`hybrid`** mode (default when user permits): can optionally link matching background processes from locally indexed SQLite databases (`26,134` semantic metadata entries across `36` DBs in `data/agent/semantic_meta.json` when corresponding local archives are mounted), still falling back seamlessly to the planned pipeline if missing.
6. **Validates, auto-repairs, and calculates** via the existing engine loop until `validation.valid == true`.
7. **Returns a transparent result** with confidence grade (**A / B / C / Blocked**), factor coverage, top hotspots, sensitivity/what-ifs, and ISO 14040/44 metadata.

### 1.1 Measurable Success Criteria

| ID | Criterion | Target |
|---|---|---|
| S1 | Arbitrary prompt (both covered in DB and **completely absent from DB**) produces a **planned pipeline → targeted questions → valid calculated `ProjectDiagram`** | 100 % in tests |
| S2 | When user chooses or demands `no_database` (*"don't answer from database"*), agent plans & builds strictly from user answers, formulas, and starter physics with **0 DB-sourced flows** | 100 % |
| S3 | Questions asked per run | ≤ 8 required questions in plain language with defaults & *"Not sure"* |
| S4 | `validation.valid == true` before any result is shown as final | 100 % |
| S5 | No silent zero impacts: every uncharacterized flow is **listed explicitly** and caps the confidence grade | 100 % |
| S6 | Structural edits (conversational or manual canvas edits) stay valid and re-solvable, and scenarios compare cleanly via `/api/compare` | 100 % |
| S7 | Every edge/parameter carries a visible `source` and `data_type` | 100 % |
| S8 | Works cleanly without any external LLM key (`provider=none`) across DB-present, non-DB, and `no_database` flows | Yes |

### 1.2 Non-Goals (v1)

- No custom-trained ML models or local neural weights.
- No invented LCIA characterization factors or modifications to `solver.py` / `matrices.py`.
- No claims of third-party ISO certification (outputs are clearly labeled *screening* to *good-practice* models).
- No multi-user server databases (deployments remain stateless on Vercel; desktop uses local SQLite overlays).

---

## 2. Users and Design Principles

- **Primary persona — Plant engineer / student / researcher:** Understands their product, workshop, or experiment, not LCA vocabulary (*functional unit*, *cut-off*, *characterisation*, *allocation*). May want to build a bespoke foreground model from scratch without database averages.
- **Secondary persona — Sustainability analyst:** Wants fast pipeline scaffolding, optional background DB linking when useful, full provenance tracking, and clean scenario comparisons.

**Core Principles**

1. **Plan first, never DB-locked:** Even if a technology is novel or excluded from public LCI databases, the agent plans the full process chain from engineering/lifecycle first principles.
2. **Respect user control over data sources:** If the user asks *not* to pull from the database, never inject DB numbers behind their back.
3. **Modifiable generic structure early:** Put the editable pipeline on the canvas early so users can reshape stages, rename flows, or take over directly.
4. **Ask less, ask what changes the answer:** Never bury non-experts in LCA jargon; ask clear process questions with units and documented defaults.
5. **Honest completeness & confidence:** Never hide missing characterization factors or missing upstream burdens.

---

## 3. Verified Codebase Reality

### 3.1 Repository Architecture

```
public/
  index.html                  Landing page (editorial showcase, structures/examples gallery, Desktop DMG download)
  app.html                    Interactive LCA Editor Workspace (canvas, library sidebar, topbar, properties, checks, results)
  js/
    api.js                    ES-module API client for all FastAPI endpoints
    state.js                  ProjectStore (diagram state, undo/redo history, runtimeDefaults, subscribe)
    main.js                   Workspace boot, canvas init, panel wiring
    topbar.js                 Top navigation bar, project actions, scope/method/FU pills
    wizard.js                 Existing static 4-item checklist modal (keep intact alongside new Agent)
    databases.js              Database Explorer modal (+ New Process, + Download/Upload DB, Solve, Import to Canvas)
    editor/layout.js          autoLayoutDiagram(diagram)
    results/*                 Sankey, hotspots, heatmap, GHG scopes, compare, ISO report
api/index.py                  FastAPI ASGI entry (also used by Vercel serverless)
src/ecolens/
  config.py                   Env-configurable defaults, physical constants, pack/DMG settings
  models/                     Pydantic models: ProjectDiagram, Node, Edge, FlowDefinition, ImpactMethod, ParameterDef
  graph/                      parser, validation (23 issue codes), balance, scope
  engine/                     matrices (A,B,C,f), solver, contributions, ghg_scopes, uncertainty, parameters
  databases/                  store (SQLite + custom overlay + ECOLENS_PACK_URL), product_system, olca_jsonld, ecospold1, pack_builder
  data_io/                    library loaders (CSV/JSON), importers/exporters, grid factors, project_schema
  explain/                    matrix/box trace & missing-factor coverage report
  quality/                    pedigree matrix -> uncertainty SD95
  scenarios/                  compare_scenarios
  provenance/                 ResultStamp
  api/                        routes_calculation, routes_analysis, routes_library, routes_databases, services, schemas
data/
  starter/                    flows.csv (66) + flows_agent.csv (37), processes.csv (26), background_lci.csv (52) + background_lci_agent.csv (22), grid_factors.csv (25),
                              units.csv (22), scopes.csv (6), pedigree_matrix.csv (25), methods/*.csv (8 files / 24 LCIA categories), blueprints/*.json (5)
  templates/                  6 derived literature case-study JSON projects
  databases/ & packs/         gitignored optional local SQLite DB indexes / packs (not bundled in Git)
desktop/                      Electron desktop wrapper + PyInstaller EcoLensBackend + macOS DMG builder
```

### 3.2 Target Contract — `ProjectDiagram` **[EXISTS]** (`src/ecolens/models/`)

The agent outputs standard `ProjectDiagram` JSON compatible with `/api/check`, `/api/calculate`, `/api/missing-factors`, `/api/compare`, `/api/export/jsonld`, and `/api/report`:

- **Nodes (`type`):** `source | process | transport | product | environment | waste | boundary` (`stage`: `cradle | gate | use | grave`; `ghg_scope`: `scope_1 | scope_2 | scope_3`; optional `sub_diagram` when linked in hybrid/DB mode).
- **Edges (`from`, `to` JSON aliases):** `kind` (`material | energy | emission`), `flow`, `amount`, `unit`, `data_type` (`measured | calculated | estimated | generic`), `source`, optional `formula`, `avoided`, `allocation_factor`, `economic_value`, `uncertainty`.
- **Parameters (`ParameterDef[]`):** Named parameters with bounds and units so Sensitivity and Monte Carlo work on every model.
- **Engine rules verified in `graph/parser.py`, `graph/scope.py`, `engine/matrices.py`:**
  - Technosphere nodes are `source`, `process`, `transport`, plus any `waste` node with outgoing edges. `product` is the functional-unit sink. `environment` and terminal `waste` nodes are biosphere sinks.
  - Background upstream LCI is auto-generated **only** for `source` nodes lacking explicit emissions, keyed by edge `flow` in `background_lci.csv` (or regional grid for electricity). Flows not in `background_lci.csv` either carry explicit upstream processes/emissions from the user/planner, link a DB `sub_diagram` (in `hybrid` mode), or are flagged by `G-BACKGROUND` when upstream impacts are intentionally unmodeled.
  - Impact characterization matches exact `flow` IDs in the chosen method CSV; uncharacterized flows score `0` with warnings surfaced by `/api/missing-factors`.

### 3.3 Existing Backend Capabilities Used by the Agent **[EXISTS]**

| Capability | Internal Service / Route |
|---|---|
| Runtime config & starter libraries | `routes_library` (`/api/config`, `/api/library/*`, `/api/blueprints`, `/api/templates`) |
| Validation & mass/energy balances | `validate_diagram` (`/api/check`) |
| Matrix calculation, hotspots, GHG scopes | `execute_calculation` (`/api/calculate`) |
| Factor coverage check | `report_missing_factors` (`/api/missing-factors`) |
| Matrix/node trace explanation | `routes_calculation` (`/api/explain`) |
| Scenario comparison | `compare_scenarios` (`/api/compare`) |
| Monte Carlo & sensitivity sweeps | `run_montecarlo`, `run_sensitivity` (`/api/montecarlo`, `/api/sensitivity`) |
| ISO 14040/44 report & data quality | `build_report_payload`, `assess_quality` (`/api/report`, `/api/quality`) |
| Activity & parameter import | `/api/import`, `/api/import/parameters` |
| Database search (optional, only when `data_mode != "no_database"`) | `DatabaseStore.search_processes` (`GET /api/databases/processes`) |
| Process exchanges & recursive solve (optional) | `DatabaseStore.get_process`, `solve_database_process` (`POST /api/databases/calculate`) |
| Database process → editable diagram / sub-diagram (optional) | `process_to_diagram`, `build_provider_subdiagram` (`POST /api/databases/to-diagram`, `/provider-subdiagram`) |
| Save agent-created process as custom DB process (opt-in) | `DatabaseStore.create_custom_process` (`POST /api/databases/processes`) |

### 3.4 Verified Gaps the LCA Agent Solves

| # | Gap in Current System | Agent Solution |
|---|---|---|
| G1 | No conversational guided modeling workflow (`wizard.js` is only a static 4-item check). | New `src/ecolens/agent/` backend + docked `public/js/agent/` panel in workspace & CTA on landing. |
| G2 | Novel processes not in `data/databases` or `flows.csv` (66 flows) require manual canvas assembly from scratch. | **First-Principles Pipeline Planner (`planner.py`):** decomposes any prompt into custom lifecycle stages, asks foreground questions, and constructs the generic `ProjectDiagram` even when zero DB matches exist or user forbids DB lookup. |
| G3 | Diagram-mode background LCI skips unknown `source` flow IDs silently. | **G-BACKGROUND QA gate:** uses `background_lci.csv` / `grid_factors.csv` for utilities/fuels, links DB `sub_diagram` *only* in `hybrid` mode if matched, or prompts for direct emissions / marks unmodeled upstream explicitly. |
| G4 | Database/custom flow names may lack CFs in the 8 starter CSVs, scoring `0` without blocking. | **G-COMPLETE gate:** check `/api/missing-factors`, prefer starter-characterized emission IDs (`co2_fossil`, `ch4_fossil`, `n2o`, etc.), separate covered vs. uncovered flows, and cap grade if CFs are missing. |
| G5 | Plain text DB search can rank wrong materials above right ones when `hybrid` mode is on. | Deterministic candidate ranking (`dbmatch.py`) + user confirmation card below confidence 0.80 — completely skipped in `no_database` mode. |
| G6 | DB `IPCC 2021` contains ~20+ climate sub-categories. | Explicit `headline_category` selection (default: *Climate change: fossil – GWP100*). |
| G7 | `load_flows()` / `load_background_lci()` only read single CSVs (`flows.csv` / `background_lci.csv`). | Update `src/ecolens/data_io/library.py` to merge additive `*_agent.csv` supplements when present. |
| G8 | PyInstaller `EcoLensBackend.spec` previously collected only Python modules, not nested JSON/MD assets. | Fixed: the spec now bundles `data/starter`, `data/templates`, `data/agent`, and `data/packs` with `Tree()`, and `desktop/package.json` ships `data/agent` as an extra resource. |
| G9 | `maxDuration: 30s` serverless timeout & stateless Vercel runtime. | Full `AgentSession` lives client-side; each `/api/agent/turn` returns in ≤ 10s, splitting heavy solves/MC cleanly across turns. |

---

## 4. Universal Pipeline Architecture (Works With or Without Databases)

```
 User prompt ("Build an LCA of ...") + Data Mode ("hybrid" | "no_database")
   │
   ▼
┌── Step 1: Intent, Data Preference & Boundary Router (`intent.py`) ────────────────────────────┐
│ • Detect explicit no-DB requests ("don't use database", "from scratch", "my data only")       │
│ • Match specialized playbook if applicable OR classify into 1 of 8 Lifecycle Archetypes       │
│ • Propose Functional Unit, Scope (`cradle_to_gate`, `cradle_to_grave`, etc.), Grid & Method    │
└──┬─────────────────────────────────────────────────────────────────────────────────────────────┘
   │
   ▼
┌── Step 2: Lifecycle Pipeline Planner (`planner.py`) ───────────────────────────────────────────┐
│ • Always runs BEFORE/WITHOUT requiring database search:                                        │
│   - Synthesizes named lifecycle stages (`PipelinePlan.stages[]`) for the specific product     │
│   - Identifies needed feedstocks, processing utilities, transport, direct emissions & EoL      │
│ • Optional DB check (ONLY if `data_mode != "no_database"`): checks for strong DB anchor/inputs │
│ • Shows editable Plan Card to user ("Here is the pipeline I plan to build... [Proceed][Edit]") │
└──┬─────────────────────────────────────────────────────────────────────────────────────────────┘
   │
   ▼
┌── Step 3: Adaptive Question Generator (`questions.py`) ────────────────────────────────────────┐
│ • Generates ≤ 8 plain-language questions from the planned stages + archetype (+ optional LLM): │
│   - In `no_database` mode (or when absent from DB): asks directly for the product's key inputs │
│     (feedstock mass/share, primary energy kWh/MJ, transport km/tkm, direct stack emissions,    │
│     packaging/waste) or lets user upload/paste an activity table via `/api/import`             │
│   - "Not sure" uses clearly-labeled archetype/engineering scaffold values (never DB if forbidden)│
└──┬─────────────────────────────────────────────────────────────────────────────────────────────┘
   │
   ▼
┌── Step 4: Generic Structure Synthesis & Modifiable Canvas (`structure.py` + `builder.py`) ───────┐
│ • Emits connected multi-stage `ProjectDiagram` on the live canvas (`autoLayoutDiagram`)        │
│ • User can modify the structure anytime:                                                       │
│   - Conversational: "add cold storage", "split welding and painting", "add recycling credit"   │
│   - Direct canvas editing + "Re-verify with Agent"                                             │
└──┬─────────────────────────────────────────────────────────────────────────────────────────────┘
   │
   ▼
┌── Step 5: Verify, Repair, Calculate & Grade (`repair.py` + `qa.py` + `explain.py`) ───────────┐
│ • `/api/check` -> auto-repair (23 codes, max 5 loops) -> `/api/missing-factors` -> `/api/calc` │
│ • DB cross-check runs ONLY if `data_mode != "no_database"` and a DB reference was matched      │
│ • Outputs Grade A/B/C/Blocked, assumptions ledger, hotspots, what-ifs, and ISO report block    │
└────────────────────────────────────────────────────────────────────────────────────────────────┘
```

### Key Guarantee for Unindexed Products & "No Database" Demands

1. **If the product is NOT in any database** (e.g., *graphene supercapacitor*, *kelp bioplastic film*, *custom enzyme fermentation*, *vertical mushroom farm*):
   - `dbmatch` returns zero strong hits → agent **never stalls**. `planner.py` immediately drafts a domain-appropriate multi-stage pipeline, `questions.py` asks clear quantitative & boundary questions tailored to those stages, and `structure.py` + `builder.py` construct the live `ProjectDiagram` on the canvas using starter utility/emission flow IDs (`electricity_grid`, `thermal_energy`, `freight_transport`, `co2_fossil`, `ch4_fossil`, `n2o`, etc.) and explicit `ParameterDef` variables.
2. **If the user demands NOT to use the database** (`data_mode = "no_database"`, toggled in UI or parsed from the prompt):
   - Even for products *present* in BAFU/USLCI (like PE combustion or gold mining), the agent **completely bypasses `DatabaseStore` search and `to_diagram`**. All structure comes from `planner.py` + archetypes/playbooks, and all quantities come strictly from user answers, explicit stoichiometry/physical formulas, starter grid/fuel factors (when energy/transport flows are selected), or clearly flagged user assumptions.

---

## 5. User Experience

### 5.1 Entry Points

1. **Workspace ([public/app.html](../public/app.html)):** Top-bar button **"Ask LCA Agent"** (`Ctrl/Cmd+K`) toggles a collapsible right-hand docked Agent Panel alongside the SVG canvas (keeps [wizard.js](../public/js/wizard.js) intact).
2. **Landing page ([public/index.html](../public/index.html)):** Hero CTA / quick prompt bar ("Describe any product or process to model...") opens `/app.html?agent=1&prompt=...` and boots directly into the Agent session.

### 5.2 Panel Workflow

- **Stepper:** `① Plan Pipeline` → `② Questions` → `③ Structure` → `④ Verify` → `⑤ Result`
- **Data Mode Switch (visible on start & scope cards):**
  - `Hybrid (DB + Guided)` (default — uses DB only when helpful/confirmed)
  - `No Database (Plan & User Data Only)` (zero DB lookups/answers; plans stages & builds from user inputs + physics/starter utilities)
- **Interactive Pipeline Plan Card (new):** Displays proposed stages before/during questioning (*Feedstocks → Pre-processing → Core Step → Utilities → Transport → End-of-Life*) with one-click `+ Add stage` / `Remove` / `Proceed` so users shape the pipeline early.
- **One-question-at-a-time cards** with plain wording, bracketed technical term, *"Why this matters"*, unit picker, pre-filled default, **"Not sure"**, and **"Build structure now (skip remaining inputs with defaults)"**.
- **Structure modifier bar** once the diagram is on canvas (`+ Add transport`, `+ Add end-of-life`, `+ Add recycling credit`, `Change scope`, or free-text modification like *"don't use database values, switch to my numbers"*).
- **Collapsible Assumption & Provenance Ledger** + **Confidence Badge (`A` / `B` / `C` / `Blocked`)** in the topbar.

---

## 6. System Design **[DONE — verified in `src/ecolens/agent/`]**

### 6.1 Backend Package (`src/ecolens/agent/`) **[DONE — see notes]**

```
src/ecolens/agent/
  __init__.py         # [DONE] Package exports
  schemas.py          # [DONE] Pydantic: AgentSession (data_mode & PipelinePlan), Question, Answer, Assumption, ResolvedFlow, StepLog, TurnRequest/Response
  orchestrator.py     # [DONE] Stateless turn engine: next_turn(session, request) -> TurnResponse
  intent.py           # [DONE] Prompt -> data_mode detection + archetype / playbook + FU, route, region, scope, keywords
  grounding.py        # [DONE] Greeting / glossary Q&A / imaginary-entity gate + optional Wikipedia grounding
  planner.py          # [DONE] Universal multi-stage PipelinePlan generator without needing DB
  structure.py        # [DONE] PipelinePlan -> ProjectDiagram + conversational structure modifiers + user-canvas re-ingest
  questions.py        # [DONE] Adaptive question planner from PipelinePlan + playbook + missing inputs
  bom.py              # [DONE] Product BOM / sectoral route library
  multihop.py         # [DONE] Multi-hop DB exchange planner
  semantic.py         # [DONE] Lightweight semantic/token retrieval over indexed processes
  dbmatch.py          # [DONE] Ranked search over locally indexed DB processes (skipped when data_mode == "no_database")
  resolver.py         # [DONE] Provenance ladder respecting data_mode (never uses origin="database" when no_database)
  calc.py             # [DONE] Deterministic calculators (Pint units, stoichiometry CO2 helper, mining/process scaling)
  builder.py          # [DONE] Validated ProjectDiagram assembly + deterministic fallback coordinates
  repair.py           # [DONE] Auto-repair for validation codes + SolverError recovery
  qa.py               # [DONE] Completeness, background/utility coverage, sanity band, optional DB cross-check, MC uncertainty -> Grade
  explain.py          # [DONE] Plain-language summary, hotspot explanation, what-ifs, ISO metadata draft
  loader.py           # [DONE] Archetype / playbook / prompt / string loaders
  tools.py            # [DONE] Typed in-process wrappers around EcoLens services
  llm.py              # [DONE — consolidated] Single-module deterministic fallback + optional Gemini/OpenAI/Anthropic client (separate `llm/` subpackage adapters [OPEN / consolidated into llm.py])
```

### 6.2 Knowledge & Data Files (`data/agent/` + Starter Supplements)

Storing JSON/MD under `data/agent/` keeps Vercel (`includeFiles: data/**`) and PyInstaller/Electron (`extraResources: ../data/...`) bundling automatic with zero `.spec` issues:

```
data/agent/
  archetypes/
    manufacturing_product.json
    chemical_and_materials.json
    mining_and_metals.json
    energy_and_electricity.json
    agriculture_and_food.json
    waste_and_combustion.json
    transport_and_logistics.json
    digital_and_service.json
  playbooks/
    combustion_polyethylene.json     # Specialized engineering playbook (gross anchor ~3.03 kg CO2e/kg)
    gold_mining.json                 # Specialized engineering playbook (anchor ~13,212 kg CO2e/kg)
    crystalline_silicon_pv.json      # Specialized PV playbook (module/cell per m2, India benchmark)
  prompts/
    system.md
  strings/
    en.json
  taxonomy.json                      # BOM routes and query synonyms used by bom.py
  sector_priors.json                 # Local-index candidate anchors per sector
  semantic_meta.json / semantic_index.npz   # Semantic process metadata index (26,134 entries)
data/starter/
  flows_agent.csv                    # Additive flow catalog supplement (merged by library.py)
  background_lci_agent.csv           # Additive cited utility/fuel LCI supplement (merged by library.py)
```

### 6.3 Stateless Session Contract & Routes (`src/ecolens/api/routes_agent.py`)

The server holds **no state**. The client sends `AgentSession` JSON (`< 100 KB`) on each turn:

```jsonc
AgentSession {
  "session_id": "uuid",
  "phase": "intent|plan|scope|questions|structure|verify|result",
  "data_mode": "hybrid|no_database",
  "prompt": "...",
  "archetype_id": "manufacturing_product",
  "playbook_id": null,
  "plan": { "stages": [ ... ], "approved": false },
  "functional_unit": { "amount": 1, "unit": "kg", "product": "..." },
  "boundary": { "scope": "cradle_to_gate", "region": "global_average", "method": "gwp100_ar6", "headline_category": "climate_change" },
  "answers": [ ... ],
  "assumptions": [ ... ],
  "resolved": [ ... ],
  "diagram": { ...ProjectDiagram... },
  "qa": { ... },
  "log": [ ... ]
}
```

| Method & Route | Purpose |
|---|---|
| `GET  /api/agent/status` | `{llm_provider, model, archetypes[], playbooks[]}` |
| `POST /api/agent/turn` | Actions: `start`, `set_data_mode`, `approve_plan`, `edit_plan`, `confirm_scope`, `answer`, `skip_default`, `answer_batch`, `modify_structure`, `change_answer`, `rebuild`, `recheck_user_diagram`, `calculate`, `accept_candidate`, `clone_scenario` |
| `POST /api/agent/suggest` | Prompt → candidate archetypes, suggested lifecycle plan preview, and optional DB status |
| `POST /api/agent/explain` | Plain-language explanation & QA grade for any calculated `ProjectDiagram` (works on non-agent projects too) |

Every endpoint uses strict Pydantic models and respects Vercel's `maxDuration: 30s` limit by enforcing ≤ 8s tool timeouts and splitting heavy Monte Carlo / deep DB solves onto dedicated turns.

---

## 7. Universal Planning, Questioning & Structure Editing Rules

### 7.1 How `planner.py` Builds a Pipeline Without a Database

When a topic is missing from DB or `data_mode == "no_database"`:

1. **Identify process pattern from prompt + archetype:**
   - Extract target product, quantity/unit (if stated), location/grid hints, lifecycle boundary keywords (*cradle-to-grave*, *recycling*, *use phase*), and unit operations (*roasting*, *extrusion*, *fermentation*, *baking*, *smelting*, *blasting*, *incineration*, *cloud compute*, etc.).
2. **Generate `PipelinePlan.stages[]`:**
   - Starts from the nearest blueprint (`cradle_to_gate`, `gate_to_gate`, `cradle_to_grave`, `circular_recycling`, `service_operations`) + inserts product-appropriate named stages (e.g., for *"vertical mushroom farm"* without DB: `Substrate Preparation (source)` → `Climate & Lighting Control (electricity_grid)` → `Cultivation & Harvest (process)` → `Cold Storage & Packaging (process)` → `Distribution (transport)` → `Fresh Mushrooms (product)` + `Direct CO2 / Compost Outputs (environment)`).
3. **LLM enhancement (when enabled):** If `ECOLENS_AGENT_PROVIDER != "none"`, `planner` asks the LLM to refine stage names, likely material/energy categories, and product-specific questions inside the strict `PipelinePlan` JSON schema (falling back seamlessly to deterministic archetype templates if unavailable or invalid).

### 7.2 Dynamic Question Ranking (`questions.py`)

Up to **8 required** plain-language questions, sorted by materiality impact:

1. **Skip what the prompt already answered** (product, unit, count, region, boundary, route).
2. **Data mode / Plan confirmation:** Confirm stages (add/drop before detailed questions if desired) and FU.
3. **Materiality drivers tailored to planned stages:**
   - In `hybrid` mode with strong DB hit: confirm DB process choice & override foreground drivers (mass, grid, recovery, distance).
   - In **`no_database`** / non-DB mode: ask directly for:
     - Primary feedstock/material mass per functional unit (and origin/recycled share)
     - Main utility energy inputs (`electricity_grid` kWh/MWh, `thermal_energy` / fuels MJ/m³/kg) and grid region
     - Transport distance & mode (`tkm` / `km` + weight)
     - Known direct process emissions (`co2_fossil`, `ch4_fossil`, `n2o`, etc.) or co-product / recycling credits
     - Also allow **activity-table paste / CSV upload** (`POST /api/import`) right inside the Agent turn if the user already has a bill of materials or utility spreadsheet.

### 7.3 Live Structure Modification (`structure.py`)

Users can modify the generic diagram at any stage:

- **Conversational edits (`action="modify_structure"`):**
  - *"Add a stage..."* / *"Remove step..."* / *"Rename..."*
  - *"Add recycling credit"* / *"Switch boundary to cradle-to-grave"*
  - *"Don't use database data — replace DB links with generic foreground steps"* (strips `sub_diagram` links cleanly into editable foreground stages when switching to `no_database`)
  - *"Link electricity/aluminum to the database"* (when in `hybrid` mode)
- **Manual canvas edits:** Any edit on the SVG canvas followed by **"Re-verify with Agent"** (`recheck_user_diagram`) keeps the user's edited graph intact, repairs missing connections/units if needed, updates the ledger, and re-runs QA.

---

## 8. Provenance Ladder, Starter Supplements & Specialized Playbooks

### 8.1 Flow Resolution Ladder (`resolver.py`)

| Mode | Resolution Priority (strict) |
|---|---|
| **`no_database`** (user demand or explicit toggle) | 1. **User answer / CSV import** → 2. **Stoichiometry / engineering formula** → 3. **Starter utility/fuel physics** (`background_lci.csv` / `grid_factors.csv`) → 4. **Documented archetype scaffold default** (`assumption`, flagged) → 5. **Explicit user data gap** (never queries DB). |
| **`hybrid`** (default) | 1. **User answer** → 2. **Confirmed DB exchange / sub-diagram** (if found & score passes) → 3. **Formula / stoichiometry** → 4. **Starter utility/fuel physics** → 5. **Documented default / gap**. |

### 8.2 Provenance Tags (Every Flow & Parameter)

Every edge/parameter carries:
- `source`: `"user answer <qid>" | "calculated formula (<expr>)" | "starter library (grid_factors/background_lci)" | "archetype:<id>@<ver>" | "db <db_id>:<process_id>"`
- `data_type`: `"measured" | "calculated" | "estimated" | "generic"`
- High-effect assumptions (`origin="assumption"`, `effect="high"`) are always surfaced directly in the result summary, never buried.

### 8.3 Starter Supplements (`library.py`) & Reference Playbooks

- Extend `load_flows()` and `load_background_lci()` in `src/ecolens/data_io/library.py` to merge additive `data/starter/flows_agent.csv` and `data/starter/background_lci_agent.csv` when present (preserving existing starter files intact).
- Keep specialized playbooks (`combustion_polyethylene.json` with `(C2H4)n` `0.856` stoichiometry + `≈ 3.03 kg CO2e/kg` DB anchor; `gold_mining.json` with `ORE_t` / `STRIP_RATIO` + secondary troy-oz view + `≈ 13,212 kg CO2e/kg` DB anchor) as deep domain accelerators alongside the 8 universal archetypes (`manufacturing_product`, `chemical_and_materials`, `mining_and_metals`, `energy_and_electricity`, `agriculture_and_food`, `waste_and_combustion`, `transport_and_logistics`, `digital_and_service`).
- Playbook edges store a `formula` rather than a precomputed `amount`; `load_playbooks()` in `src/ecolens/agent/loader.py` recomputes every formula-derived amount from the playbook parameters at load time so the two can never drift.

---

## 9. Accuracy, Verification Loop & QA System

### 9.1 Quality Gates (`qa.py`)

| Gate | Checks | DB-Optional Behaviour |
|---|---|---|
| **G-VALID** | `ValidationReport.valid == true` (`/api/check`) | Required in all modes |
| **G-BALANCE** | Mass & energy balance tolerances (`graph/balance.py`) | Required; prompts/repairs missing waste/ash/emission streams |
| **G-UNITS** | Valid Pint units & flow/method compatibility | Required in all modes |
| **G-FU** | Connected FU product node in active scope | Required in all modes |
| **G-SOLVE** | Matrix solves cleanly (`SolverError`-free) | Required in all modes |
| **G-COMPLETE** | Factor coverage via `/api/missing-factors` | Required; lists uncharacterized flows & caps grade if > 1 % risk |
| **G-BACKGROUND** | Upstream burden coverage per `source` node | In `no_database`: passes when fuels/grid/transport use starter LCI or direct emissions are modeled; warns clearly on raw material inputs lacking upstream data |
| **G-SANITY** | Per-FU score within sanity band (when playbook/archetype defines one) | Runs when defined; `N/A` for completely custom novel processes |
| **G-XCHECK** | Diagram solve vs `solve_database_process` (25 % default tolerance) | **Skipped (`N/A`)** in `no_database` mode or when no DB reference exists |
| **G-UNCERT** | Monte Carlo (fixed seed) uncertainty band & CV | Required on calculated studies |
| **G-PROV** | 100 % of edges/parameters have `source` & `data_type` | Required in all modes |

### 9.2 Automatic Repair Table (`repair.py`)

Handles **all 23 verified issue codes** in `src/ecolens/graph/validation.py` (max 5 iterations, logging every action):

- Graph/IDs: `duplicate_node_id`, `unknown_source_node`, `unknown_target_node`, `self_loop`, `unlinked_source`, `unlinked_product`, `missing_inputs`, `missing_outputs`, `emission_not_to_environment`, `cycle_detected`.
- Units/amounts/provenance: `invalid_amount`, `zero_amount`, `invalid_unit`, `invalid_reference_unit`, `incompatible_flow_units`, `incompatible_method_unit`, `missing_data_source`.
- Scope/FU/balance/formulas: `no_steps_in_scope`, `invalid_functional_unit`, `missing_functional_unit_node`, `functional_unit_mismatch`, `invalid_parameter_formula`, `mass_balance_mismatch`, `energy_balance_mismatch`, `comparative_assertion_needs_review`.
- Solver errors: singular matrix / zero net output recovery via explicit `reference_amount` or loop cut.

### 9.3 Confidence Grading

- **Grade A (Good-practice):** All active gates pass, ≥ 70 % of impact from user-measured flows, verified formulas/starter energy, or confirmed DB links, no `high`-effect assumptions, MC CV < 15 %. Works equally well in **`no_database`** mode when user supplies measured process data!
- **Grade B (Reliable estimate):** Validation & balance pass; some `high`-effect assumptions present with sensitivity sweep shown.
- **Grade C (Screening / Draft):** Generic planned pipeline with estimated defaults, missing upstream data on novel feedstocks (when `no_database`), or uncharacterized emissions—clearly labeled *screening* with exact improvement actions.
- **Blocked:** Invalid graph, solver failure, or unresolved gap on the FU path.

---

## 10. Comparability & Provenance

- Scenarios created via `clone_scenario` enforce equal `project.method`, functional-unit unit, boundary scope, grid baseline, and `data_mode` (unless explicitly testing those factors).
- `/api/compare` results show per-node deltas, Monte Carlo overlap detection ("no clear winner" when bands overlap), `comparative_assertion_needs_review` checks, and `ResultStamp`.

---

## 11. LLM Integration & Do We Need an ML Model?

### 11.1 Bounded Role of an Optional LLM

| LLM Allowed To Do | LLM Forbidden From Doing |
|---|---|
| Decompose novel product prompts into structured `PipelinePlan` stages (`planner.py`) & targeted `Question` objects | Writing fabricated numeric impact values or emissions |
| Respect `data_mode == "no_database"` (never suggest DB pulls when disabled) | Inventing database IDs, flow IDs, units, or characterization factors |
| Translate conversational structure modification requests into validated `StructureEdit` actions | Bypassing `repair.py`, `validate_diagram`, or `qa.py` gates |
| Explain hotspots, assumptions, and confidence grade in plain English | Making certified/verified compliance claims |

### 11.2 Configuration & Security

- Env vars in `src/ecolens/config.py`: `ECOLENS_AGENT_PROVIDER` (`none | ollama | openrouter | groq | anthropic | openai | gemini`, default `none`), `ECOLENS_AGENT_MODEL`, `ECOLENS_AGENT_API_KEY` (server-side only), `ECOLENS_OLLAMA_BASE_URL` (provider `ollama`, default `http://127.0.0.1:11434`), `ECOLENS_AGENT_MAX_TURN_TOKENS`, `ECOLENS_AGENT_TOOL_TIMEOUT_SECONDS`, `ECOLENS_ALLOW_ONLINE_GROUNDING` (opt-in Wikipedia grounding, off by default).
- Prompt-injection hygiene: strip control characters, cap input lengths, treat DB text and uploaded files as untrusted data, evaluate formulas strictly through `engine/parameters.py`, escape all UI strings with `escapeHtml`, and require explicit opt-in before sending uploaded private data to any LLM provider.

### 11.3 Why **No Custom ML Model** Is Needed

1. **LCA calculations are exact deterministic algebra:** Matrix scaling ($s = A^{-1}f$), emissions ($g = Bs$), and impacts ($h = Cg$) are exact linear equations already computed by `engine/solver.py`. Training an ML predictor would produce unexplainable estimates without mass/energy balance or provenance.
2. **Pipeline planning & questioning work without custom ML training:**
   - **Offline / `provider=none`:** Prompt keyword/operation parsing + the 8 lifecycle archetypes + parameter formulas decompose any product into a tailored, modifiable multi-stage pipeline and question sequence deterministically.
   - **Optional hosted LLM API (`gemini` / `openai` / `anthropic`):** Supplies deep open-world industrial process decomposition for niche products via strict Pydantic JSON schemas—no GPU, no PyTorch/ONNX, and full compatibility with Vercel's serverless bundle and Electron `.dmg`.
3. **DB search (when `hybrid` enabled):** Pure-Python tokenized/BM25 + unit + geography ranking over locally mounted SQLite records (and 26,134 catalogued metadata entries in `semantic_meta.json`) runs in milliseconds without ML weights.

---

## 12. Frontend Integration **[DONE — implemented via React `AgentDock` + `public/js/agent/agent-panel.js`]**

```
frontend/src/features/agent/
  AgentDock.tsx       # [DONE] Docked workspace panel in app.html, stepper, data-mode toggle, plan card, chat, questions & result card
  agentTypes.ts       # [DONE] TypeScript contracts matching AgentSession / TurnResponse
public/js/agent/
  agent-panel.js      # [DONE] Workspace bridge syncing AgentDock with ProjectStore & SVG canvas
```
*(Legacy multi-file split draft `agent-api.js`, `agent-state.js`, `question-card.js`, `ledger.js`, `result-card.js`, `public/css/agent.css` was superseded by `frontend/src/features/agent/AgentDock.tsx` + Vite styles.)*

- **Canvas sync:** Push generated/updated diagrams only via `store.setDiagram(diagram, { recordHistory: true })` followed by `autoLayoutDiagram(diagram)` from [layout.js](../public/js/editor/layout.js).
- **Offline graceful mode:** If `/api/agent/status` is unavailable, surface a clear prompt and keep manual modeling + starter templates working unchanged.

---

## 13. Export, Sessions & ISO Reporting

- **"Download / Load Agent Session (.json)"** restores exact `data_mode`, `plan`, `answers`, `assumptions`, `scenarios`, `qa`, and `ResultStamp`.
- Extend `/api/report` payload cleanly with an optional `agent` audit summary and auto-populate ISO 14040/44 project metadata fields.

---

## 14. Test & Acceptance Plan (`tests/test_agent_*.py`)

1. **Unit & Planner tests:**
   - Archetype + playbook JSON Pydantic validation.
   - `planner.py` generates sensible multi-stage `PipelinePlan` objects for novel/unindexed products (*"algae packaging film"*, *"vertical mushroom farm"*, *"cotton T-shirt"*, *"aluminum can"*, *"PE combustion"*, *"gold mining"*).
   - Strict `data_mode == "no_database"` test: even on DB-present prompts, DB tools are **never called** and `0` edges carry `origin == "database"`.
   - `structure.py` conversational edits (add stage, remove stage, split stage, add recycling credit, switch `hybrid` → `no_database`) keep diagrams valid.
   - `calc.py` stoichiometry & unit conversion tests; `dbmatch.py` deterministic ranking; `repair.py` coverage for all 23 codes in `validation.py`.
2. **End-to-end tests (`provider=none`):**
   - Novel product completely absent from DB (`"vertical mushroom farm"`, `no_database`): plans stages → asks questions → builds editable `ProjectDiagram` → solves cleanly without crashes.
   - `"Don't use database"` override on PE combustion: builds & solves stoichiometrically from first-principles pipeline, skips `G-XCHECK` cleanly (`N/A`), produces valid climate score.
   - Reference PE combustion (`hybrid` defaults): gross climate impact `2.5–3.6 kg CO2e/kg`, DB cross-check vs `≈ 3.03`, Grade ≥ B.
   - Reference Gold mining (`hybrid` defaults): valid diagram, DB anchor `≈ 13,212 kg CO2e/kg` surfaced with ore-grade sensitivity & troy-oz view.
   - Scenario cloning + `/api/compare` + bad-input & *"Not sure"* handling.
3. **Browser UI test (`tests/test_ui_browser.py`):** Open Agent panel in `app.html`, switch to `No Database` mode, run a custom product prompt, modify/accept structure, assert canvas nodes render, validation is valid, confidence badge shows, and zero console errors occur.

---

## 15. Phased Implementation Roadmap

| Phase | Scope | Verification Gate |
|---|---|---|
| **P0 Recon** | Confirm open decisions (Section 16); verify baseline pytest (`73+5 passed`). | Baseline tests green (`Implemented`) |
| **P1 Schemas, Archetypes & Supplements** | Add `src/ecolens/agent/schemas.py`, `data/agent/archetypes/*.json` (8 domains), playbooks, `strings/en.json`, and flow/LCI loaders in `library.py`. | Archetype/playbook & CSV loader tests pass (`Implemented`) |
| **P2 Planner, Calc & Resolver** | Build `planner.py` (DB-independent stage planner), `tools.py`, `calc.py`, `dbmatch.py` (skipped in `no_database`), `resolver.py`. | Novel non-DB planning, `no_database` isolation, calc & ranking tests pass (`Implemented`) |
| **P3 Structure Builder, Repair & QA** | Build `structure.py` (generic builder + live stage modifiers + user-canvas re-sync), `builder.py`, `repair.py`, `qa.py` (`no_database`-aware checks). | Non-DB + `no_database` + PE + gold + PV build, repair & solve (`Implemented`) |
| **P4 Orchestrator & Agent API** | Build `orchestrator.py`, `questions.py`, `explain.py`, `routes_agent.py`; register router in `api/index.py`. | End-to-end API tests pass in `none` mode (`Implemented`) |
| **P5 Frontend Docked Panel** | Build React/TS `AgentDock` (`frontend/src/features/agent/`) & workspace hooks (`public/js/agent/`), wired to `/app.html` & landing CTA. | Headless Chrome UI E2E passes (`Implemented`) |
| **P6 Optional LLM Layer** | Build `llm/*` (`none|gemini|openai|anthropic`) for arbitrary product planning/questioning/polishing with strict Pydantic validation & fallback. | All tests pass with LLM & deterministic fallback (`Implemented`) |
| **P7 Compare, Session I/O & Report** | Scenario cloning/diff, `/api/compare` integration, 15-section `/api/report`, session export/import. | Comparison + report E2E tests pass (`Implemented`) |
| **P8 Hardening, Docs & Desktop Build** | Security audit, `.env.example`, Vercel serverless & Electron/PyInstaller builds (`macOS` & `Windows`). | Full test suite + packaged backend smoke pass (`Implemented`) |

---

## 16. Open Decisions to Confirm Before P1

1. **Default LLM provider (`ECOLENS_AGENT_PROVIDER`):** Confirm keeping `none` as default (works everywhere with no key) and optionally testing with Gemini / OpenAI / Anthropic via `.env`?
2. **Custom DB writes by Agent:** Should the agent be allowed to save a user-created pipeline/process into `POST /api/databases/processes` only on explicit user click?
3. **Default `data_mode`:** Keep `hybrid` as default with a prominent one-click **"No Database (Build from my answers only)"** switch—or make `no_database` the default for novel queries unless the user opts into DB lookup?
