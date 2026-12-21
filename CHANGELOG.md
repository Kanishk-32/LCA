# Changelog

All notable changes to EcoLens are documented in this file.

## [Unreleased]

### Added & Improved (Candidate for `v2.1.0` / `v2.0.3` once owner licensing/release gates close)
- **Workspace Studio Canvas & Redesign (Phase 3a):** Petri-net / Process Model studio canvas with top single-row toolbar, functional `[ Sankey | Process Model ]` switch, orthogonal rounded-elbow connectors (`r = 12px`), concentric ring input/output/waste places, dynamic emission cloud counts, single-row Legend strip, fixed `granular_urea_boundaries` containment + auto-refitting boundaries in `autoLayoutDiagram()`, 4-tab table-based `NodeInspector` (`Spec | I/O | Quality | Balance`), and collapsible 5-tab `BottomWorkbench` with live Process Overview donut chart.
- **Categorized Flow Library:** Refactored `LibrarySidebar.tsx` with Flow Types legend, compartment-grouped Flow Library (`Materials`, `Energy carriers`, `Emissions to air/water/soil`, `Waste`), and `Process · Flows · Layouts` headers.
- **Fertilizer Mastery Pipeline (Phases 1–3):** Added pure deterministic `src/ecolens/engine/fertilizer_physics.py` (urea/HNO₃/AN/CAN/DAP/NPK stoichiometry, linear NPK carrier solver, IPCC 2019 Vol. 4 Ch. 11 field emissions, nutrient/ha KPIs), expanded `flows_agent.csv` (+16 flows) and `background_lci.csv` (+12 factors), nutrient FU & 8-route intent classification in `intent.py`, scope/param-conditioned playbook assembly in `schemas.py` & `builder.py`, 3 composable playbooks (`fertilizer_nitrogen`, `fertilizer_phosphate_potash_npk`, `fertilizer_organic_bio`), fertilizer QA checks (`G-FERT-HYDROLYSIS`, `G-FERT-TRADEOFF`), and `tests/test_fertilizer_pipeline.py`.
- **BAFU Cleanup Plan:** Added non-destructive decision matrix and pre-Zenodo migration plan in `docs/bafu_cleanup_plan.md`.
- **Data & Security Fixes (`5639b76`):** Carbon-balanced urea templates, `normal_m3` ideal-gas conversion, `cradle_to_cradle` closed-loop handling, `acidification_cml.csv` SOx fix (`1.2 → 1.0`), `agent_defaults.csv`, `url_safety.py` SSRF guard, and `x-goog-api-key` Gemini header.

## [2.0.2] - 2026-12-18

### Changed & Added
- Switched repository license to OSI-approved **Apache License 2.0 (`Apache-2.0`)** across `LICENSE`, `pyproject.toml`, `desktop/`, `frontend/`, `README.md`, and `docs/`.
- Added `scripts/crosscheck_brightway.py` (with `--require-brightway`) and `tests/test_crosscheck_brightway.py` verifying urea chain, closed-loop carbamate recycling, multi-output refinery allocation (mass/energy/economic), avoided-burden negative scaling credits, SI unit/Scope 1+2+3 additivity, and Monte Carlo convergence against closed-form analytical solutions, independent NumPy matrix solves, and live `bw2calc.LCA` (`[verify]` optional extra; wired into `.github/workflows/ci.yml`).
- Added pinned `requirements.lock`, `make reproduce` and `make coverage` targets (`pytest-cov`), and upgraded all remaining synthetic templates (`ammonia_urea`, `bakery`, `packaging`, `urea_cradle_to_grave`) to literature / IPCC / FEFCO adapted inventories (`data_status: "derived"`; paywalled tables await owner full-text verification — see `docs/citation_audit.md`).
- Added `CITATION.cff`, `CONTRIBUTING.md`, `CHANGELOG.md`, and updated `docs/data_sources.md` (documenting `solar_pv_india_2024.json`, 2025 OWID/Ember grids, live/custom grid overrides, and all 6 published templates), `docs/levels.md`, `docs/lca_agent_spec.md`, and `README.md`.

## [2.0.1] - 2026-12-17

### Added & Improved
- ISO 14040/14044 Solar PV audit rules (`audits.py`), multi-region grid factors (`2025` OWID/Ember + `BAFU-2026`), custom grid intensity override (`custom_grid_co2_per_mwh`), `/api/library/grid-live`, `pv_yield.py`, `freight.py`, and 15-section ISO report structure.
- Removed hardcoded fallback emission assumptions so uncharacterized/missing data triggers explicit audit warnings instead of silent defaults.
- Fact-checked and condensed `/why-ecolens.html` comparison page (`comparisonData.ts`, `WhyEcoLensPage.tsx`) with explicit tool documentation URLs and retrieval dates.

## [2.0.0] - 2026-12-17

### Added & Improved
- Redesigned React 19 + TypeScript + Tailwind CSS v4 + Motion landing page and supporting pages (`/product/`, `/how-it-works/`, `/use-cases/`, `/structures/`, `/examples/`, `/methodology/`, `/learn/`, `/desktop/`, `/why-ecolens.html`).
- Interactive WebGL revolving Earth horizon hero (Canopy Night dark & daylight themes), Product Anatomy Explorer, Industry Use Cases showcase, Minimal Leaf Pointer front-page cursor (auto-reverting on `/app.html` workspace canvas), and desktop app version bump to `2.0.0`.

## [0.1.3] - 2026-12-14

### Fixed
- Fixed macOS `SHA256SUMS-mac.txt` release artifact generation under `bash -e` using `nullglob`.

## [0.1.2] - 2026-12-13

### Added & Fixed
- Upgraded 4-layer LCA Planning Agent (`intent gate`, `multi-hop DB planner`, `BOM synthesis`, `no_database` mode), fixed unit scaling edge cases, polished workspace UI, and improved Windows NSIS installer workflow with `asInvoker` execution level and `SHA256SUMS-win.txt`.

## [0.1.1] - 2026-12-12

### Added
- Initial Electron desktop packaging for macOS (`.dmg`) and Windows (`win-x64.exe`) with PyInstaller backend bundling and GitHub Actions release automation.
