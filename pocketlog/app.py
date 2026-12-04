from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtGui import QIcon, QImageReader
from PySide6.QtWidgets import QApplication, QMessageBox

from . import APP_NAME, __version__
from .config import database_path, is_windows, migrate_legacy_data
from .db import Database
from .ui.main_window import MainWindow

_ASSET_DIR = Path(__file__).resolve().parent / "ui" / "assets"


def _set_windows_app_id() -> None:
    """Give Windows a stable app id so the taskbar shows PocketLog's icon."""
    if not is_windows():
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            f"PocketLog.PocketLog.{__version__}"
        )
    except (AttributeError, OSError):  # pragma: no cover - Windows only
        pass


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    # --self-test builds the main window and exits; used by CI to prove a
    # packaged build starts and has the SVG plugin it needs for icons.
    self_test = "--self-test" in argv
    argv = [arg for arg in argv if arg != "--self-test"]
    _set_windows_app_id()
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
        if self_test:
            app.processEvents()
            if b"svg" not in QImageReader.supportedImageFormats():
                print("self-test failed: SVG image plugin missing", file=sys.stderr)
                return 2
            print(f"{APP_NAME} {__version__} self-test OK · database {db.path}")
            window.close()
            return 0
        return app.exec()
    finally:
        db.close()
