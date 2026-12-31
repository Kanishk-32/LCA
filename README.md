# EcoLens

**Transparent, Visual Flow-Based Life Cycle Assessment (LCA)**

EcoLens is an open-source Life Cycle Assessment platform where your process flow diagram *is* the mathematical model. Draw production steps, connect material, energy, and emission flows, validate mass and energy balances, and solve standards-aligned matrix LCA (`s = A⁻¹f`, `g = Bs`, `h = Cg`) with full transparency from every number back to its source.

- **Live Deployment:** <https://lca-gilt.vercel.app/>
- **License:** [Apache License 2.0 (`Apache-2.0`)](LICENSE) *(Copyright (c) 2026 Kanishk-32)*
- **Citation:** [`CITATION.cff`](CITATION.cff) · **Changelog:** [`CHANGELOG.md`](CHANGELOG.md) · **Contributing:** [`CONTRIBUTING.md`](CONTRIBUTING.md)

---

## Key Capabilities

- **Modern Botanical UI & Interactive Front Site:** Built with React 19, TypeScript, Tailwind CSS v4, Motion, Zustand, and Recharts (`frontend/` -> `public/app-dist/`). Features a dual-theme (**Canopy Night** dark & daylight) WebGL Earth horizon hero, interactive **Product Anatomy Explorer**, **Industry Use Cases** switcher, **Minimal Leaf Pointer** custom cursor with hover/click effects on front pages (automatically reverting to default tool cursors on the `/app.html` workspace canvas), and dedicated product/comparison pages (`/why-ecolens.html`, `/product/`, `/how-it-works/`, `/use-cases/`, `/structures/`, `/examples/`, `/methodology/`, `/learn/`, `/desktop/`).
- **Visual Flow Canvas & Lifecycle Blueprints:** Start from `Cradle-to-Gate`, `Cradle-to-Grave`, `Gate-to-Gate`, `Circular Recycling`, `Service Operations`, or a blank canvas. Nest detailed sub-processes (`sub_diagram`), adjust movable/resizable system boundaries, navigate via the Canvas HUD minimap, edit flow amounts inline, and auto-arrange nodes.
- **Docked LCA Planning Agent (`src/ecolens/agent`):** Plan, clarify, and assemble product LCA pipelines directly inside the workspace with optional **No-Database Mode**, process grounding checks, clarifying questions, and canvas diagram synthesis/editing. Includes a deterministic **fertilizer pipeline** (`src/ecolens/engine/fertilizer_physics.py`) covering 8 routes (urea, AN/CAN, UAN, green/blue ammonia, phosphate, potash, compound NPK, organic/biofertilizer) with an exact NPK carrier solver, IPCC (2019) Vol. 4 Ch. 11 field emissions, and per-nutrient / per-hectare KPIs — see [`docs/fertilizer_agent_pipeline_spec.md`](docs/fertilizer_agent_pipeline_spec.md).
- **Transparent Matrix Solver (`A · B · C · f`):** Computes process scaling vectors (`s = A⁻¹f`), life cycle inventory (`g = Bs`), characterized impacts (`h = Cg`), process hotspot contributions (`C B diag(s)`), and avoided/substitution credits via negative scaling.
- **24 Built-In LCIA Categories (10 methods):** Covers IPCC AR6 (`gwp100_ar6`, 3 GHG flows), Environmental Footprint v3.1 (`ef_3_1.csv`, 10 of the 16 official categories), ReCiPe 2016 (`recipe_2016.csv`, `odp_recipe.csv`, `pm_formation_recipe.csv`), and CML categories (`acidification_cml.csv`, `eutrophication_cml.csv`, `pocp_cml.csv`), with optional normalization and weighting sets. Factor coverage and editions are listed in [`docs/method_factors_audit.md`](docs/method_factors_audit.md).
- **Validation Without Silent Errors:** Automatic Pint physical unit conversion, explicit dimension mismatch errors (never raw-amount fallbacks), mass and energy balance checks, and missing-characterization-factor warnings so zero-scored emissions are never hidden.
- **Hotspots, Sankey, Scope 1/2/3 & Uncertainty:** Interactive hotspot rankings, Sankey flow diagrams, automatic GHG Scope 1 / Scope 2 / Scope 3 breakdown, side-by-side scenario comparison, one-at-a-time sensitivity sweeps, Pedigree DQI data quality scoring, and Monte Carlo confidence intervals.
- **Imports, Exports & Databases:** Import CSV/Excel tables, parameters, or project JSON; export project JSON, openLCA JSON-LD, CSV, Markdown, or print-to-PDF reports; browse indexed EcoSpold v1 and openLCA archives in the built-in Database Explorer.

