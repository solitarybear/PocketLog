from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from . import APP_NAME
from .config import database_path, migrate_legacy_data
from .db import Database
from .ui.main_window import MainWindow

_ASSET_DIR = Path(__file__).resolve().parent / "ui" / "assets"


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName(APP_NAME)
    app.setDesktopFileName("pocketlog")
    app.setStyle("Fusion")
    icon_path = _ASSET_DIR / "pocketlog.svg"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    try:
        migrate_legacy_data()
    except OSError as exc:  # pragma: no cover - filesystem failure path
        QMessageBox.warning(
            None,
            f"{APP_NAME} data migration",
            "The old Hisaab database could not be copied. "
            f"A new database will be used instead.\n\n{exc}",
        )

    try:
        db = Database(database_path())
    except Exception as exc:  # pragma: no cover - startup failure path
        QMessageBox.critical(
            None,
            f"{APP_NAME} could not start",
            f"The local database could not be opened.\n\n{exc}",
        )
        return 1

    try:
        window = MainWindow(db)
        window.show()
        return app.exec()
    finally:
        db.close()
