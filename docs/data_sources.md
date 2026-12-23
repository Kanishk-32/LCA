# EcoLens Data Sources & Licensing

EcoLens keeps all runtime factors external in CSV/JSON/database files and records explicit provenance and licensing metadata.

## 1. Open Starter Library (`data/starter/`)

| File | Purpose | License / Attribution |
|---|---|---|
| `flows.csv` | Canonical material, energy, and emission flow definitions, densities, areal densities, balance roles, and GHG scope mappings | Open starter catalogue / public domain course fixtures |
| `processes.csv` | Starter canvas node building blocks | Open starter catalogue |
| `background_lci.csv` | Default upstream emission profiles per flow when explicit emissions are not drawn | Open starter catalogue |
| `scopes.csv` | Boundary stage definitions (`cradle`, `gate`, `use`, `grave`) plus the `loop_closure` rule (`open` vs `closed`; closed keeps end-of-life recovery steps at the cradle and drops pure disposal sinks) | ISO 14040 boundary presets |
| `blueprints/*.json` | Universal structural skeletons (cradle-to-gate, gate-to-gate, circular, service) | Open starter templates |
| `units.csv` | Supported mass, energy, volume, length, transport, time, and count units (metric tonne; `sh tn` is the US short ton) | SI / `pint` standard units |
| `methods/gwp100_ar6.csv` | Climate change GWP100 factors for the 3 GHG flows shipped today (`co2_fossil`, `ch4_fossil`, `n2o`); biogenic CO₂/CH₄ and fluorinated gases are not yet covered | IPCC AR6 Working Group I |
| `methods/ef_3_1.csv` | EU Environmental Footprint v3.1: 10 of the 16 official categories ship today (Climate change, Acidification, Eutrophication ×3, PM, Photochemical ozone, Ecotoxicity, Human toxicity ×2) | EC EF v3.1 characterization tables |
| `methods/recipe_2016.csv` | ReCiPe 2016 v1.03 Midpoint (H) (Climate, Acidification, Eutrophication, Oxidants, Ecotoxicity, Human Toxicity) | RIVM / Huijbregts et al. (2017) ReCiPe 2016 |
| `methods/*.csv` | Acidification, eutrophication, POCP, ODP, PM formation midpoint categories. The `source` column names the method edition only — see [`method_factors_audit.md`](method_factors_audit.md) for the edition/table audit status | Published midpoint CF tables cited per row |
| `grid_factors.csv` | Latest **2025 OWID / Ember** regional electricity carbon intensities (`CC BY 4.0`, `boundary=generation_direct`; direct generation emissions only, covering 13 national/regional grids + global average + `renewable` IPCC AR6 WG3 solar/wind PPA median, `boundary=lifecycle_ppa`) alongside `*_bafu` regional grids solved from `BAFU-2026` (`boundary=lifecycle_mv`, lifecycle medium-voltage supply). The two boundaries are not interchangeable (for example `india` 670.13 vs `india_bafu` 966.93 g CO₂e/kWh). CO2 uses the selected region row (`custom_grid_co2_per_mwh` overrides any row with user-supplied source metadata, and `GET /api/library/grid-live` fetches optional live UK National Grid NESO carbon intensity); optional `ch4_per_mwh`, `n2o_per_mwh`, `nox_per_mwh`, `sox_per_mwh`, and `pm_per_mwh` columns override individual criteria pollutants, and blank cells scale from `global_average` by the regional CO2 intensity ratio and are labelled as scaled in provenance. `nordic` is a simple unweighted mean of the Norway and Sweden rows, not a generation-weighted Nordic mix | OWID / Ember (`CC BY 4.0`), IPCC AR6 WG3, & BAFU:2026 (`Clause 2.1` study use; Clause 2.3 quotation included per row) |
| `pedigree_matrix.csv` | DQI variance table mapping scores 1–5 to lognormal variance contributions | Weidema & Wesnaes (1996) / Frischknecht et al. (2007) Table 4.2 |

## 2. Templates and Blueprints (`data/templates/`, `data/starter/blueprints/`)

