# EcoLens Fertilizer Mastery Pipeline Specification

**Goal:** Enable the EcoLens LCA Planning Agent (`src/ecolens/agent/`) to generate a rigorous, route-specific LCA **plan** and deterministic multi-impact **execution** for *any* fertilizer prompt (straight N, P, K, custom NPK grades, green/blue ammonia, industrial co-products, biofertilizers/digestates, inhibitors, and field application vs factory gate).

---

## 1. Current State & Gaps in the Repository

Audit of existing codebase assets before this pipeline:

| Layer | Current Asset | Limitation / Gap |
|---|---|---|
| **BOM Fallback** | `data/agent/taxonomy.json` (`fertilizer_urea`, L2292–2378) | Triggers on `fertilizer`, `urea`, `npk`, `ammonium nitrate` and maps **every** fertilizer query to one flat urea recipe (`0.58 kg ammonia`, `0.6 m³ natural_gas`, `8.0 MJ`, `0.2 kg CO₂`). Ignores AN/CAN, DAP/MAP/SSP/TSP, potash (MOP/SOP), custom `N-P-K` ratios, nitric acid `N2O`, green/blue H₂, and soil emissions. |
| **Playbooks** | `data/agent/playbooks/` (`3` files: PE, c-Si PV, gold) | **Zero** fertilizer playbooks exist. |
| **Intent & FU Parser** | `src/ecolens/agent/intent.py` | Recognizes mass/volume/energy units (`kg`, `t`, `m2`, `kWh`), not agronomic nutrient units (`kg N`, `kg P2O5`, `kg K2O`, `ha`). `_detect_scope` does not detect field-use triggers (`soil application`, `per hectare`, `agronomy`, `field`). |
| **Builder** | `src/ecolens/agent/builder.py` (`assemble_playbook_diagram`) | Materializes all edges in `playbook.structure.edges` regardless of active `scope` (`cradle_to_gate` vs `cradle_to_grave`) and has no parametric node pruning or N-P-K recipe matrix builder. |
| **Existing Flows & LCI** | `data/starter/flows.csv`, `flows_agent.csv`, `background_lci.csv` | Already includes `ammonia`, `co2_captured`, `nitrogen_gaseous`, `urea`, `urea_melt`, `urea_formaldehyde`, `sweetened_natural_gas`, `n2o`, `nh3_vent`, `nox`, `nitrate_water`, `phosphate_water`, `ammonium_ion_water`, `phosphorus_water`. Missing P/K intermediates (`phosphate_rock`, `phosphoric_acid`, `sulfuric_acid`, `nitric_acid`, `potash_kcl`, `ammonium_nitrate`, `dap`, `map`, `green_hydrogen`, `lime_caco3`, `inhibitor`). |
| **LCIA Methods** | `data/starter/methods/*.csv` (`24` methods) | Already characterizes `co2_fossil`, `ch4_fossil`, `n2o`, `nh3_vent`, `nox`, `sox`, `nitrate_water`, `ammonium_ion_water`, `phosphate_water`, `phosphorus_water` across `gwp100_ar6`, `ef31_*`, `recipe2016_*`, and `*_cml`. Heavy-metal soil flows (`cd_soil` for phosphate rock) are not yet modeled. |
| **Reference Templates** | `data/templates/ammonia_urea.json`, `granular_urea_boundaries.json`, `urea_cradle_to_grave.json` | Covers urea well as static diagrams, not dynamic agent synthesis across all fertilizer families. |

---

## 2. Target Architecture Overview

Instead of one monolithic template, the agent runs a **6-stage composable fertilizer pipeline**:

```text
User Prompt ("DAP 18-46-0 in India cradle-to-grave", "Green ammonia vs SMR urea", "NPK 15-15-15 per kg N")
   │
   ▼
[1. Fertilizer Intent & Nutrient FU Parser]  ──▶ family (N1..N4, P, K, NPK, Bio), N-P-K vector, H2 route, scope, FU
   │
   ▼
[2. Composable Stage Graph Planner]          ──▶ bespoke PipelinePlan (factory chain + optional field/transport/EoL)
   │
   ▼
[3. Route-Conditional Question Engine]       ──▶ 4–6 high-impact questions (visible_if route & scope; literature defaults)
   │
   ▼
[4. Stoichiometric + IPCC Physics Resolver]  ──▶ N/P/K mass balance, NH3/HNO3/urea stoichiometry, IPCC Tier 1/2 field fluxes
   │
   ▼
[5. Scoped Diagram & Hybrid DB Linker]       ──▶ Pint-verified ProjectDiagram + optional LCI DB cross-check / strict no-DB mode
   │
   ▼
[6. Multi-Impact Solve, QA Gates & Advisor]  ──▶ GWP100 + Acidification + Eutrophication + Nutrient/Ha KPIs + Scenario Diffs
```

