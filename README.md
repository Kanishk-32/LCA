# EcoLens: A Visual, Flow-Based Life Cycle Assessment (LCA) Platform

> Draw your production process as a flow diagram. EcoLens turns it into a standards-based LCA calculation and shows where the environmental impact comes from.
>
> Inspired by the visual, material-and-energy-flow style of tools like Umberto, but simpler to start with and built for the browser.
>
> **Stack:** Python calculation engine + HTML/CSS/JavaScript interface, deployed on Vercel.
> **Levels:** Level 1 is a basic, no-AI tool for small companies. Level 2 adds flexibility for industry. Level 3 adds AI/ML.

---

## 1. Vision

| Goal | What it means in practice |
|---|---|
| Very user friendly | A new user can build a working footprint in under 30 minutes, without LCA training |
| Highly flexible | Handles anything from a bakery to an ammonia-urea plant using the same building blocks |
| Industry flow, Umberto style | The diagram is the model: boxes are processes, arrows are material/energy flows |
| Clear visualization | Flow diagram, Sankey, hotspot charts, and side-by-side scenarios |
| Grows with the user | Level 1 basic for small companies, then deeper analysis, then AI/ML |

## 2. The three levels

### Level 1: Basic (build first)
For small companies and first-time users.

- Drag-and-drop flow editor with a small set of node types
- Guided project wizard and ready-made templates
- Material, energy and emission flows with units
- Automatic unit conversion and mass-balance check
- Climate impact only (GWP100, cradle-to-gate)
- Total footprint, hotspot ranking, Sankey diagram
- One scenario comparison (baseline vs change)
- Report export (Markdown and print-to-PDF)
- Projects saved in the browser, import/export as JSON

### Level 2: Flexible (industry features)
For consultants, engineers and larger sites.

- Sub-processes (double-click a box to open the detailed flow inside)
- Parameters and formulas (e.g. `gas_use = 35 * tonnes_urea`)
- Multiple impact categories (acidification, eutrophication, water, resource use)
- Co-products and allocation options (mass, energy, economic, system expansion)
- Time periods (monthly or yearly data per process)
- Multiple scenarios and sensitivity analysis
- Monte Carlo uncertainty analysis
- Library management: custom processes, flows, units and impact methods
- Import/export: CSV, Excel, and a standard exchange format (olca JSON-LD, later)
- Accounts, cloud-saved projects, version history (requires a database)

### Level 3: AI/ML (after Levels 1 and 2 work)
Ground rule: **AI and ML help the user prepare data and understand results. They are never inside the core calculation, and the user confirms every suggestion.**

| Feature | What it does |
|---|---|
| Smart import | Reads a messy spreadsheet, bill of materials or invoice and proposes flows and amounts |
| Factor matching | Suggests the closest library process or emission factor, with a confidence score |
| Gap filling | Estimates missing values from similar processes and flags them as estimates |
| Data anomaly detection | Flags suspicious entries (unit mistakes, outliers, mass-balance breaks) |
| Baseline and trend models | Predicts expected energy/emissions from production and conditions, and spots deviations |
| Impact attribution | Estimates the effect of a change using before/after data (causal methods) |
| Scenario suggestions | Proposes and ranks reduction options (fuel switch, efficiency, supplier change) using surrogate models |
| Plain-language explanation | Writes a summary of the results using only the calculated numbers |

## 3. How the diagram maps to the LCA math

The diagram is not just a picture. Every element becomes part of the standard matrix calculation.

| Diagram element | Meaning | LCA matrix |
|---|---|---|
| Process box | A step that converts inputs to outputs | Column of **A** and **B** |
| Product / material arrow between boxes | Goods exchanged between steps | Entries in **A** (technosphere) |
| Energy arrow | Electricity, heat, fuel exchanged | Entries in **A** |
| Arrow to the "Environment" node | Emissions and resource use | Entries in **B** (biosphere) |
| Final product box | What you deliver | Demand vector **f** |
| Impact method | Weights for each emission | **C** (characterization) |

