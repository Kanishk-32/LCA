# EcoLens User Guide

## Getting Started in Under 10 Minutes

1. **Choose a Template or Open Databases:** Open [app.html](../../public/app.html) in the served web app (`/app.html`) from the template gallery or click **Databases** in the top bar to browse indexed EcoSpold v1 / JSON-LD unit processes and solve upstream product systems ($s = A^{-1} f$).
2. **Verify Functional Unit & Scope:** Click the blue **FU** pill in the top bar to set your reference output (e.g., `1 t` granular urea) and use the **Scope** selector (`Cradle-to-Gate`, `Gate-to-Gate`, `Cradle-to-Grave`).
3. **Edit Flows & Provenance:** Drag blocks from the left **Library** panel, click any node or arrow to set amounts, units, `source`, `data_type` (`measured`, `calculated`, `estimated`, `generic`), and optional `formula`, `allocation_factor`, or `uncertainty` distribution.
4. **Validate Live (`Check`):** Click **Check** (or monitor the bottom bar) for unit compatibility errors, missing suppliers, cycles, and mass-balance warnings.
5. **Calculate & Interpret:** Click **Calculate** to inspect:
   - **Hotspots & Flows** + Scope 1/2/3 breakdown
   - **Sankey Diagram** + Heat-Colored Canvas
   - **Show the Math & Missing Factors** (`A, B, C, f`, `s`, `g`, `h` trace + uncharacterized flow completeness)
   - **Sensitivity & Uncertainty** (parameter tornado sweeps & Monte Carlo confidence intervals)
   - **Scenario Compare** & **Export Report** (Markdown, CSV results export, openLCA JSON-LD export, Print-to-PDF)
