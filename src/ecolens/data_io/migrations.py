"""Project-file schema versions and the migrations that upgrade them.

A saved project is JSON with a ``schema_version`` field. Version 1 is the format
shipped from 2.0 onwards; every later breaking change to the diagram structure
adds a migration here and bumps :data:`CURRENT_SCHEMA_VERSION`.

The upgrade runs before Pydantic validates a diagram, so a project saved by an
older release opens in a newer one without the user editing the file, while a
file written by a *newer* release fails with an explanation instead of silently
losing fields it does not understand.
"""

from __future__ import annotations

from typing import Any, Callable, Mapping

CURRENT_SCHEMA_VERSION = 1

SCHEMA_VERSION_KEY = "schema_version"

#: ``version -> function`` upgrading a raw project dict from ``version`` to ``version + 1``.
ProjectMigration = Callable[[dict[str, Any]], dict[str, Any]]

MIGRATIONS: dict[int, ProjectMigration] = {}


class ProjectSchemaError(ValueError):
    """Raised when a project file's schema version cannot be upgraded."""


def project_schema_version(raw: Mapping[str, Any]) -> int:
    """Return the declared schema version of a raw project dict (default 1)."""
    value = raw.get(SCHEMA_VERSION_KEY, 1)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ProjectSchemaError(
            f"Project '{SCHEMA_VERSION_KEY}' must be an integer, got {value!r}."
        )
    if value < 1:
        raise ProjectSchemaError(
            f"Project '{SCHEMA_VERSION_KEY}' must be 1 or greater, got {value}."
        )
    return value


def migrate_project(raw: dict[str, Any]) -> dict[str, Any]:
    """Upgrade a raw project dict to :data:`CURRENT_SCHEMA_VERSION`.

    A project with no ``schema_version`` is treated as version 1, which is the
    format every release so far has written.
    """
    if not isinstance(raw, dict):
        return raw
    version = project_schema_version(raw)
    if version > CURRENT_SCHEMA_VERSION:
        raise ProjectSchemaError(
            f"This project was saved by a newer EcoLens release (schema version {version}); "
            f"this build supports up to version {CURRENT_SCHEMA_VERSION}. "
            "Update EcoLens to open it."
        )
    data = dict(raw)
    while version < CURRENT_SCHEMA_VERSION:
        migration = MIGRATIONS.get(version)
        if migration is None:
            raise ProjectSchemaError(
                f"No migration registered from project schema version {version} to {version + 1}."
            )
        data = migration(data)
        version += 1
        data[SCHEMA_VERSION_KEY] = version
    data.setdefault(SCHEMA_VERSION_KEY, CURRENT_SCHEMA_VERSION)
    return data
