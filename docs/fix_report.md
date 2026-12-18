# EcoLens Fix Report

Date: 2026-12-18 · Branch: `main` (uncommitted working tree atop `e48f604` — no commits, tags, pushes, or git history rewrites were run).

Calculation core invariant verified: `git diff --stat src/ecolens/engine/solver.py src/ecolens/engine/matrices.py` returned no changes.

---

## Summary of Changes by Task

### Task 1: Literature Citation & Numeric Flow Audit (`docs/citation_audit.md`)
- Verified publication existence, authors, years, journals, and DOIs across all six case-study templates (`granular_urea_boundaries`, `solar_pv_india_2024`, `bakery`, `ammonia_urea`, `urea_cradle_to_grave`, `packaging`).
- Recorded unambiguous metadata typo fix: `Singh, Dhal & Powar (2024)` → **`Singh, Dhar & Powar (2024)`** (`doi:10.1016/j.jenvman.2024.121755`) in `data/templates/solar_pv_india_2024.json`, `data/agent/playbooks/crystalline_silicon_pv.json`, and `docs/data_sources.md`.
- Audited all 173 edges across the six templates honestly in [`docs/citation_audit.md`](citation_audit.md), marking paywalled Elsevier/Springer/FEFCO full-text cells and supplementary IEA PVPS screen estimates as `unverified` (`cannot access`) rather than inventing verification, and marking confirmed functional units, IPCC Eq. 11.13 / Table 11.1 EF1 equations, stoichiometric ratios, Masjedi et al. Table 1 ammonia summary excerpt, and FEFCO energy intensity range as `verified`.

### Task 2: Honest `data_status` Labels
- Expanded allowed `project.data_status` values to `published | derived | synthetic | structural | unknown` across `src/ecolens/models/project.py`, `src/ecolens/data_io/project_schema.py`, and `src/ecolens/data_io/library.py`.
- Updated agent DB-linked diagram synthesis in `src/ecolens/agent/structure.py` from `"published"` to `"derived"`.
- Added `"derived": "Derived from literature"` labels alongside `"published": "Published source (verbatim)"` in `frontend/src/features/landing/LandingPage.tsx`, `frontend/src/features/workspace/LibrarySidebar.tsx`, and `public/js/editor/library-panel.js`.
- Re-labelled all six `data/templates/*.json` templates to `"data_status": "derived"` with explicit limitation notes referencing `docs/citation_audit.md`, updated `docs/data_sources.md` Section 2, and updated `tests/test_templates_and_api.py` and `tests/test_iso_and_lcia_extras.py`.

### Task 3: Hygiene Fixes
- Added `.coverage`, `.coverage.*`, `htmlcov/`, and `coverage.xml` to `.gitignore`, and ran `git rm --cached .coverage` (staged only; nothing committed).
- Aligned project version to **`2.0.2`** (`date-released: "2026-12-18"` in `CITATION.cff`) across `pyproject.toml`, `CITATION.cff`, installed editable package `ecolens`, `desktop/package.json`, `desktop/package-lock.json`, `desktop/README.md`, `frontend/package.json`, `frontend/package-lock.json`, `frontend/src/features/landing/LandingPage.tsx`, `api/index.py`, `src/ecolens/config.py`, `src/ecolens/provenance/stamp.py`, `src/ecolens/api/services.py`, `CHANGELOG.md`, `tests/test_config_and_packs.py`, and `tests/test_ui_browser.py`.
- Generated [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md) from a clean temporary venv installed from `requirements.lock` (`pip-licenses --format=markdown --with-urls`), `npx license-checker --production --markdown` on `frontend/` and `desktop/` (plus devDependencies details for `desktop/`), and third-party dataset/factor notices aligned with `docs/data_sources.md` (with `check` / `UNKNOWN` flagged transparently).
- Created [`docs/assets_licences.md`](assets_licences.md) listing all 19 files in `public/assets/`, Google Fonts CDNs (`OFL-1.1`), `lucide-react` (`ISC`), and custom cursor/diagrams (`unknown, owner must confirm` marked on raster assets and user-derived artwork).
- Updated `README.md` License section to link cleanly to `LICENSE`, `CITATION.cff`, and `THIRD_PARTY_NOTICES.md`.

