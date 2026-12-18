# Literature Citation & Numeric Flow Audit

Audit date: 2026-12-18 · Repository: `Kanishk-32/LCA` (EcoLens).
Status tokens: `verified`, `mismatch`, `unverified`, `source not found`.

---

## Needs Owner Action

1. **Paywalled full-text tables (`unverified` verbatim cells):** Four templates cite peer-reviewed articles or industry databases whose complete numeric LCI tables sit behind publisher/membership walls (`Masjedi et al., 2024` Table 1; `Singh, Dhar & Powar, 2024` Tables 3, 4 & 9; `Espinoza-Orias et al., 2011` full text; `FEFCO & Cepi, 2022` full report PDF). All bibliography entries exist and match published metadata, **except** the unambiguous author typo fixed below (`Dhal` -> `Dhar`). Verify every copied numeric cell against your local PDF before re-classifying any template as verbatim `published`; under Task 2, all six templates are labelled `derived`.
2. **Supplementary proxy flows inside `solar_pv_india_2024`:** `silver_paste` (`0.015 kg`) and `junction_box_cables` (`0.25 kg`) are approximate IEA PVPS Task 12 estimates rather than verified Table 4 rows; keep `solar_pv_india_2024` labelled `derived`.
3. **Adapted literature models (`ammonia_urea`, `urea_cradle_to_grave`, `bakery`, `packaging`):** These combine verified stoichiometric/IPCC analytical equations and public benchmark ranges (`350 kWh/t = 1.26 GJ/t` in FEFCO `1.24-1.33 GJ/t`, `733 kg CO2/t` IPCC Eq. 11.13, `7.2 kg N2O/t` IPCC Table 11.1 EF1) with adapted foreground flows (`unverified` verbatim single-table values). Keep them labelled `derived`.

---

## Metadata Fixes Recorded (Unambiguous Only)

| File | Field | Old Value | New Value | Verification Basis |
|---|---|---|---|---|
| `data/templates/solar_pv_india_2024.json` | `project.description` | `Singh, Dhal & Powar (2024), Journal of Environmental Management 366, 121755` | `Singh, Dhar & Powar (2024), Journal of Environmental Management 366, 121755 (doi:10.1016/j.jenvman.2024.121755)` | PubMed / Elsevier Vol. 366 Art. 121755: Shweta Singh, Atul Dhar, Satvasheel Powar (2024) |
| `data/agent/playbooks/crystalline_silicon_pv.json` | `CELL_AREA_M2.source`, `sanity_bands[0].basis` | `Singh, Dhal & Powar (2024)` | `Singh, Dhar & Powar (2024)` + DOI on `CELL_AREA_M2` | Same (`doi:10.1016/j.jenvman.2024.121755`) |
| `docs/data_sources.md` | Section 2 `solar_pv_india_2024` | `Singh, Dhal & Powar (2024)` | `Singh, Dhar & Powar (2024)` + DOI & IEA PVPS note | Same (`doi:10.1016/j.jenvman.2024.121755`) |

---

## Bibliography & DOI Confirmation