```
s = A^-1 f          scaling of every box
g = B s             total emissions and resource use
h = C g             impact (e.g. kg CO2e)
h_j = C B diag(s)   contribution of each box (the hotspot view)
```

- Signs: outputs positive, inputs negative in A.
- The engine validates that A is square and solvable, and explains problems in plain language ("Step X needs natural gas but nothing supplies it").
- Example climate factors (IPCC AR6, GWP100): CO2 = 1, fossil CH4 = 29.8, N2O = 273. Verify against the official source before relying on them.

## 4. The visual interface

### 4.1 Layout

```
┌──────────────────────────────────────────────────────────────────────────┐
│ EcoLens   Project: Urea demo            [Check] [Calculate] [Compare] [⋮]│
├──────────┬───────────────────────────────────────────────┬───────────────┤
│ LIBRARY  │                  FLOW CANVAS                  │  PROPERTIES   │
│          │                                               │               │
│ Sources  │  [Gas supply]──gas──►[Ammonia plant]──NH3──►  │ Selected:     │
│ Process  │        │                  │                   │ Ammonia plant │
│ Energy   │     [Grid]──kWh──────────►│        [Urea]──►[Product]         │
│ Transport│                           └─CO2──►            │ Inputs        │
│ Waste    │                                               │ Outputs       │
│ Product  │                                               │ Emissions     │
│ Templates│   (drag items in, draw arrows between them)   │ Source/notes  │
├──────────┴───────────────────────────────────────────────┴───────────────┤
│ Checks: ✔ units ok   ⚠ Urea plant: mass balance off by 4%   ✖ Grid unlinked│
└──────────────────────────────────────────────────────────────────────────┘
```

### 4.2 Node types (Level 1)

| Node | Icon idea | Purpose |
|---|---|---|
| Source | Source/tap | Raw material or energy entering from outside (gas, water, electricity grid) |
| Process | Box | Converts inputs to outputs (reforming, synthesis, mixing) |
| Transport | Truck/ship | Moves goods; distance and mode |
| Product | Flag | The final product (defines the functional unit) |
| Waste / Emission | Chimney/bin | Leaves the system to the environment |
| Boundary | Dashed frame | Marks what is inside the study |

### 4.3 Usability rules
- One obvious next step at all times (wizard on first use, checklist later)
- Drag from the library, snap arrows between ports, click an arrow to type the amount
- Units always visible; wrong units explained in plain words
- Live checks panel (unlinked inputs, missing amounts, mass-balance mismatch)
- Undo/redo, zoom, auto-layout, keyboard shortcuts
- Color-coded flows: material, energy, emission
- Arrow thickness scales with flow size when viewing results
- Works on laptop and tablet; accessible colors and labels

### 4.4 Visualizations
| View | Purpose | Level |
|---|---|---|
| Flow diagram | The model itself | 1 |
| Sankey | Flow sizes through the system | 1 |
| Hotspot bar / waterfall | Which steps contribute most | 1 |
| Scenario comparison | Baseline vs alternative | 1 |
| Heat-colored diagram | Boxes shaded by impact share | 1 |
| Uncertainty ranges | Box plots / intervals | 2 |
| Time trends | Monthly impacts | 2 |
| Baseline vs actual with alerts | Deviation tracking | 3 |

## 5. Architecture

```
┌───────────────────────────┐      JSON over HTTPS      ┌───────────────────────────┐
│ Browser (HTML/CSS/JS)     │ ────────────────────────► │ Python API (FastAPI)      │
│  - flow editor (canvas)   │                           │  - validate               │
│  - charts, Sankey         │ ◄──────────────────────── │  - graph → A, B, C, f     │
│  - state in localStorage  │      results JSON         │  - solve, contributions   │
└───────────────────────────┘                           └───────────────────────────┘
  static files on Vercel                                  Vercel Python serverless function
```