---

## 3. Fertilizer Family & Sub-Route Taxonomy (`8` Canonical Routes)

The classifier routes any prompt into one primary family (or a multi-nutrient blend):

| Route ID | Fertilizer Products Covered | Core Process Stages | Key Chemistry / Hotspot Physics |
|---|---|---|---|
| **N1 — Urea & Stabilized Urea** | Prilled/granular urea (`46-0-0`), coated/UF urea, urea + NBPT/DCD inhibitors | Gas/coal → `NH3` (Haber-Bosch) + captured `CO2` → Urea synthesis (`180 °C`, high pressure) → Prilling/granulation (+ coating/inhibitor) → *[optional]* Field use | Stoichiometric `0.567 t NH3 + 0.733 t CO2 / t urea` (practical `~0.58 / ~0.75`); **soil hydrolysis releases `0.20 t C/t × 44/12 = 733.3 kg CO2/t`** plus high `NH3` volatilization if unincorporated without NBPT. |
| **N2 — Nitric Acid, AN & CAN** | Ammonium Nitrate (`AN 33.5–34.5% N`), Calcium Ammonium Nitrate (`CAN 26–27% N`) | `NH3` synthesis → Ostwald `HNO3` plant (catalytic `N2O` abatement level!) → Neutralization → Prilling/granulation (+ `CaCO3`/dolomite for CAN) → *[optional]* Field use | **`HNO3` catalyst `N2O`** (`~7–9 kg N2O/t HNO3` unabated vs `<1.5 kg N2O/t` NSCR/secondary catalyst) often equals `30–60%` of factory GWP! Zero urea hydrolysis `CO2` on field; lower `NH3` volatilization than urea. |
| **N3 — Liquid UAN Solutions** | Urea Ammonium Nitrate (`UAN 28–32% N`) | Split `NH3` → parallel Urea melt + `HNO3`/AN solution → aqueous blending → bulk storage/transport | Avoids urea prilling & AN drying thermal load; higher transport mass per unit `N` (`28–32% N` vs `46% N`). |
| **N4 — Ammonia Color / Feedstock Matrix** | Grey (`SMR`/`POX`/Coal), Blue (`SMR/ATR + CCS`), Green (`Electrolysis H2 + ASU N2`), Turquoise (`methane pyrolysis`) | Hydrogen generation (`CH4` reforming vs `H2O` electrolysis) + `N2` air separation + Haber-Bosch loop | Electrolyzer `Electricity` intensity (`50–55 kWh/kg H2` -> `~9.0–10.0 MWh/t NH3`) × `grid_factors.csv`; CCS capture rate (`60–95%`) + methane upstream leakage (`CH4` `29.8` GWP100). **No free `CO2` for green urea unless biogenic/DAC CO2 is supplied.** |
| **P — Phosphate Fertilizers** | `DAP (18-46-0)`, `MAP (11-52-0)`, `TSP (0-46-0)`, `SSP (0-20-0)` | Phosphate rock mining/beneficiation → `S` burning / `H2SO4` plant (with exothermic steam export credit!) → Wet `H3PO4` digestion + phosphogypsum waste → Granulation (+ `NH3` for DAP/MAP) | `H2SO4` plant steam co-product energy credit; phosphogypsum disposal & fluorine/fluoride off-gases; freshwater `phosphate_water` runoff; trace cadmium (`Cd`) soil burden flag. |
| **K — Potash Fertilizers** | `MOP / KCl (0-0-60)`, `SOP / K2SO4 (0-0-50)` | Underground/solution mining → Comminution & flotation/evaporation + brine tailings (MOP); or Mannheim `KCl + H2SO4` / brine ion-exchange (SOP) | Lower GHG than N fertilizers (`~0.3–0.7 t CO2e/t K2O` for MOP), dominated by drying heat/hoisting power; higher SOP impact when produced via Mannheim furnace (`HCl` co-product allocation!). |
| **NPK — Compound & Bulk Blends** | Custom `N-P2O5-K2O` formulas (`15-15-15`, `12-32-16`, `20-10-10`, ODDA nitrophosphate) | Either **Steam-Granulated / Chemical NPK** (`NH3 + HNO3 + H3PO4 + KCl`) or **Dry Bulk Blending** (`Urea/AN + DAP/MAP + MOP + inert filler`) | **Exact linear nutrient solver:** parses `N-P-K` % from prompt and solves carrier mass shares so total `N`, `P2O5`, `K2O` + filler sum strictly to `1,000 kg/t`! |
| **Bio — Organic, Digestate & Recovered Nutrient** | Compost, livestock manure, anaerobic digestate, struvite (`MAP`), sewage sludge | Feedstock storage / AD / composting → dewatering / pelletizing → field spreading → *[optional]* avoided synthetic N/P/K substitution | `CH4` + `NH3` emissions during uncovered storage/composting; zero synthetic ammonia burden; optional `avoided=True` credit gated against double counting (`G-BALANCE`). |

