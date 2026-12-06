# EcoLens Data Sources & Licensing

EcoLens keeps all runtime factors external in CSV/JSON/database files and records explicit provenance and licensing metadata.

## 1. Open Starter Library (`data/starter/`)

| File | Purpose | License / Attribution |
|---|---|---|
| `flows.csv` | Canonical material, energy, and emission flow definitions, densities, and GHG scope mappings | Open starter catalogue / public domain course fixtures |
| `processes.csv` | Starter canvas node building blocks | Open starter catalogue |
| `units.csv` | Supported mass, energy, volume, length, transport, and count units | SI / `pint` standard units |
| `methods/gwp100_ar6.csv` | Climate change GWP100 factors | IPCC AR6 Working Group I |
| `methods/*.csv` | Acidification, eutrophication, POCP, ODP, PM formation midpoint categories | Published midpoint CF tables cited per row |
| `grid_factors.csv` | Generic starter regional grids plus `*_bafu` regional grids solved from `BAFU-2026` | Open starter rows + BAFU:2026 Terms of Use (`Clause 2.1` study use; Clause 2.3 quotation included per row) |
| `pedigree_matrix.csv` | DQI variance table mapping scores 1–5 to lognormal variance contributions | Weidema & Wesnaes (1996) / Frischknecht et al. (2007) Table 4.2 |

## 2. Local LCA Databases (`data/databases/`, gitignored)

Local archives dropped under `data/databases/` are indexed dynamically into SQLite (`data/databases/.index/ecolens_db.sqlite`) and excluded from Git/public redistribution per upstream licensing terms:

- **BAFU-2026 EcoSpold v1 & Benchmarks:** Free for study/calculator execution under `BAFU:2026 Terms of Use` when not redistributed as a competing database (`data/packs/` is also gitignored locally).
- **openLCA JSON-LD Methods:** Dynamically parsed (`lcia_methods/`, `lcia_categories/`, `flows/`, `unit_groups/`).
- **Apache Derby `.zolca` Archives:** Inspected cleanly and reported with format status; export to openLCA JSON-LD `.zip` for full SQLite indexing.
