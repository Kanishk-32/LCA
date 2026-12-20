# LCIA Method Factor Audit

Audit date: 2026-12-20. Scope: `data/starter/methods/*.csv` (24 `(method, category)` pairs built from 8 CSV files).

`docs/citation_audit.md` audits the six **template** inventories; it does not cover
the characterization factors. This file records what each LCIA method file claims,
what was changed, and what still needs an owner check against the published table.

Status tokens: `anchor-verified` (a unit test pins the value), `unit-consistent`
correct by construction, `needs-source-check` (edition/table not recorded).

## 1. Corrections applied

| File | Flow | Old | New | Reason |
|---|---|---|---|---|
| `acidification_cml.csv` | `sox` | `1.2` | `1.0` | The impact unit is `kg SO2e`, so the reference substance (SO₂) must be `1.0` in CML-IA baseline; every other midpoint file in this repo already uses `1.0` for its reference flow. `1.2` inflated every SO₂ emission by 20 %. |

`data/starter/methods/recipe_2016.csv` climate change (`ch4_fossil` 36, `n2o` 298):
these are not the plain IPCC AR5 values (28 / 265) nor AR6 (29.8 / 273); they
match AR5 values with climate-carbon feedback. The `source` column names
"ReCiPe 2016 v1.03 Midpoint (H)" only. Owner check: confirm the edition table
(RIVM report 2016-0104, v1.03 vs later v1.1) and record it.

## 2. Per-file coverage

| File (method, category) | Flows covered | Edition named | Coverage gap |
|---|---|---|---|
| `gwp100_ar6.csv` (IPCC AR6 GWP100) | `co2_fossil` 1, `ch4_fossil` 29.8, `n2o` 273 | IPCC AR6 WG1 | 3 gases only: no CO₂/CH₄ biogenic, no HFCs, PFCs, SF₆, NF₃, CO, N₂O indirect. Usable for combustion CO₂e, not for electronics/refrigeration. |
| `ef_3_1.csv` Climate change | `co2_fossil` 1, `ch4_fossil` 29.8, `n2o` 273 | EF v3.1 (IPCC AR6 GWP100) | Same 3 gases; EF v3.1 also separates biogenic/fossil climate change, which is not shipped |
| `ef_3_1.csv` Acidification | `sox` 1.31, `nox` 0.74, `nh3_vent` 3.02 (mol H⁺ eq) | EF v3.1 | Accumulated exceedance values; unit is `mol H+ eq`, not `kg SO2e`. Not interchangeable with CML acidification. |
| `ef_3_1.csv` Eutrophication freshwater/marine/terrestrial | P/PO₄, NH₄/NO₃/NOx/NH₃, NH₃/NOx | EF v3.1 | 3 of 16 EF v3.1 categories omitted: ozone depletion, ionising radiation, land use, water use, resource use (fossils), resource use (minerals & metals) |
| `ef_3_1.csv` PM formation | `pm` 2.38497e-4, `nh3_vent` 2.1e-5, `sox` 8e-6, `nox` 1.6e-6 (disease incidence) | EF v3.1 (UNEP-SETAC / Fantke) | Only 4 primary particles precursors; heavy-metal carcinogenic contribution not modelled |
| `ef_3_1.csv` Photochemical ozone | `nox` 1, `voc` 1, `sox` 0.0811, `co_emission` 0.0456, `ch4_fossil` 0.0101 (kg NMVOC eq) | EF v3.1 (LOTOS-EUROS) | — |
| `ef_3_1.csv` Ecotoxicity freshwater | 14 metals + `ch4_fossil`, `nh3_vent`, `co_emission`, `voc` (CTUe) | EF v3.1 (USEtox 2.1) | — |
| `ef_3_1.csv` Human toxicity cancer / non-cancer | Cancer: `arsenic_water` 1.8565e-5 (CTUh). Non-cancer: 13 water/air flows | EF v3.1 (USEtox 2.1) | Cancer row covers 1 flow only |
| `recipe_2016.csv` (10 categories) | Climate change, acidification, eutrophication ×2, photochemical oxidant, ecotoxicity, human toxicity ×2 | ReCiPe 2016 v1.03 Midpoint (H) | 18 official ReCiPe midpoint categories; 10 ship. Edition/table not pinned in the CSV |
| `acidification_cml.csv`, `eutrophication_cml.csv`, `pocp_cml.csv` | CML-IA baseline AP, EP, POCP | CML-IA baseline | CML-IA baseline defines more categories (ODP, freshwater/marine/terrestrial ecotoxicity, human toxicity, GWP, abiotic depletion); only 4 ship. The `source` column has no version or page |
| `odp_recipe.csv`, `pm_formation_recipe.csv` | ODP (N₂O 0.011 kg CFC11e), PM formation (pm, nox, sox, nh3_vent kg PM2.5e) | ReCiPe 2016 Midpoint (H) | 1 and 4 flows |

## 3. Anchor values pinned by tests

`tests/test_data_integrity.py` asserts the unit-consistent reference and well-known
AR6 anchors so a typo in the CSVs fails CI:

- Every method that declares an `impact_unit` starting with `kg <X>e` must give its own reference flow `<x>` the factor `1.0` (CML `sox` = 1.0 in kg SO₂e; ReCiPe acidification `sox` = 1.0; ReCiPe climate `co2_fossil` = 1.0; eutrophication `phosphate_water` = 1.0).
- `gwp100_ar6`: `co2_fossil` 1.0, `ch4_fossil` 29.8, `n2o` 273 (IPCC AR6 WG1).
- `ef31_climate_change` and `recipe2016_climate_change` all carry a `co2_fossil` factor of 1.0.
- Every factor's `factor_unit` is the mass unit of its flow (`kg`) and is compatible with the flow definition's default unit.

## 4. How to add a factor

1. Find the published table (edition, chapter/table/page or DOI).
2. Append the row to the matching `data/starter/methods/*.csv` with the edition in the `source` column and the unit in `factor_unit`.
3. If the flow id does not exist yet, add it to `data/starter/flows.csv` (kind, default unit, GHG category) and to `tests/test_data_integrity.py` if it is an anchor.
4. Run `python -m pytest tests/test_data_integrity.py tests/test_matrices_and_solver.py` and `scripts/crosscheck_brightway.py --require-brightway`.
