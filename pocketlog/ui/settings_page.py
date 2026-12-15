from __future__ import annotations

import sqlite3
from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..errors import ValidationError
from ..money import format_inr
from ..participants import (
    ORDER_ALPHABETICAL,
    ORDER_CUSTOM,
    ORDER_FREQUENT,
    ORDER_LABELS,
    ORDER_MODES,
)
from ..reports import ReportService
from .cards_page import CardSettings
from .sections import COMPACT, LAYOUT_POLICIES, POLICY_LABELS, collapsible_section
from .widgets import (
    DataBus,
    card_with_layout,
    clear_table,
    configure_table,
    make_item,
    make_scroll_page,
    money_item,
    page_header,
    participant_label,
    ReorderTable,
    row_id,
    section_title,
    selected_row,
)


class SettingsPage(QWidget):
    theme_change_requested = Signal(str)
    expense_defaults_changed = Signal(str, object)
    participant_order_changed = Signal(str)
    section_layout_changed = Signal(str)

    def __init__(
        self,
        service: ReportService,
        bus: DataBus,
        current_theme: str = "light",
        parent=None,
        *,
        default_payer_mode: str = "recent",
        default_payer_id: int | None = None,
        participant_order: str = ORDER_ALPHABETICAL,
        section_layout: str = COMPACT,
    ):
        super().__init__(parent)
        self.service = service
        self.bus = bus
        self._default_payer_mode = (
            default_payer_mode if default_payer_mode in ("recent", "fixed") else "recent"
        )
        self._default_payer_id = default_payer_id
        self._loading_defaults = False
        self._participant_order = (
            participant_order if participant_order in ORDER_MODES else ORDER_ALPHABETICAL
        )

        scroll, body, layout = make_scroll_page()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        header, _ = page_header(
            "Settings",
            "Manage the people in your group. Deactivating someone keeps all of "
            "their historical expenses and balances intact.",
        )
        layout.addWidget(header)

        people_card, people_layout = collapsible_section("settings.participants", "Participants")

        add_row = QHBoxLayout()
        add_row.setSpacing(8)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("New participant name")
        self.add_button = QPushButton("Add participant")
        self.add_button.setObjectName("primary")
        add_row.addWidget(self.name_edit, 1)
        add_row.addWidget(self.add_button)
        people_layout.addLayout(add_row)

        order_row = QHBoxLayout()
        order_row.setSpacing(8)
        order_row.addWidget(QLabel("Order in new expenses"))
        self.order_combo = QComboBox()
        for mode in (ORDER_ALPHABETICAL, ORDER_FREQUENT, ORDER_CUSTOM):
            self.order_combo.addItem(ORDER_LABELS[mode], mode)
        order_index = self.order_combo.findData(self._participant_order)
        self.order_combo.setCurrentIndex(order_index if order_index >= 0 else 0)
        order_row.addWidget(self.order_combo)
        order_row.addStretch(1)
        people_layout.addLayout(order_row)
        self.order_hint = QLabel("")
        self.order_hint.setObjectName("muted")
        self.order_hint.setWordWrap(True)
        people_layout.addWidget(self.order_hint)

        owner_row = QHBoxLayout()
        owner_row.setSpacing(8)
        owner_row.addWidget(QLabel("Who keeps this PocketLog"))
        self.owner_combo = QComboBox()
        self.owner_combo.setMinimumWidth(220)
        owner_row.addWidget(self.owner_combo)
        owner_row.addStretch(1)
        people_layout.addLayout(owner_row)
        owner_hint = QLabel(
            "Optional. When set, expenses that only this person paid for and shares "
            "are marked as hisaab shared automatically, since there is nobody else to tell."
        )
        owner_hint.setObjectName("muted")
        owner_hint.setWordWrap(True)
        people_layout.addWidget(owner_hint)

        self.people_table = ReorderTable()
        configure_table(self.people_table, ["Name", "Status", "Net balance"])
        people_layout.addWidget(self.people_table)
        people_card.add_table(self.people_table)
        self.people_empty = QLabel("No participants yet. Add the first person above.")
        self.people_empty.setObjectName("emptyState")
        self.people_empty.setVisible(False)
        people_layout.addWidget(self.people_empty)

        actions = QHBoxLayout()
        self.edit_button = QPushButton("Edit name")
        self.edit_button.setObjectName("secondary")
        self.toggle_button = QPushButton("Deactivate")
        self.toggle_button.setObjectName("danger")
        actions.addWidget(self.edit_button)
        actions.addWidget(self.toggle_button)
        actions.addStretch(1)
        self.up_button = QPushButton("Move up")
        self.up_button.setObjectName("secondary")
        self.down_button = QPushButton("Move down")
        self.down_button.setObjectName("secondary")
        actions.addWidget(self.up_button)
        actions.addWidget(self.down_button)
        people_layout.addLayout(actions)
        layout.addWidget(people_card)

        cards_card, cards_layout = collapsible_section("settings.cards", "Credit cards")
        self.card_settings = CardSettings(service, bus, show_title=False)
        cards_layout.addWidget(self.card_settings)
        cards_card.add_table(self.card_settings.table)
        layout.addWidget(cards_card)

        appearance_card, appearance_layout = card_with_layout((18, 16, 18, 16))
        appearance_layout.addWidget(section_title("Appearance"))
        theme_row = QHBoxLayout()
        theme_row.addWidget(QLabel("Theme"))
        self.theme_combo = QComboBox()
        self.theme_combo.addItem("Light", "light")
        self.theme_combo.addItem("Dark", "dark")
        index = self.theme_combo.findData(current_theme)
        self.theme_combo.setCurrentIndex(index if index >= 0 else 0)
        theme_row.addWidget(self.theme_combo)
        theme_row.addStretch(1)
        appearance_layout.addLayout(theme_row)
        layout_row = QHBoxLayout()
        layout_row.addWidget(QLabel("Sections open as"))
        self.section_combo = QComboBox()
        for policy in LAYOUT_POLICIES:
            self.section_combo.addItem(POLICY_LABELS[policy], policy)
        section_index = self.section_combo.findData(section_layout)
        self.section_combo.setCurrentIndex(section_index if section_index >= 0 else 0)
        layout_row.addWidget(self.section_combo)
        layout_row.addStretch(1)
        appearance_layout.addLayout(layout_row)
        layout_hint = QLabel(
            "Every table section has a chevron to collapse it and an arrow button to "
            "switch between a compact view and full length. Choose how they start."
        )
        layout_hint.setObjectName("muted")
        layout_hint.setWordWrap(True)
        appearance_layout.addWidget(layout_hint)
        layout.addWidget(appearance_card)

        defaults_card, defaults_layout = card_with_layout((18, 16, 18, 16))
        defaults_layout.addWidget(section_title("Expense defaults"))
        defaults_hint = QLabel(
            "Choose who \u201cPaid by\u201d starts with for a new expense. Editing an "
            "existing expense always keeps its saved payer."
        )
        defaults_hint.setObjectName("muted")
        defaults_hint.setWordWrap(True)
        defaults_layout.addWidget(defaults_hint)

        payer_mode_row = QHBoxLayout()
        payer_mode_row.addWidget(QLabel("Default payer"))
        self.payer_mode_combo = QComboBox()
        self.payer_mode_combo.addItem("Most recent expense's payer", "recent")
        self.payer_mode_combo.addItem("Always the same person", "fixed")
        mode_index = self.payer_mode_combo.findData(self._default_payer_mode)
        self.payer_mode_combo.setCurrentIndex(mode_index if mode_index >= 0 else 0)
        payer_mode_row.addWidget(self.payer_mode_combo)
        payer_mode_row.addStretch(1)
        defaults_layout.addLayout(payer_mode_row)

        self.default_payer_holder = QWidget()
        default_payer_row = QHBoxLayout(self.default_payer_holder)
        default_payer_row.setContentsMargins(0, 0, 0, 0)
        default_payer_row.addWidget(QLabel("Payer"))
        self.default_payer_combo = QComboBox()
        self.default_payer_combo.setMinimumWidth(220)
        default_payer_row.addWidget(self.default_payer_combo)
        default_payer_row.addStretch(1)
        defaults_layout.addWidget(self.default_payer_holder)

        charges_row = QHBoxLayout()
        charges_row.addWidget(QLabel("Extra charges per person"))
        self.charges_unit_combo = QComboBox()
        self.charges_unit_combo.addItem("Whole rupees (round up)", "rupee")
        self.charges_unit_combo.addItem("Paise allowed", "paise")
        unit_index = self.charges_unit_combo.findData(service.db.get_setting("charges_unit", "rupee"))
        self.charges_unit_combo.setCurrentIndex(max(unit_index, 0))
        charges_row.addWidget(self.charges_unit_combo)
        charges_row.addStretch(1)
        defaults_layout.addLayout(charges_row)
        charges_hint = QLabel(
            "How delivery / convenience charges are shared: each person's part is rounded "
            "up to whole rupees or to the paisa, and the payer takes the difference."
        )
        charges_hint.setObjectName("muted")
        charges_hint.setWordWrap(True)
        defaults_layout.addWidget(charges_hint)
        layout.addWidget(defaults_card)

        data_card, data_layout = card_with_layout((18, 16, 18, 16))
        data_layout.addWidget(section_title("Data"))
        data_note = QLabel(
            "PocketLog works fully offline. All data is stored locally in this SQLite file:"
        )
        data_note.setObjectName("muted")
        data_note.setWordWrap(True)
        data_layout.addWidget(data_note)
        path_label = QLabel(str(service.db.path))
        path_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        path_label.setWordWrap(True)
        data_layout.addWidget(path_label)
        backup_note = QLabel(
            "Create a backup while the app is open. Choose a new filename; existing backups are never overwritten."
        )
        backup_note.setObjectName("muted")
        backup_note.setWordWrap(True)
        data_layout.addWidget(backup_note)
        backup_button = QPushButton("Save database backup…")
        backup_button.setObjectName("secondary")
        backup_button.clicked.connect(self.save_backup)
        data_layout.addWidget(backup_button)
        layout.addWidget(data_card)
        layout.addStretch(1)

        self.add_button.clicked.connect(self.add_participant)
        self.name_edit.returnPressed.connect(self.add_participant)
        self.edit_button.clicked.connect(self.edit_participant)
        self.toggle_button.clicked.connect(self.toggle_participant)
        self.people_table.itemSelectionChanged.connect(self._update_buttons)
        self.theme_combo.currentIndexChanged.connect(self._theme_selected)
        self.section_combo.currentIndexChanged.connect(
            lambda _i: self.section_layout_changed.emit(self.section_combo.currentData())
        )
        self.order_combo.currentIndexChanged.connect(self._order_selected)
        self.owner_combo.currentIndexChanged.connect(self._owner_selected)
        self.people_table.reordered.connect(self._save_custom_order)
        self.up_button.clicked.connect(lambda: self._move_selected(-1))
        self.down_button.clicked.connect(lambda: self._move_selected(1))
        self.payer_mode_combo.currentIndexChanged.connect(self._payer_mode_selected)
        self.default_payer_combo.currentIndexChanged.connect(
            self._default_payer_selected
        )
        self.charges_unit_combo.currentIndexChanged.connect(
            lambda _i: service.db.set_setting("charges_unit", self.charges_unit_combo.currentData())
        )
        self._update_default_payer_visibility()
        self.bus.changed.connect(self.refresh)
        self.refresh()

    # ----- participant order -------------------------------------------
    def _order_selected(self) -> None:
        mode = self.order_combo.currentData()
        if mode not in ORDER_MODES:
            return
        self._participant_order = mode
        self.participant_order_changed.emit(mode)
        self.refresh()

    def _save_custom_order(self, ids: list) -> None:
        selected = self._current_id()
        try:
            self.service.participants.set_custom_order([int(i) for i in ids])
        except ValidationError as exc:
            QMessageBox.warning(self, "Cannot reorder participants", str(exc))
            return
        self.bus.changed.emit()
        if selected is not None:
            for row in range(self.people_table.rowCount()):
                if row_id(self.people_table, row) == selected:
                    self.people_table.selectRow(row)
                    break

    def _move_selected(self, step: int) -> None:
        row = selected_row(self.people_table)
        if row is None:
            return
        target = row + step
        if not 0 <= target < self.people_table.rowCount():
            return
        self.people_table.move_row(row, target + (1 if step > 0 else 0))

    def _update_order_controls(self) -> None:
        custom = self._participant_order == ORDER_CUSTOM
        self.people_table.set_reorder_enabled(custom)
        self.up_button.setVisible(custom)
        self.down_button.setVisible(custom)
        row = selected_row(self.people_table)
        self.up_button.setEnabled(row is not None and row > 0)
        self.down_button.setEnabled(row is not None and row < self.people_table.rowCount() - 1)
        hints = {
            ORDER_ALPHABETICAL: "New expenses list people from A to Z.",
            ORDER_FREQUENT: "People in the most expenses this month come first "
            "(ties use last month, then A to Z), so new regulars rise quickly.",
            ORDER_CUSTOM: "Drag a name up or down, or use Move up / Move down. "
            "New expenses list people in exactly this order.",
        }
        self.order_hint.setText(hints.get(self._participant_order, ""))

    def _populate_owner(self) -> None:
        self.owner_combo.blockSignals(True)
        self.owner_combo.clear()
        self.owner_combo.addItem("Nobody (default)", None)
        for participant in self.service.participants.list_all():
            self.owner_combo.addItem(participant_label(participant), participant.id)
        index = self.owner_combo.findData(self.service.participants.owner_id())
        self.owner_combo.setCurrentIndex(index if index >= 0 else 0)
        self.owner_combo.blockSignals(False)

    def _owner_selected(self) -> None:
        owner = self.owner_combo.currentData()
        try:
            self.service.participants.set_owner_id(owner)
        except ValidationError as exc:
            QMessageBox.warning(self, "Cannot set owner", str(exc))
            self._populate_owner()
            return
        self.bus.changed.emit()

    def _update_default_payer_visibility(self) -> None:
        self.default_payer_holder.setVisible(
            self.payer_mode_combo.currentData() == "fixed"
        )

    def _populate_default_payers(self) -> None:
        self._loading_defaults = True
        self.default_payer_combo.blockSignals(True)
        self.default_payer_combo.clear()
        for participant in self.service.participants.list_all():
            self.default_payer_combo.addItem(
                participant_label(participant), participant.id
            )
        index = self.default_payer_combo.findData(self._default_payer_id)
        if index < 0 and self.default_payer_combo.count():
            index = 0
            self._default_payer_id = self.default_payer_combo.itemData(0)
        if index >= 0:
            self.default_payer_combo.setCurrentIndex(index)
        self.default_payer_combo.blockSignals(False)
        self._loading_defaults = False

    def set_expense_defaults(self, mode: str, participant_id: int | None) -> None:
        self._default_payer_mode = mode if mode in ("recent", "fixed") else "recent"
        self._default_payer_id = participant_id
        self._loading_defaults = True
        self.payer_mode_combo.blockSignals(True)
        index = self.payer_mode_combo.findData(self._default_payer_mode)
        self.payer_mode_combo.setCurrentIndex(index if index >= 0 else 0)
        self.payer_mode_combo.blockSignals(False)
        if participant_id is not None:
            pindex = self.default_payer_combo.findData(participant_id)
            if pindex >= 0:
                self.default_payer_combo.blockSignals(True)
                self.default_payer_combo.setCurrentIndex(pindex)
                self.default_payer_combo.blockSignals(False)
        self._loading_defaults = False
        self._update_default_payer_visibility()

    def _payer_mode_selected(self) -> None:
        if self._loading_defaults:
            return
        mode = self.payer_mode_combo.currentData()
        if mode not in ("recent", "fixed"):
            mode = "recent"
        participant_id = self.default_payer_combo.currentData()
        self._default_payer_mode = mode
        if participant_id is not None:
            self._default_payer_id = participant_id
        self._update_default_payer_visibility()
        self.expense_defaults_changed.emit(mode, self._default_payer_id)

    def _default_payer_selected(self) -> None:
        if self._loading_defaults:
            return
        participant_id = self.default_payer_combo.currentData()
        self._default_payer_id = participant_id
        self.expense_defaults_changed.emit(self._default_payer_mode, participant_id)

    def set_theme(self, theme: str) -> None:
        index = self.theme_combo.findData(theme)
        if index >= 0 and index != self.theme_combo.currentIndex():
            self.theme_combo.blockSignals(True)
            self.theme_combo.setCurrentIndex(index)
            self.theme_combo.blockSignals(False)

    def _theme_selected(self) -> None:
        self.theme_change_requested.emit(self.theme_combo.currentData())

    def refresh(self) -> None:
        participants = self.service.participants.list_ordered(self._participant_order)
        self._populate_default_payers()
        self._populate_owner()
        try:
            balance_rows, _ = self.service.balance_report()
        except ValidationError:
            balance_rows = []
        balances = {row.participant_id: row.net_paise for row in balance_rows}

        owner_id = self.service.participants.owner_id()
        clear_table(self.people_table)
        self.people_table.setRowCount(len(participants))
        for row, participant in enumerate(participants):
            self.people_table.setItem(
                row, 0, make_item(participant.name, data=participant.id)
            )
            self.people_table.setItem(
                row,
                1,
                make_item(
                    ("Active" if participant.active else "Inactive")
                    + (" · keeps this PocketLog" if participant.id == owner_id else "")
                ),
            )
            self.people_table.setItem(
                row, 2, money_item(balances.get(participant.id, 0), show_sign=True)
            )
        self.people_empty.setVisible(not participants)
        self.people_table.setVisible(bool(participants))
        self._update_buttons()

    def _current_id(self) -> int | None:
        row = selected_row(self.people_table)
        if row is None:
            return None
        value = row_id(self.people_table, row)
        return int(value) if value is not None else None

    def _update_buttons(self) -> None:
        participant_id = self._current_id()
        self._update_order_controls()
        self.edit_button.setEnabled(participant_id is not None)
        self.toggle_button.setEnabled(participant_id is not None)
        if participant_id is None:
            self.toggle_button.setText("Deactivate")
            self.toggle_button.setObjectName("danger")
            self.toggle_button.style().unpolish(self.toggle_button)
            self.toggle_button.style().polish(self.toggle_button)
            return
        participant = self.service.participants.get(participant_id)
        self.toggle_button.setText("Deactivate" if participant.active else "Activate")
        self.toggle_button.setObjectName("danger" if participant.active else "secondary")
        self.toggle_button.style().unpolish(self.toggle_button)
        self.toggle_button.style().polish(self.toggle_button)

    def add_participant(self) -> None:
        try:
            self.service.participants.add(self.name_edit.text())
        except ValidationError as exc:
            QMessageBox.warning(self, "Cannot add participant", str(exc))
            return
        self.name_edit.clear()
        self.bus.changed.emit()

    def edit_participant(self) -> None:
        participant_id = self._current_id()
        if participant_id is None:
            return
        participant = self.service.participants.get(participant_id)
        name, accepted = QInputDialog.getText(
            self, "Edit participant", "Participant name:", text=participant.name
        )
        if not accepted:
            return
        try:
            self.service.participants.rename(participant_id, name)
        except ValidationError as exc:
            QMessageBox.warning(self, "Cannot rename participant", str(exc))
            return
        self.bus.changed.emit()

    def toggle_participant(self) -> None:
        participant_id = self._current_id()
        if participant_id is None:
            return
        participant = self.service.participants.get(participant_id)
        if participant.active:
            try:
                rows, _ = self.service.balance_report()
            except ValidationError:
                rows = []
            net = next(
                (row.net_paise for row in rows if row.participant_id == participant_id),
                0,
            )
            if net != 0:
                settled = (
                    f"{participant.name} still has an outstanding balance of "
                    f"{format_inr(net, show_sign=True)}. "
                )
            else:
                settled = ""
            answer = QMessageBox.question(
                self,
                "Deactivate participant?",
                f"Deactivate {participant.name}?\n\n{settled}"
                "Their name will no longer appear for new expenses, but all "
                "historical expenses, settlements and balances are preserved.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        try:
            self.service.participants.set_active(participant_id, not participant.active)
        except ValidationError as exc:
            QMessageBox.warning(self, "Cannot update participant", str(exc))
            return
        self.bus.changed.emit()

    def save_backup(self) -> None:
        filename, _ = QFileDialog.getSaveFileName(self, "Save database backup", f"pocketlog-{datetime.now():%Y%m%d-%H%M%S}.db", "SQLite database (*.db)")
        if not filename:
            return
        try:
            self.service.db.backup(filename)
        except (OSError, sqlite3.Error) as exc:
            QMessageBox.warning(self, "Cannot save backup", str(exc))
            return
        QMessageBox.information(self, "Backup saved", "Your expenses, participants, cards and repayments have been backed up.")
