# EcoLens Fix Report — Round 2

**Base state:** `Kanishk-32/LCA`, branch `main`, tag `v2.0.2`, `HEAD` `4d612f5` (unmodified; all Round 2 edits left uncommitted in the working tree).  
**Core engine integrity:** `git diff --stat src/ecolens/engine/solver.py src/ecolens/engine/matrices.py` returned empty (both files untouched).

---

## Summary of Changes by Task

### Task 1 — Machine-Verified DOIs (`scripts/verify_dois.py`, `docs/doi_check.md`)
- Added [`scripts/verify_dois.py`](../scripts/verify_dois.py) to extract every DOI across `data/templates/*.json`, `data/agent/playbooks/*.json`, `docs/*.md` (excluding `docs/doi_check.md`), `paper/paper.bib`, and `CITATION.cff`, query `https://api.crossref.org/works/<doi>` (with optional `CROSSREF_MAILTO`), compare authors/journal/volume/pages/year against repo text, exit non-zero on any mismatch, and support offline `--fixture` JSON inputs.
- Generated [`docs/doi_check.md`](doi_check.md): **8/8 DOIs returned HTTP 200 and `match`** via live Crossref API checks, including:
  - `10.1016/j.jenvman.2024.121755`: `Shweta Singh, Atul Dhar, Satvasheel Powar`, *Journal of Environmental Management*, Vol. `366`, Art. `121755` (`2024`) — machine-confirmed the Round 1 `Dhal` → `Dhar` author fix.
  - `10.1016/j.scitotenv.2023.168225`: `Siavash Khadem Masjedi, Ali Kazemi, Mazaher Moeinnadini, Eshagh Khaki, Stig Irving Olsen`, *Science of The Total Environment*, Vol. `908`, Art. `168225` (`2024`).
- Fixed two minor BibTeX discrepancies in [`paper/paper.bib`](../paper/paper.bib) using Crossref metadata (`WeidemaWesnaes1996` `Wesnaes` → `Wesnæs`; `HeijungsSuh2002` `publisher = {Springer Netherlands}`, `series = {Eco-Efficiency in Industry and Science}`).
- Added unit tests in [`tests/test_verify_dois.py`](../tests/test_verify_dois.py) (`1 passed` without network via `--fixture`).

### Task 2 — All Shipped Templates & Seeded Sparse Systems vs Brightway (`scripts/crosscheck_templates.py`, `tests/test_crosscheck_templates.py`)
- Created [`scripts/crosscheck_templates.py`](../scripts/crosscheck_templates.py) implementing an independent `ProjectDiagram` → Brightway array builder (`diagram_to_brightway_arrays()` + `solve_arrays_with_brightway()`) without calling `ecolens.engine`, handling unit conversions (`pint`), `background_lci.csv`, `grid_factors.csv`, `custom_grid_co2_per_mwh`, multi-output allocation, and downstream demand propagation.
- Checked **all 6 shipped templates** (`ammonia_urea`, `bakery`, `granular_urea_boundaries`, `packaging`, `solar_pv_india_2024`, `urea_cradle_to_grave`) across **all 24 built-in LCIA methods**: every template passed within `1.00e-09` (`max RelDiff = 5.14e-16` on `granular_urea_boundaries`).
- Added reproducible seeded random sparse technosphere systems (`N=50` seed `5001`, `N=200` seed `20001`, `N=1000` seed `100001`) with recycle loops, mass allocations, negative-scaling credits, and a biosphere/characterization row comparing EcoLens, an independent dense NumPy solve, and `bw2calc`, recording wall-clock timings in [`paper/results/benchmark_table.md`](../paper/results/benchmark_table.md).
- Added [`tests/test_crosscheck_templates.py`](../tests/test_crosscheck_templates.py) (`6` templates + fast `N=30` test, plus `N=1000` marked `@pytest.mark.slow` in [`pyproject.toml`](../pyproject.toml) so default fast CI passes `-m "not slow"` while `make reproduce` and the dedicated CI cross-check step run `--include-large` / all tests).

