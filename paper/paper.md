---
title: 'EcoLens: An Open-Source Visual Flow-to-Matrix Platform for Transparent Life Cycle Assessment'
tags:
  - Python
  - TypeScript
  - life cycle assessment
  - Leontief matrix
  - industrial ecology
  - brightway
authors:
  - name: Kanishk Gupta
    orcid: 0000-0000-0000-0000 # TODO: Add author ORCID before submission
    affiliation: 1
affiliations:
  - name: TODO: Add institution / independent affiliation
    index: 1
date: 18 December 2026
bibliography: paper.bib
---

# Summary

EcoLens is an Apache-2.0 open-source Life Cycle Assessment (LCA) platform in which the interactive process-flow diagram compiles directly into the standard Leontief linear-algebra system ($s = A^{-1}f$, $g = Bs$, $h = Cg$) [@HeijungsSuh2002; @ISO14040]. Built on FastAPI, Pydantic, Pint, NumPy, and React/TypeScript, EcoLens pairs node-and-edge graphical modeling with dimensional unit verification, mass/energy balance validation, multi-output allocation, negative-scaling avoided-burden credits, Scope 1/2/3 GHG breakdowns, Pedigree data-quality uncertainty with Monte Carlo propagation, and an offline confirmation-gated planning agent.

<!-- TODO: Expand summary with empirical evaluation findings once the planned user/agent/completeness study finishes (target: JOSS submission after 6+ months public commit history and research use evidence). -->

# Statement of need

<!-- DRAFT (owner must review) -->
Practitioners, educators, and engineers learning or scoping Life Cycle Assessment workflows often face a structural trade-off between form-driven desktop tools with steep interface complexity and programmable matrix libraries that require writing Python scripts [@Ciroth2007openLCA; @Mutel2017Brightway]. Beginners constructing spreadsheets or flow graphs frequently introduce silent calculation mistakes—such as mixed physical units defaulting silently to raw multipliers, unbalanced material masses, or uncharacterized biosphere emissions silently dropped to zero.

EcoLens addresses this workflow gap by treating the visual node-and-edge canvas directly as the mathematical technology and biosphere specification. Using Pint dimensional checking [@Pint], any unit incompatibility between linked processes or characterization factors is blocked before matrix inversion rather than coerced silently; uncharacterized elementary emissions are isolated explicitly in a dedicated missing-factors audit; and multi-tier foreground models can be assembled visually, imported from EcoSpold v1 or openLCA JSON-LD archives, or scaffolded via an offline confirmation-gated planning agent (`ECOLENS_AGENT_PROVIDER=none`) without depending on proprietary cloud backends.
<!-- END DRAFT -->

# State of the field

<!-- DRAFT (owner must review) -->
Established computational LCA ecosystems reflect distinct design priorities: Brightway provides modular sparse-matrix Python packages (`bw2data`, `bw2calc`, `matrix_utils`) suited for scripted batch research and programmatic sensitivity studies [@Mutel2017Brightway], while openLCA provides an open-source (MPL 2.0) Java desktop application and IPC automation stack featuring an interactive Model Graph in version 2 and broad database importers [@Ciroth2007openLCA]. Commercial platforms such as SimaPro and Sphera LCA for Experts (formerly GaBi) serve industrial compliance and EPD teams alongside licensed managed LCI libraries (`docs/claims_register.md`).

EcoLens complements rather than replaces database-heavy compliance suites by focusing on transparent equation traceability ($A, B, C, f$ inspection on every solve), strict physical-unit and balance guards, explicit `data_status` provenance tiers (`published`, `derived`, `synthetic`, `structural`), and offline DB-optional pipeline planning across 54 sector BOM routes, 8 domain archetypes, 6 specialized playbooks (including straight N, P, K, NPK, and biofertilizer routes), and 24 bundled LCIA midpoint categories (10 methods; coverage and editions in `docs/method_factors_audit.md`).
<!-- END DRAFT -->

# Software description

EcoLens separates user-facing synthesis and visual editing from a deterministic linear solver (`src/ecolens/engine/`):

