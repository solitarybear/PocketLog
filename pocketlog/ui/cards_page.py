from __future__ import annotations

import sqlite3

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QComboBox, QDateEdit, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QTableWidget, QVBoxLayout, QWidget,
)

from ..errors import ValidationError
from ..money import parse_paise
from .messages import ask_text, confirm, show_message
from .sections import collapsible_section
from .widgets import (
    card_with_layout, clear_table, configure_date_edit, configure_table, field, make_item,
    make_scroll_page, money_item, page_header, row_id, section_title, selected_row,
)


class CardSettings(QWidget):
    def __init__(self, service, bus, parent=None, *, show_title=True):
        super().__init__(parent)
        self.service, self.bus = service, bus
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        if show_title:
            layout.addWidget(section_title("Credit cards"))
        hint = QLabel("Use a nickname, such as ‘Aman · Travel card’. No card numbers are needed. Archived cards keep their history.")
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        layout.addWidget(hint)
        row = QHBoxLayout()
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Card nickname")
        self.name_edit.setMaxLength(80)
        add = QPushButton("Add card")
        add.setObjectName("primary")
        row.addWidget(self.name_edit, 1)
        row.addWidget(add)
        layout.addLayout(row)
        self.table = QTableWidget()
        configure_table(self.table, ["Card", "Status"])
        layout.addWidget(self.table)
        actions = QHBoxLayout()
        self.rename_button = QPushButton("Rename")
        self.archive_button = QPushButton("Archive / reactivate")
        for button in (self.rename_button, self.archive_button):
            button.setObjectName("secondary")
            actions.addWidget(button)
        actions.addStretch()
        layout.addLayout(actions)
        add.clicked.connect(self.add_card)
        self.name_edit.returnPressed.connect(self.add_card)
        self.rename_button.clicked.connect(self.rename_card)
        self.archive_button.clicked.connect(self.toggle_card)
        self.table.itemSelectionChanged.connect(self.update_actions)
        bus.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        cards = self.service.cards.list()
        clear_table(self.table)
        self.table.setRowCount(len(cards))
        for row, card in enumerate(cards):
            self.table.setItem(row, 0, make_item(card["name"], data=card["id"]))
            self.table.setItem(row, 1, make_item("Active" if card["active"] else "Archived"))
        self.update_actions()

    def update_actions(self):
        enabled = selected_row(self.table) is not None
        self.rename_button.setEnabled(enabled)
        self.archive_button.setEnabled(enabled)

    def add_card(self):
        try:
            self.service.cards.save(self.name_edit.text())
        except (ValidationError, sqlite3.Error) as exc:
            show_message(self, "Cannot add card", str(exc))
            return
        self.name_edit.clear()
        self.bus.changed.emit()

    def rename_card(self):
        row = selected_row(self.table)
        if row is None:
            return
        name = ask_text(self, "Rename card", "Card nickname", self.table.item(row, 0).text())
        if name is not None:
            try:
                self.service.cards.save(name, row_id(self.table, row))
            except (ValidationError, sqlite3.Error) as exc:
                show_message(self, "Cannot rename card", str(exc))
                return
            self.bus.changed.emit()

    def toggle_card(self):
        row = selected_row(self.table)
        if row is None:
            return
        try:
            self.service.cards.set_active(row_id(self.table, row), self.table.item(row, 1).text() != "Active")
        except (ValidationError, sqlite3.Error) as exc:
            show_message(self, "Cannot update card", str(exc))
            return
        self.bus.changed.emit()


