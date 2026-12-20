# EcoLens Calculation Methodology

EcoLens implements the standard computational matrix formulation of Life Cycle Assessment (Heijungs & Suh; ISO 14040/14044):

## 1. Matrix Equations

Given $n$ technosphere process/source/transport steps and $m$ elementary biosphere flows:

1. **Scaling Vector:** $s = A^{-1} f$ (computed with column-normalized NumPy linear solve `np.linalg.solve`, never explicit matrix inversion, handling recycle loops directly).
2. **Inventory Vector:** $g = B s$.
3. **Characterized Impact:** $h = C g$ and per-step contribution $h_j = C B\,\mathrm{diag}(s)_j$, ensuring $\sum_j h_j = h$.

## 2. Units & Balancing

- Every flow unit is converted using `pint` (`src/ecolens/units/converter.py`) to the target process reference unit before populating $A$ and $B$.
- Dimension mismatches raise explicit plain-language `MatrixBuildError` messages rather than silent approximations.
- Process mass balances (`src/ecolens/graph/balance.py`) check total convertible `kg` in vs. `kg` out within `project.mass_balance_tolerance_pct`.
- Process energy balances (`check_energy_balance` in `src/ecolens/graph/balance.py`) convert `MJ`/`kWh`/`MWh`/`GJ`/`kJ` flows to `MJ` via `pint` and verify conservation within `project.energy_balance_tolerance_pct` whenever explicit energy exports or `waste_heat` emissions are modeled (omitted thermal losses are flagged as untracked without false warnings).

## 3. Allocation, Parameters & Sub-Processes

- **Parameters (`src/ecolens/engine/parameters.py`):** AST-whitelisted formula evaluation resolves named `ParameterDef` variables before validation and solving (`eval` is never used).
- **Sub-Processes (`src/ecolens/graph/parser.py`):** Nested node `sub_diagram` models are flattened recursively via `expand_sub_diagrams` so sub-networks participate directly in $A, B, C, f$.
- **Allocation (`src/ecolens/engine/matrices.py`):** Multi-output process nodes support `mass`, `energy`, `economic`, or explicit edge `allocation_factor` partitioning.
- **Infrastructure Amortization (`POST /api/helpers/infrastructure-amortization`):** Computes per-unit capital equipment allocation via $f_{\text{infra}} = \text{facilities} / (\text{annual\_production} \times \text{lifetime\_years})$ for process setup.

## 4. Optional LCIA Normalization, Grouping & Weighting

When user-supplied or literature normalization baselines $N_j$ (`normalization_factors`), weighting factors $W_j$ (`weighting_factors`), or grouping labels (`grouping_labels`) are configured on `ProjectMetadata`, `run_lca()` computes per-category:

- **Normalized Effect Burden:** $\text{NEB}_j = \text{EB}_j / N_j$
- **Weighted Score & Total Burden:** $w_j = W_j \cdot \text{NEB}_j$ (or $W_j \cdot \text{EB}_j$ if unnormalized) and $\text{TNEB} = \sum_j w_j$

EcoLens never fabricates default normalization or value-choice weighting baselines; equal weights ($W_j = 1$) or literature baselines must be chosen explicitly by the user.

## 5. Uncertainty & Data Quality

- **Pedigree DQI (`src/ecolens/quality/pedigree.py`):** Converts 5 DQI scores (1–5) plus basic uncertainty $\text{GSD}_{95}$ into lognormal standard deviation via $\sigma_{ln} = \sqrt{\sigma_b^2 + \sum U_k}$, reading variance weights dynamically from `data/starter/pedigree_matrix.csv`.
- **Monte Carlo (`src/ecolens/engine/uncertainty.py`):** Repeatedly samples lognormal, normal, uniform, or triangular flow distributions across the linear solver. `EdgeUncertainty.sd_pct` is the relative standard deviation (coefficient of variation, in %) — for a lognormal draw the log-space sigma is $\sigma_{ln} = \sqrt{\ln(1 + (sd\_pct/100)^2)}$ so the sampled mean stays at the flow amount. A default `sd_pct` of 10 % applies only when no edge in the diagram declares uncertainty (configurable with `ECOLENS_UNCERTAINTY_SD_PCT`).
- **Biogenic carbon:** `co2_biogenic` carries a 0 kg CO2e/kg factor in `gwp100_ar6` (IPCC convention, reported as an explicit zero rather than a missing factor) and `ch4_biogenic` uses the non-fossil AR6 GWP100 of 27.0 in `gwp100_ar6` and `ef31_climate_change`.

## 6. ISO 14040/14044 Compliance & Limitations

`ProjectMetadata` captures ISO 14040/14044 Goal & Scope elements (`intended_application`, `reasons_for_study`, `intended_audience`, `comparative_assertion`, `critical_review_type`, `cut_off_criteria`) alongside Interpretation fields (`assumptions_limitations`, `conclusions_recommendations`). `validate_diagram()` warns (`comparative_assertion_needs_review`) if `comparative_assertion` is declared without a `critical_review_type`, and `POST /api/report` checks both `interpretation_checklist` and `iso_compliance`.

LCIA indicators measure **relative, potential environmental effects**, not absolute predictions of ecosystem damage. Default starter factors are generic unless replaced with site-specific measurements. EcoLens outputs are not automatically ISO 14040/44 compliant for public comparative assertions without independent critical review.
