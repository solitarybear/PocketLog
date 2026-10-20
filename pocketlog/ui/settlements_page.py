from __future__ import annotations

from PySide6.QtCore import QDate
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..errors import ValidationError
from ..money import format_inr, parse_paise
from ..reports import ReportService
from .widgets import (
    DataBus,
    card_with_layout,
    clear_table,
    configure_table,
    display_date,
    empty_label,
    fill_participant_combo,
    make_item,
    money_item,
    page_header,
    row_id,
    section_title,
    selected_row,
)


class SettlementsPage(QWidget):
    def __init__(self, service: ReportService, bus: DataBus, parent=None):
        super().__init__(parent)
        self.service = service
        self.bus = bus

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 24)
        layout.setSpacing(14)
        header, _ = page_header(
            "Settlements",
            "Record money that has actually changed hands. Settlements adjust balances "
            "without modifying any historical expense.",
        )
        layout.addWidget(header)

        content = QHBoxLayout()
        content.setSpacing(14)

        form_card, form_layout = card_with_layout((18, 16, 18, 16))
        form_layout.addWidget(section_title("Record a settlement"))
        hint = QLabel(
            "Select who paid whom. This is a repayment — it is not an expense split."
        )
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        form_layout.addWidget(hint)

        form = QFormLayout()
        form.setSpacing(9)
        self.from_combo = QComboBox()
        self.to_combo = QComboBox()
        self.amount_edit = QLineEdit()
        self.amount_edit.setPlaceholderText("0.00")
        self.date_edit = QDateEdit(QDate.currentDate())
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("dd MMM yyyy")
        self.notes_edit = QTextEdit()
        self.notes_edit.setPlaceholderText("Optional reference…")
        self.notes_edit.setFixedHeight(64)
        form.addRow("From", self.from_combo)
        form.addRow("To", self.to_combo)
        form.addRow("Amount (₹)", self.amount_edit)
        form.addRow("Date", self.date_edit)
        form.addRow("Notes", self.notes_edit)
        form_layout.addLayout(form)

        self.record_button = QPushButton("Record settlement")
        self.record_button.setObjectName("primary")
        form_layout.addWidget(self.record_button)
        form_layout.addStretch(1)
        content.addWidget(form_card, 2)

        history_card, history_layout = card_with_layout((18, 16, 18, 16))
        history_header = QHBoxLayout()
        history_header.addWidget(section_title("Settlement history"), 1)
        self.delete_button = QPushButton("Delete selected")
        self.delete_button.setObjectName("danger")
        history_header.addWidget(self.delete_button)
        history_layout.addLayout(history_header)
        self.history_table = QTableWidget()
        configure_table(
            self.history_table, ["Date", "From", "To", "Amount", "Notes"]
        )
        history_layout.addWidget(self.history_table)
        self.history_empty = empty_label("No settlements recorded yet.")
        self.history_empty.setVisible(False)
        history_layout.addWidget(self.history_empty)
        content.addWidget(history_card, 3)
        layout.addLayout(content, 1)

        self.record_button.clicked.connect(self.record_settlement)
        self.delete_button.clicked.connect(self.delete_selected)
        self.from_combo.currentIndexChanged.connect(self._ensure_distinct)
        self.to_combo.currentIndexChanged.connect(self._ensure_distinct)
        self.history_table.itemSelectionChanged.connect(self._update_buttons)
        self.bus.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        participants = self.service.participants.list_all()
        fill_participant_combo(self.from_combo, participants)
        fill_participant_combo(self.to_combo, participants)
        self._ensure_distinct()
        settlements = self.service.settlements.list()
        clear_table(self.history_table)
        self.history_table.setRowCount(len(settlements))
        for row, settlement in enumerate(settlements):
            self.history_table.setItem(
                row,
                0,
                make_item(display_date(settlement.settlement_date), data=settlement.id),
            )
            self.history_table.setItem(row, 1, make_item(settlement.from_name))
            self.history_table.setItem(row, 2, make_item(settlement.to_name))
            self.history_table.setItem(row, 3, money_item(settlement.amount_paise))
            self.history_table.setItem(
                row,
                4,
                make_item(settlement.notes, tooltip=settlement.notes or None),
            )
        self.history_empty.setVisible(not settlements)
        self.history_table.setVisible(bool(settlements))
        self._update_buttons()

    def _ensure_distinct(self) -> None:
        if self.from_combo.count() < 2:
            return
        if self.from_combo.currentIndex() == self.to_combo.currentIndex():
            self.to_combo.blockSignals(True)
            next_index = (self.from_combo.currentIndex() + 1) % self.to_combo.count()
            self.to_combo.setCurrentIndex(next_index)
            self.to_combo.blockSignals(False)

    def _update_buttons(self) -> None:
        self.delete_button.setEnabled(selected_row(self.history_table) is not None)

    def record_settlement(self) -> None:
        try:
            from_id = self.from_combo.currentData()
            to_id = self.to_combo.currentData()
            if from_id is None or to_id is None:
                raise ValidationError(
                    "Add at least two participants in Settings before recording a settlement."
                )
            amount = parse_paise(self.amount_edit.text())
            self.service.settlements.add(
                from_id,
                to_id,
                amount,
                self.date_edit.date().toPython(),
                self.notes_edit.toPlainText(),
            )
        except ValidationError as exc:
            QMessageBox.warning(self, "Cannot record settlement", str(exc))
            return
        self.amount_edit.clear()
        self.notes_edit.clear()
        self.date_edit.setDate(QDate.currentDate())
        self.bus.changed.emit()
        QMessageBox.information(
            self,
            "Settlement recorded",
            f"{format_inr(amount)} was recorded. Balances have been updated.",
        )

    def delete_selected(self) -> None:
        row = selected_row(self.history_table)
        if row is None:
            return
        settlement_id = row_id(self.history_table, row)
        if settlement_id is None:
            return
        answer = QMessageBox.question(
            self,
            "Delete settlement?",
            "Delete this settlement? Outstanding balances will be recalculated.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.service.settlements.delete(int(settlement_id))
        except ValidationError as exc:
            QMessageBox.warning(self, "Cannot delete settlement", str(exc))
            return
        self.bus.changed.emit()