---

## Quick Start (Run Locally)

### 1. Prerequisites
- Python **3.9+** (`python3`)
- Git
- Node.js **18+** *(only required when modifying files inside `frontend/` and rebuilding `public/app-dist/`)*

### 2. Install & Start
```bash
git clone https://github.com/Kanishk-32/LCA.git
cd LCA

python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Launch the app locally using either helper:

```bash
./start.sh
# or directly with Python:
.venv/bin/python api/index.py
```

Open **<http://127.0.0.1:8000/>** in your browser.

If you serve the React app through the Vite dev server (`npm --prefix frontend run dev`, port 5173) rather than the bundled build, start the API with `ECOLENS_ENV=development` so it accepts the cross-origin request; by default CORS allows the same origin only.

### 3. Rebuilding the React Frontend *(after editing `frontend/`)*
```bash
npm --prefix frontend install
npm --prefix frontend run typecheck
npm --prefix frontend run build
```

---

## How to Use EcoLens

1. **Pick a Starting Point**
   - From the landing page (`/`), click **Start Exploring**, choose any blueprint under **Choose a Starting Structure**, open a model from **Worked Example Studies**, launch the **LCA Agent**, click **Blank Canvas**, **Resume Saved Work**, or **Import JSON**.
2. **Build & Edit Your Process Diagram (`/app.html`)**
   - Drag or click blocks and flows from the left **Library** panel onto the canvas, or ask the docked **Agent** to synthesize and refine a multi-stage pipeline.
   - Connect processes (`⇄ Connect`) to add material, energy, transport, or emission flows.
   - Click any process node or flow pill to edit amounts, units, allocation rules (`none`, `mass`, `energy`, `economic`), avoided substitution credits, formulas/parameters, data quality indicators (DQI), and citations in the right **Properties** panel.
   - Double-click a process node to model a nested internal **Sub-Process** diagram, or open **Databases** in the top bar to search background unit processes and import/solve upstream product systems.
3. **Validate Your Model (`Check`)**
   - Click **Check** in the top bar or review the bottom **Checks** dock to catch unlinked inputs, unit dimension mismatches, and mass/energy balance warnings.
4. **Calculate & Interpret Results (`Calculate` & `Compare`)**
   - Click **Calculate** to inspect total impact, **GHG Scope 1 / 2 / 3** totals, **Process Hotspots**, **Sankey** diagrams, **Show the Math** (`A`, `B`, `C`, `f`, `s`), **Missing Factors**, **Sensitivity & Monte Carlo**, and exportable **ISO Goal & Scope Reports**.
   - Click **⋮ → Save as Baseline** and **Compare** to benchmark alternative process designs side by side.

---

## Data, Databases, Desktop & Vercel Deployment Notes

- **Starter Data Included:** `data/starter/` (units, flows, 24 LCIA categories / 10 methods, grid factors, pedigree matrix, blueprints) and `data/templates/` (worked examples) are tracked in the repository and work immediately everywhere.
- **Local Background Archives (`data/databases/` & `data/packs/`):** Raw `.zip` and `.zolca` database archives placed in `data/databases/` are lazily indexed locally into SQLite (`data/databases/.index/ecolens_db.sqlite`). Both `data/databases/` and `data/packs/` are excluded in [`.gitignore`](.gitignore) due to size and third-party dataset licensing.
- **Desktop Packaging (`desktop/`):** Cross-platform desktop packaging workflows and build configuration live under `desktop/` and `.github/workflows/`.
- **Vercel Serverless Deployment:** GitHub-triggered Vercel deployments ship with the starter library, pre-built `public/app-dist/`, and templates out of the box (without `data/databases/` or `data/packs/`). If you have a compact SQLite pack at `data/packs/ecolens_pack.sqlite.gz` and permission to deploy it privately/directly, build it with `make pack` (or `python -m ecolens.databases.pack_builder`), then deploy it with the Vercel CLI — [`vercel.json`](vercel.json) includes local `data/packs/` without committing it:
  ```bash
  npx vercel login
  npx vercel link
  npx vercel --prod
  ```
  To ship the pack through a GitHub-triggered deployment instead, force-add it with `git add -f data/packs/ecolens_pack.sqlite.gz` only after confirming the upstream database licence permits redistribution.
- **Environment Configuration:** [`.env.example`](.env.example) has the common settings; [`docs/configuration.md`](docs/configuration.md) lists every `ECOLENS_*` variable with its default and effect (73 of them, checked against the code by `scripts/check_config_docs.py`).
- **Hosted Mode (`ECOLENS_HOSTED_MODE=1`):** required for a public deployment. It disables the four routes that write to the shared database store (upload, remote download, custom process create/delete) and turns on the rate limiter and a finite agent budget. Read and calculate routes are unaffected. Local and desktop runs keep every feature.
- **Container Deployment:** `Dockerfile` and `docker-compose.yml` run the engine API and the built frontend as one non-root service with a `/api/health` health check and a `/app/data/databases` volume:
  ```bash
  docker build -t ecolens .
  docker run --rm -p 8000:8000 -v "$PWD/data/databases:/app/data/databases" ecolens
  curl -fsS http://127.0.0.1:8000/api/ready
  ```
  The serverless path (Vercel, 30 s limit) stays for lightweight template calculations; an ecoinvent-sized database belongs in the container. Operations notes, including rollback and abuse response, are in [`docs/RUNBOOK.md`](docs/RUNBOOK.md).

---

## Project Architecture

```text
LCA/
├── api/
│   └── index.py              # FastAPI ASGI entrypoint for local server & Vercel
├── frontend/                 # React 19 + TypeScript + Vite + Tailwind CSS v4 source
│   └── src/
│       ├── app/              # Workspace Zustand store & state synchronization
│       ├── components/       # Shared UI & marketing site chrome (SiteNav, LeafCursor, Footer)
│       ├── entries/          # Multi-page Vite entrypoints (landing, supporting pages, workspace islands)
│       └── features/         # Hero, Product Anatomy Explorer, Agent Dock, Results Overlay, Canvas HUD
├── public/                   # Static frontend output & workspace shell
│   ├── index.html            # Landing page shell
│   ├── why-ecolens.html      # Software comparison & methodology page
│   ├── product/, how-it-works/, use-cases/, structures/, examples/, methodology/, learn/, desktop/
│   ├── app.html              # Flow-canvas workspace shell
│   ├── app-dist/             # Built Vite React bundles & stylesheet
│   ├── css/                  # Workspace styles & base layout tokens
│   ├── js/                   # Modular workspace canvas, Sankey, comparison & API integration
│   └── assets/               # Optimized photography, Earth maps & brand icons (~3.9 MB total)
├── src/ecolens/              # Python LCA backend package
│   ├── agent/                # LCA planning agent, grounding & synthesis pipeline
│   ├── api/                  # FastAPI routers (library, calculation, analysis, databases, agent)
│   ├── models/               # Pydantic schemas (nodes, edges, diagrams, methods, scopes)
│   ├── graph/                # Sub-diagram flattening, unit checks, mass/energy balances
│   ├── engine/               # Matrix builder/solver, hotspots, scopes, Monte Carlo, sensitivity
│   ├── databases/            # EcoSpold v1, openLCA JSON-LD, .zolca & SQLite product system solver
│   └── data_io/              # CSV/Excel importers, openLCA exporters, ISO reports, paths
├── data/
│   ├── starter/              # Built-in flows, units, impact methods, scopes, blueprints
│   └── templates/            # Worked LCA example diagrams
├── desktop/                  # Desktop app wrapper & packaging assets
├── docs/                     # Methodology, data provenance, audits, agent spec, glossary & integrations
│   ├── methodology.md        # Leontief matrix math, units, normalization/weighting & ISO checks
│   ├── data_sources.md       # Starter catalogues, template provenance & local database notes
│   ├── citation_audit.md     # Per-flow literature & DOI verification audit across templates
│   ├── openlca_benchmark.md  # External openLCA 2.x export & comparison protocol
│   ├── assets_licences.md    # Visual asset, font & icon licensing inventory
│   ├── output_pipeline.md    # End-to-end backend-to-UI calculation & reporting trace
│   ├── lca_agent_spec.md     # Implemented architecture of the universal LCA planning agent
│   ├── levels.md             # EcoLens capability progression (Level 1–3)
│   ├── user_guide.md         # 10-minute workflow quickstart
│   ├── glossary.md           # In-app LCA terminology & matrix mappings
│   ├── fix_report.md         # Summary report of research-readiness changes and checks
│   └── integrations/         # openLCA, One Click LCA & IAPP workbook adapters
├── scripts/                  # Importers, pack builder, openLCA & Brightway/reference cross-checks
└── tests/                    # Backend, engine, API & headless Chromium UI test suites
```

---

## Core API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health` | Service liveness check |
| `GET` | `/api/config` | Runtime defaults for methods, tolerances & limits |
| `GET` | `/api/library/{kind}` | Starter `processes`, `flows`, `units`, `methods`, `scopes`, `grid_regions` |
| `GET` | `/api/blueprints` | Generic starting lifecycle skeletons |
| `GET` | `/api/templates` | Worked example LCA projects |
| `GET` | `/api/docs/glossary` | Parsed glossary terms from `docs/glossary.md` |
| `GET` | `/api/agent/status` | LCA planning agent readiness and active database availability |
| `POST` | `/api/agent/suggest`, `/api/agent/turn`, `/api/agent/explain` | Multi-turn LCA pipeline planning, clarifying questions & synthesis |
| `POST` | `/api/check` | Structure, unit conversion & mass/energy balance validation |
| `POST` | `/api/calculate` | Full matrix solve (`A`, `B`, `C`, `f`, `s`), Scope 1/2/3 & hotspots |
| `POST` | `/api/compare` | Side-by-side baseline vs. alternative comparison |
| `POST` | `/api/explain` | Matrix inspection (`s = A^-1 f`, step-by-step math) |
| `POST` | `/api/missing-factors` | Uncharacterized elementary flows alert report |
| `POST` | `/api/sensitivity` | One-at-a-time parameter sensitivity sweep |
| `POST` | `/api/montecarlo` | Uncertainty simulation using Pedigree DQI |
| `POST` | `/api/import`, `/api/import/parameters` | CSV / Excel flow & parameter importers |
| `POST` | `/api/export/jsonld`, `/api/export/csv`, `/api/report` | Export openLCA JSON-LD, CSV & reports |
| `GET` | `/api/databases`, `/api/databases/processes` | Indexed database inventory & process search |
| `POST` | `/api/databases/calculate` | Solve upstream openLCA/EcoSpold product systems |

