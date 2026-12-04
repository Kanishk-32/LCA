from __future__ import annotations

import os
from pathlib import Path
from typing import Optional


def get_data_dir(data_dir: Optional[Path] = None) -> Path:
    """Resolve the data directory from argument, ECOLENS_DATA_DIR, package root, or CWD."""
    if data_dir is not None:
        return data_dir
    env_dir = os.environ.get("ECOLENS_DATA_DIR")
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

    return file_resolved.parents[3] / "data"