### Task 3 — Strengthened Monte Carlo Validation (`src/ecolens/engine/uncertainty.py`, `scripts/crosscheck_brightway.py`)
- Extended `MonteCarloResult` in [`src/ecolens/engine/uncertainty.py`](../src/ecolens/engine/uncertainty.py) with `p2_5` and `p97_5` percentiles.
- Replaced the weak 2% mean-only check with two dedicated cases in [`scripts/crosscheck_brightway.py`](../scripts/crosscheck_brightway.py):
  - **Case 6a (`N=20,000`, `seed=202612`):** compares sample `mean` (`99.9689` vs `100.0`, `RelDiff = 3.11e-04`), `std` (`20.034` vs `20.00`), `p2_5` (`66.73`), `p50` (`97.94`), and `p97_5` (`144.78`) against closed-form lognormal moments with sample-SE tolerances (`4*SE` on mean, `5*SE` on std and percentiles), plus a determinism check across repeated seeded calls.
  - **Case 6b (`N=5,000`, `seed=202612`):** compares a 2-exchange product (`co2_fossil` + `ch4_fossil`) against `bw2calc.LCA(..., use_distributions=True, seed_override=202612)` (`100.063` vs `bw=100.206`, `RelDiff = 1.42e-03`, `Tol = 1.08e-02`, `eco=8.80s, bw=2.00s`).
- Updated [`scripts/export_for_openlca.py`](../scripts/export_for_openlca.py) to skip the slow 20k MC run when building JSON-LD export fixtures during `make paper-tables`.

### Task 4 — Dependency Pinning & Two-Version `bw2calc` Compatibility (`requirements.lock`, `Makefile`, `.github/workflows/ci.yml`)
- Confirmed and printed tested dependency versions in [`scripts/crosscheck_brightway.py`](../scripts/crosscheck_brightway.py) output and [`paper/results/benchmark_table.md`](../paper/results/benchmark_table.md): `bw2calc=3.1.0`, `bw_processing=1.6`, `bw2data=not installed`, `matrix_utils=0.9`, `numpy=2.0.2` (matching [`requirements.lock`](../requirements.lock)).
- Added `[tool.setuptools]` and `verify = ["bw2calc>=2.0.2", "bw_processing", "pytest-cov"]` in [`pyproject.toml`](../pyproject.toml), a `reproduce-compat` target in [`Makefile`](../Makefile), and a `bw2calc_version: ["3.1.0", "4.2.0"]` compatibility matrix job in [`.github/workflows/ci.yml`](../.github/workflows/ci.yml).
- Verified `make reproduce-compat` locally across both `bw2calc==2.0.2` (`numpy=1.26.4`) and `bw2calc==3.1.0` (`numpy=2.0.2`): all 17 core, MC, template, and `N=50`/`N=200` checks passed on both versions. (`bw2calc==4.2.0` requires Python `>=3.10` / `>=3.11` as configured in the CI matrix; local macOS `.venv` uses Python `3.9.6`.)

### Task 5 — Claims Register & Fact-Checked Corrections (`docs/claims_register.md`)
- Created [`docs/claims_register.md`](claims_register.md) tracing numeric counts and capability/competitor statements across `README.md`, `frontend/src/features/comparison/comparisonData.ts`, `frontend/src/features/landing/landingData.ts`, `docs/`, and `paper/paper.md` to exact Python/code verification commands and test names.
- Corrected overstated or stale numbers in:
  - [`frontend/src/features/landing/landingData.ts`](../frontend/src/features/landing/landingData.ts), [`frontend/src/features/pages/pagesData.ts`](../frontend/src/features/pages/pagesData.ts), and [`frontend/src/components/site/SiteNav.tsx`](../frontend/src/components/site/SiteNav.tsx) (`40,272+ Processes` → `SQLite LCI Index`).
  - [`frontend/src/features/comparison/comparisonData.ts`](../frontend/src/features/comparison/comparisonData.ts) and [`frontend/src/features/comparison/WhyEcoLensPage.tsx`](../frontend/src/features/comparison/WhyEcoLensPage.tsx) (`54+` → `54`; `ISO QA Gates` → `Agent QA Gates`; `11 ISO-aligned quality checks` → `11 automated QA gates`).
  - [`docs/levels.md`](levels.md) (`54+` → `54`) and [`docs/lca_agent_spec.md`](lca_agent_spec.md) (`25,434` / `17` / `5` → `26,134` metadata records / `25` grid rows / `6` templates / unbundled local SQLite).