Design decisions:
- **The diagram is the data.** The editor saves a graph (nodes + edges) as JSON. The API converts the graph into matrices.
- **Stateless API at Level 1.** The browser sends the whole project; the engine returns results. Serverless functions on Vercel do not provide a persistent writable filesystem (verify in current docs), so no database is needed at Level 1.
- **Starter library is read-only** and bundled with the app.
- **Reports are generated in the browser.**
- **Level 2 adds a database** (for accounts and cloud projects). Choose a hosted option (for example a managed PostgreSQL service) rather than running your own.
- **Level 3 ML** runs as separate Python endpoints, clearly labeled as suggestions.
- **Keep the engine light.** Write a small NumPy engine yourself. Use Brightway only on your laptop to cross-check results on test systems.

### Suggested frontend libraries (evaluate before committing)
| Need | Candidates | Note |
|---|---|---|
| Flow editor | Cytoscape.js, or a node-editor library such as Drawflow | I have not tested these; do a 2-day prototype with two options and choose |
| Sankey | d3-sankey (D3) | Works with plain JavaScript |
| Charts | Chart.js or Apache ECharts | Either is fine |
| Icons | Any SVG icon set | Check licenses |

Use plain JavaScript modules at first. A framework can be added later if the UI grows complex.

## 6. Project structure

```
ecolens/
├── README.md
├── LICENSE
├── vercel.json
├── requirements.txt
├── pyproject.toml
├── Makefile
├── .gitignore
│
├── api/
│   └── index.py                  # FastAPI app (Vercel function entry)
│
├── src/ecolens/                  # Python engine
│   ├── models/
│   │   ├── node.py               # process, source, product, emission...
│   │   ├── edge.py               # flow between nodes
│   │   ├── flow.py               # flow definitions (material, energy, emission)
│   │   ├── project.py
│   │   └── impact_method.py
│   ├── units/
│   │   └── converter.py
│   ├── graph/
│   │   ├── parser.py             # diagram JSON → internal graph
│   │   ├── balance.py            # mass and energy balance checks
│   │   └── validation.py         # unlinked inputs, cycles, missing amounts
│   ├── engine/
│   │   ├── matrices.py           # graph → A, B, C, f
│   │   ├── solver.py             # s, g, h
│   │   ├── contributions.py      # per-box and per-flow contributions
│   │   ├── allocation.py         # Level 2
│   │   ├── parameters.py         # Level 2: formulas and parameters
│   │   └── uncertainty.py        # Level 2: Monte Carlo
│   ├── scenarios/
│   │   └── compare.py
│   ├── data_io/
│   │   ├── library.py
│   │   ├── importers.py          # CSV/Excel now; JSON-LD later
│   │   └── project_schema.py
│   ├── ml/                       # Level 3 only
│   │   ├── parsing.py            # smart import
│   │   ├── matching.py           # factor matching
│   │   ├── gapfill.py
│   │   ├── anomaly.py
│   │   ├── baseline.py
│   │   ├── causal.py
│   │   └── suggestions.py
│   └── utils/
│
├── data/
│   ├── starter/
│   │   ├── processes.csv
│   │   ├── flows.csv
│   │   ├── units.csv
│   │   └── methods/gwp100_ar6.csv
│   └── templates/
│       ├── bakery.json           # small-company example
│       ├── packaging.json
│       └── ammonia_urea.json     # industry example (placeholder numbers)
│
├── public/
│   ├── index.html                # landing + template chooser
│   ├── app.html                  # main workspace (editor + results)
│   ├── css/
│   │   ├── base.css
│   │   ├── layout.css
│   │   ├── components.css
│   │   ├── editor.css            # canvas, nodes, ports, edges
│   │   └── print.css
│   ├── js/
│   │   ├── api.js
│   │   ├── state.js              # project state, undo/redo, localStorage
│   │   ├── editor/
│   │   │   ├── canvas.js         # pan, zoom, selection
│   │   │   ├── nodes.js          # node types and rendering
│   │   │   ├── edges.js          # flows, arrows, labels
│   │   │   ├── library-panel.js  # drag-and-drop palette
│   │   │   ├── properties.js     # right-hand properties panel
│   │   │   └── layout.js         # auto-layout
│   │   ├── checks.js             # live checks panel
│   │   ├── wizard.js
│   │   ├── results/
│   │   │   ├── sankey.js
│   │   │   ├── hotspots.js
│   │   │   ├── heatmap.js        # color diagram by impact
│   │   │   └── compare.js
│   │   ├── report.js
│   │   └── utils.js
│   └── assets/icons/
│
├── tests/
│   ├── test_units.py
│   ├── test_graph.py
│   ├── test_balance.py
│   ├── test_matrices.py
│   ├── test_solver.py
│   ├── test_contributions.py
│   ├── test_api.py
│   └── fixtures/
│       ├── textbook_example.json
│       └── brightway_crosscheck.json
│
├── docs/
│   ├── user_guide.md
│   ├── methodology.md
│   ├── glossary.md
│   ├── data_sources.md
│   └── levels.md
│
└── scripts/
    ├── build_library_json.py
    └── crosscheck_brightway.py   # run on laptop only
```

