from __future__ import annotations

import os
import sqlite3
from datetime import date, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QEvent, QSettings
from PySide6.QtWidgets import QApplication

from pocketlog.db import SCHEMA_VERSION, Database
from pocketlog.participants import ORDER_ALPHABETICAL, ORDER_CUSTOM, ORDER_FREQUENT
from pocketlog.reports import ReportService
from pocketlog.ui.expense_dialog import ExpenseDialog
from pocketlog.ui.main_window import MainWindow
from pocketlog.ui.sections import COMPACT, COMPACT_ROWS, FULL, REMEMBER, CollapsibleSection
from pocketlog.ui.widgets import configure_table, make_item
from PySide6.QtWidgets import QTableWidget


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


@pytest.fixture
def settings(tmp_path):
    return QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)


def names(people):
    return [p.name for p in people]


def test_alphabetical_and_custom_order(repos):
    repo = repos["participants"]
    ids = repos["ids"]
    assert names(repo.list_ordered(ORDER_ALPHABETICAL)) == ["Alice", "Bob", "Carol", "Dinesh"]
    # New people go to the end of the custom order.
    assert names(repo.list_ordered(ORDER_CUSTOM)) == ["Alice", "Bob", "Carol", "Dinesh"]
    repo.set_custom_order([ids["Dinesh"], ids["Alice"]])
    assert names(repo.list_ordered(ORDER_CUSTOM)) == ["Dinesh", "Alice", "Bob", "Carol"]
    repo.add("Aaron")
    assert names(repo.list_ordered(ORDER_CUSTOM))[-1] == "Aaron"
    repo.set_active(ids["Dinesh"], False)
    assert names(repo.list_ordered(ORDER_CUSTOM))[-1] == "Dinesh"


def test_frequent_order_uses_current_month(repos):
    repo, expenses, ids = repos["participants"], repos["expenses"], repos["ids"]
    today = date(2026, 12, 15)
    # Alice was busy long ago; Dinesh is busy this month.
    for _ in range(5):
        expenses.add("Old", 100, date(2026, 6, 1), ids["Alice"], {ids["Alice"]: 100})
    for _ in range(2):
        expenses.add("Now", 100, today, ids["Dinesh"], {ids["Dinesh"]: 50, ids["Carol"]: 50})
    expenses.add("Last month", 100, date(2026, 11, 20), ids["Bob"], {ids["Bob"]: 100})
    order = names(repo.list_ordered(ORDER_FREQUENT, today=today))
    assert order[:2] == ["Carol", "Dinesh"] or order[:2] == ["Dinesh", "Carol"]
    assert order[2] == "Bob"  # tie on this month broken by last month
    assert order[3] == "Alice"


def test_participant_net_in_filtered_list(repos):
    expenses, ids = repos["expenses"], repos["ids"]
    expenses.add("Dinner", 900, date.today(), ids["Alice"], {ids["Alice"]: 300, ids["Bob"]: 300, ids["Carol"]: 300})
    expenses.add("Cab", 400, date.today(), ids["Bob"], {ids["Alice"]: 200, ids["Bob"]: 200})
    rows = expenses.list_expenses(participant_id=ids["Alice"], sort="description_asc")
    nets = {r.description: r.participant_net_paise(ids["Alice"]) for r in rows}
    assert nets == {"Cab": -200, "Dinner": 600}
    assert expenses.list_expenses()[0].participant_share_paise is None


def test_v2_database_upgrades_with_backup(tmp_path):
    path = tmp_path / "v2.db"
    db = Database(path)
    db.conn.execute("INSERT INTO participants (name) VALUES ('Zed'), ('amy')")
    db.conn.commit()
    with db.transaction() as conn:
        conn.execute("ALTER TABLE participants DROP COLUMN sort_order")
        conn.execute("ALTER TABLE expenses DROP COLUMN hisaab_done")
        conn.execute("DROP TABLE app_settings")
        conn.execute("ALTER TABLE expenses DROP COLUMN charges_paise")
        conn.execute("ALTER TABLE expenses DROP COLUMN charges_split")
        conn.execute("ALTER TABLE expense_shares DROP COLUMN charge_paise")
        conn.execute("PRAGMA user_version = 2")
    db.close()
    upgraded = Database(path)
    try:
        assert upgraded.conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        from pocketlog.participants import ParticipantRepository
        assert names(ParticipantRepository(upgraded).list_ordered(ORDER_CUSTOM)) == ["amy", "Zed"]
    finally:
        upgraded.close()
    backups = list(tmp_path.glob("v2.db.pre-v3-*.db"))
    assert len(backups) == 1
    with sqlite3.connect(backups[0]) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 2


