# openLCA / PRIMUS Interoperability Notes

These notes cover external tools that are useful as references but are **not**
part of the EcoLens runtime.

## 1. openLCA parameter-reading script

Source: `openLCA_Parameter_Reading_Script (1).py` (GreenDelta GmbH, 2024).

This is a **Jython script that runs inside openLCA**, not a normal CPython
script. It uses openLCA's Java API (`db`, `ProductSystem`, `SystemCalculator`,
`ParameterRedef`, `CalculationSetup`), so it cannot be imported into EcoLens or
executed with `.venv/bin/python`.

### What it does

1. Reads an Excel workbook whose first sheet has these columns:

   | Column | Meaning |
   |---|---|
   | `PARAMETER_NAME` | Parameter name |
   | `PARAMETER_UUID` | openLCA parameter UUID |
   | `VALUE` | Value to apply |
   | `PARAMETER_SCOPE` | `GLOBAL` or `PROCESS` |
   | `PROCESS_NAME` | Required when scope is `PROCESS` |
   | `PROCESS_UUID` | Required when scope is `PROCESS` |

2. Builds a `ParameterRedefSet` and runs an impact calculation for a product
   system and impact method.
3. Writes a new workbook (`<name> - filled.xlsx`) with:
   - `META_INFO`
   - `TOTAL_IMPACTS` (`IMPACT_CATEGORY_NAME`, `VALUE`, `REFERENCE_UNIT`)
   - `INVENTORY` (`FLOW_NAME`, `FLOW_UUID`, `VALUE`, `UNIT`)

### Why it is not vendored here

- Requires openLCA's Jython runtime and Java classes.
- Contains hardcoded personal paths and example UUIDs.
- Has no explicit license header, so copying it into the repository would be
  a licensing risk.

Use it inside openLCA when you need bulk parameter overrides and an
inventory/impact export.

### EcoLens equivalent

EcoLens already has native parameters:

- Project JSON `parameters: [{ "name", "value", "min_value", "max_value" }]`
- Edge `formula` expressions evaluated by `ecolens.engine.parameters`
- One-at-a-time sensitivity via `/api/sensitivity`
- Monte Carlo via `/api/montecarlo`

To move openLCA work into EcoLens:

1. Export the openLCA product system/database as **JSON-LD `.zip`**.
2. Drop it in `data/databases/` and run `make db-status`.
3. Use **Link** on a canvas node, or `/api/databases/to-diagram`, to pull the
   process chain in.
4. Re-enter parameter values in the **Model Parameters** panel (or export the
   project JSON and edit the `parameters` array).

### Bulk parameter import (native)

The openLCA script's useful capability is now available natively:

```bash
# CSV/TSV/XLSX with PARAMETER_NAME (or NAME) and VALUE columns
python scripts/import_parameters.py params.csv project.json --calculate
python scripts/import_parameters.py params.xlsx project.json --in-place --results-json results.json
```

Accepted optional columns: `UNIT`, `MIN_VALUE`, `MAX_VALUE`, `DESCRIPTION`.
openLCA's `PARAMETER_UUID`, `PARAMETER_SCOPE`, `PROCESS_NAME`, and
`PROCESS_UUID` columns are ignored, so the same workbook can be reused with
minor edits.

The same operation is available over HTTP:

```http
POST /api/import/parameters
{ "filename": "params.csv", "text": "name,value\ngas,4.0\n", "diagram": { ... } }
```

It returns the updated diagram plus `parameters_read`, `parameters_updated`,
`parameters_added`, and any out-of-range `warnings`. Calculation stays a
separate `/api/calculate` call, so the client can review changes first.


## 2. PRIMUS Expert Tool

Source: `primus_mkl_Windows_x64_2025-03-17.zip`.

- Product id: `olca-app.openLCA`
- Name: **PRIMUS Expert Tool**
- Version: `2.4.1.SNAPSHOT`
- Platform: Windows x64, bundled JRE
- Size: ~478 MB compressed / ~1.07 GB unpacked (3,054 files)

It is a rebranded openLCA 2.4.1 desktop application. It is not a library and
must not be committed to this repository.

### How to use it with EcoLens

1. Open the relevant database/product system in PRIMUS/openLCA.
2. Export as **JSON-LD**.
3. Import the resulting `.zip` through `data/databases/` as above.

Keep the PRIMUS archive outside the repo (for example `tools/external/`), which
is already ignored by `.gitignore`.
