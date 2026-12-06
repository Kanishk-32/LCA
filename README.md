# EcoLens: A Visual, Flow-Based Life Cycle Assessment (LCA) Platform

> Draw your production process as a flow diagram. EcoLens turns it into a standards-based LCA calculation and shows where the environmental impact comes from.
>
> Inspired by the visual, material-and-energy-flow style of tools like Umberto, but simpler to start with and built for the browser.
>
> **Stack:** Python calculation engine + HTML/CSS/JavaScript interface, deployed on Vercel.
> **Levels:** Level 1 is a basic, no-AI tool for small companies. Level 2 adds flexibility for industry. Level 3 adds AI/ML.
>
> **New:** Section 4 explains every component an LCA tool needs (as in openLCA, Umberto and Brightway) and which EcoLens level builds it. Section 5 compares existing tools, lists what to copy and what to avoid, and gives the full requirements checklist.

---

## 1. Vision

| Goal | What it means in practice |
|---|---|
| Very user friendly | A new user can build a working footprint in under 30 minutes, without LCA training |
| Highly flexible | Handles anything from a bakery to an ammonia-urea plant using the same building blocks |
| Industry flow, Umberto style | The diagram is the model: boxes are processes, arrows are material/energy flows |
| Clear visualization | Flow diagram, Sankey, hotspot charts, and side-by-side scenarios |
| Grows with the user | Level 1 basic for small companies, then deeper analysis, then AI/ML |
| Transparent and trustworthy | Every number has a source and quality label; a show-the-math panel exposes the calculation; results are cross-checked against Brightway |
| Free and open | Open engine, open project format, only open background data bundled; no lock-in |
| Guided reporting | Goal-and-scope report with assumptions, data sources and limitations generated from the project |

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
- Show-the-math panel (matrices, scaling vector, contribution table)
- Missing-factor report (no silent zero impacts)
- Source, data type (measured, estimated, generic) and quality label on every amount
- Results stamped with engine, method and data versions
- In-app glossary, tooltips and plain-language error messages
- Interpretation checklist (significant issues, completeness, sensitivity, consistency)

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
- Data quality scoring and pedigree-based uncertainty
- Auto-linking of inputs to library providers; flow-matching assistant
- Regionalized factors and location fields; optional India-relevant starter data pack (verify every source and licence)
- Normalization and weighting (optional, clearly marked)
- Report templates (ISO 14044 structure, product carbon footprint layout) and Excel report export
- openLCA JSON-LD export, then import
- Documented public REST API with API keys
- Offline-capable web app, comments on boxes, audit log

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

## 4. Anatomy of an LCA software: the components

Every serious LCA tool (openLCA, Umberto, Brightway, SimaPro, GaBi) is built from the same set of components. They differ in how much of each they ship and how they present it. This section lists each component, what it must do, how the three reference tools handle it, and which EcoLens level builds it.

> Note: descriptions of how openLCA, Umberto and Brightway work internally are summarized from their public documentation and general knowledge. Check current docs before copying any design decision.

### 4.1 Reference tools in one paragraph each

| Tool | Type | Core idea | What to learn from it |
|---|---|---|---|
| **Umberto** (ifu Hamburg) | Commercial desktop | Material and energy flow networks, drawn as a diagram (a Petri-net style model: places hold stocks, transitions are processes, arrows are flows) | The diagram *is* the model; strong for industrial sites, balances and Sankey visuals. This is the EcoLens inspiration |
| **openLCA** (GreenDelta) | Open source desktop (plus server and IPC/scripting) | A full database-driven LCA workbench: flows, processes, product systems, impact methods, parameters, uncertainty, JSON-LD exchange | The complete data model (olca-schema) and the "process, then product system, then calculation" workflow |
| **Brightway** (Python framework) | Open source library (GUI: Activity Browser) | LCA as code: databases of activities with exchanges, sparse matrices, Monte Carlo, notebooks | A clean, minimal calculation core; ideal for cross-checking EcoLens results |

### 4.2 Layered view

```
┌──────────────────────────────────────────────────────────────────┐
│ 10. Interface        editor, results viewer, reports             │
├──────────────────────────────────────────────────────────────────┤
│  9. Analysis         scenarios, sensitivity, Monte Carlo, quality│
├──────────────────────────────────────────────────────────────────┤
│  8. LCIA             methods, characterization, normalization,   │
│                      weighting                                   │
├──────────────────────────────────────────────────────────────────┤
│  7. Calculation core A, B, C, f matrices, solver, contributions  │
├──────────────────────────────────────────────────────────────────┤
│  6. Model building   product system, linking, allocation,        │
│                      parameters, boundary, functional unit       │
├──────────────────────────────────────────────────────────────────┤
│  5. Validation       units, mass/energy balance, graph checks    │
├──────────────────────────────────────────────────────────────────┤
│  4. Data layer       flows, processes, databases, methods        │
├──────────────────────────────────────────────────────────────────┤
│  3. Foundations      data model (schema), unit system            │
├──────────────────────────────────────────────────────────────────┤
│  Side: Import/export, project storage, scripting/API, licensing  │
└──────────────────────────────────────────────────────────────────┘
```

Build from the bottom up. Each layer depends only on the ones below it.

### 4.3 How the ISO phases map to components

The ISO 14040/14044 framework has four phases. Software components are what make each phase possible.

| ISO phase | What the user does | Components that support it |
|---|---|---|
| Goal and scope | Defines purpose, functional unit, system boundary, allocation rule, impact categories, data quality needs | Project settings, functional unit and reference flow, boundary (cut-off), method selection |
| Life cycle inventory (LCI) | Collects and quantifies inputs and outputs per process, relates them to the functional unit | Data model, unit converter, process editor, balance checks, product system, solver |
| Life cycle impact assessment (LCIA) | Classifies, characterizes, optionally normalizes, groups and weights | Impact method library, characterization engine, normalization and weighting vectors |
| Interpretation | Finds hotspots, checks sensitivity and completeness, draws conclusions | Contribution analysis, scenarios, sensitivity, uncertainty, data quality, reports |