- Rebuilt `public/app-dist/` (`npm --prefix frontend run typecheck && npm --prefix frontend run build`).

### Task 6 — BAFU Exposure Report (`docs/bafu_exposure.md`)
- Created read-only [`docs/bafu_exposure.md`](bafu_exposure.md) documenting all tracked BAFU / `*_bafu` references (`data/starter/grid_factors.csv` lines 17–26, `data/agent/semantic_meta.json` with `9,261` `bafu_2026` metadata items, `data/agent/sector_priors.json`, `combustion_polyethylene.json`, `gold_mining.json`, config/UI/docs/tests) alongside the 5 historical `data/packs/*.sqlite.gz` commits (`52f911ee` .. `6bc0f495`) reachable on `main`, `origin/main`, and tags `v0.1.1`..`v2.0.2`, and the exact `BAFU:2026 Terms of Use` questions for owner review.
- Git history, branches, and tags remain completely untouched.

### Task 7 — Release & Version-Consistency Check (`docs/RELEASING.md`, `scripts/check_versions.py`, `tests/test_version_consistency.py`)
- Created [`docs/RELEASING.md`](RELEASING.md) listing every version-bearing file, pre-release gates, GitHub Release creation, Zenodo archival steps, and DOI insertion into `CITATION.cff`.
- Added `# TODO: add Zenodo DOI` placeholder comment in [`CITATION.cff`](../CITATION.cff) without inventing a DOI.
- Added [`scripts/check_versions.py`](../scripts/check_versions.py) and [`tests/test_version_consistency.py`](../tests/test_version_consistency.py) (including a temporary-copy mismatch failure test), wired into both `Makefile` (`reproduce:`) and `.github/workflows/ci.yml`.

### Task 8 — Paper Drafts & Owner Checklist (`paper/paper.md`, `paper/TODO_owner.md`)
- Drafted `# Statement of need` and `# State of the field` in [`paper/paper.md`](../paper/paper.md) clearly marked `<!-- DRAFT (owner must review) -->`, restricted strictly to verified claims in `docs/claims_register.md` and verified bibliography keys (`@Ciroth2007openLCA`, `@Mutel2017Brightway`, `@HeijungsSuh2002`, `@WeidemaWesnaes1996`, `@Pint`, `@ISO14040`, `@ISO14044`, `@Frischknecht2007`).
- Updated `# Validation` in `paper/paper.md` to reference [`paper/results/benchmark_table.md`](../paper/results/benchmark_table.md) and distinguish external Brightway checks (`bw2calc`) from analytical checks (`3a–3c` pre-allocated, `6a` lognormal moments) and pending `openLCA 2.x` runs.
- Preserved `# AI usage disclosure`, ORCID, affiliations, and `# Acknowledgements` as `TODO`, and added [`paper/TODO_owner.md`](../paper/TODO_owner.md).

---

## Verification Commands & Observed Results (After Final Edits)

