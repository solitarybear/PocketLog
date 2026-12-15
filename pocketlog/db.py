from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

SCHEMA_VERSION = 5

SCHEMA = """
CREATE TABLE IF NOT EXISTS participants (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL CHECK (length(trim(name)) > 0),
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_participants_name_ci
    ON participants(lower(name));

CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    description TEXT NOT NULL CHECK (length(trim(description)) > 0),
    amount_paise INTEGER NOT NULL CHECK (amount_paise > 0),
    expense_date TEXT NOT NULL,
    payer_id INTEGER NOT NULL REFERENCES participants(id) ON DELETE RESTRICT,
    notes TEXT NOT NULL DEFAULT '',
    split_type TEXT NOT NULL DEFAULT 'equal'
        CHECK (split_type IN ('equal', 'custom')),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_expenses_date ON expenses(expense_date);
CREATE INDEX IF NOT EXISTS idx_expenses_payer ON expenses(payer_id);

CREATE TABLE IF NOT EXISTS expense_shares (
    expense_id INTEGER NOT NULL REFERENCES expenses(id) ON DELETE CASCADE,
    participant_id INTEGER NOT NULL REFERENCES participants(id) ON DELETE RESTRICT,
    share_paise INTEGER NOT NULL CHECK (share_paise >= 0),
    PRIMARY KEY (expense_id, participant_id)
);

CREATE INDEX IF NOT EXISTS idx_expense_shares_participant
    ON expense_shares(participant_id);

CREATE TABLE IF NOT EXISTS settlements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    from_participant_id INTEGER NOT NULL
        REFERENCES participants(id) ON DELETE RESTRICT,
    to_participant_id INTEGER NOT NULL
        REFERENCES participants(id) ON DELETE RESTRICT,
    amount_paise INTEGER NOT NULL CHECK (amount_paise > 0),
    settlement_date TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    CHECK (from_participant_id <> to_participant_id)
);

CREATE INDEX IF NOT EXISTS idx_settlements_date ON settlements(settlement_date);
CREATE INDEX IF NOT EXISTS idx_settlements_from
    ON settlements(from_participant_id);
CREATE INDEX IF NOT EXISTS idx_settlements_to
    ON settlements(to_participant_id);
"""


