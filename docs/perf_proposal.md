# Performance proposal: the dense solver is the ceiling on database-sized studies

**Status:** proposal only. `src/ecolens/engine/solver.py` and
`src/ecolens/engine/matrices.py` are unchanged. The owner decides whether to
adopt this.

**Evidence:** `paper/results/scale_table.md`, produced by
`python scripts/benchmark_scale.py` on this machine (macOS, arm64, SciPy
1.13.1, NumPy 2.0.2, bw2calc 3.1.0).

## What the numbers say

| Processes | EcoLens | SciPy sparse | Ratio | Dense memory for `A` |
|---:|---:|---:|---:|---:|
| 1,000 | 0.50 s | 0.004 s | 125× | 8 MB |
| 5,000 | 12.4 s | 0.004 s | 3,100× | 200 MB |
| 10,000 | not run | 0.01 s | — | 0.8 GB |
| 50,000 | not run | 0.03 s | — | 20 GB |

All engines agree to 1e-15 where they both run, so this is a speed and memory
question, not a correctness one.

Three separate costs sit inside EcoLens's 12.4 s at 5,000 processes:

1. **`np.linalg.cond`** on the 5,000 × 5,000 normalised matrix: a full SVD,
   ~10 s of the total, and it is the reason the number grows as N³.
2. **`np.linalg.solve`** on the same dense matrix: ~1.5 s at 8,000 processes.
3. **Memory:** `A` is allocated dense, so 8·N² bytes. At 20,000 processes
   (about ecoinvent's size) that is 3.2 GB before `B`, `C` or the solver's own
   copy, which is beyond a modest container and far beyond a laptop running the
   desktop app.

The condition number is also the wrong diagnostic: `cond` of the *normalised*
matrix is a property of the model, and a singular system is already caught by
`np.linalg.solve` raising `LinAlgError`, which the solver converts into a clear
`SolverError`.

## Option 1 (recommended): sparse solve, cheap conditioning check

* Keep `LcaMatrices` as the interface, add a sparse representation
  (`scipy.sparse.csc_matrix`) built column by column in `matrices.py`.
* Replace `solve_lca`'s body with `spsolve(A_csc, f)` and drop the SVD:
  - singular or near-singular systems surface as `LinAlgError` /
    `MatrixRankWarning`, both map to the existing `SolverError` message;
  - an optional cheap estimate (`np.abs(A).sum(axis=0)` spread, or a 1-norm
    estimate) flags ill-conditioning without a decomposition.
* `scipy` becomes a runtime dependency. It is already present in every
  environment that runs the Brightway cross-check, and it is a pure wheel on
  every supported platform.

Expected: 5,000 processes in well under a second, 50,000 in tens of
milliseconds, memory down from 8·N² to the nonzeros (about 3.2 per process here,
~40 MB at 50,000).

Cost: one new dependency, a rewrite of ~40 lines in `solver.py`, and a new
sparse path in `matrices.py`. The 194-test suite plus the Brightway
cross-check (which compares to 1e-15) is the safety net for exactly this change.

## Option 2: keep dense, remove only the SVD

Drop `np.linalg.cond`, keep `np.linalg.solve`. 5,000 processes drops from 12.4 s
to ~2 s; memory stays at 8·N², so 20,000 processes is still out of reach. Small
diff, bounded gain. Worth doing first if the sparse rewrite has to wait.

## Option 3: iterative solve for very large systems

`scipy.sparse.linalg.gmres` with a diagonal preconditioner. Only worth it above
~100k processes, and it introduces tolerance-driven answer changes that the
1e-15 agreement with Brightway would no longer hold for. Not recommended now.

## Interaction with the serving limits

`ECOLENS_MAX_DIAGRAM_NODES` (default 5,000) is a request-size guard, not a
solver limit, and the 5 MB body cap binds first in practice. Neither is the
constraint that matters for ecoinvent-sized studies: the dense solver is. Until
one of the options above lands, a 20,000-process product system stays a
local-only, high-memory job, which is what `docs/RUNBOOK.md` says.

## What this proposal does not change

* The public API, the JSON schema and the numbers a small project produces.
* The Brightway cross-check tolerance: the sparse path must still agree to
  1e-9 on every template before it replaces the dense one.