LCA is **iterative**: interpretation can send the user back to change the scope. The software must make changing and recalculating cheap (fast solver, undo/redo, scenarios).

### 4.4 Component 1: Data model (the schema)

**What it is:** the set of entities everything else is built from. Get this right first, because every later component reads it.

| Entity | Meaning | Notes |
|---|---|---|
| **Flow** | Anything that moves: a material, energy carrier, emission, resource, waste, or service | Three types: **elementary** (crosses the boundary with nature, e.g. CO2 to air, crude oil from ground), **product** (goods exchanged between processes, e.g. electricity, ammonia), **waste** (a product with negative value that needs treatment) |
| **Flow property and unit group** | What a flow is measured in (mass, energy, volume, area, items) and the allowed units | Lets 1 kg and 1000 g be the same, and lets you convert mass to energy via heating value if given |
| **Process (unit process)** | The smallest element with quantified inputs and outputs | A list of **exchanges** (flow, amount, unit, input or output) plus a **quantitative reference** (the product the amounts refer to) |
| **Exchange** | One line in a process: flow, amount, unit, input/output, optional provider, optional uncertainty, source | Carries the data quality information |
| **Product system** | A set of linked processes that models one product's life cycle for one functional unit | What you actually calculate |
| **Impact category and method** | A set of characterization factors turning flows into an indicator (e.g. kg CO2e) | Example categories from the course material: global warming, acidification, eutrophication, ozone depletion, human toxicity, ecotoxicity, photochemical oxidation, abiotic depletion |
| **Parameter** | A named number or formula used inside amounts | Global (project-wide) and local (per process) |
| **Location, Source, Actor, Category tree** | Metadata: where, who provided it, where the data came from, folder-like classification | Needed for regionalization and traceability |

How the tools store this: openLCA defines it formally (the olca-schema, exchanged as JSON-LD); Brightway stores *databases* of *activities* with *exchanges* typed as production, technosphere or biosphere; Umberto stores it inside its project with places, transitions and arrows.

**EcoLens:** Level 1 uses a reduced version (flow, process node, edge, project, method). Level 2 adds parameters, locations, sources, uncertainty fields. Keep field names compatible with openLCA JSON-LD where cheap, so a later import/export is easy.

### 4.5 Component 2: Unit and quantity system

- Every amount has a unit. Convert everything to a **base unit per flow** before building matrices (kg for mass, MJ for energy, m3 for volume, and so on).
- Detect dimension errors (adding kg to kWh) and explain them in plain words.
- Handle flow-specific conversions (m3 of natural gas to kg or MJ needs a density or heating value stored on the flow).
- Handle **time-dependent units** (kg per year, kWh per month) for plant data, then convert to the functional unit.

openLCA uses flow properties and unit groups; Brightway leaves units mostly as labels (the user must be consistent); Umberto does explicit conversion. **EcoLens:** use `pint` plus a flow-property table. This is a quiet source of wrong results in real tools, so test it heavily.

### 4.6 Component 3: Data layer (databases and libraries)

Two kinds of data, as in the course notes:

- **Foreground system:** the processes the user can change and has measured (their own plant).
- **Background system:** everything else, taken from databases (grid electricity, steel, transport, natural gas extraction).

| Part | Contents | Source |
|---|---|---|
| Elementary flow catalogue | A fixed list of emissions and resources to and from nature, with compartments (air, water, soil) | Fixed by the software; impact methods refer to it |
| Background processes | Generic datasets for common materials and energy | Open databases (see the Data and licensing section); commercial ones such as ecoinvent need a license |
| Impact methods | Characterization factor tables | IPCC for climate, CML, ReCiPe, TRACI, and others |
| User library | The user's own processes and flows | Saved with the project or account |

**The hardest data problem is matching flows.** The foreground emits "CO2" and the method has a factor for "carbon dioxide, fossil, to air". If the names or IDs differ, the impact is silently zero. The course notes call this out: matching flows between background and foreground is critical. **EcoLens:** every flow must reference an ID from the elementary flow catalogue, the editor must offer a search box instead of free text, and the checks panel must warn about any emission that has no characterization factor (a missing-CF list, which is also what the notes recommend: report such flows separately rather than hide them).

Storage: openLCA uses an embedded database; Brightway uses a local SQLite store plus processed matrix files; Umberto uses its project files. **EcoLens Level 1:** read-only bundled CSV/JSON plus the project JSON in the browser. **Level 2:** a hosted database.

### 4.7 Component 4: Validation and balancing

This is where Umberto is strongest and where EcoLens can stand out.

- **Graph checks:** unlinked inputs (nothing supplies natural gas), outputs going nowhere, loops, disconnected nodes, no functional unit.
- **Matrix checks:** A must be square and non-singular. Explain failures in plain language, never as "singular matrix".
- **Mass balance:** total mass in equals total mass out for a process, within a tolerance. The course example sums 26 kg/h in and 26 kg/h out. Only flows with environmental relevance are strictly needed, so make this a warning, not an error.
- **Energy balance:** the same idea, but waste heat is often not tracked, so annual totals are more common than per-hour balances.
- **Sanity checks:** value ranges, unusual unit choices, very large or very small amounts.
- **Boundary and cut-off check:** which processes were left out and why. The scope should state cut-off criteria clearly because they affect confidence in the results.

### 4.8 Component 5: Model building

#### 5a. Functional unit and reference flow
The functional unit is the quantified function (for example "1 t of urea" or "drying 1 pair of hands"). The reference flow is what must be produced to deliver it (for example 15 cans of 33 cL for "5 L of soda"). It becomes the demand vector **f**. All results are expressed per functional unit. This is the most important input in the whole tool, so the wizard should ask for it first.

#### 5b. System boundary and cut-off
Which unit processes are inside the study (cradle-to-gate, cradle-to-grave). The boundary node in the editor draws this. Cut-off rules decide what can be ignored. Sensitivity analysis later checks if an excluded item mattered.

