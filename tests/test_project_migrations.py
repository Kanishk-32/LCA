"""R4-7: project files carry a schema version, upgrade on load, and fail clearly when newer."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from api.index import app
from ecolens.data_io.migrations import (
    CURRENT_SCHEMA_VERSION,
    MIGRATIONS,
    ProjectSchemaError,
    migrate_project,
    project_schema_version,
)
from ecolens.data_io.project_schema import load_project_json, save_project_json
from ecolens.models import ProjectDiagram


def _minimal_project() -> dict:
    """A one-step project that validates: one process emitting to the environment."""
    return {
        "project": {
            "name": "Migration fixture",
            "functional_unit": {"node": "product_out", "amount": 1.0, "unit": "kg"},
            "method": "gwp100_ar6",
        },
        "nodes": [
            {"id": "plant", "type": "process", "name": "Plant"},
            {"id": "product_out", "type": "product", "name": "Product"},
            {"id": "env", "type": "environment", "name": "Environment"},
        ],
        "edges": [
            {
                "from": "plant",
                "to": "env",
                "flow": "co2_fossil",
                "kind": "emission",
                "amount": 1.0,
                "unit": "kg",
                "source": "Test fixture",
            },
            {
                "from": "plant",
                "to": "product_out",
                "flow": "finished_product",
                "kind": "material",
                "amount": 1.0,
                "unit": "kg",
                "source": "Test fixture",
            },
        ],
        "parameters": [],
    }


def test_current_version_is_one() -> None:
    assert CURRENT_SCHEMA_VERSION >= 1


def test_a_file_without_a_version_is_version_one() -> None:
    raw = _minimal_project()
    assert "schema_version" not in raw
    assert project_schema_version(raw) == 1
    migrated = migrate_project(raw)
    assert migrated["schema_version"] == 1


def test_loading_an_unversioned_project_stamps_the_current_version(tmp_path: Path) -> None:
    path = tmp_path / "legacy_project.json"
    path.write_text(json.dumps(_minimal_project()), encoding="utf-8")
    diagram = load_project_json(path)
    assert diagram.schema_version == CURRENT_SCHEMA_VERSION
    assert diagram.project.name == "Migration fixture"


def test_saving_and_loading_round_trips_the_version(tmp_path: Path) -> None:
    diagram = ProjectDiagram.model_validate(_minimal_project())
    path = tmp_path / "saved.json"
    save_project_json(diagram, path)
    assert json.loads(path.read_text(encoding="utf-8"))["schema_version"] == CURRENT_SCHEMA_VERSION
    assert load_project_json(path).schema_version == CURRENT_SCHEMA_VERSION


def test_a_newer_project_file_fails_with_an_explanation() -> None:
    raw = {**_minimal_project(), "schema_version": CURRENT_SCHEMA_VERSION + 1}
    with pytest.raises(ProjectSchemaError, match="newer EcoLens release"):
        migrate_project(raw)
    with pytest.raises(ValidationError, match="newer EcoLens release"):
        ProjectDiagram.model_validate(raw)


@pytest.mark.parametrize("bad", ["1", 0, -2, 1.5, True])
def test_a_non_integer_or_out_of_range_version_is_rejected(bad: object) -> None:
    with pytest.raises(ProjectSchemaError, match="schema_version"):
        project_schema_version({"schema_version": bad})


def test_a_registered_migration_upgrades_an_older_file(monkeypatch) -> None:
    """A version bump plus one migration entry is all a future format change needs."""

    def _rename_field(raw: dict) -> dict:
        project = dict(raw["project"])
        project["study_label"] = project.pop("name")
        return {**raw, "project": project}

    monkeypatch.setitem(MIGRATIONS, 1, _rename_field)
    monkeypatch.setattr("ecolens.data_io.migrations.CURRENT_SCHEMA_VERSION", 2)

    migrated = migrate_project({**_minimal_project(), "schema_version": 1})
    assert migrated["schema_version"] == 2
    assert migrated["project"]["study_label"] == "Migration fixture"
    assert "name" not in migrated["project"]


def test_a_missing_migration_is_reported_not_guessed(monkeypatch) -> None:
    monkeypatch.setattr("ecolens.data_io.migrations.CURRENT_SCHEMA_VERSION", 3)
    MIGRATIONS.pop(1, None)
    with pytest.raises(ProjectSchemaError, match="No migration registered"):
        migrate_project({**_minimal_project(), "schema_version": 1})


def test_the_api_accepts_an_old_project_and_returns_the_current_version() -> None:
    client = TestClient(app)
    response = client.post("/api/calculate", json=_minimal_project())
    assert response.status_code == 200
    assert response.json()["result"]["solution"]["total_impact"] == pytest.approx(1.0)
    # A diagram that already states its version is accepted unchanged.
    versioned = {**_minimal_project(), "schema_version": CURRENT_SCHEMA_VERSION}
    assert client.post("/api/check", json=versioned).status_code == 200


def test_the_api_rejects_a_project_from_a_newer_release() -> None:
    client = TestClient(app)
    response = client.post(
        "/api/check",
        json={**_minimal_project(), "schema_version": CURRENT_SCHEMA_VERSION + 5},
    )
    assert response.status_code == 422
    assert "newer EcoLens release" in json.dumps(response.json())
