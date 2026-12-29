from __future__ import annotations

from pathlib import Path
import shutil

import pytest

from scripts import check_versions as cv


def test_repo_versions_agree() -> None:
    ok, versions, msg = cv.check_versions()
    assert ok, f"Version mismatch: {msg} ({versions})"
    assert len(versions) >= 13


def test_version_check_fails_when_one_file_diverges(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    files = (
        "pyproject.toml",
        "CITATION.cff",
        "desktop/package.json",
        "frontend/package.json",
        "src/ecolens/config.py",
        "src/ecolens/provenance/stamp.py",
        "src/ecolens/api/services.py",
        "api/index.py",
        ".env.example",
        "frontend/src/features/landing/LandingPage.tsx",
    )
    root = Path(__file__).resolve().parents[1]
    for rel in files:
        dest = repo / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root / rel, dest)

    assert cv.main(["--root", str(repo)]) == 0

    # Deliberately mutate one version in the temporary copy
    fp = repo / "frontend" / "package.json"
    fp.write_text(fp.read_text(encoding="utf-8").replace('"2.2.0"', '"9.9.9"'), encoding="utf-8")
    ok, _versions, _msg = cv.check_versions(repo)
    assert ok is False
    assert cv.main(["--root", str(repo)]) == 1


def test_version_check_fails_when_git_tag_diverges(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cv, "latest_git_tag", lambda _root=None: "v9.9.9")
    ok, _versions, msg = cv.check_versions()
    assert ok is False
    assert "v9.9.9" in msg
    assert cv.main([]) == 1


def test_version_check_skips_cleanly_when_no_tags(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(cv, "latest_git_tag", lambda _root=None: None)
    assert cv.main([]) == 0
    assert "tag check skipped" in capsys.readouterr().out
