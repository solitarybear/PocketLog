from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QEvent, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

# Space around the panel, as a fraction of the window's width and height.
SIDE_MARGIN = 0.017
TOP_MARGIN = 0.073
SCRIM_ALPHA = 140
SLIDE_PX = 24


def _paint_scrim(widget: QWidget, host: QWidget | None, progress: float) -> None:
    """Dim the part of the window under ``widget``, following its round corners."""
    area = QRectF(widget.rect())
    radius = 0
    if host is not None:
        area = QRectF(host.rect()).translated(-widget.x(), -widget.y())
        radius = host.corner_radius() if hasattr(host, "corner_radius") else 0
    shape = QPainterPath()
    shape.addRoundedRect(area, radius, radius)
    painter = QPainter(widget)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.fillPath(shape, QColor(0, 0, 0, round(SCRIM_ALPHA * progress)))


class _TitleBarShade(QWidget):
    """Dims the title bar but lets clicks through, so the window still moves."""

    def __init__(self, popup: PopupDialog, host: QWidget):
        super().__init__(host)
        self._popup = popup
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()

    def paintEvent(self, _event) -> None:
        _paint_scrim(self, self.parentWidget(), self._popup._progress)


class PopupDialog(QDialog):
    """A large rounded panel that opens inside the main window and dims it.

    It is a child widget of the window rather than a window of its own, so it
    follows the window's size and looks the same under X11, Wayland and Windows.
    Subclasses add their content to ``panel_layout`` below the title bar.
    """

    def __init__(self, title: str, parent: QWidget | None = None):
        host = parent.window() if parent is not None else None
        super().__init__(host)
        self._host = host
        if host is not None:
            self.setWindowFlags(Qt.WindowType.Widget)
        self.setObjectName("popupOverlay")
        self.setWindowTitle(title)
        self._progress = 1.0
        # Where the cursor was, to put it back when the popup closes.
        self._return_focus = QApplication.focusWidget()
        self._shade = _TitleBarShade(self, host) if host is not None else None
        if self._shade is not None:
            self.destroyed.connect(self._shade.deleteLater)

        self.panel = QFrame(self)
        self.panel.setObjectName("popupPanel")
        self.panel_layout = QVBoxLayout(self.panel)
        self.panel_layout.setContentsMargins(1, 1, 1, 1)
        self.panel_layout.setSpacing(0)

        header = QFrame()
        header.setObjectName("popupHeader")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(24, 10, 14, 10)
        heading = QLabel(title)
        heading.setObjectName("popupTitle")
        close_button = QToolButton()
        close_button.setObjectName("popupClose")
        close_button.setText("✕")
        close_button.setToolTip("Close (Esc)")
        close_button.setAccessibleName("Close")
        close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        close_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        close_button.clicked.connect(self.reject)
        header_layout.addWidget(heading)
        header_layout.addStretch(1)
        header_layout.addWidget(close_button)
        self.panel_layout.addWidget(header)

        self._animation = QVariantAnimation(self)
        self._animation.setDuration(180)
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.valueChanged.connect(self._set_progress)

    def _set_progress(self, value: float) -> None:
        self._progress = value
        self._place_panel()
        self.update()
        if self._shade is not None:
            self._shade.update()

    def _cover_host(self) -> None:
        """Fill the window below its title bar, which stays usable."""
        bar = getattr(self._host, "title_bar", None)
        top = bar.height() if bar is not None else 0
        self._shade.setGeometry(0, 0, self._host.width(), top)
        self.setGeometry(0, top, self._host.width(), self._host.height() - top)

    def _place_panel(self) -> None:
        x, y, width, height = self._panel_rect()
        slide = round((1 - self._progress) * SLIDE_PX)
        self.panel.setGeometry(x, y + slide, width, height)

    def _panel_rect(self) -> tuple[int, int, int, int]:
        full_height = self.y() + self.height() if self._host is not None else self.height()
        above = self.y() if self._host is not None else 0
        side = round(self.width() * SIDE_MARGIN)
        bottom = round(full_height * TOP_MARGIN)
        top = max(8, bottom - above)
        return side, top, self.width() - 2 * side, self.height() - top - bottom

    def showEvent(self, event) -> None:
        if self._host is not None and not event.spontaneous():
            self._cover_host()
            self._host.installEventFilter(self)
            self._shade.show()
            self._shade.raise_()
            self.raise_()
            if hasattr(self._host, "edges"):
                self._host.edges.raise_()
            self._set_progress(0.0)
            self._animation.start()
        super().showEvent(event)

    def done(self, result: int) -> None:
        if self._host is not None:
            self._host.removeEventFilter(self)
            self._shade.hide()
        super().done(result)
        target = self._return_focus
        # It may be gone by now, e.g. a button of an earlier popup.
        if target is not None and isValid(target):
            target.setFocus()
        self._return_focus = None

    def eventFilter(self, watched, event) -> bool:
        if watched is self._host:
            if event.type() == QEvent.Type.Resize:
                self._cover_host()
            elif event.type() == QEvent.Type.Close:
                # Like any modal dialog: finish or cancel it before quitting,
                # so a half-typed form is not lost.
                event.ignore()
                return True
        return super().eventFilter(watched, event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._place_panel()

    def paintEvent(self, _event) -> None:
        _paint_scrim(self, self._host, self._progress)

    def focusNextPrevChild(self, forward: bool) -> bool:
        """Keep Tab inside the popup; the page behind it must stay out of reach."""
        start = self.focusWidget() or self
        widget = start
        while True:
            widget = widget.nextInFocusChain() if forward else widget.previousInFocusChain()
            if widget is None or widget is start:
                return False
            if (
                self.isAncestorOf(widget)
                and widget.isVisibleTo(self)
                and widget.isEnabled()
                and widget.focusPolicy() & Qt.FocusPolicy.TabFocus
                and widget.focusProxy() is None
            ):
                reason = Qt.FocusReason.TabFocusReason if forward else Qt.FocusReason.BacktabFocusReason
                widget.setFocus(reason)
                return True