- **Status taxonomy (`project.data_status`):**
  - `published`: All numeric flow values are copied verbatim from a publicly accessible cited table and independently verified in [`docs/citation_audit.md`](citation_audit.md).
  - `derived`: Adapted, scaled, combined, or calculated from published literature/IPCC equations, or transcribed from a paywalled table whose cells await full-text owner verification (see [`docs/citation_audit.md`](citation_audit.md)).
  - `synthetic`: Illustrative teaching or placeholder fixture; triggers a validation info notice (`synthetic_demo_data`).
  - `structural`: Boundary skeleton with placeholder quantities; replace every flow before reporting.
- **Blueprints (`data/starter/blueprints/*.json`):** Structural starting skeletons (`data_status: "structural"`). Their amounts are generic placeholders so live validation and mass balances run immediately; replace every flow with measured or database-backed values before reporting.
- **Worked Case-Study Templates (`data/templates/*.json`):** All six worked templates carry `data_status: "derived"` with per-flow literature citations, geographies, and reference years (see [`docs/citation_audit.md`](citation_audit.md) for the exact per-flow audit):
  - `granular_urea_boundaries`: Granular urea manufacturing foreground & background boundaries from Masjedi et al. (2024), *Sci. Total Environ.* 908, `168225`, `doi:10.1016/j.scitotenv.2023.168225` Table 1 (marked `derived` because full-text Table 1 cells sit behind an Elsevier paywall).
  - `solar_pv_india_2024`: 1 m² mono-crystalline silicon PV module in India derived from Singh, Dhar & Powar (2024), *J. Environ. Manage.* 366, `121755` (`doi:10.1016/j.jenvman.2024.121755`, Tables 3, 4 & 9, including 25-year lifetime generation parameters and water unit/area audit checks, plus IEA PVPS Task 12 screen estimates; marked `derived` due to paywalled full-text tables and supplementary estimates).
  - `ammonia_urea`: European SMR ammonia + CO2-stripping urea per 1 t urea adapted from EC LVIC-AAF BREF (2007) and Brentrup, Hoxha & Christensen (2016).
  - `urea_cradle_to_grave`: Full Scope 1/2/3 mineral urea lifecycle combining Brentrup et al. (2016) production with IPCC (2006/2019) Vol. 4 Ch. 11 agricultural soil hydrolysis & N2O/NH3 emissions.
  - `bakery`: 100 kg industrial sliced wheat bread derived from Espinoza-Orias, Stichnothe & Azapagic (2011), *Int. J. LCA* 16(4), `doi:10.1007/s11367-011-0271-0`.
  - `packaging`: 1 t recycled corrugated cardboard boxes adapted from FEFCO & Cepi ContainerBoard (2022), *European Database for Corrugated Board Life Cycle Studies*.
- Templates and blueprints declare `project.data_status` explicitly so the UI and audits never guess provenance from free text alone.

### Reproducibility & Cross-Tool Verification

- Pinned environment dependencies live in `requirements.lock`, and `pyproject.toml` defines `[dev]` and `[verify]` (`bw2calc`, `bw_processing`, `pytest-cov`) extras.
- Run `make reproduce` to compile sources, execute `scripts/benchmark_openlca.py`, run `scripts/crosscheck_brightway.py --require-brightway` (verifying EcoLens against closed-form analytical values, independent NumPy matrix solves, and `bw2calc.LCA`), and run the Python backend test suite with coverage reporting.

## 3. Local LCA Databases (`data/databases/`, gitignored)

Local archives dropped under `data/databases/` are indexed dynamically into SQLite (`data/databases/.index/ecolens_db.sqlite`) and excluded from Git/public redistribution per upstream licensing terms:

- **BAFU-2026 EcoSpold v1 & Benchmarks:** Free for study/calculator execution under `BAFU:2026 Terms of Use` when not redistributed as a competing database (`data/packs/` is also gitignored locally).
- **USLCI (NREL) openLCA JSON-LD `.zip`:** Indexed natively. The public archive exposes unit processes and elementary flows but no LCIA methods; pair it with BAFU or ecoinvent methods for characterization.
- **Agribalyse 3.2 `.zolca`:** Apache Derby binary archive. EcoLens lists and inspects it but cannot index Derby pages directly. Export it from openLCA as JSON-LD `.zip` (or as an EcoSpold/JSON-LD package) to make its processes searchable and linkable.
- **openLCA JSON-LD Methods:** Dynamically parsed (`lcia_methods/`, `lcia_categories/`, `flows/`, `unit_groups/`).
- **Other Apache Derby `.zolca` Archives:** Inspected cleanly and reported with format status; export to openLCA JSON-LD `.zip` for full SQLite indexing.

