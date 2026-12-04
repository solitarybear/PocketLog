# PyInstaller spec for PocketLog (Windows and Linux).
# Build from the project root:  pyinstaller --noconfirm packaging/pocketlog.spec
# Output: dist/PocketLog/ (a folder containing the PocketLog executable).

import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent
ASSETS = ROOT / "pocketlog" / "ui" / "assets"
ICON = ASSETS / "pocketlog.ico"

a = Analysis(
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(ROOT)],
    datas=[(str(ASSETS), "pocketlog/ui/assets")],
    # QtSvg is only used through Qt's image plugins (SVG icons in the UI and
    # stylesheet), so name it explicitly to bundle the library and plugin.
    hiddenimports=["PySide6.QtSvg"],
    excludes=["tkinter", "pytest", "PySide6.QtWebEngineCore", "PySide6.QtQml", "PySide6.QtQuick"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PocketLog",
    console=False,
    icon=str(ICON) if sys.platform == "win32" else None,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="PocketLog", upx=False)
