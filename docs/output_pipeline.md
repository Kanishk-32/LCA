# How EcoLens Calculates and Displays Outputs

This document traces the complete path from a flow diagram in the browser to the numbers and charts shown in EcoLens.

---

## 1. End-to-End Pipeline

```text
Flow Diagram JSON (nodes + edges + project metadata)
        │
        ▼
[1] Boundary Scope Filter       (src/ecolens/graph/scope.py)
        │
        ▼
[2] Validation & Mass Balance   (src/ecolens/graph/validation.py, balance.py)
        │
        ▼
[3] Matrix Builder (A, B, C, f) (src/ecolens/engine/matrices.py)
     + Auto Background LCI      (data/starter/background_lci.csv)
        │
        ▼
[4] Linear Solver (s, g, h)     (src/ecolens/engine/solver.py)
        │
        ▼
[5] Contributions, GHG Scopes,  (src/ecolens/engine/contributions.py, ghg_scopes.py)
    Multi-Category & Quality
        │
        ▼
[6] API JSON Response           (api/index.py -> CalculateResponse)
        │
        ▼
[7] Browser UI Rendering        (public/js/checks.js, main.js, results/*, report.js)
```

---

## 2. Backend Calculation (`api/index.py` & `src/ecolens/`)

### Step 1: Boundary Scope Filtering (`POST /api/check`, `POST /api/calculate`)
- `_resolve_scoped_diagram` checks `diagram.project.scope` (from [scopes.csv](file:///Users/kanishkgupta/Desktop/Projects%20%E2%9D%A4%EF%B8%8F/LCA/data/starter/scopes.csv)).
- `apply_boundary_scope()` keeps only nodes whose `stage` (explicit or inferred from `node.type`) is in `included_stages` (`cradle`, `gate`, `use`, `grave`) plus `environment` and `boundary` nodes.
- If upstream stages are cut off (for example in `gate_to_gate`), downstream nodes preserve their reference capacity; if the original functional-unit node is removed (for example in `grave`), demand propagates to the reachable kept downstream step.

### Step 2: Validation & Mass Balance (`validate_diagram`)
- Checks unique node IDs, valid edge endpoints, non-negative finite amounts, compatible units per flow ID (using `pint` in `src/ecolens/units/converter.py`), and compatibility between emission edge units and the active `ImpactMethod`'s `factor_units`.
- `check_mass_balance()` checks material mass balance (`mass_in_kg` vs `mass_out_kg`) per `process` node:
  - Uses `density_kg_per_m3` from [flows.csv](file:///Users/kanishkgupta/Desktop/Projects%20%E2%9D%A4%EF%B8%8F/LCA/data/starter/flows.csv) to convert volumetric feedstocks (`Nm3`, `m3`, `L`) to `kg`.
  - Excludes non-reactive once-through cooling utilities (e.g., `ocean_cooling_water`) and separates combustion flue-gas emissions (which include ambient atmospheric $O_2$/$N_2$).

### Step 3: Matrix Construction (`build_matrices`)
`parse_diagram()` splits the graph into technosphere nodes (`source`, `process`, `transport`, and treatment `waste` nodes that have outgoing flows), product nodes, and environmental sinks (`environment` and dead-end `waste` sinks).

- **Technosphere matrix `A` (`n × n`):**
  - Each column/row corresponds to a technosphere step.
  - Normal supply flows put positive output on `A[src, src]` and negative input demand `-amount` on `A[src, dst]`.
  - Waste-treatment flows (`wastewater`, `solid_waste`, or edges to `grave` treatment nodes) reverse demand direction: the waste generator pulls treatment service from the treatment step (`A[treatment, generator] = -amount`), so treatment scales with production.
  - If a single node outputs multiple flows with incompatible dimensions (e.g. `MWh` and `ton`), `_populate_supply_row()` normalizes each dimension group so baseline scaling remains `1.0` without unit errors.
- **Demand vector `f` (`n`):**
  - Built by `_build_demand_vector()` from `project.functional_unit` (`node`, `amount`, `unit`), splitting across multiple suppliers proportionally and propagating downstream via `_add_downstream_demand()` to `use` steps.
- **Auto-calculated background LCI + Biosphere matrix `B` (`m × n`):**
  - `_generate_background_emissions()` checks every `source` node. If the user did not draw explicit emission edges from that source, the engine calculates upstream emissions automatically using outgoing flow amounts × per-unit factors in [background_lci.csv](file:///Users/kanishkgupta/Desktop/Projects%20%E2%9D%A4%EF%B8%8F/LCA/data/starter/background_lci.csv).
  - Explicit emission edges drawn on the canvas always take precedence over background defaults to avoid double-counting.
  - All direct and calculated biosphere exchanges are accumulated into `B` in each method's factor unit.
- **Characterization vector `C` (`m`):**
  - Loaded from the selected CSV under `data/starter/methods/` (e.g. `gwp100_ar6`, `acidification_cml`, `eutrophication_cml`, `pocp_cml`, `pm_formation_recipe`, `odp_recipe`).

### Step 4: Linear Solver (`solve_lca`)
- Column-normalizes `A` (`a_norm = A / diag(A)`) for numerical stability across mixed magnitudes (grams to millions of tonnes).
- Verifies non-zero diagonals, finite condition number (`cond <= 1e12`), and non-negative scaling factors (`s >= -1e-9`).
- Solves:
  $$s = A^{-1} f, \qquad g = B s, \qquad h = C g$$
- Computes `residual_error = max(|A s - f|)` and lists any non-zero biosphere flows with factor `0` in `uncharacterized_flows`.

### Step 5: Contributions, GHG Scopes & Summary Metrics (`run_lca`)
- **Per-box hotspots (`contributions.by_box`):** Computes $h_j = (C B)_j \cdot s_j$ so box impacts sum to `total_impact` (`100%`), sorted by `|impact|`.
- **Scaled flows (`contributions.by_flow`):** Scales every diagram edge by its consuming box (`s[target]`) or generating box (`s[source]` for emissions and waste-treatment edges), and appends calculated background flows labeled `environment (auto LCI)`.
- **GHG Scope 1 / 2 / 3 (`ghg_scopes.py`):**
  - Classifies each step via explicit `node.ghg_scope` or `classify_node_ghg_scope()` using stage, node type, and `ghg_category` in `flows.csv`:
    - **Scope 1:** Direct on-site `gate` processes and operations.
    - **Scope 2:** Purchased energy sources (`electricity_grid`, `steam_hp`, `process_heat`).
    - **Scope 3:** Upstream purchased goods (`Cat. 1`), fuel & energy (`Cat. 3`), transport (`Cat. 4/9`), operational waste (`Cat. 5`), product use (`Cat. 11`), and end-of-life (`Cat. 12`).
  - Produces `scope_breakdown` (for the active method) and `climate_scopes` (always in `kg CO2e` when `gwp100_ar6` is loaded).
- **Multi-category profile (`category_impacts`):** Scores the solved inventory vector `g` against every available method in `data/starter/methods/`.
- **Intensity & data quality:** Computes `impact_per_unit = total_impact / fu.amount` and `site_specific_share_pct` vs. `generic_share_pct` from each node's `data_quality`.

---

## 3. How the UI Displays Outputs (`public/js/`)

### Live Calculation Trigger (`public/js/checks.js`)
- On template load and after edits (debounced 400 ms), `runChecksNow()` calls `POST /api/check`.
- Whenever `report.valid === true` and a method is selected, it immediately calls `POST /api/calculate` and updates `store.calculation`, keeping outputs live as you edit flows, scopes, or impact methods.

### Where Each Output Appears
1. **Topbar Total Result Pill (`#total-result-pill` in `main.js`):**
   - Always visible on the workspace once calculated: displays `Total: <total_impact> <impact_unit>` and `(<impact_per_unit>/<fuUnit>)` when `fu.amount != 1`. Clicking it opens the Results overlay.
2. **Canvas Heat Map (`public/js/results/heatmap.js`):**
   - When **Heat Map** is toggled on, node cards are shaded by impact share (`>= 40%` red, `>= 15%` amber, `> 0%` teal) with an inline `% • impact` badge, and arrow widths scale with flow magnitude/impact.
3. **Results Overlay (`renderResultsView` in `main.js`):**
   - **Header & 4 KPI Cards:** Total Result, Intensity per FU unit, Top Hotspot, and Site-Specific Share (plus data notice and uncharacterized flow notice if any).
   - **Scope 1 / Scope 2 / Scope 3 Card:** Stacked bar, Operational Total (`Scope 1 + 2`), individual Scope 1, Scope 2, and Scope 3 cards (with Upstream vs. Downstream split), and active Scope categories.
   - **Multi-Category Impact Profile:** Grid of total scores across all 6 loaded LCIA methods.
   - **Hotspot Ranking (`hotspots.js`):** Interactive Bars / Waterfall toggle sorted by contribution, tagged with `Scope 1/2/3`. Clicking a row focuses that node on the canvas.
   - **Scaled Flows Table:** Every scaled material, energy, emission, and `environment (auto LCI)` exchange with its scaled quantity and impact.
4. **Sankey Diagram (`sankey.js`):**
   - Renders scaled flow ribbons across graph layers (including cyclic loops) with hover readouts of scaled amounts and impacts.
5. **Scenario Compare (`compare.js` -> `POST /api/compare`):**
   - Compares a saved baseline or template against the current diagram, showing total difference, **Scope 1 / 2 / 3 Differences**, and per-step deltas.
6. **Export Report (`report.js`):**
   - Generates a downloadable Markdown (`.md`) report and print-to-PDF layout containing the summary, hotspots, Scope 1/2/3 breakdown, inventory totals, scaled flows, and scenario comparison.