class CardsPage(QWidget):
    def __init__(self, service, bus, parent=None):
        super().__init__(parent)
        self.service, self.bus = service, bus
        scroll, body, layout = make_scroll_page()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
        header, _ = page_header("Credit cards", "Track purchases and repayments separately. Paying a card bill never adds another expense.")
        layout.addWidget(header)
        card, card_layout = collapsible_section("cards.balances", "Card balances · all recorded activity")
        note = QLabel("Outstanding = recorded purchases − repayments. A negative amount is a credit. These are tracked balances, not bank statements; add cards in Settings.")
        note.setWordWrap(True)
        note.setObjectName("muted")
        card_layout.addWidget(note)
        self.cards_table = QTableWidget()
        configure_table(self.cards_table, ["Card", "Purchases", "Repaid", "Outstanding"])
        card_layout.addWidget(self.cards_table)
        card.add_table(self.cards_table)
        self.empty = QLabel("No credit cards yet. Add your first card in Settings.")
        self.empty.setObjectName("emptyState")
        card_layout.addWidget(self.empty)
        layout.addWidget(card)
        form_card, form_layout = card_with_layout()
        form_layout.addWidget(section_title("Record a card repayment"))
        hint = QLabel("Record a payment you have already made from savings. This does not transfer money or change what participants owe one another.")
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        form_layout.addWidget(hint)
        form = QHBoxLayout()
        form.setSpacing(12)
        self.card_combo = QComboBox()
        self.amount_edit = QLineEdit()
        self.amount_edit.setPlaceholderText("0.00")
        self.date_edit = QDateEdit(QDate.currentDate())
        configure_date_edit(self.date_edit)
        self.notes_edit = QLineEdit()
        self.notes_edit.setPlaceholderText("Optional reference or note")
        self.amount_edit.setFixedWidth(130)
        form.addLayout(field("Credit card", self.card_combo), 1)
        form.addLayout(field("Amount (₹)", self.amount_edit))
        form.addLayout(field("Payment date", self.date_edit))
        form.addLayout(field("Notes", self.notes_edit), 1)
        form_layout.addLayout(form)
        self.save_button = QPushButton("Record repayment")
        self.save_button.setObjectName("primary")
        self.save_button.clicked.connect(self.save_payment)
        form_layout.addWidget(self.save_button, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(form_card)
        history_card, history_layout = collapsible_section("cards.history", "Repayment history · all cards")
        self.history_table = QTableWidget()
        configure_table(self.history_table, ["Date", "Card", "Amount", "Notes"])
        history_layout.addWidget(self.history_table)
        history_card.add_table(self.history_table)
        self.delete_button = QPushButton("Delete selected repayment")
        self.delete_button.setObjectName("danger")
        self.delete_button.clicked.connect(self.delete_payment)
        self.history_table.itemSelectionChanged.connect(lambda: self.delete_button.setEnabled(selected_row(self.history_table) is not None))
        history_layout.addWidget(self.delete_button, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(history_card)
        layout.addStretch()
        bus.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        cards = self.service.cards.list()
        current = self.card_combo.currentData()
        self.card_combo.clear()
        clear_table(self.cards_table)
        self.cards_table.setRowCount(len(cards))
        for row, card in enumerate(cards):
            name = card["name"] + (" (archived)" if not card["active"] else "")
            self.card_combo.addItem(name, card["id"])
            self.cards_table.setItem(row, 0, make_item(name))
            for col, value in enumerate((card["spent_paise"], card["repaid_paise"], card["spent_paise"] - card["repaid_paise"]), 1):
                self.cards_table.setItem(row, col, money_item(value))
        index = self.card_combo.findData(current)
        if index >= 0:
            self.card_combo.setCurrentIndex(index)
        self.save_button.setEnabled(bool(cards))
        self.empty.setVisible(not cards)
        self.cards_table.setVisible(bool(cards))
        payments = self.service.cards.payments()
        clear_table(self.history_table)
        self.history_table.setRowCount(len(payments))
        for row, payment in enumerate(payments):
            self.history_table.setItem(row, 0, make_item(payment["payment_date"], data=payment["id"]))
            self.history_table.setItem(row, 1, make_item(payment["card_name"]))
            self.history_table.setItem(row, 2, money_item(payment["amount_paise"]))
            self.history_table.setItem(row, 3, make_item(payment["notes"], tooltip=payment["notes"]))
        self.delete_button.setEnabled(False)

    def save_payment(self):
        try:
            self.service.cards.add_payment(self.card_combo.currentData(), parse_paise(self.amount_edit.text()), self.date_edit.date().toPython(), self.notes_edit.text())
        except (ValidationError, sqlite3.Error) as exc:
            show_message(self, "Cannot record repayment", str(exc))
            return
        self.amount_edit.clear()
        self.notes_edit.clear()
        self.bus.changed.emit()

    def delete_payment(self):
        row = selected_row(self.history_table)
        if row is None:
            return
        payment_id = row_id(self.history_table, row)
        if not confirm(self, "Delete repayment?", "Remove this recorded repayment? The card balance will be recalculated. No bank payment is reversed.", "Delete", danger=True):
            return
        try:
            self.service.cards.delete_payment(payment_id)
        except (ValidationError, sqlite3.Error) as exc:
            show_message(self, "Cannot delete repayment", str(exc))
            return
        self.bus.changed.emit()
