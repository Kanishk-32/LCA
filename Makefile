.PHONY: install dev dev-api dev-ui

install:
	python3 -m pip install -r requirements.txt
	python3 -m pip install -e ".[dev]"

dev:
	.venv/bin/uvicorn api.index:app --reload --port 8000

dev-api:
	uvicorn api.index:app --reload --port 8000

dev-ui:
	cd public && python3 -m http.server 3000
