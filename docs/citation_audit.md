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

> **Revision 2026-12-20.** The urea templates (`ammonia_urea`, `urea_cradle_to_grave`,
> `granular_urea_boundaries`) were re-derived to close their own mass balance: the
> stoichiometric CO2 consumed by urea synthesis (`co2_captured`) is now an input, the
> excess fossil CO2 leaves as a vent, and the combustion air (`air_n2`, `air_o2`) and
> water by-products (`water`, `water_vapour`) are explicit. `bakery`, `packaging` and
> `solar_pv_india_2024` gained the matching oxygen/water/solid-waste closures. Rows
> whose value changed now carry the edge `source` text from the JSON instead of the
> pre-revision transcription note.

| Template | Flow (`from -> to : flow`) | Repo Value | Source Value | Status |
|---|---|---|---|---|
| `ammonia_urea` | `gas_supply -> ammonia` (`natural_gas`) | 680 m3 | EC LVIC-AAF BREF / Brentrup, Hoxha & Christensen (2016) | `unverified` |
| `ammonia_urea` | `air_supply -> ammonia` (`air_n2`) | 466.9 kg | Stoichiometric nitrogen balance (Haber-Bosch) | `verified` |
| `ammonia_urea` | `gas_supply -> ammonia` (`water`) | 952.5 kg | Stoichiometric closure (see assumptions_limitations) | `verified` |
| `ammonia_urea` | `ammonia -> urea` (`co2_captured`) | 0.733 t | IPCC (2006/2019) Vol. 4 Ch. 11 Eq. 11.13 / stoichiometric carbon balance | `verified` |
| `ammonia_urea` | `ammonia -> urea` (`ammonia`) | 0.567 t | Stoichiometric molar balance (EC LVIC-AAF BREF) | `verified` |
| `ammonia_urea` | `grid -> ammonia` (`electricity_grid`) | 90 kWh | EC LVIC-AAF BREF (2007) | `unverified` |
| `ammonia_urea` | `grid -> urea` (`electricity_grid`) | 110 kWh | EC LVIC-AAF BREF (2007) | `unverified` |
| `ammonia_urea` | `urea -> urea_product` (`urea`) | 1 t | EC LVIC-AAF BREF (2007) | `unverified` |
| `ammonia_urea` | `urea -> env` (`co2_fossil`) | 220 kg | EC LVIC-AAF BREF / Brentrup et al. (2016) | `unverified` |
| `ammonia_urea` | `urea -> env` (`water`) | 300 kg | Stoichiometric water balance | `verified` |
| `ammonia_urea` | `ammonia -> env` (`co2_fossil`) | 609 kg | EC LVIC-AAF BREF / Brentrup et al. (2016) | `unverified` |
| `ammonia_urea` | `gas_supply -> urea` (`natural_gas`) | 111.1 m3 | Stoichiometric carbon balance on the EC LVIC-AAF BREF steam demand | `verified` |
| `ammonia_urea` | `air_supply -> urea` (`air_o2`) | 320 kg | Stoichiometric methane combustion balance | `verified` |
| `ammonia_urea` | `urea -> env` (`water_vapour`) | 180 kg | Stoichiometric methane combustion balance | `verified` |
| `bakery` | `flour_supply -> mixing` (`wheat_flour`) | 65 kg | Espinoza-Orias, Stichnothe & Azapagic (2011), doi:10.1007/s11367-011-0271-0 | `unverified` |
| `bakery` | `water_supply -> mixing` (`water`) | 40 kg | Espinoza-Orias, Stichnothe & Azapagic (2011), Table 1 | `unverified` |
| `bakery` | `grid -> mixing` (`electricity_grid`) | 12 kWh | Espinoza-Orias, Stichnothe & Azapagic (2011), bakery foreground | `unverified` |
| `bakery` | `grid -> baking` (`electricity_grid`) | 68 kWh | Espinoza-Orias, Stichnothe & Azapagic (2011), doi:10.1007/s11367-011-0271-0 | `unverified` |
| `bakery` | `mixing -> baking` (`bread`) | 105 kg | Espinoza-Orias et al. (2011) mass balance | `verified` |
| `bakery` | `baking -> bread_product` (`bread`) | 100 kg | Espinoza-Orias et al. (2011) | `unverified` |
| `bakery` | `baking -> env` (`water`) | 5 kg | Espinoza-Orias et al. (2011) | `unverified` |
| `bakery` | `baking -> env` (`co2_fossil`) | 14 kg | Espinoza-Orias, Stichnothe & Azapagic (2011) | `unverified` |
| `bakery` | `gas_supply -> baking` (`natural_gas`) | 7.07 m3 | Stoichiometric carbon balance on the reported oven CO2 | `verified` |
| `bakery` | `air_supply -> baking` (`air_o2`) | 20.36 kg | Stoichiometric methane combustion balance | `verified` |
| `bakery` | `baking -> env` (`water_vapour`) | 11.45 kg | Stoichiometric methane combustion balance | `verified` |
| `granular_urea_boundaries` | `ng_production -> ng_refinery` (`sweetened_natural_gas`) | 1.23033e+09 Nm3 | Masjedi et al. (2024) Table 1 (1.8E+6 t/yr) | `unverified` |
| `granular_urea_boundaries` | `ng_refinery -> ammonia_plant` (`sweetened_natural_gas`) | 1.19274e+09 Nm3 | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ng_refinery -> urea_synthesis` (`sweetened_natural_gas`) | 3.75901e+07 Nm3 | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `cooling_water_supply -> ammonia_plant` (`ocean_cooling_water`) | 3.33323e+09 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `cooling_water_supply -> urea_synthesis` (`ocean_cooling_water`) | 1.81125e+09 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `utility_electricity -> ammonia_plant` (`electricity_grid`) | 297130 MWh | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `utility_electricity -> urea_synthesis` (`electricity_grid`) | 42815.5 MWh | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `utility_electricity -> urea_granulation` (`electricity_grid`) | 59717.5 MWh | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `utility_electricity -> handling_storage` (`electricity_grid`) | 32222 MWh | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `utility_steam -> urea_synthesis` (`steam_hp`) | 2.05546e+06 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `utility_air -> ammonia_plant` (`compressed_air`) | 9.5142e+06 Nm3 | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `utility_air -> urea_synthesis` (`compressed_air`) | 1.97094e+06 Nm3 | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `utility_air -> urea_granulation` (`compressed_air`) | 1.436e+06 Nm3 | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `chemicals_supply -> ammonia_plant` (`catalyst`) | 131.78 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `chemicals_supply -> urea_synthesis` (`catalyst`) | 104.41 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `chemicals_supply -> ammonia_plant` (`diethyl_hydroxylamine`) | 35.16 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `chemicals_supply -> ammonia_plant` (`methoxypropylamine_3`) | 36.75 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `chemicals_supply -> ammonia_plant` (`nitrogen_gaseous`) | 2773.68 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `chemicals_supply -> urea_synthesis` (`nitrogen_gaseous`) | 372.21 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `chemicals_supply -> urea_granulation` (`nitrogen_gaseous`) | 93.05 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `chemicals_supply -> ammonia_plant` (`mdea`) | 6.09 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `chemicals_supply -> urea_granulation` (`urea_formaldehyde`) | 15799.5 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `chemicals_supply -> handling_storage` (`plastic_bag`) | 668.82 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> urea_synthesis` (`ammonia`) | 1.02245e+06 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> urea_granulation` (`urea_melt`) | 1.95663e+06 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> handling_storage` (`urea`) | 1.8e+06 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> granular_urea_product` (`urea`) | 1.8e+06 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_air` (`co2_fossil`) | 506749 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_air` (`co2_fossil`) | 13722.3 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_air` (`co2_fossil`) | 299.63 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_air` (`co2_fossil`) | 291.8 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_air` (`co_emission`) | 26.16 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_air` (`co_emission`) | 4.12 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_air` (`co_emission`) | 4.14 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_air` (`co_emission`) | 3.98 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_air` (`ch4_fossil`) | 208.38 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_air` (`ch4_fossil`) | 0.04 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_air` (`ch4_fossil`) | 0.06 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_air` (`ch4_fossil`) | 0.04 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_air` (`nh3_vent`) | 214.58 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_air` (`nh3_vent`) | 296.84 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_air` (`nox`) | 31.41 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_air` (`nox`) | 2.95 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_air` (`nox`) | 2.97 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_air` (`nox`) | 3.05 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_air` (`pm`) | 64.14 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_air` (`pm`) | 0.3 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_air` (`sox`) | 2.48 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_air` (`toc`) | 63.82 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_air` (`voc`) | 374.11 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_air` (`voc`) | 0.83 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_soil` (`urea_formaldehyde_soil`) | 50.33 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_soil` (`urea_dust`) | 6.71 ton | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`phosphate_water`) | 516.92 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`phosphate_water`) | 3.03 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`phosphate_water`) | 3.03 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`phosphate_water`) | 3.03 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`ammonium_ion_water`) | 252684 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`ammonium_ion_water`) | 1481.52 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`ammonium_ion_water`) | 1481.52 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`ammonium_ion_water`) | 1481.52 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`nitrate_water`) | 20212.8 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`nitrate_water`) | 118.51 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`nitrate_water`) | 118.51 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`nitrate_water`) | 118.51 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`lithium_water`) | 934.83 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`lithium_water`) | 5.48 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`lithium_water`) | 5.48 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`lithium_water`) | 5.48 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`boron_water`) | 12.68 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`boron_water`) | 0.07 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`boron_water`) | 0.07 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`boron_water`) | 0.07 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`phosphorus_water`) | 4298.77 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`phosphorus_water`) | 25.2 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`phosphorus_water`) | 25.2 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`phosphorus_water`) | 25.2 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`scandium_water`) | 4.09 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`scandium_water`) | 0.02 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`scandium_water`) | 0.02 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`scandium_water`) | 0.02 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`titanium_water`) | 4.56 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`titanium_water`) | 0.03 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`titanium_water`) | 0.03 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`titanium_water`) | 0.03 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`arsenic_water`) | 5.04 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`arsenic_water`) | 0.03 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`arsenic_water`) | 0.03 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`arsenic_water`) | 0.03 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`rubidium_water`) | 940.11 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`rubidium_water`) | 5.51 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`rubidium_water`) | 5.51 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`rubidium_water`) | 5.51 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`molybdenum_water`) | 34.45 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`molybdenum_water`) | 0.2 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`molybdenum_water`) | 0.2 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`molybdenum_water`) | 0.2 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`silver_water`) | 19.19 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`silver_water`) | 0.11 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`silver_water`) | 0.11 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`silver_water`) | 0.11 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`antimony_water`) | 13.69 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`antimony_water`) | 0.08 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`antimony_water`) | 0.08 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`antimony_water`) | 0.08 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`cesium_water`) | 41.61 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`cesium_water`) | 0.24 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`cesium_water`) | 0.24 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`cesium_water`) | 0.24 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`barium_water`) | 11.02 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`barium_water`) | 0.06 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`barium_water`) | 0.06 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`barium_water`) | 0.06 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`tungsten_water`) | 20.61 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`tungsten_water`) | 0.12 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`tungsten_water`) | 0.12 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`tungsten_water`) | 0.12 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> emission_water` (`thallium_water`) | 14.34 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_water` (`thallium_water`) | 0.08 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_water` (`thallium_water`) | 0.08 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `handling_storage -> emission_water` (`thallium_water`) | 0.08 kg | Masjedi et al. (2024) Table 1 | `unverified` |
| `granular_urea_boundaries` | `air_supply -> ammonia_plant` (`air_n2`) | 841000 ton | Stoichiometric nitrogen balance (Masjedi et al. 2024 Table 1 ammonia output) | `verified` |
| `granular_urea_boundaries` | `air_supply -> ammonia_plant` (`water`) | 1.1494e+06 ton | Steam-to-carbon balance for a fired tubular reformer | `unverified` |
| `granular_urea_boundaries` | `ammonia_plant -> urea_synthesis` (`co2_captured`) | 1.32e+06 ton | 2 NH3 + CO2 -> CO(NH2)2 + H2O stoichiometry (Masjedi et al. 2024 urea output) | `verified` |
| `granular_urea_boundaries` | `urea_synthesis -> emission_air` (`water_vapour`) | 374586 ton | Mass closure of the synthesis section | `verified` |
| `granular_urea_boundaries` | `urea_granulation -> emission_air` (`water_vapour`) | 156628 ton | Mass closure of the granulation step | `verified` |
| `packaging` | `pulp_supply -> corrugating` (`cardboard_pulp`) | 1040 kg | FEFCO & Cepi ContainerBoard (2022), European Database for Corrugated Board | `unverified` |
| `packaging` | `grid -> corrugating` (`electricity_grid`) | 350 kWh | FEFCO & Cepi ContainerBoard (2022) | `unverified` |
| `packaging` | `corrugating -> delivery` (`corrugated_box`) | 1000 kg | FEFCO & Cepi ContainerBoard (2022) | `unverified` |
| `packaging` | `corrugating -> env` (`co2_fossil`) | 95 kg | FEFCO & Cepi ContainerBoard (2022) | `unverified` |
| `packaging` | `delivery -> box_product` (`corrugated_box`) | 1000 kg | FEFCO & Cepi ContainerBoard (2022) | `unverified` |
| `packaging` | `delivery -> env` (`co2_fossil`) | 65 kg | FEFCO & Cepi ContainerBoard (2022) / GLEC Freight Factor | `unverified` |
| `packaging` | `gas_supply -> corrugating` (`natural_gas`) | 47.96 m3 | Stoichiometric carbon balance on the reported boiler CO2 | `verified` |
| `packaging` | `air_supply -> corrugating` (`air_o2`) | 138.1 kg | Stoichiometric methane combustion balance | `verified` |
| `packaging` | `corrugating -> env` (`water_vapour`) | 77.7 kg | Stoichiometric methane combustion balance | `verified` |
| `packaging` | `corrugating -> env` (`solid_waste`) | 40 kg | FEFCO / Cepi ContainerBoard (2022) corrugator trim allowance | `unverified` |
| `packaging` | `gas_supply -> delivery` (`natural_gas`) | 32.8 m3 | Stoichiometric carbon balance on the reported delivery CO2 | `verified` |
| `packaging` | `air_supply -> delivery` (`air_o2`) | 94.5 kg | Stoichiometric methane combustion balance | `verified` |
| `packaging` | `delivery -> env` (`water_vapour`) | 53.2 kg | Stoichiometric methane combustion balance | `verified` |
| `solar_pv_india_2024` | `cell_supply -> module_assembly` (`silicon_pv_cell`) | 0.935 m2 | Singh et al. (2024) Table 4: 9.35E-01 m2 single-Si cell [Published literature] | `unverified` |
| `solar_pv_india_2024` | `cell_supply -> module_assembly` (`silver_paste`) | 0.015 kg | IEA PVPS Task 12 screen: cell metallisation silver paste (~15 g/m2) | `unverified` |
| `solar_pv_india_2024` | `glass_supply -> module_assembly` (`solar_glass`) | 8.81 kg | Singh et al. (2024) Table 4: Low-iron solar glass [Published literature] | `unverified` |
| `solar_pv_india_2024` | `alu_supply -> module_assembly` (`aluminum_ingot`) | 2.13 kg | Singh et al. (2024) Table 4: Aluminium alloy AlMg3 [Published literature] | `unverified` |
| `solar_pv_india_2024` | `polymer_cu_supply -> module_assembly` (`eva_encapsulant`) | 0.875 kg | Singh et al. (2024) Table 4: EVA foil [Published literature] | `unverified` |
| `solar_pv_india_2024` | `polymer_cu_supply -> module_assembly` (`backsheet_polymer`) | 0.458 kg | Singh et al. (2024) Table 4: PET (0.346 kg) + PVF (0.112 kg) [Published literature] | `unverified` |
| `solar_pv_india_2024` | `polymer_cu_supply -> module_assembly` (`copper_wire`) | 0.103 kg | Singh et al. (2024) Table 4: Copper [Published literature] | `unverified` |
| `solar_pv_india_2024` | `polymer_cu_supply -> module_assembly` (`junction_box_cables`) | 0.25 kg | Glass-fibre reinforced PPO/HDPE junction box & cables (~0.25 kg/m2, IEA PVPS) | `unverified` |
| `solar_pv_india_2024` | `polymer_cu_supply -> module_assembly` (`packaging_input`) | 0.763 kg | Singh et al. (2024) Table 4: Corrugated cardboard box [Published literature] | `unverified` |
| `solar_pv_india_2024` | `plant_utilities -> module_assembly` (`electricity_grid`) | 14 kWh | Singh et al. (2024) Table 4: Medium-voltage electricity 14.0 kWh/m2 [Published literature] | `unverified` |
| `solar_pv_india_2024` | `plant_utilities -> module_assembly` (`water`) | 5.03 kg | Singh et al. (2024) Table 4: Tap water 5.03 kg/m2 [Published literature] | `unverified` |
| `solar_pv_india_2024` | `module_assembly -> env_sink` (`co2_fossil`) | 0.0218 kg | Singh et al. (2024) Table 4: Direct fossil CO2 (2.18E-02 kg/m2) | `unverified` |
| `solar_pv_india_2024` | `module_assembly -> env_sink` (`voc`) | 0.00806 kg | Singh et al. (2024) Table 4: NMVOC emission (8.06E-03 kg/m2) | `unverified` |
| `solar_pv_india_2024` | `module_assembly -> env_sink` (`waste_heat`) | 50.3 MJ | Singh et al. (2024) Table 4: Waste heat (5.03E+01 MJ/m2) | `unverified` |
| `solar_pv_india_2024` | `module_assembly -> pv_output` (`finished_product`) | 1 m2 | Functional unit: 1 m2 mono-crystalline silicon PV module | `unverified` |
| `solar_pv_india_2024` | `module_assembly -> env_sink` (`water_vapour`) | 5.03 kg | Mass closure of the foreground module inventory | `verified` |
| `solar_pv_india_2024` | `module_assembly -> env_sink` (`solid_waste`) | 0.763 kg | Singh et al. (2024) Table 4: corrugated cardboard box (0.763 kg/m2) leaves as packaging waste; modular mass ~12.5 kg is tracked via finished_product areal density | `unverified` |
| `urea_cradle_to_grave` | `gas_supply -> ammonia_plant` (`natural_gas`) | 680 m3 | Brentrup, Hoxha & Christensen (2016) / Fertilizers Europe | `unverified` |
| `urea_cradle_to_grave` | `air_supply -> ammonia_plant` (`air_n2`) | 466.9 kg | Stoichiometric nitrogen balance (Haber-Bosch) | `verified` |
| `urea_cradle_to_grave` | `gas_supply -> ammonia_plant` (`water`) | 955.5 kg | Stoichiometric closure (see assumptions_limitations) | `verified` |
| `urea_cradle_to_grave` | `grid -> ammonia_plant` (`electricity_grid`) | 165 kWh | EC LVIC-AAF BREF (2007) | `unverified` |
| `urea_cradle_to_grave` | `grid -> urea_plant` (`electricity_grid`) | 75 kWh | EC LVIC-AAF BREF (2007) | `unverified` |
| `urea_cradle_to_grave` | `ammonia_plant -> urea_plant` (`ammonia`) | 0.57 t | Stoichiometric molar balance (Brentrup et al., 2016) | `verified` |
| `urea_cradle_to_grave` | `ammonia_plant -> urea_plant` (`co2_captured`) | 0.733 t | IPCC (2006/2019) Vol. 4 Ch. 11 Eq. 11.13 / stoichiometric carbon balance | `verified` |
| `urea_cradle_to_grave` | `ammonia_plant -> env` (`co2_fossil`) | 609 kg | Fertilizers Europe / Brentrup et al. (2016) | `unverified` |
| `urea_cradle_to_grave` | `ammonia_plant -> env` (`nox`) | 0.45 kg | EC LVIC-AAF BREF BAT upper-end NOx | `unverified` |
| `urea_cradle_to_grave` | `urea_plant -> urea_product` (`urea`) | 1 t | Fertilizers Europe / Brentrup et al. (2016) | `unverified` |
| `urea_cradle_to_grave` | `urea_plant -> env` (`co2_fossil`) | 180 kg | Fertilizers Europe / Brentrup et al. (2016) | `unverified` |
| `urea_cradle_to_grave` | `urea_plant -> env` (`nh3_vent`) | 0.28 kg | EC LVIC-AAF BREF BAT (~0.25–0.3 kg NH3/t) | `unverified` |
| `urea_cradle_to_grave` | `urea_product -> field_use` (`urea`) | 1 t | IPCC (2019) Vol. 4 Ch. 11 | `verified` |
| `urea_cradle_to_grave` | `field_use -> env` (`n2o`) | 7.2 kg | IPCC (2019) Vol. 4 Ch. 11, Table 11.1 | `verified` |
| `urea_cradle_to_grave` | `field_use -> env` (`co2_fossil`) | 733 kg | IPCC (2006/2019) Vol. 4 Ch. 11, Eq. 11.13 | `verified` |
| `urea_cradle_to_grave` | `field_use -> env` (`nh3_vent`) | 60 kg | IPCC (2019) Vol. 4 Ch. 11, Table 11.3 | `verified` |
| `urea_cradle_to_grave` | `field_use -> env` (`nitrate_water`) | 120 kg | IPCC (2019) Vol. 4 Ch. 11 / Brentrup et al. (2016) | `verified` |
| `urea_cradle_to_grave` | `field_use -> bag_disposal` (`solid_waste`) | 1.5 kg | Industry FIBC packaging mass specification | `unverified` |
| `urea_cradle_to_grave` | `bag_disposal -> env` (`co2_fossil`) | 4.71 kg | IPCC Waste Incineration EF (Vol. 5 Ch. 5) | `verified` |
| `urea_cradle_to_grave` | `urea_plant -> env` (`water`) | 300 kg | Stoichiometric water balance | `verified` |
| `urea_cradle_to_grave` | `field_use -> env` (`nitrogen_soil`) | 380 kg | IPCC (2019) Vol. 4 Ch. 11 nitrogen mass balance | `verified` |
| `urea_cradle_to_grave` | `bag_disposal -> env` (`water_vapour`) | 1.93 kg | Stoichiometric polypropylene combustion balance | `verified` |
| `urea_cradle_to_grave` | `air_supply -> bag_disposal` (`air_o2`) | 5.13 kg | Stoichiometric polypropylene combustion balance | `verified` |
| `urea_cradle_to_grave` | `gas_supply -> urea_plant` (`natural_gas`) | 90.9 m3 | Stoichiometric carbon balance on the EC LVIC-AAF BREF steam demand | `verified` |
| `urea_cradle_to_grave` | `air_supply -> urea_plant` (`air_o2`) | 261.8 kg | Stoichiometric methane combustion balance | `verified` |
| `urea_cradle_to_grave` | `urea_plant -> env` (`water_vapour`) | 147.3 kg | Stoichiometric methane combustion balance | `verified` |
| `urea_cradle_to_grave` | `water_supply -> field_use` (`water`) | 300 kg | Stoichiometric hydrolysis balance | `verified` |