#### 5c. Linking (product system builder)
In a database-driven tool (openLCA, Brightway) the user picks a product and the software **builds the supply chain automatically** by finding a provider process for each input ("provider linking"). Options: link by name, by location, by default provider. In Umberto-style tools the user draws the links by hand. **EcoLens Level 1:** manual links on the canvas. **Level 2:** optional auto-linking against the library.

#### 5d. Allocation (multi-output, multi-input, recycling)
When a process has several outputs, its burdens must be split. ISO 14044 gives an order of preference:

1. **Avoid allocation** by dividing the process into sub-processes, or by **system expansion** (credit for the avoided alternative product, entered as a negative input or negative emission).
2. If not avoidable, allocate by **physical relationships** (mass, energy, content such as zinc).
3. Otherwise allocate by **other relationships**, usually economic value.

Worked example from the course material (refinery making gasoline and diesel):

| Product | Amount (t) | Price (EUR/t) | Value (M EUR) | Economic factor |
|---|---|---|---|---|
| Gasoline | 150,000 | 1,000 | 150.00 | 89% |
| Diesel | 25,000 | 750 | 18.75 | 11% |
| Total | | | 168.75 | 100% |

Allocation must be an explicit, visible choice with a plain explanation, because it can change the conclusion. Multi-input (landfill with several wastes) and open-loop recycling (who gets the credit?) are harder; EcoLens Level 1 should document one simple rule and leave the rest to Level 2.

#### 5e. Attributional vs consequential
- **Attributional LCA (ALCA):** describes the burdens attached to a product using average data (what is the footprint of this?).
- **Consequential LCA (CLCA):** estimates how burdens change in response to a decision, using marginal data and market models (what happens if we switch?).

openLCA and Brightway can model both depending on data and linking; most small-company tools are attributional. **EcoLens:** attributional only; the scenario comparison covers simple "what if" without market modelling. State this in the report.

#### 5f. Infrastructure
Spread the burden of building a plant across everything it produces over its lifetime. Course example: 1 facility, 100,000,000 kg/year, 50 years gives 0.2e-9 facilities per kg of product. **EcoLens:** an optional "infrastructure" exchange with a lifetime and annual output field (Level 2).

#### 5g. Parameters and formulas (Level 2)
Named values used in amounts (`gas_use = 35 * tonnes_urea`). Needs a **safe expression evaluator** (never `eval` on user text), dependency ordering, and a cycle check. Parameters are also what scenarios and sensitivity analysis vary.

### 4.9 Component 6: Calculation core

The heart of the program. For a product system with p processes and f flows:

- **A** (technosphere): flows by processes, outputs positive, inputs negative.
- **B** (biosphere): elementary flows by processes.
- **C** (characterization): impact categories by elementary flows.
- **f** (demand vector): the functional unit.

```
s = A^-1 f        scaling vector: how many "units" of each process are needed
g = B s           life cycle inventory (LCI result)
h = C g           impact assessment result (LCIA)
```

Practical points:
- Use a **linear solver** (`numpy.linalg.solve`, or sparse LU from SciPy at Level 2), not an explicit matrix inverse.
- Real databases have tens of thousands of processes, so matrices are **sparse**. Brightway uses SciPy sparse matrices; openLCA uses high-performance native solvers. Level 1 with a hand-drawn diagram is tiny, so dense NumPy is fine.
- **Loops** (a process that needs its own product, like steel needing steel) are handled automatically by the matrix solution. This is a reason matrices beat step-by-step tree traversal.
- Support a **non-square A** only by reporting an error; square, solvable systems are the rule. Co-products are made square through allocation or system expansion.
- **Contribution analysis:** `h_j = C B diag(s)` per process; also per flow, and per category. Check that contributions sum to the total.
- **Upstream tree / structural path analysis:** which chain of processes causes the impact (used for the heat-colored diagram and the "why" view).
- Cache factorizations when many demand vectors or Monte Carlo runs reuse the same A.

Tiny worked example for the first unit test (placeholder numbers, not real data):

```python
import numpy as np

# rows = flows (natural gas m3, ammonia t, urea t); columns = processes
A = np.array([
    [ 1.0, -900.0,  0.0 ],   # gas supply makes 1 m3; ammonia plant uses 900 m3 per t NH3
    [ 0.0,    1.0, -0.57],   # ammonia plant makes 1 t; urea plant uses 0.57 t per t urea
    [ 0.0,    0.0,  1.0 ],   # urea plant makes 1 t urea
])
f = np.array([0.0, 0.0, 1.0])            # demand: 1 t urea
B = np.array([[0.2, 1600.0, 300.0]])     # kg CO2 per unit of each process
C = np.array([[1.0]])                    # GWP of CO2 = 1

s = np.linalg.solve(A, f)                # [513, 0.57, 1]
g = B @ s                                # 1314.6 kg CO2
h = C @ g                                # 1314.6 kg CO2e per t urea
```

### 4.10 Component 7: Life cycle impact assessment (LCIA)

Turns a long list of emissions into a few meaningful indicators. Without this, a list such as "1,200 kg CO2, 25 kg CH4, 5 kg PM10" has no meaning on its own and processes cannot be compared when one is lower in some substances and higher in others.

| Step | Required? | What it does | Example from the course material |
|---|---|---|---|
| Selection of categories and method | Yes | Choose categories and a ready-made method | CML 2001 (midpoint), ReCiPe, Eco-indicator 99 (damage-oriented), TRACI |
| Classification | Yes | Assign each flow to the categories it affects (one flow may affect several: NOx goes to smog, eutrophication and acidification) | NOx to three categories |
| Characterization | Yes | Multiply each flow by its characterization factor and sum per category | 100 kg SO2 x 1 + 200 kg NOx x 0.7 + 10 kg NH3 x 1.88 = 258.8 kg SO2-eq |
| Normalization | Optional | Divide by a reference value (global, regional, national) to see relative size | 258.8 / (150 x 10^6) = 1.72 x 10^-6 |
| Grouping | Optional | Sort or rank categories | High, medium, low priority |
| Weighting | Optional, subjective | Multiply normalized results by weights and add into one score | All weights = 1 gives one total |

