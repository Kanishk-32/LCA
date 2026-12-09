# ECO Lens

**Transparent, Visual Flow-Based Life Cycle Assessment (LCA)**

ECO Lens is a web-based Life Cycle Assessment platform where your process flow diagram *is* the mathematical model. Draw production steps, connect material, energy, and emission flows, validate mass and energy balances, and solve standards-aligned matrix LCA (`s = A⁻¹f`, `g = Bs`, `h = Cg`) with full transparency from every number back to its source.

- **Live Deployment:** <https://lca-gilt.vercel.app/>
- **License:** [PolyForm Noncommercial License 1.0.0](LICENSE) *(Required Notice: Copyright (c) 2026 Kanishk-32)*

---

## Key Capabilities

- **Visual Flow Canvas & Lifecycle Blueprints:** Start from `Cradle-to-Gate`, `Cradle-to-Grave`, `Gate-to-Gate`, `Circular Recycling`, `Service Operations`, or a blank canvas. Nest detailed sub-processes (`sub_diagram`), edit flow amounts inline, and auto-arrange nodes.
- **Transparent Matrix Solver (`A · B · C · f`):** Computes process scaling vectors (`s = A⁻¹f`), life cycle inventory (`g = Bs`), characterized impacts (`h = Cg`), process hotspot contributions (`C B diag(s)`), and avoided/substitution credits via negative scaling.
- **24 Built-In Impact Methods:** Covers IPCC AR6 (`gwp100_ar6`), Environmental Footprint v3.1 (`ef_3_1.csv`), ReCiPe 2016 (`recipe_2016.csv`, `odp_recipe.csv`, `pm_formation_recipe.csv`), and CML categories (`acidification_cml.csv`, `eutrophication_cml.csv`, `pocp_cml.csv`), with optional normalization and weighting sets.
- **Validation Without Silent Errors:** Automatic Pint physical unit conversion, explicit dimension mismatch errors (never raw-amount fallbacks), mass and energy balance checks, and missing-characterization-factor warnings so zero-scored emissions are never hidden.
- **Hotspots, Sankey, Scope 1/2/3 & Uncertainty:** Interactive hotspot rankings, Sankey flow diagrams, automatic GHG Scope 1 / Scope 2 / Scope 3 breakdown, side-by-side scenario comparison, one-at-a-time sensitivity sweeps, Pedigree DQI data quality scoring, and Monte Carlo confidence intervals.
- **Imports, Exports & Databases:** Import CSV/Excel tables, parameters, or project JSON; export project JSON, openLCA JSON-LD, CSV, Markdown, or print-to-PDF reports; browse indexed EcoSpold v1 and openLCA archives in the built-in Database Explorer.

---

## Quick Start (Run Locally)

### 1. Prerequisites
- Python **3.9+** (`python3`)
- Git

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

---

## How to Use ECO Lens

1. **Pick a Starting Point**
   - From the landing page (`/`), click **Start Your LCA** or **Start Cradle-to-Gate**, choose any blueprint under **Choose a Starting Structure**, open a model from **Worked Example Studies**, click **Blank Canvas**, **Resume Saved Work**, or **Import JSON**.
2. **Build & Edit Your Process Diagram (`/app.html`)**
   - Drag or click blocks and flows from the left **Library** panel onto the canvas.
   - Connect processes (`⇄ Connect`) to add material, energy, transport, or emission flows.
   - Click any process node or flow pill to edit amounts, units, allocation rules (`none`, `mass`, `energy`, `economic`), avoided substitution credits, formulas/parameters, data quality indicators (DQI), and citations in the right **Properties** panel.
   - Double-click a process node to model a nested internal **Sub-Process** diagram, or open **Databases** in the top bar to search background unit processes and import/solve upstream product systems.
3. **Validate Your Model (`Check`)**
   - Click **Check** in the top bar or review the bottom **Checks** dock to catch unlinked inputs, unit dimension mismatches, and mass/energy balance warnings.
4. **Calculate & Interpret Results (`Calculate` & `Compare`)**
   - Click **Calculate** to inspect total impact, **GHG Scope 1 / 2 / 3** totals, **Process Hotspots**, **Sankey** diagrams, **Show the Math** (`A`, `B`, `C`, `f`, `s`), **Missing Factors**, **Sensitivity & Monte Carlo**, and exportable **ISO Goal & Scope Reports**.
   - Click **⋮ → Save as Baseline** and **Compare** to benchmark alternative process designs side by side.

---

