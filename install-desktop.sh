#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
APPS_DIR="$DATA_HOME/applications"
DESKTOP_FILE="$APPS_DIR/pocketlog.desktop"
ICON_FILE="$DIR/pocketlog/ui/assets/pocketlog.svg"

if [ "${1:-}" = "--uninstall" ]; then
    rm -f "$DESKTOP_FILE"
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database "$APPS_DIR" >/dev/null 2>&1 || true
    fi
    echo "Removed PocketLog desktop entry."
    exit 0
fi

mkdir -p "$APPS_DIR"

cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=PocketLog
GenericName=Expense Sharing
Comment=Offline expense sharing for groups
Exec="$DIR/run.sh"
Icon=$ICON_FILE
Terminal=false
Categories=Office;Finance;
Keywords=expense;split;money;ledger;hisaab;
StartupNotify=true
StartupWMClass=PocketLog
EOF
chmod +x "$DESKTOP_FILE"

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APPS_DIR" >/dev/null 2>&1 || true
fi

echo "Installed PocketLog desktop entry: $DESKTOP_FILE"