## 7. Data format (the diagram as JSON)

```json
{
  "project": { "name": "Urea demo", "functional_unit": { "node": "urea_product", "amount": 1, "unit": "t" }, "method": "gwp100_ar6" },
  "nodes": [
    { "id": "gas_supply", "type": "source", "name": "Natural gas supply", "x": 80, "y": 120 },
    { "id": "ammonia", "type": "process", "name": "Ammonia plant", "x": 320, "y": 120 },
    { "id": "urea", "type": "process", "name": "Urea plant", "x": 560, "y": 120 },
    { "id": "urea_product", "type": "product", "name": "Urea", "x": 800, "y": 120 },
    { "id": "env", "type": "environment", "name": "Environment", "x": 560, "y": 320 }
  ],
  "edges": [
    { "from": "gas_supply", "to": "ammonia", "flow": "natural_gas", "kind": "material", "amount": 0.0, "unit": "m3" },
    { "from": "ammonia", "to": "urea", "flow": "ammonia", "kind": "material", "amount": 0.0, "unit": "t" },
    { "from": "urea", "to": "env", "flow": "co2_fossil", "kind": "emission", "amount": 0.0, "unit": "kg" }
  ]
}
```

All amounts above are placeholders. Replace with real data and always record a `source` for each edge.

## 8. API endpoints

| Method | Path | Purpose | Level |
|---|---|---|---|
| GET | `/api/library/{processes,flows,units,methods}` | Starter library | 1 |
| GET | `/api/templates` | Example projects | 1 |
| POST | `/api/check` | Validate diagram, units, balance; return plain-language issues | 1 |
| POST | `/api/calculate` | Total impact, per-box contributions, flow results | 1 |
| POST | `/api/compare` | Two scenarios and differences | 1 |
| POST | `/api/montecarlo` | Uncertainty analysis | 2 |
| POST | `/api/import` | Parse CSV/Excel into flows | 2 |
| POST | `/api/ml/parse`, `/api/ml/match`, `/api/ml/anomaly`, `/api/ml/suggest` | AI/ML helpers (suggestions only) | 3 |

## 9. Validation plan

| Check | Method |
|---|---|
| Math correctness | Hand-solved textbook example |
| Cross-tool agreement | Same small systems run in Brightway (and openLCA if possible); results compared |
| Units | Conversion and dimension-error tests |
| Balance | Tests for mass-balance tolerance and reporting |
| Graph problems | Tests for unlinked inputs, loops, singular matrices |
| Contributions | Sum of box contributions equals total |
| Diagram round trip | Save/load JSON gives identical diagram and results |
| API contract | Request/response schema tests |
| UI | Manual checklist, then browser automation later |
| Usability | Test with 3 to 5 non-LCA users doing a template task; note where they get stuck |

Why cross-checking matters: published comparisons report that different LCA tools can give different results from similar inputs. Treat reproducibility as a core feature.

## 10. Data and licensing

| Source | Use | Note |
|---|---|---|
| openLCA Nexus free datasets | Starter processes | Check each dataset license |
| USLCI, Agribalyse | Starter processes | Check terms |
| DEFRA/UK conversion factors | Energy and transport | Free yearly data |
| IPCC AR6 and EFDB | Characterization factors | Cite version |
| ecoinvent and other commercial databases | Background data | Restrictive terms for interactive tools; do not bundle. Revisit only with proper licensing |
| Company data | Foreground data | Only with permission |

