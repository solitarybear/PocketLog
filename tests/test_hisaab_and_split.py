"""Hisaab-shared marks, the owner setting, the per-row shares pop-up and the
auto-balancing custom split (07 Dec 2026 plan)."""

from __future__ import annotations

import os
import sqlite3
from datetime import date

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from pocketlog.db import SCHEMA_VERSION, Database
from pocketlog.errors import ValidationError
from pocketlog.money import auto_balance
from pocketlog.reports import ReportService
from pocketlog.ui.expense_details import share_rows
from pocketlog.ui.expense_dialog import ExpenseDialog
from pocketlog.ui.expenses_page import DETAILS_COL, HISAAB_COL, ExpensesPage
from pocketlog.ui.widgets import DataBus

TODAY = date(2026, 12, 7)


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _delete_windows():
    yield
    app = QApplication.instance()
    if app is None:
        return
    for widget in app.topLevelWidgets():
        widget.close()
        widget.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def _add(repos, payer, shares, amount=None, **kwargs):
    ids = repos["ids"]
    share_map = {ids[name]: value for name, value in shares.items()}
    return repos["expenses"].add(
        kwargs.pop("description", "Item"),
        amount if amount is not None else sum(share_map.values()),
        TODAY,
        ids[payer],
        share_map,
        **kwargs,
    )


# ----- custom split arithmetic ------------------------------------------------
def test_auto_balance_shares_what_is_left_equally():
    # 280 rupees between four; one typed 100, the other three share 180.
    assert auto_balance(28000, [1, 2, 3, 4], {1: 10000}) == {1: 10000, 2: 6000, 3: 6000, 4: 6000}


def test_auto_balance_last_person_gets_exact_remainder():
    assert auto_balance(28000, [1, 2, 3, 4], {1: 10000, 2: 5000, 3: 2550}) == {
        1: 10000, 2: 5000, 3: 2550, 4: 10450,
    }


def test_auto_balance_over_total_gives_others_zero_and_keeps_typed():
    assert auto_balance(10000, [1, 2, 3], {1: 12000}) == {1: 12000, 2: 0, 3: 0}


def test_auto_balance_no_typed_is_equal_split_and_sums_to_total():
    shares = auto_balance(10000, [1, 2, 3], {})
    assert sum(shares.values()) == 10000
    assert sorted(shares.values()) == [3333, 3333, 3334]


# ----- storage -------------------------------------------------------------------
def test_v3_database_upgrades_to_v4_with_backup(tmp_path):
    path = tmp_path / "v3.db"
    db = Database(path)
    db.conn.execute("INSERT INTO participants (name) VALUES ('Amy')")
    db.conn.execute(
        "INSERT INTO expenses (description, amount_paise, expense_date, payer_id) "
        "VALUES ('Old', 100, '2026-01-01', 1)"
    )
    db.conn.commit()
    with db.transaction() as conn:
        conn.execute("ALTER TABLE expenses DROP COLUMN hisaab_done")
        conn.execute("DROP TABLE app_settings")
        conn.execute("ALTER TABLE expenses DROP COLUMN charges_paise")
        conn.execute("ALTER TABLE expenses DROP COLUMN charges_split")
        conn.execute("ALTER TABLE expense_shares DROP COLUMN charge_paise")
        conn.execute("PRAGMA user_version = 3")
    db.close()
    upgraded = Database(path)
    try:
        assert upgraded.conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION == 5
        assert upgraded.conn.execute("SELECT hisaab_done FROM expenses").fetchone()[0] == 0
        assert upgraded.get_setting("owner_id") is None
    finally:
        upgraded.close()
    backups = list(tmp_path.glob("v3.db.pre-v4-*.db"))
    assert len(backups) == 1
    with sqlite3.connect(backups[0]) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 3


def test_hisaab_marks_filters_and_update_keeps_mark(repos):
    first = _add(repos, "Alice", {"Alice": 500, "Bob": 500})
    second = _add(repos, "Bob", {"Alice": 300, "Bob": 300}, hisaab_done=True)
    expenses = repos["expenses"]
    assert [e.id for e in expenses.list_expenses(hisaab="pending")] == [first]
    assert [e.id for e in expenses.list_expenses(hisaab="shared")] == [second]
    assert expenses.pending_hisaab_count() == 1

    assert expenses.set_hisaab_done([first, second], True) == 2
    assert expenses.pending_hisaab_count() == 0
    ids = repos["ids"]
    expenses.update(first, "Item edited", 1000, TODAY, ids["Alice"], {ids["Alice"]: 500, ids["Bob"]: 500})
    assert expenses.get(first).hisaab_done is True
    expenses.set_hisaab_done(first, False)
    assert expenses.get(first).hisaab_done is False


