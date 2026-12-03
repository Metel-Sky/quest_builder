"""In-editor MP4/WebM player. Uses Qt Multimedia (system/ffmpeg codecs), not WebEngine."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QUrl, Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QToolButton, QVBoxLayout, QWidget


_BTN = (
    "QToolButton {"
    "  background: rgba(20, 21, 26, 0.92);"
    "  color: #f2f2f4;"
    "  border: 1px solid #5a5b64;"
    "  border-radius: 6px;"
    "  font: 700 13px/1 'Segoe UI';"
    "  min-width: 64px;"
    "  min-height: 30px;"
    "  padding: 4px 10px;"
    "}"
    "QToolButton:hover { background: rgba(48, 50, 58, 0.96); }"
    "QToolButton:checked {"
    "  background: rgba(70, 72, 82, 0.96);"
    "  border-color: #c9a227;"
    "}"
)

GRIP = 16
BAR_H = 44


class InlineVideoOverlay(QWidget):
    closed = Signal(str)
    # block_id, new width in CSS/px for the media frame
    resized = Signal(str, int)
    resize_finished = Signal(str, int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("background: #111;")
        self.setMouseTracking(True)
        self._block_id = ""
        self._updating_ui = False
        self._drag_resize = False
        self._press_pos = QPoint()
        self._press_size = (0, 0)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.video = QVideoWidget(self)
        self.video.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        root.addWidget(self.video, 1)

        # Controls float over the video so they are never "cut off" by layout.
        self.bar = QWidget(self)
        self.bar.setObjectName("inlineVideoBar")
        self.bar.setStyleSheet(
            "#inlineVideoBar {"
            "  background: rgba(8, 8, 10, 0.88);"
            "  border-top: 1px solid #3a3b42;"
            "}"
        )
        bar_l = QHBoxLayout(self.bar)
        bar_l.setContentsMargins(8, 6, 8, 6)
        bar_l.setSpacing(8)

        self.btn_play = QToolButton(self.bar)
        self.btn_play.setText("Пауза")
        self.btn_play.setToolTip("Пауза / продовжити")
        self.btn_play.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_play.setStyleSheet(_BTN)
        self.btn_play.clicked.connect(self.toggle_pause)

        self.btn_stop = QToolButton(self.bar)
        self.btn_stop.setText("Стоп")
        self.btn_stop.setToolTip("Зупинити і закрити плеєр")
        self.btn_stop.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_stop.setStyleSheet(_BTN)
        self.btn_stop.clicked.connect(self.stop)

        self.btn_mute = QToolButton(self.bar)
        self.btn_mute.setText("Звук")
        self.btn_mute.setToolTip("Звук увімк./вимк.")
        self.btn_mute.setCheckable(True)
        self.btn_mute.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_mute.setStyleSheet(_BTN)
        self.btn_mute.toggled.connect(self._on_mute_toggled)

        self.btn_close = QToolButton(self.bar)
        self.btn_close.setText("Закрити")
        self.btn_close.setToolTip("Закрити")
        self.btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_close.setStyleSheet(_BTN)
        self.btn_close.clicked.connect(self.stop)

        bar_l.addWidget(self.btn_play)
        bar_l.addWidget(self.btn_stop)
        bar_l.addWidget(self.btn_mute)
        bar_l.addStretch(1)
        bar_l.addWidget(self.btn_close)

        self.grip = QWidget(self)
        self.grip.setObjectName("inlineVideoGrip")
        self.grip.setCursor(Qt.CursorShape.SizeFDiagCursor)
        self.grip.setToolTip("Розтягнути відео")
        self.grip.setStyleSheet(
            "#inlineVideoGrip {"
            "  background: #c9a227;"
            "  border: 1px solid #1a1b1f;"
            "  border-radius: 3px;"
            "}"
        )
        self.grip.setFixedSize(GRIP, GRIP)

        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video)
        self.player.mediaStatusChanged.connect(self._on_status)
        self.player.playbackStateChanged.connect(self._on_playback_state)
        self.player.errorOccurred.connect(self._on_error)
        self._sync_transport()
        self._layout_chrome()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._layout_chrome()

    def _layout_chrome(self) -> None:
        w = max(1, self.width())
        h = max(1, self.height())
        self.bar.setGeometry(0, max(0, h - BAR_H), w, min(BAR_H, h))
        self.bar.raise_()
        self.grip.move(max(0, w - GRIP - 2), max(0, h - GRIP - 2))
        self.grip.raise_()

    def _grip_rect(self) -> QRect:
        return QRect(self.grip.pos(), self.grip.size()).adjusted(-4, -4, 4, 4)

    def play(self, path: str, block_id: str = "") -> None:
        self.stop(emit_closed=False)
        self._block_id = block_id or ""
        self.audio.setMuted(False)
        self.btn_mute.blockSignals(True)
        self.btn_mute.setChecked(False)
        self.btn_mute.blockSignals(False)
        self.player.setSource(QUrl.fromLocalFile(path))
        self.show()
        self.raise_()
        self._layout_chrome()
        self.player.play()
        self._sync_transport()

    def toggle_pause(self) -> None:
        state = self.player.playbackState()
        if state == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()
        self._sync_transport()

    def stop(self, *, emit_closed: bool = True) -> None:
        block_id = self._block_id
        self._block_id = ""
        self._drag_resize = False
        try:
            self.player.stop()
        except Exception:
            pass
        self.hide()
        self._sync_transport()
        if emit_closed and block_id:
            self.closed.emit(block_id)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._grip_rect().contains(
            event.position().toPoint()
        ):
            self._drag_resize = True
            self._press_pos = event.globalPosition().toPoint()
            self._press_size = (self.width(), self.height())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._drag_resize and event.buttons() & Qt.MouseButton.LeftButton:
            delta = event.globalPosition().toPoint() - self._press_pos
            new_w = max(140, min(1100, self._press_size[0] + delta.x()))
            # Keep roughly the same aspect the frame had when play started.
            old_w = max(1, self._press_size[0])
            old_h = max(1, self._press_size[1])
            new_h = max(90, int(round(new_w * (old_h / old_w))))
            geo = self.geometry()
            self.setGeometry(geo.x(), geo.y(), new_w, new_h)
            if self._block_id:
                self.resized.emit(self._block_id, int(new_w))
            event.accept()
            return
        if self._grip_rect().contains(event.position().toPoint()):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        else:
            self.unsetCursor()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._drag_resize and event.button() == Qt.MouseButton.LeftButton:
            self._drag_resize = False
            if self._block_id:
                self.resize_finished.emit(self._block_id, int(self.width()))
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _on_mute_toggled(self, muted: bool) -> None:
        self.audio.setMuted(bool(muted))
        self._sync_transport()

    def _on_playback_state(self, *_args) -> None:
        self._sync_transport()

    def _sync_transport(self) -> None:
        if self._updating_ui:
            return
        self._updating_ui = True
        try:
            playing = (
                self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
            )
            self.btn_play.setText("Пауза" if playing else "Грати")
            self.btn_play.setToolTip("Пауза" if playing else "Продовжити")
            muted = bool(self.audio.isMuted())
            self.btn_mute.setText("Без звуку" if muted else "Звук")
            self.btn_mute.setToolTip("Увімкнути звук" if muted else "Вимкнути звук")
            if self.btn_mute.isChecked() != muted:
                self.btn_mute.blockSignals(True)
                self.btn_mute.setChecked(muted)
                self.btn_mute.blockSignals(False)
        finally:
            self._updating_ui = False

    def _on_status(self, status) -> None:
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            self.stop()

    def _on_error(self, *_args) -> None:
        self.stop()
