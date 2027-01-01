from __future__ import annotations

from pathlib import Path

_ASSET_DIR = Path(__file__).resolve().parent / "assets"
_CHEVRON = (_ASSET_DIR / "chevron-down.svg").as_posix()
_CHECKMARK = (_ASSET_DIR / "checkmark.svg").as_posix()

# Calm surfaces with thin dividers, warm cream in light and grey in dark; the sidebar and title bar are one
# shade darker than the canvas. Ubuntu orange (#E95420) marks primary actions.
LIGHT = {
    "bg": "#f4f2ea",
    "card": "#faf9f4",
    "popup": "#f8f6f0",
    "card_alt": "#ebe8dd",
    "text": "#29261f",
    "muted": "#67635a",
    "border": "#dbd7ca",
    "input": "#fffefa",
    "header": "#ebe8dd",
    "selection": "#e0dccf",
    "accent": "#e95420",
    "accent_hover": "#cf3f0f",
    "sidebar": "#ebe8de",
    "hover": "#e5e1d5",
    "danger": "#c01c28",
}

DARK = {
    "bg": "#1f1f1f",
    "card": "#242424",
    "popup": "#1f1f1f",
    "card_alt": "#303030",
    "text": "#f2f2f2",
    "muted": "#a3a3a3",
    "border": "#363636",
    "input": "#2b2b2b",
    "header": "#2b2b2b",
    "selection": "#3a3a3a",
    "accent": "#e95420",
    "accent_hover": "#f26b3a",
    "sidebar": "#181818",
    "hover": "#262626",
    "danger": "#ff6b6b",
}


def palette(theme: str) -> dict[str, str]:
    return DARK if theme == "dark" else LIGHT


# Date header rows on the Expenses page: PocketLog's orange as a ledger tab.
# Text is a deeper (light) or softer (dark) orange than the accent so it reads
# easily as text; red and green stay reserved for money.
DAY_HEADER = {
    "light": {"band": "#f7dccd", "text": "#a8380c", "badge": "#b83c0c", "badge_text": "#ffffff"},
    "dark": {"band": "#3a2820", "text": "#ff8a5c", "badge": "#ff8a5c", "badge_text": "#1f0d05"},
}

POSITIVE = "#2ec27e"
NEGATIVE = "#e01b24"


