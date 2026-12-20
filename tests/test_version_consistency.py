from __future__ import annotations

from pathlib import Path
import shutil

from scripts.check_versions import check_versions, main as check_versions_main


def test_repo_versions_agree() -> None:
    ok, versions, msg = check_versions()
    assert ok, f"Version mismatch: {msg} ({versions})"
    assert len(versions) >= 8


def test_version_check_fails_when_one_file_diverges(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    files = (
        "pyproject.toml",
        "CITATION.cff",
        "desktop/package.json",
        "frontend/package.json",
        "src/ecolens/config.py",
        "src/ecolens/provenance/stamp.py",
        "api/index.py",
    )
    root = Path(__file__).resolve().parents[1]
    for rel in files:
        dest = repo / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root / rel, dest)

    assert check_versions_main(["--root", str(repo)]) == 0

    # Deliberately mutate one version in the temporary copy
    fp = repo / "frontend" / "package.json"
    fp.write_text(fp.read_text(encoding="utf-8").replace('"2.0.2"', '"9.9.9"'), encoding="utf-8")
    ok, _versions, _msg = check_versions(repo)
    assert ok is False
    assert check_versions_main(["--root", str(repo)]) == 1
