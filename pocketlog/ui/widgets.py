from __future__ import annotations

from datetime import date

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCalendarWidget,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..models import Participant
from ..money import format_inr
from .theme import NEGATIVE, POSITIVE


class DataBus(QObject):
    """Notifies every page that stored data changed."""

    changed = Signal()


class ReorderTable(QTableWidget):
    """Table whose rows can be dragged into a new order.

    Rows are not moved in place; ``reordered`` reports the new id order (from
    column 0's user data) and the owner saves it and refreshes the table.
    """

    reordered = Signal(list)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setDropIndicatorShown(True)
        self.set_reorder_enabled(False)

    def set_reorder_enabled(self, enabled: bool) -> None:
        self.setDragEnabled(enabled)
        self.setAcceptDrops(enabled)
        self.viewport().setAcceptDrops(enabled)

    def row_ids(self) -> list:
        return [row_id(self, row) for row in range(self.rowCount())]

    def move_row(self, source: int, target: int) -> None:
        """Move ``source`` so it ends up before the row currently at ``target``."""
        ids = self.row_ids()
        if not 0 <= source < len(ids):
            return
        target = max(0, min(target, len(ids)))
        moved = ids.pop(source)
        if target > source:
            target -= 1
        ids.insert(target, moved)
        if ids != self.row_ids():
            self.reordered.emit(ids)

    def dropEvent(self, event) -> None:
        if event.source() is not self or not self.dragEnabled():
            event.ignore()
            return
        source = selected_row(self)
        pos = event.position().toPoint()
        target = self.rowAt(pos.y())
        if target < 0:
            target = self.rowCount()
        elif self.dropIndicatorPosition() == QAbstractItemView.DropIndicatorPosition.BelowItem:
            target += 1
        # Ignore the default move so Qt does not delete the dragged row; the
        # owner rebuilds the table from the saved order instead.
        event.setDropAction(Qt.DropAction.IgnoreAction)
        event.accept()
        if source is not None:
            self.move_row(source, target)


class Card(QFrame):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("card")


def make_scroll_page() -> tuple[QScrollArea, QWidget, QVBoxLayout]:
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    body = QWidget()
    body.setObjectName("scrollBody")
    layout = QVBoxLayout(body)
    layout.setContentsMargins(26, 22, 26, 26)
    layout.setSpacing(16)
    scroll.setWidget(body)
    return scroll, body, layout


def page_header(title: str, subtitle: str) -> tuple[QWidget, QVBoxLayout]:
    holder = QWidget()
    layout = QVBoxLayout(holder)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(3)
    title_label = QLabel(title)
    title_label.setObjectName("pageTitle")
    subtitle_label = QLabel(subtitle)
    subtitle_label.setObjectName("subtitle")
    subtitle_label.setWordWrap(True)
    layout.addWidget(title_label)
    layout.addWidget(subtitle_label)
    return holder, layout


