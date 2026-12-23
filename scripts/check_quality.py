"""Fail on new lint or type-check findings, tolerating a recorded baseline.

The repository adopted ``ruff`` and ``mypy`` after the code was written, so the
first run has to accept what is already there. Rather than switching rules off
(which hides them forever), the current findings are recorded in
``ci/lint-baseline.txt`` and ``ci/mypy-baseline.txt`` as a count per
``path :: code`` pair. A pull request may remove findings freely; adding one
fails the gate, and the fix is either to fix it or to update the baseline in the
same commit so the change is visible in review.

Usage:
    python scripts/check_quality.py              # ruff + mypy against the baseline
    python scripts/check_quality.py --ruff       # ruff only
    python scripts/check_quality.py --update     # rewrite the baselines from the current run
"""

from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Iterable

_ROOT = Path(__file__).resolve().parents[1]
_RUFF_TARGETS = ("src", "api", "scripts")
_RUFF_BASELINE = _ROOT / "ci" / "lint-baseline.txt"
_MYPY_BASELINE = _ROOT / "ci" / "mypy-baseline.txt"
_MYPY_PATTERN = re.compile(r"^(?P<path>[^:]+):\d+: error: .*\[(?P<code>[a-z-]+)\]$")


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, cwd=str(_ROOT), capture_output=True, text=True, check=False)


def _ruff_findings() -> collections.Counter[tuple[str, str]]:
    """Return a counter of ``(path, rule)`` pairs from ruff's JSON output."""
    proc = _run([sys.executable, "-m", "ruff", "check", *_RUFF_TARGETS, "--output-format", "json"])
    if proc.returncode not in (0, 1):
        raise SystemExit(f"ruff failed to run:\n{proc.stderr}")
    try:
        findings = json.loads(proc.stdout or "[]")
    except json.JSONDecodeError as exc:  # pragma: no cover - defensive
        raise SystemExit(f"could not parse ruff output: {exc}") from exc
    counter: collections.Counter[tuple[str, str]] = collections.Counter()
    for item in findings:
        path = str(Path(item.get("filename", "")).resolve().relative_to(_ROOT))
        counter[(path, item.get("code") or "unknown")] += 1
    return counter


def _mypy_findings() -> collections.Counter[tuple[str, str]]:
    """Return a counter of ``(path, error-code)`` pairs from mypy's output."""
    proc = _run([sys.executable, "-m", "mypy", "--no-error-summary", "--show-error-codes"])
    if proc.returncode not in (0, 1):
        raise SystemExit(f"mypy failed to run:\n{proc.stderr}")
    counter: collections.Counter[tuple[str, str]] = collections.Counter()
    for line in proc.stdout.splitlines():
        match = _MYPY_PATTERN.match(line.strip())
        if not match:
            continue
        path = str(Path(match.group("path")).resolve().relative_to(_ROOT))
        counter[(path, match.group("code"))] += 1
    return counter


def _read_baseline(path: Path) -> collections.Counter[tuple[str, str]]:
    counter: collections.Counter[tuple[str, str]] = collections.Counter()
    if not path.exists():
        return counter
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split(None, 2)
        if len(parts) != 3:
            raise SystemExit(f"malformed baseline line in {path}: {line!r}")
        count, file_path, code = parts
        counter[(file_path, code)] = int(count)
    return counter


def _write_baseline(path: Path, counter: collections.Counter[tuple[str, str]], header: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [header, ""]
    for (file_path, code), count in sorted(counter.items()):
        lines.append(f"{count} {file_path} {code}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _report(name: str, current: collections.Counter[tuple[str, str]], baseline: Path) -> bool:
    """Compare a run against its baseline; print new findings and return True when clean."""
    known = _read_baseline(baseline)
    new: list[tuple[tuple[str, str], int]] = []
    for key, count in sorted(current.items()):
        if count > known.get(key, 0):
            new.append((key, count - known.get(key, 0)))
    fixed = sum(max(0, known.get(key, 0) - current.get(key, 0)) for key in known)
    if not new:
        suffix = f" ({fixed} baseline finding(s) fixed - run --update to tighten)" if fixed else ""
        print(f"{name}: no new findings{suffix}")
        return True
    print(f"{name}: {len(new)} new finding(s) beyond the baseline in {baseline.relative_to(_ROOT)}:")
    for (file_path, code), count in new:
        print(f"  +{count} {code} {file_path}")
    print("Fix them, or run `python scripts/check_quality.py --update` and commit the baseline change.")
    return False


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ruff", action="store_true", help="check ruff only")
    parser.add_argument("--mypy", action="store_true", help="check mypy only")
    parser.add_argument("--update", action="store_true", help="rewrite the baselines from this run")
    args = parser.parse_args(list(argv) if argv is not None else None)

    run_ruff = args.ruff or not (args.ruff or args.mypy)
    run_mypy = args.mypy or not (args.ruff or args.mypy)

    ok = True
    if run_ruff:
        findings = _ruff_findings()
        if args.update:
            _write_baseline(
                _RUFF_BASELINE,
                findings,
                "# Recorded ruff findings at the time the gate was introduced (Round 4).\n"
                "# Format: count path rule. New findings fail CI; see scripts/check_quality.py.",
            )
            print(f"ruff: baseline updated with {sum(findings.values())} finding(s)")
        else:
            ok = _report("ruff", findings, _RUFF_BASELINE) and ok

    if run_mypy:
        findings = _mypy_findings()
        if args.update:
            _write_baseline(
                _MYPY_BASELINE,
                findings,
                "# Recorded mypy findings at the time the gate was introduced (Round 4).\n"
                "# Format: count path error-code. New findings fail CI; see scripts/check_quality.py.",
            )
            print(f"mypy: baseline updated with {sum(findings.values())} finding(s)")
        else:
            ok = _report("mypy", findings, _MYPY_BASELINE) and ok

    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
