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

## 3. Allocation, Parameters & Sub-Processes

- **Parameters (`src/ecolens/engine/parameters.py`):** AST-whitelisted formula evaluation resolves named `ParameterDef` variables before validation and solving (`eval` is never used).
- **Sub-Processes (`src/ecolens/graph/parser.py`):** Nested node `sub_diagram` models are flattened recursively via `expand_sub_diagrams` so sub-networks participate directly in $A, B, C, f$.
- **Allocation (`src/ecolens/engine/matrices.py`):** Multi-output process nodes support `mass`, `energy`, `economic`, or explicit edge `allocation_factor` partitioning.

## 4. Uncertainty & Data Quality

- **Pedigree DQI (`src/ecolens/quality/pedigree.py`):** Converts 5 DQI scores (1–5) plus basic uncertainty $\text{GSD}_{95}$ into lognormal standard deviation via $\sigma_{ln} = \sqrt{\sigma_b^2 + \sum U_k}$, reading variance weights dynamically from `data/starter/pedigree_matrix.csv`.
- **Monte Carlo (`src/ecolens/engine/uncertainty.py`):** Repeatedly samples lognormal, normal, uniform, or triangular flow distributions across the linear solver.

## 5. Limitations & ISO Notice

LCIA indicators measure **relative, potential environmental effects**, not absolute predictions of ecosystem damage. Default starter factors are generic unless replaced with site-specific measurements. EcoLens outputs are not automatically ISO 14040/44 compliant for public comparative assertions without independent critical review.
