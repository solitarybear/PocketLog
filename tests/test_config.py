from __future__ import annotations

from pathlib import Path

from pocketlog.config import data_dir, database_path, migrate_legacy_data


def _clear_overrides(monkeypatch) -> None:
    for key in (
        "POCKETLOG_DB",
        "HISAAB_DB",
        "POCKETLOG_DATA_DIR",
        "HISAAB_DATA_DIR",
    ):
        monkeypatch.delenv(key, raising=False)
    # These tests describe the Linux layout; Windows has its own test below.
    monkeypatch.setattr("pocketlog.config.sys.platform", "linux")


def test_default_paths_use_pocketlog(monkeypatch, tmp_path):
    _clear_overrides(monkeypatch)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert data_dir() == tmp_path / "pocketlog"
    assert database_path() == tmp_path / "pocketlog" / "pocketlog.db"


def test_database_override_wins(monkeypatch, tmp_path):
    _clear_overrides(monkeypatch)
    target = tmp_path / "custom.db"
    monkeypatch.setenv("POCKETLOG_DB", str(target))
    assert database_path() == target


def test_migrate_legacy_database_copies_files(monkeypatch, tmp_path):
    _clear_overrides(monkeypatch)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    legacy_dir = tmp_path / "hisaab"
    legacy_dir.mkdir()
    (legacy_dir / "hisaab.db").write_bytes(b"legacy")
    (legacy_dir / "hisaab.db-wal").write_bytes(b"wal")

    target = migrate_legacy_data()

    assert target == tmp_path / "pocketlog" / "pocketlog.db"
    assert target.read_bytes() == b"legacy"
    assert Path(f"{target}-wal").read_bytes() == b"wal"
    assert (legacy_dir / "hisaab.db").read_bytes() == b"legacy"


def test_migrate_does_not_overwrite_existing_database(monkeypatch, tmp_path):
    _clear_overrides(monkeypatch)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    target_dir = tmp_path / "pocketlog"
    target_dir.mkdir()
    target = target_dir / "pocketlog.db"
    target.write_bytes(b"current")
    legacy_dir = tmp_path / "hisaab"
    legacy_dir.mkdir()
    (legacy_dir / "hisaab.db").write_bytes(b"legacy")

    assert migrate_legacy_data() is None
    assert target.read_bytes() == b"current"


def test_windows_uses_appdata(monkeypatch, tmp_path):
    _clear_overrides(monkeypatch)
    monkeypatch.setattr("pocketlog.config.sys.platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert data_dir() == tmp_path / "PocketLog"
    assert database_path() == tmp_path / "PocketLog" / "pocketlog.db"
