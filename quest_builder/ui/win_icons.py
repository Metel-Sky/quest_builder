"""Windows Explorer–style line icons for nav chrome."""

from __future__ import annotations

from pathlib import Path
import sys

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPen, QPixmap


def _assets_dir() -> Path:
    here = Path(__file__).resolve()
    candidates = [
        here.parents[2] / "assets",  # repo: quest_builder/assets
        here.parents[5] / "assets" if len(here.parents) > 5 else None,  # portable
        Path(sys.executable).resolve().parent.parent / "assets",
    ]
    for path in candidates:
        if path is not None and path.is_dir():
            return path
    return here.parents[2] / "assets"


def _pen(color: QColor, width: float = 1.6) -> QPen:
    return QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)


def _pixmap(size: int, draw, color: QColor) -> QPixmap:
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    draw(painter, float(size), color)
    painter.end()
    return pix


def _icon(size: int, draw, color: str = "#c8c8d0") -> QIcon:
    normal = QColor(color)
    disabled = QColor("#5c5c66")
    icon = QIcon()
    icon.addPixmap(_pixmap(size, draw, normal), QIcon.Mode.Normal)
    icon.addPixmap(_pixmap(size, draw, disabled), QIcon.Mode.Disabled)
    return icon


def back_icon(size: int = 16, color: str = "#c8c8d0") -> QIcon:
    def draw(p: QPainter, s: float, c: QColor) -> None:
        p.setPen(_pen(c))
        y = s * 0.5
        p.drawLine(QPointF(s * 0.78, y), QPointF(s * 0.28, y))
        p.drawLine(QPointF(s * 0.28, y), QPointF(s * 0.48, s * 0.30))
        p.drawLine(QPointF(s * 0.28, y), QPointF(s * 0.48, s * 0.70))

    return _icon(size, draw, color)


def forward_icon(size: int = 16, color: str = "#c8c8d0") -> QIcon:
    def draw(p: QPainter, s: float, c: QColor) -> None:
        p.setPen(_pen(c))
        y = s * 0.5
        p.drawLine(QPointF(s * 0.22, y), QPointF(s * 0.72, y))
        p.drawLine(QPointF(s * 0.72, y), QPointF(s * 0.52, s * 0.30))
        p.drawLine(QPointF(s * 0.72, y), QPointF(s * 0.52, s * 0.70))

    return _icon(size, draw, color)


def up_icon(size: int = 16, color: str = "#c8c8d0") -> QIcon:
    def draw(p: QPainter, s: float, c: QColor) -> None:
        p.setPen(_pen(c))
        x = s * 0.5
        p.drawLine(QPointF(x, s * 0.78), QPointF(x, s * 0.28))
        p.drawLine(QPointF(x, s * 0.28), QPointF(s * 0.30, s * 0.48))
        p.drawLine(QPointF(x, s * 0.28), QPointF(s * 0.70, s * 0.48))

    return _icon(size, draw, color)


def _tint_refresh(src: QImage, color: QColor) -> QImage:
    """Black-on-transparent asset → recolored glyph, background stays clear."""
    img = src.convertToFormat(QImage.Format.Format_ARGB32)
    out = QImage(img.size(), QImage.Format.Format_ARGB32)
    out.fill(Qt.GlobalColor.transparent)
    for y in range(img.height()):
        for x in range(img.width()):
            pixel = img.pixelColor(x, y)
            alpha = pixel.alpha()
            if alpha < 8:
                continue
            # Keep source coverage; only replace RGB (no filled gray plate).
            tinted = QColor(color)
            tinted.setAlpha(alpha)
            out.setPixelColor(x, y, tinted)
    return out


def refresh_icon(size: int = 16, color: str = "#c8c8d0") -> QIcon:
    """Bundled Windows refresh glyph: gray strokes, transparent background."""
    path = _assets_dir() / "refresh.png"
    src = QImage(str(path))
    if src.isNull():
        # Fallback line icon if the asset is missing.
        def draw(p: QPainter, s: float, c: QColor) -> None:
            p.setPen(_pen(c, 1.7))
            rect = QRectF(s * 0.18, s * 0.18, s * 0.64, s * 0.64)
            p.drawArc(rect, int(50 * 16), int(270 * 16))
            tip = QPointF(s * 0.70, s * 0.26)
            p.drawLine(tip, QPointF(s * 0.70, s * 0.46))
            p.drawLine(tip, QPointF(s * 0.50, s * 0.26))

        return _icon(size, draw, color)

    icon = QIcon()
    for mode, col in (
        (QIcon.Mode.Normal, QColor(color)),
        (QIcon.Mode.Disabled, QColor("#5c5c66")),
    ):
        tinted = _tint_refresh(src, col)
        pix = QPixmap.fromImage(
            tinted.scaled(
                size,
                size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        # Center on a square canvas so QToolButton crops evenly.
        square = QPixmap(size, size)
        square.fill(Qt.GlobalColor.transparent)
        painter = QPainter(square)
        painter.drawPixmap((size - pix.width()) // 2, (size - pix.height()) // 2, pix)
        painter.end()
        icon.addPixmap(square, mode)
    return icon
