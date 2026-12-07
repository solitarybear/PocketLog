from __future__ import annotations

import os
from datetime import date

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from pocketlog.reports import ReportService
from pocketlog.ui.expense_dialog import ExpenseDialog
from pocketlog.ui.expenses_page import ExpensesPage
from pocketlog.ui.main_window import MainWindow
from pocketlog.ui.widgets import DataBus


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture
def settings(tmp_path):
    return QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)


def test_main_window_builds_all_pages(qapp, db, participants, settings):
    service = ReportService(db)
    service.expenses.add(
        "Today lunch",
        90000,
        date.today(),
        participants["Alice"],
        {participants["Alice"]: 30000, participants["Bob"]: 30000, participants["Carol"]: 30000},
    )
    window = MainWindow(db, settings)
    try:
        assert window.stack.count() == 7
        window.go_to_page(0)
        assert window.stack.currentIndex() == 0
        assert window.dashboard_page.recent_table.rowCount() == 1
        window.go_to_page(1)
        # One date header row plus the expense.
        assert window.expenses_page.table.rowCount() == 2
        assert window.expenses_page.expense_at(1).description == "Today lunch"
        window.go_to_page(2)
        assert window.balances_page.balance_table.rowCount() >= 4
        window.go_to_page(3)
        assert window.settlements_page.history_table.rowCount() == 0
        window.go_to_page(4)
        assert window.reports_page.expense_table.rowCount() == 1
        window.go_to_page(5)
        assert window.settings_page.people_table.rowCount() == 4
        window.set_theme("dark")
        assert settings.value("theme") == "dark"
        window.set_theme("light")
        assert settings.value("theme") == "light"
    finally:
        window.close()


def test_expense_dialog_equal_and_custom_save(qapp, db, participants):
    service = ReportService(db)
    dialog = ExpenseDialog(service, service.participants.list_all())
    dialog.description_edit.setText("Equal dinner")
    dialog.amount_edit.setText("1200")
    dialog._select_all()
    dialog._recompute()
    dialog._save()
    assert dialog.saved
    expense = service.expenses.list_expenses()[0]
    assert expense.amount_paise == 120000
    assert expense.split_type == "equal"
    shares = {share.participant_id: share.share_paise for share in service.expenses.get(expense.id).shares}
    assert shares == {participants["Alice"]: 30000, participants["Bob"]: 30000, participants["Carol"]: 30000, participants["Dinesh"]: 30000}

    custom = ExpenseDialog(service, service.participants.list_all())
    custom.description_edit.setText("Custom dinner")
    custom.amount_edit.setText("100")
    custom.custom_radio.setChecked(True)
    custom._select_all()
    custom._update_custom_summary()
    values = {
        participants["Alice"]: "10.00",
        participants["Bob"]: "20.00",
        participants["Carol"]: "30.00",
        participants["Dinesh"]: "40.00",
    }
    for participant_id, value in values.items():
        custom.participants_table.item(custom._rows[participant_id], 2).setText(value)
    custom._save()
    assert custom.saved
    custom_expense = service.expenses.get(2)
    assert custom_expense.split_type == "custom"
    assert {s.participant_id: s.share_paise for s in custom_expense.shares} == {
        participants["Alice"]: 1000,
        participants["Bob"]: 2000,
        participants["Carol"]: 3000,
        participants["Dinesh"]: 4000,
    }


def test_expense_dialog_custom_remaining_feedback(qapp, db, participants):
    service = ReportService(db)
    dialog = ExpenseDialog(service, service.participants.list_all())
    dialog.amount_edit.setText("100")
    dialog.custom_radio.setChecked(True)
    dialog._select_all()
    for participant_id in dialog._rows:
        dialog.participants_table.item(dialog._rows[participant_id], 2).setText("0.00")
    dialog._update_custom_summary()
    assert "Remaining" in dialog.custom_remaining.text()