def section_title(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("sectionTitle")
    return label


def configure_table(table: QTableWidget, headers: list[str], stretch_last: bool = True) -> None:
    table.setColumnCount(len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().setVisible(False)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setAlternatingRowColors(True)
    table.setShowGrid(False)
    table.setWordWrap(False)
    table.setSortingEnabled(False)
    header = table.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    if headers:
        header.setSectionResizeMode(len(headers) - 1, QHeaderView.ResizeMode.Stretch)
    table.verticalHeader().setDefaultSectionSize(42)
    table.setMinimumHeight(150)


def money_text(paise: int, show_sign: bool = False) -> str:
    return format_inr(paise, show_sign=show_sign)


def make_item(
    text: str,
    *,
    align_right: bool = False,
    data: object | None = None,
    color: str | None = None,
    bold: bool = False,
    tooltip: str | None = None,
) -> QTableWidgetItem:
    item = QTableWidgetItem(text)
    if align_right:
        item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    if data is not None:
        item.setData(Qt.ItemDataRole.UserRole, data)
    if color:
        item.setForeground(QColor(color))
    if bold:
        font = item.font()
        font.setBold(True)
        item.setFont(font)
    if tooltip:
        item.setToolTip(tooltip)
    return item


def money_item(paise: int, show_sign: bool = False) -> QTableWidgetItem:
    color = None
    if show_sign and paise > 0:
        color = POSITIVE
    elif paise < 0:
        color = NEGATIVE
    return make_item(
        format_inr(paise, show_sign=show_sign),
        align_right=True,
        color=color,
        bold=True,
    )


def participant_net_item(net_paise: int, paid_paise: int, share_paise: int, name: str) -> QTableWidgetItem:
    """Signed amount for one participant: green + when they paid more than
    their share (others owe them), red − when someone else paid for them."""
    if net_paise > 0:
        color, meaning = POSITIVE, f"{name} is owed this amount"
    elif net_paise < 0:
        color, meaning = NEGATIVE, f"{name} owes this amount"
    else:
        color, meaning = None, f"{name} is even on this expense"
    return make_item(
        format_inr(net_paise, show_sign=True),
        align_right=True,
        color=color,
        bold=True,
        tooltip=f"{meaning}\nPaid {format_inr(paid_paise)} · Own share {format_inr(share_paise)}",
    )


def clear_table(table: QTableWidget) -> None:
    table.clearContents()
    table.setRowCount(0)


def selected_row(table: QTableWidget) -> int | None:
    rows = table.selectionModel().selectedRows() if table.selectionModel() else []
    if not rows:
        return None
    return rows[0].row()


def row_id(table: QTableWidget, row: int) -> object | None:
    item = table.item(row, 0)
    return item.data(Qt.ItemDataRole.UserRole) if item else None


def display_date(value: date) -> str:
    return value.strftime("%d %b %Y")


def participant_label(participant: Participant) -> str:
    return participant.name if participant.active else f"{participant.name} (inactive)"


def fill_participant_combo(combo, participants: list[Participant], all_label: str | None = None) -> None:
    current = combo.currentData()
    combo.blockSignals(True)
    combo.clear()
    if all_label is not None:
        combo.addItem(all_label, None)
    for participant in participants:
        combo.addItem(participant_label(participant), participant.id)
    index = combo.findData(current)
    combo.setCurrentIndex(index if index >= 0 else 0)
    combo.blockSignals(False)


def hline() -> QFrame:
    line = QFrame()
    line.setFrameShape(QFrame.Shape.HLine)
    line.setStyleSheet("color: #d9d9d9;")
    return line


def empty_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("emptyState")
    label.setWordWrap(True)
    return label


def stat_card(title: str, hint: str = "") -> tuple[Card, QLabel, QLabel]:
    card = Card()
    layout = QVBoxLayout(card)
    layout.setContentsMargins(16, 14, 16, 14)
    layout.setSpacing(4)
    title_label = QLabel(title.upper())
    title_label.setObjectName("cardTitle")
    value_label = QLabel("₹0.00")
    value_label.setObjectName("statValue")
    hint_label = QLabel(hint)
    hint_label.setObjectName("statHint")
    hint_label.setWordWrap(True)
    layout.addWidget(title_label)
    layout.addWidget(value_label)
    layout.addWidget(hint_label)
    return card, value_label, hint_label


def card_with_layout(margins: tuple[int, int, int, int] = (16, 14, 16, 14)):
    card = Card()
    layout = QVBoxLayout(card)
    layout.setContentsMargins(*margins)
    layout.setSpacing(10)
    return card, layout


def toolbar_row(*widgets) -> QWidget:
    holder = QWidget()
    layout = QHBoxLayout(holder)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(8)
    for widget in widgets:
        if widget is None:
            layout.addStretch(1)
        else:
            layout.addWidget(widget)
    return holder


def configure_date_edit(edit) -> None:
    edit.setCalendarPopup(True)
    edit.setDisplayFormat("dd MMM yyyy")
    edit.setMinimumWidth(185)
    edit.setAccessibleName("Date")
    calendar = edit.calendarWidget()
    calendar.setMinimumSize(400, 320)
    calendar.setGridVisible(False)
    calendar.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
    calendar.setNavigationBarVisible(True)