Notes:
- This is an **independent implementation** of the standard LCA method. Do not copy code or databases from other tools without checking licenses.
- Starter data is generic. Label results "generic data" unless site-specific data is entered.
- The Indorama sustainability report can be used for context and sanity checks, but results must not be presented as Indorama's own.

## 11. Local development

```bash
git clone <your-repo-url> ecolens
cd ecolens
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install -e .
python scripts/build_library_json.py
uvicorn api.index:app --reload --port 8000
```

In a second terminal:

```bash
cd public
python -m http.server 3000
```

Or run both with the Vercel CLI: `npm i -g vercel` then `vercel dev`.

`requirements.txt` (Level 1):

```
fastapi
numpy
pydantic
pint
pytest
httpx
```

Add `scipy`, `pandas`, `openpyxl` at Level 2 and `scikit-learn` (plus any LLM or embedding client) at Level 3. Check Vercel function size limits as dependencies grow; heavy ML may need a separate service.

## 12. Deployment on Vercel

1. Push to GitHub.
2. Import the repo in Vercel (static `public/` plus Python function in `api/`).
3. Configure `vercel.json` so `/api/*` goes to the Python function and everything else serves `public/`.
4. Deploy. Pushes to `main` redeploy; pull requests get preview URLs.

Verify against current Vercel docs: Python function size and timeout limits, cold starts, and CORS if the API is on a different domain.

## 13. Roadmap

### Level 1: Basic
| Phase | Deliverable | Rough time |
|---|---|---|
| 1.1 | Data model, unit converter, graph parser | 1 to 2 weeks |
| 1.2 | Matrix engine, solver, textbook test | 1 to 2 weeks |
| 1.3 | Balance and validation checks | 1 week |
| 1.4 | FastAPI endpoints, starter library, GWP100 | 1 week |
| 1.5 | Editor prototype (compare 2 libraries), canvas with nodes and edges | 2 to 3 weeks |
| 1.6 | Properties panel, library panel, live checks, undo/redo | 2 weeks |
| 1.7 | Results: hotspots, Sankey, heat-colored diagram, compare | 2 weeks |
| 1.8 | Wizard, templates, report export | 1 to 2 weeks |
| 1.9 | Brightway cross-check, usability testing, deploy | 1 to 2 weeks |

### Level 2: Flexible (after Level 1 is used by real people)
Sub-processes, parameters, more impact categories, allocation, scenarios, Monte Carlo, imports, accounts and cloud storage.

### Level 3: AI/ML
Start with smart import and factor matching (highest value for small companies), then anomaly detection, baseline models, causal impact, and suggestions.

Rough total for Level 1, part time: about 4 to 5 months. This is an estimate, not a promise.

## 14. Risks and limitations

| Risk | Mitigation |
|---|---|
| Data quality | Show sources, flag generic vs site-specific data, offer uncertainty at Level 2 |
| Scope creep | Ship Level 1 before starting Level 2; keep the node types few |
| Editor complexity | Prototype two libraries first; keep the editor code separate from calculation code |
| Wrong results | Test against hand calculations and Brightway; show checks before calculating |
| Co-products and loops (e.g. ammonia plant CO2 feeding urea) | Decide and document the boundary and allocation rule; Level 1 templates use a simple documented approach |
| Browser-only storage | Export/import JSON; cloud saves at Level 2 |
| AI errors | Suggestions only, user confirms, calculations stay deterministic |
| Licensing | Use open data; no bundled commercial databases |

## 15. References

- Heijungs and Suh, *The Computational Structure of Life Cycle Assessment*
- ISO 14040 and ISO 14044
- IPCC AR6 Working Group I (GWP values)
- GHG Protocol product life cycle guidance
- Documentation for Brightway and openLCA (for cross-checking and data exchange)

## 16. License

MIT (change as needed; verify upstream data licenses separately).

## 17. Author

Your name, B.Tech CSE (AI/ML). Contact and links here.
# PCA
