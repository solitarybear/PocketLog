# PocketLog Architecture

PocketLog is a local-only desktop application built with Python 3, PySide6 and
SQLite. It has no network layer and no external services.

## Layers

| Layer | Modules | Responsibility |
| --- | --- | --- |
| Entry point | `pocketlog/__main__.py`, `app.py` | Create `QApplication`, load the icon, migrate legacy data, open the database and show the main window. |
| Configuration | `config.py` | Resolve XDG data paths, environment overrides and legacy database migration. |
| Persistence | `db.py`, `models.py` | Own the SQLite connection, schema, transactions and shared dataclasses. |
| Domain | `money.py`, `balances.py`, `reports.py` | Integer-paise math, split rules, net balances, minimal transfers and period calculations. |
| Repositories | `participants.py`, `expenses.py`, `settlements.py` | CRUD and queries for each entity. |
| UI | `pocketlog/ui/*` | Sidebar shell, pages, dialogs, filters, themes and shared widgets. |

The UI depends on repositories and report services; the domain and persistence
layers do not import Qt. This keeps the core logic testable without a display.

## Data flow

1. A page calls a repository or `ReportService` method.
2. Repositories validate input and write inside a transaction.
3. The page emits `DataBus.changed`.
4. `MainWindow` refreshes the visible page so every view reflects the write.
5. Report pages request period aggregates from `ReportService`, which queries
   expenses, shares and settlements.

## Database

SQLite stores seven tables (schema version 5):

- `participants` — people, with an `active` flag instead of destructive deletes
  and a `sort_order` used by the custom participant order.
- `expenses` — description, integer paise, date, payer, notes, split type,
  nullable `credit_card_id` (NULL means savings account) and `hisaab_done`
  (the expense has been told to everyone in it), plus `charges_paise` and
  `charges_split` ('equal' or 'proportional') for extra charges included in
  the amount.
- `app_settings` — key/value settings that belong to the database rather than
  the computer, currently `owner_id` ("who keeps this PocketLog").
- `expense_shares` — one row per participant sharing an expense, also integer
  paise. `charge_paise` is the part of the share that is extra charges (it may
  be negative for the payer, who absorbs rounding). The primary key prevents
  duplicate shares.
- `settlements` — repayments between two participants.
- `credit_cards` — unique nicknames and active/archived state.
- `card_payments` — repayments to cards, deliberately excluded from expenses and
  participant settlement calculations. Card balances aggregate purchases minus repayments.

Version-4 upgrades save a `pre-v5` snapshot before adding the charges columns.
Version-3 upgrades save a `pre-v4` snapshot before adding `hisaab_done`
(existing expenses start as not shared) and `app_settings`.
Version-2 upgrades likewise save a `pre-v3` snapshot before adding
`participants.sort_order` (seeded alphabetically). Version-1 upgrades create a SQLite online-backup snapshot before an explicit
transaction adds the new schema. Failed upgrades roll back the DDL. User-created
backups use the same snapshot API, exclusive file creation and private file permissions.

Foreign keys, check constraints, indexes, WAL mode and explicit transactions
protect related records. Deleting an expense cascades to its shares; referenced
participants cannot be deleted.

## Money and splits

All amounts are integer paise. Equal splits use `divmod` and assign the
remainder deterministically by participant id, so shares always sum to the
total. Custom splits must be non-negative and sum exactly to the amount.

Balances use:

```text
net = paid - share + settlements sent - settlements received
```

A positive balance is receivable, a negative balance is payable, and suggested
settlements reduce the number of payments without changing the net totals.

## UI structure

`MainWindow` hosts seven stacked pages: Dashboard, Expenses, Balances,
Settlements, Reports, Credit cards and Settings. A shared `QSettings` file stores the theme,
window geometry and default-payer preference. `theme.py` generates the Qt
stylesheet from light or dark palettes, and `assets/` holds the app icon plus
small SVG indicators.

The default-payer preference has two modes: `recent` uses the payer of the most
recently added expense, and `fixed` uses a chosen participant. `ExpensesPage`
resolves the preference when opening a new expense; editing always restores the
expense's saved payer.

The expense dialog keeps payer and sharers independent. For new expenses nobody
is selected by default; a name click, Include checkbox, Select all or Clear
updates `expense_shares` before saving.

`ExpenseDialog` extends `PopupDialog` (`ui/popup.py`), a modal panel drawn as a
child widget over the main window, below its title bar. It follows the window's size, keeps Tab
inside itself and blocks closing the window while it is open.
`ui/messages.py` builds the small popups on it: `show_message`, `confirm` and
`ask_text`. Only the system file picker and startup errors are separate windows.

## Window frame

`MainWindow` extends `FramelessMainWindow` (`ui/titlebar.py`), which removes the
system title bar. `WindowFrame` paints the rounded canvas and sidebar
tint; `TitleBar` and `ResizeEdges` hand moving and resizing to the window
manager (`startSystemMove` / `startSystemResize`), so snapping keeps working.
Pages have transparent backgrounds and let the frame show through.

## Sections and ordering

`ui/sections.py` provides `CollapsibleSection`, a card whose body can be folded
and whose registered tables are sized to either `COMPACT_ROWS` rows (inner
scrollbar) or every row (page scrolls instead). Table heights follow the model's
row signals, so pages only fill tables. `SectionStateStore` applies the
`section_layout` setting (`compact`, `full` or `remember`) to every section that
`MainWindow` finds, and saves each section's mode and collapsed state under
`sections/<key>/…` in `QSettings`.

`ParticipantRepository.list_ordered()` supports `alphabetical`, `frequent`
(expense count this calendar month, then last month, then name) and `custom`
(`sort_order`). The chosen mode is stored as `participant_order` in `QSettings`;
`ExpensesPage` passes the ordered list to `ExpenseDialog`. When the expense
list is filtered to one participant, `list_expenses()` also returns that
person's share so the UI can show paid − share per expense.

## Hisaab tracking and custom splits

An expense counts as settled when `hisaab_done` is set or when it is
*owner-only*: the owner (`ParticipantRepository.owner_id()`) paid and is the only
sharer. Owner-only is computed in SQL at query time, so changing the owner
applies to existing expenses immediately. `list_expenses(hisaab="pending" |
"shared")` filters on that rule and `pending_hisaab_count()` feeds the Dashboard.

`money.auto_balance(total, ids, fixed)` keeps the shares the user typed and
splits the rest equally (`equal_split`) among everyone else, so the last
untyped person receives the exact remainder. `ExpenseDialog` keeps the typed
shares in `_manual`; clearing a cell or unticking a person removes them.

## Data location and migration

The default database is `~/.local/share/pocketlog/pocketlog.db`. If a legacy
`~/.local/share/hisaab/hisaab.db` exists and no PocketLog database exists,
`config.migrate_legacy_data()` copies the database (including WAL/SHM files)
once and leaves the source in place. Window geometry and theme are migrated from
the old `QSettings` keys in the same way.

## Testing

`tests/` covers money parsing and rounding, split validation, participant
history, expense CRUD, balances, minimal transfers, report periods, config
migration and a headless PySide6 smoke test. UI tests set
`QT_QPA_PLATFORM=offscreen`, so they run without a display.
