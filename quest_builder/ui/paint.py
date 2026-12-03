from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap


def with_play_badge(pixmap: QPixmap) -> QPixmap:
    if pixmap.isNull():
        base = QPixmap(160, 90)
        base.fill(QColor("#2a2b30"))
        pixmap = base
    out = pixmap.copy()
    painter = QPainter(out)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    width = out.width()
    height = out.height()
    radius = max(16, min(width, height) // 9)
    radius = min(radius, 46)
    center_x = width / 2
    center_y = height / 2
    painter.setBrush(QColor(0, 0, 0, 150))
    painter.setPen(QPen(QColor("white"), 2))
    painter.drawEllipse(QPointF(center_x, center_y), radius, radius)
    triangle = QPainterPath()
    triangle.moveTo(center_x - radius * 0.22, center_y - radius * 0.48)
    triangle.lineTo(center_x - radius * 0.22, center_y + radius * 0.48)
    triangle.lineTo(center_x + radius * 0.52, center_y)
    triangle.closeSubpath()
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("white"))
    painter.drawPath(triangle)
    painter.end()
    return out


def cover_tile(pixmap: QPixmap, width: int, height: int) -> QPixmap:
    if pixmap.isNull():
        empty = QPixmap(width, height)
        empty.fill(QColor("#2a2b30"))
        return empty
    scaled = pixmap.scaled(
        width,
        height,
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation,
    )
    x = max(0, (scaled.width() - width) // 2)
    y = max(0, (scaled.height() - height) // 2)
    return scaled.copy(x, y, width, height)


def placeholder_tile(kind: str, width: int = 120, height: int = 72) -> QPixmap:
    tile = QPixmap(width, height)
    tile.fill(QColor("#2a2b30"))
    if kind == "video":
        return with_play_badge(tile)
    return tile
