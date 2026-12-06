from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QLayout,
    QLineEdit,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from quest_builder.models import MIME_MOVE, MIME_NEW, kind_of, make_block
from quest_builder.ui.dnd import claim_file_drop, paths_from_mime, qstr

# One warm tone per nesting level: yellow, orange, red, then deeper reds.
_LEVEL_COLORS = (
    "#2F6BFF",
    "#1EB8FF",
    "#1AD4C4",
    "#2FCF4A",
    "#F0D000",
    "#FF8A1A",
    "#FF3B2E",
)
_RAIL_W = 5
_RAIL_GAP = 8


def _level_color(depth: int) -> QColor:
    return QColor(_LEVEL_COLORS[min(max(0, depth), len(_LEVEL_COLORS) - 1)])


class Canvas(QWidget):
    changed = Signal()

    def __init__(self, host, nested: bool = False) -> None:
        super().__init__()
        self.host = host
        self.nested = nested
        self.blocks: list = []
        self.list_row = None
        self._drop_index = None
        self._dragging = False
        self._drop_guide = False
        self._placeholder_hot = False
        self._band_origin: QPoint | None = None
        self._band: QRect | None = None
        self.setObjectName("nestedCanvas" if nested else "rootCanvas")
        # Only the root takes the OS drag. A parent that has already accepted it
        # never hands the cursor to a nested list, so nested drops never landed.
        self.setAcceptDrops(not nested)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.outer = QVBoxLayout(self)
        # Nested lists step in so each level's color rail sits in its own gutter,
        # beside the text, with a clear gap before the next level.
        left = 40 if nested else 8
        self.outer.setContentsMargins(left, 8 if nested else 0, 8, 8)
        self.outer.setSpacing(0)
        self.outer.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self.blocks_lay = QVBoxLayout()
        self.blocks_lay.setContentsMargins(0, 0, 0, 0)
        self.blocks_lay.setSpacing(8)
        self.blocks_lay.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.outer.addLayout(self.blocks_lay)
        if not nested:
            self.outer.addStretch(1)
            self.outer.addWidget(_DeadSpace())
        self.placeholder = QLabel(
            ""
            if nested
            else "Enter у назві починає текст. Або перетягніть блок зліва чи файл справа"
        )
        self.placeholder.setObjectName("hint")
        self.placeholder.setWordWrap(True)
        if nested:
            self.setMinimumHeight(48)
        self._rebuild()
        self.changed.connect(host.notify_changed)

    def insert(self, index: int, widget, *, rebuild: bool = True) -> None:
        widget.parent_canvas = self
        index = max(0, min(index, len(self.blocks)))
        self.blocks.insert(index, widget)
        if rebuild:
            self._rebuild()
            self.changed.emit()

    def remove(self, widget, delete: bool = True, *, rebuild: bool = True) -> None:
        if widget not in self.blocks:
            return
        self.blocks.remove(widget)
        forget = getattr(self.host, "forget_block", None)
        if forget:
            forget(widget)
        from quest_builder.ui.blocks import _silence

        if delete:
            _silence(widget)
        widget.setParent(None)
        if delete:
            widget.deleteLater()
        if rebuild:
            self._rebuild()
            self.changed.emit()

    def clear(self) -> None:
        from quest_builder.ui.blocks import _silence

        while self.blocks:
            widget = self.blocks.pop()
            _silence(widget)
            widget.setParent(None)
            widget.deleteLater()
        self._rebuild()

    def to_blocks(self):
        return [widget.to_block() for widget in self.blocks]

    def _rebuild(self) -> None:
        while self.blocks_lay.count():
            self.blocks_lay.takeAt(0)
        if not self.blocks:
            if self.nested:
                self.placeholder.hide()
                self.setMinimumHeight(48)
            else:
                self.placeholder.show()
                self.blocks_lay.addWidget(self.placeholder)
        else:
            self.placeholder.hide()
            for widget in self.blocks:
                self.blocks_lay.addWidget(widget)
        self._drop_index = None
        self._mark_placeholder(False)
        self.update()

    def _mark_placeholder(self, hot: bool) -> None:
        if self._placeholder_hot == hot:
            return
        self._placeholder_hot = hot
        self.placeholder.setProperty("drop", "true" if hot else "false")
        self.placeholder.style().unpolish(self.placeholder)
        self.placeholder.style().polish(self.placeholder)
        if hot:
            color = _level_color(self._nesting_depth()).name()
            self.placeholder.setStyleSheet(
                f"QLabel {{ border: 2px solid {color}; border-radius: 8px; color: #f0e2b0; }}"
            )
        else:
            self.placeholder.setStyleSheet("")

    def _index_for_y(self, y: float) -> int:
        for index, widget in enumerate(self.blocks):
            if y < widget.y() + widget.height() / 2:
                return index
        return len(self.blocks)

    def _moved_widgets(self, mime) -> list:
        if not mime.hasFormat(MIME_MOVE):
            return []
        widgets = []
        for block_id in qstr(mime.data(MIME_MOVE)).split():
            widget = self.host.find_block(block_id)
            if widget is not None and widget not in widgets:
                widgets.append(widget)
        return widgets

    def _inside(self, widget) -> bool:
        node = self
        while node is not None:
            if node is widget:
                return True
            node = node.parentWidget()
        return False

    def _acceptable(self, mime) -> bool:
        widgets = self._moved_widgets(mime)
        if widgets:
            return not any(self._inside(widget) for widget in widgets)
        if mime.hasFormat(MIME_NEW):
            return True
        return bool(paths_from_mime(mime))

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if self._target_at(event.position().toPoint(), event.mimeData())[0] is None:
            event.ignore()
            return
        self._track_drag(event.position().toPoint(), event.mimeData())
        event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        target, index = self._target_at(event.position().toPoint(), event.mimeData())
        if target is None:
            event.ignore()
            return
        self._track_drag(event.position().toPoint(), event.mimeData(), target=target, index=index)
        self._autoscroll(event.position().y())
        event.acceptProposedAction()

    def dragLeaveEvent(self, _event) -> None:  # noqa: N802
        self._clear_drag_target()

    def _clear_drop(self) -> None:
        if self._drop_index is None:
            return
        self._drop_index = None
        self._mark_placeholder(False)
        self.update()

    def dropEvent(self, event) -> None:  # noqa: N802
        target, index = self._target_at(event.position().toPoint(), event.mimeData())
        self._clear_drag_target()
        if target is None:
            event.ignore()
            return
        self._reveal(target)
        if target.take_drop(event.mimeData(), index):
            event.acceptProposedAction()
            return
        event.ignore()

    def _target_at(self, local_pos: QPoint, mime) -> tuple["Canvas | None", int]:
        """Deepest list under the cursor. The root receives the drag; this picks the level."""
        best: Canvas | None = None
        best_depth = -1
        for canvas in (self, *self.findChildren(Canvas)):
            if not canvas.isVisible() or not canvas._acceptable(mime):
                continue
            point = canvas.mapFrom(self, local_pos)
            if not canvas.rect().contains(point):
                continue
            depth = canvas._nesting_depth()
            if depth > best_depth:
                best = canvas
                best_depth = depth
        if best is None:
            return None, 0
        point = best.mapFrom(self, local_pos)
        node = best.childAt(point)
        while node is not None and node is not best:
            inner = getattr(node, "inner", None)
            if inner is None:
                inner = getattr(node, "blocks_canvas", None)
            if isinstance(inner, Canvas) and inner._acceptable(mime):
                inner_point = inner.mapFrom(best, point)
                if not inner.isVisible() or not inner.rect().contains(inner_point):
                    return inner, len(inner.blocks)
                break
            node = node.parentWidget()
        return best, best._index_for_y(point.y())

    def _track_drag(self, local_pos: QPoint, mime, target: "Canvas | None" = None, index: int | None = None) -> None:
        if target is None:
            target, index = self._target_at(local_pos, mime)
        if target is None or index is None:
            return
        previous = getattr(self.host, "_drag_canvas", None)
        if isinstance(previous, Canvas) and previous is not target:
            previous._dragging = False
            previous._drop_index = None
            previous._mark_placeholder(False)
            previous._set_drop_guide(False)
        self.host._drag_canvas = target
        target._dragging = True
        if target._drop_index != index:
            target._drop_index = index
            target._mark_placeholder(not target.blocks)
        target._set_drop_guide(True)

    def _clear_drag_target(self) -> None:
        target = getattr(self.host, "_drag_canvas", None)
        self.host._drag_canvas = None
        if not isinstance(target, Canvas):
            return
        target._dragging = False
        target._drop_index = None
        target._mark_placeholder(False)
        target._set_drop_guide(False)

    @staticmethod
    def _reveal(canvas: "Canvas") -> None:
        parent = canvas.parentWidget()
        opener = getattr(parent, "_set_open", None)
        is_open = getattr(parent, "is_open", None)
        if opener is not None and is_open is not None and not is_open():
            opener(True)
            return
        if canvas.isVisible():
            return
        canvas.setVisible(True)
        if parent is not None:
            parent.setVisible(True)

    def _checkpoint(self) -> None:
        checkpoint = getattr(self.host, "checkpoint", None)
        if checkpoint:
            checkpoint()

    def take_drop(self, mime, index: int) -> bool:
        index = max(0, min(index, len(self.blocks)))
        moved = self._moved_widgets(mime)
        if moved:
            if any(self._inside(widget) for widget in moved):
                return False
            self._checkpoint()
            placed = []
            touched = []
            for widget in moved:
                source = widget.parent_canvas
                if widget not in source.blocks:
                    continue
                old = source.blocks.index(widget)
                source.remove(widget, delete=False, rebuild=False)
                if source not in touched:
                    touched.append(source)
                if source is self and old < index:
                    index -= 1
                placed.append(widget)
            index = max(0, min(index, len(self.blocks)))
            for offset, widget in enumerate(placed):
                self.insert(index + offset, widget, rebuild=False)
            if self not in touched:
                touched.append(self)
            for canvas in touched:
                canvas._rebuild()
            self.changed.emit()
            self.host.select_many(placed)
            return True
        if mime.hasFormat(MIME_NEW):
            kind = qstr(mime.data(MIME_NEW))
            try:
                block = make_block(kind)
            except ValueError:
                return False
            self._checkpoint()
            from quest_builder.ui.blocks import create_block_widget

            widget = create_block_widget(block, self, self.host)
            self.insert(index, widget)
            self.host.select(widget)
            widget.focus_editor()
            return True
        paths = paths_from_mime(mime)
        if not paths:
            return False
        if not claim_file_drop(mime):
            return True
        self._checkpoint()
        from quest_builder.ui.blocks import create_block_widget

        last = None
        for path in paths:
            block = make_block(kind_of(path))
            block.path = path
            widget = create_block_widget(block, self, self.host)
            self.insert(index, widget)
            index += 1
            last = widget
        if last is not None:
            self.host.select(last)
            last.focus_editor()
        return True

    def _autoscroll(self, local_y: float) -> None:
        scroll = self._scroll()
        if scroll is None:
            return
        global_y = self.mapToGlobal(self.rect().topLeft()).y() + local_y
        viewport = scroll.viewport()
        top = viewport.mapToGlobal(viewport.rect().topLeft()).y()
        bottom = top + viewport.height()
        bar = scroll.verticalScrollBar()
        if global_y < top + 40:
            bar.setValue(bar.value() - 16)
        elif global_y > bottom - 40:
            bar.setValue(bar.value() + 16)

    def _scroll(self):
        node = self.parentWidget()
        while node is not None:
            if isinstance(node, QScrollArea):
                return node
            node = node.parentWidget()
        return None

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.childAt(event.position().toPoint()) is None:
            self._band_origin = event.position().toPoint()
            self._band = QRect(self._band_origin, self._band_origin)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._band_origin is None:
            super().mouseMoveEvent(event)
            return
        self._band = QRect(self._band_origin, event.position().toPoint()).normalized()
        self.update()
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._band_origin is None or event.button() != Qt.MouseButton.LeftButton:
            super().mouseReleaseEvent(event)
            return
        band = self._band
        self._band_origin = None
        self._band = None
        self.update()
        if band is None or band.width() < 4 and band.height() < 4:
            if not (event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
                self.host.select(None)
            event.accept()
            return
        hits = [block for block in self.blocks if band.intersects(block.geometry())]
        if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            current = [block for block in self.host.selection() if block.parent_canvas is self]
            for block in hits:
                if block not in current:
                    current.append(block)
            hits = current
        self.host.select_many(hits)
        event.accept()

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        if self._band is not None and (self._band.width() > 2 or self._band.height() > 2):
            painter = QPainter(self)
            painter.setPen(QColor("#9aa0a6"))
            painter.setBrush(QColor(154, 160, 166, 40))
            painter.drawRect(self._band)
            painter.end()
        self._paint_drop_mark()

    def _parent_canvas(self) -> "Canvas | None":
        parent = self.parentWidget()
        while parent is not None:
            if isinstance(parent, Canvas):
                return parent
            parent = parent.parentWidget()
        return None

    def _nesting_depth(self) -> int:
        depth = 0
        node = self._parent_canvas()
        while node is not None:
            depth += 1
            node = node._parent_canvas()
        return depth

    def _set_drop_guide(self, on: bool) -> None:
        node: Canvas | None = self
        while node is not None:
            if node._drop_guide != on:
                node._drop_guide = on
            node.update()
            node = node._parent_canvas()

    def _drop_target(self) -> "Canvas | None":
        if self._dragging and self._drop_index is not None:
            return self
        for child in self.findChildren(Canvas):
            if child._dragging and child._drop_index is not None:
                return child
        return None

    def _paint_drop_mark(self) -> None:
        """Insertion line in this level's color, plus an upward rail per level.

        Outer levels keep their own rail in their gutter, so the colors continue
        up the page and the gap between them is the level indent.
        """
        if not self._drop_guide:
            return
        target = self._drop_target()
        if target is None or target._drop_index is None:
            return
        line = target._line_y(target._drop_index)
        if target is self:
            end_y = line
            depth = self._nesting_depth()
        else:
            end_y = target.mapTo(self, QPoint(0, line)).y()
            depth = self._nesting_depth()
        end_y = int(max(0, min(self.height() - 1, end_y)))
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        if target is self:
            x0, width, gap = self._rail_metrics(depth + 1)
            for level in range(depth + 1):
                painter.setBrush(_level_color(level))
                x = x0 + level * (width + gap)
                painter.drawRoundedRect(x, 0, width, max(width, end_y), 2, 2)
            painter.setBrush(_level_color(depth))
            painter.drawRoundedRect(x0, end_y, max(16, self.width() - x0 - 12), 5, 2, 2)
        else:
            painter.setBrush(_level_color(depth))
            painter.drawRoundedRect(2, 0, 4, max(4, end_y), 2, 2)
        painter.end()

    def _rail_metrics(self, levels: int) -> tuple[int, int, int]:
        """Rails stay in the left gutter. Blocks start at the margin, so anything
        further right is painted over and disappears.
        """
        gutter = max(8, self.outer.contentsMargins().left())
        width = _RAIL_W
        gap = _RAIL_GAP
        while levels > 1 and levels * width + (levels - 1) * gap > gutter - 4 and gap > 4:
            gap -= 1
        while levels > 1 and levels * width + (levels - 1) * gap > gutter - 4 and width > 3:
            width -= 1
        return 3, width, gap

    def _line_y(self, index: int) -> int:
        if not self.blocks:
            return 14
        if index <= 0:
            return max(0, self.blocks[0].y() - 6)
        if index >= len(self.blocks):
            last = self.blocks[-1]
            return last.y() + last.height() + 3
        return max(0, self.blocks[index].y() - 6)


class _DeadSpace(QWidget):
    """Scrollable tail. Drops and clicks stop here."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedHeight(300)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAcceptDrops(False)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        event.accept()

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        event.accept()

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        event.accept()

    def dropEvent(self, event) -> None:  # noqa: N802
        event.accept()


class QuestTitle(QLineEdit):
    def __init__(self, page: "Page") -> None:
        super().__init__()
        self._page = page

    def keyPressEvent(self, event) -> None:  # noqa: N802
        mods = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and mods == Qt.KeyboardModifier.NoModifier:
            self._page.host.focus_body()
            event.accept()
            return
        super().keyPressEvent(event)


class Page(QWidget):
    def __init__(self, host) -> None:
        super().__init__()
        self.host = host
        self.setObjectName("page")
        self.title = QuestTitle(self)
        self.title.setObjectName("titleEdit")
        self.title.setPlaceholderText("Назва квесту")
        self.title.setAcceptDrops(False)
        self.canvas = Canvas(host, nested=False)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 24)
        layout.setSpacing(8)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        layout.addWidget(self.title)
        layout.addWidget(self.canvas)


def page_event_filter(page: Page, scroll: QScrollArea) -> QObject:
    class Filter(QObject):
        def eventFilter(self, watched, event):  # noqa: N802
            if watched is scroll.viewport() and event.type() == QEvent.Type.Resize:
                QTimer.singleShot(0, lambda: fit_page(page, scroll))
            return False

    return Filter(scroll)


_placing = False


def placing() -> bool:
    return _placing


def _note_growth(widget) -> None:
    """A row grew while the page was being placed. The current pass will run once more."""
    node = widget
    while node is not None:
        host = getattr(node, "host", None)
        if host is not None:
            host._fit_again = True
            return
        node = node.parentWidget()


def _content_bottom(canvas: Canvas) -> int:
    bottom = 0
    for block in canvas.blocks:
        if not block.isVisible():
            continue
        bottom = max(bottom, block.y() + block.height())
    return bottom


def _flush_layouts() -> None:
    """Apply posted size changes before measuring. Otherwise a just-opened list is
    still short, the next step is placed inside it, and the list grows afterwards."""
    QApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)


def _block_height(block) -> int:
    """Height of the block's own layout, including wrapped lines."""
    lay = block.layout()
    width = block.width()
    if width < 80:
        width = max(80, block.sizeHint().width())
    if lay is not None and lay.hasHeightForWidth():
        return max(lay.minimumSize().height(), lay.heightForWidth(width))
    if block.hasHeightForWidth():
        return max(block.minimumSizeHint().height(), block.heightForWidth(width))
    if lay is not None:
        return max(1, lay.sizeHint().height())
    return max(1, block.sizeHint().height())


def _visual_height(block) -> int:
    """Layout height, plus a picture or a nested list the hint has not caught up with."""
    height = _block_height(block)
    view = getattr(block, "view", None)
    if view is not None and not view.isHidden() and view.height() > 0 and height < view.height() + 24:
        extra = 36
        label = getattr(block, "path_label", None)
        if label is not None and not label.isHidden():
            extra = max(label.height(), label.sizeHint().height()) + 28
        height = max(height, view.height() + extra)
    edit = getattr(block, "edit", None)
    if edit is not None and not edit.isHidden() and edit.height() > 0:
        height = max(height, edit.height() + 16)
    inner = getattr(block, "inner", None)
    if isinstance(inner, Canvas) and inner.isVisible() and inner.blocks:
        content = _content_bottom(inner)
        if content > 0:
            top = inner.mapTo(block, QPoint(0, 0)).y()
            height = max(height, top + content + 8)
    return max(1, height)


def _fit_block(block) -> int:
    """Size the block to its content. A maximum would clip a picture that loads later."""
    block.setMaximumHeight(16777215)
    lay = block.layout()
    if lay is not None:
        lay.invalidate()
        lay.activate()
    height = _visual_height(block)
    if block.minimumHeight() != height:
        block.setMinimumHeight(height)
    if block.height() != height:
        block.resize(block.width(), height)
    return max(height, block.height())


def _restack(canvas: Canvas) -> None:
    """One column, one gap, the same idea as a flex column with a fixed gap."""
    for block in canvas.blocks:
        inner = getattr(block, "inner", None)
        if isinstance(inner, Canvas) and inner.isVisible():
            _restack(inner)
        for side in (getattr(block, "left", None), getattr(block, "right", None)):
            if isinstance(side, Canvas) and side.isVisible():
                _restack(side)
        _fit_block(block)
    for _ in range(4):
        _flush_layouts()
        _place(canvas)
        if not _stacked_wrong(canvas):
            break


def _place(canvas: Canvas) -> None:
    """Put every block on the flow, closing a hole as well as opening an overlap.

    A layout pass inside a short canvas squeezes the next block up onto a block
    that cannot shrink. The canvas is grown to the column first, then the
    blocks are placed from the locked heights.
    """
    spacing = 6  # was 8; −30%
    canvas.blocks_lay.setSpacing(spacing)
    y = canvas.outer.contentsMargins().top()
    for block in canvas.blocks:
        if block.isVisible():
            y += block.height() + spacing
    needed = y + canvas.outer.contentsMargins().bottom()
    if not canvas.nested:
        needed += 300
    if canvas.minimumHeight() != needed:
        canvas.setMinimumHeight(needed)
    y = canvas.outer.contentsMargins().top()
    for block in canvas.blocks:
        if not block.isVisible():
            continue
        if block.y() != y:
            block.move(block.x(), y)
        y += block.height() + spacing
    canvas.updateGeometry()


def _stacked_wrong(canvas: Canvas) -> bool:
    y = canvas.outer.contentsMargins().top()
    spacing = 6  # was 8; −30%
    seen = False
    for block in canvas.blocks:
        if not block.isVisible():
            continue
        if seen and abs(block.y() - y) > 1:
            return True
        seen = True
        y = block.y() + block.height() + spacing
        inner = getattr(block, "inner", None)
        if isinstance(inner, Canvas) and inner.isVisible() and _stacked_wrong(inner):
            return True
    return False


def _repaint_canvas(canvas: Canvas) -> None:
    node = canvas
    while node is not None:
        if isinstance(node, QScrollArea):
            node.viewport().repaint()
            return
        node = node.parentWidget()
    canvas.repaint()


def _root_canvas(widget) -> Canvas | None:
    node = widget
    found = None
    while node is not None:
        if isinstance(node, Canvas):
            found = node
            if not node.nested:
                return node
        node = node.parentWidget()
    return found


def _activate_layouts(widget) -> None:
    """Push the opened list's neighbours down. One walk, no per-widget geometry reset."""
    canvas = _root_canvas(widget)
    if canvas is not None:
        _flush_layouts()
        _restack(canvas)
        _repaint_canvas(canvas)


def fit_page(page: Page, scroll: QScrollArea) -> None:
    """Grow the page to its blocks, including a video wider or taller than the window."""
    global _placing
    host = page.host
    _placing = True
    try:
        for _ in range(3):
            host._fit_again = False
            _flush_layouts()
            _restack(page.canvas)
            bottom = _content_bottom(page.canvas)
            tail = bottom + 308
            viewport = scroll.viewport()
            width = max(viewport.width(), page.minimumWidth(), page.width())
            height = max(viewport.height(), tail, page.minimumHeight())
            resized = False
            if page.canvas.height() < tail:
                page.canvas.resize(page.canvas.width(), tail)
                resized = True
            if page.width() != width or abs(page.height() - height) >= 2:
                page.resize(width, height)
                resized = True
            # Resizing the page runs Qt's layout and pulls the next block back up.
            if resized:
                _flush_layouts()
                _restack(page.canvas)
            # Moving a block under a stylesheet leaves the old pixels behind,
            # so the previous titles stay drawn on top of a video.
            _repaint_canvas(page.canvas)
            if not resized and not getattr(host, "_fit_again", False):
                break
    finally:
        _placing = False

