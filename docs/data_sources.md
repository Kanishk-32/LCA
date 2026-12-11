# EcoLens Data Sources & Licensing

EcoLens keeps all runtime factors external in CSV/JSON/database files and records explicit provenance and licensing metadata.

## 1. Open Starter Library (`data/starter/`)

| File | Purpose | License / Attribution |
|---|---|---|
| `flows.csv` | Canonical material, energy, and emission flow definitions, densities, and GHG scope mappings | Open starter catalogue / public domain course fixtures |
| `processes.csv` | Starter canvas node building blocks | Open starter catalogue |
| `background_lci.csv` | Default upstream emission profiles per flow when explicit emissions are not drawn | Open starter catalogue |
| `scopes.csv` | Boundary stage definitions (`cradle`, `gate`, `use`, `grave`) | ISO 14040 boundary presets |
| `blueprints/*.json` | Universal structural skeletons (cradle-to-gate, gate-to-gate, circular, service) | Open starter templates |
| `units.csv` | Supported mass, energy, volume, length, transport, time, and count units | SI / `pint` standard units |
| `methods/gwp100_ar6.csv` | Climate change GWP100 factors | IPCC AR6 Working Group I |
| `methods/ef_3_1.csv` | EU Environmental Footprint v3.1 (Climate, Acidification, Eutrophication, PM, POCP, Ecotoxicity, Human Toxicity) | EC EF v3.1 characterization tables |
| `methods/recipe_2016.csv` | ReCiPe 2016 v1.03 Midpoint (H) (Climate, Acidification, Eutrophication, Oxidants, Ecotoxicity, Human Toxicity) | RIVM / Huijbregts et al. (2017) ReCiPe 2016 |
| `methods/*.csv` | Acidification, eutrophication, POCP, ODP, PM formation midpoint categories | Published midpoint CF tables cited per row |
| `grid_factors.csv` | Generic starter regional grids plus `*_bafu` regional grids solved from `BAFU-2026`. CO2 always uses the regional column; optional `ch4_per_mwh`, `n2o_per_mwh`, `nox_per_mwh`, `sox_per_mwh`, and `pm_per_mwh` columns override individual pollutants. Blank pollutant cells are scaled from the `global_fossil` row by the region's CO2 intensity ratio and labelled as scaled in the result provenance. | Open starter rows + BAFU:2026 Terms of Use (`Clause 2.1` study use; Clause 2.3 quotation included per row) |
| `pedigree_matrix.csv` | DQI variance table mapping scores 1–5 to lognormal variance contributions | Weidema & Wesnaes (1996) / Frischknecht et al. (2007) Table 4.2 |

## 2. Templates and Blueprints (`data/templates/`, `data/starter/blueprints/`)

- **Blueprints** are structural starting skeletons. Their amounts are deliberate default placeholders so validation and mass balance can run; they are marked `data_quality: "generic"` and labelled "replace with measured data". Their `project.data_status` is explicitly `structural`.
- **Demo templates** (`ammonia_urea`, `bakery`, `packaging`, `urea_cradle_to_grave`) are illustrative examples built from generic/starter values. They are not site-specific inventories and must be replaced before external reporting. Their `project.data_status` is explicitly `synthetic`.
- **`granular_urea_boundaries`** is the exception: it is derived from a published source and is regression-tested against the published totals. Its `project.data_status` is explicitly `published`.
- Templates and blueprints declare `project.data_status` so the UI never has to guess provenance from free-text names or descriptions.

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
