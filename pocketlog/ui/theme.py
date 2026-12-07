from __future__ import annotations

from pathlib import Path

_ASSET_DIR = Path(__file__).resolve().parent / "assets"
_CHEVRON = (_ASSET_DIR / "chevron-down.svg").as_posix()
_CHECKMARK = (_ASSET_DIR / "checkmark.svg").as_posix()

# Ubuntu "Yaru" / GNOME-inspired palette. The light theme follows the Ubuntu
# Settings application: a neutral grey canvas, white cards and sidebar, dark
# slate text, and the Ubuntu orange (#E95420) as the single accent colour.
LIGHT = {
    "bg": "#f5f5f5",
    "card": "#ffffff",
    "card_alt": "#fafafa",
    "text": "#2c2c2c",
    "muted": "#606060",
    "border": "#d9d9d9",
    "input": "#ffffff",
    "header": "#ebebeb",
    "selection": "#e6e6e6",
    "accent": "#e95420",
    "accent_hover": "#cf3f0f",
    "sidebar": "#ebebeb",
    "sidebar_text": "#3d3d3d",
    "sidebar_hover": "#ebebeb",
    "danger": "#c01c28",
    "danger_hover": "#a01622",
}

DARK = {
    "bg": "#181818",
    "card": "#242424",
    "card_alt": "#1f1f1f",
    "text": "#f5f5f5",
    "muted": "#a6a6a6",
    "border": "#3d3d3d",
    "input": "#2b2b2b",
    "header": "#2f2f2f",
    "selection": "#3a3a3a",
    "accent": "#e95420",
    "accent_hover": "#f26b3a",
    "sidebar": "#1f1f1f",
    "sidebar_text": "#f5f5f5",
    "sidebar_hover": "#2e2e2e",
    "danger": "#e01b24",
    "danger_hover": "#c01c28",
}

# Date header rows on the Expenses page: PocketLog's orange as a ledger tab.
# Text is a deeper (light) or softer (dark) orange than the accent so it reads
# easily as text; red and green stay reserved for money.
DAY_HEADER = {
    "light": {"band": "#fbe9e1", "text": "#c0410f"},
    "dark": {"band": "#3a2820", "text": "#ff8a5c"},
}

POSITIVE = "#2ec27e"
NEGATIVE = "#e01b24"


