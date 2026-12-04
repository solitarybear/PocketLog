from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from . import APP_NAME

LEGACY_APP_DIR = "hisaab"
LEGACY_DB_NAME = "hisaab.db"


def is_windows() -> bool:
    return sys.platform == "win32"


def _base_data_dir() -> Path:
    """Per-user data root: %APPDATA% on Windows, XDG data home elsewhere."""
    if is_windows():
        appdata = os.environ.get("APPDATA")
        return Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
    xdg = os.environ.get("XDG_DATA_HOME")
    return Path(xdg).expanduser() if xdg else Path.home() / ".local" / "share"


def data_dir() -> Path:
    """Return the per-user application data directory."""
    override = os.environ.get("POCKETLOG_DATA_DIR") or os.environ.get(
        "HISAAB_DATA_DIR"
    )
    if override:
        return Path(override).expanduser()
    # Windows apps conventionally use their display name (%APPDATA%\\PocketLog).
    return _base_data_dir() / (APP_NAME if is_windows() else APP_NAME.lower())


def database_path() -> Path:
    """Return the default SQLite database location."""
    override = os.environ.get("POCKETLOG_DB") or os.environ.get("HISAAB_DB")
    if override:
        return Path(override).expanduser()
    return data_dir() / "pocketlog.db"


def legacy_database_path() -> Path:
    """Return the database location used before the PocketLog rename."""
    return _base_data_dir() / LEGACY_APP_DIR / LEGACY_DB_NAME


def migrate_legacy_data() -> Path | None:
    """Copy an existing Hisaab database to PocketLog on first run.

    The old database is left untouched as a backup. Returns the new path when a
    copy was made, otherwise ``None``.
    """
    if os.environ.get("POCKETLOG_DB") or os.environ.get("HISAAB_DB"):
        return None

    target = data_dir() / "pocketlog.db"
    source = legacy_database_path()
    if target.exists() or not source.exists():
        return None

    target.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ("", "-wal", "-shm", "-journal"):
        source_file = Path(f"{source}{suffix}")
        if source_file.exists():
            shutil.copy2(source_file, Path(f"{target}{suffix}"))
    return target