Characterization example factors from the course notes (older values; use the current method version in the app and cite it): GWP100 CH4 = 21 and N2O = 310 (the README's AR6 values 29.8 and 273 are more current), NOx acidification = 0.7 kg SO2-eq per kg, NH3 = 1.88.

Important modelling points:
- **Midpoint vs endpoint:** midpoint indicators (kg CO2e) are closer to the data and less uncertain; endpoint indicators (DALY, species loss) are easier to communicate but more uncertain.
- **Global vs local impacts:** CO2 is global (location does not matter). Local toxicity depends on where it is emitted (location matters). Most simple methods average over the Earth, which should be disclosed. Regionalized factors are a Level 2 or later option.
- **Missing characterization factors:** if a flow has no factor, do not drop it silently. Report it in a separate list, or build a conservative ad hoc factor and state it clearly. The notes use PM2.5 and hazardous waste as examples (hazardous waste is usually handled by adding a treatment process).
- **LCIA results are relative, potential effects**, not predictions of actual damage. Put this sentence in every report.

**EcoLens:** Level 1 is GWP100 only (a single row of C). The code must still treat C as a general matrix so Level 2 can add categories without a redesign.

### 4.11 Component 8: Analysis tools (interpretation support)

| Tool | Purpose | Level |
|---|---|---|
| Contribution (hotspot) analysis | Which process, flow or stage contributes most | 1 |
| Scenario comparison | Baseline vs alternative, with differences per box | 1 (two scenarios), 2 (many) |
| Sensitivity analysis | Change one parameter by a percentage, see the effect on the result; also tests whether excluded items matter | 2 |
| Uncertainty and Monte Carlo | Give amounts distributions (lognormal, normal, triangular, uniform), sample thousands of times, report mean, median and intervals. The **pedigree matrix** converts data quality scores into uncertainty | 2 |
| Completeness, consistency and sensitivity checks | The ISO interpretation checklist: identify significant issues, evaluate completeness, sensitivity and consistency, then draw conclusions | 1 (checklist), 2 (automated) |
| Data quality indicators | Time, geography and technology representativeness, reliability, precision, reproducibility | 1 (label only), 2 (scores) |
| Time series | Monthly or yearly data per process | 2 |

Monte Carlo is where sparse matrices and cached factorizations matter, since the same system is solved thousands of times.

### 4.12 Component 9: Visualization and interface

| Element | Notes |
|---|---|
| Flow editor | Canvas with pan and zoom, nodes with ports, edges with amounts and units, selection, copy and paste, undo/redo, auto-layout. Umberto's main strength |
| Library panel | Drag sources, processes, transport and product nodes into the canvas |
| Properties panel | Edit a node or edge: amounts, units, source, notes, uncertainty |
| Checks panel | Live problems with plain-language fixes |
| Results viewer | Total result, hotspot bars, Sankey, heat-colored diagram, scenario comparison, uncertainty charts |
| Wizard and templates | First-time guidance; the fastest way to meet the "working footprint in under 30 minutes" goal |
| Reports | Goal and scope, system diagram, assumptions, data sources, results, limitations, in Markdown and print-to-PDF |

openLCA is form- and tree-based (a model explorer plus editors) with a graphical product-system view; Brightway has no GUI of its own (Activity Browser adds one); Umberto is diagram-first. EcoLens follows the Umberto approach.

### 4.13 Component 10: Import, export and interoperability

| Format | Use | Level |
|---|---|---|
| EcoLens project JSON | Save and load; round trip must be lossless | 1 |
| CSV and Excel | Bulk input of flows and amounts, export of results | 1 export, 2 import |
| openLCA JSON-LD (olca-schema) | Exchange with openLCA | 2 or later |
| ILCD, EcoSpold | Industry dataset formats used by databases | Later, only if needed |
| SimaPro CSV | Common for migration | Later, only if needed |
| Report formats | Markdown, HTML, print-to-PDF | 1 |

### 4.14 Component 11: Project management, accounts and collaboration

- **Level 1:** projects live in browser storage; export and import as JSON files so nothing is lost if the browser is cleared.
- **Level 2:** accounts, cloud-saved projects, version history, sharing; needs a database and authentication.
- openLCA offers a collaboration server with version control for databases; Brightway uses "projects" on the local disk.

### 4.15 Component 12: Scripting, API and extensibility

- openLCA exposes an IPC interface (Python and others) and a plugin mechanism; Brightway *is* an API.
- EcoLens already has a REST API; document it so power users can script runs, and keep the engine importable as a Python package (the `src/ecolens` layout supports this).

### 4.16 Component 13: Quality, testing and trust

LCA tools are only useful if their numbers are trusted. Build these in from day one:

- Textbook hand-solved examples as tests (the 3-process example above).
- Cross-checks against Brightway (and openLCA if possible) on the same small systems.
- Property tests: contributions sum to total, scaling the demand scales the result, unit conversions round trip.
- Versioned methods and databases; every result stores which method, which data versions and which engine version were used.
- A reproducibility record in each report (inputs, assumptions, tool version).

### 4.17 Component 14: Documentation and glossary

LCA vocabulary (functional unit, elementary flow, allocation, characterization) confuses newcomers. Provide tooltips, a glossary and short explanations beside each setting, plus a methodology document so users and reviewers can see exactly what the engine does. A critical review is required by ISO if results are used for public comparative claims, so state clearly that EcoLens output is not automatically ISO-compliant.

### 4.18 Summary: minimum viable LCA core vs the full set

| # | Component | Level 1 | Level 2 | Level 3 |
|---|---|---|---|---|
| 1 | Data model (flows, processes, graph) | Reduced | Full (parameters, locations, sources) | |
| 2 | Unit system | Yes | Time-based units | |
| 3 | Data layer (starter library, elementary flows) | Read-only bundle | User libraries, database | Factor matching |
| 4 | Validation and balance | Yes | Rule customization | Anomaly detection |
| 5 | Model building (functional unit, boundary, links) | Manual links | Auto-linking, sub-processes, parameters, allocation, infrastructure | Smart import |
| 6 | Calculation core | Dense NumPy | Sparse solver, caching | |
| 7 | LCIA | GWP100 only | Many categories, normalization, weighting, regionalization | |
| 8 | Analysis | Hotspots, 1 scenario | Sensitivity, Monte Carlo, many scenarios | Baseline models, causal attribution, suggestions |
| 9 | Visualization and interface | Editor, Sankey, hotspots, reports | Uncertainty charts, time trends | Alerts, plain-language explanation |
| 10 | Import and export | JSON, CSV export | CSV/Excel import, JSON-LD | |
| 11 | Projects and accounts | Browser storage | Accounts, cloud | |
| 12 | API and scripting | Internal REST | Documented public API | |
| 13 | Testing and trust | Hand tests, Brightway cross-check | Cross-check against openLCA | |
| 14 | Documentation | Wizard, tooltips, glossary | Methodology guide | |

**Recommended build order (dependencies):** schema and units, then graph parser and validation, then matrices and solver, then contributions, then API, then editor, then results views, then wizard and reports. This matches the Level 1 roadmap in the Roadmap section.

**Things most beginners underestimate:**
1. Flow matching and the elementary flow catalogue (silent zero impacts).
2. Unit handling.
3. Allocation and co-product treatment (it changes conclusions).
4. Data licensing (the calculation is easy; good data is hard and often restricted).
5. Explaining errors in plain language.

## 5. Competitive landscape: what to copy, what to avoid

EcoLens should combine the strengths of existing LCA tools while removing the pain points users complain about. This section records that analysis and turns it into concrete requirements.

> Sources and caveats: points marked (S) come from the pages listed in the References (vendor pages, including vendor-authored comparisons, so treat them as claims, not neutral facts). Unmarked points are general knowledge of the field and should be re-verified before being used in public marketing. Do not quote prices; they change.

### 5.1 Tools reviewed

| Tool | Type | Advantages worth adopting | Disadvantages to avoid |
|---|---|---|---|
| **openLCA** (GreenDelta) | Free, open source desktop; scripting and server options | Free and open (S); advanced modelling (S); transparent for research and method development (S); open data exchange (JSON-LD) | Needs manual configuration and data handling such as imports, templates and spreadsheet work (S); onboarding leans on community help (S); integrations often DIY scripting (S); reports for ISO 14040/44 or CSRD need manual assembly (S); desktop install; form-and-tree interface is hard for newcomers |
| **Umberto** (ifu Hamburg, now iPoint) | Commercial desktop | Diagram-first modelling: processes as boxes, places for flows, arrows for materials (S); energy treated as a material with its own unit (S); one-click Sankey view after calculation (S); very fast flow calculation (S); ecoinvent integrated and searchable (S); tutorials and demos bundled (S) | Commercial licence; desktop only; the diagram style still needs training; data access depends on a separate paid database |
| **SimaPro** | Commercial desktop | Deep scientific modelling and method transparency (S); strong report templates and integrations (S) | Steeper learning curve (S); extra configuration before integrations and templates are useful (S); expert-oriented |
| **GaBi / Sphera LCA for Experts** | Commercial desktop | Extensive databases and granular scenario modelling (S); clear modelling governance for expert teams (S) | Breadth mostly benefits experts; guided use is weaker (S); heavier onboarding and expert-led deployment (S) |
| **Brightway** (+ Activity Browser GUI) | Open source Python framework | Clean, minimal, scriptable calculation core; sparse matrices; Monte Carlo and notebook workflows; fully reproducible as code | Requires programming skill; the GUI is thin compared with commercial tools; no hosted multi-user workspace |
| **Ecochain Mobius** | Commercial web SaaS | Dashboard interface (S); automated data exchange with ERP and supplier systems (S); guided exports for CSRD and ISO 14040/44 (S); structured onboarding (S) | Capabilities and service levels vary by plan (S); closed; subscription pricing; limited free use |
| **One Click LCA** | Commercial web SaaS (construction focus) | Building and EPD workflows; large pre-loaded datasets; automated report outputs | Sector-specific; paid; less flexible for process industry models. Per one source it is part of the same group as SimaPro since 2025 (S) |
| **Generic carbon calculators and emission-factor APIs** | Web forms or APIs | Instant, simple, no training | No process model, no allocation, no uncertainty, no traceable boundary; results are hard to defend |

### 5.2 Pain points and the EcoLens answer

| Pain in existing tools | Why it hurts | EcoLens answer |
|---|---|---|
| Steep learning curve | New users abandon the tool or make mistakes | Guided wizard, template gallery, plain-language labels and tooltips, in-app glossary, one obvious next step at all times |
| Cost and licence barriers | Small companies, students and NGOs cannot afford them | Free core, open-source engine, only open background data bundled |
| Desktop-only install | IT approval, version drift, no sharing | Runs in the browser; works offline after first load (PWA) at Level 2; share by link or JSON file |
| Silent zero impacts from flow-matching errors | Wrong results with no warning | One catalogue of elementary flows with IDs; search-and-pick instead of free text; **missing-factor report** listing every flow without a characterization factor |
| Cryptic errors ("singular matrix") | Users cannot fix their model | Plain-language diagnostics that name the box and flow ("Step X needs natural gas but nothing supplies it") |
| Black-box calculations | Reviewers cannot trust or verify results | **Show-the-math panel**: displays A, B, C, f, the scaling vector and the contribution table for any result; open engine code and public tests |
| Manual spreadsheet wrangling | Slow and error-prone | CSV and Excel import with column mapping and a preview (Level 2); smart import with AI suggestions (Level 3) |
| Reports built by hand | ISO and CSRD reports take days | Report generator that fills a goal-and-scope template from project settings, with assumptions, data sources, quality labels and limitations |
| Integrations need scripting | Few teams can build them | Documented REST API, CSV connectors, openLCA JSON-LD export, supplier data request links (Level 2) |
| Expert-only depth with no beginner path | Same tool cannot grow with the user | Three levels: basic, flexible, AI/ML on the same data model; advanced features hidden until needed |
| Slow or heavy on large models | Frustrating iteration | Sparse solver and factorization caching at Level 2; incremental recalculation; keep Level 1 on small dense matrices |
| Poor data provenance | Cannot tell measured from estimated data | A `source`, `data_type` (measured, calculated, estimated, generic) and quality score on every number |
| No audit trail or versions | Cannot reproduce last quarter's result | Every result stores engine version, method version, data versions and a project hash; version history at Level 2 |
| Vendor lock-in | Hard to leave | Open JSON project format and export to CSV, Excel and JSON-LD |
| Dated UI, not tablet friendly | Poor first impression and field use | Responsive layout, accessible colours, keyboard support, dark mode |
| AI features without traceability | Hallucinated numbers | AI only suggests; user confirms; every AI value is flagged "estimate" and kept out of the deterministic core |
| Only global averages for local impacts | Misleading for toxicity and water | Disclose averaging by default; regionalized factors and location fields at Level 2 |

### 5.3 What EcoLens will do that others do not (differentiators)

1. **Diagram plus guidance plus live checks** in one free browser tool (Umberto's visual model, a newcomer-friendly flow, and plain-language error checking).
2. **Transparent by design:** every number has a source, a quality label and a visible calculation trail.
3. **Open and portable:** open engine, open JSON format, JSON-LD export for openLCA users, CSV and Excel everywhere.
4. **Cross-checked results:** published test fixtures against hand calculations and Brightway, so users can see the tool agrees with established software.
5. **Level-based growth:** a bakery and an ammonia-urea plant use the same building blocks.
6. **Local relevance (optional pack):** a starter pack of India-relevant data such as grid electricity, coal, fertilizer-sector factors. Source and verify every value from official publications before bundling; label as generic.
7. **AI that assists but never decides** (Level 3).

> EcoLens output is not automatically ISO 14040/44 compliant. ISO requires a critical review for public comparative claims. The report should say this clearly.

### 5.4 Complete requirements checklist

Legend: **L1/L2/L3** = EcoLens level, **M** = must, **S** = should, **C** = could.

#### A. Modelling

| ID | Requirement | Level | Priority |
|---|---|---|---|
| A1 | Flow canvas with source, process, transport, product, waste/emission and boundary nodes | L1 | M |
| A2 | Flows typed as material, energy or emission, with units and amounts | L1 | M |
| A3 | Functional unit and reference flow defined first (wizard) | L1 | M |
| A4 | System boundary frame and cut-off notes | L1 | M |
| A5 | Elementary flow catalogue with compartments (air, water, soil) | L1 | M |
| A6 | Starter library of generic processes with sources | L1 | M |
| A7 | Templates for typical cases (bakery, packaging, ammonia-urea) | L1 | M |
| A8 | Sub-processes (box opens into a detailed flow) | L2 | M |
| A9 | Parameters and safe formulas, with cycle detection | L2 | M |
| A10 | Co-products and allocation (mass, energy, economic, system expansion) with plain explanations | L2 | M |
| A11 | Infrastructure sharing over lifetime | L2 | S |
| A12 | Time periods (monthly or yearly data) | L2 | S |
| A13 | Auto-linking of inputs to library providers | L2 | S |
| A14 | Custom user library: processes, flows, units, methods | L2 | M |
| A15 | Open-loop recycling and end-of-life modelling options | L2 | C |
| A16 | Consequential modelling | Later | C |

#### B. Calculation

| ID | Requirement | Level | Priority |
|---|---|---|---|
| B1 | Matrix engine (A, B, C, f) with linear solve, no explicit inverse | L1 | M |
| B2 | Automatic handling of loops via matrix solution | L1 | M |
| B3 | Contribution analysis per box, flow and category; sums equal total | L1 | M |
| B4 | Unit conversion with dimension checks | L1 | M |
| B5 | Mass balance check with tolerance and plain-language report | L1 | M |
| B6 | Energy balance check (annual totals) | L2 | S |
| B7 | Sparse solver and factorization caching | L2 | S |
| B8 | Upstream path analysis (which chain causes the impact) | L2 | S |
| B9 | Deterministic: same input always gives same result; results stamped with versions | L1 | M |

#### C. Impact assessment

| ID | Requirement | Level | Priority |
|---|---|---|---|
| C1 | GWP100 with versioned factors (cite IPCC edition) | L1 | M |
| C2 | Missing-factor report instead of silent zeros | L1 | M |
| C3 | General C matrix so more categories can be added | L1 | M |
| C4 | More categories: acidification, eutrophication, ozone depletion, photochemical oxidation, resource use, water, toxicity | L2 | M |
| C5 | Selectable ready-made methods (for example CML-style or ReCiPe-style, subject to licences) | L2 | S |
| C6 | Normalization and weighting, clearly marked optional | L2 | S |
| C7 | Midpoint and endpoint view | L2 | C |
| C8 | Regionalized factors and location fields | L2 | C |
| C9 | Statement in every report that LCIA results are relative, potential effects | L1 | M |

#### D. Analysis and interpretation

| ID | Requirement | Level | Priority |
|---|---|---|---|
| D1 | Hotspot ranking, waterfall and heat-colored diagram | L1 | M |
| D2 | Baseline vs one alternative scenario | L1 | M |
| D3 | Many scenarios and side-by-side comparison | L2 | M |
| D4 | One-at-a-time sensitivity analysis | L2 | M |
| D5 | Monte Carlo uncertainty with standard distributions | L2 | M |
| D6 | Data quality scoring (time, geography, technology, reliability) and pedigree-based uncertainty | L2 | S |
| D7 | Interpretation checklist (significant issues, completeness, sensitivity, consistency, conclusions) | L1 | S |
| D8 | Cut-off sensitivity test: does an excluded item matter? | L2 | S |

#### E. Data, provenance and quality

| ID | Requirement | Level | Priority |
|---|---|---|---|
| E1 | Source, data type (measured, calculated, estimated, generic) on every amount | L1 | M |
| E2 | Generic vs site-specific label shown on results | L1 | M |
| E3 | Licence tracking per dataset; no restricted data bundled | L1 | M |
| E4 | Versioned library and methods | L1 | M |
| E5 | Flow-matching assistant (suggest the right catalogue flow) | L2 | S |
| E6 | Supplier data request links and data collection forms | L2 | C |
| E7 | AI factor matching with confidence score | L3 | S |

#### F. Interface and usability

| ID | Requirement | Level | Priority |
|---|---|---|---|
| F1 | Drag-and-drop, snap-to-port arrows, click an arrow to type the amount | L1 | M |
| F2 | Undo/redo, zoom, pan, auto-layout, keyboard shortcuts | L1 | M |
| F3 | Live checks panel with fixes | L1 | M |
| F4 | Wizard, template gallery, tooltips and glossary | L1 | M |
| F5 | Show-the-math panel | L1 | M |
| F6 | Sankey, hotspot, heat diagram, scenario views | L1 | M |
| F7 | Accessible colours, labels, responsive layout, dark mode | L1 | S |
| F8 | Multi-language interface (English first; Hindi optional) | L2 | C |
| F9 | Offline-capable web app | L2 | S |
| F10 | Comments and review notes on boxes | L2 | C |

#### G. Reporting and exchange

| ID | Requirement | Level | Priority |
|---|---|---|---|
| G1 | Report with goal and scope, diagram, assumptions, data sources, results, limitations, version stamp (Markdown and print-to-PDF) | L1 | M |
| G2 | Project save/load as JSON with exact round trip | L1 | M |
| G3 | Results export to CSV | L1 | M |
| G4 | CSV and Excel import with column mapping | L2 | M |
| G5 | Excel report export | L2 | S |
| G6 | openLCA JSON-LD export (then import) | L2 | S |
| G7 | Report templates aligned to ISO 14044 structure, and a product carbon footprint layout | L2 | S |
| G8 | Public documented REST API with API keys | L2 | S |
| G9 | Other exchange formats (ILCD, EcoSpold, SimaPro CSV) | Later | C |

#### H. Platform and operations

| ID | Requirement | Level | Priority |
|---|---|---|---|
| H1 | Browser-only storage at Level 1, with export prompts | L1 | M |
| H2 | Accounts, cloud projects, version history, sharing roles | L2 | M |
| H3 | Hosted database (managed PostgreSQL or similar) | L2 | M |
| H4 | Audit log of model changes | L2 | S |
| H5 | Privacy: no company data used for training; clear data deletion | L1 | M |
| H6 | Security basics: input validation, rate limiting, safe expression evaluation, dependency scanning | L1 | M |
| H7 | Performance targets: small model result in under 1 second; 1,000-box model in a few seconds (set after testing) | L2 | S |
| H8 | Monitoring and error reporting | L2 | S |

#### I. Quality assurance

| ID | Requirement | Level | Priority |
|---|---|---|---|
| I1 | Hand-solved textbook tests | L1 | M |
| I2 | Cross-check against Brightway, then openLCA | L1 | M |
| I3 | Property tests: contributions sum to total, scaling is linear, unit round trips | L1 | M |
| I4 | API contract tests and JSON round-trip tests | L1 | M |
| I5 | Usability tests with 3 to 5 non-LCA users | L1 | M |
| I6 | Public methodology document and test fixtures | L1 | M |

#### J. AI and ML (Level 3 only)

| ID | Requirement | Level | Priority |
|---|---|---|---|
| J1 | Smart import from spreadsheets, bills of materials, invoices | L3 | M |
| J2 | Factor matching with confidence | L3 | M |
| J3 | Gap filling flagged as estimates | L3 | S |
| J4 | Anomaly detection (unit errors, outliers, balance breaks) | L3 | S |
| J5 | Baseline and trend models, deviation alerts | L3 | C |
| J6 | Causal impact attribution | L3 | C |
| J7 | Reduction option suggestions with surrogate models | L3 | C |
| J8 | Plain-language summary of calculated results only | L3 | S |
| J9 | Rule: AI is never inside the core calculation, every suggestion needs user confirmation | L3 | M |

### 5.5 Non-functional requirements

| Area | Requirement |
|---|---|
| Reproducibility | Same inputs, same engine version, same data versions give identical results |
| Transparency | Open engine code, public methodology, visible calculation trail |
| Performance | Small models respond instantly; larger models stay interactive through caching |
| Reliability | Graceful errors; no calculation proceeds on invalid graphs without warning |
| Usability | First footprint in under 30 minutes for a user without LCA training |
| Accessibility | Keyboard operation, colour-blind safe palettes, screen reader labels for non-canvas parts |
| Security and privacy | Validate every input; never evaluate user text as code; minimal data collection |
| Portability | No lock-in: open JSON format and standard exports |
| Licensing | Only open or properly licensed data; record licence per dataset |
| Maintainability | Engine separate from interface; typed models; tests required for every engine change |

### 5.6 Positioning in one sentence

EcoLens is a free, browser-based, diagram-first LCA tool with openLCA-style transparency, Umberto-style visual modelling, Brightway-style reproducibility, and Ecochain-style guidance and reporting, aimed first at small companies and students, with a growth path to industry features and AI assistance.

## 6. The visual interface

### 6.1 Layout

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

### 6.2 Node types (Level 1)

| Node | Icon idea | Purpose |
|---|---|---|
| Source | Source/tap | Raw material or energy entering from outside (gas, water, electricity grid) |
| Process | Box | Converts inputs to outputs (reforming, synthesis, mixing) |
| Transport | Truck/ship | Moves goods; distance and mode |
| Product | Flag | The final product (defines the functional unit) |
| Waste / Emission | Chimney/bin | Leaves the system to the environment |
| Boundary | Dashed frame | Marks what is inside the study |

### 6.3 Usability rules
- One obvious next step at all times (wizard on first use, checklist later)
- Drag from the library, snap arrows between ports, click an arrow to type the amount
- Units always visible; wrong units explained in plain words
- Live checks panel (unlinked inputs, missing amounts, mass-balance mismatch)
- Undo/redo, zoom, auto-layout, keyboard shortcuts
- Color-coded flows: material, energy, emission
- Arrow thickness scales with flow size when viewing results
- Works on laptop and tablet; accessible colors and labels

### 6.4 Visualizations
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

## 7. Architecture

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

## 8. Project structure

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
│   ├── explain/                  # show-the-math: matrices, scaling vector, trace
│   │   └── trace.py
│   ├── quality/                  # Level 2: data quality and pedigree uncertainty
│   │   ├── dqi.py
│   │   └── pedigree.py
│   ├── provenance/               # sources, data types, version stamps, project hash
│   │   └── stamp.py
│   ├── reports/                  # report templates (goal and scope, results, limitations)
│   │   └── templates/
│   ├── data_io/
│   │   ├── library.py
│   │   ├── importers.py          # CSV/Excel now; JSON-LD later
│   │   ├── exporters.py          # CSV now; Excel and JSON-LD at Level 2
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
│   │   ├── explain.js            # show-the-math panel
│   │   ├── provenance.js         # source and quality labels in the properties panel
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

## 9. Data format (the diagram as JSON)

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

## 10. API endpoints

| Method | Path | Purpose | Level |
|---|---|---|---|
| GET | `/api/library/{processes,flows,units,methods}` | Starter library | 1 |
| GET | `/api/templates` | Example projects | 1 |
| POST | `/api/check` | Validate diagram, units, balance; return plain-language issues | 1 |
| POST | `/api/calculate` | Total impact, per-box contributions, flow results | 1 |
| POST | `/api/compare` | Two scenarios and differences | 1 |
| POST | `/api/montecarlo` | Uncertainty analysis | 2 |
| POST | `/api/import` | Parse CSV/Excel into flows | 2 |
| POST | `/api/explain` | Return A, B, C, f, scaling vector and contribution table for a result | 1 |
| POST | `/api/missing-factors` | List flows that have no characterization factor | 1 |
| POST | `/api/sensitivity` | One-at-a-time parameter sensitivity | 2 |
| POST | `/api/quality` | Data quality scores and pedigree-based uncertainty inputs | 2 |
| POST | `/api/export/jsonld` | Export project to openLCA JSON-LD | 2 |
| POST | `/api/report` | Generate report data from a project and result | 1 |
| POST | `/api/ml/parse`, `/api/ml/match`, `/api/ml/anomaly`, `/api/ml/suggest` | AI/ML helpers (suggestions only) | 3 |

## 11. Validation plan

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
| Missing factors | Every emission without a factor must appear in the missing-factor report |
| Reproducibility | Same project and versions give identical results; version stamp present in every report |
| Linearity | Doubling the demand doubles every result |

Why cross-checking matters: published comparisons report that different LCA tools can give different results from similar inputs. Treat reproducibility as a core feature.

## 12. Data and licensing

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
- Published sustainability reports can be used for context and sanity checks, but results must never be presented as any third party's own.

## 13. Local development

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

## 14. Deployment on Vercel

1. Push to GitHub.
2. Import the repo in Vercel (static `public/` plus Python function in `api/`).
3. Configure `vercel.json` so `/api/*` goes to the Python function and everything else serves `public/`.
4. Deploy. Pushes to `main` redeploy; pull requests get preview URLs.

Verify against current Vercel docs: Python function size and timeout limits, cold starts, and CORS if the API is on a different domain.

## 15. Roadmap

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

| 1.10 | Show-the-math panel, missing-factor report, provenance and quality labels, version stamps | 1 to 2 weeks |

### Level 2: Flexible (after Level 1 is used by real people)
Sub-processes, parameters, more impact categories, allocation, scenarios, Monte Carlo, imports, accounts and cloud storage.

### Level 3: AI/ML
Start with smart import and factor matching (highest value for small companies), then anomaly detection, baseline models, causal impact, and suggestions.

Rough total for Level 1, part time: about 5 to 6 months. This is an estimate, not a promise.

## 16. Risks and limitations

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
| Users over-trust results | Show quality labels, uncertainty at Level 2, and state that results are relative potential effects and not automatically ISO compliant |
| Flow-matching errors give silent zeros | Elementary flow catalogue, search-and-pick, missing-factor report |
| Competing with mature tools | Focus on beginners and small companies, transparency, free access, and portability instead of matching every expert feature |
| Regional data gaps (for example India) | Add a clearly labeled, sourced starter pack; invite user-supplied factors; never present generic data as site-specific |
| Performance on large models | Sparse solver and caching at Level 2; keep Level 1 models small |
| Privacy of company data | Browser-only at Level 1; clear data deletion and no training on user data at Level 2 |

## 17. References

- Heijungs and Suh, *The Computational Structure of Life Cycle Assessment*
- ISO 14040 and ISO 14044
- IPCC AR6 Working Group I (GWP values)
- GHG Protocol product life cycle guidance
- Documentation for Brightway and openLCA (for cross-checking and data exchange)
- openLCA olca-schema (JSON-LD data model) documentation
- Baumann and Tillman, *The Hitch Hiker's Guide to LCA* (goal and scope, allocation, LCIA)
- Albo, Dominguez-Ramos, Margallo, Pinedo, *Unit 2: LCA Methodology* (course slides, CC BY-NC-SA 4.0)
- Herrmann and Moltesen (2015), common features of leading LCA software
- Ecochain, "4 Proven openLCA Alternatives for Advanced Carbon Footprint Software" (vendor-authored; https://ecochain.com/?p=17040)
- GreenCalculus, LCA software comparison guide (https://greencalculus.com/guides/lca-software/)
- iPoint, "Making an LCA in 1 Hour: How to Get Going with Umberto" (https://go.ipoint-systems.com/blog/making-an-lca-in-1-hour-how-to-get-going-with-umberto)
- openLCA user manuals (https://www.openlca.org)

## 18. Author

Kanishk Gupta, B.Tech CSE (AI/ML).
