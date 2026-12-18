# EcoLens Research Paper Scaffolding

This directory holds reproducible tables, openLCA export fixtures, and the JOSS-style manuscript draft (`paper.md` + `paper.bib`).

## Regenerating Tables & Verification Artifacts

1. **Install pinned environment** (from repository root):
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.lock && pip install -e . --no-deps
   ```
2. **Reproduce full backend checks, live `bw2calc` cross-checks, and test coverage:**
   ```bash
   make reproduce
   ```
3. **Regenerate `paper/results/benchmark_table.md` and `paper/openlca_exports/`:**
   ```bash
   make paper-tables
   ```
   Never hand-edit numbers inside `paper/results/benchmark_table.md`; always regenerate it from `scripts/crosscheck_brightway.py`.
4. **Compare manual openLCA 2.x runs (once populated by the owner):**
   Follow [`docs/openlca_benchmark.md`](../docs/openlca_benchmark.md), enter values into `paper/openlca_exports/expected_results.csv`, and run:
   ```bash
   python scripts/compare_openlca_results.py --csv paper/openlca_exports/expected_results.csv --strict
   ```