def test_owner_only_expenses_count_as_shared(repos):
    ids = repos["ids"]
    people = repos["participants"]
    solo = _add(repos, "Alice", {"Alice": 400})
    with_bob = _add(repos, "Alice", {"Alice": 200, "Bob": 200})
    bob_paid_for_alice = _add(repos, "Bob", {"Alice": 400})
    expenses = repos["expenses"]
    assert expenses.pending_hisaab_count() == 3

    people.set_owner_id(ids["Alice"])
    assert people.owner_id() == ids["Alice"]
    by_id = {e.id: e for e in expenses.list_expenses()}
    assert by_id[solo].owner_only and by_id[solo].hisaab_settled
    assert not by_id[with_bob].owner_only
    # Someone else paid for the owner, so the owner still owes them: not automatic.
    assert not by_id[bob_paid_for_alice].owner_only
    assert expenses.pending_hisaab_count() == 2
    assert solo not in [e.id for e in expenses.list_expenses(hisaab="pending")]
    assert solo in [e.id for e in expenses.list_expenses(hisaab="shared")]

    people.set_owner_id(None)
    assert people.owner_id() is None
    assert expenses.pending_hisaab_count() == 3
    with pytest.raises(ValidationError):
        people.set_owner_id(9999)


def test_share_rows_include_payer_who_is_not_sharing(repos):
    expense_id = _add(repos, "Carol", {"Alice": 600, "Bob": 400})
    rows = share_rows(repos["expenses"].get(expense_id))
    assert rows == [
        ("Alice", 600, 0, -600),
        ("Bob", 400, 0, -400),
        ("Carol", 0, 1000, 1000),
    ]


# ----- expense dialog: custom split ------------------------------------------------
def _dialog(repos):
    service = ReportService(repos["db"])
    return ExpenseDialog(service, service.participants.list_active())


def _share_text(dialog, pid):
    return dialog.participants_table.item(dialog._rows[pid], 2).text()


def test_custom_split_rebalances_others_and_last_gets_remainder(qapp, repos):
    ids = repos["ids"]
    dialog = _dialog(repos)
    dialog.amount_edit.setText("280")
    dialog._select_all()
    dialog.custom_radio.setChecked(True)
    assert {_share_text(dialog, ids[n]) for n in ids} == {"70.00"}

    dialog.participants_table.item(dialog._rows[ids["Alice"]], 2).setText("100")
    assert _share_text(dialog, ids["Alice"]) == "100.00"
    assert [_share_text(dialog, ids[n]) for n in ("Bob", "Carol", "Dinesh")] == ["60.00"] * 3

    dialog.participants_table.item(dialog._rows[ids["Bob"]], 2).setText("50")
    dialog.participants_table.item(dialog._rows[ids["Carol"]], 2).setText("25.50")
    assert _share_text(dialog, ids["Dinesh"]) == "104.50"
    assert "match" in dialog.custom_remaining.text()

    # Clearing a typed share hands it back to the automatic split.
    dialog.participants_table.item(dialog._rows[ids["Carol"]], 2).setText("")
    assert _share_text(dialog, ids["Carol"]) == "65.00"
    assert _share_text(dialog, ids["Dinesh"]) == "65.00"

    # Changing the total re-shares only the automatic part.
    dialog.amount_edit.setText("300")
    assert _share_text(dialog, ids["Alice"]) == "100.00"
    assert _share_text(dialog, ids["Dinesh"]) == "75.00"

    dialog.reset_split_button.click()
    assert {_share_text(dialog, ids[n]) for n in ids} == {"75.00"}


def test_custom_split_unchecking_person_reshares(qapp, repos):
    ids = repos["ids"]
    dialog = _dialog(repos)
    dialog.amount_edit.setText("300")
    dialog._select_all()
    dialog.custom_radio.setChecked(True)
    dialog.participants_table.item(dialog._rows[ids["Alice"]], 2).setText("150")
    dialog._set_row_checked(dialog._rows[ids["Dinesh"]], False)
    assert _share_text(dialog, ids["Dinesh"]) == "—"
    assert [_share_text(dialog, ids[n]) for n in ("Bob", "Carol")] == ["75.00", "75.00"]


def test_custom_split_saves_typed_and_automatic_shares(qapp, repos):
    ids = repos["ids"]
    dialog = _dialog(repos)
    dialog.description_edit.setText("Dinner")
    dialog.amount_edit.setText("280")
    dialog._select_all()
    dialog.custom_radio.setChecked(True)
    dialog.participants_table.item(dialog._rows[ids["Alice"]], 2).setText("100")
    dialog.hisaab_check.setChecked(True)
    dialog._save()
    assert dialog.saved
    saved = repos["expenses"].list_expenses()[0]
    expense = repos["expenses"].get(saved.id)
    assert {s.participant_name: s.share_paise for s in expense.shares} == {
        "Alice": 10000, "Bob": 6000, "Carol": 6000, "Dinesh": 6000,
    }
    assert expense.hisaab_done


