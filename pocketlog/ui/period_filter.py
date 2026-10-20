from __future__ import annotations

from datetime import date

from PySide6.QtCore import QDate, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from ..models import Participant, Period
from ..reports import (
    ALL_TIME,
    CUSTOM,
    PRESET_LABELS,
    PREVIOUS_MONTH,
    SELECTED_MONTH,
    THIS_MONTH,
    THIS_YEAR,
    default_custom_range,
    resolve_period,
)
from .widgets import fill_participant_combo

MONTH_NAMES = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


class PeriodFilterWidget(QFrame):
    """Date preset + optional participant filter used on several pages."""

    applied = Signal()

    def __init__(
        self,
        participants: list[Participant],
        *,
        default_preset: str = THIS_MONTH,
        allow_all_time: bool = True,
        show_all_participants: bool = True,
        parent=None,
    ):
        super().__init__(parent)
        self.setObjectName("filterCard")
        today = date.today()

        self.preset_combo = QComboBox()
        presets = [THIS_MONTH, PREVIOUS_MONTH, SELECTED_MONTH, THIS_YEAR, CUSTOM]
        if allow_all_time:
            presets.append(ALL_TIME)
        for preset in presets:
            self.preset_combo.addItem(PRESET_LABELS[preset], preset)

        self.month_combo = QComboBox()
        self.month_combo.addItems(MONTH_NAMES)
        self.month_combo.setCurrentIndex(today.month - 1)
        self.year_spin = QSpinBox()
        self.year_spin.setRange(2000, 2100)
        self.year_spin.setValue(today.year)
        self.year_spin.setFixedWidth(82)

        start_default, end_default = default_custom_range(today)
        self.start_edit = QDateEdit(QDate(start_default.year, start_default.month, start_default.day))
        self.end_edit = QDateEdit(QDate(end_default.year, end_default.month, end_default.day))
        for edit in (self.start_edit, self.end_edit):
            edit.setCalendarPopup(True)
            edit.setDisplayFormat("dd MMM yyyy")

        self.participant_combo = QComboBox()
        if show_all_participants:
            fill_participant_combo(self.participant_combo, participants, "All participants")
        else:
            fill_participant_combo(self.participant_combo, participants)

        self.apply_button = QPushButton("Apply")
        self.apply_button.setObjectName("primary")
        self.apply_button.setToolTip("Apply the selected filters")

        row1 = QHBoxLayout()
        row1.setSpacing(8)
        period_label = QLabel("Period")
        period_label.setObjectName("muted")
        row1.addWidget(period_label)
        row1.addWidget(self.preset_combo)
        row1.addWidget(self.month_combo)
        row1.addWidget(self.year_spin)
        row1.addWidget(self.start_edit)
        row1.addWidget(self.end_edit)
        row1.addStretch(1)

        row2 = QHBoxLayout()
        row2.setSpacing(8)
        if show_all_participants:
            participant_label = QLabel("Participant")
            participant_label.setObjectName("muted")
            row2.addWidget(participant_label)
            row2.addWidget(self.participant_combo)
        row2.addStretch(1)
        row2.addWidget(self.apply_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 11, 14, 11)
        layout.setSpacing(8)
        layout.addLayout(row1)
        layout.addLayout(row2)

        index = self.preset_combo.findData(default_preset)
        self.preset_combo.setCurrentIndex(index if index >= 0 else 0)
        self.preset_combo.currentIndexChanged.connect(self._update_visibility)
        self.apply_button.clicked.connect(self.applied.emit)
        self._update_visibility()

    def _update_visibility(self) -> None:
        preset = self.preset_combo.currentData()
        selected_month = preset == SELECTED_MONTH
        custom = preset == CUSTOM
        self.month_combo.setVisible(selected_month)
        self.year_spin.setVisible(selected_month)
        self.start_edit.setVisible(custom)
        self.end_edit.setVisible(custom)

    def refresh_participants(self, participants: list[Participant]) -> None:
        fill_participant_combo(self.participant_combo, participants, "All participants")

    def participant_id(self) -> int | None:
        return self.participant_combo.currentData()

    def period(self) -> Period:
        return resolve_period(
            self.preset_combo.currentData(),
            year=self.year_spin.value(),
            month=self.month_combo.currentIndex() + 1,
            custom_start=self.start_edit.date().toPython(),
            custom_end=self.end_edit.date().toPython(),
        )

    def set_participant(self, participant_id: int | None) -> None:
        index = self.participant_combo.findData(participant_id)
        if index >= 0:
            self.participant_combo.setCurrentIndex(index)
