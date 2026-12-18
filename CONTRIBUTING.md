# Contributing to EcoLens

Thank you for contributing to EcoLens! This repository is licensed under the [Apache License 2.0](LICENSE) (`Apache-2.0`). By submitting a pull request or patch, you agree to license your contributions under `Apache-2.0`.

## Development Setup

```bash
git clone https://github.com/Kanishk-32/LCA.git
cd LCA

python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

If you edit anything inside `frontend/` (`React 19`, `TypeScript`, `Tailwind CSS v4`):

```bash
cd frontend
npm ci
npm run typecheck && npm run build
```

## Engineering Rules & Verification

1. **Preserve Deterministic Matrix Math:** Keep LCA linear algebra isolated in `src/ecolens/engine/` (`matrices.py`, `solver.py`, `contributions.py`, `uncertainty.py`). Agent features and UI views must construct valid `ProjectDiagram` inputs and read solver outputs rather than duplicating calculation math.
2. **Never Silently Drop Units or Zero-Scored Flows:** Physical units must convert through `pint` (`src/ecolens/units/`); dimension mismatches must raise explicit validation/build errors, and uncharacterized emissions must appear in `/api/missing-factors` and cap confidence grades.
3. **Zero-Key Offline Resilience:** Changes to `src/ecolens/agent/` must continue passing tests with `ECOLENS_AGENT_PROVIDER=none` (no external LLM API key) and strict `data_mode="no_database"` isolation.
4. **No Proprietary Database Redistributions:** Never commit licensed LCI databases (`data/databases/`), generated packs (`data/packs/`), or compiled binaries (`desktop/dist/`, `desktop/backend-dist/`) to Git.

## Required Checks Before Opening a PR

```bash
# 1. Python compilation & unit/API test suite
python -m compileall -q src/ecolens api scripts
.venv/bin/python -m pytest -q --ignore=tests/test_ui_browser.py

# 2. Cross-tool & reference mathematical verification
.venv/bin/python scripts/benchmark_openlca.py
.venv/bin/python scripts/crosscheck_brightway.py

# 3. Frontend syntax, TypeScript & Vite production bundle
find public/js -name '*.js' -print0 | xargs -0 -n1 node --check
npm --prefix frontend run typecheck && npm --prefix frontend run build

# 4. End-to-end headless browser tests (requires local Chrome/Chromium)
.venv/bin/python -m pytest tests/test_ui_browser.py -v
```

## Dataset & Documentation Guidelines

- Label any new templates with explicit `project.data_status` (`structural`, `synthetic`, or `published`) and flow `source` / `data_type` provenance.
- Cite primary literature DOIs, versions, and retrieval dates when adding public grid factors, characterization tables, or software comparison notes.
