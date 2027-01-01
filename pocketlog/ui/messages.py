"""Small in-window popups: messages, yes/no questions and a one-line prompt."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from .popup import PopupDialog
from .widgets import field

WIDTH = 460
PADDING = 24


class MessagePopup(PopupDialog):
    """A compact popup, centred in the window, sized to its text."""

    def __init__(
        self,
        parent: QWidget,
        title: str,
        text: str = "",
        *,
        action: str = "OK",
        cancel: bool = False,
        danger: bool = False,
        editor: QWidget | None = None,
        caption: str = "",
    ):
        super().__init__(title, parent)
        content = QVBoxLayout()
        content.setContentsMargins(PADDING, 18, PADDING, 20)
        content.setSpacing(12)
        if text:
            label = QLabel(text)
            # Names and descriptions are user text: never read them as markup.
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            content.addWidget(label)
        if editor is not None:
            content.addLayout(field(caption, editor))
        self.panel_layout.addLayout(content)

        footer = QFrame()
        footer.setObjectName("popupFooter")
        buttons = QHBoxLayout(footer)
        buttons.setContentsMargins(PADDING, 12, PADDING, 12)
        buttons.addStretch(1)
        self.action_button = QPushButton(action)
        self.action_button.setObjectName("destructive" if danger else "primary")
        self.action_button.clicked.connect(self.accept)
        buttons.addWidget(self.action_button)
        first = editor or self.action_button
        if cancel:
            self.cancel_button = QPushButton("Cancel")
            self.cancel_button.setObjectName("secondary")
            self.cancel_button.clicked.connect(self.reject)
            buttons.addWidget(self.cancel_button)
            if editor is None:
                # Enter must not confirm a question by accident.
                first = self.cancel_button
        self.panel_layout.addWidget(footer)
        (self.action_button if editor is not None else first).setDefault(True)
        first.setFocus()

    def _panel_rect(self) -> tuple[int, int, int, int]:
        width = min(WIDTH, self.width() - 32)
        layout = self.panel_layout
        # Only wrapped text makes the height depend on the width.
        wanted = (
            layout.totalHeightForWidth(width)
            if layout.hasHeightForWidth()
            else layout.totalSizeHint().height()
        )
        height = min(wanted, self.height() - 16)
        # Centre in the whole window, not just the part below the title bar.
        above = self.y() if self._host is not None else 0
        top = max(8, (self.height() + above - height) // 2 - above)
        return (self.width() - width) // 2, top, width, height


def _run(popup: MessagePopup) -> bool:
    accepted = popup.exec() == QDialog.DialogCode.Accepted
    popup.deleteLater()
    return accepted


def show_message(parent: QWidget, title: str, text: str) -> None:
    _run(MessagePopup(parent, title, text))


def confirm(parent: QWidget, title: str, text: str, action: str, *, danger: bool = False) -> bool:
    return _run(MessagePopup(parent, title, text, action=action, cancel=True, danger=danger))


def ask_text(parent: QWidget, title: str, caption: str, value: str = "") -> str | None:
    """Ask for one line of text; None when cancelled."""
    editor = QLineEdit(value)
    editor.selectAll()
    popup = MessagePopup(parent, title, action="Save", cancel=True, editor=editor, caption=caption)
    accepted = _run(popup)
    return editor.text() if accepted else None
