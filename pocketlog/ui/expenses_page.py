from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from ..errors import ValidationError
from ..expenses import SORT_LABELS, SORT_OPTIONS
from ..money import format_inr
from ..reports import ALL_TIME, ReportService
from .expense_dialog import ExpenseDialog
from .period_filter import PeriodFilterWidget
from .widgets import (
    DataBus,
    clear_table,
    configure_table,
    display_date,
    make_item,
    money_item,
    page_header,
    row_id,
    selected_row,
)


class ExpensesPage(QWidget):
    def __init__(self, service: ReportService, bus: DataBus, parent=None):
        super().__init__(parent)
        self.service = service
        self.bus = bus
        self.default_payer_mode = "recent"
        self.default_payer_id: int | None = None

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
        search_row.addWidget(self.search_edit, 1)
        search_row.addWidget(QLabel("Sort"))
        search_row.addWidget(self.sort_combo)
        layout.addLayout(search_row)

        self.table = QTableWidget()
        configure_table(
            self.table,
            ["Date", "Description", "Amount", "Paid by", "Shared with", "Payment method"],
        )
        header_view = self.table.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header_view.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(4, QHeaderView.ResizeMode.Interactive)
        header_view.resizeSection(4, 180)
        header_view.setSectionResizeMode(5, QHeaderView.ResizeMode.Interactive)
        header_view.resizeSection(5, 170)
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
            QMessageBox.warning(self, "Invalid filter", str(exc))
            return
        expenses = self.service.expenses.list_expenses(
            start=period.start,
            end=period.end,
            participant_id=self.filter.participant_id(),
            search=self.search_edit.text(),
            sort=self.sort_combo.currentData(),
        )
        clear_table(self.table)
        self.table.setRowCount(len(expenses))
        total = 0
        for row, expense in enumerate(expenses):
            total += expense.amount_paise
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
            self.table.setItem(row, 3, make_item(expense.payer_name))
            self.table.setItem(
                row,
                4,
                make_item(expense.participant_names, tooltip=expense.participant_names),
            )
            self.table.setItem(
                row,
                5,
                make_item(expense.payment_name, tooltip=expense.payment_name),
            )
        self.footer.setText(
            f"{len(expenses)} expense{'s' if len(expenses) != 1 else ''} · "
            f"Total {format_inr(total)} · {period.label}"
        )
        self._update_buttons()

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

    def _resolve_default_payer(self) -> int | None:
        if self.default_payer_mode == "fixed" and self.default_payer_id is not None:
            return self.default_payer_id
        return self.service.expenses.last_payer_id()

    def add_expense(self) -> None:
        active = self.service.participants.list_active()
        if not active:
            QMessageBox.information(
                self,
                "Add participants first",
                "Add at least one active participant in Settings before recording an expense.",
            )
            return
        dialog = ExpenseDialog(
            self.service,
            self.service.participants.list_all(),
            parent=self,
            default_payer_id=self._resolve_default_payer(),
        )
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.saved:
            self.bus.changed.emit()

    def edit_expense(self) -> None:
        expense_id = self._current_id()
        if expense_id is None:
            return
        try:
            expense = self.service.expenses.get(expense_id)
        except ValidationError as exc:
            QMessageBox.warning(self, "Cannot open expense", str(exc))
            self.refresh()
            return
        dialog = ExpenseDialog(
            self.service, self.service.participants.list_all(), expense, parent=self
        )
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.saved:
            self.bus.changed.emit()

    def delete_expense(self) -> None:
        expense_id = self._current_id()
        if expense_id is None:
            return
        try:
            expense = self.service.expenses.get(expense_id)
        except ValidationError as exc:
            QMessageBox.warning(self, "Cannot delete expense", str(exc))
            self.refresh()
            return
        answer = QMessageBox.question(
            self,
            "Delete expense?",
            f'Delete "{expense.description}" ({format_inr(expense.amount_paise)})?\n\n'
            "This will permanently remove the expense and recalculate related balances.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.service.expenses.delete(expense_id)
        except ValidationError as exc:
            QMessageBox.warning(self, "Cannot delete expense", str(exc))
            return
        self.bus.changed.emit()