---

## Running Tests & Verification

Install dev and cross-check verification dependencies (`pytest`, `pytest-cov`, `httpx`, `uvicorn`, `websockets`, `bw2calc`, `bw_processing`), or reproduce the exact pinned environment from [`requirements.lock`](requirements.lock):

```bash
pip install -e ".[dev,verify]"
# or pinned lockfile:
pip install -r requirements.lock && pip install -e . --no-deps
```

Run the full reproducible verification pipeline (`compileall`, `benchmark_openlca.py`, `crosscheck_brightway.py --require-brightway`, and backend tests with coverage):

```bash
make reproduce
```

Run the end-to-end headless Chrome UI suite (requires local Google Chrome / Chromium):

```bash
.venv/bin/python -m pytest tests/test_ui_browser.py -v
```

Verify React frontend types, production bundle, and legacy JS syntax:

```bash
npm --prefix frontend run typecheck && npm --prefix frontend run build
find public/js -name '*.js' -print0 | xargs -0 -n1 node --check
```

Run the frontend unit tests and the end-to-end test (the e2e run starts the API itself):

```bash
npm --prefix frontend test          # Vitest: diagram store, formatting, data status
npm --prefix frontend run test:e2e  # Playwright: template → calculate → export → re-import
```

Lint and type-check without re-litigating the existing code (new findings fail, the
recorded baseline in `ci/` is tolerated):

