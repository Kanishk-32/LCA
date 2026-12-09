.PHONY: install dev dev-api dev-ui test db-status pack import-parameters oneclicklca iapp

PYTHON := $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)

install:
	$(PYTHON) -m pip install -e ".[dev]"

dev:
	$(PYTHON) -m uvicorn api.index:app --reload --port 8000

dev-api:
	$(PYTHON) -m uvicorn api.index:app --reload --port 8000

dev-ui:
	cd public && python3 -m http.server 3000

test:
	$(PYTHON) -m pytest -v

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