---

## 4. Detailed Module Design Across EcoLens

### Module A — Nutrient-Aware Intent & Functional Unit Parser (`src/ecolens/agent/intent.py`)

1. **Fertilizer Trigger & Sub-Route Extraction (`FertilizerProfile` metadata on `IntentResult`):**
   - Regex parser for NPK tuples: `\b(\d{1,2})[-:/](\d{1,2})[-:/](\d{1,2})\b` (e.g., `"NPK 15-15-15"` → `(15, 15, 15)`).
   - Keywords for route detection:
     - `ammonia` feedstock modifier (`green ammonia`, `electrolytic`, `renewable hydrogen`, `blue ammonia`, `ccs`, `coal gasification`, `smr`).
     - Product form (`urea`, `nbpt`, `urease inhibitor`, `coated`, `ammonium nitrate`, `can`, `calcium ammonium nitrate`, `uan`, `diammonium phosphate`/`dap`, `monoammonium phosphate`/`map`, `triple superphosphate`/`tsp`, `single superphosphate`/`ssp`, `potash`/`mop`/`muriate of potash`/`kcl`, `sop`/`potassium sulfate`, `compost`/`digestate`/`struvite`).
2. **Scope Triggers (`_detect_scope`):**
   - Add field triggers for `cradle_to_grave`: `"field"`, `"soil"`, `"application"`, `"agronom"`, `"spreading"`, `"n2o"`, `"volatilization"`, `"leaching"`, `"farm"`, `"hectare"`, `"ha"`, `"crop"`.
   - Keep `cradle_to_gate` explicit when `"factory gate"`, `"ex-works"`, `"at plant"`, or `"cradle-to-gate"` appears.
3. **Nutrient & Agronomic Functional Unit (`_extract_functional_unit` + dual KPIs):**
   - Parse nutrient FUs cleanly: `"1 kg N"`, `"1 t N"`, `"1 kg P2O5"`, `"1 kg K2O"`, `"1 ha"` (stored as `kg` product on the graph with nutrient-fraction scaling or explicit `FU_BASIS` parameter = `product_mass` | `nutrient_N` | `nutrient_P2O5` | `nutrient_K2O` | `hectare`!).
   - Always compute & return normalized KPIs in `explain_calculation`: **`per t product`**, **`per kg active nutrient (N / P2O5 / K2O)`**, and (when `cradle_to_grave`) **`per ha`** at user `APPLICATION_RATE_KG_N_HA`.

---

### Module B — Physics, Stoichiometry & IPCC Field Engine (`src/ecolens/engine/fertilizer_physics.py`)

A pure deterministic Python module (no LLM dependency, no modifications to `solver.py` or `matrices.py`) called by `resolver.py`, `qa.py`, and `explain.py`:

1. **Chemical & Mass-Balance Relations:**
   - **Urea (`CH4N2O`, 46.6% theoretical N, 46.0% prilled N):**
     - `NH3_REQ_T_PER_T_UREA = (34.06 / 60.06) / 0.985 ≈ 0.576 t NH3/t` (user-overridable, default `0.580`).
     - `CO2_REQ_T_PER_T_UREA = (44.01 / 60.06) / 0.985 ≈ 0.744 t CO2/t` (captured from SMR or imported).
     - `UREA_HYDROLYSIS_CO2_KG_PER_T = 1000.0 * 0.46 * (12.011 / 28.014) * (44.009 / 12.011) ≈ 733.3 kg CO2/t` (exact IPCC Vol. 4 Eq. 11.13: `0.20 t C/t urea × 44/12 = 733.33 kg CO2/t`!).
   - **Nitric Acid & AN/CAN:**
     - `NH3_PER_T_HNO3 = 0.285 t NH3/t HNO3` (100% basis; ~95% Ostwald conversion efficiency).
     - `HNO3_N2O_KG_PER_T` = unabated `7.5 kg N2O/t HNO3` (BAT modern secondary/tertiary catalyst: `0.6–1.5 kg N2O/t`; no abatement: `7.5–9.0 kg N2O/t`).
     - `AN` (`34.5% N`, `NH4NO3`): `0.213 t NH3 + 0.788 t HNO3` per t AN; `CAN` (`27% N`): `0.783 t AN + 0.217 t CaCO3/dolomite` per t CAN.
   - **Phosphate (`DAP 18-46-0`, `MAP 11-52-0`, `TSP 0-46-0`):**
     - `DAP`: `0.220 t NH3 + 0.465 t P2O5 (as H3PO4)`; `H3PO4`: `~3.2 t phosphate rock + ~2.7 t H2SO4` per `1 t P2O5` (recovering `~0.9–1.1 GJ/t H2SO4` steam co-product energy).
   - **NPK Carrier Solver:**
     - Given grade `(N_pct, P2O5_pct, K2O_pct)`: solve `m_DAP = P2O5_pct / 46.0` (if DAP carrier chosen, subtracting `0.18 * m_DAP` from required N), `m_MOP = K2O_pct / 60.0`, remaining N met via `Urea` (`0.46`) or `AN` (`0.345`), remaining mass `1 - (m_DAP + m_MOP + m_N)` = inert `dolomite/clay filler` (clamped / flagged if grade exceeds pure carrier stoichiometry, e.g. `"NPK 40-40-40"` → physically impossible!).

2. **IPCC (2019 Refinement) Vol. 4 Ch. 11 Soil Emissions Module (`cradle_to_grave`):**
   Computes exact field air & water exchanges per functional unit as a function of `N_kg`, `P2O5_kg`, `climate_zone` (`wet` | `dry` | `temperate_default`), `fertilizer_form` (`urea` | `nitrate_can` | `organic`), and `inhibitor_mode` (`none` | `nbpt_urease` | `dcd_nitrification` | `double_inhibitor`):
   - **Direct Soil `N2O`:** `N_applied × EF1 × (1 - red_NI) × (44 / 28)` (`EF1 = 0.010` global aggregate; IPCC 2019 disaggregated `0.016` wet, `0.005` dry; nitrification inhibitor DCD reduction screening factor `~0.35`, literature range cited).
   - **Volatilization `NH3` + `NOx` (`nh3_vent`, `nox`):** `N_applied × FracGASF × (1 - red_UI) × (17 / 14)` where `FracGASF` depends on form (`0.15` surface urea, `0.03–0.05` AN/CAN, `0.21` organic; NBPT urease inhibitor reduction factor `~0.50`).
   - **Indirect `N2O` from Volatilization:** `N_applied × FracGASF × (1 - red_UI) × EF4 × (44 / 28)` (`EF4 = 0.010`).
   - **Leaching `NO3-` (`nitrate_water`) & Indirect `N2O`:** `N_applied × FracLEACH × EF5 × (44 / 28)` (`FracLEACH = 0.24` wet / `0.0` dry irrigated exception, `EF5 = 0.011`), plus `nitrate_water = N_applied × FracLEACH × (62 / 14)` for marine eutrophication.
   - **Soil Phosphate Runoff (`phosphate_water`):** `P2O5_applied × P_RUNOFF_FRAC × (95 / 142)` (`P_RUNOFF_FRAC ≈ 0.01–0.02`) for freshwater eutrophication.
   - **Urea Carbon Hydrolysis (`co2_fossil` or `co2_biogenic`):** `urea_kg × 0.7333 kg CO2/kg urea` (tagged `co2_fossil` when factory `CO2` comes from fossil SMR/coal; `co2_biogenic` only if user selects DAC/biogenic `CO2` in Green Urea!).

---

### Module C — Modular Playbook Blueprint + Scoped Builder (`builder.py` / `structure.py`)

Rather than writing 15 duplicated JSON playbooks, introduce a clean schema extension on `PlaybookSpec` (in `src/ecolens/agent/schemas.py`) and `assemble_playbook_diagram` (in `src/ecolens/agent/builder.py`):