```bash
python scripts/check_quality.py
```

Measure solver scaling (writes `paper/results/scale_table.md`):

```bash
python scripts/benchmark_scale.py --write-markdown paper/results/scale_table.md
```

Run the deterministic LCA Agent benchmark (writes JSON/Markdown reports and enforces the suite's CI thresholds):

```bash
python scripts/benchmark_agent.py --check-thresholds \
  --json docs/agent_benchmark_baseline.json --markdown docs/agent_benchmark_baseline.md
```

---

## Limitations & Scope

- **Starter Data, Blueprints & Templates:** Structural skeletons under `data/starter/blueprints/` (`data_status: "structural"`) use placeholder amounts, and starter `background_lci.csv` profiles are generic averages (no proprietary licensed databases such as ecoinvent are bundled). All six worked templates (`data/templates/*.json`) carry `data_status: "derived"` (adapted from literature/IPCC equations or paywalled tables awaiting full-text verification; see [`docs/citation_audit.md`](docs/citation_audit.md)); facility reporting still requires measured primary data.
- **Regional & Relative Impact Potential:** Characterized LCIA indicators measure relative potential environmental impacts under IPCC AR6, EF v3.1, ReCiPe 2016, and CML factors—not site-specific risk predictions—and localized non-climate characterization factors use global-average midpoint defaults unless replaced with regionalized CFs.
- **Scale:** the solver is dense (`8·N²` bytes for the technomatrix) and the condition-number check is an SVD, so a 5,000-process system takes about 12 s and 200 MB; a 20,000-process ecoinvent-sized study does not fit a normal machine. Measured: [`paper/results/scale_table.md`](paper/results/scale_table.md); the proposed fix is [`docs/perf_proposal.md`](docs/perf_proposal.md) and is not yet implemented.
- **External Benchmark Scope:** Automated CI verifies matrix inversion, recycle loops, mass/energy/economic allocation, negative-scaling credits, and Monte Carlo propagation against closed-form analytical solutions, independent NumPy linear solves, shared JSON-LD/EcoSpold product systems, and live `bw2calc.LCA`. Full external database parity against local BAFU-2026 archives runs locally when proprietary archives are present in `data/databases/`, and skips in CI because third-party archives are excluded from Git.
- **ISO 14040/14044 Comparative Assertions:** EcoLens structures Goal & Scope metadata, checks balances/units, and warns when comparative assertions lack a declared critical review type, but software output alone does not substitute for an independent external critical review.
- **Fertilizer Factor Provenance:** The fertilizer physics module labels every constant `derived` (recomputed from stoichiometry), `literature` (cited in [`docs/citation_audit.md`](docs/citation_audit.md)), `assumption`, or `placeholder`. The phosphate-runoff fraction (`0.015`), the wet/dry `EF4` refinements, the NOx volatilization split (`0.05`), and the NBPT/DCD inhibitor reductions (`0.50`/`0.35`) are screening values, not audited factors: replace them with site data before reporting eutrophication, acidification, or mitigation claims. Golden regression values and their limits are listed in [`docs/fertilizer_agent_pipeline_spec.md`](docs/fertilizer_agent_pipeline_spec.md) §8–§9.

---

## License

This project is open-source software licensed under the **Apache License 2.0 (`Apache-2.0`)** — see the [`LICENSE`](LICENSE) file for the complete legal text (`https://www.apache.org/licenses/LICENSE-2.0`). See [`CITATION.cff`](CITATION.cff) for academic citation metadata and [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) for third-party software and dataset notices.

```text
Copyright 2026 Kanishk-32
Licensed under the Apache License, Version 2.0
```

- **Third-party LCA datasets:** Any background life cycle inventory databases or impact factor datasets (such as BAFU, USLCI, Agribalyse, OWID/Ember, or ecoinvent) remain governed by their own respective upstream source terms and licenses.
