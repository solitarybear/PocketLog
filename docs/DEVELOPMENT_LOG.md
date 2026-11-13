# Update — 13 November 2026

Implemented the active items in `plans.md` as v2.1.0. The original repository,
including its tests, scripts, documentation and all application layers, was
reviewed. Daily Score Tracker's GTK/libadwaita layout informed the larger cards
and spacing; PocketLog retains its existing PySide6 architecture and dependencies.

Validation: 64 automated tests, including schema upgrade/reopen/rollback, WAL-aware
backup integrity, no-overwrite backup behavior, card repayment accounting,
archive/edit behavior, and UI expense/repayment round trips. Rendered previews
were inspected in light and dark themes with synthetic data. The user's live
database was not opened or modified during development. A native desktop
walkthrough and bank-statement reconciliation remain user checks.

The full original development history follows.

---

# PocketLog Development Log

Last updated: 19 October 2026

This document records what was built, the main problems encountered, and how
they were resolved. It is a public development log for the project.

## Current status

- **Application:** Feature-complete and runnable.
- **Stack:** Python 3.12, PySide6 6.8.3, SQLite, pytest.
- **Tests:** 57 passing (core, config/migration and UI).
- **Environment verification:** tests, legacy-data migration and headless
  startup verified with a local virtual environment.
- **Version control:** the published history starts from a single initial commit.
- **Database:** `~/.local/share/pocketlog/pocketlog.db` by default; existing
  Hisaab data is copied there once on first launch.

## What was built

| Area | Outcome |
| --- | --- |
| Database | SQLite schema with foreign keys, checks, indexes, WAL mode and transactions. |
| Money | Integer paise everywhere; INR parsing/formatting with Indian digit grouping. |
| Splitting | Equal split with deterministic remainder distribution; validated custom split. |
| Participants | Add, rename, deactivate, reactivate; history preserved after deactivation. |
| Expenses | Add, view, edit and delete with confirmation; payer independent of sharers. |
| Balances | Net balances, who-owes-whom and reduced-count settlement suggestions. |
| Settlements | Record and delete repayments without modifying historical expenses. |
| Reporting | Period filters, participant filter, opening/closing balances and recent activity. |
| UI | Sidebar pages, forms, search, sorting, filters, validation, and Ubuntu-styled light/dark themes. |
| Selection | New expenses start with nobody selected; name-click, bigger ticks and Select all / Clear. |
| Packaging | `requirements.txt`, `run.sh`, user-local desktop launcher and app icon. |
| Tests | Core logic, repositories, report filters, config migration and headless UI tests. |

## Major milestones

1. Inspected the Ubuntu environment and installed PySide6/pytest into a local
   `.venv`. No `sudo` and no system Python changes.
2. Built the database and domain layers first: schema, repositories, money,
   splits, balances and reports.
3. Added core tests and fixed a reporting expectation error before building UI.
4. Built the PySide6 interface page by page, plus shared filters, themes and
   widgets.
5. Added UI tests and reached 48 passing tests.
6. Verified startup with the Qt offscreen backend and rendered screenshots to
   check the layout and dropdown styling.
7. Wrote installation/usage documentation, dependencies and launch script.
8. The project folder was moved and renamed; this exposed stale absolute paths
   inside `.venv`, which was then rebuilt for the new location.
9. Renamed the package and application to PocketLog, with one-time database and
   settings migration and backward-compatible environment variables.
10. Softened the light theme, changed new-expense defaults, improved participant
    selection, added a desktop launcher/icon and expanded the documentation.
11. Restyled the theme to match Ubuntu's native applications (neutral grey canvas,
    white cards and sidebar, Ubuntu orange accent) for a native Settings-like look.
