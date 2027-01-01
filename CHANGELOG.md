# v2.4.0 — 1 January 2027

- New look throughout: PocketLog draws its own title bar (drag to move,
  double-click to maximize, edges to resize) with round minimize, maximize and
  close buttons, sidebar icons, calmer colours (a warm cream instead of white in
  the light theme) and tables with thin dividers.
  Date boxes open a rounded calendar that matches the theme.
  Messages, questions and renames open inside the window in the same style.
  Filters, settlements and card repayments use fewer, shorter lines.
- Add / Edit expense opens as a large rounded panel inside the main window, with
  the page dimmed behind it. Description and date share one line; a large amount,
  payer, payment method, charges and notes sit beside the split.
- Expenses are grouped by date when sorted by date: a header row per day shows
  the day, how many expenses it has and their total, in a strip lower than the
  expense rows; the total stands out in an orange badge.
- Extra charges (delivery / convenience / service fee) in the expense form,
  shared equally or by each person's share (%). Each person's part is rounded
  up (whole rupees or paise, chosen in Settings → Expense defaults) and the
  payer takes the difference. A *Charges* column appears on the Expenses page
  and the row drop-down shows cost + charges = total.
- Schema version 5 adds `expenses.charges_paise`, `expenses.charges_split` and
  `expense_shares.charge_paise`; upgrades keep a pre-v5 backup.

# v2.3.0 — 8 December 2026

- Hisaab shared mark on every expense: a clickable icon in a new *Hisaab*
  column (red until everyone is told, then green), a filter, a "Mark
  shown as shared" action, a tick box in the expense form and a pending count on
  the Dashboard.
- Settings → Participants → "Who keeps this PocketLog": expenses the owner paid
  for alone and only for themself count as shared automatically.
- Drop-down at the end of each expense row showing every person's share, paid
  amount and net.
- Custom split now starts equal and re-shares whatever is left among the people
  you have not typed an amount for; "Reset to equal" starts over.
- Schema version 4 adds `expenses.hisaab_done` and an `app_settings` table;
  upgrades keep a pre-v4 backup.
- CI uses the Node 24 versions of the GitHub Actions it relies on.
- README screenshots.

# v2.2.0 — 5 December 2026

- Windows support: data in `%APPDATA%\PocketLog`, Windows font and taskbar
  icon, `run.bat` launcher, a standalone `.exe` (PyInstaller) and an installer
  (Inno Setup). GitHub Actions tests on Ubuntu and Windows and publishes
  Windows and Linux downloads for tagged releases.

- Expenses (and the Reports expense list) show a "<name> net" column when a
  participant is selected: green + when they paid more than their share, red −
  when someone else paid for them, plus the period total in the footer.
- Every table section on Dashboard, Balances, Reports, Credit cards and Settings
  can collapse to its title and switch between compact and full-length views.
- New Settings option for how sections open: compact, full length, or as each
  section was last left.
- New participant order for the expense form: alphabetical, most used this
  month, or a custom order arranged by drag and drop or Move up/Move down.
- Schema version 3 adds the custom order; upgrades keep a pre-v3 backup.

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
