"""Central runtime defaults that would otherwise be hardcoded in modules.

Every value here is chosen so that a deployment can override it with an
environment variable without editing source. The defaults keep the starter
project usable out of the box.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

_DEFAULT_GEO_PRIORITY = ("CH", "RER", "GLO", "DE")
_DEFAULT_DB_LICENSES = {"bafu_2026": "BAFU:2026 Terms of Use"}


def get_data_dir(data_dir: Optional[Path] = None) -> Path:
    """Resolve the data directory from argument, ECOLENS_DATA_DIR, package root, or CWD."""
    if data_dir is not None:
        return data_dir
    env_dir = _env("ECOLENS_DATA_DIR")
    if env_dir:
        return Path(env_dir)

    candidates: list[Path] = []
    file_resolved = Path(__file__).resolve()
    for parent in file_resolved.parents:
        candidates.append(parent / "data")
    cwd_resolved = Path.cwd().resolve()
    candidates.append(cwd_resolved / "data")
    for parent in cwd_resolved.parents:
        candidates.append(parent / "data")

    for candidate in candidates:
        if (candidate / "templates").exists() or (candidate / "starter").exists() or (candidate / "packs").exists():
            return candidate

    fallback_idx = min(2, len(file_resolved.parents) - 1)
    return file_resolved.parents[fallback_idx] / "data"


def _env(name: str) -> Optional[str]:
    """Return a stripped environment value, treating blank strings as unset."""
    value = os.environ.get(name)
    if value is None:
        return None
    value = value.strip()
    return value or None


def default_method_id() -> str:
    """LCIA method applied to new/imported projects."""
    return _env("ECOLENS_DEFAULT_METHOD") or "gwp100_ar6"


def default_scope_id() -> str:
    """Lifecycle boundary applied to new/imported projects."""
    return _env("ECOLENS_DEFAULT_SCOPE") or "cradle_to_gate"


def default_unit() -> str:
    """Functional-unit unit used when an import does not provide one."""
    return _env("ECOLENS_DEFAULT_UNIT") or "kg"


def default_grid_region() -> Optional[str]:
    """Configured grid region, or None to let the grid module pick from data."""
    return _env("ECOLENS_GRID_REGION")


def geo_priority() -> list[str]:
    """Geography preference used when choosing a provider process.

    Override with a comma-separated list, e.g.
    ``ECOLENS_GEO_PRIORITY=CH,RER,GLO,DE``.
    """
    raw = _env("ECOLENS_GEO_PRIORITY")
    if raw:
        items = [part.strip() for part in raw.split(",") if part.strip()]
        if items:
            return items
    return list(_DEFAULT_GEO_PRIORITY)


def ecospold_db_id() -> str:
    """Canonical database id assigned when indexing an EcoSpold v1 archive."""
    return _env("ECOLENS_ECOSPOLD_DB_ID") or "bafu_2026"


def database_license(db_id: str) -> Optional[str]:
    """Return the license label attached to imported database exchanges.

    Override or extend with ``ECOLENS_DB_LICENSES`` using
    ``db_id=Label;other_db=Other Label``.
    """
    mapping = dict(_DEFAULT_DB_LICENSES)
    raw = _env("ECOLENS_DB_LICENSES")
    if raw:
        for entry in raw.split(";"):
            if "=" not in entry:
                continue
            key, label = entry.split("=", 1)
            key = key.strip()
            label = label.strip()
            if key and label:
                mapping[key] = label
    return mapping.get(db_id)
