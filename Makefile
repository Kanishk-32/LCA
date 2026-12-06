.PHONY: install dev dev-api dev-ui test

install:
	python3 -m pip install -r requirements.txt
	python3 -m pip install -e ".[dev]"

dev:
	.venv/bin/python -m uvicorn api.index:app --reload --port 8000

dev-api:
	.venv/bin/python -m uvicorn api.index:app --reload --port 8000

dev-ui:
	cd public && python3 -m http.server 3000

test:
	.venv/bin/python -m pytest -v
