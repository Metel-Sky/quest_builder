"""Muted in-editor video via ffmpeg raw frames (no Qt Multimedia, no HTML5 <video>).

Qt WebEngine cannot decode H.264; QMediaPlayer overlays glitch/crash on Windows.
ffmpeg already ships with the app — decode RGB frames here, paint on a normal widget.
Audio is intentionally omitted.
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QImage, QKeyEvent, QMouseEvent, QPainter, QPaintEvent
from PySide6.QtWidgets import QSizePolicy, QWidget

from quest_builder.ui.silent_player import SilentPlayer

GRIP = 22


class InlineVideoOverlay(QWidget):
    closed = Signal(str)
    resized = Signal(str, int)
    resize_finished = Signal(str, int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("background: #0c0c0e;")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._block_id = ""
        self._path = ""
        self._drag_resize = False
        self._press_pos = QPoint()
        self._press_size = (0, 0)
        self._aspect = 9 / 16
        self._frame = QImage()
        self._press_was_corner = False

        self.player = SilentPlayer()
        self.player.frame.connect(self._on_raw_frame)
        self.player.ended.connect(self._on_ended)
        self.player.failed.connect(self._on_failed)

    def _on_raw_frame(self, data: bytes, width: int, height: int) -> None:
        if not self.isVisible() or not self._block_id:
            return
        image = QImage(data, width, height, width * 3, QImage.Format.Format_RGB888)
        if image.isNull():
            return
        # Own the pixels — SilentPlayer reuses the read buffer next iteration.
        self._frame = image.copy()
        if width > 0 and height > 0:
            self._aspect = height / width
        self.update()

    def _content_aspect(self) -> float:
        if not self._frame.isNull() and self._frame.width() > 0:
            return self._frame.height() / self._frame.width()
        return self._aspect if self._aspect > 0.05 else 9 / 16

    def _corner_hit(self, pos: QPoint) -> bool:
        return pos.x() >= self.width() - GRIP and pos.y() >= self.height() - GRIP

    def _play_width(self) -> int:
        return max(160, min(1100, int(self.width()) or 420))

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), Qt.GlobalColor.black)
        if self._frame.isNull():
            return
        target = QRect(0, 0, self.width(), self.height())
        scaled = self._frame.scaled(
            target.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.FastTransformation,
        )
        x = (target.width() - scaled.width()) // 2
        y = (target.height() - scaled.height()) // 2
        painter.drawImage(x, y, scaled)

    def play(self, path: str, block_id: str = "") -> None:
        self.stop(emit_closed=False)
        self._block_id = block_id or ""
        self._path = path
        self._frame = QImage()
        body_h = max(1, self.height())
        body_w = max(1, self.width())
        self._aspect = body_h / body_w
        self.show()
        self.raise_()
        self.setFocus(Qt.FocusReason.OtherFocusReason)
        self.player.play(path, self._play_width())

    def toggle_pause(self) -> None:
        if self._drag_resize or not self._path:
            return
        if self.player.playing:
            self.player.stop()
            return
        self.player.play(self._path, self._play_width())

    def stop(self, *, emit_closed: bool = True) -> None:
        block_id = self._block_id
        self._block_id = ""
        if self._drag_resize:
            self._drag_resize = False
            if self.mouseGrabber() is self:
                self.releaseMouse()
        try:
            self.player.stop()
        except Exception:
            pass
        self._frame = QImage()
        self.hide()
        self.update()
        if emit_closed and block_id:
            self.closed.emit(block_id)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.stop()
            event.accept()
            return
        if event.key() == Qt.Key.Key_Space:
            self.toggle_pause()
            event.accept()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return
        pos = event.position().toPoint()
        self._press_was_corner = self._corner_hit(pos)
        if self._press_was_corner:
            self._drag_resize = True
            self._press_pos = event.globalPosition().toPoint()
            self._press_size = (self.width(), max(1, self.height()))
            self.grabMouse()
            event.accept()
            return
        event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._drag_resize and (
            event.buttons() & Qt.MouseButton.LeftButton or self.mouseGrabber() is self
        ):
            delta = event.globalPosition().toPoint() - self._press_pos
            new_w = max(160, min(1100, self._press_size[0] + delta.x()))
            new_h = max(90, int(round(new_w * self._content_aspect())))
            geo = self.geometry()
            self.setGeometry(geo.x(), geo.y(), new_w, new_h)
            event.accept()
            return
        if self._corner_hit(event.position().toPoint()):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            super().mouseReleaseEvent(event)
            return
        if self._drag_resize:
            self._drag_resize = False
            if self.mouseGrabber() is self:
                self.releaseMouse()
            if self._block_id:
                self.resized.emit(self._block_id, int(self.width()))
                self.resize_finished.emit(self._block_id, int(self.width()))
            # Restart decode at new width (keeps play/pause state).
            if self._path and (self.player.playing or self.player.position > 0.05):
                self.player.seek_to(self._path, self._play_width(), self.player.position)
            event.accept()
            return
        if not self._press_was_corner:
            self.toggle_pause()
        event.accept()

    def _on_ended(self) -> None:
        self.stop()

    def _on_failed(self, _message: str) -> None:
        self.stop()
