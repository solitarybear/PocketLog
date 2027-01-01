from __future__ import annotations

import os
from datetime import date

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QCoreApplication, QDate, QEvent, QPoint, QSettings, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QTableView

from pocketlog.reports import ReportService
from pocketlog.ui.expense_dialog import ExpenseDialog
from pocketlog.ui.expenses_page import ExpensesPage
from pocketlog.ui.main_window import MainWindow
from pocketlog.ui.messages import MessagePopup, ask_text, confirm
from pocketlog.ui.widgets import DataBus, DatePopup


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
        # The date strip is clearly lower than an expense row.
        table = window.expenses_page.table
        assert table.rowHeight(0) <= table.rowHeight(1) * 0.8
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


def test_expense_popup_covers_window_and_blocks_closing(qapp, db, participants, settings):
    window = MainWindow(db, settings)
    window.show()
    dialog = ExpenseDialog(
        window.service, window.service.participants.list_all(), parent=window.expenses_page
    )
    dialog.show()
    try:
        assert dialog.geometry().bottomRight() == window.rect().bottomRight()
        assert dialog.y() == window.title_bar.height()
        window.resize(1300, 850)
        qapp.processEvents()
        assert dialog.geometry().bottomRight() == window.rect().bottomRight()
        assert dialog.y() == window.title_bar.height()
        assert dialog.panel.width() > window.width() * 0.9
        window.close()
        assert window.isVisible() and dialog.isVisible()
    finally:
        dialog.reject()
    window.close()
    assert not window.isVisible()


def test_window_uses_its_own_title_bar(qapp, db, participants, settings):
    window = MainWindow(db, settings)
    window.show()
    try:
        assert window.windowFlags() & Qt.WindowType.FramelessWindowHint
        bar = window.title_bar
        bar.maximize_button.click()
        assert window.isMaximized()
        assert window.corner_radius() == 0
        assert bar.maximize_button.toolTip() == "Restore"
        bar.maximize_button.click()
        assert not window.isMaximized()
        assert window.corner_radius() > 0
        bar.minimize_button.click()
        assert window.isMinimized()
        window.showNormal()
        bar.close_button.click()
        assert not window.isVisible()
    finally:
        window.close()


def _when_open(window, act):
    """Run ``act(popup)`` once the popup opened by the next call is showing."""

    def run():
        popup = next(p for p in window.findChildren(MessagePopup) if p.isVisible())
        try:
            act(popup)
        finally:
            if popup.isVisible():
                popup.reject()

    QTimer.singleShot(0, run)


def test_popup_closes_when_previous_focus_is_gone(qapp, db, participants, settings):
    window = MainWindow(db, settings)
    window.show()
    try:
        popup = MessagePopup(window, "Note", "Text")
        gone = QPushButton()
        popup._return_focus = gone
        gone.deleteLater()
        QCoreApplication.sendPostedEvents(gone, QEvent.Type.DeferredDelete)
        popup.show()
        popup.reject()
        assert not popup.isVisible()
    finally:
        window.close()


def test_small_popups_answer_and_default_to_cancel(qapp, db, participants, settings):
    window = MainWindow(db, settings)
    window.show()
    try:
        _when_open(window, lambda p: p.action_button.click())
        assert confirm(window, "Delete?", "Gone for good.", "Delete", danger=True)
        # Enter and Esc both leave things as they are.
        for key in (Qt.Key.Key_Return, Qt.Key.Key_Escape):
            _when_open(window, lambda p, k=key: QTest.keyClick(p.cancel_button, k))
            assert not confirm(window, "Delete?", "Gone for good.", "Delete", danger=True)

        def rename(popup):
            editor = popup.focusWidget()
            QTest.keyClicks(editor, "Bobby")
            QTest.keyClick(editor, Qt.Key.Key_Return)

        def fits(popup):
            assert popup.panel.height() >= popup.panel_layout.minimumSize().height()
            rename(popup)

        _when_open(window, fits)
        assert ask_text(window, "Edit participant", "Participant name", "Bob") == "Bobby"
        _when_open(window, lambda p: p.cancel_button.click())
        assert ask_text(window, "Edit participant", "Participant name", "Bob") is None
    finally:
        window.close()


def test_tab_goes_from_description_to_amount(qapp, db, participants, settings):
    window = MainWindow(db, settings)
    window.show()
    dialog = ExpenseDialog(
        window.service, window.service.participants.list_all(), parent=window.expenses_page
    )
    dialog.show()
    try:
        dialog.description_edit.setFocus()
        QTest.keyClick(dialog.description_edit, Qt.Key.Key_Tab)
        assert dialog.focusWidget() is dialog.amount_edit
        QTest.keyClick(dialog.amount_edit, Qt.Key.Key_Tab)
        assert dialog.focusWidget() is dialog.date_edit
    finally:
        dialog.reject()
        window.close()


def test_today_and_yesterday_buttons(qapp, db, participants):
    service = ReportService(db)
    dialog = ExpenseDialog(service, service.participants.list_all())
    today, yesterday = dialog.day_buttons[0], dialog.day_buttons[-1]
    now = QDate.currentDate()
    assert today.isChecked() and not yesterday.isChecked()
    for _ in range(2):  # clicking again keeps yesterday selected
        yesterday.click()
        assert dialog.date_edit.date() == now.addDays(-1)
        assert yesterday.isChecked() and not today.isChecked()
    today.click()
    assert dialog.date_edit.date() == now and today.isChecked()
    dialog.date_edit.setDate(now.addDays(-5))
    assert not today.isChecked() and not yesterday.isChecked()
    dialog.close()


def test_date_popup_picks_a_day(qapp, db, participants, settings):
    window = MainWindow(db, settings)
    window.show()
    dialog = ExpenseDialog(
        window.service, window.service.participants.list_all(), parent=window.expenses_page
    )
    dialog.show()
    try:
        edit = dialog.date_edit
        edit.setDate(QDate(2026, 12, 9))
        arrow = QPoint(edit.width() - 12, edit.height() // 2)
        QTest.mouseClick(edit, Qt.MouseButton.LeftButton, pos=arrow)
        calendar = edit.calendarWidget()
        assert isinstance(calendar, DatePopup) and calendar.isVisible()
        days = calendar.findChild(QTableView, "qt_calendar_calendarview")
        # Row 0 is the weekday names; 15 December 2026 is a Tuesday.
        cell = next(
            days.visualRect(days.model().index(row, column)).center()
            for row in range(1, 7)
            for column in range(7)
            if days.model().index(row, column).data() == 15
        )
        QTest.mouseClick(days.viewport(), Qt.MouseButton.LeftButton, pos=cell)
        assert edit.date() == QDate(2026, 12, 15)
        assert not calendar.isVisible()
    finally:
        dialog.reject()
        window.close()
