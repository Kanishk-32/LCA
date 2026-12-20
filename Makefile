.PHONY: install install-verify dev dev-api dev-ui test coverage reproduce reproduce-compat paper-tables db-status pack import-parameters oneclicklca iapp

PYTHON := $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)

install:
	$(PYTHON) -m pip install -e ".[dev]"

install-verify:
	$(PYTHON) -m pip install -e ".[dev,verify]"

dev:
	$(PYTHON) -m uvicorn api.index:app --reload --port 8000

dev-api:
	$(PYTHON) -m uvicorn api.index:app --reload --port 8000

dev-ui:
	cd public && python3 -m http.server 3000

test:
	$(PYTHON) -m pytest -q --ignore=tests/test_ui_browser.py -m "not slow"

coverage:
	$(PYTHON) -m pytest -q --ignore=tests/test_ui_browser.py --cov=ecolens --cov-report=term-missing

reproduce:
	$(PYTHON) -m compileall -q src/ecolens api scripts
	$(PYTHON) scripts/check_versions.py
	$(PYTHON) scripts/benchmark_openlca.py
	$(PYTHON) scripts/crosscheck_brightway.py --require-brightway --include-large
	$(PYTHON) -m pytest -q --ignore=tests/test_ui_browser.py --cov=ecolens --cov-report=term-missing

reproduce-compat:
	@echo "Checking oldest supported bw2calc (2.0.2) and active environment..."
	$(PYTHON) -m venv /tmp/ecolens_bw2_compat
	/tmp/ecolens_bw2_compat/bin/pip install -q --upgrade pip setuptools
	/tmp/ecolens_bw2_compat/bin/pip install -q -e . "bw2calc==2.0.2" bw_processing numpy pint fastapi pydantic
	/tmp/ecolens_bw2_compat/bin/python scripts/crosscheck_brightway.py --require-brightway
	rm -rf /tmp/ecolens_bw2_compat
	$(PYTHON) scripts/crosscheck_brightway.py --require-brightway

paper-tables:
	$(PYTHON) scripts/crosscheck_brightway.py --require-brightway --include-large --write-markdown paper/results/benchmark_table.md
	$(PYTHON) scripts/export_for_openlca.py --out-dir paper/openlca_exports

db-status:
	$(PYTHON) scripts/db_status.py

pack:
	$(PYTHON) -m ecolens.databases.pack_builder

# Usage: make import-parameters PARAMS=params.csv PROJECT=project.json
import-parameters:
	$(PYTHON) scripts/import_parameters.py "$(PARAMS)" "$(PROJECT)" --calculate

# Usage: make oneclicklca EXPORT=/path/to/OneClickLCA_Export.csv
oneclicklca:
	$(PYTHON) scripts/import_oneclicklca.py "$(EXPORT)" -o data/external/oneclicklca

# Usage: make iapp SOURCE=data/external/LCA-Database
iapp:
	$(PYTHON) scripts/import_printed_electronics.py "$(or $(SOURCE),data/external/LCA-Database)"