### Task 4: External openLCA Separation, Export & Comparison Scaffolding
- Renamed Suite 1 in `scripts/benchmark_openlca.py`, `tests/test_openlca_benchmark.py`, and `.github/workflows/ci.yml` to **"Internal consistency (canvas vs database solver)"** (retaining `run_shared_product_system_parity` only as a backwards-compatible alias), and updated parity wording in `frontend/src/features/pages/pagesData.ts` and `MethodologyPage.tsx`.
- Added [`scripts/export_for_openlca.py`](../scripts/export_for_openlca.py) to export the six deterministic benchmark cases as openLCA 2.x JSON-LD `.zip` packages plus `expected_results.csv` (leaving `openlca_value` intentionally blank).
- Added [`docs/openlca_benchmark.md`](openlca_benchmark.md) with numbered import/calculation instructions for openLCA 2.x and a pending results table.
- Added [`scripts/compare_openlca_results.py`](../scripts/compare_openlca_results.py) and unit tests in [`tests/test_compare_openlca_results.py`](../tests/test_compare_openlca_results.py).
- **Pending manual step:** openLCA 2.x is not installed in this environment; all `openlca_value` cells remain intentionally blank (`PENDING`) in `paper/openlca_exports/expected_results.csv` and `docs/openlca_benchmark.md`.

### Task 5: Strengthened Brightway Cross-Check (`scripts/crosscheck_brightway.py`)
- Updated `scripts/crosscheck_brightway.py` with a `"How to read this table"` docstring, explicit `Tol` column, `(not installed)` vs `n/a (no Brightway equivalent)` distinction (Monte Carlo row 6), live `bw2calc` cross-check for allocation Cases 3a/3b/3c labeled `"Brightway with pre-computed allocation factors"`, and `--markdown` / `--write-markdown` output options.

### Task 6: Documentation Drift & Brand Consistency
- Audited `docs/lca_agent_spec.md`: updated status from `Proposed` to `Implemented`, replaced `[NEW]` items in Sections 6.1 and 12 with verified `[DONE]` / `[DONE — consolidated in llm.py]` / `[OPEN]` notes matching actual files in `src/ecolens/agent/` and `frontend/src/features/agent/`.
- Aligned `docs/levels.md`, `README.md` (`docs/` index listing all docs files + explicit `Limitations` points including generic starter data, no bundled proprietary DBs, global-average midpoint defaults for local impacts, relative potential impacts, and non-automatic ISO compliance), and `WhyEcoLensPage.tsx` / `comparisonData.ts` (`checked: "Dec 18, 2026"`).
- Normalized all remaining `"ECO Lens"` strings to `"EcoLens"` across tracked source (`desktop/main.js`, `frontend/src/**`, `public/*.html`, `public/*/*.html`, `src/ecolens/agent/grounding.py`, `tests/test_agent_p5_gate_multihop.py`) and regenerated `public/app-dist/`.

### Task 7: Paper Scaffolding (`paper/`)
- Created [`paper/README.md`](../paper/README.md), [`paper/paper.md`](../paper/paper.md) (JOSS-style skeleton with `TODO` markers and `# AI usage disclosure` section), and [`paper/paper.bib`](../paper/paper.bib) (with `note = {UNVERIFIED: ...}` on paywalled full-text citation entries per Task 1).
- Added `make paper-tables` target in `Makefile` to regenerate [`paper/results/benchmark_table.md`](../paper/results/benchmark_table.md) and `paper/openlca_exports/` cleanly without hand-typed numbers.

---

## Verification Commands & Results (Run After Final Edits)

