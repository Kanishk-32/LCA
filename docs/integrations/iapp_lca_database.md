# IAPP Printed-Electronics LCA Database

Upstream: <https://github.com/teu-mei-iapp/LCA-Database>

## What it is

An open community database of LCA inventories for **flexible and printed
electronics**, accompanying:

> L. Teuere, T. Meier, H. Kleemann, et al. *Life-Cycle Assessment of Printed
> Electronic Components – Case Study for Organic Electrochemical Transistors.*
> Adv. Electron. Mater. (2025): e00372.
> <https://doi.org/10.1002/aelm.202500372>

Contents (14 workbooks, 62 worksheets):

| Folder | What it covers |
|---|---|
| `Materials/` | Lithography metals, OSCoR, PEDOT:PSS, parylene, printing inks, solid-state electrolytes |
| `Machines/` | Fabrication and measurement equipment with power draw and run time |
| `Substrates/` | PLEX substrate and polymer solutions |
| `Fabrication Systems/` | Complete OECT electrode / channel / electrolyte patterning routes (A1–A4, B1–B5, C1–C2) |
| `Electricity_per_Country.xlsx` | Country electricity GWP values |
| `Process of Record/` | PoR template and case-study PDF |

Each worksheet is one process:

```
General Information        Sources
<process title>
<description / reference flow>
Inputs
Flow | Amount | Unit | Information
...
Outputs
Flow | Amount | Unit | Information
...
```

Inputs prefixed with `*` refer to other processes in the same database (for
example `*hotplate`, `*AZ MIF 726`).

## Licence / provenance

The repository has **no `LICENSE` file**. The README asks users to cite the
paper, describes the database as open-source, and notes that an ecoinvent
licence and an LCA tool are still required for background data and LCIA
methods. EcoLens therefore does **not** vendor the workbooks or derived
archives; keep a local clone under `data/external/` (gitignored).

## Convert and index

```bash
git clone https://github.com/teu-mei-iapp/LCA-Database.git data/external/LCA-Database
python scripts/import_printed_electronics.py data/external/LCA-Database
make db-status
```

The converter writes `data/databases/iapp_printed_electronics.zip` as openLCA
JSON-LD. EcoLens indexes it like any other JSON-LD database (60 processes in
the current upstream revision). Then:

1. Search processes in **Databases** or via `/api/databases/processes`.
2. Use **Link** or `/api/databases/to-diagram` to pull a process chain into a
   project.
3. Pair the processes with an indexed LCIA method (for example the ecoinvent
   3.13 methods already in `data/databases/`).
4. Replace the published amounts with your own machine times and chemical
   consumptions before reporting.

`make iapp` runs the converter with the default paths.

## Unit support

The workbooks use `mg`, `ug`, `mL`, `h`, `min`, `s`, `Wh`, `kJ`, and `items` (aliased to canonical unit `item`).
These units (and aliases) are supported via `data/starter/units.csv`, so imported processes keep
their original units instead of dropping rows.

## Implementation

- Parser / exporter: `src/ecolens/data_io/printed_electronics.py`
- CLI: `scripts/import_printed_electronics.py`
- Tests: `tests/test_printed_electronics.py`
