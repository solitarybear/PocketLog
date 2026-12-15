"""Extra charges (delivery / convenience fee) shared on top of the split (16 Dec 2026 plan)."""

from __future__ import annotations

import os
import sqlite3
from datetime import date

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from pocketlog.db import Database
from pocketlog.errors import ValidationError
from pocketlog.money import split_charges
from pocketlog.reports import ReportService
from pocketlog.ui.expense_details import ExpenseSharesPopup
from pocketlog.ui.expense_dialog import ExpenseDialog
from pocketlog.ui.expenses_page import CHARGES_COL, ExpensesPage
from pocketlog.ui.widgets import DataBus


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_equal_charges_round_up_and_payer_absorbs():
    # ₹12 among five, payer is 1: four pay ₹3, payer ₹0.
    assert split_charges(1200, {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}, 1) == {1: 0, 2: 300, 3: 300, 4: 300, 5: 300}


def test_payer_share_of_charges_may_go_negative():
    assert split_charges(100, {1: 0, 2: 0, 3: 0}, 1) == {1: -100, 2: 100, 3: 100}


def test_paise_unit_and_payer_not_sharing():
    # Payer 9 is not sharing, so the first sharer absorbs.
    assert split_charges(1000, {1: 0, 2: 0, 3: 0}, 9, unit=1) == {1: 332, 2: 334, 3: 334}


def test_proportional_charges_follow_base_shares():
    result = split_charges(1000, {1: 10000, 2: 30000}, 1, "proportional")
    assert result == {1: 200, 2: 800}
    assert sum(split_charges(777, {1: 1, 2: 2, 3: 4}, 2, "proportional", 1).values()) == 777


def test_repository_stores_charges_and_rejects_bad_ones(repos):
    ids = repos["ids"]
    exp = repos["expenses"]
    shares = {ids["Alice"]: 5000, ids["Bob"]: 6000}
    expense_id = exp.add("Pizza", 11000, date(2026, 12, 16), ids["Alice"], shares,
                         charges={ids["Alice"]: 0, ids["Bob"]: 1000})
    expense = exp.get(expense_id)
    assert expense.charges_paise == 1000
    assert {s.participant_name: s.charge_paise for s in expense.shares} == {"Alice": 0, "Bob": 1000}
    assert exp.list_expenses()[0].charges_paise == 1000
    with pytest.raises(ValidationError):
        exp.add("Bad", 11000, date(2026, 12, 16), ids["Alice"], shares, charges={ids["Carol"]: 100})
    with pytest.raises(ValidationError):
        exp.add("Bad", 11000, date(2026, 12, 16), ids["Alice"], shares, charges={ids["Bob"]: 7000})


def test_v4_database_upgrades_to_v5_with_backup(tmp_path):
    path = tmp_path / "v4.db"
    db = Database(path)
    with db.transaction() as conn:
        conn.execute("ALTER TABLE expenses DROP COLUMN charges_paise")
        conn.execute("ALTER TABLE expenses DROP COLUMN charges_split")
        conn.execute("ALTER TABLE expense_shares DROP COLUMN charge_paise")
        conn.execute("PRAGMA user_version = 4")
    db.close()
    Database(path).close()
    backups = list(tmp_path.glob("v4.db.pre-v5-*.db"))
    assert len(backups) == 1
    with sqlite3.connect(path) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 5
        conn.execute("SELECT charges_paise, charges_split FROM expenses").fetchall()


def test_dialog_shares_charges_and_saves(qapp, repos):
    ids = repos["ids"]
    service = ReportService(repos["db"])
    dialog = ExpenseDialog(service, service.participants.list_active())
    dialog.description_edit.setText("Food delivery")
    dialog.amount_edit.setText("412")
    dialog.charges_edit.setText("12")
    dialog.payer_combo.setCurrentIndex(dialog.payer_combo.findData(ids["Alice"]))
    dialog._select_all()
    # ₹400 split equally = ₹100 each; ₹12 charges among four = ₹3 each.
    assert not dialog.participants_table.isColumnHidden(3)
    assert dialog.participants_table.item(dialog._rows[ids["Bob"]], 4).text() == "₹103.00"
    dialog._save()
    assert dialog.saved
    expense = service.expenses.get(service.expenses.list_expenses()[0].id)
    assert expense.charges_paise == 1200
    assert {s.participant_name: (s.share_paise, s.charge_paise) for s in expense.shares} == {
        "Alice": (10300, 300), "Bob": (10300, 300), "Carol": (10300, 300), "Dinesh": (10300, 300),
    }
    # Editing shows the split without charges again.
    edit = ExpenseDialog(service, service.participants.list_active(), expense)
    assert edit.charges_edit.text() == "12.00"
    assert edit.participants_table.item(edit._rows[ids["Bob"]], 2).text() == "₹100.00"

    page = ExpensesPage(service, DataBus())
    page.refresh()
    assert not page.table.isColumnHidden(CHARGES_COL)
    popup = ExpenseSharesPopup(expense, False, False)
    assert popup.table.columnCount() == 6


def test_dialog_custom_split_with_proportional_charges(qapp, repos):
    ids = repos["ids"]
    service = ReportService(repos["db"])
    dialog = ExpenseDialog(service, service.participants.list_active())
    dialog.description_edit.setText("Groceries")
    dialog.amount_edit.setText("410")
    dialog.charges_edit.setText("10")
    dialog.charges_prop_radio.setChecked(True)
    dialog.payer_combo.setCurrentIndex(dialog.payer_combo.findData(ids["Alice"]))
    for name in ("Alice", "Bob"):
        dialog._set_row_checked(dialog._rows[ids[name]], True)
    dialog.custom_radio.setChecked(True)
    dialog.participants_table.item(dialog._rows[ids["Bob"]], 2).setText("300")
    assert dialog.participants_table.item(dialog._rows[ids["Alice"]], 2).text() == "100.00"
    dialog._save()
    assert dialog.saved
    expense = service.expenses.get(service.expenses.list_expenses()[0].id)
    assert expense.charges_split == "proportional"
    assert {s.participant_name: s.charge_paise for s in expense.shares} == {"Alice": 200, "Bob": 800}  # ₹7.50 rounds up to ₹8
