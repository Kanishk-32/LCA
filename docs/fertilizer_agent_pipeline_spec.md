# EcoLens Fertilizer Pipeline Specification — v2

**Status:** v2 (Round 3). Supersedes the v1 specification of Round 2, which described the pipeline
*before* the fertilizer physics audit. This version documents what is implemented in the
repository today, including the numeric corrections, the strict validation contract, and the
provenance status of every constant.

**Goal (unchanged):** let the EcoLens LCA Planning Agent (`src/ecolens/agent/`) turn *any*
fertilizer prompt (straight N, P, K, custom NPK grades, green/blue ammonia, co-products,
biofertilizers/digestates, inhibitors, field application vs factory gate) into a rigorous
route-specific **plan** plus deterministic multi-impact **execution**.

**Hard constraints:** no LLM inside the physics path, no edits to `src/ecolens/engine/solver.py`
or `src/ecolens/engine/matrices.py`, and no fabricated defaults — every number carries a
`derived` / `literature` / `assumption` / `placeholder` label (see §4).

---

## 1. Pipeline Overview

```text
Prompt ("DAP 18-46-0 in India cradle-to-grave", "Green ammonia vs SMR urea", "NPK 15-15-15 per kg N")
   │
   ▼
[A. Nutrient-aware intent & FU parser]   intent.py    → route (N1..N4, P, K, NPK, Bio), NPK vector,
                                                        H2 route, scope, FU basis, canonical
                                                        climate_zone + fertilizer_form
   ▼
[B. Composable stage graph planner]      builder.py   → scope-conditioned diagram (field stage pruned
                                                        for cradle_to_gate)
   ▼
[C. Route-conditional question engine]   questions/resolver.py
   ▼
[D. Stoichiometry + IPCC field physics]  engine/fertilizer_physics.py  (pure, deterministic)
   ▼
[E. Scoped diagram & hybrid DB linker]   builder.py / structure.py
   ▼
[F. Multi-impact solve, QA gates]        qa.py        → GWP100 + acidification + eutrophication,
                                                        nutrient & per-ha KPIs, G-FERT-* gates
```

## 2. Route Taxonomy (8 canonical routes)

| Route | Products | Core stages | Key physics |
|---|---|---|---|
| **N1_UREA** | Prilled/granular urea (46-0-0), inhibited urea | gas/coal → NH₃ → urea synthesis → prilling | 0.5672 t NH₃/t and 0.7328 t CO₂/t stoichiometric; soil hydrolysis 733.33 kg CO₂/t (IPCC Eq. 11.13) |
| **N2_AN_CAN** | AN 33.5–34.5% N, CAN 26–27% N | NH₃ → Ostwald HNO₃ → neutralization → prilling | **0.4367 t NH₃/t AN** cradle ammonia (neutralization + HNO₃ feed); HNO₃ catalytic N₂O 0.6–9.0 kg/t |
| **N3_UAN** | UAN 28–32% N | split NH₃ → urea melt + AN solution → blending | no prilling/drying load, higher transport mass per kg N |
| **N4_AMMONIA** | Grey / blue / green / turquoise NH₃ | H₂ (SMR/ATR/POX/electrolysis) + ASU N₂ + Haber-Bosch | electrolyzer 9.5 MWh/t NH₃; CCS capture rate; no free CO₂ for green urea |
| **P_PHOSPHATE** | DAP 18-46-0, MAP 11-52-0, TSP 0-46-0, SSP 0-20-0 | rock → H₂SO₄ → wet H₃PO₄ → granulation | 3.2 t rock + 2.7 t H₂SO₄ per t P₂O₅; PO₄ runoff 1.3381 kg PO₄/kg P₂O₅ |
| **K_POTASH** | MOP 0-0-60, SOP 0-0-50 | mining → comminution → flotation/evaporation | drying heat dominates; Mannheim SOP has HCl co-product |
| **NPK_BLEND** | Any `N-P₂O₅-K₂O` grade | chemical granulation or dry bulk blend | exact linear carrier solve (see §5) |
| **BIO_ORGANIC** | Compost, manure, digestate, struvite | storage/AD/composting → dewatering → spreading | CH₄ + NH₃ during storage; FracGASF 0.21; optional avoided-substitution credit |

## 3. Physics Reference (`src/ecolens/engine/fertilizer_physics.py`)

### 3.1 Derived conversions