1. **Scope & Route Conditioning on `PlaybookStage` / `PlaybookEdge`:**
   - Optional `include_if_scopes: list[str]` (e.g. `["cradle_to_grave"]` on `field_application`, `outbound_freight`, `bag_eol` so `cradle_to_gate` cleanly prunes field nodes without leaving zero-scaling islands!).
   - Optional `include_if_params: dict[str, Any]` (e.g. `{"ROUTE": ["N1_UREA", "N3_UAN"]}` or `{"H2_SOURCE": ["electrolysis"]}`).
2. **Playbook Files (`data/agent/playbooks/`):**
   - `fertilizer_nitrogen.json` (covers `N1 Urea`, `N2 AN/CAN`, `N3 UAN`, `N4 Grey/Blue/Green Ammonia` via route & feedstock selectors + optional field stage).
   - `fertilizer_phosphate_potash_npk.json` (covers `DAP`, `MAP`, `TSP`, `SSP`, `MOP`, `SOP`, and arbitrary algebraic `NPK N-P-K` compound/bulk blends).
   - `fertilizer_organic_bio.json` (covers compost, manure, anaerobic digestate, struvite recovery, and optional mineral substitution credits).

---

### Module D — Route-Conditional Guided Questions (`questions.py` + `resolver.py`)

Only prompt the user with high-impact decisions relevant to their detected route (`visible_if` filtering already supported by `Question.visible_if`!):

1. **`fert_route`** (if ambiguous): Urea / AN / CAN / UAN / Ammonia / DAP / MAP / TSP / MOP / SOP / NPK Blend / Biofertilizer.
2. **`h2_feedstock`** (`visible_if` N-containing products): Natural Gas SMR (default), Coal Gasification, SMR + CCS (Blue, specify % capture), Electrolysis Green H₂ (grid vs dedicated renewable PPA).
3. **`hno3_abatement`** (`visible_if` AN / CAN / UAN / nitrophosphate NPK): Modern catalytic abatement (`<1.5 kg N2O/t`), partial (`~3.5`), or unabated older plant (`~8.0`).
4. **`npk_grade_and_blend`** (`visible_if` NPK): `N-P2O5-K2O` % + Steam-granulated vs Bulk dry blend.
5. **`include_field_use` & `climate_zone`** (`visible_if` `cradle_to_grave` or fertilizer field query): Climate (`temperate_wet`, `dry`, `default_ipcc`), application incorporation, and **`inhibitor_type`** (None vs NBPT urease vs DCD nitrification vs double).
6. **`functional_unit_basis`**: Product mass (`1 t product`), Nitrogen nutrient (`1 kg N`), Phosphorus (`1 kg P2O5`), Potash (`1 kg K2O`), or Hectare (`1 ha`).

Every question specifies `unsure_policy: "use_default"` backed by documented EC LVIC-AAF BREF / Fertilizers Europe / Brentrup et al. (2016) / IPCC (2019) defaults.

---

### Module E — Expanded Starter Flows & Fertilizer QA Gates (`qa.py`, `data/starter/`)

1. **New Starter Flows & Background LCI (`flows_agent.csv`, `background_lci.csv`, `methods/*.csv`):**
   - Intermediates: `nitric_acid`, `ammonium_nitrate`, `can_fertilizer`, `phosphate_rock`, `sulfuric_acid`, `phosphoric_acid`, `dap_fertilizer`, `map_fertilizer`, `potash_kcl`, `potassium_sulfate`, `green_hydrogen`, `lime_caco3`, `inhibitor_additive`.
   - Soil / Toxic emissions (Phase 2 LCIA enrichment): `cadmium_soil` / `cadmium_water` (important for P-fertilizer hotspot visibility) and `hcl_air` (Mannheim SOP route).
