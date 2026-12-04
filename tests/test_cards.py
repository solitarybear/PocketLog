from datetime import date
import sqlite3

import pytest

from pocketlog.cards import CardRepository
from pocketlog.db import Database, SCHEMA, SCHEMA_VERSION
from pocketlog.errors import ValidationError, NotFoundError
from pocketlog.reports import ALL_TIME, ReportService, resolve_period


def test_card_repayment_never_double_counts_spending_or_group_balances(repos):
    service = repos['reports']
    a, b = repos['ids']['Alice'], repos['ids']['Bob']
    card = service.cards.save('Travel')
    expense = service.expenses.add('Trip', 10001, '2026-11-01', a, {a: 5001, b: 5000}, credit_card_id=card)
    service.expenses.add('Cash lunch', 2000, '2026-11-02', b, {b: 2000})
    before = service.balance_report()
    payment = service.cards.add_payment(card, 6000, '2026-11-03')
    assert service.balance_report() == before
    assert service.period_report(resolve_period(ALL_TIME)).total_paise == 12001
    account = service.cards.list()[0]
    assert account['spent_paise'] - account['repaid_paise'] == 4001
    assert service.expenses.get(expense).credit_card_id == card
    assert len(service.settlements.list()) == 0
    service.cards.delete_payment(payment)
    assert service.cards.list()[0]['repaid_paise'] == 0
    service.expenses.delete(expense)
    assert service.cards.list()[0]['spent_paise'] == 0


def test_card_edit_archive_and_participant_search(repos):
    s, a, b = repos['reports'], repos['ids']['Alice'], repos['ids']['Bob']
    card = s.cards.save('Travel')
    expense = s.expenses.add('Trip', 100, '2026-11-01', a, {b: 100}, credit_card_id=card)
    s.cards.save('Renamed', card)
    s.cards.set_active(card, False)
    s.expenses.update(expense, 'Trip edit', 200, '2026-11-01', a, {b: 200}, credit_card_id=card)
    assert s.cards.list()[0]['spent_paise'] == 200
    summary = s.expenses.list_expenses(search='Bob')[0]
    assert summary.participant_names == 'Bob'
    assert summary.payment_name == 'Renamed'
    with pytest.raises(ValidationError):
        s.expenses.add('New trip', 100, '2026-11-02', a, {b: 100}, credit_card_id=card)
    s.expenses.update(expense, 'Paid via savings', 200, '2026-11-01', a, {b: 200})
    assert s.expenses.get(expense).credit_card_id is None
    assert s.cards.list()[0]['spent_paise'] == 0
    s.cards.set_active(card, True)
    s.cards.add_payment(card, 300, '2026-11-02')
    assert s.cards.list()[0]['spent_paise'] - s.cards.list()[0]['repaid_paise'] == -300


def test_card_validation(db):
    cards = CardRepository(db)
    card = cards.save(' Travel ')
    for name in ['', 'travel', 'x' * 81]:
        with pytest.raises(ValidationError):
            cards.save(name)
    for amount in [0, -1, True, 1.5, 2**63]:
        with pytest.raises(ValidationError):
            cards.add_payment(card, amount, date.today())
    for bad_card in [None, True, 999]:
        with pytest.raises(ValidationError):
            cards.add_payment(bad_card, 100, date.today())
    with pytest.raises(ValidationError):
        cards.add_payment(card, 100, 'bad-date')
    with pytest.raises(NotFoundError):
        cards.delete_payment(999)
    assert cards.payments() == []


def make_v1(path):
    with sqlite3.connect(path) as conn:
        conn.executescript(SCHEMA)
        conn.execute('PRAGMA user_version = 1')
        conn.execute("INSERT INTO participants(id,name) VALUES (1,'Alice')")
        conn.execute("INSERT INTO expenses(id,description,amount_paise,expense_date,payer_id) VALUES (1,'Old',1001,'2026-01-01',1)")
        conn.execute('INSERT INTO expense_shares VALUES (1,1,1001)')


def test_upgrade_preserves_old_records_and_reopens(tmp_path):
    path = tmp_path / 'legacy.db'
    make_v1(path)
    for _ in range(2):
        db = Database(path)
        try:
            expense = ReportService(db).expenses.get(1)
            assert expense.amount_paise == 1001
            assert expense.shares[0].share_paise == 1001
            assert expense.credit_card_id is None
            assert expense.payment_name == 'Savings account'
            assert db.conn.execute('PRAGMA user_version').fetchone()[0] == SCHEMA_VERSION
            assert db.conn.execute('PRAGMA foreign_key_check').fetchall() == []
        finally:
            db.close()
    backups = list(tmp_path.glob('legacy.db.pre-v2-*.db'))
    assert len(backups) == 1
    with sqlite3.connect(backups[0]) as conn:
        assert conn.execute('PRAGMA user_version').fetchone()[0] == 1
        assert conn.execute('SELECT amount_paise FROM expenses').fetchone()[0] == 1001


def test_backup_includes_wal_and_never_overwrites(repos, tmp_path):
    db = repos['db']
    cards = CardRepository(db)
    card = cards.save('Travel')
    cards.add_payment(card, 123, date.today())
    target = tmp_path / 'backup.db'
    db.backup(target)
    snapshot = Database(target)
    try:
        assert CardRepository(snapshot).payments()[0]['amount_paise'] == 123
        assert snapshot.conn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    finally:
        snapshot.close()
    with pytest.raises(FileExistsError):
        db.backup(target)
    with pytest.raises(FileExistsError):
        db.backup(db.path)
    assert cards.payments()[0]['amount_paise'] == 123


def test_failed_upgrade_rolls_back_schema_changes(tmp_path):
    path = tmp_path / 'failure.db'
    make_v1(path)

    class BlockedMigration(Database):
        def _migrate(self):
            self.conn.set_authorizer(lambda action, *_: sqlite3.SQLITE_DENY if action == sqlite3.SQLITE_ALTER_TABLE else sqlite3.SQLITE_OK)
            super()._migrate()

    with pytest.raises(sqlite3.DatabaseError):
        BlockedMigration(path)
    with sqlite3.connect(path) as conn:
        assert conn.execute('PRAGMA user_version').fetchone()[0] == 1
        assert conn.execute("SELECT name FROM sqlite_master WHERE name = 'credit_cards'").fetchone() is None
        assert conn.execute('SELECT amount_paise FROM expenses').fetchone()[0] == 1001
    recovered = Database(path)
    recovered.close()
