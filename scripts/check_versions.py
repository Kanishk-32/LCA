"""Check that declared application versions agree across Python, CFF, npm, config defaults, and git tag.

Usage:
    python scripts/check_versions.py [--root .]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Optional

_ROOT = Path(__file__).resolve().parents[1]


def latest_git_tag(root: Path = _ROOT) -> Optional[str]:
    """Return the newest v* git tag (read-only), or None if git/tags are unavailable."""
    try:
        proc = subprocess.run(
            ["git", "describe", "--tags", "--match", "v*", "--abbrev=0"],
            cwd=str(root),
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    tag = proc.stdout.strip()
    return tag if tag else None


def collect_versions(root: Path = _ROOT) -> dict[str, str]:
    """Read version strings from manifests, entrypoints, services, env example, and landing page."""
    versions: dict[str, str] = {}

    py_text = (root / "pyproject.toml").read_text(encoding="utf-8")
    m = re.search(r'^version\s*=\s*"([^"]+)"', py_text, re.MULTILINE)
    versions["pyproject.toml"] = m.group(1) if m else ""

    cff_text = (root / "CITATION.cff").read_text(encoding="utf-8")
    m = re.search(r'^version:\s*"?([^"\s]+)"?', cff_text, re.MULTILINE)
    versions["CITATION.cff"] = m.group(1) if m else ""

    dp = json.loads((root / "desktop" / "package.json").read_text(encoding="utf-8"))
    versions["desktop/package.json"] = str(dp.get("version") or "")

    fp = json.loads((root / "frontend" / "package.json").read_text(encoding="utf-8"))
    versions["frontend/package.json"] = str(fp.get("version") or "")

    cfg_text = (root / "src" / "ecolens" / "config.py").read_text(encoding="utf-8")
    dmg_m = re.search(r'EcoLens-([0-9]+\.[0-9]+\.[0-9]+)-arm64\.dmg', cfg_text)
    win_m = re.search(r'EcoLens-([0-9]+\.[0-9]+\.[0-9]+)-win-x64\.exe', cfg_text)
    versions["src/ecolens/config.py (dmg)"] = dmg_m.group(1) if dmg_m else ""
    versions["src/ecolens/config.py (win)"] = win_m.group(1) if win_m else ""

    api_text = (root / "api" / "index.py").read_text(encoding="utf-8")
    am = re.search(r'version="([^"]+)"', api_text)
    versions["api/index.py"] = am.group(1) if am else ""

    stamp_text = (root / "src" / "ecolens" / "provenance" / "stamp.py").read_text(encoding="utf-8")
    sm = re.search(r'return\s+"([0-9]+\.[0-9]+\.[0-9]+)"', stamp_text)
    versions["src/ecolens/provenance/stamp.py"] = sm.group(1) if sm else ""

    services_text = (root / "src" / "ecolens" / "api" / "services.py").read_text(encoding="utf-8")
    svm = re.search(r"stamp\.engine_version if stamp else '([0-9]+\.[0-9]+\.[0-9]+)'", services_text)
    versions["src/ecolens/api/services.py"] = svm.group(1) if svm else ""

    env_text = (root / ".env.example").read_text(encoding="utf-8")
    env_dmg_m = re.search(r'EcoLens-([0-9]+\.[0-9]+\.[0-9]+)-arm64\.dmg', env_text)
    env_win_m = re.search(r'EcoLens-([0-9]+\.[0-9]+\.[0-9]+)-win-x64\.exe', env_text)
    versions[".env.example (dmg)"] = env_dmg_m.group(1) if env_dmg_m else ""
    versions[".env.example (win)"] = env_win_m.group(1) if env_win_m else ""

    landing_text = (root / "frontend" / "src" / "features" / "landing" / "LandingPage.tsx").read_text(encoding="utf-8")
    lp_dmg_m = re.search(r'EcoLens-([0-9]+\.[0-9]+\.[0-9]+)-arm64\.dmg', landing_text)
    lp_win_m = re.search(r'EcoLens-([0-9]+\.[0-9]+\.[0-9]+)-win-x64\.exe', landing_text)
    versions["frontend/src/features/landing/LandingPage.tsx (dmg)"] = lp_dmg_m.group(1) if lp_dmg_m else ""
    versions["frontend/src/features/landing/LandingPage.tsx (win)"] = lp_win_m.group(1) if lp_win_m else ""

    return versions


def check_versions(root: Path = _ROOT, *, check_tag: bool = True) -> tuple[bool, dict[str, str], str]:
    versions = collect_versions(root)
    unique = {v for v in versions.values() if v}
    missing = [k for k, v in versions.items() if not v]
    if missing:
        return False, versions, f"Missing version in: {', '.join(missing)}"
    if len(unique) != 1:
        return False, versions, f"Version mismatch detected: {versions}"
    declared = next(iter(unique))
    if check_tag:
        tag = latest_git_tag(root)
        if tag is not None:
            norm_tag = tag.lstrip("v")
            if norm_tag != declared:
                return (
                    False,
                    versions,
                    f"Version mismatch against newest git tag: files declare '{declared}', tag is '{tag}'",
                )
    return True, versions, declared


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Verify consistent EcoLens versions across repo manifests.")
    parser.add_argument("--root", type=Path, default=_ROOT, help="Repository root path.")
    args = parser.parse_args(argv)
    ok, versions, msg = check_versions(args.root, check_tag=True)
    if not ok:
        print(f"ERROR: {msg}", file=sys.stderr)
        return 1
    tag = latest_git_tag(args.root)
    tag_note = f" (matches git tag '{tag}')" if tag is not None else " (note: no git tags found; tag check skipped)"
    print(f"OK: all {len(versions)} tracked version declarations match '{msg}'{tag_note}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
