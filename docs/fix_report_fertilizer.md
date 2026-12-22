# EcoLens Fix Report — Round 3 (Fertilizer Pipeline & Version Drift)

**Base state:** `HEAD` `349633b` (tag `v2.1.0` on `213a2ad`), all Round 3 edits left **uncommitted**
in the working tree. No `git commit` / `push` / `tag` / `rebase` was run.

**Core engine integrity:** `git diff --stat src/ecolens/engine/solver.py src/ecolens/engine/matrices.py`
returns nothing — both files untouched. BAFU packs and `desktop/dist/` were not modified (the
`653M` `desktop/dist/` tree is still awaiting the owner's keep/delete decision).

**Scope note:** Task 1 (version bump `2.0.2 → 2.1.0`, tag check) was already applied before the
Round 3 pause; this round executed Tasks 2–9 on top of it.

---

## 1. Task-by-Task Changes

### Task 2 — PO₄ runoff factor (`E2`)

`src/ecolens/engine/fertilizer_physics.py`

- Replaced the `95.0 / 142.0 = 0.6690` ratio (which omitted the factor of **2** for the two P atoms in P₂O₅; elemental P/P₂O₅ is `0.4364`) with
  `PO4_PER_P2O5 = 2 * 94.971 / 141.944 = 1.338147` kg PO₄/kg P₂O₅ — the correct
  **PO₄/P₂O₅** stoichiometry. The old constant understated freshwater phosphate release by ~2×.
- Molar masses are now named constants (`MOLAR_N`, `MOLAR_PO4`, `MOLAR_P2O5`, …) so every
  conversion is recomputable from `derived` arithmetic.
- `data/agent/playbooks/fertilizer_phosphate_potash_npk.json`: `FIELD_P_RUNOFF_KG_PER_T`
  `1.5053 → 3.0108` (150 kg P₂O₅ × 0.015 × 1.338147), plus the matching `phosphate_water` edge.

Observed: `compute_field_emissions(n_applied_kg=0, p2o5_applied_kg=100, p_runoff_frac=0.015)`
→ `phosphate_water_kg = 2.007221` (was `1.0035…` with the old ratio).

### Task 3 — AN & CAN upstream NH₃ (`E3`)

- `AN_NH3_PER_T` split into two `derived` components:
  - neutralization `17.031 / 80.043 = 0.212773` t NH₃/t AN,
  - Ostwald HNO₃ feed `0.787239 × (17.031 / 63.013) / 0.95 = 0.223972` t NH₃/t AN
    (`OSTWALD_NH3_YIELD = 0.95`, labelled `assumption`),
  - **total `0.436745` t NH₃/t AN** (was `0.213`).
- `CAN_NH3_PER_T = 0.436745 × 0.783 = 0.341972` t NH₃/t CAN now scales identically.
- `NH3_PER_T_HNO3` is now derived (`0.284502` instead of the rounded `0.285`) and
  `AN_HNO3_PER_T` is derived (`0.787239` instead of `0.788`).

**AN GWP before/after (screening, labelled).** There is no shipped AN diagram to re-solve, so the
delta is reported on the ammonia burden only, with a stated ammonia factor of
`2.0 t CO₂e/t NH₃` (typical European SMR range `1.6–2.5`, **assumption**), and BAT HNO₃ N₂O of
`1.0 kg N₂O/t HNO₃` (× 273 = `214.9 kg CO₂e` per t AN at `0.7872 t HNO₃/t AN`):

| AN cradle-to-gate component | Before (`0.213`) | After (`0.4367`) |
|---|---:|---:|
| NH₃ demand (t/t AN) | 0.213 | 0.4367 |
| Ammonia burden at 2.0 t CO₂e/t NH₃ | 426 | 873 |
| HNO₃ N₂O at BAT (kg CO₂e) | 215 | 215 |
| **Total (kg CO₂e/t AN)** | **641** | **1,088** (+70%) |

At the `1.6–2.5` ammonia-factor range the added burden is `+0.36 … +0.56 t CO₂e/t AN`. The
pre-fix model omitted the HNO₃ plant's ammonia feed entirely; the playbook sanity band
(`N2_AN_CAN` cradle-to-gate `800–3,800 kg CO₂e/t`) still contains both figures, so no band change
was needed.

### Task 4 — NPK carrier solver (`E4`)

- Carrier set now covers urea (`46-0-0`), ammonium nitrate (`34.5-0-0`), DAP (`18-46-0`),
  MAP (`11-52-0`), TSP (`0-46-0`), MOP (`0-0-60`) + filler.
- Phosphate is solved DAP-first, limited by `min(P₂O₅/0.46, N/0.18)`; the remainder is topped up
  with TSP (N-free, always exact) or — via `p_topup_carrier="map"` — with MAP solved jointly as a
  2×2 system, feasible only inside the `0.211–0.391` N:P₂O₅ window (outside it a `ValueError`
  names the window and points at TSP).
- Backward-compatible fields added: `map_kg_per_t`, `tsp_kg_per_t` (both default `0.0`).
- The `40-40-40` rejection no longer trips the "sum exceeds 100%" shortcut; it reports the real
  carrier mass: **"minimum carriers require 2,065.5 kg/t (> 1,000 kg/t)"**.
- Behaviour change: `5-46-0` used to raise "cannot be formulated with DAP"; it is now solved
  correctly as DAP `277.7778` + TSP `722.2222` (exactly 1,000 kg/t), and the genuinely impossible
  `0-52-0` raises (520 kg P₂O₅ needs 1,130 kg TSP/t).

Observed: `15-15-15` unchanged (DAP `326.087`, MOP `250.0`, urea `198.4877`, filler `225.4253`);
`12-32-16` → DAP `666.6667` + TSP `28.9855` + MOP `266.6667` + filler `37.6812` = `1,000`;
`12-32-16` with MAP → DAP `632.5581` + MAP `55.8140`.

### Task 5 — Stop silent fallbacks

`src/ecolens/engine/fertilizer_physics.py`, `src/ecolens/agent/intent.py`

- `CLIMATE_ZONE_ALIASES` / `FERTILIZER_FORM_ALIASES` + `resolve_climate_zone()` /
  `resolve_fertilizer_form()`: unknown keys raise `ValueError` listing allowed values and aliases;
  aliases (`nitrate_can`, `humid`, `semi-arid`, `manure`, `uan`, …) normalize and emit a
  `FertilizerAliasWarning`.
- `compute_field_emissions` no longer uses `dict.get(key, default)` for `climate_zone` /
  `fertilizer_form`; `inhibitor_mode`, `p_runoff_frac` and the new `frac_leach_override` are
  range/enum validated too.
- `solve_npk_blend` validates `n_carrier` and `p_topup_carrier` through the same alias mechanism.
- `intent.py` gained `FertilizerProfile.fertilizer_form` (canonical, or `None` when genuinely
  ambiguous — compound NPK, UAN blends and ammonia routes no longer inherit `urea` by accident;
  bare English "an"/"can" no longer match an ammonium-nitrate form, only "ammonium nitrate" /
  "calcium ammonium nitrate" / route `N2_AN_CAN` do) and routes `climate_zone` through the strict
  resolver.

### Task 6 — IPCC 2019 factor alignment (`E8–E11`, `E13`)

- Climate-dependent `EF4`: `wet 0.014`, `dry 0.005`, `temperate_default 0.010` per IPCC (2019 Refinement) Vol. 4 Ch. 11 Table 11.3.
- `FracGASF` split by form: `urea 0.15`, `ammonium_nitrate 0.05` (IPCC 2019 range `0.00–0.20`; was 0.04 for `nitrate_can`),
  `nitrate 0.01`, `ammonium 0.08`, `organic 0.21` (labelled `unverified` pending IPCC source confirmation).
- All N→species conversions switched from rounded `44/28`, `17/14`, `62/14`, `46/14` to molar
  masses (`1.570964`, `1.215892`, `4.426644`, `3.284501`).
- `FracLEACH dry = 0` documented as the IPCC *unirrigated* condition, with a new validated
  `frac_leach_override` so irrigated dry systems do not silently inherit zero leaching.
- Labels: `NOX_FRACTION_OF_VOLATILIZED_N` (`assumption`), `NBPT_NH3_REDUCTION` (`placeholder`, `TODO owner`),
  `DCD_N2O_REDUCTION` (`placeholder`, `TODO owner`), `P_RUNOFF_FRAC_DEFAULT` (`placeholder`, `TODO owner`).
- Machine-readable `IPCC_FACTOR_PROVENANCE` registry (`FactorProvenance(status, source)`) covers
  EF1/EF4/EF5/FracGASF/FracLEACH plus the derived stoichiometry, asserted by test.

Golden table (rel. tol `5e-4`) reproduces `plan §3` exactly: `0.02222 / 0.1824 / 1.0624 / 6.066`
(urea temperate), `0.02065 / 0.0608 / 1.0624 / 5.637` (AN), `0.03259` (urea wet), `10.221 / 83.90 /
488.7 / 2,790.4 / 3,523.7` (1 t urea), `3.333 / 27.36 / 159.4 / 909.9` (150 kg N/ha). Digit deltas
at the 4th–5th significant figure come from quoting the table to 4 s.f. (`0.020643 → 0.02065`,
`10.2182 → 10.221`) and are inside tolerance.

### Task 7 — Golden-value regression suite

`tests/test_fertilizer_golden.py` (new, 7 tests): molar conversion factors, the three per-kg-N
cases, 1 t urea field application, 150 kg N/ha, and urea hydrolysis. Each test writes out the
hand formula it locks in a docstring, tolerance `5e-4`.

### Task 8 — Playbook labels & DOI check

- `src/ecolens/agent/schemas.py`: `PlaybookParameter.data_status`
  (`derived | assumption | literature`, optional) so the labels are machine-readable.
- All fertiliser playbook parameters labelled; field-emission values re-synced to the engine and
  asserted equal (`tests/test_fertilizer_pipeline.py::test_fertilizer_playbooks_label_sources_and_match_engine_values`).
- Playbook sources with a citable reference (EC LVIC-AAF BREF 2007, Brentrup et al. 2016,
  IPCC 2006/2019, Fertilizers Europe) resolve to `docs/citation_audit.md` / `paper/paper.bib`.
  Sources with no citable reference are now prefixed `TODO owner:` (rotary-dryer heat, digestate
  dewatering electricity, covered-storage CH₄).

**Values changed in playbooks:**

| Playbook | Parameter | Before | After | Why |
|---|---|---:|---:|---|
| `fertilizer_nitrogen` | `FIELD_DIRECT_N2O_KG_PER_T` | 7.2286 | 7.2264 | `44.009/28.014` molar mass |
| `fertilizer_nitrogen` | `FIELD_NH3_KG_PER_T` | 83.7857 | 83.8966 | `17.031/14.007` molar mass |
| `fertilizer_nitrogen` | `FIELD_NITRATE_KG_PER_T` | 488.9143 | 488.7015 | `62.004/14.007` molar mass |
| `fertilizer_phosphate_potash_npk` | `FIELD_P_RUNOFF_KG_PER_T` | 1.5053 | 3.0108 | PO₄/P₂O₅ factor (Task 2) |
| `fertilizer_organic_bio` | `FIELD_N2O_KG_PER_T` | 0.3143 | 0.3142 | `44.009/28.014` molar mass |
| `fertilizer_organic_bio` | `FIELD_NH3_KG_PER_T` | 5.1 | 5.1067 | `17.031/14.007` molar mass |

Matching `structure.edges` amounts were updated in the same commit-sized change so the diagrams
and parameters cannot disagree.

**DOI check:** `scripts/verify_dois.py` → all **8/8** DOIs resolve with `match`; the regenerated
`docs/doi_check.md` is byte-identical to the committed one (no diff).

### Task 9 — Docs, v2 spec & this report

- `docs/fertilizer_agent_pipeline_spec.md` rewritten as **v2**: pipeline map, 8-route taxonomy,
  derived-conversion table, AN/CAN ammonia breakdown, IPCC factor table with per-factor status,
  NPK solver algorithm and rejection rules, validation contract, playbook/label policy, golden
  values, known limitations. (The v1 text described the pre-audit state, including the `0.6690`
  and `0.213` values that this round corrected, so it was replaced rather than patched.)
- `docs/claims_register.md`: corrected the stale "8 archetypes, **3** playbooks" row to **6**
  (3 domain + 3 fertilizer) and added a new §3 with 10 fertilizer-pipeline claims, their exact
  verification command/output, and their test names.
- `README.md`: the agent capability bullet now names the fertilizer pipeline and points at the
  spec; a new Limitations bullet discloses that the P-runoff fraction, EF4 wet/dry refinements,
  NOx split and inhibitor reductions are screening values.
- `src/ecolens/engine/fertilizer_physics.py`: added a "planned refactor" note naming
  `src/ecolens/domain/fertilizer/` (`constants.py`, `stoichiometry.py`, `npk_solver.py`,
  `field_emissions.py`) and the public names that package must keep re-exporting — without moving
  the module.

---

## 2. Acceptance Checklist

| Task | Requirement | Status | Evidence |
|---|---|---|---|
| 2 | `PO4_PER_P2O5 = 1.3381`; playbook updated | ✅ | `test_phosphate_runoff_uses_po4_to_p2o5_stoichiometry` → `2.007221` |
| 3 | AN total NH₃ `0.4367 ± 0.001`; fails if reverted to `0.213` | ✅ | `test_an_ammonia_demand_includes_upstream_ostwald_feed` (`assert AN_NH3_PER_T > 2 * 0.213`) |
| 3 | CAN scaled identically; AN GWP before/after recorded | ✅ | §1 Task 3 table |
| 4 | `15-15-15` unchanged; `12-32-16` exact ≤1e-6 rel | ✅ | `test_npk_solver_tops_up_phosphate_when_dap_overshoots_nitrogen` |
| 4 | `40-40-40` reports carrier mass | ✅ | `…require 2,065.5 kg/t (> 1,000 kg/t)` |
| 4 | `0-0-0`, negative inputs, 200-grade seeded property test | ✅ | `test_npk_solver_handles_pure_and_degenerate_grades`, `…property_exact_nutrients_for_200_seeded_grades` |
| 5 | Invalid keys raise; every documented alias maps cleanly | ✅ | `test_nutrient_keys_are_validated_strictly_with_explicit_aliases`, `test_every_documented_alias_resolves_and_warns` |
| 6 | Golden table within `0.5%`, digit deltas explained | ✅ | `tests/test_fertilizer_golden.py` (7 passed), §1 Task 6 |
| 7 | Locked values, rel. tol `5e-4`, formula comment per test | ✅ | `tests/test_fertilizer_golden.py` |
| 8 | Playbooks labelled, citations verified, DOIs clean, changed values listed | ✅ | `test_fertilizer_playbooks_label_sources_and_match_engine_values`; `verify_dois.py` 8/8 `match`; §1 Task 8 table |
| 9 | v2 spec, claims register, README, fix report, refactor note | ✅ | this file + the four documents above |
| — | `solver.py` / `matrices.py` untouched | ✅ | `git diff --stat` empty for both |
| — | Full fast pytest + `crosscheck_brightway.py --require-brightway` green | ✅ | see §3 |

---

## 3. Observed Verification Outputs

```text
$ .venv/bin/python -m pytest tests/ -q --ignore=tests/test_ui_browser.py \
      --deselect tests/test_databases.py::test_remote_pack_url_fallback_loads_processes
195 passed, 3 skipped, 1 deselected, 9 warnings in 198.48s

$ .venv/bin/python -m pytest tests/test_fertilizer_pipeline.py tests/test_fertilizer_golden.py -q
41 passed in 0.74s

$ .venv/bin/python scripts/check_versions.py
OK: all 8 tracked version declarations match '2.1.0' (matches git tag 'v2.1.0').

$ .venv/bin/python scripts/crosscheck_brightway.py --require-brightway
Packages: bw2calc=3.1.0, bw_processing=1.6, bw2data=not installed, matrix_utils=0.9, numpy=2.0.2
… all 17 cases PASS (core, allocation, avoided credit, MC moments, 6 templates × 24 LCIA, N=50/200)

$ .venv/bin/python scripts/verify_dois.py
Wrote DOI check report -> docs/doi_check.md (8 DOIs)   → 8/8 `match`, file unchanged
```

**Skipped / deselected, and why:**

- `tests/test_ui_browser.py` — needs a live CDP browser session (not run in this sandbox).
- `tests/test_databases.py::test_remote_pack_url_fallback_loads_processes` — **environmental, not
  caused by this round**: the test binds `127.0.0.1:0` and the sandbox denies it
  (`PermissionError: [Errno 1] Operation not permitted`). It fails identically on an untouched
  checkout.

---

## 4. Review Follow-ups (post-review fixes)

A `/zen-review` pass over this round's diff raised nine findings; all were addressed.

| # | Finding | Fix |
|---|---|---|
| 1 | The corrected physics had **no production consumer**: `compute_field_emissions` was only called from tests, while the fertilizer playbooks hardcoded the same numbers, so the PO₄ and AN-ammonia corrections never reached a user-visible result. | Added `field_emission_parameters()` in `fertilizer_physics.py` and wired it into `resolve_session_parameters` (`src/ecolens/agent/resolver.py`, `_apply_fertilizer_field_physics`). Every field-emission parameter a fertilizer playbook declares is now overwritten with the engine value for the session's route/N basis/climate/inhibitor; the JSON values remain documented defaults. `tests/...::test_fertilizer_playbooks_label_sources_and_match_engine_values` now asserts the **diagram** edges equal the engine result. |
| 2 | The playbook `n2o` edge carried **direct N₂O only** (7.2264 kg/t urea), understating field N₂O by 29% versus the engine total. | Added `FIELD_N2O_INDIRECT_VOL_KG_PER_T` / `FIELD_N2O_INDIRECT_LEACH_KG_PER_T` to the nitrogen and organic playbooks and changed the `n2o` edge formula to `direct + indirect(vol) + indirect(leach)` → 10.2182 kg/t urea, 0.4631 kg/t digestate. |
| 3 | `fertilizer_form=None` (the profile's "ambiguous" value for NPK/UAN/ammonia) hit a bare `must be a string, got NoneType`, and omitting the argument silently assumed urea. | `resolve_fertilizer_form(None)` / `resolve_climate_zone(None)` now raise an actionable error naming the acceptable keys; the `compute_field_emissions` docstring states that omission means surface urea and that AN/ammonium/nitrate forms must be passed explicitly. |
| 4 | The NPK property test re-derived nutrients from the module's own carrier constants, so a wrong fraction still passed. | `_blend_nutrients` now uses specification literals (0.46 / 0.345 / 0.18 / 0.11 / 0.52 / 0.60) and `test_carrier_spec_fractions_match_module_constants` fails if either side drifts. |
| 5 | Negative `n_applied_kg` / `p2o5_applied_kg` / `urea_applied_kg` were silently clamped to 0. | They now raise, with a message pointing at negative-scaling credits. |
| 6 | Spelled-out "urea ammonium nitrate" resolved to route AN/CAN with form `urea`, while "UAN" resolved to `None`. | `_detect_fertilizer_form` returns `None` for route `N3_UAN` **and** for any prompt naming both urea and ammonium nitrate; both spellings are covered by test. |
| 7 | `CLIMATE_ZONE_ALIASES["semi-arid"]` was unreachable (keys are normalized `-`→`_` first). | Removed the dead entry. |
| 8 | The organic playbook's assumed 20 kg N/t digestate existed only in prose, duplicated in the test. | Added a `DIGESTATE_N_KG_PER_T` parameter (`assumption`, `TODO owner`) that drives the recalculated field parameters. |
| 9 | CHANGELOG claimed "20 further fertilizer tests" with a wrong total. | Corrected to 20 further cases, 34 in `test_fertilizer_pipeline.py`, 7 golden. |

### Bug found while verifying the wiring (pre-existing, fixed)

`is_waste_treatment_edge()` classifies any `process -> process` edge whose **target stage is
`"grave"`** as waste treatment. All three fertilizer playbooks marked their field stage `"grave"`,
so on cradle-to-grave runs the field step was treated as a waste-treatment sink: the
granulation/urea plant lost its supply row and solved at scaling 0. Every factory input (natural
gas, ammonia, DAP, potash, electricity, heat) contributed **nothing**.

| Run (1 t product, `gwp100_ar6`) | Before | After |
|---|---:|---:|
| Urea cradle-to-gate | 985.8 | 985.8 |
| Urea cradle-to-grave | 3,522.9 (field only, 6 zero-scaled steps) | **4,508.7** (0 zero-scaled steps) |
| NPK 15-15-15 cradle-to-grave | 0.0 | 851.9 |
| Organic digestate cradle-to-grave | 126.4 (field only) | 169.8 |

Field application is a *use* phase, not end-of-life, so the three playbooks now carry
`"stage": "use"` on the field node and its `default_stages` entry. No shared solver/parser code was
touched (`solver.py`, `matrices.py` and `graph/parser.py` are unchanged).

---

## 5. Open Items

1. **`desktop/dist/` (653M)** — still untouched, pending the owner's keep/delete decision.
2. **`P_RUNOFF_FRAC_DEFAULT = 0.015`** is a labelled placeholder. Any eutrophication number for
   phosphate/NPK is screening-grade until replaced with catchment data.
3. **`NBPT_NH3_REDUCTION` (`0.50`) & `DCD_N2O_REDUCTION` (`0.35`)** are labelled `placeholder`
   (`TODO owner: cite a specific meta-analysis`) per Spec v2 Appendix A.
4. **`FracGASF` organic (0.21)** is labelled `unverified` and applied to an *assumed* 20 kg N/t digestate in
   `fertilizer_organic_bio`; replace with a measured digestate N analysis and citation.
5. **NPK field stage models phosphate runoff only.** `fertilizer_phosphate_potash_npk` emits no
   N2O/NH3/NO3 edges even though a 15-15-15 product carries 150 kg N/t, so its cradle-to-grave GWP
   equals its cradle-to-gate 851.9 kg CO2e/t. Adding those flows needs the NPK grade to drive the
   stage (the engine values are already available through `field_emission_parameters`), and it
   moves the NPK GWP by ~800 kg CO2e/t — deferred as a modelling decision, not a code fix.
6. **`frontend/src/features/comparison/comparisonData.ts` L132** still reads "8 archetypes, 3
   playbooks" (now 6). Fixing it needs an `npm --prefix frontend run build` rebuild of
   `public/app-dist/`, which is out of this round's scope because that tree already carries
   unrelated uncommitted work. Recorded in the claims register and spec §9.
7. **`src/ecolens/domain/fertilizer/` split** — documented, not executed (keeps this diff
   reviewable).