See [`docs/integrations/openlca.md`](integrations/openlca.md) for notes on the openLCA parameter script and the PRIMUS Expert Tool, including how to export their data for use in EcoLens. See [`docs/integrations/oneclicklca.md`](integrations/oneclicklca.md) for converting One Click LCA link exports into searchable process/flow catalogues. See [`docs/integrations/iapp_lca_database.md`](integrations/iapp_lca_database.md) for indexing the IAPP printed-electronics LCA workbooks.

### Pack configuration

The compact deployment pack is generated locally (never committed) with `make pack` or `python -m ecolens.databases.pack_builder`. Its build seeds are configurable, so no client/project name is baked into the code:

| Environment variable | Purpose | Default |
|---|---|---|
| `ECOLENS_PACK_NAME` | Pack filename under `data/packs/` | `ecolens_pack.sqlite` |
| `ECOLENS_PACK_PATH` | Absolute path to a pack `.sqlite` / `.sqlite.gz` | resolved from `ECOLENS_PACK_NAME` |
| `ECOLENS_PACK_SEEDS` | Comma-separated unit-process name patterns | built-in fertilizer/energy/chemical set |
| `ECOLENS_PACK_GEOS` | Comma-separated target geographies | built-in default set |
| `ECOLENS_PACK_METHODS` | Comma-separated LCIA method names | built-in default method set |

### Runtime defaults

Calculation defaults are resolved from environment variables so deployments can change them without source edits:

| Environment variable | Purpose | Default |
|---|---|---|
| `ECOLENS_DEFAULT_METHOD` | LCIA method for new/imported projects | `gwp100_ar6` |
| `ECOLENS_DEFAULT_SCOPE` | Lifecycle boundary for new/imported projects | `cradle_to_gate` |
| `ECOLENS_DEFAULT_UNIT` | Fallback functional-unit unit during import | `kg` |
| `ECOLENS_GRID_REGION` | Active grid region | first region in `grid_factors.csv` |
| `ECOLENS_GEO_PRIORITY` | Provider geography preference (comma-separated) | `CH,RER,GLO,DE` |
| `ECOLENS_ECOSPOLD_DB_ID` | Canonical id assigned to indexed EcoSpold archives | `bafu_2026` |
| `ECOLENS_DB_LICENSES` | License labels by database id (`id=Label;...`) | built-in map |
| `ECOLENS_MAX_UPLOAD_MB` | Maximum in-app database archive upload size | `95` |
| `ECOLENS_MAX_DOWNLOAD_MB` | Maximum remote database archive download size | `85` |
| `ECOLENS_DOWNLOAD_TIMEOUT_SECONDS` | Remote database download timeout | `25` |
| `ECOLENS_NG_LHV_MJ_PER_M3` | Natural-gas lower heating value per volume | `36.0` |
| `ECOLENS_NG_LHV_MJ_PER_KG` | Natural-gas lower heating value per mass | `50.0` |
| `ECOLENS_WATER_DENSITY_KG_PER_M3` | Water density used for unit conversion | `1000.0` |

The result provenance stamp hashes the contents of `data/starter/**/*.{csv,json}` to produce a `starter-<hash>` data version, so any factor edit changes the reported version automatically.

The full variable list, including hosted-mode, rate-limit, request-cap, logging and agent settings, is in [`configuration.md`](configuration.md); it is checked against the code by `scripts/check_config_docs.py` so a new variable cannot ship undocumented.

### Fertilizer field-emission values

The fertilizer playbooks (`data/agent/playbooks/fertilizer_*.json`) carry documented defaults for every field-emission parameter, and `resolve_session_parameters` overwrites them from `ecolens.engine.fertilizer_physics` at build time, so a diagram can never hold a hand-copied IPCC value that has drifted. The compound NPK playbook declares the full field N pathway (direct + indirect N₂O, NH₃, nitrate); its defaults follow the 15% N of a 15-15-15 grade and are `derived` from IPCC (2019) Vol. 4 Ch. 11, with the runoff fraction still a labelled placeholder.
