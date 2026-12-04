"""Entry point used by PyInstaller to build the standalone PocketLog app."""

from pocketlog.app import main

if __name__ == "__main__":
    raise SystemExit(main())
