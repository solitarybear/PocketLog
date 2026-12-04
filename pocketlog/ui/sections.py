"""Collapsible, resizable page sections.

Every table section on Dashboard, Balances, Reports, Settings and Credit cards
is a :class:`CollapsibleSection`. Each one has two header controls:

* the chevron on the left collapses the whole section to its title bar;
* the arrows on the right switch between *compact* (a few rows with an inner
  scrollbar) and *full length* (every row visible, so only the page scrolls).

:class:`SectionStateStore` applies the user's Settings preference — always
compact, always full length, or remember how each section was left.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QTableWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

_ASSETS = Path(__file__).resolve().parent / "assets"

COMPACT = "compact"
FULL = "full"
REMEMBER = "remember"
SIZE_MODES = (COMPACT, FULL)
LAYOUT_POLICIES = (COMPACT, FULL, REMEMBER)
POLICY_LABELS = {
    COMPACT: "Compact (show about 5 rows)",
    FULL: "Full length (show every row)",
    REMEMBER: "Remember how each section was left",
}
COMPACT_ROWS = 5


@lru_cache(maxsize=None)
def _icon(name: str) -> QIcon:
    return QIcon(str(_ASSETS / name))


class CollapsibleSection(QFrame):
    """A card with a collapsible body whose tables can show all rows or a few."""

    state_changed = Signal()

    def __init__(self, key: str, title: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("card")
        self.key = key
        self.mode = COMPACT
        self.collapsed = False
        self._tables: list[QTableWidget] = []

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 12, 16, 14)
        outer.setSpacing(10)

        header = QHBoxLayout()
        header.setSpacing(6)
        self.collapse_button = QToolButton()
        self.collapse_button.setObjectName("sectionTool")
        self.collapse_button.setIconSize(QSize(16, 16))
        self.collapse_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.collapse_button.clicked.connect(self.toggle_collapsed)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("sectionTitle")
        self.count_label = QLabel("")
        self.count_label.setObjectName("muted")
        self.size_button = QToolButton()
        self.size_button.setObjectName("sectionTool")
        self.size_button.setIconSize(QSize(16, 16))
        self.size_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.size_button.clicked.connect(self.toggle_mode)
        header.addWidget(self.collapse_button)
        header.addWidget(self.title_label)
        header.addStretch(1)
        header.addWidget(self.count_label)
        header.addWidget(self.size_button)
        outer.addLayout(header)

        self.body = QWidget()
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(10)
        outer.addWidget(self.body)

        # Clicking the title also collapses/expands, like a disclosure header.
        self.title_label.mousePressEvent = lambda _event: self.toggle_collapsed()
        self.title_label.setCursor(Qt.CursorShape.PointingHandCursor)
        self._update_controls()

    # ----- tables -------------------------------------------------------
    def add_table(self, table: QTableWidget) -> None:
        """Track a table so its height follows the section mode."""
        self._tables.append(table)
        model = table.model()
        for signal in (model.rowsInserted, model.rowsRemoved, model.modelReset):
            signal.connect(self._schedule_fit)
        self._fit_table(table)

    def _schedule_fit(self, *_args) -> None:
        self.fit_tables()
        # Column widths settle after the event loop runs; fit again then so a
        # newly needed horizontal scrollbar is accounted for.
        QTimer.singleShot(0, self.fit_tables)

    def fit_tables(self) -> None:
        for table in self._tables:
            self._fit_table(table)
        self._update_controls()

    def _fit_table(self, table: QTableWidget) -> None:
        rows = table.rowCount()
        shown = rows if self.mode == FULL else min(rows, COMPACT_ROWS)
        shown = max(shown, 1)
        header = table.horizontalHeader()
        height = 0 if header.isHidden() else header.sizeHint().height()
        for row in range(min(shown, rows)):
            height += table.rowHeight(row)
        if rows == 0:
            height += table.verticalHeader().defaultSectionSize()
        height += table.frameWidth() * 2
        hbar = table.horizontalScrollBar()
        if hbar.maximum() > 0:
            height += hbar.sizeHint().height()
        table.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
            if self.mode == FULL or rows <= COMPACT_ROWS
            else Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        table.setMinimumHeight(0)
        table.setFixedHeight(height)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        QTimer.singleShot(0, self.fit_tables)

    # ----- state --------------------------------------------------------
    def set_state(self, mode: str, collapsed: bool, *, notify: bool = False) -> None:
        self.mode = mode if mode in SIZE_MODES else COMPACT
        self.collapsed = bool(collapsed)
        self.body.setVisible(not self.collapsed)
        self.fit_tables()
        if notify:
            self.state_changed.emit()

    def toggle_mode(self) -> None:
        self.set_state(FULL if self.mode == COMPACT else COMPACT, self.collapsed, notify=True)

    def toggle_collapsed(self) -> None:
        self.set_state(self.mode, not self.collapsed, notify=True)

    def _update_controls(self) -> None:
        self.collapse_button.setIcon(
            _icon("chevron-right.svg" if self.collapsed else "chevron-open.svg")
        )
        self.collapse_button.setToolTip("Expand section" if self.collapsed else "Collapse section")
        self.collapse_button.setAccessibleName(self.collapse_button.toolTip())
        largest = max((t.rowCount() for t in self._tables), default=0)
        self.size_button.setVisible(bool(self._tables) and not self.collapsed)
        self.size_button.setEnabled(largest > COMPACT_ROWS)
        if self.mode == FULL:
            self.size_button.setIcon(_icon("section-compact.svg"))
            self.size_button.setToolTip(f"Show fewer rows (about {COMPACT_ROWS})")
        else:
            self.size_button.setIcon(_icon("section-expand.svg"))
            self.size_button.setToolTip("Show every row (full length)")
        if largest <= COMPACT_ROWS:
            self.size_button.setToolTip("All rows are already visible")
        self.size_button.setAccessibleName(self.size_button.toolTip())
        hidden = self.collapsed or (self.mode == COMPACT and largest > COMPACT_ROWS)
        self.count_label.setText(
            f"{largest} rows" if self._tables and hidden and largest else ""
        )


def collapsible_section(key: str, title: str) -> tuple[CollapsibleSection, QVBoxLayout]:
    section = CollapsibleSection(key, title)
    return section, section.body_layout


class SectionStateStore(QObject):
    """Applies and persists the section layout preference."""

    def __init__(self, settings: QSettings, parent: QObject | None = None):
        super().__init__(parent)
        self.settings = settings
        policy = settings.value("section_layout", COMPACT)
        self.policy = policy if policy in LAYOUT_POLICIES else COMPACT
        self.sections: list[CollapsibleSection] = []

    def attach(self, sections: list[CollapsibleSection]) -> None:
        for section in sections:
            if section in self.sections:
                continue
            self.sections.append(section)
            section.set_state(*self._initial_state(section))
            section.state_changed.connect(lambda s=section: self._save(s))

    def _initial_state(self, section: CollapsibleSection) -> tuple[str, bool]:
        if self.policy != REMEMBER:
            return self.policy, False
        mode = self.settings.value(f"sections/{section.key}/mode", COMPACT)
        collapsed = str(self.settings.value(f"sections/{section.key}/collapsed", "false")).lower() == "true"
        return (mode if mode in SIZE_MODES else COMPACT), collapsed

    def _save(self, section: CollapsibleSection) -> None:
        self.settings.setValue(f"sections/{section.key}/mode", section.mode)
        self.settings.setValue(f"sections/{section.key}/collapsed", section.collapsed)

    def set_policy(self, policy: str) -> None:
        if policy not in LAYOUT_POLICIES:
            return
        self.policy = policy
        self.settings.setValue("section_layout", policy)
        if policy != REMEMBER:
            for section in self.sections:
                section.set_state(policy, False, notify=True)