- **Visual Flow Graph & Validation (`src/ecolens/graph/`):** Evaluates physical unit compatibility via `pint` [@Pint], checks chemical mass balances and thermal energy balances, flattens nested sub-diagrams, and reports uncharacterized elementary flows explicitly (`/api/missing-factors`).
- **Leontief Solver & Analytics (`src/ecolens/engine/`):** Solves column-normalized $A s = f$, computes process contributions $C B\,\mathrm{diag}(s)$, supports `mass`, `energy`, `economic`, and explicit `allocation_factor` partitioning, handles closed-loop recycle graphs directly via matrix inversion, and propagates uncertainty using Pedigree matrix variance scores [@WeidemaWesnaes1996; @Frischknecht2007] across Monte Carlo runs (default 250, configurable up to 100,000 via `ECOLENS_MC_MAX_ITERATIONS`).
- **Data Portability (`src/ecolens/databases/`, `src/ecolens/data_io/`):** Indexes user-supplied local EcoSpold v1 and openLCA JSON-LD archives in SQLite (kept outside Git under publisher terms; `data/agent/semantic_meta.json` ships 16,873 semantic process metadata keys across 35 open database IDs for optional local index lookup) and exports openLCA JSON-LD, CSV, and ISO 14040/44 Goal & Scope summary reports [@ISO14044].
- **Offline Planning Agent (`src/ecolens/agent/`):** Decomposes product prompts via intent gating, 54 BOM routes, 6 composable playbooks (including stoichiometry-checked fertilizer routes and IPCC 2019 field emissions in `src/ecolens/engine/fertilizer_physics.py`), multi-hop exchange planning, or strict `no_database` synthesis with 11 core automated QA gates (`G-BACKGROUND` through `G-XCHECK`) plus fertilizer domain checks (`G-FERT-HYDROLYSIS`, `G-FERT-TRADEOFF`), and optional hosted LLM adapters when configured.

<!-- TODO: Add architecture diagram exported from reproducible workspace run and cite empirical study metrics once completed. -->

# Validation

Quantitative solver verification is recorded automatically in `paper/results/benchmark_table.md` via `make paper-tables` (`scripts/crosscheck_brightway.py` and `scripts/crosscheck_templates.py`), covering:

- **External Brightway cross-checks (`bw2calc.LCA`, relative tolerance $\le 10^{-6}$ for hand fixtures and $\le 10^{-9}$ for templates/large networks):**
  - Core matrix cases: urea supply chain, carbamate recycle loop, negative-scaling avoided substitution credit, and mixed SI unit / Scope 1+2+3 additivity against both closed-form analytical solves and `bw2calc.LCA` ($\le 2.07 \times 10^{-16}$).
  - Pre-allocated multi-output co-product refinery cases (`mass`, `energy`, `economic`): verified against `bw2calc.LCA` built with pre-computed allocation factors (`0.00` relative difference).
  - Shipped case-study templates: all six templates in `data/templates/*.json` converted independently from raw JSON/CSV tables (without calling `ecolens.engine`) and compared against `bw2calc.LCA` across all 24 built-in LCIA categories ($\le 5.14 \times 10^{-16}$; solver parity only, not a verification of the characterization factors).
  - Seeded sparse random networks ($N = 50, 200, 1000$ processes containing recycle loops, mass allocation, and avoided credits): compared against both independent NumPy linear solves and `bw2calc.LCA` ($\le 8.56 \times 10^{-14}$).
  - Two-exchange lognormal Monte Carlo ($N = 5{,}000$, seed `202612`): compared against `bw2calc.LCA(use_distributions=True)` within $4$ two-sample standard errors.
- **Analytical / internal checks (not external tool comparisons):**
  - Single-exchange lognormal Monte Carlo moments and quantiles ($N = 20{,}000$, seed `202612`, comparing mean, standard deviation, and 2.5th/50th/97.5th percentiles against closed-form analytical lognormal moments within sample standard-error tolerances).
  - Internal canvas-versus-database solver consistency (`scripts/benchmark_openlca.py` Suite 1).
- **Pending external verification:** Desktop openLCA 2.x JSON-LD comparison scaffolding exists in `scripts/export_for_openlca.py`, `docs/openlca_benchmark.md`, and `scripts/compare_openlca_results.py`; openLCA 2.x columns remain empty (`PENDING`) until executed manually by the owner. Verified literature DOIs are tracked in `docs/doi_check.md`.

# AI usage disclosure

<!-- TODO: Owner must supply exact AI usage disclosure (coding, documentation, asset generation, and manuscript assistance) before submission. -->

# Acknowledgements

<!-- TODO: Owner must add acknowledgements, grant/funding details (if any), and final dataset attributions. -->

# References
