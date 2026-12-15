from __future__ import annotations

import sqlite3

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QFrame,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..errors import ValidationError
from ..models import Expense, Participant
from ..money import (
    CHARGE_UNITS,
    auto_balance,
    equal_split,
    format_inr,
    parse_paise,
    plain_amount,
    split_charges,
    validate_split,
)
from ..reports import ReportService
from .theme import NEGATIVE, POSITIVE
from .widgets import configure_date_edit
from .widgets import participant_label


class ExpenseDialog(QDialog):
    def __init__(
        self,
        service: ReportService,
        participants: list[Participant],
        expense: Expense | None = None,
        parent: QWidget | None = None,
        *,
        default_payer_id: int | None = None,
    ):
        super().__init__(parent)
        self.service = service
        self.expense = expense
        self.default_payer_id = default_payer_id
        self.saved = False
        self._updating = True
        self._rows: dict[int, int] = {}
        # Custom split: shares the user typed themself. Everyone else selected
        # shares what is left equally, so the last one gets the remainder.
        self._manual: dict[int, int] = {}

        self.setWindowTitle("Edit expense" if expense else "Add expense")
        self.setMinimumWidth(760)
        self.setModal(True)

        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        body = QWidget()
        scroll.setWidget(body)
        outer.addWidget(scroll)
        root = QVBoxLayout(body)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(12)

        heading = QLabel("Edit expense" if expense else "Add an expense")
        heading.setObjectName("sectionTitle")
        root.addWidget(heading)

        form = QFormLayout()
        form.setSpacing(9)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self.description_edit = QLineEdit()
        self.description_edit.setPlaceholderText("Dinner, cab, groceries…")
        self.amount_edit = QLineEdit()
        self.amount_edit.setPlaceholderText("0.00")
        self.amount_edit.setObjectName("amountInput")
        self.date_edit = QDateEdit()
        configure_date_edit(self.date_edit)
        self.payer_combo = QComboBox()
        form.addRow("Description", self.description_edit)
        form.addRow("Amount (₹)", self.amount_edit)
        date_row = QHBoxLayout()
        date_row.addWidget(self.date_edit, 1)
        for label, offset in (("Today", 0), ("Yesterday", -1)):
            button = QPushButton(label)
            button.setObjectName("secondary")
            button.clicked.connect(lambda _checked=False, days=offset: self.date_edit.setDate(QDate.currentDate().addDays(days)))
            date_row.addWidget(button)
        form.addRow("Date", date_row)
        form.addRow("Paid by", self.payer_combo)
        self.payment_combo = QComboBox()
        self.payment_combo.addItem("Savings account", None)
        for card in self.service.cards.list():
            if card["active"] or (expense and expense.credit_card_id == card["id"]):
                suffix = " (archived)" if not card["active"] else ""
                self.payment_combo.addItem("Credit card · " + card["name"] + suffix, card["id"])
        self.payment_combo.setToolTip("Add credit cards in Settings. Record card bill payments on the Credit cards page.")
        if expense:
            self.payment_combo.setCurrentIndex(self.payment_combo.findData(expense.credit_card_id))
        form.addRow("Payment method", self.payment_combo)
        root.addLayout(form)
        hint = QLabel("Payer and sharers are independent. Add credit cards in Settings.")
        hint.setObjectName("muted")
        root.addWidget(hint)

        charges_box = QGroupBox("Extra charges")
        charges_layout = QVBoxLayout(charges_box)
        charges_layout.setSpacing(8)
        charges_row = QHBoxLayout()
        charges_row.addWidget(QLabel("Delivery / convenience / service charges (₹)"))
        self.charges_edit = QLineEdit()
        self.charges_edit.setPlaceholderText("0.00")
        self.charges_edit.setMaximumWidth(140)
        self.charges_edit.setToolTip(
            "Already included in the amount above. It is shared separately; "
            "the split below is for the rest of the amount."
        )
        charges_row.addWidget(self.charges_edit)
        charges_row.addSpacing(12)
        self.charges_equal_radio = QRadioButton("Share equally")
        self.charges_prop_radio = QRadioButton("By each share (%)")
        self.charges_prop_radio.setToolTip("Each person pays charges in proportion to their share of the rest.")
        self.charges_group = QButtonGroup(self)
        self.charges_group.addButton(self.charges_equal_radio)
        self.charges_group.addButton(self.charges_prop_radio)
        self.charges_equal_radio.setChecked(True)
        charges_row.addWidget(self.charges_equal_radio)
        charges_row.addWidget(self.charges_prop_radio)
        charges_row.addStretch(1)
        charges_layout.addLayout(charges_row)
        self.charges_info = QLabel("")
        self.charges_info.setObjectName("muted")
        self.charges_info.setWordWrap(True)
        charges_layout.addWidget(self.charges_info)
        root.addWidget(charges_box)
        unit_key = self.service.db.get_setting("charges_unit", "rupee")
        self.charges_unit = CHARGE_UNITS.get(unit_key, 100)

        split_box = QGroupBox("Split between")
        split_layout = QVBoxLayout(split_box)
        split_layout.setSpacing(8)
        mode_row = QHBoxLayout()
        self.equal_radio = QRadioButton("Equal split")
        self.custom_radio = QRadioButton("Custom split")
        self.mode_group = QButtonGroup(self)
        self.mode_group.addButton(self.equal_radio)
        self.mode_group.addButton(self.custom_radio)
        mode_row.addWidget(self.equal_radio)
        mode_row.addWidget(self.custom_radio)
        mode_row.addStretch(1)
        split_layout.addLayout(mode_row)

        selection_row = QHBoxLayout()
        selection_hint = QLabel("Nobody is selected by default.")
        selection_hint.setObjectName("muted")
        self.select_all_button = QPushButton("Select all")
        self.select_all_button.setObjectName("secondary")
        self.clear_button = QPushButton("Clear")
        self.clear_button.setObjectName("secondary")
        self.reset_split_button = QPushButton("Reset to equal")
        self.reset_split_button.setObjectName("secondary")
        self.reset_split_button.setToolTip("Forget the amounts you typed and split equally again.")
        selection_row.addWidget(selection_hint)
        selection_row.addStretch(1)
        selection_row.addWidget(self.reset_split_button)
        selection_row.addWidget(self.select_all_button)
        selection_row.addWidget(self.clear_button)
        split_layout.addLayout(selection_row)

        self.participants_table = QTableWidget()
        self.participants_table.setColumnCount(5)
        self.participants_table.setHorizontalHeaderLabels(
            ["Participant", "Include", "Share", "Charges", "Total"]
        )
        self.participants_table.verticalHeader().setVisible(False)
        self.participants_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.participants_table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.participants_table.setAlternatingRowColors(True)
        self.participants_table.setShowGrid(False)
        header = self.participants_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(1, 84)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.participants_table.verticalHeader().setDefaultSectionSize(42)
        self.participants_table.setMinimumHeight(150)
        self.participants_table.setMaximumHeight(280)
        split_layout.addWidget(self.participants_table)

        self.equal_info = QLabel("Enter an amount and select participants.")
        self.equal_info.setObjectName("muted")
        self.equal_info.setWordWrap(True)
        split_layout.addWidget(self.equal_info)

        self.custom_summary = QLabel("")
        self.custom_remaining = QLabel("")
        self.custom_summary.setObjectName("muted")
        split_layout.addWidget(self.custom_summary)
        split_layout.addWidget(self.custom_remaining)
        root.addWidget(split_box)

        notes_label = QLabel("Notes (optional)")
        notes_label.setObjectName("muted")
        self.notes_edit = QTextEdit()
        self.notes_edit.setPlaceholderText("Add any context for this expense…")
        self.notes_edit.setFixedHeight(70)
        root.addWidget(notes_label)
        root.addWidget(self.notes_edit)
        self.hisaab_check = QCheckBox("Hisaab shared: everyone in this expense has been told")
        self.hisaab_check.setToolTip(
            "Tick once you have sent this expense to the people in it. "
            "Unshared expenses get a red icon on the Expenses page."
        )
        root.addWidget(self.hisaab_check)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        save_button = buttons.button(QDialogButtonBox.StandardButton.Save)
        save_button.setText("Save expense")
        save_button.setObjectName("primary")
        cancel_button = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        cancel_button.setObjectName("secondary")
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
        self.resize(820, 760)

        self._populate(self._available_participants(participants, expense))
        table_height = min(280, 44 + self.participants_table.rowCount() * 42)
        self.participants_table.setFixedHeight(max(150, table_height))
        self._load(expense)
        self._updating = False
        self._wire()
        self._update_mode()

    @staticmethod
    def _available_participants(
        participants: list[Participant], expense: Expense | None
    ) -> list[Participant]:
        if expense is None:
            return [participant for participant in participants if participant.active]
        referenced = {expense.payer_id}
        referenced.update(share.participant_id for share in expense.shares)
        return [
            participant
            for participant in participants
            if participant.active or participant.id in referenced
        ]

    def _populate(self, participants: list[Participant]) -> None:
        for participant in participants:
            row = self.participants_table.rowCount()
            self.participants_table.insertRow(row)
            self._rows[participant.id] = row
            name_item = QTableWidgetItem(participant_label(participant))
            name_item.setData(Qt.ItemDataRole.UserRole, participant.id)
            name_item.setFlags(
                Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
            )
            if not participant.active:
                name_item.setToolTip("This participant is inactive.")
            check_item = QTableWidgetItem()
            check_item.setFlags(
                Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
                | Qt.ItemFlag.ItemIsUserCheckable
            )
            check_item.setCheckState(
                Qt.CheckState.Unchecked
            )
            check_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            share_item = QTableWidgetItem("—")
            share_item.setFlags(
                Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
            )
            share_item.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            self.participants_table.setItem(row, 0, name_item)
            self.participants_table.setItem(row, 1, check_item)
            self.participants_table.setItem(row, 2, share_item)
            for column in (3, 4):
                extra = QTableWidgetItem("—")
                extra.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                extra.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.participants_table.setItem(row, column, extra)
            self.payer_combo.addItem(participant_label(participant), participant.id)

    def _load(self, expense: Expense | None) -> None:
        if expense is None:
            self.date_edit.setDate(QDate.currentDate())
            self.equal_radio.setChecked(True)
            if self.default_payer_id is not None:
                payer_index = self.payer_combo.findData(self.default_payer_id)
                if payer_index >= 0:
                    self.payer_combo.setCurrentIndex(payer_index)
            return

        self.description_edit.setText(expense.description)
        self.amount_edit.setText(plain_amount(expense.amount_paise))
        self.date_edit.setDate(
            QDate(
                expense.expense_date.year,
                expense.expense_date.month,
                expense.expense_date.day,
            )
        )
        self.notes_edit.setPlainText(expense.notes)
        if expense.charges_paise:
            self.charges_edit.setText(plain_amount(expense.charges_paise))
        self.charges_prop_radio.setChecked(expense.charges_split == "proportional")
        payer_index = self.payer_combo.findData(expense.payer_id)
        if payer_index >= 0:
            self.payer_combo.setCurrentIndex(payer_index)
        # Shares without their charges: the split is for the rest of the amount.
        selected = {s.participant_id: s.share_paise - s.charge_paise for s in expense.shares}
        for participant_id, row in self._rows.items():
            if participant_id in selected:
                self.participants_table.item(row, 1).setCheckState(
                    Qt.CheckState.Checked
                )
        self.hisaab_check.setChecked(expense.hisaab_done)
        if expense.split_type == "custom":
            self.custom_radio.setChecked(True)
            # Saved custom shares are kept as typed until the user changes them.
            self._manual = dict(selected)
            for participant_id, share in selected.items():
                row = self._rows.get(participant_id)
                if row is not None:
                    self.participants_table.item(row, 2).setText(
                        plain_amount(share)
                    )
        else:
            self.equal_radio.setChecked(True)

    def _wire(self) -> None:
        self.amount_edit.textChanged.connect(self._recompute)
        self.charges_edit.textChanged.connect(self._recompute)
        self.charges_equal_radio.toggled.connect(self._refresh_charges)
        self.payer_combo.currentIndexChanged.connect(self._refresh_charges)
        self.equal_radio.toggled.connect(self._mode_changed)
        self.custom_radio.toggled.connect(self._mode_changed)
        self.participants_table.itemChanged.connect(self._item_changed)
        self.participants_table.cellClicked.connect(self._cell_clicked)
        self.select_all_button.clicked.connect(self._select_all)
        self.clear_button.clicked.connect(self._clear_selection)
        self.reset_split_button.clicked.connect(self._reset_split)

    def _mode_changed(self) -> None:
        if self._updating:
            return
        if self.custom_radio.isChecked():
            self._convert_equal_to_custom()
        self._update_mode()

    def _update_mode(self) -> None:
        custom = self.custom_radio.isChecked()
        self.custom_summary.setVisible(custom)
        self.custom_remaining.setVisible(custom)
        self.reset_split_button.setVisible(custom)
        self._apply_share_flags()
        if custom:
            self._rebalance()
        else:
            self._recompute()

    def _apply_share_flags(self) -> None:
        # Changing flags emits itemChanged; that is not a user edit.
        blocked = self.participants_table.blockSignals(True)
        try:
            self._apply_share_flags_now()
        finally:
            self.participants_table.blockSignals(blocked)

    def _apply_share_flags_now(self) -> None:
        custom = self.custom_radio.isChecked()
        for participant_id, row in self._rows.items():
            item = self.participants_table.item(row, 2)
            checked = (
                self.participants_table.item(row, 1).checkState()
                == Qt.CheckState.Checked
            )
            flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
            if custom and checked:
                flags |= Qt.ItemFlag.ItemIsEditable
            item.setFlags(flags)

    def _selected_ids(self) -> list[int]:
        selected = []
        for participant_id, row in self._rows.items():
            if (
                self.participants_table.item(row, 1).checkState()
                == Qt.CheckState.Checked
            ):
                selected.append(participant_id)
        return selected

    def _try_total(self) -> int | None:
        try:
            return parse_paise(self.amount_edit.text())
        except ValidationError:
            return None

    def _try_charges(self) -> int | None:
        text = self.charges_edit.text().strip()
        if not text:
            return 0
        try:
            value = parse_paise(text)
        except ValidationError:
            return None
        return value if value >= 0 else None

    def _split_total(self) -> int | None:
        """The amount the split below shares: the total without extra charges."""
        total, charges = self._try_total(), self._try_charges()
        if total is None or charges is None or charges > total:
            return None
        return total - charges

    def _base_shares(self) -> dict[int, int] | None:
        """Current shares before charges, or None while the split is incomplete."""
        total = self._split_total()
        selected = self._selected_ids()
        if total is None or not selected:
            return None
        if self.equal_radio.isChecked():
            return equal_split(total, selected)
        shares = {}
        for pid in selected:
            try:
                shares[pid] = parse_paise(self.participants_table.item(self._rows[pid], 2).text())
            except ValidationError:
                return None
        return shares

    def _charge_shares(self, base: dict[int, int], charges: int) -> dict[int, int]:
        mode = "proportional" if self.charges_prop_radio.isChecked() else "equal"
        return split_charges(charges, base, self.payer_combo.currentData(), mode, self.charges_unit)

    def _refresh_charges(self) -> None:
        """Fill the Charges and Total columns and explain how charges are shared."""
        charges = self._try_charges()
        total = self._try_total()
        show = bool(charges)
        self.participants_table.setColumnHidden(3, not show)
        self.participants_table.setColumnHidden(4, not show)
        if charges is None:
            self.charges_info.setText("Enter valid charges, e.g. 12 or 12.50.")
            self.charges_info.setStyleSheet(f"color: {NEGATIVE};")
            return
        self.charges_info.setStyleSheet("")
        if not charges:
            self.charges_info.setText("Leave at 0 when there are no extra charges.")
            return
        if total is not None and charges >= total:
            self.charges_info.setText("Charges must be less than the amount.")
            self.charges_info.setStyleSheet(f"color: {NEGATIVE};")
            return
        base = self._base_shares()
        split = self._charge_shares(base, charges) if base else {}
        blocked = self.participants_table.blockSignals(True)
        try:
            for pid, row in self._rows.items():
                if pid in split:
                    self.participants_table.item(row, 3).setText(format_inr(split[pid]))
                    self.participants_table.item(row, 4).setText(format_inr(base[pid] + split[pid]))
                else:
                    self.participants_table.item(row, 3).setText("—")
                    self.participants_table.item(row, 4).setText("—")
        finally:
            self.participants_table.blockSignals(blocked)
        rest = f" The split below is for the other {format_inr(total - charges)}." if total else ""
        rounding = "whole rupees" if self.charges_unit == 100 else "the paisa"
        self.charges_info.setText(
            f"{format_inr(charges)} is part of the amount.{rest} Each share of the charges "
            f"is rounded up to {rounding}; the payer takes the difference."
        )

    def _set_share_text(self, row: int, text: str) -> None:
        self._updating = True
        self.participants_table.item(row, 2).setText(text)
        self._updating = False

    def _convert_equal_to_custom(self) -> None:
        self._manual.clear()
        self._rebalance()

    def _reset_split(self) -> None:
        self._manual.clear()
        self._rebalance()

    def _rebalance(self) -> None:
        """Custom split: keep typed shares, split the rest equally among the others."""
        if not self.custom_radio.isChecked():
            return
        total = self._split_total()
        selected = self._selected_ids()
        self._manual = {pid: v for pid, v in self._manual.items() if pid in selected}
        shares = auto_balance(total, selected, self._manual) if total is not None and total >= 0 and selected else {}
        table = self.participants_table
        table.blockSignals(True)
        try:
            for participant_id, row in self._rows.items():
                item = table.item(row, 2)
                font = item.font()
                if participant_id not in selected:
                    item.setText("—")
                    font.setItalic(False)
                    font.setBold(False)
                    item.setToolTip("")
                elif participant_id in self._manual:
                    item.setText(plain_amount(self._manual[participant_id]))
                    font.setItalic(False)
                    font.setBold(True)
                    item.setToolTip("Typed by you. Clear it to share the rest equally again.")
                else:
                    item.setText(plain_amount(shares[participant_id]) if participant_id in shares else "")
                    font.setItalic(True)
                    font.setBold(False)
                    item.setToolTip("Worked out for you: what is left, shared equally. Type to change it.")
                item.setFont(font)
        finally:
            table.blockSignals(False)
        self._set_equal_reference()
        self._update_custom_summary()
        self._refresh_charges()

    def _recompute(self) -> None:
        if self._updating:
            return
        self._recompute_shares()
        self._refresh_charges()

    def _recompute_shares(self) -> None:
        self._updating = True
        self._apply_share_flags()
        total = self._split_total()
        selected = self._selected_ids()
        if self.custom_radio.isChecked():
            self._updating = False
            self._rebalance()
            return
        if total is None or total <= 0:
            for participant_id, row in self._rows.items():
                self.participants_table.item(row, 2).setText("—")
            self.equal_info.setText("Enter a valid amount and select participants.")
            self.equal_info.setStyleSheet("")
            self._updating = False
            return
        if not selected:
            for participant_id, row in self._rows.items():
                self.participants_table.item(row, 2).setText("—")
            self.equal_info.setText("Select at least one participant to share the expense.")
            self.equal_info.setStyleSheet("")
            self._updating = False
            return
        split = equal_split(total, selected)
        for participant_id, row in self._rows.items():
            if participant_id in split:
                self.participants_table.item(row, 2).setText(
                    format_inr(split[participant_id])
                )
            else:
                self.participants_table.item(row, 2).setText("—")
        base, remainder = divmod(total, len(selected))
        if remainder:
            self.equal_info.setText(
                f"Equal share: {format_inr(base)} each. "
                f"{remainder} paise of remainder is assigned to the first participants."
            )
        else:
            self.equal_info.setText(f"Equal share: {format_inr(base)} each.")
        self.equal_info.setStyleSheet("")
        self._updating = False

    def _set_equal_reference(self) -> None:
        total = self._split_total()
        selected = self._selected_ids()
        if total is None or total <= 0 or not selected:
            self.equal_info.setText(
                "Select participants to see the equal reference share."
            )
            return
        base, remainder = divmod(total, len(selected))
        text = (
            f"Equal split would be {format_inr(base)} each. Type an amount for "
            "anyone and what is left is shared equally by the others (bold = typed by you)."
        )
        self.equal_info.setText(text)

    def _update_custom_summary(self) -> None:
        if self._updating:
            return
        self._updating = True
        self._apply_share_flags()
        total = self._split_total()
        entered = 0
        invalid: list[str] = []
        for participant_id, row in self._rows.items():
            checked = (
                self.participants_table.item(row, 1).checkState()
                == Qt.CheckState.Checked
            )
            if not checked:
                continue
            text = self.participants_table.item(row, 2).text()
            try:
                entered += parse_paise(text)
            except ValidationError:
                name = self.participants_table.item(row, 0).text()
                invalid.append(name)
        self.custom_summary.setText(f"Entered shares: {format_inr(entered)}")
        if total is None:
            self.custom_remaining.setText("Enter the total amount to check the split.")
            self.custom_remaining.setStyleSheet("")
        elif invalid:
            self.custom_remaining.setText(
                "Invalid share for: " + ", ".join(invalid)
            )
            self.custom_remaining.setStyleSheet(f"color: {NEGATIVE}; font-weight: 700;")
        else:
            remaining = total - entered
            if remaining == 0:
                self.custom_remaining.setText("Shares match the total exactly.")
                self.custom_remaining.setStyleSheet(
                    f"color: {POSITIVE}; font-weight: 700;"
                )
            elif remaining > 0:
                self.custom_remaining.setText(
                    f"Remaining: {format_inr(remaining)}"
                )
                self.custom_remaining.setStyleSheet(
                    f"color: {NEGATIVE}; font-weight: 700;"
                )
            else:
                self.custom_remaining.setText(
                    f"Over by: {format_inr(-remaining)}"
                )
                self.custom_remaining.setStyleSheet(
                    f"color: {NEGATIVE}; font-weight: 700;"
                )
        self._updating = False

    def _ensure_share(self, row: int) -> None:
        self._rebalance()

    def _set_row_checked(self, row: int, checked: bool) -> None:
        if not checked:
            participant_id = self.participants_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
            self._manual.pop(participant_id, None)
        self._updating = True
        self.participants_table.item(row, 1).setCheckState(
            Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        )
        self._updating = False
        if checked:
            self._ensure_share(row)
        self._recompute()

    def _toggle_row(self, row: int) -> None:
        item = self.participants_table.item(row, 1)
        self._set_row_checked(row, item.checkState() != Qt.CheckState.Checked)

    def _cell_clicked(self, row: int, column: int) -> None:
        if column == 0:
            self._toggle_row(row)

    def _set_all(self, checked: bool) -> None:
        if not checked:
            self._manual.clear()
        self._updating = True
        for row in self._rows.values():
            self.participants_table.item(row, 1).setCheckState(
                Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
            )
        self._updating = False
        if checked:
            for row in self._rows.values():
                self._ensure_share(row)
        self._recompute()

    def _select_all(self) -> None:
        self._set_all(True)

    def _clear_selection(self) -> None:
        self._set_all(False)

    def _item_changed(self, item: QTableWidgetItem) -> None:
        if self._updating:
            return
        row = item.row()
        column = item.column()
        participant_id = self.participants_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        if column == 2 and self.custom_radio.isChecked():
            text = item.text().strip()
            if not text or text == "—":
                self._manual.pop(participant_id, None)
            else:
                try:
                    value = parse_paise(text)
                except ValidationError:
                    self._update_custom_summary()
                    return
                if value < 0:
                    self._update_custom_summary()
                    return
                self._manual[participant_id] = value
            self._rebalance()
            return
        if column == 1:
            if item.checkState() != Qt.CheckState.Checked:
                self._manual.pop(participant_id, None)
            self._apply_share_flags()
        self._recompute()

    def _save(self) -> None:
        try:
            description = self.description_edit.text().strip()
            if not description:
                raise ValidationError("Enter a description for the expense.")
            total = parse_paise(self.amount_edit.text())
            if total <= 0:
                raise ValidationError("Amount must be greater than zero.")
            charges = self._try_charges()
            if charges is None:
                raise ValidationError("Enter valid extra charges, or leave them at 0.")
            if charges >= total:
                raise ValidationError("Extra charges must be less than the amount.")
            split_total = total - charges
            payer_id = self.payer_combo.currentData()
            if payer_id is None:
                raise ValidationError("Select who paid for this expense.")
            selected = self._selected_ids()
            if not selected:
                raise ValidationError(
                    "Select at least one participant to share the expense."
                )
            if self.equal_radio.isChecked():
                shares = equal_split(split_total, selected)
                split_type = "equal"
            else:
                shares = {}
                for participant_id in selected:
                    row = self._rows[participant_id]
                    name = self.participants_table.item(row, 0).text()
                    try:
                        shares[participant_id] = parse_paise(
                            self.participants_table.item(row, 2).text()
                        )
                    except ValidationError as exc:
                        raise ValidationError(
                            f"Enter a valid share for {name}."
                        ) from exc
                validate_split(split_total, shares)
                split_type = "custom"
            charge_shares = self._charge_shares(shares, charges) if charges else None
            if charge_shares:
                shares = {pid: share + charge_shares[pid] for pid, share in shares.items()}
            charges_split = "proportional" if self.charges_prop_radio.isChecked() else "equal"
            notes = self.notes_edit.toPlainText().strip()
            expense_date = self.date_edit.date().toPython()
            if self.expense is None:
                self.service.expenses.add(
                    description,
                    total,
                    expense_date,
                    payer_id,
                    shares,
                    notes,
                    split_type,
                    credit_card_id=self.payment_combo.currentData(),
                    hisaab_done=self.hisaab_check.isChecked(),
                    charges=charge_shares,
                    charges_split=charges_split,
                )
            else:
                self.service.expenses.update(
                    self.expense.id,
                    description,
                    total,
                    expense_date,
                    payer_id,
                    shares,
                    notes,
                    split_type,
                    credit_card_id=self.payment_combo.currentData(),
                    hisaab_done=self.hisaab_check.isChecked(),
                    charges=charge_shares,
                    charges_split=charges_split,
                )
        except (ValidationError, sqlite3.Error) as exc:
            QMessageBox.warning(self, "Cannot save expense", str(exc))
            return
        self.saved = True
        self.accept()