| Quantity | Formula | Value | Status |
|---|---|---|---|
| N₂O-N → N₂O | 44.009 / 28.014 | 1.570964 kg/kg | derived |
| NH₃-N → NH₃ | 17.031 / 14.007 | 1.215892 kg/kg | derived |
| NOx-N → NO₂ | 46.006 / 14.007 | 3.284501 kg/kg | derived |
| NO₃-N → NO₃⁻ | 62.004 / 14.007 | 4.426644 kg/kg | derived |
| **P₂O₅ → PO₄** | 2 × 94.971 / 141.944 | **1.338147 kg/kg** | derived |

> The pre-Round-3 module used `95/142 = 0.6690` for phosphate runoff, which omitted the factor of
> **2** for the two P atoms in P₂O₅ (elemental `P/P₂O₅` is `2 × 30.974 / 141.944 = 0.4364`). Reported
> as PO₄ it understated freshwater phosphate release by ~2× (Task 2).

### 3.2 Urea

| Quantity | Formula | Value |
|---|---|---|
| NH₃ stoichiometric | 34.062 / 60.056 | 0.5672 t/t |
| NH₃ practical (98.5% yield) | 0.5672 / 0.985 | 0.5758 t/t |
| CO₂ stoichiometric | 44.009 / 60.056 | 0.7328 t/t |
| Soil hydrolysis CO₂ | 1000 × 0.20 t C/t × 44/12 | 733.33 kg/t |

### 3.3 Nitric acid, AN and CAN (Task 3)

| Quantity | Formula | Value | Status |
|---|---|---|---|
| HNO₃ per t AN | 63.013 / 80.043 | 0.7872 t/t | derived |
| NH₃ neutralization per t AN | 17.031 / 80.043 | 0.2128 t/t | derived |
| NH₃ per t HNO₃ (Ostwald) | (17.031 / 63.013) / 0.95 | 0.2845 t/t | derived from an `assumption` yield |
| NH₃ embodied in that HNO₃ | 0.7872 × 0.2845 | 0.2240 t/t | derived |
| **Total NH₃ per t AN** | 0.2128 + 0.2240 | **0.4367 t/t** | derived |
| Total NH₃ per t CAN | 0.4367 × 0.783 | 0.3419 t/t | derived |

> The pre-Round-3 constant `AN_NH3_PER_T = 0.213` was the neutralization step alone and omitted the
> ammonia consumed upstream in the Ostwald HNO₃ plant, understating AN cradle ammonia (and the
> associated SMR burden) by roughly 2× (Task 3). CAN scaled identically.

## 4. IPCC (2019) Vol. 4 Ch. 11 Field Factors

| Factor | Values | Status | Source |
|---|---|---|---|
| `IPCC_EF1` | wet 0.016, dry 0.005, temperate_default 0.010 | literature | IPCC 2019 Refinement, Table 11.1 |
| `IPCC_EF4` | wet 0.014, dry 0.005, **default 0.010** | literature | IPCC (2019 Refinement) Vol. 4 Ch. 11 Table 11.3 |
| `IPCC_EF5` | 0.011 | literature | IPCC Table 11.3 |
| `IPCC_FRAC_GASF` | urea 0.15, ammonium_nitrate 0.05, ammonium 0.08, nitrate 0.01, organic 0.21 | literature | IPCC Table 11.3 |
| `IPCC_FRAC_LEACH` | wet 0.24, dry **0.0**, default 0.24 | literature | IPCC Table 11.3; the 0 value is conditional on *unirrigated* dry systems |
| `P_RUNOFF_FRAC_DEFAULT` | 0.015 | **placeholder** (`TODO owner`) | 1–2% screening band; no catchment measurement cited |
| `NOX_FRACTION_OF_VOLATILIZED_N` | 0.05 | assumption | literature vent splits span 0.02–0.15 |
| `NBPT_NH3_REDUCTION` | 0.50 | assumption | literature mid-range |
| `DCD_N2O_REDUCTION` | 0.35 | assumption | literature mid-range |

Equations (`cradle_to_grave` only):

```text
direct N2O      = N × EF1 × (1 − red_NI) × 44.009/28.014
volatilized N   = N × FracGASF × (1 − red_UI)
NH3             = volatilized N × 17.031/14.007
NOx             = volatilized N × 0.05 × 46.006/14.007
indirect N2O    = volatilized N × EF4 × 1.570964
leached N       = N × FracLEACH
NO3- water      = leached N × 4.426644
indirect N2O    = leached N × EF5 × 1.570964
PO4 water       = P2O5 × P_runoff_frac × 1.338147
urea CO2        = urea_kg × 0.73333   (co2_fossil unless biogenic/DAC CO2 declared)
```