def _filled_table(rows: int) -> QTableWidget:
    table = QTableWidget()
    configure_table(table, ["Name"])
    table.setRowCount(rows)
    for row in range(rows):
        table.setItem(row, 0, make_item(str(row)))
    return table


def test_section_compact_full_and_collapse(qapp):
    section = CollapsibleSection("test.section", "Test")
    table = _filled_table(12)
    section.body_layout.addWidget(table)
    section.add_table(table)
    section.set_state(COMPACT, False)
    compact = table.height()
    section.toggle_mode()
    assert section.mode == FULL
    assert table.height() > compact
    assert table.height() >= 12 * table.rowHeight(0)
    section.toggle_collapsed()
    assert section.collapsed and section.body.isHidden()
    section.toggle_collapsed()
    assert not section.body.isHidden()
    small = _filled_table(COMPACT_ROWS - 2)
    other = CollapsibleSection("test.small", "Small")
    other.add_table(small)
    assert not other.size_button.isEnabled()


def test_section_policy_and_memory(qapp, db, participants, settings):
    window = MainWindow(db, settings)
    try:
        sections = window.section_store.sections
        keys = {s.key for s in sections}
        assert {"balances.net", "balances.owes", "dashboard.summary", "dashboard.owes",
                "dashboard.recent", "reports.summary", "reports.expenses",
                "settings.participants"} <= keys
        combo = window.settings_page.section_combo
        combo.setCurrentIndex(combo.findData(FULL))
        assert all(s.mode == FULL for s in sections)
        combo.setCurrentIndex(combo.findData(REMEMBER))
        net = next(s for s in sections if s.key == "balances.net")
        net.toggle_mode()
        net.toggle_collapsed()
        assert settings.value("section_layout") == REMEMBER
    finally:
        window.close()
    again = MainWindow(db, settings)
    try:
        net = next(s for s in again.section_store.sections if s.key == "balances.net")
        owes = next(s for s in again.section_store.sections if s.key == "balances.owes")
        assert (net.mode, net.collapsed) == (COMPACT, True)
        assert (owes.mode, owes.collapsed) == (FULL, False)
    finally:
        again.close()


def test_settings_reorder_drives_expense_form(qapp, db, participants, settings):
    window = MainWindow(db, settings)
    try:
        page = window.settings_page
        page.order_combo.setCurrentIndex(page.order_combo.findData(ORDER_CUSTOM))
        assert settings.value("participant_order") == ORDER_CUSTOM
        assert page.up_button.isVisible() or not window.isVisible()
        assert page.people_table.dragEnabled()
        page.people_table.selectRow(3)  # Dinesh
        page._move_selected(-1)
        page._move_selected(-1)
        order = [p.name for p in window.expenses_page.ordered_participants()]
        assert order == ["Alice", "Dinesh", "Bob", "Carol"]
        dialog = ExpenseDialog(window.service, window.expenses_page.ordered_participants())
        try:
            assert [dialog.payer_combo.itemText(i) for i in range(4)] == order
        finally:
            dialog.close()
        page.order_combo.setCurrentIndex(page.order_combo.findData(ORDER_ALPHABETICAL))
        assert not page.people_table.dragEnabled()
    finally:
        window.close()


def test_expenses_page_shows_participant_net(qapp, db, participants, settings):
    service = ReportService(db)
    service.expenses.add("Dinner", 90000, date.today(), participants["Alice"],
                         {participants["Alice"]: 30000, participants["Bob"]: 60000})
    window = MainWindow(db, settings)
    try:
        page = window.expenses_page
        window.go_to_page(1)
        assert page.table.isColumnHidden(3)
        combo = page.filter.participant_combo
        combo.setCurrentIndex(combo.findData(participants["Bob"]))
        page.refresh()
        assert not page.table.isColumnHidden(3)
        assert page.table.horizontalHeaderItem(3).text() == "Bob net"
        assert page.table.item(1, 3).text().startswith("−") or page.table.item(1, 3).text().startswith("-")
        assert "Bob net" in page.footer.text()
    finally:
        window.close()