| Template | Cited Reference | Publication Confirmed? | Notes |
|---|---|---|---|
| `granular_urea_boundaries` | Masjedi, Kazemi, Moeinnadini, Khaki & Olsen (2024), *Sci. Total Environ.* 908, `168225`, `doi:10.1016/j.scitotenv.2023.168225` | Yes (PubMed/Elsevier + Ureaknowhow summary) | Functional unit `1.8E+6 t/yr` Iran urea confirmed; Table 1 full numeric table behind paywall (`1022449.56 t` ammonia input confirmed in secondary excerpt). |
| `solar_pv_india_2024` | Singh, Dhar & Powar (2024), *J. Environ. Manage.* 366, `121755`, `doi:10.1016/j.jenvman.2024.121755` | Yes (PubMed/Elsevier; author `Dhal` fixed to `Dhar`) | Full text behind Elsevier paywall (`cannot access` Tables 3, 4, 9 directly); material masses align with public IEA PVPS Task 12 mono-Si LCI summaries; `silver_paste` & `junction_box_cables` are explicit IEA PVPS estimates. |
| `bakery` | Espinoza-Orias, Stichnothe & Azapagic (2011), *Int. J. LCA* 16(4), 351-365, `doi:10.1007/s11367-011-0271-0` | Yes (Springer / ResearchGate) | Study uses `800 g` loaf FU (`~0.60 kWh` baking/loaf -> `75 kWh/100 kg`); template scales to `100 kg` closed-balance bread (`cannot access` Springer full text). |
| `ammonia_urea`, `urea_cradle_to_grave` | EC LVIC-AAF BREF (2007); Brentrup, Hoxha & Christensen (2016); IPCC (2006/2019) Vol. 4 Ch. 11 | Yes (EC IPPC BREF; ResearchGate/IFS; IPCC Guidelines) | Stoichiometry (`0.567 t NH3/t`), IPCC Eq. 11.13 (`733.3 kg CO2/t`), and IPCC Table 11.1 EF1 (`7.23 kg N2O/t`) confirmed analytically; plant fuel/vent splits adapted from published ranges. |
| `packaging` | FEFCO & Cepi ContainerBoard (2022), *European Database for Corrugated Board Life Cycle Studies* | Yes (FEFCO / FibreBox / Paper.org.uk) | Purchased electricity `350 kWh/t` (`1.26 GJ/t`) matches public FEFCO 2022 range (`1.24-1.33 GJ/t`); board input, boiler CO2, and delivery adapted (`cannot access` full FEFCO PDF tables). |

---

## Numeric Flow Audit (All Templates)