def stylesheet(theme: str = "light") -> str:
    c = DARK if theme == "dark" else LIGHT
    return f"""
    * {{
        font-family: "Ubuntu", "Segoe UI", "Cantarell", "Noto Sans", "DejaVu Sans", sans-serif;
        font-size: 11pt;
        color: {c["text"]};
    }}
    QMainWindow, QWidget#appRoot, QWidget#pageBody, QScrollArea,
    QDialog, QMessageBox {{
        background: {c["bg"]};
    }}
    QCalendarWidget QWidget {{ background: {c["card"]}; }}
    QCalendarWidget QAbstractItemView {{
        background: {c["card"]}; color: {c["text"]};
        selection-background-color: {c["accent"]}; selection-color: white;
        font-size: 12pt;
    }}
    QCalendarWidget QToolButton {{
        color: {c["text"]}; background: {c["header"]};
        padding: 8px; min-height: 24px;
    }}
    QLineEdit#amountInput {{ font-size: 18pt; font-weight: 700; }}
    QPushButton:focus {{ border: 2px solid {c["accent"]}; }}
    QScrollArea {{ border: none; }}
    QWidget#scrollBody {{ background: {c["bg"]}; }}

    QFrame#sidebar {{
        background: {c["sidebar"]};
        border: none;
        border-right: 1px solid {c["border"]};
    }}
    QLabel#appName {{
        color: {c["sidebar_text"]};
        font-size: 20pt;
        font-weight: 800;
    }}
    QLabel#appTagline {{
        color: {c["muted"]};
        font-size: 10pt;
    }}
    QLabel#sidebarSection {{
        color: {c["muted"]};
        font-size: 8pt;
        font-weight: 700;
        letter-spacing: 1px;
    }}
    QPushButton#navButton {{
        text-align: left;
        padding: 13px 16px;
        border: none;
        border-radius: 7px;
        background: transparent;
        color: {c["sidebar_text"]};
        font-weight: 600;
    }}
    QPushButton#navButton:hover {{ background: {c["sidebar_hover"]}; }}
    QPushButton#navButton:checked {{
        background: {c["accent"]};
        color: #ffffff;
    }}
    QPushButton#sidebarButton {{
        text-align: left;
        padding: 9px 14px;
        border: 1px solid {c["border"]};
        border-radius: 7px;
        background: transparent;
        color: {c["sidebar_text"]};
    }}
    QPushButton#sidebarButton:hover {{ background: {c["sidebar_hover"]}; }}

    QLabel#pageTitle {{
        font-size: 21pt;
        font-weight: 800;
    }}
    QLabel#subtitle, QLabel#muted {{ color: {c["muted"]}; }}
    QLabel#cardTitle {{
        color: {c["muted"]};
        font-size: 10pt;
        font-weight: 700;
        letter-spacing: 0.4px;
    }}
    QLabel#statValue {{
        font-size: 25pt;
        font-weight: 800;
    }}
    QLabel#statHint {{ color: {c["muted"]}; font-size: 10pt; }}
    QLabel#positive {{ color: {POSITIVE}; font-weight: 700; }}
    QLabel#negative {{ color: {NEGATIVE}; font-weight: 700; }}
    QLabel#sectionTitle {{ font-size: 12pt; font-weight: 700; }}
    QLabel#emptyState {{
        color: {c["muted"]};
        padding: 18px;
        font-style: italic;
    }}

    QFrame#card, QFrame#filterCard {{
        background: {c["card"]};
        border: 1px solid {c["border"]};
        border-radius: 10px;
    }}

    QPushButton#primary {{
        background: {c["accent"]};
        color: #ffffff;
        border: none;
        border-radius: 7px;
        padding: 8px 16px;
        font-weight: 700;
    }}
    QPushButton#primary:hover {{ background: {c["accent_hover"]}; }}
    QPushButton#primary:disabled {{ background: {c["border"]}; color: {c["muted"]}; }}
    QPushButton#secondary {{
        background: {c["card"]};
        color: {c["text"]};
        border: 1px solid {c["border"]};
        border-radius: 7px;
        padding: 7px 14px;
        font-weight: 600;
    }}
    QPushButton#secondary:hover {{ background: {c["card_alt"]}; }}
    QPushButton#secondary:disabled {{ color: {c["muted"]}; }}
    QPushButton#danger {{
        background: transparent;
        color: {c["danger"]};
        border: 1px solid {c["danger"]};
        border-radius: 7px;
        padding: 7px 14px;
        font-weight: 700;
    }}
    QPushButton#danger:hover {{ background: {c["danger"]}; color: #ffffff; }}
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
        border-radius: 7px;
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
        background: {c["card"]};
        alternate-background-color: {c["card_alt"]};
        border: 1px solid {c["border"]};
        border-radius: 8px;
        gridline-color: {c["border"]};
        selection-background-color: {c["selection"]};
        selection-color: {c["text"]};
    }}
    QTableWidget::item {{ padding: 5px 6px; }}
    QHeaderView::section {{
        background: {c["header"]};
        color: {c["muted"]};
        border: none;
        border-bottom: 1px solid {c["border"]};
        padding: 7px 6px;
        font-weight: 700;
        font-size: 10pt;
    }}
    QTableCornerButton::section {{ background: {c["header"]}; border: none; }}
    QTableWidget QTableCornerButton::section {{ background: {c["header"]}; }}

    QRadioButton, QCheckBox {{ spacing: 7px; }}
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
