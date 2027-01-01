from __future__ import annotations

from datetime import date
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QDate, QEvent, QObject, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetricsF, QIcon, QPainter, QPen, QPixmap, QTextCharFormat
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCalendarWidget,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLayout,
    QScrollArea,
    QStyleOptionViewItem,
    QStyledItemDelegate,
    QTableWidget,
    QTableView,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..models import Participant
from ..money import format_inr
from .theme import NEGATIVE, POSITIVE, palette


_ASSETS = Path(__file__).resolve().parent / "assets"

# Columns holding amounts: their headers line up with the right-aligned numbers.
MONEY_HEADERS = {
    "Amount", "Net", "Paid", "Share", "Net activity", "Opening", "Closing",
    "Settlements sent", "Received", "Net balance", "Purchases", "Repaid",
    "Outstanding", "Period spending", "Paid (period)", "Share (period)",
    "Charges", "Total",
}


@lru_cache(maxsize=None)
def themed_icon(name: str, color: str) -> QIcon:
    """An icon from ``assets`` drawn in ``color`` (they are stored in grey)."""
    svg = (_ASSETS / f"{name}.svg").read_text(encoding="utf-8").replace("#8a8a8a", color)
    # Draw at twice the size so the lines stay sharp on high-density screens.
    svg = svg.replace('width="20" height="20" viewBox', 'width="40" height="40" viewBox', 1)
    pixmap = QPixmap()
    pixmap.loadFromData(svg.encode(), "SVG")
    return QIcon(pixmap)


def field(label: str, editor: QWidget | QLayout) -> QVBoxLayout:
    """A small caption above its input, so several fields fit on one line."""
    layout = QVBoxLayout()
    layout.setSpacing(5)
    caption = QLabel(label)
    caption.setObjectName("fieldLabel")
    layout.addWidget(caption)
    if isinstance(editor, QWidget):
        caption.setBuddy(editor)
        layout.addWidget(editor)
    else:
        layout.addLayout(editor)
    return layout


def align_headers(table: QTableWidget) -> None:
    for column in range(table.columnCount()):
        item = table.horizontalHeaderItem(column)
        money = item.text() in MONEY_HEADERS
        side = Qt.AlignmentFlag.AlignRight if money else Qt.AlignmentFlag.AlignLeft
        item.setTextAlignment(side | Qt.AlignmentFlag.AlignVCenter)


# Item data: colour of a rounded badge drawn behind a right-aligned amount.
BADGE_ROLE = Qt.ItemDataRole.UserRole + 1


class BandDelegate(QStyledItemDelegate):
    """Paints an item's own background and badge, which styled cells leave out."""

    def paint(self, painter, option, index) -> None:
        band = index.data(Qt.ItemDataRole.BackgroundRole)
        if band is not None:
            painter.fillRect(option.rect, band)
        badge = index.data(BADGE_ROLE)
        if badge is not None:
            # Measure with the font really drawn: the table's, as bold as the item.
            styled = QStyleOptionViewItem(option)
            self.initStyleOption(styled, index)
            font = QFont(option.font)
            font.setBold(styled.font.bold())
            text_width = QFontMetricsF(font).horizontalAdvance(index.data())
            # The text ends 11 px from the cell's edge: 8 of padding, 3 of margin.
            width = text_width + 14
            area = QRectF(option.rect.right() - 3 - width, option.rect.top() + 2.5, width, option.rect.height() - 6)
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(badge))
            painter.drawRoundedRect(area, 7, 7)
            painter.restore()
        super().paint(painter, option, index)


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
    table.setAlternatingRowColors(False)
    table.setShowGrid(False)
    table.setWordWrap(False)
    table.setSortingEnabled(False)
    header = table.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    if headers:
        align_headers(table)
        # Amounts stay together on the right; the names get the spare width.
        stretch = 0 if headers[-1] in MONEY_HEADERS else len(headers) - 1
        header.setSectionResizeMode(stretch, QHeaderView.ResizeMode.Stretch)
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
    title_label = QLabel(title)
    title_label.setObjectName("cardTitle")
    value_label = QLabel("₹0.00")
    value_label.setObjectName("statValue")
    hint_label = QLabel(hint)
    hint_label.setObjectName("statHint")
    hint_label.setWordWrap(True)
    layout.addWidget(title_label)
    layout.addWidget(value_label)
    layout.addWidget(hint_label)
    layout.addStretch(1)  # keeps values level when one hint wraps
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


class DatePopup(QCalendarWidget):
    """Month calendar for date boxes: a rounded card with round day marks."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("datePopup")
        # Plain QWidget subclasses ignore stylesheet backgrounds without this.
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setMinimumSize(400, 340)
        self.setGridVisible(False)
        self.setFirstDayOfWeek(Qt.DayOfWeek.Monday)
        self.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        self.setHorizontalHeaderFormat(QCalendarWidget.HorizontalHeaderFormat.ShortDayNames)
        self.layout().setContentsMargins(12, 10, 12, 12)
        self._days = self.findChild(QTableView, "qt_calendar_calendarview").viewport()
        self._days.setMouseTracking(True)
        self._days.installEventFilter(self)
        self._colors = palette("light")

    def showEvent(self, event) -> None:
        colors = self._colors = palette(QApplication.instance().property("pocketlogTheme") or "light")
        for name, icon in (("prevmonth", "calendar-previous"), ("nextmonth", "calendar-next")):
            button = self.findChild(QToolButton, f"qt_calendar_{name}")
            button.setIcon(themed_icon(icon, colors["text"]))
            button.setIconSize(QSize(20, 20))
        header = QTextCharFormat()
        header.setForeground(QColor(colors["muted"]))
        header.setBackground(QColor(colors["card"]))
        self.setHeaderTextFormat(header)
        # The weekend would otherwise be red, which here means money owed.
        for day in (Qt.DayOfWeek.Saturday, Qt.DayOfWeek.Sunday):
            self.setWeekdayTextFormat(day, header)
        super().showEvent(event)

    def eventFilter(self, watched, event) -> bool:
        if watched is self._days and event.type() in (QEvent.Type.MouseMove, QEvent.Type.Leave):
            self._days.update()
        return super().eventFilter(watched, event)

    def paintCell(self, painter, rect, date) -> None:
        colors = self._colors
        size = min(rect.width(), rect.height()) - 2
        mark = QRectF(0, 0, size, size)
        mark.moveCenter(QRectF(rect).center())
        text = colors["text"] if date.month() == self.monthShown() else colors["muted"]
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        if date == self.selectedDate():
            painter.setBrush(QColor(colors["accent"]))
            painter.drawEllipse(mark)
            text = "#ffffff"
        elif rect.contains(self._days.mapFromGlobal(QCursor.pos())):
            painter.setBrush(QColor(colors["selection"]))
            painter.drawEllipse(mark)
        elif date == QDate.currentDate():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(colors["accent"]), 1.5))
            painter.drawEllipse(mark)
        painter.setPen(QColor(text))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, str(date.day()))
        painter.restore()


def configure_date_edit(edit) -> None:
    edit.setCalendarPopup(True)
    edit.setDisplayFormat("dd MMM yyyy")
    edit.setMinimumWidth(185)
    edit.setAccessibleName("Date")
    edit.setCalendarWidget(DatePopup())
    # The pop-up window itself is see-through so the card's round corners show.
    popup = edit.calendarWidget().window()
    if popup is not edit.window():
        popup.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        popup.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        popup.setWindowFlag(Qt.WindowType.NoDropShadowWindowHint)