**Dry-climate leaching:** the IPCC 0 default applies to dry climates *without irrigation*. An
irrigated dry-climate system must pass `frac_leach_override` (0–1); inheriting zero silently would
hide all leaching emissions. `frac_leach_override` is range-validated like every other fraction.

## 5. NPK Carrier Solver

`solve_npk_blend(n_pct, p2o5_pct, k2o_pct, *, n_carrier="urea", p_topup_carrier="tsp")`

Carriers: urea (46-0-0), ammonium nitrate (34.5-0-0), DAP (18-46-0), MAP (11-52-0), TSP (0-46-0),
MOP (0-0-60), inert filler.

1. **Potash:** `MOP = K₂O_pct × 10 / 0.60`.
2. **Phosphate, DAP first.** DAP carries 18% N as well as 46% P₂O₅, so
   `DAP = min(P₂O₅_kg / 0.46, N_kg / 0.18)` — whichever constraint binds first.
3. **Phosphate top-up.** Remaining P₂O₅ is supplied by:
   - `p_topup_carrier="tsp"` (default): TSP has no co-nutrient, so the solve is exact for *any*
     N:P ratio, including zero N (e.g. `0-46-0`).
   - `p_topup_carrier="map"`: DAP + MAP are solved as a 2×2 linear system
     (`0.46·DAP + 0.52·MAP = P₂O₅`, `0.18·DAP + 0.11·MAP = N`). This is feasible only inside the
     N:P₂O₅ window 0.211–0.391; outside it a `ValueError` names the window and points at TSP.
4. **Nitrogen balance:** `N_carrier = (N_kg − N_from_DAP/MAP) / n_frac`, `n_frac` = 0.46 (urea) or
   0.345 (AN). `n_carrier="an"` is an accepted alias (warns).
5. **Filler:** `1000 − Σ carriers`.
6. **Rejection:** negative inputs, and any grade whose minimum carrier mass exceeds 1,000 kg/t.
   The message reports the carrier total: `NPK 40-40-40` → `2,065.5 kg/t (> 1,000 kg/t)`.

Result fields: `dap_kg_per_t`, `map_kg_per_t`, `tsp_kg_per_t`, `mop_kg_per_t`,
`n_carrier_kg_per_t`, `filler_kg_per_t`, `total_kg_per_t`, `n_carrier`. The two new phosphate
fields default to `0.0`, so existing callers keep working.

## 6. Validation Contract (no silent fallbacks)

- `resolve_climate_zone(raw)` / `resolve_fertilizer_form(raw)` map free text through explicit alias
  maps and raise `ValueError` listing the allowed keys for anything unknown. Documented aliases
  (`nitrate_can`, `humid`, `semi-arid`, `manure`, …) normalize with a `FertilizerAliasWarning`.
- `compute_field_emissions` uses those resolvers as its only lookup path — no
  `dict.get(key, default)`. Unknown `inhibitor_mode`, out-of-range `p_runoff_frac`, and
  out-of-range `frac_leach_override` also raise.
- `intent.py` reports `fertilizer_form` in canonical form, or `None` when the applied N form is
  genuinely ambiguous (compound NPK, UAN urea/AN blends, ammonia routes) rather than defaulting to
  `urea`. Only an explicit "ammonium nitrate" / "calcium ammonium nitrate" mention or route
  `N2_AN_CAN` yields `ammonium_nitrate`; bare English "an"/"can" are not treated as AN.

## 7. Playbooks & Data Labels

`fertilizer_nitrogen.json`, `fertilizer_phosphate_potash_npk.json`,
`fertilizer_organic_bio.json` (plus the three domain playbooks = **6 total**).

- Every `PlaybookParameter` carries `data_status` ∈ {`derived`, `assumption`, `literature`}
  (`src/ecolens/agent/schemas.py`), asserted by test.