| Command | Outcome | Notes |
|---|---|---|
| `.venv/bin/python scripts/verify_dois.py` | **Exit `0`** | `8/8` DOIs resolved (`HTTP 200`, `match`), wrote `docs/doi_check.md`. |
| `.venv/bin/python scripts/check_versions.py` | **Exit `0`** | `OK: all 8 tracked version declarations match '2.0.2'.` |
| `make reproduce-compat` | **Exit `0`** | `bw2calc==2.0.2` (`numpy=1.26.4`) and `bw2calc==3.1.0` (`numpy=2.0.2`): `17/17` checks `PASS` (`8` core/MC + `6` templates + `N=50`/`N=200`). |
| `npm --prefix frontend run typecheck && npm --prefix frontend run build` | **Exit `0`** | Passed (`1.76s`), rebuilt `public/app-dist/`. |
| `make paper-tables` | **Exit `0`** | Regenerated `paper/results/benchmark_table.md` (`18/18` rows `PASS`, max deterministic RelDiff `8.56e-14`) and `paper/openlca_exports/*`. |
| `make reproduce` | **Exit `0`** | `compileall`, `check_versions.py`, `benchmark_openlca.py` (section 1 `delta=+0.000000%`, section 2 skipped without local archives), `crosscheck_brightway.py --require-brightway --include-large` (`18/18` `PASS`), and `pytest -q --ignore=tests/test_ui_browser.py --cov=ecolens`: **`140 passed, 3 skipped`**, `82%` total coverage (`10292` stmts, `1828` missed). |
| `.venv/bin/python -m pytest -q --ignore=tests/test_ui_browser.py -m "not slow" -rs` | **Exit `0`** | `139 passed, 3 skipped, 1 deselected` in `152.23s`. Exact skips: `tests/test_databases.py:227`, `tests/test_databases.py:281`, `tests/test_openlca_benchmark.py:20` (local gitignored LCA/BAFU/ecoinvent archives not present). |
| `find public/js -name '*.js' -print0 \| xargs -0 -n1 node --check` | **Exit `0`** | All vanilla JS syntax checks passed. |
| `npm --prefix desktop run check` | **Exit `0`** | `launch.js`, `main.js`, `preload.js` syntax checks passed (`ecolens-desktop@2.0.2`). |
| `.venv/bin/python -m pytest tests/test_ui_browser.py -v` | **Exit `0`** | **`8 passed in 11.14s`** (live headless Chromium CDP). |
| `git diff --stat src/ecolens/engine/solver.py src/ecolens/engine/matrices.py` | **Exit `0`** (empty) | Confirmed neither protected engine file was modified. |

---

## Items Left Undone / Requiring Owner Action

See [`paper/TODO_owner.md`](../paper/TODO_owner.md) for the complete owner list:
1. Fill author ORCID, affiliation, `# AI usage disclosure`, and `# Acknowledgements` in `paper/paper.md`.
2. Execute the 6 JSON-LD packages (`paper/openlca_exports/*.jsonld.zip`) in desktop **openLCA 2.x**, fill `openlca_value` in `paper/openlca_exports/expected_results.csv`, and run `scripts/compare_openlca_results.py --strict`.
3. Inspect paywalled source PDFs (`Masjedi et al., 2024`; `Singh, Dhar & Powar, 2024`; `Espinoza-Orias et al., 2011`; `FEFCO & Cepi, 2022`) to audit full numerical tables.
4. Review BAFU exposure in [`docs/bafu_exposure.md`](bafu_exposure.md) (`grid_factors.csv`, `semantic_meta.json`, historical `data/packs/*.sqlite.gz`) and asset rights in `docs/assets_licences.md`.
5. Run an empirical evaluation study, cut a release via `docs/RELEASING.md`, mint the Zenodo DOI, and update `CITATION.cff`.

---

## Final Checklist

- [x] Task 1: `docs/doi_check.md` generated; mismatches listed, nothing guessed
- [x] Task 2: all templates and seeded large systems compared with Brightway, timings recorded
- [x] Task 3: Monte Carlo validation with seeds, standard-error tolerances
- [x] Task 4: dependency versions pinned and printed, two-version check
- [x] Task 5: `docs/claims_register.md` complete, wrong numbers corrected
- [x] Task 6: `docs/bafu_exposure.md` written, history untouched
- [x] Task 7: `docs/RELEASING.md` and version-consistency check added
- [x] Task 8: paper drafts limited to verified claims; owner TODO file added
- [x] `python -m pytest -q --ignore=tests/test_ui_browser.py` green
- [x] `make reproduce` green
- [x] Nothing committed, pushed or tagged