def test_new_expense_starts_with_nobody_selected(qapp, db, participants):
    service = ReportService(db)
    dialog = ExpenseDialog(service, service.participants.list_all())
    try:
        assert dialog._selected_ids() == []
        alice_row = dialog._rows[participants["Alice"]]
        dialog.participants_table.cellClicked.emit(alice_row, 0)
        assert dialog._selected_ids() == [participants["Alice"]]
        dialog._select_all()
        assert len(dialog._selected_ids()) == 4
        dialog._clear_selection()
        assert dialog._selected_ids() == []
    finally:
        dialog.close()


def test_new_expense_dialog_uses_default_payer(qapp, db, participants):
    service = ReportService(db)
    dialog = ExpenseDialog(
        service,
        service.participants.list_all(),
        default_payer_id=participants["Carol"],
    )
    try:
        assert dialog.payer_combo.currentData() == participants["Carol"]
    finally:
        dialog.close()


def test_expenses_page_resolves_default_payer(qapp, db, participants):
    service = ReportService(db)
    service.expenses.add(
        "Lunch",
        1000,
        date.today(),
        participants["Bob"],
        {participants["Alice"]: 1000},
    )
    page = ExpensesPage(service, DataBus())
    try:
        page.set_default_payer("recent", None)
        assert page._resolve_default_payer() == participants["Bob"]
        page.set_default_payer("fixed", participants["Carol"])
        assert page._resolve_default_payer() == participants["Carol"]
    finally:
        page.deleteLater()


def test_expense_default_payer_setting_persists(qapp, db, participants, settings):
    window = MainWindow(db, settings)
    try:
        mode_combo = window.settings_page.payer_mode_combo
        mode_combo.setCurrentIndex(mode_combo.findData("fixed"))
        payer_combo = window.settings_page.default_payer_combo
        payer_combo.setCurrentIndex(payer_combo.findData(participants["Carol"]))
        assert settings.value("default_payer_mode") == "fixed"
        assert int(settings.value("default_payer_id")) == participants["Carol"]
        assert window.expenses_page._resolve_default_payer() == participants["Carol"]
    finally:
        window.close()


def test_new_expense_dialog_excludes_inactive_participants(qapp, db, participants):
    service = ReportService(db)
    service.participants.set_active(participants["Bob"], False)
    dialog = ExpenseDialog(service, service.participants.list_all())
    assert participants["Bob"] not in dialog._rows
    assert participants["Alice"] in dialog._rows
    dialog.close()


def test_credit_card_expense_repayment_and_archived_edit(qapp, db, participants, settings):
    window = MainWindow(db, settings)
    s = window.service
    cards = window.settings_page.card_settings
    cards.name_edit.setText('Travel card')
    cards.add_card()
    card_id = s.cards.list()[0]['id']
    dialog = ExpenseDialog(s, s.participants.list_all())
    assert dialog.payment_combo.currentData() is None
    dialog.description_edit.setText('Card dinner')
    dialog.amount_edit.setText('400')
    dialog._select_all()
    dialog.payment_combo.setCurrentIndex(dialog.payment_combo.findData(card_id))
    dialog._save()
    assert dialog.saved
    expense = s.expenses.get(1)
    assert expense.credit_card_id == card_id
    window.bus.changed.emit()
    window.go_to_page(6)
    payment = window.cards_page
    payment.amount_edit.setText('100')
    payment.save_payment()
    assert payment.history_table.rowCount() == 1
    assert '300.00' in payment.cards_table.item(0, 3).text()
    window.go_to_page(1)
    assert window.expenses_page.table.item(1, 5).text() == 'Alice, Bob, Carol, Dinesh'
    assert window.expenses_page.table.item(1, 6).text() == 'Travel card'
    window.go_to_page(4)
    assert window.reports_page.payment_table.item(0, 2).text() == '₹400.00'
    s.cards.set_active(card_id, False)
    new = ExpenseDialog(s, s.participants.list_all())
    assert new.payment_combo.findData(card_id) == -1
    edit = ExpenseDialog(s, s.participants.list_all(), expense)
    assert edit.payment_combo.currentData() == card_id
    edit._save()
    assert edit.saved
    assert s.expenses.get(1).credit_card_id == card_id
    assert edit.date_edit.calendarWidget().minimumWidth() >= 400
    for widget in (dialog, new, edit, window):
        widget.close()
