# v2.1.0 — 13 November 2026

- Added credit-card management, payment methods, card balances and repayments
  that do not count twice as spending or alter participant debts.
- Added payment-method summaries and per-card filtered spending reports.
- Added participant names and participant-name search to expense lists.
- Enlarged typography, amount fields, table rows and calendar popups; added
  Today/Yesterday shortcuts and a scrollable expense form with fixed actions.
- Added dashboard expense entry and live database backups in Settings.
- Upgrades preserve existing data and create a pre-upgrade database backup.
- Added regression coverage for migration rollback, payment accounting, backup
  integrity, archived cards and the complete expense/repayment UI workflow.

# Changelog

All notable changes to PocketLog are documented here.

## [2.0.0] - 2026-10-19

### Changed

- Renamed the project and Python package from Hisaab to PocketLog. Data now
  lives in `~/.local/share/pocketlog/pocketlog.db`.
- Existing Hisaab databases and window/theme settings are migrated on first
  launch; the old database is kept as a backup.
- Restyled the light theme to match Ubuntu's native applications: a neutral
  grey canvas, white cards and sidebar, and the Ubuntu orange accent colour.
  The dark theme uses the same orange accent on a dark grey canvas.
- New expenses now start with no sharers selected. Clicking a participant name,
  ticking Include, or using Select all / Clear changes the selection quickly.
- Enlarged and restyled checkbox indicators for better visibility.
- Added a Settings option for the new-expense default payer: either the most
  recently added expense's payer or a fixed participant. The preference is
  saved and restored between launches.
- Updated the window icon and version to 2.0.0.

### Added

- `install-desktop.sh` installs or removes a user-local desktop launcher and
  icon.
- `CHANGELOG.md`, `docs/architecture.md` and path/migration tests.
- Legacy `HISAAB_DB` and `HISAAB_DATA_DIR` environment variables remain
  supported.

### Removed

- Unrelated C++ sample files and generated caches from the project folder.

## [1.0.0] - 2026-10-18

### Added

- Initial offline expense-sharing application with participants, expenses,
  equal/custom splits, balances, settlements, reports, filters and themes.
- SQLite persistence with integer-paise money handling.
- 48 automated tests and headless UI verification.
