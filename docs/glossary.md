# EcoLens LCA Glossary

| Term | Plain-Language Meaning | How It Maps in EcoLens |
|---|---|---|
| **Functional Unit (FU)** | The quantified product, service, or function used as the reference basis for all calculations (e.g., `1 t` granular urea). | Configured in the topbar FU pill and demand vector `f`. |
| **Technosphere Matrix (`A`)** | Table of material and energy exchanges between process boxes (outputs positive on diagonal/off-diagonal, inputs negative). | Built automatically from arrows between Source, Process, and Transport boxes. |
| **Biosphere Matrix (`B`)** | Table of elementary flows crossing between processes and Nature (raw resource withdrawals and emissions to air/water/soil). | Built from Emission arrows to Environment plus matched background LCI entries. |
| **Characterization Vector (`C`)** | Scientifically published impact factors converting physical flows (`kg` gas) into impact indicators (`kg CO2e`). | Loaded dynamically from CSV impact methods (`data/starter/methods/*.csv`) or openLCA JSON-LD methods. |
| **Scaling Vector (`s`)** | Exact operating level required from each step (`s = A^-1 f`) to deliver 1 functional unit, including upstream chains and loops. | Computed via linear solve and visible in the Show-the-Math tab. |
| **Elementary Flow** | A substance or resource exchanged directly with air, water, soil, or nature without further human processing (`CO2`, `CH4`, crude oil). | Styled as emission arrows to `Environment` or elementary exchanges in the database explorer. |
| **Cut-off / System Boundary** | Rule specifying which upstream/downstream lifecycle stages (`cradle`, `gate`, `use`, `grave`) are inside the study. | Selected via the topbar Scope dropdown (`Cradle-to-Gate`, `Gate-to-Gate`, etc.). |
| **Mass Balance Check** | Conservation check comparing total convertible material inputs (`kg`) against outputs (`kg`) for each process node. | Surfaced as non-blocking warnings in the bottom Checks bar with configurable tolerance. |
| **GHG Scope 1 / 2 / 3** | Operational direct emissions (Scope 1), purchased energy emissions (Scope 2), and upstream/downstream value-chain emissions (Scope 3). | Computed dynamically per node/flow based on stage and flow GHG classification. |
| **Missing Characterization Factor** | An elementary flow present in the LCI that has no non-zero impact factor in the chosen impact method. | Listed explicitly under `POST /api/missing-factors` and Show-the-Math so zero impacts are never hidden. |
| **Allocation** | Partitioning environmental burdens of a multi-output process across its co-products (mass, energy, economic value, or explicit factor). | Set per node (`none`, `mass`, `energy`, `economic`) or per edge (`allocation_factor`). |
| **Pedigree Matrix / DQI** | Five 1–5 Data Quality Indicators (Reliability, Completeness, Temporal, Geographical, Technological) mapped to lognormal GSD95 uncertainty. | Loaded dynamically from `data/starter/pedigree_matrix.csv` or EcoSpold v1 XML exchanges. |
| **Monte Carlo Analysis** | Propagating flow uncertainty distributions across hundreds of matrix solves to produce confidence intervals (`p5`–`p95`). | Available under Results -> Sensitivity & Uncertainty (`POST /api/montecarlo`). |
| **Sub-process (`sub_diagram`)** | Nested internal unit process diagram encapsulated inside a single parent process box for hierarchical modelling. | Flattened automatically by `expand_sub_diagrams()` before matrix solving and validation. |
