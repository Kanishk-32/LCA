# External openLCA 2.x Benchmark Protocol

> **Current Status:** Automated CI checks EcoLens against closed-form analytical solutions and **Brightway (`bw2calc.LCA`)**. The `openLCA` column below is **intentionally blank (`PENDING`)** until the repository owner runs the exported `.jsonld.zip` packages inside desktop **openLCA 2.x** and fills `paper/openlca_exports/expected_results.csv`. No openLCA results are fabricated in this repository.

---

## 1. Export the Benchmark Packages

Run the exporter from the repository root:

```bash
.venv/bin/python scripts/export_for_openlca.py --out-dir paper/openlca_exports
```

This creates six openLCA JSON-LD packages plus `paper/openlca_exports/expected_results.csv`:

1. `urea_chain.jsonld.zip`
2. `carbamate_loop.jsonld.zip`
3. `refinery_mass.jsonld.zip`
4. `refinery_energy.jsonld.zip`
5. `refinery_economic.jsonld.zip`
6. `avoided_credit.jsonld.zip`

---

## 2. Run Each Case in openLCA 2.x

Repeat Steps 1–6 inside a clean **empty database** (create a new blank database per case or clear previous benchmark imports so UUIDs/flows stay isolated):

1. Open **openLCA 2.x** and create an empty database (`Database -> New database` with `Complete reference data` or `Empty database`).
2. Import one package via **`File -> Import -> JSON-LD`**, browse to `paper/openlca_exports/<case_id>.jsonld.zip`, and finish the import.
3. Under **`Product systems`**, open the imported product system (for example `Bench 1 - Urea Chain`). If linking is not automatic, right-click the reference process (`Granular Urea` / `Diesel` / `Recycled Ingot`) -> **`Create product system`** -> **`Auto-link processes`** -> **`Finish`**.
   - **Allocation cases (`refinery_mass`, `refinery_energy`, `refinery_economic`):** Confirm the **`Refinery`** process allocation tab matches `Physical (Mass)`, `Physical (Energy)`, or `Economic`, and select **`As defined in processes`** in the openLCA calculation wizard.
   - **Avoided credit case (`avoided_credit`):** The exporter now marks the `raw_metal` exchange (`0.85 kg` on `Secondary Recovery`) with `isAvoidedProduct: true`; confirm the imported exchange keeps that flag (openLCA 2.x JSON-LD import) instead of having to set it by hand.
4. Click **`Calculate`** -> select **`EF v3.1 Climate Change`** -> choose **`Direct calculation`** (exact sparse matrix solve, not Monte Carlo) -> click **`Finish`**.
5. Record the total `EF v3.1 Climate Change` score (`kg CO2e`) to at least 6 significant digits into the `openlca_value` column of `paper/openlca_exports/expected_results.csv`.
6. Run the automated pass/fail checker:

```bash
.venv/bin/python scripts/compare_openlca_results.py --csv paper/openlca_exports/expected_results.csv --strict
```

---

## 3. Benchmark Results Table (`openLCA` Pending)

| Case | EcoLens | Closed Form | Brightway | openLCA | Relative Difference | Tolerance |
|---|---:|---:|---:|---:|---:|---:|
| 1. Urea supply chain | 2.14548 | 2.14548 | 2.14548 | *(pending)* | *(pending)* | `1.0e-06` |
| 2. Carbamate recycle loop | 700 | 700 | 700 | *(pending)* | *(pending)* | `1.0e-06` |
| 3a. Refinery mass allocation | 200 | 200 | 200 *(pre-alloc)* | *(pending)* | *(pending)* | `1.0e-06` |
| 3b. Refinery energy allocation | 215 | 215 | 215 *(pre-alloc)* | *(pending)* | *(pending)* | `1.0e-06` |
| 3c. Refinery economic alloc. | 240 | 240 | 240 *(pre-alloc)* | *(pending)* | *(pending)* | `1.0e-06` |
| 4. Avoided substitution credit | -8.5 | -8.5 | -8.5 | *(pending)* | *(pending)* | `1.0e-06` |