## Data, Databases & Vercel Deployment Notes

- **Starter Data Included:** `data/starter/` (units, elementary flows, 24 impact methods, grid factors, pedigree matrix, blueprints) and `data/templates/` (5 worked examples) are tracked in the repository and work immediately everywhere.
- **Local Background Archives (`data/databases/` & `data/packs/`):** Raw `.zip` and `.zolca` database archives placed in `data/databases/` are lazily indexed locally into SQLite (`data/databases/ecolens_index.sqlite`). Both `data/databases/` and `data/packs/` are excluded in [`.gitignore`](.gitignore) due to size and third-party dataset licensing.
- **Vercel Serverless Deployment:** GitHub-triggered Vercel deployments ship with the starter library and templates out of the box (without `data/databases/` or `data/packs/`). If you have a compact SQLite pack at `data/packs/ecolens_pack.sqlite.gz` and permission to deploy it privately/directly, build it with `make pack` (or `python -m ecolens.databases.pack_builder`), then deploy it with the Vercel CLI — [`vercel.json`](vercel.json) and [`.vercelignore`](.vercelignore) include local `data/packs/` without committing it:
  ```bash
  npx vercel login
  npx vercel link
  npx vercel --prod
  ```
  To ship the pack through a GitHub-triggered deployment instead, force-add it with `git add -f data/packs/ecolens_pack.sqlite.gz` only after confirming the upstream database licence permits redistribution.
- **Environment Configuration:** See [`.env.example`](.env.example) for optional `ECOLENS_*` environment variables (default method, tolerances, Monte Carlo iterations, search limits, CORS origins, and database license labels).

---

## Project Architecture

```text
LCA/
├── api/
│   └── index.py              # FastAPI ASGI entrypoint for local server & Vercel
├── public/                   # Frontend UI (static CDN assets + interactive workspace)
│   ├── index.html            # Editorial landing page & interactive pipeline preview
│   ├── app.html              # Flow-canvas editor, Database Explorer & Results workspace
│   ├── css/                  # Design tokens, layout, components, landing & print styles
│   ├── js/                   # Modular ES6 canvas, results, Sankey, comparison & API client
│   └── assets/               # Landing photography assets
├── src/ecolens/              # Python LCA backend package
│   ├── api/                  # FastAPI routers (library, calculation, analysis, databases)
│   ├── models/               # Pydantic schemas (nodes, edges, diagrams, methods, scopes)
│   ├── graph/                # Sub-diagram flattening, unit checks, mass/energy balances
│   ├── engine/               # Matrix builder/solver, hotspots, scopes, Monte Carlo, sensitivity
│   ├── databases/            # EcoSpold v1, openLCA JSON-LD, .zolca & SQLite product system solver
│   └── data_io/              # CSV/Excel importers, openLCA exporters, ISO reports, paths
├── data/
│   ├── starter/              # Built-in flows, units, impact methods, scopes, blueprints
│   └── templates/            # Worked LCA example diagrams
├── docs/
│   └── glossary.md           # In-app LCA terminology & matrix mappings
├── scripts/                  # CLI import & openLCA benchmark utilities
└── tests/                    # Backend, engine, API & headless browser UI test suites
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

## Running Tests

Install dev dependencies (`pytest`, `httpx`, `uvicorn`, `websockets`):

```bash
pip install -e ".[dev]"
```

Run the Python backend & engine test suite:

```bash
.venv/bin/python -m pytest -q --ignore=tests/test_ui_browser.py
```

Run the end-to-end headless Chrome UI suite (requires local Google Chrome / Chromium):

```bash
.venv/bin/python -m pytest tests/test_ui_browser.py -v
```

Syntax-check all JavaScript modules:

```bash
find public/js -name '*.js' -print0 | xargs -0 -n1 node --check
```

---

## License

This project is licensed under the **PolyForm Noncommercial License 1.0.0** — see the [`LICENSE`](LICENSE) file for the complete legal text (`https://polyformproject.org/licenses/noncommercial/1.0.0`).

```text
Required Notice: Copyright (c) 2026 Kanishk-32
```

- **Permitted uses:** Noncommercial use, personal study, academic research, educational institutions, public environmental/charitable organizations, experimentation, and hobby projects.
- **Restrictions:** Commercial use is **not** permitted under this license without separate permission from the copyright holder.
- **Third-party LCA datasets:** Any background life cycle inventory databases or impact factor datasets (such as BAFU, USLCI, Agribalyse, or ecoinvent) remain subject to their own respective source terms and licenses.