def test_editing_custom_expense_keeps_saved_shares(qapp, repos):
    ids = repos["ids"]
    expense_id = _add(repos, "Alice", {"Alice": 1000, "Bob": 3000}, split_type="custom")
    service = ReportService(repos["db"])
    dialog = ExpenseDialog(service, service.participants.list_active(), service.expenses.get(expense_id))
    assert _share_text(dialog, ids["Alice"]) == "10.00"
    assert _share_text(dialog, ids["Bob"]) == "30.00"
    dialog.amount_edit.setText("50")
    # Both were typed when saved, so neither changes; the summary shows the gap.
    assert _share_text(dialog, ids["Bob"]) == "30.00"
    assert "Remaining" in dialog.custom_remaining.text()


# ----- expenses page ---------------------------------------------------------------
def test_expenses_page_hisaab_toggle_popup_and_bulk_mark(qapp, repos, monkeypatch):
    service = ReportService(repos["db"])
    first = _add(repos, "Alice", {"Alice": 500, "Bob": 500}, description="Cab")
    _add(repos, "Bob", {"Bob": 300, "Carol": 300}, description="Tea")
    page = ExpensesPage(service, DataBus())
    page.refresh()
    # Same date: one header row plus two expenses.
    assert page.table.rowCount() == 3
    assert page.expense_at(0) is None
    assert "2 hisaab not shared" in page.footer.text()
    row = page.row_of(first)
    assert page.table.item(row, 1).background().style() == Qt.BrushStyle.NoBrush

    page._cell_clicked(row, HISAAB_COL)
    assert service.expenses.get(first).hisaab_done
    page.refresh()
    assert "1 hisaab not shared" in page.footer.text()

    page.hisaab_combo.setCurrentIndex(page.hisaab_combo.findData("pending"))
    assert page.table.rowCount() == 2
    assert page.table.item(1, 1).text() == "Tea"

    popup = page.show_shares(1)
    assert popup is not None and popup.table.rowCount() == 2
    popup.close()
    assert page.show_shares(0) is None
    page._cell_clicked(1, DETAILS_COL)

    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    page.mark_shown_shared()
    page.refresh()
    assert page.table.rowCount() == 0
    assert service.expenses.pending_hisaab_count() == 0


def test_owner_only_rows_cannot_be_toggled(qapp, repos):
    service = ReportService(repos["db"])
    ids = repos["ids"]
    solo = _add(repos, "Alice", {"Alice": 500})
    service.participants.set_owner_id(ids["Alice"])
    page = ExpensesPage(service, DataBus())
    page.refresh()
    assert "not shared" not in page.footer.text()
    row = page.row_of(solo)
    page._cell_clicked(row, HISAAB_COL)
    assert service.expenses.get(solo).hisaab_done is False
    assert "nobody to tell" in page.table.item(row, HISAAB_COL).toolTip()


def test_expenses_grouped_by_date_with_day_totals(qapp, repos):
    ids = repos["ids"]
    expenses = repos["expenses"]
    for day, desc, amount in ((2, "Lunch", 30000), (2, "Tea", 6000), (1, "Cab", 45000)):
        expenses.add(desc, amount, date(2026, 11, day), ids["Alice"], {ids["Alice"]: amount})
    page = ExpensesPage(ReportService(repos["db"]), DataBus())
    page.refresh()
    assert page.table.isColumnHidden(0)
    texts = [page.table.item(r, 1).text() for r in range(page.table.rowCount())]
    assert texts[0].startswith("2 November 2026") and "(2 expenses)" in texts[0]
    assert texts[1:3] == ["Lunch", "Tea"] or texts[1:3] == ["Tea", "Lunch"]
    assert texts[3].startswith("1 November 2026") and "(1 expense)" in texts[3]
    assert texts[4] == "Cab"
    assert page.table.item(0, 2).text() == "₹360.00"
    from pocketlog.ui.theme import DAY_HEADER
    assert page.table.item(0, 1).foreground().color().name() == DAY_HEADER["light"]["text"]
    page.set_theme("dark")
    assert page.table.item(0, 1).foreground().color().name() == DAY_HEADER["dark"]["text"]
    assert page.table.item(0, 1).background().color().name() == DAY_HEADER["dark"]["band"]
    # Header rows cannot be selected, so Edit/Delete stay off.
    assert not page.table.item(0, 1).flags() & Qt.ItemFlag.ItemIsSelectable

    # Sorting by amount shows a flat list with the Date column back.
    page.sort_combo.setCurrentIndex(page.sort_combo.findData("amount_desc"))
    assert not page.table.isColumnHidden(0)
    assert page.table.rowCount() == 3
    assert [page.table.item(r, 1).text() for r in range(3)] == ["Cab", "Lunch", "Tea"]


def test_day_label_is_the_date_only():
    from pocketlog.ui.expenses_page import day_label
    assert day_label(date(2026, 12, 6)) == "6 December 2026"
    assert day_label(date(2026, 1, 1)) == "1 January 2026"