- **The engine owns the numbers.** `resolve_session_parameters` calls
  `field_emission_parameters()` (in `fertilizer_physics.py`) and overwrites every field-emission
  parameter the active playbook declares — `FIELD_DIRECT_N2O_KG_PER_T`,
  `FIELD_N2O_INDIRECT_VOL_KG_PER_T`, `FIELD_N2O_INDIRECT_LEACH_KG_PER_T`, `FIELD_NOX_KG_PER_T`,
  `FIELD_NH3_KG_PER_T`, `FIELD_NITRATE_KG_PER_T`, `FIELD_P_RUNOFF_KG_PER_T`,
  `FIELD_CO2_HYDROLYSIS_KG_PER_T` — using the playbook's own nutrient basis
  (`N_CONTENT_FRAC` × 1,000 kg for urea, `DIGESTATE_N_KG_PER_T` for digestate,
  `PRODUCT_N_CONTENT_FRAC` / `PRODUCT_P2O5_CONTENT_FRAC` for a compound grade), the intent
  profile's `climate_zone` and `inhibitor_mode`, and the playbook's pinned applied-N form
  (urea / organic / urea). The JSON values are **documented defaults**: they must equal the engine
  output (asserted at `1e-3` relative) but they are never what a diagram solves with.
- The field stage is `"stage": "use"`, not `"grave"`. `is_waste_treatment_edge()` treats a
  `process → process` edge into a `grave` node as **waste treatment**, which disconnected the
  factory stage and made every cradle-to-grave fertilizer run report field emissions only.
- Cradle-to-grave `n2o` edges sum direct EF1 + indirect EF4 (volatilization) + indirect EF5
  (leaching); the earlier direct-only edge understated field N₂O by 29%.
- Sources that name a reference resolve to `docs/citation_audit.md` or `paper/paper.bib`
  (EC LVIC-AAF BREF 2007, Brentrup et al. 2016, IPCC 2006/2019, Fertilizers Europe). Sources with
  no citable reference are prefixed `TODO owner:`.
- `scripts/verify_dois.py` → `docs/doi_check.md`: 8/8 DOIs resolve and match Crossref metadata.

## 8. Golden Regression Values (`tests/test_fertilizer_golden.py`, rel. tol 5e-4)

`GWP100 N₂O = 273` (AR6), EF1 0.010 (0.016 wet), EF4 0.010 (0.014 wet), EF5 0.011, FracLEACH 0.24.
The same values are asserted end-to-end through the resolved diagram, where 1 t urea cradle-to-grave
now solves to **4,508.7 kg CO2e/t** (985.8 factory + 3,522.9 field).

| Case | N₂O (kg) | NH₃ (kg) | NO₃⁻ (kg) | N₂O CO₂e (kg) |
|---|---:|---:|---:|---:|
| 1 kg N as urea, temperate | 0.02222 | 0.1824 | 1.0624 | 6.066 |
| 1 kg N as AN/CAN, temperate | 0.02065 | 0.0608 | 1.0624 | 5.637 |
| 1 kg N as urea, wet | 0.03259 | 0.1824 | 1.0624 | 8.897 |
| 1 t urea (460 kg N), field | 10.221 | 83.90 | 488.7 | 2,790.4 (+733.33 hydrolysis = 3,523.7) |
| 150 kg N/ha as urea | 3.333 | 27.36 | 159.4 | 909.9 |

## 9. Known Limitations (owner decisions open)

1. `P_RUNOFF_FRAC_DEFAULT = 0.015` is a placeholder; eutrophication results are screening-grade.
2. `NBPT_NH3_REDUCTION` (`0.50`) and `DCD_N2O_REDUCTION` (`0.35`) are `placeholder` entries awaiting a cited meta-analysis; `FracGASF` organic (`0.21`) is `unverified` pending IPCC source confirmation.
3. `FracGASF` for organic N (0.21) is applied to an *assumed* 20 kg N/t digestate in the organic
   playbook — replace with a measured digestate analysis before reporting.
4. `fertilizer_phosphate_potash_npk` cradle-to-grave runs raise `G-PROV` to `warn` by design: the
   phosphate-runoff flow is honestly labelled a placeholder.
5. The compound NPK field stage emits **only phosphate runoff**: a 15-15-15 product carries
   150 kg N/t but has no N₂O/NH₃/NO₃ edges, so its cradle-to-grave GWP equals its cradle-to-gate
   851.9 kg CO2e/t. The engine values are available (`PRODUCT_N_CONTENT_FRAC` is wired); adding the
   flows is a modelling decision worth ~800 kg CO2e/t and is left to the owner.
6. `frontend/src/features/comparison/comparisonData.ts` L132 still reads "8 archetypes, 3
   playbooks"; the correct count is 6 playbooks and it needs a frontend rebuild (deferred, since
   the frontend has unrelated uncommitted work).
7. The planned refactor into `src/ecolens/domain/fertilizer/` (`constants.py`, `stoichiometry.py`,
   `npk_solver.py`, `field_emissions.py`) is documented in the module docstring but not executed,
   to keep this round's diff reviewable.