2. **Five Fertilizer Domain QA Sub-Checks Inside `run_qa_gates` (`src/ecolens/agent/qa.py`):**
   - **Check F1 — Stoichiometric & Element Conservation (`G-BALANCE`):** Verify N, P₂O₅, and K₂O atom conservation from feedstocks through product (`tolerance <= 2%`), and check urea `NH3`/`CO2` stoichiometry; block physically impossible NPK formulas (`N + P2O5 + K2O` exceeding pure carrier sum, e.g. `40-40-40`).
   - **Check F2 — Urea Soil CO₂ Hydrolysis Mandatory Gate (`G-BALANCE`):** Whenever a urea-containing route is run in `cradle_to_grave`, verify `733 kg CO2/t urea` (`±5%`) is emitted in `field_application`; warn/fail if omitted.
   - **Check F3 — Green Urea CO₂ Loop Double-Counting Guard (`G-BALANCE`):** If `H2_SOURCE == electrolysis` and product is `Urea`, block ungrounded `"CO2 capture credit"` unless `CO2` source is verified biogenic/DAC AND released on field (`net fossil GWP` check).
   - **Check F4 — Route- & Scope-Specific Sanity Bands (`G-SANITY`):** Check calculated GWP against distinct reference envelopes per route & scope (e.g., Urea C2G `1.3–2.9`, Urea C2Gr `4.5–7.5`, Green NH3 w/ Solar PPA `0.15–0.70`, DAP C2G `1.1–2.3`, MOP C2G `0.25–0.75 t CO2e/t`).
   - **Check F5 — Multi-Impact Fertilizer Trade-Off Alert (`G-COMPLETE` / advisor):** Flag when `gwp100_ar6` improves (e.g. switching to Green Urea) while `ef31_acidification` (`NH3`) or `ef31_eutrophication_marine` (`NO3-`) stays high without inhibitors, prompting multi-category inspection.

---

## 5. Rich Agent Execution & Comparative Output (`explain.py`)

For every executed fertilizer model, `explain_calculation` generates:
1. **Factory vs Field Split:** Separates Scope 1/2/3 factory gate burden (`NH3` / `HNO3` / `H3PO4` / utilities) from transport & agricultural field emissions (`CO2` hydrolysis, direct `N2O`, indirect `N2O`, `NH3`, `NO3-`, `PO4^3-`).
2. **Multi-Basis KPI Header:** Impact shown simultaneously **per `t product`**, **per `kg N / P2O5 / K2O`**, and (when application rate given) **per `ha`**.
3. **1-Click Sensitivity / Counterfactual Scenario Suggestions (`/api/compare`):**
   - *N-carrier switch:* Grey SMR Urea vs Blue Urea (+CCS) vs Green CAN (zero hydrolysis CO₂ + electrolytic H₂).
   - *Plant abatement:* Unabated AN (`~8 kg N2O/t HNO3`) vs NSCR Abated AN (`<1.0 kg N2O/t`).
   - *Agronomy mitigation:* Surface Urea vs NBPT+DCD Double-Inhibited Urea (`-NH3` acidification + `-N2O`).

---

## 6. Phased Implementation Roadmap & Verification Plan

| Phase | Deliverables | Verification Tests |
|---|---|---|
| **Phase 1 — Core Chemistry, Intent & Flows** | Add `fertilizer_physics.py`, expand `flows_agent.csv` & `background_lci.csv`, add nutrient FU + NPK regex parsing in `intent.py`. | Unit tests for NPK matrix solver (`15-15-15`, `40-40-40` reject), urea `733.3 kg CO2/t` hydrolysis, and IPCC 2019 Tier 1 `EF1`/`FracGASF`/`FracLEACH` exact hand calculations. |
| **Phase 2 — Playbooks & Scope-Aware Builder** | Add `include_if_scopes` / `include_if_params` in `builder.py` + `schemas.py`; author `fertilizer_nitrogen.json`, `fertilizer_phosphate_potash_npk.json`, `fertilizer_organic_bio.json`; deprecate the catch-all `fertilizer_urea` BOM trigger overlap. | Matrix + Brightway (`bw2calc`) cross-check on generated Grey Urea, Abated CAN, DAP, MOP, and NPK `15-15-15` diagrams across both `cradle_to_gate` and `cradle_to_grave`. |
| **Phase 3 — QA Gates, DB Grounding & Explain** | Add Checks `F1–F5` in `qa.py`, `hybrid` DB ranking hooks (preferring fertilizer/ammonia/acid processes via `_name_overlap` + `_db_amount`), and Factory-vs-Field + Nutrient KPI summaries in `explain.py`. | End-to-end `process_turn` tests in both `hybrid` and `no_database` modes verifying zero hardcoded placeholder fallback across all 8 routes. |
| **Phase 4 — UI & Browser E2E** | Expose Nutrient KPI badges & 1-click Grey/Blue/Green/Inhibitor comparison chips in `AgentDock.tsx`; add CDP browser Playwright/CDP test in `tests/test_ui_browser.py`. | `npm --prefix frontend run typecheck && build`, `pytest -q --ignore=tests/test_ui_browser.py`, `pytest tests/test_ui_browser.py -v`. |