| Template | Flow (`from -> to : flow`) | Repo Value | Source Value | Status |
|---|---|---|---|---|
| `ammonia_urea` | `gas_supply -> ammonia` (`natural_gas`) | 680.0 m3 | Adapted from EC LVIC-AAF BREF / Brentrup et al. (2016) European SMR averages (exact aggregated table not published verbatim) | `unverified` |
| `ammonia_urea` | `grid -> ammonia` (`electricity_grid`) | 90.0 kWh | Adapted from EC LVIC-AAF BREF / Brentrup et al. (2016) European SMR averages (exact aggregated table not published verbatim) | `unverified` |
| `ammonia_urea` | `grid -> urea` (`electricity_grid`) | 110.0 kWh | Adapted from EC LVIC-AAF BREF / Brentrup et al. (2016) European SMR averages (exact aggregated table not published verbatim) | `unverified` |
| `ammonia_urea` | `ammonia -> urea` (`ammonia`) | 0.57 t | 0.567 t NH3/t urea stoichiometric molar mass (rounded 2 s.f. to 0.57 t) | `verified` |
| `ammonia_urea` | `ammonia -> env` (`co2_fossil`) | 980.0 kg | Adapted from EC LVIC-AAF BREF / Brentrup et al. (2016) European SMR averages (exact aggregated table not published verbatim) | `unverified` |
| `ammonia_urea` | `urea -> urea_product` (`urea`) | 1.0 t | 1.0 t granular urea functional unit | `verified` |
| `ammonia_urea` | `urea -> env` (`co2_fossil`) | 220.0 kg | Adapted from EC LVIC-AAF BREF / Brentrup et al. (2016) European SMR averages (exact aggregated table not published verbatim) | `unverified` |
| `bakery` | `flour_supply -> mixing` (`wheat_flour`) | 65.0 kg | Adapted 100 kg recipe/mass-closure value (Springer full text not accessible) | `unverified` |
| `bakery` | `water_supply -> mixing` (`water`) | 40.0 kg | Adapted 100 kg recipe/mass-closure value (Springer full text not accessible) | `unverified` |
| `bakery` | `grid -> mixing` (`electricity_grid`) | 12.0 kWh | Public summary reports ~0.60 kWh baking + ~0.059 kWh milling per 800 g loaf (~82 kWh/100 kg total; repo 12+68=80 kWh adapted) | `unverified` |
| `bakery` | `grid -> baking` (`electricity_grid`) | 68.0 kWh | Public summary reports ~0.60 kWh baking + ~0.059 kWh milling per 800 g loaf (~82 kWh/100 kg total; repo 12+68=80 kWh adapted) | `unverified` |
| `bakery` | `mixing -> baking` (`bread`) | 105.0 kg | Adapted 100 kg recipe/mass-closure value (Springer full text not accessible) | `unverified` |
| `bakery` | `baking -> bread_product` (`bread`) | 100.0 kg | 100.0 kg scaled FU (125 x 800 g loaves, Espinoza-Orias et al. 2011) | `verified` |
| `bakery` | `baking -> env` (`water`) | 5.0 kg | Adapted 100 kg recipe/mass-closure value (Springer full text not accessible) | `unverified` |
| `bakery` | `baking -> env` (`co2_fossil`) | 14.0 kg | Adapted 100 kg recipe/mass-closure value (Springer full text not accessible) | `unverified` |
| `granular_urea_boundaries` | `ng_production -> ng_refinery` (`sweetened_natural_gas`) | 1230326577.11 Nm3 | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ng_refinery -> ammonia_plant` (`sweetened_natural_gas`) | 1192736443.84 Nm3 | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ng_refinery -> urea_synthesis` (`sweetened_natural_gas`) | 37590133.27 Nm3 | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `cooling_water_supply -> ammonia_plant` (`ocean_cooling_water`) | 3333226957.69 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `cooling_water_supply -> urea_synthesis` (`ocean_cooling_water`) | 1811251647.43 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `utility_electricity -> ammonia_plant` (`electricity_grid`) | 297130.26 MWh | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `utility_electricity -> urea_synthesis` (`electricity_grid`) | 42815.53 MWh | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `utility_electricity -> urea_granulation` (`electricity_grid`) | 59717.52 MWh | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `utility_electricity -> handling_storage` (`electricity_grid`) | 32222.01 MWh | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `utility_steam -> urea_synthesis` (`steam_hp`) | 2055461.97 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `utility_air -> ammonia_plant` (`compressed_air`) | 9514196.43 Nm3 | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `utility_air -> urea_synthesis` (`compressed_air`) | 1970935.36 Nm3 | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `utility_air -> urea_granulation` (`compressed_air`) | 1436003.49 Nm3 | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `chemicals_supply -> ammonia_plant` (`catalyst`) | 131.78 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `chemicals_supply -> urea_synthesis` (`catalyst`) | 104.41 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `chemicals_supply -> ammonia_plant` (`diethyl_hydroxylamine`) | 35.16 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `chemicals_supply -> ammonia_plant` (`methoxypropylamine_3`) | 36.75 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `chemicals_supply -> ammonia_plant` (`nitrogen_gaseous`) | 2773.68 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `chemicals_supply -> urea_synthesis` (`nitrogen_gaseous`) | 372.21 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `chemicals_supply -> urea_granulation` (`nitrogen_gaseous`) | 93.05 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `chemicals_supply -> ammonia_plant` (`mdea`) | 6.09 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `chemicals_supply -> urea_granulation` (`urea_formaldehyde`) | 15799.47 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `chemicals_supply -> handling_storage` (`plastic_bag`) | 668.82 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> urea_synthesis` (`ammonia`) | 1022449.56 ton | 1,022,449.56 ton (confirmed in Table 1 summary excerpt) | `verified` |
| `granular_urea_boundaries` | `urea_synthesis -> urea_granulation` (`urea_melt`) | 1956627.69 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> handling_storage` (`urea`) | 1800000.0 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> granular_urea_product` (`urea`) | 1800000.0 ton | 1.8E+6 ton/year FU (Masjedi et al. 2024 abstract/summary) | `verified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_air` (`co2_fossil`) | 506748.72 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_air` (`co2_fossil`) | 13722.32 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_air` (`co2_fossil`) | 299.63 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_air` (`co2_fossil`) | 291.8 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_air` (`co_emission`) | 26.16 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_air` (`co_emission`) | 4.12 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_air` (`co_emission`) | 4.14 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_air` (`co_emission`) | 3.98 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_air` (`ch4_fossil`) | 208.38 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_air` (`ch4_fossil`) | 0.04 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_air` (`ch4_fossil`) | 0.06 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_air` (`ch4_fossil`) | 0.04 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_air` (`nh3_vent`) | 214.58 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_air` (`nh3_vent`) | 296.84 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_air` (`nox`) | 31.41 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_air` (`nox`) | 2.95 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_air` (`nox`) | 2.97 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_air` (`nox`) | 3.05 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_air` (`pm`) | 64.14 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_air` (`pm`) | 0.3 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_air` (`sox`) | 2.48 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_air` (`toc`) | 63.82 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_air` (`voc`) | 374.11 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_air` (`voc`) | 0.83 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_soil` (`urea_formaldehyde_soil`) | 50.33 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_soil` (`urea_dust`) | 6.71 ton | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`phosphate_water`) | 516.92 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`phosphate_water`) | 3.03 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`phosphate_water`) | 3.03 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`phosphate_water`) | 3.03 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`ammonium_ion_water`) | 252683.87 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`ammonium_ion_water`) | 1481.52 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`ammonium_ion_water`) | 1481.52 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`ammonium_ion_water`) | 1481.52 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`nitrate_water`) | 20212.82 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`nitrate_water`) | 118.51 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`nitrate_water`) | 118.51 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`nitrate_water`) | 118.51 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`lithium_water`) | 934.83 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`lithium_water`) | 5.48 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`lithium_water`) | 5.48 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`lithium_water`) | 5.48 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`boron_water`) | 12.68 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`boron_water`) | 0.07 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`boron_water`) | 0.07 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`boron_water`) | 0.07 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`phosphorus_water`) | 4298.77 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`phosphorus_water`) | 25.2 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`phosphorus_water`) | 25.2 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`phosphorus_water`) | 25.2 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`scandium_water`) | 4.09 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`scandium_water`) | 0.02 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`scandium_water`) | 0.02 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`scandium_water`) | 0.02 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`titanium_water`) | 4.56 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`titanium_water`) | 0.03 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`titanium_water`) | 0.03 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`titanium_water`) | 0.03 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`arsenic_water`) | 5.04 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`arsenic_water`) | 0.03 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`arsenic_water`) | 0.03 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`arsenic_water`) | 0.03 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`rubidium_water`) | 940.11 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`rubidium_water`) | 5.51 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`rubidium_water`) | 5.51 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`rubidium_water`) | 5.51 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`molybdenum_water`) | 34.45 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`molybdenum_water`) | 0.2 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`molybdenum_water`) | 0.2 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`molybdenum_water`) | 0.2 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`silver_water`) | 19.19 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`silver_water`) | 0.11 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`silver_water`) | 0.11 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`silver_water`) | 0.11 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`antimony_water`) | 13.69 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`antimony_water`) | 0.08 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`antimony_water`) | 0.08 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`antimony_water`) | 0.08 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`cesium_water`) | 41.61 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`cesium_water`) | 0.24 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`cesium_water`) | 0.24 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`cesium_water`) | 0.24 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`barium_water`) | 11.02 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`barium_water`) | 0.06 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`barium_water`) | 0.06 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`barium_water`) | 0.06 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`tungsten_water`) | 20.61 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`tungsten_water`) | 0.12 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`tungsten_water`) | 0.12 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`tungsten_water`) | 0.12 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`thallium_water`) | 14.34 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`thallium_water`) | 0.08 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`thallium_water`) | 0.08 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`thallium_water`) | 0.08 kg | Cannot access Table 1 full-text cell (Elsevier paywall) | `unverified` |
| `packaging` | `pulp_supply -> corrugating` (`cardboard_pulp`) | 1040.0 kg | Adapted from FEFCO 2022 European survey ranges (full disaggregated PDF table not accessible) | `unverified` |
| `packaging` | `grid -> corrugating` (`electricity_grid`) | 350.0 kWh | 1.24-1.33 GJ/t (344-369 kWh/t; repo 350 kWh/t = 1.26 GJ/t within FEFCO 2022 published range) | `verified` |
| `packaging` | `corrugating -> delivery` (`corrugated_box`) | 1000.0 kg | Adapted from FEFCO 2022 European survey ranges (full disaggregated PDF table not accessible) | `unverified` |
| `packaging` | `corrugating -> env` (`co2_fossil`) | 95.0 kg | Adapted from FEFCO 2022 European survey ranges (full disaggregated PDF table not accessible) | `unverified` |
| `packaging` | `delivery -> box_product` (`corrugated_box`) | 1000.0 kg | 1,000 kg (1 t) corrugated board functional unit (FEFCO 2022) | `verified` |
| `packaging` | `delivery -> env` (`co2_fossil`) | 65.0 kg | Adapted from FEFCO 2022 European survey ranges (full disaggregated PDF table not accessible) | `unverified` |
| `solar_pv_india_2024` | `cell_supply -> module_assembly` (`silicon_pv_cell`) | 0.935 m2 | Cannot access Table 4 cell directly (Elsevier paywall; matches IEA PVPS Task 12 screen scales) | `unverified` |
| `solar_pv_india_2024` | `cell_supply -> module_assembly` (`silver_paste`) | 0.015 kg | Approximate IEA PVPS Task 12 screen estimate (IEA PVPS Task 12 screen: cell metallisation silver paste (~15 g/m2)) | `unverified` |
| `solar_pv_india_2024` | `glass_supply -> module_assembly` (`solar_glass`) | 8.81 kg | Cannot access Table 4 cell directly (Elsevier paywall; matches IEA PVPS Task 12 screen scales) | `unverified` |
| `solar_pv_india_2024` | `alu_supply -> module_assembly` (`aluminum_ingot`) | 2.13 kg | Cannot access Table 4 cell directly (Elsevier paywall; matches IEA PVPS Task 12 screen scales) | `unverified` |
| `solar_pv_india_2024` | `polymer_cu_supply -> module_assembly` (`eva_encapsulant`) | 0.875 kg | Cannot access Table 4 cell directly (Elsevier paywall; matches IEA PVPS Task 12 screen scales) | `unverified` |
| `solar_pv_india_2024` | `polymer_cu_supply -> module_assembly` (`backsheet_polymer`) | 0.458 kg | Cannot access Table 4 cell directly (Elsevier paywall; matches IEA PVPS Task 12 screen scales) | `unverified` |
| `solar_pv_india_2024` | `polymer_cu_supply -> module_assembly` (`copper_wire`) | 0.103 kg | Cannot access Table 4 cell directly (Elsevier paywall; matches IEA PVPS Task 12 screen scales) | `unverified` |
| `solar_pv_india_2024` | `polymer_cu_supply -> module_assembly` (`junction_box_cables`) | 0.25 kg | Approximate IEA PVPS Task 12 screen estimate (Glass-fibre reinforced PPO/HDPE junction box & cables (~0.25 kg/m2, IEA PVPS)) | `unverified` |
| `solar_pv_india_2024` | `polymer_cu_supply -> module_assembly` (`packaging_input`) | 0.763 kg | Cannot access Table 4 cell directly (Elsevier paywall; matches IEA PVPS Task 12 screen scales) | `unverified` |
| `solar_pv_india_2024` | `plant_utilities -> module_assembly` (`electricity_grid`) | 14.0 kWh | Cannot access Table 4 cell directly (Elsevier paywall; matches IEA PVPS Task 12 screen scales) | `unverified` |
| `solar_pv_india_2024` | `plant_utilities -> module_assembly` (`water`) | 5.03 kg | Cannot access Table 4 cell directly (Elsevier paywall; matches IEA PVPS Task 12 screen scales) | `unverified` |
| `solar_pv_india_2024` | `module_assembly -> env_sink` (`co2_fossil`) | 0.0218 kg | Cannot access Table 4 cell directly (Elsevier paywall; matches IEA PVPS Task 12 screen scales) | `unverified` |
| `solar_pv_india_2024` | `module_assembly -> env_sink` (`voc`) | 0.00806 kg | Cannot access Table 4 cell directly (Elsevier paywall; matches IEA PVPS Task 12 screen scales) | `unverified` |
| `solar_pv_india_2024` | `module_assembly -> env_sink` (`waste_heat`) | 50.3 MJ | Cannot access Table 4 cell directly (Elsevier paywall; matches IEA PVPS Task 12 screen scales) | `unverified` |
| `solar_pv_india_2024` | `module_assembly -> pv_output` (`finished_product`) | 1.0 m2 | 1.0 m2 module functional unit (IEA PVPS / Singh et al. 2024) | `verified` |
| `urea_cradle_to_grave` | `gas_supply -> ammonia_plant` (`natural_gas`) | 680.0 m3 | Adapted from EC LVIC-AAF BREF / Brentrup et al. (2016) / IPCC Ch. 11 Tier 1 parameters (exact disaggregation adapted) | `unverified` |
| `urea_cradle_to_grave` | `grid -> ammonia_plant` (`electricity_grid`) | 165.0 kWh | Adapted from EC LVIC-AAF BREF / Brentrup et al. (2016) / IPCC Ch. 11 Tier 1 parameters (exact disaggregation adapted) | `unverified` |
| `urea_cradle_to_grave` | `grid -> urea_plant` (`electricity_grid`) | 75.0 kWh | Adapted from EC LVIC-AAF BREF / Brentrup et al. (2016) / IPCC Ch. 11 Tier 1 parameters (exact disaggregation adapted) | `unverified` |
| `urea_cradle_to_grave` | `ammonia_plant -> urea_plant` (`ammonia`) | 0.57 t | 0.567 t NH3/t urea stoichiometric molar mass (rounded 2 s.f. to 0.57 t) | `verified` |
| `urea_cradle_to_grave` | `ammonia_plant -> env` (`co2_fossil`) | 720.0 kg | Adapted from EC LVIC-AAF BREF / Brentrup et al. (2016) / IPCC Ch. 11 Tier 1 parameters (exact disaggregation adapted) | `unverified` |
| `urea_cradle_to_grave` | `ammonia_plant -> env` (`nox`) | 0.45 kg | Adapted from EC LVIC-AAF BREF / Brentrup et al. (2016) / IPCC Ch. 11 Tier 1 parameters (exact disaggregation adapted) | `unverified` |
| `urea_cradle_to_grave` | `urea_plant -> urea_product` (`urea`) | 1.0 t | 1.0 t granular urea functional unit | `verified` |
| `urea_cradle_to_grave` | `urea_plant -> env` (`co2_fossil`) | 180.0 kg | Adapted from EC LVIC-AAF BREF / Brentrup et al. (2016) / IPCC Ch. 11 Tier 1 parameters (exact disaggregation adapted) | `unverified` |
| `urea_cradle_to_grave` | `urea_plant -> env` (`nh3_vent`) | 0.28 kg | Adapted from EC LVIC-AAF BREF / Brentrup et al. (2016) / IPCC Ch. 11 Tier 1 parameters (exact disaggregation adapted) | `unverified` |
| `urea_cradle_to_grave` | `urea_product -> field_use` (`urea`) | 1.0 t | 1.0 t urea (460 kg N) applied to soil | `verified` |
| `urea_cradle_to_grave` | `field_use -> env` (`co2_fossil`) | 733.0 kg | 733.3 kg CO2/t urea (IPCC 2006/2019 Vol. 4 Ch. 11 Eq. 11.13: 0.20 t C/t * 44/12; repo rounded to 733.0 kg) | `verified` |
| `urea_cradle_to_grave` | `field_use -> env` (`n2o`) | 7.2 kg | 7.23 kg N2O/t urea (IPCC 2019 Vol. 4 Ch. 11 Table 11.1 EF1=1% * 460 kg N * 44/28; repo rounded to 7.2 kg) | `verified` |
| `urea_cradle_to_grave` | `field_use -> env` (`nh3_vent`) | 60.0 kg | Adapted from EC LVIC-AAF BREF / Brentrup et al. (2016) / IPCC Ch. 11 Tier 1 parameters (exact disaggregation adapted) | `unverified` |
| `urea_cradle_to_grave` | `field_use -> env` (`nitrate_water`) | 120.0 kg | Adapted from EC LVIC-AAF BREF / Brentrup et al. (2016) / IPCC Ch. 11 Tier 1 parameters (exact disaggregation adapted) | `unverified` |
| `urea_cradle_to_grave` | `field_use -> bag_disposal` (`solid_waste`) | 1.5 kg | Adapted from EC LVIC-AAF BREF / Brentrup et al. (2016) / IPCC Ch. 11 Tier 1 parameters (exact disaggregation adapted) | `unverified` |
| `urea_cradle_to_grave` | `bag_disposal -> env` (`co2_fossil`) | 3.5 kg | Adapted from EC LVIC-AAF BREF / Brentrup et al. (2016) / IPCC Ch. 11 Tier 1 parameters (exact disaggregation adapted) | `unverified` |
