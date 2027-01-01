"""PocketLog's own window frame: title bar, rounded background, resize edges."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QToolButton,
    QWidget,
)

from .. import APP_NAME
from .theme import palette
from .widgets import themed_icon

TITLE_BAR_HEIGHT = 46
CORNER_RADIUS = 12
EDGE = 6


class WindowFrame(QWidget):
    """Central widget that paints the window: canvas and sidebar tint."""

    def __init__(self, sidebar_width: int, parent: QWidget | None = None):
        super().__init__(parent)
        self.sidebar_width = sidebar_width
        self.radius = CORNER_RADIUS
        self.theme = "light"

    def paintEvent(self, _event) -> None:
        colors = palette(self.theme)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        shape = QPainterPath()
        rect = QRectF(self.rect())
        if self.radius:
            rect.adjust(0.5, 0.5, -0.5, -0.5)
        shape.addRoundedRect(rect, self.radius, self.radius)
        painter.fillPath(shape, QColor(colors["bg"]))

        side = QPainterPath()
        side.addRect(0, 0, self.sidebar_width, self.height())
        painter.fillPath(shape.intersected(side), QColor(colors["sidebar"]))

        # No divider lines: the sidebar's shade alone sets it apart.
        if self.radius:
            painter.setPen(QPen(QColor(colors["border"]), 1))
            painter.drawPath(shape)


class TitleBar(QFrame):
    """Replaces the system title bar: drag to move, double-click to maximize."""

    def __init__(self, window: QMainWindow):
        super().__init__()
        self._window = window
        self._press = None
        self.setObjectName("titleBar")
        self.setFixedHeight(TITLE_BAR_HEIGHT)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 0, 12, 0)
        layout.setSpacing(10)
        name = QLabel(APP_NAME)
        name.setObjectName("appName")
        layout.addWidget(name)
        layout.addStretch(1)
        self.minimize_button = self._button("Minimize", window.showMinimized)
        self.maximize_button = self._button("Maximize", self.toggle_maximized)
        self.close_button = self._button("Close", window.close)
        for button in (self.minimize_button, self.maximize_button, self.close_button):
            layout.addWidget(button)

    def _button(self, label: str, action) -> QToolButton:
        button = QToolButton()
        button.setObjectName("windowButton")
        button.setIconSize(QSize(18, 18))
        button.setFixedSize(26, 26)
        button.setToolTip(label)
        button.setAccessibleName(label)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.clicked.connect(lambda _checked=False: action())
        return button

    def toggle_maximized(self) -> None:
        if self._window.isMaximized():
            self._window.showNormal()
        else:
            self._window.showMaximized()

    def update_icons(self, theme: str) -> None:
        color = palette(theme)["text"]
        maximized = self._window.isMaximized()
        self.minimize_button.setIcon(themed_icon("window-minimize", color))
        self.maximize_button.setIcon(
            themed_icon("window-restore" if maximized else "window-maximize", color)
        )
        label = "Restore" if maximized else "Maximize"
        self.maximize_button.setToolTip(label)
        self.maximize_button.setAccessibleName(label)
        self.close_button.setIcon(themed_icon("window-close", color))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._press = event.position()

    def mouseMoveEvent(self, event) -> None:
        # Start moving only after a real drag, so double-click still works.
        if self._press is None:
            return
        distance = (event.position() - self._press).manhattanLength()
        if distance >= QApplication.startDragDistance():
            self._press = None
            self._window.windowHandle().startSystemMove()

    def mouseReleaseEvent(self, _event) -> None:
        self._press = None

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._press = None
            self.toggle_maximized()


class _Grip(QWidget):
    def __init__(self, window: QMainWindow, edges: Qt.Edge, cursor: Qt.CursorShape):
        super().__init__(window)
        self.edges = edges
        self.setCursor(cursor)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.window().windowHandle().startSystemResize(self.edges)


class ResizeEdges:
    """Invisible strips along the window border that resize it when dragged."""

    def __init__(self, window: QMainWindow):
        left, right = Qt.Edge.LeftEdge, Qt.Edge.RightEdge
        top, bottom = Qt.Edge.TopEdge, Qt.Edge.BottomEdge
        shape = Qt.CursorShape
        self.grips = [
            _Grip(window, edges, cursor)
            for edges, cursor in (
                (left, shape.SizeHorCursor),
                (right, shape.SizeHorCursor),
                (top, shape.SizeVerCursor),
                (bottom, shape.SizeVerCursor),
                # Corners last, so they sit above the sides.
                (left | top, shape.SizeFDiagCursor),
                (right | bottom, shape.SizeFDiagCursor),
                (right | top, shape.SizeBDiagCursor),
                (left | bottom, shape.SizeBDiagCursor),
            )
        ]

    def place(self, width: int, height: int) -> None:
        for grip in self.grips:
            corner = 2 * EDGE
            x, y, w, h = 0, 0, width, height
            horizontal = grip.edges & (Qt.Edge.LeftEdge | Qt.Edge.RightEdge)
            vertical = grip.edges & (Qt.Edge.TopEdge | Qt.Edge.BottomEdge)
            if horizontal:
                w = corner if vertical else EDGE
                x = width - w if grip.edges & Qt.Edge.RightEdge else 0
            if vertical:
                h = corner if horizontal else EDGE
                y = height - h if grip.edges & Qt.Edge.BottomEdge else 0
            grip.setGeometry(x, y, w, h)

    def set_visible(self, visible: bool) -> None:
        for grip in self.grips:
            grip.setVisible(visible)

    def raise_(self) -> None:
        for grip in self.grips:
            grip.raise_()


class FramelessMainWindow(QMainWindow):
    """Main window without the system title bar. Call ``build_frame`` once."""

    def __init__(self):
        super().__init__()
        self.theme = "light"
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        # Lets the area outside the rounded corners show the desktop.
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def build_frame(self, sidebar_width: int) -> WindowFrame:
        self.frame = WindowFrame(sidebar_width)
        self.title_bar = TitleBar(self)
        self.edges = ResizeEdges(self)
        self.setCentralWidget(self.frame)
        self.edges.raise_()
        return self.frame

    def corner_radius(self) -> int:
        return 0 if self.isMaximized() or self.isFullScreen() else CORNER_RADIUS

    def update_frame(self) -> None:
        self.frame.radius = self.corner_radius()
        self.frame.theme = self.theme
        self.frame.update()
        self.edges.set_visible(self.corner_radius() > 0)
        self.title_bar.update_icons(self.theme)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "edges"):
            self.edges.place(self.width(), self.height())

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and hasattr(self, "edges"):
            self.update_frame()