def stylesheet(theme: str = "light") -> str:
    c = palette(theme)
    return f"""
    * {{
        font-family: "Ubuntu", "Segoe UI", "Cantarell", "Noto Sans", "DejaVu Sans", sans-serif;
        font-size: 11pt;
        color: {c["text"]};
    }}
    QDialog, QMessageBox {{ background: {c["bg"]}; }}
    /* The window frame paints the canvas; pages let it show through. */
    QMainWindow, QScrollArea, QWidget#scrollBody {{ background: transparent; }}
    QCalendarWidget#datePopup {{
        background: {c["card"]};
        border: 1px solid {c["border"]};
        border-radius: 14px;
    }}
    QCalendarWidget QWidget {{ background: transparent; }}
    QCalendarWidget QAbstractItemView {{
        border: none;
        outline: none;
        selection-background-color: transparent;
    }}
    QCalendarWidget QToolButton {{
        background: transparent;
        border: none;
        border-radius: 9px;
        padding: 6px 10px;
        font-weight: 600;
    }}
    QCalendarWidget QToolButton:hover {{ background: {c["selection"]}; }}
    QCalendarWidget QToolButton::menu-indicator {{ image: none; }}
    QCalendarWidget QSpinBox {{ background: {c["input"]}; }}
    QMenu, QCalendarWidget QMenu {{
        background: {c["card"]};
        border: 1px solid {c["border"]};
        padding: 5px;
    }}
    QMenu::item {{ padding: 6px 22px; border-radius: 6px; }}
    QMenu::item:selected {{ background: {c["selection"]}; }}
    QLineEdit#amountInput {{ font-size: 17pt; font-weight: 700; }}
    QDialog#popupOverlay {{ background: transparent; }}
    QFrame#popupPanel {{
        background: {c["popup"]};
        border: 1px solid {c["border"]};
        border-radius: 16px;
    }}
    QFrame#popupHeader, QFrame#popupFooter {{ background: transparent; border: none; }}
    QFrame#popupHeader {{ border-bottom: 1px solid {c["border"]}; }}
    QFrame#popupFooter {{ border-top: 1px solid {c["border"]}; }}
    QFrame#popupDivider {{ background: {c["border"]}; border: none; }}
    QFrame#popupPanel QScrollArea, QWidget#popupBody {{ background: transparent; }}
    QLabel#popupTitle {{ font-size: 14pt; font-weight: 600; }}
    QLabel#fieldLabel {{ color: {c["muted"]}; font-size: 10pt; }}
    QToolButton#popupClose {{
        background: transparent;
        border: none;
        border-radius: 8px;
        font-size: 13pt;
        min-width: 34px;
        min-height: 34px;
    }}
    QToolButton#popupClose:hover {{ background: {c["selection"]}; }}
    QPushButton:focus {{ border: 2px solid {c["accent"]}; }}
    QScrollArea {{ border: none; }}

    QFrame#sidebar, QFrame#titleBar {{ background: transparent; border: none; }}
    QLabel#appName {{ font-size: 13pt; font-weight: 700; }}
    QLabel#appVersion {{ color: {c["muted"]}; font-size: 9pt; }}
    QToolButton#windowButton {{
        background: {c["selection"]};
        border: none;
        border-radius: 13px;
        padding: 0;
    }}
    QToolButton#windowButton:hover {{ background: {c["border"]}; }}
    QToolButton#windowButton:pressed {{ background: {c["muted"]}; }}
    QPushButton#navButton {{
        text-align: left;
        padding: 9px 12px;
        border: 1px solid transparent;
        border-radius: 9px;
        background: transparent;
    }}
    QPushButton#navButton:hover {{ background: {c["hover"]}; }}
    QPushButton#navButton:checked {{ background: {c["selection"]}; }}
    QPushButton#navButton:focus {{ border: 1px solid {c["accent"]}; }}

    QLabel#pageTitle {{
        font-size: 18pt;
        font-weight: 600;
    }}
    QLabel#subtitle, QLabel#muted {{ color: {c["muted"]}; }}
    QLabel#cardTitle {{ color: {c["muted"]}; font-size: 10pt; }}
    QLabel#statValue {{
        font-size: 20pt;
        font-weight: 600;
    }}
    QLabel#statHint {{ color: {c["muted"]}; font-size: 10pt; }}
    QLabel#positive {{ color: {POSITIVE}; font-weight: 700; }}
    QLabel#negative {{ color: {NEGATIVE}; font-weight: 700; }}
    QLabel#sectionTitle {{ font-size: 12pt; font-weight: 600; }}
    QLabel#emptyState {{
        color: {c["muted"]};
        padding: 18px;
    }}

    QFrame#card {{
        background: {c["card"]};
        border: 1px solid {c["border"]};
        border-radius: 12px;
    }}
    QFrame#filterCard {{ background: transparent; border: none; }}

    QPushButton#primary {{
        background: {c["accent"]};
        color: #ffffff;
        border: none;
        border-radius: 9px;
        padding: 8px 16px;
        font-weight: 700;
    }}
    QPushButton#primary:hover {{ background: {c["accent_hover"]}; }}
    QPushButton#primary:disabled {{ background: {c["border"]}; color: {c["muted"]}; }}
    QPushButton#secondary {{
        background: {c["card"]};
        color: {c["text"]};
        border: 1px solid {c["border"]};
        border-radius: 9px;
        padding: 7px 14px;
        font-weight: 600;
    }}
    QPushButton#secondary:hover {{ background: {c["card_alt"]}; }}
    QPushButton#secondary:pressed {{ background: {c["selection"]}; }}
    QPushButton#secondary:checked {{
        background: {c["selection"]};
        border: 1px solid {c["accent"]};
    }}
    QPushButton#secondary:disabled {{ color: {c["muted"]}; }}
    QPushButton#destructive {{
        background: #c01c28;
        color: #ffffff;
        border: none;
        border-radius: 9px;
        padding: 8px 16px;
        font-weight: 700;
    }}
    QPushButton#destructive:hover {{ background: #a01622; }}
    QPushButton#danger {{
        background: transparent;
        color: {c["danger"]};
        border: 1px solid {c["border"]};
        border-radius: 9px;
        padding: 7px 14px;
        font-weight: 700;
    }}
    QPushButton#danger:hover {{ background: {c["danger"]}; color: {c["bg"]}; }}
    QToolButton#sectionTool {{
        background: transparent;
        border: 1px solid transparent;
        border-radius: 6px;
        padding: 4px;
        min-width: 22px;
        min-height: 22px;
    }}
    QToolButton#sectionTool:hover {{
        background: {c["selection"]};
        border: 1px solid {c["border"]};
    }}
    QToolButton#sectionTool:disabled {{ background: transparent; border: none; }}
    QFrame#sharesPopup {{
        background: {c["card"]};
        border: 1px solid {c["border"]};
        border-radius: 10px;
    }}

    QLineEdit, QComboBox, QDateEdit, QSpinBox, QTextEdit {{
        background: {c["input"]};
        border: 1px solid {c["border"]};
        border-radius: 9px;
        padding: 8px 11px;
        selection-background-color: {c["accent"]};
        selection-color: #ffffff;
    }}
    QLineEdit:focus, QComboBox:focus, QDateEdit:focus,
    QSpinBox:focus, QTextEdit:focus {{
        border: 1px solid {c["accent"]};
    }}
    QComboBox, QDateEdit {{ padding-right: 28px; }}
    QComboBox::drop-down, QDateEdit::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: center right;
        border: none;
        width: 24px;
    }}
    QComboBox::down-arrow, QDateEdit::down-arrow {{
        image: url("{_CHEVRON}");
        width: 12px;
        height: 8px;
    }}
    QComboBox QAbstractItemView {{
        background: {c["card"]};
        border: 1px solid {c["border"]};
        selection-background-color: {c["accent"]};
        selection-color: #ffffff;
        outline: none;
    }}

    QTableWidget {{
        background: transparent;
        border: none;
        selection-background-color: {c["selection"]};
        selection-color: {c["text"]};
    }}
    QTableWidget::item {{
        padding: 5px 8px;
        border: none;
        border-bottom: 1px solid {c["border"]};
    }}
    QTableWidget::item:selected {{ background: {c["selection"]}; color: {c["text"]}; }}
    QHeaderView {{ background: transparent; }}
    QHeaderView::section {{
        background: transparent;
        color: {c["muted"]};
        border: none;
        border-bottom: 1px solid {c["border"]};
        padding: 7px 8px;
        font-weight: 500;
        font-size: 10pt;
    }}
    QTableCornerButton::section {{ background: {c["header"]}; border: none; }}
    QTableWidget QTableCornerButton::section {{ background: {c["header"]}; }}

    QRadioButton, QCheckBox {{ spacing: 7px; }}
    QRadioButton::indicator:unchecked {{
        width: 16px;
        height: 16px;
        border: 1px solid {c["muted"]};
        border-radius: 9px;
        background: {c["input"]};
    }}
    QRadioButton::indicator:checked {{
        width: 8px;
        height: 8px;
        border: 5px solid {c["accent"]};
        border-radius: 9px;
        background: #ffffff;
    }}
    QCheckBox::indicator, QTableView::indicator, QTableWidget::indicator {{
        width: 18px;
        height: 18px;
        border: 1px solid {c["border"]};
        border-radius: 5px;
        background: {c["input"]};
    }}
    QCheckBox::indicator:hover, QTableView::indicator:hover,
    QTableWidget::indicator:hover {{
        border-color: {c["accent"]};
    }}
    QCheckBox::indicator:checked, QTableView::indicator:checked,
    QTableWidget::indicator:checked {{
        background: {c["accent"]};
        border-color: {c["accent"]};
        image: url("{_CHECKMARK}");
    }}
    QCheckBox::indicator:disabled, QTableView::indicator:disabled,
    QTableWidget::indicator:disabled {{
        background: {c["header"]};
    }}
    QGroupBox {{
        border: 1px solid {c["border"]};
        border-radius: 9px;
        margin-top: 14px;
        padding: 12px 10px 10px 10px;
        font-weight: 700;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 10px;
        padding: 0 5px;
        color: {c["muted"]};
    }}
    QToolTip {{
        background: {c["card"]};
        color: {c["text"]};
        border: 1px solid {c["border"]};
        padding: 4px;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 11px;
        margin: 2px;
    }}
    QScrollBar::handle:vertical {{
        background: {c["border"]};
        border-radius: 4px;
        min-height: 24px;
    }}
    QScrollBar::handle:vertical:hover {{ background: {c["muted"]}; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 11px;
        margin: 2px;
    }}
    QScrollBar::handle:horizontal {{
        background: {c["border"]};
        border-radius: 4px;
        min-width: 24px;
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
    """
