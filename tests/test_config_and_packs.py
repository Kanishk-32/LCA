from __future__ import annotations

import re
from pathlib import Path

import pytest

from ecolens import config
from ecolens.databases.store import DatabaseStore
from ecolens.provenance import stamp as stamp_module


def test_runtime_defaults_are_env_overridable(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "ECOLENS_DEFAULT_METHOD",
        "ECOLENS_DEFAULT_SCOPE",
        "ECOLENS_DEFAULT_UNIT",
        "ECOLENS_GRID_REGION",
        "ECOLENS_GEO_PRIORITY",
        "ECOLENS_ECOSPOLD_DB_ID",
        "ECOLENS_DB_LICENSES",
    ):
        monkeypatch.delenv(name, raising=False)

    assert config.default_method_id() == "gwp100_ar6"
    assert config.default_scope_id() == "cradle_to_gate"
    assert config.default_unit() == "kg"
    assert config.default_grid_region() is None
    assert config.geo_priority() == ["CH", "RER", "GLO", "DE"]
    assert config.ecospold_db_id() == "bafu_2026"
    assert config.database_license("bafu_2026") == "BAFU:2026 Terms of Use"
    assert config.database_license("unknown") is None

    monkeypatch.setenv("ECOLENS_DEFAULT_METHOD", "ipcc_2021")
    monkeypatch.setenv("ECOLENS_DEFAULT_SCOPE", "cradle_to_grave")
    monkeypatch.setenv("ECOLENS_DEFAULT_UNIT", "t")
    monkeypatch.setenv("ECOLENS_GRID_REGION", "europe")
    monkeypatch.setenv("ECOLENS_GEO_PRIORITY", "US, DE ,")
    monkeypatch.setenv("ECOLENS_ECOSPOLD_DB_ID", "custom_db")
    monkeypatch.setenv("ECOLENS_DB_LICENSES", "custom_db=Custom License;other=Other")

    assert config.default_method_id() == "ipcc_2021"
    assert config.default_scope_id() == "cradle_to_grave"
    assert config.default_unit() == "t"
    assert config.default_grid_region() == "europe"
    assert config.geo_priority() == ["US", "DE"]
    assert config.ecospold_db_id() == "custom_db"
    assert config.database_license("custom_db") == "Custom License"
    assert config.database_license("other") == "Other"
    assert config.database_license("bafu_2026") == "BAFU:2026 Terms of Use"


def test_limits_and_physical_constants_are_env_overridable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in (
        "ECOLENS_MAX_UPLOAD_MB",
        "ECOLENS_MAX_DOWNLOAD_MB",
        "ECOLENS_DOWNLOAD_TIMEOUT_SECONDS",
        "ECOLENS_NG_LHV_MJ_PER_M3",
        "ECOLENS_NG_LHV_MJ_PER_KG",
        "ECOLENS_WATER_DENSITY_KG_PER_M3",
    ):
        monkeypatch.delenv(name, raising=False)

    assert config.max_upload_mb() == 95
    assert config.max_download_mb() == 85
    assert config.download_timeout_seconds() == 25
    assert config.natural_gas_lhv_mj_per_m3() == pytest.approx(36.0)
    assert config.natural_gas_lhv_mj_per_kg() == pytest.approx(50.0)
    assert config.water_density_kg_per_m3() == pytest.approx(1000.0)

    monkeypatch.setenv("ECOLENS_MAX_UPLOAD_MB", "250")
    monkeypatch.setenv("ECOLENS_MAX_DOWNLOAD_MB", "180")
    monkeypatch.setenv("ECOLENS_DOWNLOAD_TIMEOUT_SECONDS", "90")
    monkeypatch.setenv("ECOLENS_NG_LHV_MJ_PER_M3", "38")
    monkeypatch.setenv("ECOLENS_NG_LHV_MJ_PER_KG", "48")
    monkeypatch.setenv("ECOLENS_WATER_DENSITY_KG_PER_M3", "998")

    assert config.max_upload_mb() == 250
    assert config.max_download_mb() == 180
    assert config.download_timeout_seconds() == 90
    assert config.natural_gas_lhv_mj_per_m3() == pytest.approx(38.0)
    assert config.natural_gas_lhv_mj_per_kg() == pytest.approx(48.0)
    assert config.water_density_kg_per_m3() == pytest.approx(998.0)


def test_blank_env_values_fall_back_to_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ECOLENS_DEFAULT_METHOD", "   ")
    monkeypatch.setenv("ECOLENS_GEO_PRIORITY", " , ")
    assert config.default_method_id() == "gwp100_ar6"
    assert config.geo_priority() == ["CH", "RER", "GLO", "DE"]


