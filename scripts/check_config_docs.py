"""Check that every ECOLENS_* environment variable the code reads is documented.

``docs/configuration.md`` is the operator-facing list; a variable that is read in
code but missing there is invisible to whoever deploys the app. This script
fails when the two drift apart in either direction.

Usage:
    python scripts/check_config_docs.py
"""

from __future__ import annotations

import argparse
from pathlib import Path
import re
from typing import Iterable

_ROOT = Path(__file__).resolve().parents[1]
_DOCS = _ROOT / "docs" / "configuration.md"
_SCAN_DIRS = ("src", "api", "scripts", "desktop")
_PATTERN = re.compile(r"\b(ECOLENS_[A-Z0-9_]+)\b")
# Read only by CI or the packaging scripts, not by the application config.
_EXEMPT = frozenset({"ECOLENS_AGENT_API_KEY"})
# Present in the shell/CI environment rather than the app.
_ALWAYS_DOCUMENTED = frozenset({"ECOLENS_AGENT_API_KEY"})


def _code_variables(dirs: Iterable[str]) -> dict[str, set[str]]:
    """Map each ECOLENS_* name found in code to the files that mention it."""
    found: dict[str, set[str]] = {}
    for directory in dirs:
        root = _ROOT / directory
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if path.suffix not in {".py", ".js", ".ts", ".tsx", ".json", ".yml", ".yaml"}:
                continue
            if "node_modules" in path.parts or "app-dist" in path.parts:
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for name in _PATTERN.findall(text):
                found.setdefault(name, set()).add(str(path.relative_to(_ROOT)))
    return found


def _documented_variables() -> set[str]:
    if not _DOCS.exists():
        raise SystemExit(f"missing {_DOCS.relative_to(_ROOT)}")
    return set(_PATTERN.findall(_DOCS.read_text(encoding="utf-8")))


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(list(argv) if argv is not None else None)

    in_code = _code_variables(_SCAN_DIRS)
    documented = _documented_variables()

    missing = sorted(name for name in in_code if name not in documented and name not in _ALWAYS_DOCUMENTED)
    stale = sorted(name for name in documented if name not in in_code and name not in _EXEMPT)

    if missing:
        print("Undocumented environment variables (add them to docs/configuration.md):")
        for name in missing:
            where = ", ".join(sorted(in_code[name])[:3])
            print(f"  {name}  ({where})")
    if stale:
        print("Documented but never read (remove or fix the docs):")
        for name in stale:
            print(f"  {name}")
    if not args.quiet and not missing and not stale:
        print(f"configuration docs cover all {len(in_code)} ECOLENS_* variables")
    return 1 if (missing or stale) else 0


if __name__ == "__main__":
    raise SystemExit(main())
