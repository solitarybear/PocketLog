from __future__ import annotations

from datetime import date
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QPoint, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from ..errors import ValidationError
from ..expenses import SORT_LABELS, SORT_OPTIONS
from ..money import format_inr
from ..participants import ORDER_ALPHABETICAL, ORDER_MODES
from ..reports import ALL_TIME, ReportService
from .expense_dialog import ExpenseDialog
from .messages import confirm, show_message
from .theme import DAY_HEADER
from .expense_details import ExpenseSharesPopup
from .period_filter import PeriodFilterWidget
from .widgets import (
    BADGE_ROLE,
    BandDelegate,
    DataBus,
    clear_table,
    configure_table,
    display_date,
    make_item,
    money_item,
    page_header,
    participant_net_item,
    row_id,
    selected_row,
)


CHARGES_COL = 7
HISAAB_COL = 8
DETAILS_COL = 9
HISAAB_FILTERS = (
    (None, "Hisaab: all"),
    ("pending", "Hisaab: not shared"),
    ("shared", "Hisaab: shared"),
)


# Sorts where expenses are grouped under a header row per date.
DATE_SORTS = ("date_desc", "date_asc")


def day_label(day: date) -> str:
    """The date alone, e.g. '6 December 2026'."""
    return f"{day.day} {day:%B %Y}"


@lru_cache(maxsize=None)
def _icon(name: str) -> QIcon:
    return QIcon(str(Path(__file__).resolve().parent / "assets" / name))


# Date strips only divide the list, so they are clearly lower than expense rows (42).
DAY_STRIP_HEIGHT = 26


