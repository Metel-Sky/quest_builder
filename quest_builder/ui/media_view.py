"""Preview that is resized from the corner or an edge, and played by a click."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPixmap, QPolygon
from PySide6.QtWidgets import QSizePolicy, QWidget

_MIN_W = 100
_MAX_W = 1100
_EDGE = 8
_CORNER = 16


class MediaView(QWidget):
    resized = Signal(int)
    resizeFinished = Signal(int)
    clicked = Signal()
    seek = Signal(float)

    def __init__(self) -> None:
        super().__init__()
        self._pix = QPixmap()
        self._aspect = 16 / 9
        self._fraction = 0.0
        self._playing = False
        self._playable = False
        self._hover = ""
        self._drag = ""
        self._press: QPoint | None = None
        self._start_w = 0
        self._moved = False
        self._stretch = False
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setMinimumSize(_MIN_W, 56)
        self.hide()

    def show_well(self, width: int) -> None:
        """Empty drop target, with no caption."""
        self._stretch = False
        self._pix = QPixmap()
        self._playable = False
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setMaximumWidth(_MAX_W)
        width = max(_MIN_W, min(_MAX_W, int(width)))
        height = max(56, int(round(width * 9 / 16)))
        self.setFixedSize(width, height)
        self.show()
        self.update()

    def show_stretch(self) -> None:
        """Empty drop target that follows the width of its block."""
        self._stretch = True
        self._pix = QPixmap()
        self._playable = False
        self._aspect = 16 / 9
        self.setMinimumWidth(_MIN_W)
        self.setMaximumWidth(16777215)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumHeight(56)
        self.show()
        self._fit_stretch()
        self.update()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self._stretch:
            self._fit_stretch()

    def _fit_stretch(self) -> None:
        width = max(_MIN_W, self.width())
        height = max(56, int(round(width * 9 / 16)))
        if self.height() != height:
            self.setFixedHeight(height)

    def set_still(self, pixmap: QPixmap, width: int) -> None:
        self._stretch = False
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setMaximumWidth(_MAX_W)
        self._pix = pixmap
        if pixmap.width() > 0 and pixmap.height() > 0:
            self._aspect = pixmap.width() / pixmap.height()
        self._apply_width(width)
        self.show()

    def set_frame(self, pixmap: QPixmap) -> None:
        if pixmap.isNull():
            return
        self._pix = pixmap
        self.show()
        self.update()

    def set_playback(self, playing: bool, fraction: float, enabled: bool) -> None:
        self._playing = playing
        self._playable = enabled
        if self._drag != "progress":
            self._fraction = max(0.0, min(1.0, fraction))
        self.update()

    def _apply_width(self, width: int) -> None:
        width = max(_MIN_W, min(_MAX_W, int(width)))
        height = max(56, int(round(width / self._aspect)))
        self.setFixedSize(width, height)
        self.update()

    def _zone(self, point) -> str:
        x = point.x()
        y = point.y()
        width = self.width()
        height = self.height()
        if x >= width - _CORNER and y >= height - _CORNER:
            return "corner"
        if x >= width - _EDGE:
            return "right"
        if y >= height - _EDGE:
            return "bottom"
        if self._playable and height - 36 <= y < height - _EDGE:
            return "progress"
        return "body"

    def _fraction_at(self, x: float) -> float:
        span = max(1.0, float(self.width() - 16))
        return max(0.0, min(1.0, (float(x) - 8.0) / span))

    def _cursor_for(self, zone: str):
        if zone in ("right",):
            return Qt.CursorShape.SizeHorCursor
        if zone == "bottom":
            return Qt.CursorShape.SizeVerCursor
        if zone == "corner":
            return Qt.CursorShape.SizeFDiagCursor
        if zone in ("body", "progress") and self._playable:
            return Qt.CursorShape.PointingHandCursor
        return Qt.CursorShape.ArrowCursor

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            return
        self._drag = self._zone(event.position())
        self._press = event.globalPosition().toPoint()
        self._start_w = self.width()
        self._moved = False
        if self._drag == "progress":
            self._fraction = self._fraction_at(event.position().x())
            self.update()
        event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._press is None or not (event.buttons() & Qt.MouseButton.LeftButton):
            zone = self._zone(event.position())
            self._hover = zone
            self.setCursor(self._cursor_for(zone))
            self.update()
            return
        delta = event.globalPosition().toPoint() - self._press
        if delta.manhattanLength() > 3:
            self._moved = True
        if self._drag == "progress":
            self._fraction = self._fraction_at(event.position().x())
            self.update()
            return
        if self._drag not in ("right", "bottom", "corner"):
            return
        if self._drag == "bottom" or (self._drag == "corner" and abs(delta.y()) > abs(delta.x())):
            height = max(56, self._start_w / self._aspect + delta.y())
            width = int(round(height * self._aspect))
        else:
            width = self._start_w + delta.x()
        self._apply_width(width)
        self.resized.emit(self.width())
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        drag = self._drag
        moved = self._moved
        self._drag = ""
        self._press = None
        if drag in ("right", "bottom", "corner"):
            self.resizeFinished.emit(self.width())
        elif drag == "progress":
            self._fraction = self._fraction_at(event.position().x())
            self.update()
            self.seek.emit(self._fraction)
        elif drag == "body" and not moved and self._playable:
            self.clicked.emit()
        event.accept()

    def leaveEvent(self, _event) -> None:  # noqa: N802
        self._hover = ""
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if not self._pix.isNull():
            painter.drawPixmap(self.rect(), self._pix)
        else:
            painter.fillRect(self.rect(), QColor("#1a1b1e"))
        if self._hover in ("right", "bottom", "corner") or self._drag in ("right", "bottom", "corner"):
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(212, 178, 74, 210))
            painter.drawRect(self.width() - 3, 0, 3, self.height())
            painter.drawRect(0, self.height() - 3, self.width(), 3)
        if self._playable and not self._playing:
            self._draw_badge(painter)
        if self._playable:
            self._draw_progress(painter)
        painter.end()

    def _draw_badge(self, painter: QPainter) -> None:
        size = 46
        left = (self.width() - size) / 2
        top = (self.height() - size) / 2
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 120))
        painter.drawEllipse(int(left), int(top), size, size)
        painter.setBrush(QColor("#ffffff"))
        path_x = left + 18
        path_y = top + 13
        painter.drawPolygon(
            QPolygon(
                [
                    QPoint(int(path_x), int(path_y)),
                    QPoint(int(path_x), int(path_y + 20)),
                    QPoint(int(path_x + 16), int(path_y + 10)),
                ]
            )
        )

    def _draw_progress(self, painter: QPainter) -> None:
        bar = QRect(8, self.height() - 22, max(1, self.width() - 16), 10)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 80))
        painter.drawRoundedRect(bar, 2, 2)
        filled = int(bar.width() * self._fraction)
        if filled > 0:
            painter.setBrush(QColor("#d4b24a"))
            painter.drawRoundedRect(QRect(bar.x(), bar.y(), filled, bar.height()), 2, 2)