12. Added a Settings option for the new-expense default payer (most recent
    expense's payer or a fixed participant), persisted in `QSettings`.

## Problems encountered and fixes

| Problem | Resolution | Why this was the right fix |
| --- | --- | --- |
| PySide6 was not installed. | Created `.venv` and installed pinned requirements there. | Keeps the app dependencies isolated and avoids modifying Ubuntu's system Python. |
| Initial report test expected the wrong opening/closing values. | Recalculated the scenario by hand, confirmed the balance formula, and corrected the test expectations. | The calculation code was correct; changing code to satisfy a wrong test would hide a real bug. |
| `QPushButton.alignment()` raised `AttributeError`. | Removed the invalid argument and let the layout handle alignment. | PySide6 does not provide `alignment()` on that widget, and explicit alignment was unnecessary. |
| Styling with QSS removed the native combo/date dropdown arrows. | Added a small SVG chevron and QSS rules for `down-arrow` and `drop-down`. | Without arrows, users may not realise the fields open menus; the asset works in both themes. |
| Custom split mode still showed the old “equal share” sentence. | Changed it to “Equal split reference” and refreshed it when amounts/participants change. | It remains useful context without implying the custom values are still equal. |
| Inactive participants could appear for new expenses. | New-expense dialog lists only active people; edit mode also includes inactive people already referenced by that expense. | Prevents new activity for deactivated people while preserving historical editing. |
| Moving the project folder left old absolute paths in `.venv`. | Recreated `.venv` at the new path and reinstalled pinned dependencies. | Virtual environments are not relocatable; a fresh venv is the reliable fix. |
| No Git baseline existed. | Recorded the project in version control. | Gives a clean baseline for future changes. |
| Renaming Hisaab would orphan existing data and settings. | Added one-time copies of the old database and `QSettings` values. | Users keep their history without the old files being modified. |
| Every active participant was preselected for new expenses. | New expenses start with no selection; edit mode still restores saved sharers. | Prevents accidentally charging people who were not part of the expense. |
| Small checkboxes made participant selection slow and fiddly. | Enlarged indicators, row-height spacing, clickable names and Select all / Clear. | Faster selection with the same validated share logic. |
| The light theme did not match the Ubuntu desktop. | Restyled it after Ubuntu's native apps (Yaru-like greys, white cards/sidebar, orange accent). | Feels at home on Ubuntu and keeps clear contrast. |
| `~/.local/share/icons/hicolor/scalable` is root-owned. | Pointed the desktop entry at the project SVG instead of installing there. | Avoids `sudo` and keeps the launcher user-local. |

## Virtual environment repair

A project folder move left stale absolute paths inside `.venv`.

Repair performed:

1. Moved the stale `.venv` aside (it held old absolute paths).
2. Created a fresh Python 3.12 virtual environment.
3. Reinstalled the pinned dependencies from `requirements.txt`.
4. Removed the stale backup environment after successful verification.

Verification of the rebuilt environment:

- `.venv/pyvenv.cfg` and the `pip`/`pytest` shebangs point at the current
  project location.
- 57 tests pass.
- `./run.sh` launches successfully with the Qt offscreen backend.
- The legacy Hisaab database is copied to the new PocketLog location on first
  launch and the old file is left untouched.
- `install-desktop.sh` creates `~/.local/share/applications/pocketlog.desktop`.

## Remaining housekeeping

- Perform a manual GUI review using the walkthrough in the README.
- A standalone distributable (for example PyInstaller) is not included; the
  desktop entry launches the project environment directly.

## Useful commands

```bash
./run.sh
```

Launch PocketLog. The script creates/installs `.venv` only when needed.

```bash
.venv/bin/python -m pytest -q
```

Run the full test suite from the project environment.

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q
```

Same tests without a graphical display; the UI test sets this automatically.

## Key design decisions

- **Integer paise:** avoids floating-point rounding errors in money and splits.
- **Explicit share rows per expense:** supports both equal and custom splits
  while keeping payer and sharers independent.
- **Settlements stored separately:** repayments adjust balances without rewriting
  historical expenses.
- **Deactivation instead of deletion:** preserves financial history and foreign
  keys.
- **Transactions around expense writes:** the expense row and its share rows
  cannot get out of sync.
- **Opening vs closing balances:** reports clearly separate period spending from
  balances carried over from earlier dates.

## Verification history

- Before the folder move: 48 tests passed; headless startup succeeded; screenshots
  of dashboard, expenses, balances, reports, settings and the expense dialog were
  reviewed.
- After the folder move and venv rebuild: 48 tests passed and headless startup
  succeeded.
- After the PocketLog rename and UI work: 57 tests pass
  (`QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q`), the migration
  copies legacy data, the app starts headlessly and the desktop entry installs.