def test_pack_path_is_configurable_and_normalizes_gz(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ECOLENS_PACK_NAME", raising=False)
    monkeypatch.delenv("ECOLENS_PACK_PATH", raising=False)
    default_store = DatabaseStore()
    assert default_store.pack_path.name == "ecolens_pack.sqlite"

    monkeypatch.setenv("ECOLENS_PACK_NAME", "custom.sqlite.gz")
    named_store = DatabaseStore()
    assert named_store.pack_path.name == "custom.sqlite"

    monkeypatch.setenv("ECOLENS_PACK_PATH", "/tmp/ecolens_test_pack.sqlite.gz")
    path_store = DatabaseStore()
    assert path_store.pack_path == Path("/tmp/ecolens_test_pack.sqlite")

    monkeypatch.setenv("ECOLENS_PACK_PATH", "/tmp/ecolens_test_pack.sqlite")
    plain_store = DatabaseStore()
    assert plain_store.pack_path == Path("/tmp/ecolens_test_pack.sqlite")


def test_data_version_hashes_starter_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    starter = tmp_path / "starter"
    starter.mkdir()
    csv_path = starter / "factors.csv"
    csv_path.write_text("flow,factor\nco2,1.0\n", encoding="utf-8")

    monkeypatch.setattr(stamp_module, "_find_starter_data_dir", lambda: starter)

    first = stamp_module.compute_data_version()
    assert re.fullmatch(r"starter-[0-9a-f]{12}", first)

    # Unrelated files are ignored.
    (starter / "notes.txt").write_text("ignored", encoding="utf-8")
    assert stamp_module.compute_data_version() == first

    # Editing a CSV changes the version.
    csv_path.write_text("flow,factor\nco2,2.0\n", encoding="utf-8")
    second = stamp_module.compute_data_version()
    assert second != first
    assert re.fullmatch(r"starter-[0-9a-f]{12}", second)


def test_data_version_without_starter_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    empty = tmp_path / "starter"
    empty.mkdir()
    monkeypatch.setattr(stamp_module, "_find_starter_data_dir", lambda: empty)
    assert stamp_module.compute_data_version() == "starter-unavailable"

    monkeypatch.setattr(stamp_module, "_find_starter_data_dir", lambda: None)
    assert stamp_module.compute_data_version() == "starter-unavailable"


def test_desktop_installer_config_and_download_routes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fastapi.testclient import TestClient

    from api.index import app

    for key in ("ECOLENS_DMG_URL", "ECOLENS_DMG_FILENAME", "ECOLENS_WIN_URL", "ECOLENS_WIN_FILENAME", "ECOLENS_RELEASE_BASE_URL"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(config, "_desktop_artifact_path", lambda _filename: None)

    assert config.desktop_dmg_filename() == "EcoLens-2.0.2-arm64.dmg"
    assert config.desktop_win_filename() == "EcoLens-2.0.2-win-x64.exe"

    client = TestClient(app)
    cfg = client.get("/api/config").json()
    assert cfg["desktop_dmg_filename"] == "EcoLens-2.0.2-arm64.dmg"
    assert cfg["desktop_win_filename"] == "EcoLens-2.0.2-win-x64.exe"
    assert cfg["desktop_win_url"].endswith("/EcoLens-2.0.2-win-x64.exe")

    default_redir = client.get("/api/downloads/desktop-win", follow_redirects=False)
    assert default_redir.status_code == 302
    assert default_redir.headers["location"].endswith("/EcoLens-2.0.2-win-x64.exe")

    monkeypatch.setenv("ECOLENS_WIN_URL", "none")
    assert client.get("/api/downloads/desktop-win").status_code == 404

    monkeypatch.setenv("ECOLENS_WIN_URL", "https://example.com/EcoLens-2.0.2-win-x64.exe")
    redirect_resp = client.get("/api/downloads/desktop-win", follow_redirects=False)
    assert redirect_resp.status_code == 302
    assert redirect_resp.headers["location"] == "https://example.com/EcoLens-2.0.2-win-x64.exe"

    fake_exe = tmp_path / "EcoLens-2.0.2-win-x64.exe"
    fake_exe.write_bytes(b"MZ-test-installer")
    monkeypatch.delenv("ECOLENS_WIN_URL", raising=False)
    monkeypatch.setattr(config, "_desktop_artifact_path", lambda name: fake_exe if name.endswith(".exe") else None)
    assert config.desktop_win_url() == "/api/downloads/desktop-win"
    file_resp = client.get("/api/downloads/desktop-win")
    assert file_resp.status_code == 200
    assert file_resp.content == b"MZ-test-installer"
