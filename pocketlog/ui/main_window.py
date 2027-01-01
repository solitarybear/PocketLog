from __future__ import annotations

from PySide6.QtCore import QSettings, QSize, Qt
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import APP_NAME, __version__
from ..db import Database
from ..participants import ORDER_ALPHABETICAL, ORDER_MODES
from ..reports import ReportService
from .balances_page import BalancesPage
from .cards_page import CardsPage
from .dashboard_page import DashboardPage
from .expenses_page import ExpensesPage
from .reports_page import ReportsPage
from .settings_page import SettingsPage
from .sections import CollapsibleSection, SectionStateStore
from .settlements_page import SettlementsPage
from .theme import palette, stylesheet
from .titlebar import FramelessMainWindow
from .widgets import DataBus, themed_icon


SIDEBAR_WIDTH = 226


def _migrate_legacy_settings(settings: QSettings) -> None:
    """Copy theme and geometry from the pre-rename Hisaab settings once."""
    if settings.contains("theme"):
        return
    legacy = QSettings("Hisaab", "Hisaab")
    for key in ("theme", "geometry"):
        value = legacy.value(key)
        if value is not None:
            settings.setValue(key, value)
    settings.sync()


class MainWindow(FramelessMainWindow):
    def __init__(self, db: Database, settings: QSettings | None = None):
        super().__init__()
        self.db = db
        self.service = ReportService(db)
        self.bus = DataBus(self)
        if settings is None:
            self.qsettings = QSettings("PocketLog", "PocketLog")
            _migrate_legacy_settings(self.qsettings)
        else:
            self.qsettings = settings
        theme = self.qsettings.value("theme", "light")
        if theme not in ("light", "dark"):
            theme = "light"
        self.theme = theme

        payer_mode = self.qsettings.value("default_payer_mode", "recent")
        if payer_mode not in ("recent", "fixed"):
            payer_mode = "recent"
        payer_id = self.qsettings.value("default_payer_id", None)
        try:
            payer_id = int(payer_id) if payer_id not in (None, "") else None
        except (TypeError, ValueError):
            payer_id = None
        self.default_payer_mode = payer_mode
        self.default_payer_id = payer_id
        order = self.qsettings.value("participant_order", ORDER_ALPHABETICAL)
        self.participant_order = order if order in ORDER_MODES else ORDER_ALPHABETICAL
        self.section_store = SectionStateStore(self.qsettings, self)

        self.setWindowTitle(f"{APP_NAME} — Expense Sharing")
        self.setMinimumSize(1040, 700)
        self.resize(1240, 820)

        root = self.build_frame(SIDEBAR_WIDTH)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self.title_bar)
        root_layout = QHBoxLayout()
        root_layout.setContentsMargins(0, 1, 1, 1)
        root_layout.setSpacing(0)
        outer.addLayout(root_layout, 1)

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(SIDEBAR_WIDTH + 1)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(12, 16, 13, 16)
        sidebar_layout.setSpacing(4)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons: list[QPushButton] = []
        nav_items = [
            "Dashboard",
            "Expenses",
            "Balances",
            "Settlements",
            "Reports",
            "Settings",
            "Credit cards",
        ]
        self.nav_icons = [
            "nav-dashboard", "nav-expenses", "nav-balances", "nav-settlements",
            "nav-reports", "nav-settings", "nav-cards",
        ]
        for index, label in enumerate(nav_items):
            button = QPushButton(f"  {label}")
            button.setObjectName("navButton")
            button.setCheckable(True)
            button.setIconSize(QSize(20, 20))
            # Keyboard users still get a focus ring; a click leaves none behind.
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(
                lambda _checked=False, i=index: self.go_to_page(i)
            )
            self.nav_group.addButton(button)
            self.nav_buttons.append(button)
            sidebar_layout.addWidget(button)

        sidebar_layout.removeWidget(self.nav_buttons[5])
        sidebar_layout.addWidget(self.nav_buttons[5])
        sidebar_layout.addStretch(1)
        self.theme_button = QPushButton("")
        self.theme_button.setObjectName("navButton")
        self.theme_button.setIconSize(QSize(20, 20))
        self.theme_button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.theme_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_button.clicked.connect(self.toggle_theme)
        sidebar_layout.addWidget(self.theme_button)
        version = QLabel(f"  Offline · v{__version__}")
        version.setObjectName("appVersion")
        sidebar_layout.addWidget(version)
        root_layout.addWidget(sidebar)

        self.stack = QStackedWidget()
        root_layout.addWidget(self.stack, 1)

        self.dashboard_page = DashboardPage(self.service, self.bus)
        self.expenses_page = ExpensesPage(self.service, self.bus)
        self.balances_page = BalancesPage(self.service, self.bus)
        self.settlements_page = SettlementsPage(self.service, self.bus)
        self.reports_page = ReportsPage(self.service, self.bus)
        self.settings_page = SettingsPage(
            self.service,
            self.bus,
            current_theme=self.theme,
            default_payer_mode=self.default_payer_mode,
            default_payer_id=self.default_payer_id,
            participant_order=self.participant_order,
            section_layout=self.section_store.policy,
        )
        self.cards_page = CardsPage(self.service, self.bus)
        self.pages = [
            self.dashboard_page,
            self.expenses_page,
            self.balances_page,
            self.settlements_page,
            self.reports_page,
            self.settings_page,
            self.cards_page,
        ]
        for page in self.pages:
            self.stack.addWidget(page)

        self.dashboard_page.add_expense_requested.connect(self.expenses_page.add_expense)

        self.balances_page.record_settlement_requested.connect(
            lambda: self.go_to_page(3)
        )
        self.settings_page.theme_change_requested.connect(self.set_theme)
        self.settings_page.expense_defaults_changed.connect(
            self._set_expense_defaults
        )
        self.expenses_page.set_default_payer(
            self.default_payer_mode, self.default_payer_id
        )
        self.expenses_page.set_participant_order(self.participant_order)
        self.expenses_page.theme = self.theme
        self.settings_page.participant_order_changed.connect(self._set_participant_order)
        self.settings_page.section_layout_changed.connect(self.section_store.set_policy)
        self.section_store.attach(self.stack.findChildren(CollapsibleSection))
        self.bus.changed.connect(self._refresh_visible_page)

        self.apply_theme()
        self.go_to_page(0)
        self.frame.setFocus()
        geometry = self.qsettings.value("geometry")
        if geometry is not None:
            self.restoreGeometry(geometry)

    def _refresh_visible_page(self) -> None:
        page = self.stack.currentWidget()
        refresh = getattr(page, "refresh", None)
        if callable(refresh):
            refresh()

    def go_to_page(self, index: int) -> None:
        if not 0 <= index < len(self.pages):
            return
        self.stack.setCurrentIndex(index)
        self.nav_buttons[index].setChecked(True)
        refresh = getattr(self.pages[index], "refresh", None)
        if callable(refresh):
            refresh()

    def _set_expense_defaults(self, mode: str, participant_id) -> None:
        if mode not in ("recent", "fixed"):
            mode = "recent"
        if participant_id is not None:
            try:
                participant_id = int(participant_id)
            except (TypeError, ValueError):
                participant_id = None
        self.default_payer_mode = mode
        self.default_payer_id = participant_id
        self.qsettings.setValue("default_payer_mode", mode)
        if participant_id is None:
            self.qsettings.remove("default_payer_id")
        else:
            self.qsettings.setValue("default_payer_id", participant_id)
        self.expenses_page.set_default_payer(mode, participant_id)

    def _set_participant_order(self, mode: str) -> None:
        if mode not in ORDER_MODES:
            return
        self.participant_order = mode
        self.qsettings.setValue("participant_order", mode)
        self.expenses_page.set_participant_order(mode)

    def set_theme(self, theme: str) -> None:
        if theme not in ("light", "dark"):
            return
        self.theme = theme
        self.qsettings.setValue("theme", theme)
        self.apply_theme()
        self.settings_page.set_theme(theme)
        self.expenses_page.set_theme(theme)

    def apply_theme(self) -> None:
        app = QApplication.instance()
        if app is not None:
            app.setProperty("pocketlogTheme", self.theme)
            app.setStyleSheet(stylesheet(self.theme))
        self.theme_button.setText(
            "  Light theme" if self.theme == "dark" else "  Dark theme"
        )
        color = palette(self.theme)["text"]
        self.theme_button.setIcon(
            themed_icon("theme-light" if self.theme == "dark" else "theme-dark", color)
        )
        for button, icon in zip(self.nav_buttons, self.nav_icons):
            button.setIcon(themed_icon(icon, color))
        self.update_frame()

    def toggle_theme(self) -> None:
        self.set_theme("light" if self.theme == "dark" else "dark")

    def closeEvent(self, event) -> None:
        self.qsettings.setValue("geometry", self.saveGeometry())
        super().closeEvent(event)