| Command | Result |
|---|---|
| `npm --prefix frontend ci && npm --prefix frontend run typecheck && npm --prefix frontend run build` | Passed (`tsc --noEmit` + Vite build in `1.71s`; 0 npm vulnerabilities) |
| `make paper-tables` | Passed; regenerated `paper/results/benchmark_table.md` (`bw2calc + analytical/NumPy`) and `paper/openlca_exports/` (6 zips + `expected_results.csv`) |
| `make reproduce` (`compileall`, `benchmark_openlca.py`, `crosscheck_brightway.py --require-brightway`, `pytest --cov=ecolens`) | Passed; **`134 passed, 3 skipped`** in `196.29s`, **`82%`** total Python coverage (`10,290` stmts, `1,833` missed); all 8 `crosscheck_brightway.py` cases `PASS` (`bw2calc` 3.1.0 live); local BAFU workbook suite skipped cleanly |
| `find public/js -name '*.js' -print0 \| xargs -0 -n1 node --check` | Passed |
| `npm --prefix desktop run check` | Passed |
| `.venv/bin/python -m pytest tests/test_ui_browser.py -v` | Passed; **`8 passed in 9.75s`** |
| `git grep -n "ECO Lens" -- ':!public/app-dist'` | `0` matches |
| `git grep -n '"data_status"' data/templates` | All 6 templates report `"data_status": "derived"` |
| `python -c` version parity (`pyproject.toml`, `CITATION.cff`, `ecolens` package metadata) | All report `2.0.2` |
| `git diff --stat src/ecolens/engine/solver.py src/ecolens/engine/matrices.py` | Empty (calculation core untouched) |

---

## Git History Reference (Out of Scope — Not Modified)

Historical commits previously touching `data/packs/*.sqlite.gz` (for owner review prior to any future history cleanup or archival):
- `52f911ee7be7cc832946c9782a352d59504b2adf` (`2026-12-04`): added `data/packs/indorama_pack.sqlite.gz` (`8,412,596` bytes)
- `1f0d68068a7b4cabbf0ab7e77a16d59f1902b798` (`2026-12-06`): removed `data/packs/indorama_pack.sqlite.gz`
- `b478b4aeb138826fac80f23df5bcbf0d48c9b000` (`2026-12-08`): added `data/packs/ecolens_pack.sqlite.gz` (`8,412,606` bytes)
- `494f7239e360fbf3f2a4396ec0d64bfd54e3ddf4` (`2026-12-09`): updated `data/packs/ecolens_pack.sqlite.gz` (`54,788,687` bytes)
- `6bc0f4956ae9f80bbffc7713e5887d45400755f3` (`2026-12-09`): removed `data/packs/ecolens_pack.sqlite.gz`

---

## Final Checklist

- [x] Task 1: `docs/citation_audit.md` written; unverifiable sources and `Dhal` → `Dhar` fix recorded
- [x] Task 2: `data_status` labels honest (`derived` across templates); tests and frontend updated
- [x] Task 3: `.coverage` gitignored & untracked (`--cached`), versions aligned to `2.0.2`, `THIRD_PARTY_NOTICES.md` and `docs/assets_licences.md` written
- [x] Task 4: openLCA steps, export script, and comparison script added; `openlca_value` left blank (`PENDING`)
- [x] Task 5: Brightway cross-check clarified (`n/a (no Brightway equivalent)` vs `(not installed)`) and allocation cross-checked in Brightway
- [x] Task 6: Docs consistent, `"ECO Lens"` normalized to `"EcoLens"`, comparison page sourced and updated
- [x] Task 7: `paper/` scaffolding and `make paper-tables` target created
- [x] `python -m pytest -q --ignore=tests/test_ui_browser.py` (`make reproduce`) green (`134 passed, 3 skipped`)
- [x] `python scripts/crosscheck_brightway.py --require-brightway` green (`8/8 PASS`)
- [x] Nothing committed, pushed, or tagged