class Database:
    """Owns the SQLite connection and schema.

    The connection uses foreign keys, WAL journaling and a busy timeout so
    related writes stay consistent and concurrent reads are cheap.
    """

    def __init__(self, path: str | Path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).expanduser().parent.mkdir(parents=True, exist_ok=True)
            self.path = str(Path(self.path).expanduser())
        self.conn = sqlite3.connect(self.path, timeout=10)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA busy_timeout = 5000")
        if self.path != ":memory:":
            self.conn.execute("PRAGMA journal_mode = WAL")
        try:
            self._migrate()
        except Exception:
            self.conn.close()
            raise

    def _migrate(self) -> None:
        version = int(self.conn.execute("PRAGMA user_version").fetchone()[0])
        if version > SCHEMA_VERSION:
            raise RuntimeError(
                f"Database schema version {version} is newer than this app supports."
            )
        if version < 1:
            with self.transaction() as conn:
                conn.executescript(SCHEMA)
                conn.execute("PRAGMA user_version = 1")
        if version < 2:
            if version == 1 and self.path != ":memory:":
                self.backup(f"{self.path}.pre-v2-{datetime.now():%Y%m%d-%H%M%S-%f}.db")
            with self.transaction() as conn:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute("CREATE TABLE credit_cards (id INTEGER PRIMARY KEY, "
                             "name TEXT NOT NULL CHECK(length(trim(name)) > 0), "
                             "active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0, 1)))")
                conn.execute("CREATE UNIQUE INDEX idx_cards_name ON credit_cards(lower(name))")
                conn.execute("ALTER TABLE expenses ADD COLUMN credit_card_id INTEGER "
                             "REFERENCES credit_cards(id) ON DELETE RESTRICT")
                conn.execute("CREATE INDEX idx_expenses_card ON expenses(credit_card_id)")
                conn.execute("CREATE TABLE card_payments (id INTEGER PRIMARY KEY, "
                             "credit_card_id INTEGER NOT NULL REFERENCES credit_cards(id) ON DELETE RESTRICT, "
                             "amount_paise INTEGER NOT NULL CHECK(amount_paise > 0), "
                             "payment_date TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '')")
                conn.execute("CREATE INDEX idx_card_payments_card ON card_payments(credit_card_id)")
                conn.execute("PRAGMA user_version = 2")
        if version < 3:
            if version == 2 and self.path != ":memory:":
                self.backup(f"{self.path}.pre-v3-{datetime.now():%Y%m%d-%H%M%S-%f}.db")
            with self.transaction() as conn:
                conn.execute("BEGIN IMMEDIATE")
                # Custom participant order used by the expense form. Existing
                # people start in alphabetical order.
                conn.execute("ALTER TABLE participants ADD COLUMN sort_order "
                             "INTEGER NOT NULL DEFAULT 0")
                conn.execute(
                    "UPDATE participants SET sort_order = (SELECT COUNT(*) FROM participants p2 "
                    "WHERE lower(p2.name) < lower(participants.name) OR "
                    "(lower(p2.name) = lower(participants.name) AND p2.id < participants.id))"
                )
                conn.execute("PRAGMA user_version = 3")
        if version < 4:
            if version == 3 and self.path != ":memory:":
                self.backup(f"{self.path}.pre-v4-{datetime.now():%Y%m%d-%H%M%S-%f}.db")
            with self.transaction() as conn:
                conn.execute("BEGIN IMMEDIATE")
                # Whether the expense has been told to everyone in it ("hisaab
                # shared"). Existing expenses start as not shared; the Expenses
                # page can mark many at once.
                conn.execute("ALTER TABLE expenses ADD COLUMN hisaab_done "
                             "INTEGER NOT NULL DEFAULT 0 CHECK (hisaab_done IN (0, 1))")
                # Small key/value store for settings that belong to this
                # database rather than this computer (e.g. the owner).
                conn.execute("CREATE TABLE app_settings (key TEXT PRIMARY KEY, "
                             "value TEXT NOT NULL)")
                conn.execute("PRAGMA user_version = 4")
        if version < 5:
            if version == 4 and self.path != ":memory:":
                self.backup(f"{self.path}.pre-v5-{datetime.now():%Y%m%d-%H%M%S-%f}.db")
            with self.transaction() as conn:
                conn.execute("BEGIN IMMEDIATE")
                # Extra charges (delivery / convenience fee) inside the amount.
                # share_paise stays each person's full share; charge_paise is the
                # part of it that is charges, and may be negative for the payer
                # who absorbs the rounding.
                conn.execute("ALTER TABLE expenses ADD COLUMN charges_paise "
                             "INTEGER NOT NULL DEFAULT 0 CHECK (charges_paise >= 0)")
                conn.execute("ALTER TABLE expenses ADD COLUMN charges_split "
                             "TEXT NOT NULL DEFAULT 'equal' "
                             "CHECK (charges_split IN ('equal', 'proportional'))")
                conn.execute("ALTER TABLE expense_shares ADD COLUMN charge_paise "
                             "INTEGER NOT NULL DEFAULT 0")
                conn.execute("PRAGMA user_version = 5")

    @contextmanager
    def transaction(self):
        """Run a group of statements atomically, rolling back on any error."""
        try:
            yield self.conn
        except Exception:
            self.conn.rollback()
            raise
        else:
            self.conn.commit()

    def backup(self, destination: str | Path) -> None:
        """Create a consistent snapshot, including committed WAL data, without overwriting."""
        destination = Path(destination).expanduser()
        fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        try:
            target = sqlite3.connect(destination)
            try:
                self.conn.backup(target)
            finally:
                target.close()
        except Exception:
            destination.unlink(missing_ok=True)
            raise

    def get_setting(self, key: str, default: str | None = None) -> str | None:
        row = self.conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row is not None else default

    def set_setting(self, key: str, value: str | None) -> None:
        with self.transaction() as conn:
            if value is None:
                conn.execute("DELETE FROM app_settings WHERE key = ?", (key,))
            else:
                conn.execute(
                    "INSERT INTO app_settings (key, value) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (key, value),
                )

    def close(self) -> None:
        self.conn.close()
