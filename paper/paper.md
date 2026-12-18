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

EcoLens is an Apache-2.0 open-source Life Cycle Assessment (LCA) platform in which the interactive process-flow diagram compiles directly into the standard Leontief linear-algebra system ($s = A^{-1}f$, $g = Bs$, $h = Cg$) [@HeijungsSuh2002; @ISO14040]. Built on FastAPI, Pydantic, Pint, NumPy, and React/TypeScript, EcoLens pairs node-and-edge graphical modeling with automated dimensional unit verification, mass/energy balance validation, multi-output allocation, negative-scaling avoided-burden credits, Scope 1/2/3 GHG breakdown, Pedigree data-quality uncertainty with Monte Carlo propagation, and an offline confirmation-gated planning agent.

<!-- TODO: Expand summary after completing the empirical evaluation study (target: JOSS submission after 6+ months public commit history and research use evidence). -->

# Statement of need

<!-- TODO: Motivate why practitioner/teaching LCA tools need live graph-level dimensional validation, non-silent uncharacterized flow reporting, and offline planning assistance without opaque black-box defaults. -->

# State of the field

Matrix-based LCA tools span programmable Python ecosystems such as Brightway [@Mutel2017Brightway], desktop and server environments such as openLCA [@Ciroth2007openLCA], and commercial suites such as SimaPro and Sphera LCA for Experts.

<!-- TODO: Contrast diagram-as-model provenance, no-silent-zero completeness checks, and database-optional guided synthesis cleanly with openLCA 2, Brightway 2.5, and SimaPro Flow/Craft (avoiding unsupported claims). -->

# Software description

EcoLens separates user-facing synthesis and visual editing from a deterministic linear solver (`src/ecolens/engine/`):

- **Visual Flow Graph & Validation (`src/ecolens/graph/`):** Evaluates physical unit compatibility via `pint` [@Pint], checks chemical mass balances and thermal energy balances, flattens nested sub-diagrams, and reports uncharacterized elementary flows explicitly (`/api/missing-factors`).
- **Leontief Solver & Analytics (`src/ecolens/engine/`):** Solves column-normalized $A s = f$, computes process contributions $C B\,\mathrm{diag}(s)$, supports mass/energy/economic/explicit allocation, handles closed-loop recycle graphs directly via matrix inversion, and propagates uncertainty using Pedigree matrix scores [@WeidemaWesnaes1996; @Frischknecht2007] across Monte Carlo runs.
- **Data Portability (`src/ecolens/databases/`, `src/ecolens/data_io/`):** Indexes local EcoSpold v1 and openLCA JSON-LD archives in SQLite (kept outside Git under publisher terms) and exports openLCA JSON-LD, CSV, and ISO 14040/44 Goal & Scope summary reports [@ISO14044].
- **Offline Planning Agent (`src/ecolens/agent/`):** Decomposes product prompts via intent gating, BOM routes, multi-hop exchange planning, or strict `no_database` synthesis, never inventing unverified emissions when `ECOLENS_AGENT_PROVIDER=none`.

<!-- TODO: Add architecture diagram figure exported from reproducible workspace run and cite empirical study metrics once completed. -->

# Validation

EcoLens's deterministic matrix engine, allocation logic, avoided-burden negative scaling, unit reconciliation, and Monte Carlo convergence are continuously verified via `scripts/crosscheck_brightway.py` against closed-form analytical solutions, independent NumPy matrix solves, and `bw2calc` [@Mutel2017Brightway] (relative tolerance $< 10^{-6}$ for deterministic matrix solves; $< 2\%$ for 1,500-run lognormal Monte Carlo mean convergence; see `paper/results/benchmark_table.md`). Internal canvas-versus-database consistency is tested via `scripts/benchmark_openlca.py`, and external openLCA 2.x JSON-LD comparison scaffolding is provided in `scripts/export_for_openlca.py` and `scripts/compare_openlca_results.py`.

<!-- TODO: Insert completed openLCA 2.x external benchmark results once populated in `paper/openlca_exports/expected_results.csv`, plus results of the planned empirical user/agent/completeness experiment. -->

# AI usage disclosure

<!-- TODO: Disclose any AI coding, documentation, visual-asset, or manuscript-drafting assistance used in developing Kanishk-32/LCA, per JOSS editorial requirements. -->

# Acknowledgements

<!-- TODO: Add acknowledgements, funding disclosures (if any), and dataset attributions (OWID/Ember CC BY 4.0, BAFU:2026 terms where locally used, and IPCC guidelines). -->

# References
