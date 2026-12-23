# Changelog

All notable changes to EcoLens are documented in this file.

## [Unreleased]

### Production hardening (Round 4) — see `docs/fix_report_round4.md`

**Security and abuse protection**
- **Hosted mode (`ECOLENS_HOSTED_MODE=1`)** — a public deployment now refuses database upload, remote download and custom process create/delete with `403`, because those write to a process-wide store every visitor shares. Local and desktop runs keep the full feature set. Read and calculate routes are unaffected.
- **Redirect-safe, DNS-pinned downloads** — `url_safety.download_public_archive()` follows redirects by hand (max 3 hops), re-validates every hop, and connects to the exact IP that passed validation, so a redirect or a rebinding DNS answer cannot reach loopback, a private address, or `169.254.169.254`. The deployment-pack loader uses the same path.
- **Request bounds** — 5 MB body cap (`ECOLENS_MAX_REQUEST_BODY_MB`, HTTP 413), diagram caps (5,000 nodes / 25,000 edges, 422), Monte Carlo and sensitivity ceilings enforced with clear messages.
- **CORS** — same-origin by default; `*` only with `ECOLENS_ENV=development`; explicit list through `ECOLENS_CORS_ORIGINS`.
- **Security headers** — CSP, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`, `X-Frame-Options` on every response.
- **Rate limiting** — per-client limits on calculation and agent routes, on by default in hosted mode. The in-memory counter is per instance; `ecolens.api.limits.set_rate_limiter()` is the hook for a shared store.
- **Agent budget and kill switch** — `ECOLENS_AGENT_ENABLED=0` disables `/api/agent/*`; `ECOLENS_AGENT_DAILY_LIMIT` caps requests per UTC day (finite by default when hosted). The hosted default remains no-LLM.

**Operations**
- `Dockerfile` (multi-stage, non-root, health check) and `docker-compose.yml`; a CI job builds the image and smoke-tests `/api/health`, `/api/ready`, the hosted-mode `403`, and the security headers.
- `/api/ready` (data directory, templates, methods) alongside `/api/health`.
- One JSON access-log line per request with `X-Request-ID`, status and duration; optional Sentry via `SENTRY_DSN`.
- `docs/configuration.md` lists all 73 `ECOLENS_*` variables, checked against the code by `scripts/check_config_docs.py`; `docs/RUNBOOK.md` covers deploy, rollback, logs, key rotation, disabling the agent and abuse response.

**Engineering quality**
- `ruff` and `mypy` (clean on `ecolens.engine` + `ecolens.api`) with `scripts/check_quality.py`, which fails only on findings beyond the recorded baseline in `ci/`; `pre-commit`, Dependabot for pip/npm/actions, `pip-audit` and `npm audit` in CI, and a coverage floor of 80%.
- `SECURITY.md`, `CODE_OF_CONDUCT.md`, issue and pull-request templates.
- Vitest unit tests (store, formatting, data status) and a Playwright end-to-end test (template → calculate → result → export → re-import), both wired into CI.

**Scientific and data**
- **Compound NPK now carries its field N pathway.** The playbook gained direct + indirect N₂O, NH₃ and nitrate edges driven by the grade's 15% N through `field_emission_parameters`. NPK 15-15-15 cradle-to-grave moves from **851.9 to 1,761.5 kg CO2e/t** (+909.7, i.e. 3.332 kg N₂O/t × 273). Cradle-to-gate is unchanged at 851.9.
- **Data-status badges** — the edge inspector and the results header now label `assumption`/`placeholder` values "Screening-grade", and the results panel counts how many exchanges rest on them.
- The stale website string "8 archetypes, 3 playbooks" is corrected to **6 playbooks** and `public/app-dist/` is rebuilt.

**Performance measurement (solver untouched)**
- `scripts/benchmark_scale.py` measures seeded systems at 1,000 / 5,000 / 10,000 / 50,000 processes against SciPy sparse, NumPy dense and `bw2calc`; results in `paper/results/scale_table.md`. All engines agree to 1e-15, but EcoLens takes **12.4 s at 5,000 processes where the sparse solve takes 0.004 s**, and the dense matrix needs 20 GB at 50,000. `docs/perf_proposal.md` proposes a sparse solve; `solver.py` and `matrices.py` are unchanged pending the owner's decision.

**Project files**
- Saved projects now carry `schema_version` (1) with a migration registry; older files upgrade on load, and a file from a newer release fails with an explanation instead of silently dropping fields.

**Round 3 number changes (recorded here as promised in the Round 3 report)**
- Urea cradle-to-grave **3,523 → 4,509 kg CO2e/t** (the field stage was `"grave"` and was being classified as waste treatment, so the factory burden dropped to scaling 0; it is now `"use"`).
- NPK **0.0 → 851.9 kg CO2e/t** (the same stage fix; the NPK cradle-to-grave path had been solving at zero).
- Organic biofertilizer **126.4 → 169.8 kg CO2e/t**.

### Added & Improved (previous rounds; awaiting the owner's release gates)
- **Workspace Studio Canvas & Redesign (Phase 3a):** Petri-net / Process Model studio canvas with top single-row toolbar, functional `[ Sankey | Process Model ]` switch, orthogonal rounded-elbow connectors (`r = 12px`), concentric ring input/output/waste places, dynamic emission cloud counts, single-row Legend strip, fixed `granular_urea_boundaries` containment + auto-refitting boundaries in `autoLayoutDiagram()`, 4-tab table-based `NodeInspector` (`Spec | I/O | Quality | Balance`), and collapsible 5-tab `BottomWorkbench` with live Process Overview donut chart.
- **Categorized Flow Library:** Refactored `LibrarySidebar.tsx` with Flow Types legend, compartment-grouped Flow Library (`Materials`, `Energy carriers`, `Emissions to air/water/soil`, `Waste`), and `Process · Flows · Layouts` headers.
- **Fertilizer Mastery Pipeline (Phases 1–3):** Added pure deterministic `src/ecolens/engine/fertilizer_physics.py` (urea/HNO₃/AN/CAN/DAP/NPK stoichiometry, linear NPK carrier solver, IPCC 2019 Vol. 4 Ch. 11 field emissions, nutrient/ha KPIs), expanded `flows_agent.csv` (+16 flows) and `background_lci.csv` (+12 factors), nutrient FU & 8-route intent classification in `intent.py`, scope/param-conditioned playbook assembly in `schemas.py` & `builder.py`, 3 composable playbooks (`fertilizer_nitrogen`, `fertilizer_phosphate_potash_npk`, `fertilizer_organic_bio`), fertilizer QA checks (`G-FERT-HYDROLYSIS`, `G-FERT-TRADEOFF`), and `tests/test_fertilizer_pipeline.py`.
- **BAFU Cleanup Plan:** Added non-destructive decision matrix and pre-Zenodo migration plan in `docs/bafu_cleanup_plan.md`.
- **Data & Security Fixes (`5639b76`):** Carbon-balanced urea templates, `normal_m3` ideal-gas conversion, `cradle_to_cradle` closed-loop handling, `acidification_cml.csv` SOx fix (`1.2 → 1.0`), `agent_defaults.csv`, `url_safety.py` SSRF guard, and `x-goog-api-key` Gemini header.

### Fixed (Round 3 fertilizer audit — see `docs/fix_report_fertilizer.md`)
- **Phosphate runoff was 2× low:** `95/142 = 0.6690` (the P/P₂O₅ ratio) replaced by `PO4_PER_P2O5 = 2 × 94.971 / 141.944 = 1.3381` kg PO₄/kg P₂O₅; NPK playbook `FIELD_P_RUNOFF_KG_PER_T` `1.5053 → 3.0108`.
- **AN/CAN ammonia demand doubled:** `AN_NH3_PER_T` `0.213 → 0.4367` t NH₃/t AN by adding the upstream Ostwald HNO₃ feed (`0.2240`) to neutralization (`0.2128`); CAN scales to `0.3419`.
- **NPK carrier solver:** added urea/AN/DAP/MAP/TSP/MOP carriers with DAP→TSP (or joint DAP+MAP) phosphate top-up for grades such as `12-32-16`, exact nutrient closure, and a rejection message that reports the carrier mass (`40-40-40 → 2,065.5 kg/t > 1,000 kg/t`); `5-46-0` is now formable (DAP + TSP) instead of rejected.
- **No silent fallbacks:** strict `climate_zone` / `fertilizer_form` / `inhibitor_mode` validation with explicit alias maps and `FertilizerAliasWarning`; `intent.py` reports a canonical `fertilizer_form` or `None`.
- **IPCC 2019 alignment:** climate-dependent `EF4` (0.010 / 0.014 wet / 0.005 dry), `FracGASF` split by form (urea 0.15, AN 0.05, ammonium 0.08, nitrate 0.01, organic 0.21), molar-mass N→species conversions, an irrigated-dry `frac_leach_override`, and a `derived`/`literature`/`assumption`/`placeholder` label on every factor (`IPCC_FACTOR_PROVENANCE`).
- **Field emissions now come from the physics module, not the JSON:** `resolve_session_parameters` overwrites every field-emission parameter the active fertilizer playbook declares (`field_emission_parameters()`), so a diagram can no longer carry hand-copied IPCC values; the playbook numbers are documented defaults only.
- **Indirect N2O was missing from every fertilizer diagram:** the field `n2o` edge carried direct N2O alone (7.2264 kg/t urea); it now sums direct EF1 + indirect EF4 (volatilization) + indirect EF5 (leaching) = 10.2182 kg/t, and the organic stage gains a `DIGESTATE_N_KG_PER_T` parameter instead of a hardcoded 20 kg N/t.
- **Cradle-to-grave fertilizer runs dropped their entire factory burden:** field stages were marked `stage: "grave"`, which `is_waste_treatment_edge()` classifies as waste treatment, so the granulation/urea plant solved at scaling 0 (urea cradle-to-grave reported 3,522.9 kg CO2e/t — field emissions only). Field application is a use phase and is now `stage: "use"`: urea reads **4,508.7 kg CO2e/t** (985.8 factory + 3,522.9 field) with zero zero-scaled steps.
- **Regression coverage:** new `tests/test_fertilizer_golden.py` (7 locked IPCC golden values, rel. tol `5e-4`) and 20 further cases in `tests/test_fertilizer_pipeline.py` (34 in total: solver property test over 200 seeded grades, carrier-spec fractions, alias/strictness, unset/negative inputs, playbook ↔ engine parity, diagram ↔ engine wiring); `PlaybookParameter.data_status` labels added across the three fertilizer playbooks.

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
