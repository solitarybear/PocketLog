# PocketLog

PocketLog is a local, offline expense-sharing desktop application for **Ubuntu
(Linux) and Windows**. It is built with Python 3, PySide6 (Qt) and SQLite, and
is designed for a group of people who share expenses and want to know who owes
whom.

There is no account, no cloud service and no network access. Everything is
stored in one SQLite database in your user folder.

![Expenses page in the light theme, grouped by day with each day's total](docs/screenshots/expenses.png)

![Dashboard in the dark theme](docs/screenshots/dashboard-dark.png)

![Add expense panel in the dark theme](docs/screenshots/add-expense.png)

## Quick start: download and run (no Python needed)

Open the [Releases page](https://github.com/solitarybear/PocketLog/releases) and
download the file for your system from the latest release:

| System | File | How to start |
| --- | --- | --- |
| Windows 10/11 (64-bit) | `PocketLog-Setup-<version>.exe` | Run it, click through the installer, then open **PocketLog** from the Start menu or desktop. No administrator rights needed. |
| Windows, no install | `PocketLog-<version>-windows-portable.zip` | Extract the zip and double-click `PocketLog\PocketLog.exe`. |
| Ubuntu / Linux (x86-64) | `PocketLog-<version>-linux-x86_64.tar.gz` | `tar -xzf PocketLog-*-linux-x86_64.tar.gz` then `./PocketLog/PocketLog`. |

Windows may show a blue **"Windows protected your PC"** SmartScreen message
because the app is not code-signed. Click **More info → Run anyway**.

Prefer running from the source code instead? See *Installation from source* below.

## Features

- **Participants** — add, rename, deactivate and reactivate people. Deactivated
  people never lose their historical expenses or balances.
- **Expenses** — description, INR amount, date picker, payer, sharers, notes and
  equal or custom splitting. Payer and sharers are independent selections.
- **Editing** — view, edit and delete expenses; deletion asks for confirmation
  and recalculates every affected balance.
- **Exact money** — amounts are stored as integer paise, never floating point.
  Equal splits distribute leftover paise deterministically.
- **Balances** — net balances (`paid − share + settlements sent − received`),
  who owes whom, and suggested settlements that use at most one payment per
  person beyond the first.
- **Settlements** — record real repayments between participants. Settlements
  change outstanding balances but never modify historical expenses.
- **Dashboard and reports** — this month, previous month, a chosen month/year,
  this year, a custom date range, a single participant, or all time. Period
  activity is shown separately from opening/closing balances carried over from
  earlier dates.
- **UI** — sidebar navigation, search, sorting, date filters, validation
  messages, and light/dark themes (warm cream or dark grey, with an orange
  accent) in a window that draws its own title bar. New expenses start with nobody selected; tick a name, click it, or
  use Select all / Clear.
- **Default payer** — in Settings choose whether a new expense starts with the
  payer of the most recent expense or always the same participant. Editing an
  expense always keeps its saved payer.

## Credit cards and repayments

1. In **Settings → Credit cards**, add a nickname for each card (for example,
   “Aman · Travel”). Rename or archive cards without losing their records.
2. In **Add expense**, choose **Payment method**. Savings account is the default;
   select a named credit card for card purchases. The selected payer remains the
   person responsible for that purchase in your shared group.
3. In **Credit cards**, record bill repayments already made from savings.
   These reduce the tracked card balance without creating another expense or
   changing participant balances. Correct an incorrect repayment by deleting
   the recorded entry and entering it again; no actual bank payment is reversed.
4. **Dashboard** separates savings and credit-card spending. **Reports** also
   shows spending for each individual card, respecting the selected date and
   participant filters. A participant filter includes the full amount of each
   expense involving that person; the Share column shows their own portion.

Card balances cover all recorded purchases minus recorded repayments. Negative
balances represent card credit. They are not bank statements: billing cycles,
interest calculations, bank sync and pre-existing card debt are not included.
Use **Settlements** for repayments between people, and **Credit cards** for card
bill payments. Never record the same card bill again as a new expense.

Existing databases upgrade automatically on first launch. Before upgrading a
version-1 database, the app saves a consistent `*.pre-v2-<timestamp>.db` backup
beside it. Old expenses start as **Savings account** because earlier versions
stored no payment method; edit any historical card purchases to classify them.
Close older running copies before launching the updated app. The old app cannot
open the upgraded database; its pre-upgrade backup remains compatible.

## Interface improvements

- Larger text, bold expense amounts, roomier rows and Ubuntu-style light/dark themes.
- **Shared with** and **Payment method** appear beside each expense; search also
  matches sharers. Hover over descriptions for notes and split details.
- Larger calendar popups everywhere, plus **Today** and **Yesterday** in the
  expense form. The form scrolls on smaller screens with Save/Cancel always visible.
- **Add expense** is available directly from the dashboard.
- **Settings → Data → Save database backup** creates a consistent backup even
  while the app is open, without overwriting an existing file.

## Sections, participant views and ordering (v2.2)

- **Per-person amounts in Expenses.** Pick a participant in the filter and a
  *"<name> net"* column appears beside each expense: **green +** when that person
  paid more than their own share (others owe them), **red −** when someone else
  paid for them. The footer shows their net for the whole filtered period. The
  same column appears in the Reports expense list.
- **Collapsible, full-length sections.** Every table section on Dashboard,
  Balances, Reports, Credit cards and Settings has a chevron (left) that folds the
  section to its title, and an arrow button (right) that switches between
  *compact* (about 5 rows with an inner scrollbar) and *full length* (every row
  visible, so only the page scrolls).
- **Settings → Appearance → Sections open as**: always compact, always full
  length, or *remember how each section was left* between launches.
- **Settings → Participants → Order in new expenses**: alphabetical, *most used
  this month* (people in the most expenses this month first; ties use last
  month, then A–Z), or *custom* — drag names or use **Move up / Move down**. The
  expense form's **Paid by** list and sharer table follow this order.

Databases upgrade to schema version 3 automatically; a `*.pre-v3-<timestamp>.db`
backup is saved beside a version-2 database first.

## Hisaab tracking and smarter splits (v2.3)

- **Expenses grouped by date.** When sorted newest or oldest first, the list
  shows an orange header row for each day (e.g. "6 December 2026") with that
  day's number of expenses and total, and the day's expenses under it. Other
  sorts show a plain list with a Date column.
- **Hisaab shared mark.** Each expense has an icon in the *Hisaab* column. A red
  paper plane means you still need to tell the people in it; click it once you
  have, and it turns green. A grey person icon means only you are in the
  expense, so there is nobody to tell. Click again to undo. The expense
  form has the same tick box. Filter the list with **Hisaab: not shared**, and use
  **Mark shown as shared** to mark everything listed at once (handy right after
  upgrading, when every older expense starts as not shared). The Dashboard shows
  how many are still pending.
- **Who keeps this PocketLog** (Settings → Participants). Optional, default
  *Nobody*. When set, an expense that this person paid for and is the only one
  sharing is shown as settled automatically (grey person icon), because there
  is nobody else to tell.
- **Everyone's share at a glance.** The drop-down arrow at the right end of every
  expense opens a small window listing each person's share, what they paid and
  their net (green + owed, red − owes), without opening or filtering.
- **Custom split that balances itself.** Choosing *Custom split* starts with an
  equal split. Type an amount for anyone and what is left is shared equally by
  the people you have not typed for, so the last one always gets the exact
  remainder. Typed amounts are bold; worked-out ones are italic. Clear a typed
  amount to hand it back, or press **Reset to equal**.

Databases upgrade to schema version 4 automatically; a `*.pre-v4-<timestamp>.db`
backup is saved beside a version-3 database first.

## Requirements (running from source)

- Ubuntu (or another Linux desktop) or Windows 10/11, with Python 3.10+
  (tested with Python 3.12).
- A graphical session (X11 or Wayland on Linux).
- No sudo/administrator rights are required and system Python is not modified.

## Installation from source on Windows

1. Install Python 3.12 from https://www.python.org/downloads/ and tick
   **"Add python.exe to PATH"** during setup.
2. Download this repository (**Code → Download ZIP**, then extract it) or clone
   it with `git clone https://github.com/solitarybear/PocketLog.git`.
3. Double-click **`run.bat`** in the project folder. The first run creates a
   `.venv` folder and installs PySide6 (needs internet once); later runs start
   straight away and work offline.

To build your own installer on Windows, see `packaging/windows/build.ps1`.

## Installation from source on Ubuntu

Open a terminal in this project directory and run:

```bash
python3 -m venv .venv
```

This creates `.venv/`, an isolated Python environment inside the project. It does
not affect the rest of the system.

```bash
.venv/bin/pip install -r requirements.txt
```

This installs PySide6 and pytest into `.venv/`. This is the only command that
needs internet access; after it finishes, the application works offline.

The included run script performs both steps automatically if needed, so this is
also sufficient:

```bash
./run.sh
```

## Launching the app

```bash
./run.sh
```

Equivalent manual command:

```bash
.venv/bin/python -m pocketlog
```

To launch it from a file manager, double-click `run.sh` (you may need to allow
executing files in your file manager’s preferences).

## Desktop launcher

Install a user-local application menu entry (no sudo required):

```bash
./install-desktop.sh
```

This creates `~/.local/share/applications/pocketlog.desktop`, pointing at this
project's `run.sh` and icon. Search for **PocketLog** in the application menu.
Remove the entry with:

```bash
./install-desktop.sh --uninstall
```

The launcher stores the project path, so rerun the installer if the folder moves.

### First use

1. Open **Settings** and add the people in your group.
2. Open **Expenses** and click **Add expense**. Pick the payer, amount, date and
   the people sharing it. Choose **Equal split** or **Custom split**.
3. Check **Balances** to see net balances and suggested payments.
4. When someone actually pays another person, record it in **Settlements**.

## Releasing a new version (maintainers)

GitHub Actions (`.github/workflows/build.yml`) runs the tests on Ubuntu and
Windows for every push and builds the Windows installer, Windows portable zip and
Linux archive; they can be downloaded from each run's **Artifacts**. To publish
them for everyone, update `__version__` in `pocketlog/__init__.py` and
`CHANGELOG.md`, then push a matching tag:

```bash
git tag v2.2.0
git push origin v2.2.0
```

The workflow then creates a GitHub Release with the three downloads attached.

## Running the tests

```bash
.venv/bin/python -m pytest -q
```

The tests cover money parsing/formatting, equal and custom splitting, rounding,
validation, participant history, balance calculations, minimal settlements,
date filters, dashboard/report data, editing/deleting recalculations, and a
headless UI smoke test.

If you run the tests on a machine without a display, force the Qt offscreen
backend (the UI test already does this automatically):

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q
```

## Where the database is stored

Default location:

```
Linux:    ~/.local/share/pocketlog/pocketlog.db
Windows:  %APPDATA%\PocketLog\pocketlog.db   (e.g. C:\Users\you\AppData\Roaming\PocketLog)
```

Uninstalling on Windows keeps this folder, so your expenses are safe when you
reinstall or upgrade.

This follows the XDG data directory convention. If `XDG_DATA_HOME` is set, the
database is placed under `$XDG_DATA_HOME/pocketlog/`.

Optional overrides:

- `POCKETLOG_DB=/path/to/file.db` — use a specific database file.
- `POCKETLOG_DATA_DIR=/path/to/dir` — use a specific data directory.

The SQLite file is created automatically on first launch. Use **Settings → Data →
Save database backup** to save a consistent single-file snapshot. To restore,
close all copies of PocketLog, move the current database and any matching
`-wal`/`-shm` files to a safe folder, then copy your backup to the database path.
Keep the displaced files until you have verified the restored data.

### Upgrading from Hisaab

On first launch, PocketLog copies an existing
`~/.local/share/hisaab/hisaab.db` to the new `pocketlog.db` location and leaves
the old file untouched as a backup. The previous theme and window geometry are
migrated automatically. Legacy `HISAAB_DB` and `HISAAB_DATA_DIR` environment
variables are still accepted, but new setups should use the `POCKETLOG_*` names.

## Project structure

```
pocketlog/
  __main__.py          launch entry point
  app.py               QApplication setup and startup error handling
  config.py            data directory, database path and legacy migration
  db.py                SQLite connection, schema and transactions
  money.py             integer-paise parsing, INR formatting, split rules
  models.py            dataclasses shared by the layers
  participants.py      participant repository and display ordering
  expenses.py          expense repository (CRUD, filters, aggregates)
  cards.py             credit-card accounts, tracked spending and repayments
  settlements.py       settlement repository
  balances.py          net balance and minimal-transfer calculations
  reports.py           date periods and dashboard/report service
  ui/
    main_window.py     sidebar + stacked pages + theme handling
    dashboard_page.py  summary cards, balances, recent expenses
    expenses_page.py   searchable/sortable expense table and actions
    expense_dialog.py  add/edit form with equal and custom split validation
    titlebar.py        own title bar, window frame and resize edges
    messages.py        small message, question and rename popups
    popup.py           large in-window panel used by the expense form
    balances_page.py   net balances and suggested payments
    settlements_page.py repayment form and history
    reports_page.py    period report, participant summary, expense list
    settings_page.py   participants, cards, expense defaults, theme, backups
    cards_page.py      card balances, repayment history and card settings
    period_filter.py   reusable date/preset/participant filter
    theme.py           light/dark palettes and shared stylesheet
    widgets.py         shared cards, tables, drag-to-reorder table, formatting helpers
    sections.py        collapsible compact/full-length sections and their saved state
    assets/            app icon, checkmark, chevrons and section toggle icons
tests/
  test_money.py
  test_participants.py
  test_expenses.py
  test_balances.py
  test_reports.py
  test_cards.py        cards, repayments, schema migration and live backup
  test_config.py       data paths and legacy database migration
  test_ui.py
  test_ordering_and_sections.py  participant order, per-person net, sections
packaging/
  pocketlog.spec       PyInstaller recipe for the standalone Windows/Linux app
  launcher.py          entry script used by PyInstaller
  make_icon.py         regenerates pocketlog.ico from the SVG icon
  windows/pocketlog.iss  Inno Setup installer script
  windows/build.ps1    one-command Windows build (tests, exe, zip, installer)
.github/workflows/build.yml  tests on Ubuntu + Windows, builds and releases apps
run.bat                Windows launcher (from source)
docs/
  DEVELOPMENT_LOG.md   build history, fixes and remaining tasks
  architecture.md      layers, data flow and design decisions
CHANGELOG.md           user-facing release history
install-desktop.sh     user-local desktop entry installer
run.sh                 convenient launcher
requirements.txt       pinned dependencies
```

## Documentation

- [`CHANGELOG.md`](CHANGELOG.md) — user-facing release history.
- [`docs/architecture.md`](docs/architecture.md) — layers, data flow and design
  decisions.
- [`docs/DEVELOPMENT_LOG.md`](docs/DEVELOPMENT_LOG.md) — build history, problems
  encountered and fixes.

## Money and splitting rules

- All amounts are integer **paise** (`₹1.00 = 100 paise`).
- Equal split: `base, remainder = divmod(total, count)`. Every participant gets
  `base`; the first participants in ascending participant-id order receive one
  extra paise each. The shares always sum exactly to the total.
- Custom split: every selected participant has an editable share; the entered
  shares must be non-negative and sum exactly to the total. Otherwise the
  expense is not saved.
- A positive net balance means the person should receive money. A negative net
  balance means the person owes money.
- Settlement formula: `net = paid − share + settlements sent − settlements received`.
  `settlements sent` increases the payer’s balance toward zero, and
  `settlements received` reduces the recipient’s receivable toward zero.

## Troubleshooting

- **“Could not load the Qt platform plugin”** — make sure you are in a graphical
  session. Over SSH, X11 forwarding or a virtual display is required.
- **First run downloads packages** — that is the one-time `pip install` step.
  Later launches are fully offline.
- **A participant is missing when adding an expense** — they may be deactivated;
  reactivate them in Settings. Historical expenses still show deactivated people.
- **The desktop launcher stopped working after moving the folder** — run
  `./install-desktop.sh` again so the entry points at the new location.
- **The project folder was moved** — a Python virtual environment stores absolute
  paths, so `.venv` may still point at the old location. Recreate it from the new
  project directory:

  ```bash
  rm -rf .venv
  python3 -m venv .venv
  .venv/bin/pip install -r requirements.txt
  ```

  A symlink from the old path to the new one is only a temporary bridge. See the
  development log for details.