class ExpensesPage(QWidget):
    def __init__(self, service: ReportService, bus: DataBus, parent=None):
        super().__init__(parent)
        self.service = service
        self.bus = bus
        self.default_payer_mode = "recent"
        self.default_payer_id: int | None = None
        self.participant_order = ORDER_ALPHABETICAL
        self.theme = "light"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 24)
        layout.setSpacing(14)

        header, _ = page_header(
            "Expenses",
            "Your shared spending, with everyone involved and how you paid.",
        )
        header_row = QHBoxLayout()
        header_row.addWidget(header, 1)
        self.add_button = QPushButton("+  Add expense")
        self.add_button.setObjectName("primary")
        self.edit_button = QPushButton("Edit")
        self.edit_button.setObjectName("secondary")
        self.delete_button = QPushButton("Delete")
        self.delete_button.setObjectName("danger")
        header_row.addWidget(self.add_button)
        header_row.addWidget(self.edit_button)
        header_row.addWidget(self.delete_button)
        layout.addLayout(header_row)

        self.filter = PeriodFilterWidget(
            service.participants.list_all(), default_preset=ALL_TIME
        )
        self.filter.applied.connect(self.refresh)
        layout.addWidget(self.filter)

        search_row = QHBoxLayout()
        search_row.setSpacing(8)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search description, notes or participant…")
        self.search_edit.setClearButtonEnabled(True)
        self.sort_combo = QComboBox()
        for key in SORT_OPTIONS:
            self.sort_combo.addItem(SORT_LABELS[key], key)
        self.hisaab_combo = QComboBox()
        for key, label in HISAAB_FILTERS:
            self.hisaab_combo.addItem(label, key)
        self.hisaab_combo.setToolTip("Show only expenses you still need to tell people about, or only shared ones.")
        self.mark_shared_button = QPushButton("Mark shown as shared")
        self.mark_shared_button.setObjectName("secondary")
        self.mark_shared_button.setToolTip("Mark every listed expense whose hisaab is not shared yet as shared.")
        search_row.addWidget(self.search_edit, 1)
        search_row.addWidget(self.hisaab_combo)
        search_row.addWidget(QLabel("Sort"))
        search_row.addWidget(self.sort_combo)
        search_row.addWidget(self.mark_shared_button)
        layout.addLayout(search_row)

        self.table = QTableWidget()
        configure_table(
            self.table,
            ["Date", "Description", "Amount", "Net", "Paid by", "Shared with", "Payment method",
             "Charges", "Hisaab", ""],
        )
        self.table.setItemDelegate(BandDelegate(self.table))
        # Qt would otherwise hold the strips at its own minimum row height.
        self.table.verticalHeader().setMinimumSectionSize(DAY_STRIP_HEIGHT)
        header_view = self.table.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header_view.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(5, QHeaderView.ResizeMode.Interactive)
        header_view.resizeSection(5, 180)
        header_view.setSectionResizeMode(6, QHeaderView.ResizeMode.Interactive)
        header_view.resizeSection(6, 170)
        header_view.setSectionResizeMode(CHARGES_COL, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeaderItem(CHARGES_COL).setToolTip(
            "Delivery / convenience / service charges included in the amount.")
        header_view.setSectionResizeMode(HISAAB_COL, QHeaderView.ResizeMode.Fixed)
        header_view.resizeSection(HISAAB_COL, 78)
        header_view.setSectionResizeMode(DETAILS_COL, QHeaderView.ResizeMode.Fixed)
        header_view.resizeSection(DETAILS_COL, 44)
        self.table.setIconSize(QSize(18, 18))
        self.table.horizontalHeaderItem(HISAAB_COL).setToolTip(
            "Click the icon to mark whether everyone in the expense has been told.")
        self.table.setColumnHidden(3, True)
        self.participant_note = QLabel("")
        self.participant_note.setObjectName("muted")
        self.participant_note.setWordWrap(True)
        self.participant_note.setVisible(False)
        layout.addWidget(self.participant_note)
        layout.addWidget(self.table, 1)

        self.footer = QLabel("")
        self.footer.setObjectName("muted")
        layout.addWidget(self.footer)

        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(250)
        self.search_timer.timeout.connect(self.refresh)

        self.search_edit.textChanged.connect(lambda _: self.search_timer.start())
        self.sort_combo.currentIndexChanged.connect(self.refresh)
        self.hisaab_combo.currentIndexChanged.connect(self.refresh)
        self.mark_shared_button.clicked.connect(self.mark_shown_shared)
        self.table.cellClicked.connect(self._cell_clicked)
        self._expenses = []
        self._row_expense: dict = {}
        self.add_button.clicked.connect(self.add_expense)
        self.edit_button.clicked.connect(self.edit_expense)
        self.delete_button.clicked.connect(self.delete_expense)
        self.table.itemDoubleClicked.connect(lambda _: self.edit_expense())
        self.table.itemSelectionChanged.connect(self._update_buttons)
        self.bus.changed.connect(self.refresh)

        self._update_buttons()

    def refresh(self) -> None:
        self.filter.refresh_participants(self.service.participants.list_all())
        try:
            period = self.filter.period()
        except ValidationError as exc:
            show_message(self, "Invalid filter", str(exc))
            return
        participant_id = self.filter.participant_id()
        person = None
        if participant_id is not None:
            try:
                person = self.service.participants.get(participant_id).name
            except ValidationError:
                participant_id = None
        expenses = self.service.expenses.list_expenses(
            start=period.start,
            end=period.end,
            participant_id=participant_id,
            search=self.search_edit.text(),
            sort=self.sort_combo.currentData(),
            hisaab=self.hisaab_combo.currentData(),
        )
        self._expenses = expenses
        clear_table(self.table)
        self.table.setColumnHidden(3, person is None)
        if person is not None:
            self.table.setHorizontalHeaderItem(3, make_item(f"{person} net", align_right=True))
            self.participant_note.setText(
                f"{person} net: green + means {person} paid more than their share "
                f"(others owe them); red − means someone else paid for {person}."
            )
        self.participant_note.setVisible(person is not None)
        grouped = self.sort_combo.currentData() in DATE_SORTS
        # With date grouping the date lives in the header row, so hide the column.
        self.table.setColumnHidden(0, grouped)
        self.table.setColumnHidden(CHARGES_COL, not any(e.charges_paise for e in expenses))
        self._row_expense = {}
        days: dict[date, list] = {}
        for expense in expenses:
            days.setdefault(expense.expense_date, []).append(expense)
        row_count = len(expenses) + (len(days) if grouped else 0)
        self.table.setRowCount(row_count)
        total = 0
        person_total = 0
        pending = 0
        row = 0
        seen_days: set[date] = set()
        for expense in expenses:
            if grouped and expense.expense_date not in seen_days:
                seen_days.add(expense.expense_date)
                self._add_day_header(row, expense.expense_date, days[expense.expense_date])
                row += 1
            self._row_expense[row] = expense
            total += expense.amount_paise
            if person is not None:
                net = expense.participant_net_paise(participant_id) or 0
                person_total += net
                share = expense.participant_share_paise or 0
                self.table.setItem(row, 3, participant_net_item(net, net + share, share, person))
            self.table.setItem(row, 0, make_item(display_date(expense.expense_date), data=expense.id))
            self.table.setItem(
                row,
                1,
                make_item(
                    expense.description,
                    tooltip=f"{expense.description} · {expense.split_type.title()} split\n{expense.notes}",
                ),
            )
            self.table.setItem(row, 2, money_item(expense.amount_paise))
            self.table.setItem(row, 4, make_item(expense.payer_name))
            self.table.setItem(
                row,
                5,
                make_item(expense.participant_names, tooltip=expense.participant_names),
            )
            self.table.setItem(
                row,
                6,
                make_item(expense.payment_name, tooltip=expense.payment_name),
            )
            self.table.setItem(
                row, CHARGES_COL,
                money_item(expense.charges_paise) if expense.charges_paise else make_item(""),
            )
            self.table.setItem(row, HISAAB_COL, self._hisaab_item(expense))
            details = make_item("", tooltip="Show everyone's share")
            details.setIcon(_icon("row-details.svg"))
            details.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, DETAILS_COL, details)
            if not expense.hisaab_settled:
                pending += 1
            row += 1
        footer = (
            f"{len(expenses)} expense{'s' if len(expenses) != 1 else ''} · "
            f"Total {format_inr(total)} · {period.label}"
        )
        if person is not None:
            footer += f" · {person} net {format_inr(person_total, show_sign=True)}"
        if pending:
            footer += f" · {pending} hisaab not shared"
        self.footer.setText(footer)
        self.mark_shared_button.setEnabled(pending > 0)
        self._update_buttons()

    def _add_day_header(self, row: int, day: date, expenses: list) -> None:
        """A non-selectable row naming the date, with that day's count and total."""
        colors = DAY_HEADER.get(self.theme, DAY_HEADER["light"])
        count = len(expenses)
        label = make_item(
            f"{day_label(day)}   ({count} expense{'s' if count != 1 else ''})",
            bold=True,
            color=colors["text"],
        )
        day_total = make_item(
            format_inr(sum(e.amount_paise for e in expenses)),
            align_right=True,
            bold=True,
            color=colors["badge_text"],
            tooltip=f"Total for {day_label(day)}",
        )
        day_total.setData(BADGE_ROLE, colors["badge"])
        for column in range(self.table.columnCount()):
            item = {1: label, 2: day_total}.get(column) or make_item("")
            item.setFlags(Qt.ItemFlag.ItemIsEnabled)
            item.setBackground(QColor(colors["band"]))
            self.table.setItem(row, column, item)
        self.table.setRowHeight(row, DAY_STRIP_HEIGHT)

    def expense_at(self, row: int):
        """The expense shown on ``row``, or None for a date header row."""
        return self._row_expense.get(row)

    def row_of(self, expense_id: int) -> int | None:
        for row, expense in self._row_expense.items():
            if expense.id == expense_id:
                return row
        return None

    @staticmethod
    def _hisaab_item(expense):
        item = make_item("")
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        if expense.owner_only:
            item.setIcon(_icon("hisaab-solo.svg"))
            item.setToolTip("Only you paid and shared this, so there is nobody to tell.")
        elif expense.hisaab_done:
            item.setIcon(_icon("hisaab-done.svg"))
            item.setToolTip("Hisaab shared with everyone. Click to mark it as not shared.")
        else:
            item.setIcon(_icon("hisaab-pending.svg"))
            item.setToolTip("Hisaab not shared yet. Click once you have told everyone.")
        return item

    def _cell_clicked(self, row: int, column: int) -> None:
        expense = self.expense_at(row)
        if expense is None:
            return
        if column == HISAAB_COL:
            self.toggle_hisaab(expense.id)
        elif column == DETAILS_COL:
            self.show_shares(row)

    def toggle_hisaab(self, expense_id: int) -> None:
        summary = next((e for e in self._expenses if e.id == expense_id), None)
        if summary is None or summary.owner_only:
            return
        self.service.expenses.set_hisaab_done(expense_id, not summary.hisaab_done)
        self.bus.changed.emit()
        row = self.row_of(expense_id)
        if row is not None:
            self.table.selectRow(row)

    def show_shares(self, row: int) -> ExpenseSharesPopup | None:
        summary = self.expense_at(row)
        if summary is None:
            return None
        try:
            expense = self.service.expenses.get(summary.id)
        except ValidationError as exc:
            show_message(self, "Cannot open expense", str(exc))
            self.refresh()
            return None
        popup = ExpenseSharesPopup(expense, summary.hisaab_settled, summary.owner_only, self)
        rect = self.table.visualItemRect(self.table.item(row, DETAILS_COL))
        anchor = self.table.viewport().mapToGlobal(QPoint(rect.right(), rect.bottom() + 2))
        popup.show_at(anchor)
        return popup

    def mark_shown_shared(self) -> None:
        ids = [e.id for e in self._expenses if not e.hisaab_settled]
        if not ids:
            return
        confirmed = confirm(
            self,
            "Mark hisaab as shared?",
            f"Mark {len(ids)} listed expense{'s' if len(ids) != 1 else ''} as shared with everyone?\n\n"
            "You can undo any of them later by clicking its icon in the Hisaab column.",
            "Mark as shared",
        )
        if not confirmed:
            return
        self.service.expenses.set_hisaab_done(ids, True)
        self.bus.changed.emit()

    def _current_id(self) -> int | None:
        row = selected_row(self.table)
        if row is None:
            return None
        value = row_id(self.table, row)
        return int(value) if value is not None else None

    def _update_buttons(self) -> None:
        has_selection = self._current_id() is not None
        self.edit_button.setEnabled(has_selection)
        self.delete_button.setEnabled(has_selection)

    def set_default_payer(self, mode: str, participant_id: int | None = None) -> None:
        self.default_payer_mode = mode if mode in ("recent", "fixed") else "recent"
        self.default_payer_id = participant_id

    def set_theme(self, theme: str) -> None:
        if theme in DAY_HEADER and theme != self.theme:
            self.theme = theme
            self.refresh()

    def set_participant_order(self, mode: str) -> None:
        self.participant_order = mode if mode in ORDER_MODES else ORDER_ALPHABETICAL

    def ordered_participants(self):
        """Participants in the order chosen in Settings, for the expense form."""
        return self.service.participants.list_ordered(self.participant_order)

    def _resolve_default_payer(self) -> int | None:
        if self.default_payer_mode == "fixed" and self.default_payer_id is not None:
            return self.default_payer_id
        return self.service.expenses.last_payer_id()

    def add_expense(self) -> None:
        active = self.service.participants.list_active()
        if not active:
            show_message(
                self,
                "Add participants first",
                "Add at least one active participant in Settings before recording an expense.",
            )
            return
        dialog = ExpenseDialog(
            self.service,
            self.ordered_participants(),
            parent=self,
            default_payer_id=self._resolve_default_payer(),
        )
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        dialog.deleteLater()
        if accepted and dialog.saved:
            self.bus.changed.emit()

    def edit_expense(self) -> None:
        expense_id = self._current_id()
        if expense_id is None:
            return
        try:
            expense = self.service.expenses.get(expense_id)
        except ValidationError as exc:
            show_message(self, "Cannot open expense", str(exc))
            self.refresh()
            return
        dialog = ExpenseDialog(
            self.service, self.ordered_participants(), expense, parent=self
        )
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        dialog.deleteLater()
        if accepted and dialog.saved:
            self.bus.changed.emit()

    def delete_expense(self) -> None:
        expense_id = self._current_id()
        if expense_id is None:
            return
        try:
            expense = self.service.expenses.get(expense_id)
        except ValidationError as exc:
            show_message(self, "Cannot delete expense", str(exc))
            self.refresh()
            return
        confirmed = confirm(
            self,
            "Delete expense?",
            f'Delete "{expense.description}" ({format_inr(expense.amount_paise)})?\n\n'
            "This will permanently remove the expense and recalculate related balances.",
            "Delete",
            danger=True,
        )
        if not confirmed:
            return
        try:
            self.service.expenses.delete(expense_id)
        except ValidationError as exc:
            show_message(self, "Cannot delete expense", str(exc))
            return
        self.bus.changed.emit()
