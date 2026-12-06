from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QDrag,
    QFont,
    QImage,
    QMouseEvent,
    QPainter,
    QPixmap,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QSizePolicy,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from quest_builder.colors import BG, FG, FG_NAMES
from quest_builder.models import MIME_MOVE, Block, ListNode, block_from_turn, kind_of, make_block
from quest_builder.ui.dnd import claim_file_drop, paths_from_mime, qstr
from quest_builder.ui.button_text import ButtonLine, attach_buttons, document_text, has_buttons, realize_buttons
from quest_builder.ui.format_bar import (
    LineColorButton,
    apply_background,
    apply_foreground,
    cut_tail,
    load_editor,
    paint_line,
    save_editor,
)
from quest_builder.thumbs import exported_preview, resolve_media_path
from quest_builder.ui.media_view import MediaView
from quest_builder.ui.silent_player import SilentPlayer, can_play

TURN_MENU = (
    ("text", "Текст"),
    ("h1", "Заголовок 1"),
    ("h2", "Заголовок 2"),
    ("h3", "Заголовок 3"),
    ("h4", "Заголовок 4"),
    ("bullets", "Маркований список"),
    ("numbered", "Нумерований список"),
    ("todo", "Список справ"),
    ("toggle", "Випадаючий список"),
    ("code", "Код"),
    ("columns", "2 колонки"),
)


def _silence(widget: QWidget) -> None:
    widget.blockSignals(True)
    for child in widget.findChildren(QWidget):
        child.blockSignals(True)


class _OnReturn(QObject):
    def __init__(self, callback, parent: QWidget) -> None:
        super().__init__(parent)
        self._callback = callback

    def eventFilter(self, _watched, event) -> bool:  # noqa: N802
        if event.type() != QEvent.Type.KeyPress:
            return False
        if event.key() not in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            return False
        mods = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        if mods != Qt.KeyboardModifier.NoModifier:
            return False
        self._callback()
        return True


def _text_height(edit: QTextEdit, floor: int) -> int:
    """Height that fits every line, including the last phrase of a dialog."""
    width = max(80, edit.viewport().width())
    document = edit.document()
    if abs(document.textWidth() - width) > 1:
        document.setTextWidth(width)
    lines = document.documentLayout().documentSize().height()
    return max(floor, int(lines) + 18)


def _grow_text_block(block, edit: QTextEdit, floor: int) -> None:
    if getattr(block, "_fitting", False):
        return
    block._fitting = True
    try:
        height = _text_height(edit, floor)
        changed = edit.height() != height
        if changed:
            edit.setFixedHeight(height)
        # A dropdown's height is the note plus the list. Locking the whole
        # container to the note hides the blocks and the pictures inside it.
        if getattr(block, "inner", None) is None:
            block.setMaximumHeight(16777215)
            lay = block.layout()
            if lay is not None:
                lay.invalidate()
                lay.activate()
            hint = max(1, block.sizeHint().height(), edit.height() + 16)
            if block.minimumHeight() != hint:
                block.setMinimumHeight(hint)
                changed = True
            if block.height() != hint:
                block.resize(block.width(), hint)
                changed = True
        if changed or _slot_too_small(block):
            schedule_reflow(block)
    finally:
        block._fitting = False


def _slot_too_small(widget) -> bool:
    parent = widget.parentWidget()
    lay = parent.layout() if parent is not None else None
    if lay is None:
        return False
    for index in range(lay.count()):
        item = lay.itemAt(index)
        if item is not None and item.widget() is widget:
            slot = item.geometry().height()
            return slot > 0 and slot + 2 < widget.height()
    return False


def schedule_reflow(widget) -> None:
    """Run after the current layout pass. A height change made inside it is otherwise ignored."""
    from quest_builder.ui.canvas import _note_growth, placing

    if placing():
        _note_growth(widget)
        return
    if widget.property("_reflow"):
        return
    widget.setProperty("_reflow", True)
    QTimer.singleShot(0, lambda widget=widget: _reflow(widget))


def _reflow(widget) -> None:
    try:
        widget.setProperty("_reflow", False)
    except RuntimeError:
        return
    node = widget
    host = None
    while node is not None:
        lay = node.layout()
        if lay is not None:
            lay.invalidate()
        node.updateGeometry()
        if host is None:
            host = getattr(node, "host", None)
        node = node.parentWidget()
    fit = getattr(host, "_fit_soon", None)
    if fit:
        fit()


def _mini(text: str, tip: str) -> QToolButton:
    button = QToolButton()
    button.setText(text)
    button.setToolTip(tip)
    button.setObjectName("mini")
    button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


class DragHandle(QWidget):
    def __init__(self, block: "BlockFrame") -> None:
        super().__init__()
        self.block = block
        self.setFixedSize(16, 28)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setToolTip(
            "Потягніть, щоб переставити. Рамка мишею або Shift — кілька блоків, "
            "і вони переїжджають разом. Клацніть, потім Delete — прибрати блок"
        )
        self._origin: QPoint | None = None
        self._extend = False

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#9a9aa2"))
        for row in range(3):
            for col in range(2):
                painter.drawEllipse(3 + col * 6, 6 + row * 6, 3, 3)
        painter.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._origin = event.globalPosition().toPoint()
            self._extend = self._group_click(event)
            self.setFocus()
            self.block.host.select(self.block, extend=self._shift(event), toggle=self._toggle(event))
        event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._origin is None or not (event.buttons() & Qt.MouseButton.LeftButton):
            return
        if (event.globalPosition().toPoint() - self._origin).manhattanLength() < 8:
            return
        self._origin = None
        self.block.start_drag()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._origin is not None and event.button() == Qt.MouseButton.LeftButton and not self._extend:
            self._origin = None
            self.block.open_turn_menu(event.globalPosition().toPoint())
        self._origin = None
        event.accept()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete):
            self.block._delete()
            event.accept()
            return
        super().keyPressEvent(event)

    @staticmethod
    def _shift(event) -> bool:
        return bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)

    @staticmethod
    def _toggle(event) -> bool:
        mods = event.modifiers()
        return bool(mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier))

    def _group_click(self, event) -> bool:
        return self._shift(event) or self._toggle(event)


class BlockFrame(QFrame):
    def __init__(self, block: Block, canvas, host) -> None:
        super().__init__()
        self.block_id = block.id
        self.block_type = block.type
        self.parent_canvas = canvas
        self.host = host
        self._selected = False
        self.setObjectName("block")
        self.setProperty("selected", "false")
        self.setProperty("hot", "false")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        root = QHBoxLayout(self)
        root.setContentsMargins(2, 3, 4, 3)
        root.setSpacing(4)
        # Default, not SetMinimumSize: that constraint writes the layout's
        # minimum back over the height the column just measured, so the next
        # block lands on the short hint while this one stays tall.
        self.handle = DragHandle(self)
        root.addWidget(self.handle, 0, Qt.AlignmentFlag.AlignTop)
        self.body = QVBoxLayout()
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(4)
        self.body.setAlignment(Qt.AlignmentFlag.AlignTop)
        root.addLayout(self.body, 1)

    def set_grouped(self, on: bool) -> None:
        value = "true" if on else "false"
        if self.property("grouped") == value:
            return
        self.setProperty("grouped", value)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def set_selected(self, on: bool) -> None:
        self._selected = on
        self.setProperty("selected", "true" if on else "false")
        if on:
            self._set_hot(False)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def _set_hot(self, on: bool) -> None:
        if self._selected:
            on = False
        value = "true" if on else "false"
        if self.property("hot") == value:
            return
        self.setProperty("hot", value)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def _block_at(self, pos) -> bool:
        child = self.childAt(pos)
        while child is not None and child is not self:
            if isinstance(child, BlockFrame):
                return True
            child = child.parentWidget()
        return False

    def enterEvent(self, event) -> None:  # noqa: N802
        self._set_hot(not self._selected and not self._block_at(self.mapFromGlobal(QCursor.pos())))
        parent = self.parentWidget()
        while parent is not None:
            if isinstance(parent, BlockFrame):
                parent._set_hot(False)
            parent = parent.parentWidget()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._set_hot(False)
        parent = self.parentWidget()
        while parent is not None:
            if isinstance(parent, BlockFrame):
                pos = parent.mapFromGlobal(QCursor.pos())
                if parent.rect().contains(pos) and not parent._selected and not parent._block_at(pos):
                    parent._set_hot(True)
                break
            parent = parent.parentWidget()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.host.select(
                self,
                extend=bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier),
                toggle=bool(
                    event.modifiers()
                    & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier)
                ),
            )
        super().mousePressEvent(event)

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        self.open_turn_menu(event.globalPos())

    def attach_editor(self, edit) -> None:
        if edit.property("turnMenu"):
            return
        edit.setProperty("turnMenu", True)
        edit.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        edit.customContextMenuRequested.connect(
            lambda pos, edit=edit: self.open_turn_menu(edit.mapToGlobal(pos), edit)
        )
        bar = getattr(self.host, "selection_bar", None)
        if bar is not None and isinstance(edit, QTextEdit):
            bar.watch(edit)

    def turn_kind(self) -> str:
        block = self.to_block()
        if block.type == "heading":
            return f"h{block.level}"
        if block.type == "list":
            return "numbered" if block.ordered else "bullets"
        if block.type == "todo":
            return "todo"
        if block.type == "dropdown":
            return "toggle"
        if block.type == "code":
            return "code"
        if block.type == "columns":
            return "columns"
        return "text"

    def open_turn_menu(self, global_pos, editor=None) -> None:
        menu = QMenu(self)
        plain = self.block_type in ("image", "video", "launch", "divider")
        if not plain:
            turn = menu.addMenu("Turn into")
            current = self.turn_kind()
            for kind, label in TURN_MENU:
                action = turn.addAction(label)
                action.setCheckable(True)
                action.setChecked(kind == current)
                action.triggered.connect(lambda _checked=False, kind=kind: self._turn_into(kind))
            color = menu.addMenu("Color")
            for key, title in FG_NAMES:
                action = color.addAction(title)
                action.triggered.connect(
                    lambda _checked=False, key=key, editor=editor: self._paint("fg", FG[key], editor)
                )
            color.addAction("Без кольору", lambda _checked=False, editor=editor: self._paint("clear", "", editor))
            background = color.addMenu("Фон")
            for key, title in FG_NAMES:
                action = background.addAction(title)
                action.triggered.connect(
                    lambda _checked=False, key=key, editor=editor: self._paint("bg", BG[key], editor)
                )
            background.addAction("Без фону", lambda _checked=False, editor=editor: self._paint("bg", "", editor))
        menu.addAction("Delete", lambda _checked=False: self._delete())
        menu.addSeparator()
        menu.addAction(
            "Копіювати",
            lambda _checked=False, editor=editor: self.host.copy_request(editor),
        )
        menu.addAction(
            "Вставити",
            lambda _checked=False, editor=editor: self.host.paste_request(editor),
        )
        if editor is not None and hasattr(editor, "cut"):
            menu.addAction(
                "Вирізати",
                lambda _checked=False, editor=editor: self.host.cut_request(editor),
            )
        menu.exec(global_pos)

    def _paint(self, kind: str, color: str, editor) -> None:
        checkpoint = getattr(self.host, "checkpoint", None)
        if checkpoint:
            checkpoint()
        if isinstance(editor, QLineEdit):
            button = getattr(self, "color_btn", None) or getattr(self, "title_color", None)
            if button is not None and kind in ("fg", "clear"):
                button.color = "" if kind == "clear" else color
                paint_line(button.edit, button.color)
                button._mark()
                self.host.notify_changed()
            return
        if not isinstance(editor, QTextEdit):
            editor = next(iter(self.findChildren(QTextEdit)), None)
        if editor is None:
            return
        cursor = editor.textCursor()
        if not cursor.hasSelection():
            cursor.select(QTextCursor.SelectionType.Document)
            editor.setTextCursor(cursor)
        if kind == "bg":
            apply_background(editor, color)
        elif kind == "fg":
            apply_foreground(editor, color)
        else:
            apply_foreground(editor, "")
            apply_background(editor, "")
        self.host.notify_changed()

    def _turn_into(self, kind: str) -> None:
        if kind == self.turn_kind():
            return
        checkpoint = getattr(self.host, "checkpoint", None)
        if checkpoint:
            checkpoint()
        source = self.to_block()
        try:
            made = block_from_turn(kind, source)
        except ValueError:
            return
        canvas = self.parent_canvas
        index = canvas.blocks.index(self)
        host = self.host
        canvas.remove(self, delete=True)
        widget = create_block_widget(made, canvas, host)
        canvas.insert(index, widget)
        host.select(widget)
        widget.focus_editor()

    def _delete(self) -> None:
        checkpoint = getattr(self.host, "checkpoint", None)
        if checkpoint:
            checkpoint()
        self.parent_canvas.remove(self, delete=True)

    def to_block(self) -> Block:
        raise NotImplementedError

    def focus_editor(self) -> None:
        return None

    def focus_at(self, end: bool) -> None:
        self.focus_editor()

    def is_open(self) -> bool:
        return False

    def start_drag(self) -> None:
        drag = QDrag(self)
        from PySide6.QtCore import QMimeData

        mime = QMimeData()
        group = self.host.drag_group(self)
        mime.setData(MIME_MOVE, "\n".join(block.block_id for block in group).encode("utf-8"))
        drag.setMimeData(mime)
        preview = self.grab().scaledToWidth(240, Qt.TransformationMode.SmoothTransformation)
        drag.setPixmap(preview)
        drag.setHotSpot(QPoint(16, 14))
        drag.exec(Qt.DropAction.MoveAction)


class HeadingBlock(BlockFrame):
    def __init__(self, block: Block, canvas, host) -> None:
        super().__init__(block, canvas, host)
        self._level = block.level if block.level in (1, 2, 3, 4) else 2
        row = QHBoxLayout()
        row.setSpacing(8)
        self.edit = ButtonLine()
        self.edit.setObjectName("headingEdit")
        self.edit.setPlaceholderText("Заголовок")
        self.edit.set_line(block.text)
        self.edit.textChanged.connect(self.host.notify_changed)
        self.color_btn = LineColorButton(self.edit, host, block.color)
        row.addWidget(self.edit, 1)
        row.addWidget(self.color_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        self.body.addLayout(row)
        self.attach_editor(self.edit)
        self._return = _OnReturn(self._continue, self.edit)
        self.edit.installEventFilter(self._return)
        self._apply_level(notify=False)

    def _continue(self) -> None:
        canvas = self.parent_canvas
        index = canvas.blocks.index(self) + 1
        self.host.insert_text(canvas, index)

    def _apply_level(self, notify: bool = True) -> None:
        size = {1: 28, 2: 22, 3: 18, 4: 15}.get(self._level, 22)
        font = QFont(self.edit.font())
        font.setPointSize(size)
        font.setBold(True)
        self.edit.setFont(font)
        paint_line(self.edit, self.color_btn.color)
        if notify:
            self.host.notify_changed()

    def to_block(self) -> Block:
        return Block(
            type="heading",
            id=self.block_id,
            level=self._level,
            text=self.edit.text(),
            color=self.color_btn.color,
        )

    def focus_editor(self) -> None:
        self.focus_at(bool(self.edit.text()))

    def focus_at(self, end: bool) -> None:
        self.edit.setFocus()
        if end:
            self.edit.end(False)
        else:
            self.edit.home(False)


class FlowEdit(QTextEdit):
    def __init__(self, owner: "TextBlock") -> None:
        super().__init__()
        self.owner = owner

    def keyPressEvent(self, event) -> None:  # noqa: N802
        key = event.key()
        mods = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        cursor = self.textCursor()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and mods == Qt.KeyboardModifier.NoModifier:
            if self.owner.soft_enter:
                super().keyPressEvent(event)
            else:
                self.owner.split_line()
            event.accept()
            return
        if (
            key == Qt.Key.Key_Backspace
            and mods == Qt.KeyboardModifier.NoModifier
            and not cursor.hasSelection()
            and cursor.atStart()
            and not self.toPlainText()
        ):
            self.owner.fold_empty()
            event.accept()
            return
        if (
            key == Qt.Key.Key_Up
            and mods == Qt.KeyboardModifier.NoModifier
            and not cursor.hasSelection()
            and cursor.atStart()
        ):
            self.owner.focus_sibling(-1)
            event.accept()
            return
        if (
            key == Qt.Key.Key_Down
            and mods == Qt.KeyboardModifier.NoModifier
            and not cursor.hasSelection()
            and cursor.atBlockEnd()
        ):
            if cursor.atEnd():
                self.owner.focus_sibling(1)
            else:
                cursor.movePosition(QTextCursor.MoveOperation.NextBlock)
                cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
                self.setTextCursor(cursor)
            event.accept()
            return
        super().keyPressEvent(event)


class TextBlock(BlockFrame):
    def __init__(self, block: Block, canvas, host) -> None:
        super().__init__(block, canvas, host)
        self.soft_enter = bool(block.soft_enter)
        self.edit = FlowEdit(self)
        self.edit.setObjectName("bodyEdit")
        self.edit.setAcceptRichText(True)
        self.edit.setAcceptDrops(False)
        self.edit.setPlaceholderText("Текст")
        self.edit.setFrameShape(QFrame.Shape.NoFrame)
        self.edit.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.edit.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.edit.document().setDocumentMargin(2)
        self.edit.setTabChangesFocus(True)
        self.edit.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.edit.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._fitting = False
        self.edit.textChanged.connect(self._fit)
        self.edit.textChanged.connect(self.host.notify_changed)
        load_editor(self.edit, block.markdown, markdown=True)
        self.edit.document().documentLayout().documentSizeChanged.connect(self._fit)
        self.body.addWidget(self.edit)
        self.attach_editor(self.edit)
        QTimer.singleShot(0, self._fit)

    def _fit(self, *_args) -> None:
        _grow_text_block(self, self.edit, 32)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._fit()

    def to_block(self) -> Block:
        return Block(
            type="text",
            id=self.block_id,
            markdown=save_editor(self.edit, markdown=True),
            soft_enter=self.soft_enter,
        )

    def focus_editor(self) -> None:
        self.focus_at(bool(self.edit.toPlainText().strip()))

    def focus_at(self, end: bool) -> None:
        self.edit.setFocus()
        cursor = self.edit.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End if end else QTextCursor.MoveOperation.Start)
        self.edit.setTextCursor(cursor)

    def split_line(self) -> None:
        checkpoint = getattr(self.host, "checkpoint", None)
        if checkpoint:
            checkpoint()
        tail = cut_tail(self.edit)
        canvas = self.parent_canvas
        index = canvas.blocks.index(self) + 1
        self.host.insert_text(canvas, index, markdown=tail, checkpoint=False)

    def fold_empty(self) -> None:
        checkpoint = getattr(self.host, "checkpoint", None)
        if checkpoint:
            checkpoint()
        canvas = self.parent_canvas
        index = canvas.blocks.index(self)
        canvas.remove(self, delete=True)
        if index > 0:
            previous = canvas.blocks[index - 1]
            self.host.select(previous)
            previous.focus_at(True)
        elif not canvas.nested:
            self.host.page.title.setFocus()

    def focus_sibling(self, delta: int) -> None:
        canvas = self.parent_canvas
        index = canvas.blocks.index(self) + delta
        if index < 0:
            if not canvas.nested:
                self.host.page.title.setFocus()
                self.host.page.title.end(False)
            return
        if index >= len(canvas.blocks):
            return
        widget = canvas.blocks[index]
        self.host.select(widget)
        widget.focus_at(True)


class ItemEdit(QTextEdit):
    def __init__(self, on_split, on_indent, on_outdent, on_delete) -> None:
        super().__init__()
        self._on_split = on_split
        self._on_indent = on_indent
        self._on_outdent = on_outdent
        self._on_delete = on_delete
        self.setObjectName("itemEdit")
        self.setPlaceholderText("Пункт")
        self.setAcceptDrops(False)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setTabChangesFocus(False)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.document().setDocumentMargin(2)
        self._fitting = False
        self.textChanged.connect(self._fit)
        self.setFixedHeight(30)

    def _fit(self) -> None:
        if self._fitting:
            return
        self._fitting = True
        try:
            self.document().setTextWidth(max(40, self.viewport().width()))
            height = max(28, int(self.document().size().height()) + 8)
            changed = self.height() != height
            if changed:
                self.setFixedHeight(height)
            if changed or _slot_too_small(self):
                schedule_reflow(self)
        finally:
            self._fitting = False

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._fit()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        key = event.key()
        mods = event.modifiers()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (mods & Qt.KeyboardModifier.ShiftModifier):
            cursor = self.textCursor()
            position = cursor.position()
            text = self.toPlainText()
            before, after = text[:position], text[position:]
            self.setPlainText(before)
            self._on_split(after)
            event.accept()
            return
        if key == Qt.Key.Key_Backtab or (
            key == Qt.Key.Key_Tab and mods & Qt.KeyboardModifier.ShiftModifier
        ):
            self._on_outdent()
            event.accept()
            return
        if key == Qt.Key.Key_Tab:
            self._on_indent()
            event.accept()
            return
        if (
            key == Qt.Key.Key_Backspace
            and not self.toPlainText()
            and self.textCursor().position() == 0
        ):
            self._on_delete()
            event.accept()
            return
        super().keyPressEvent(event)


class ListEditor(QWidget):
    changed = Signal()

    def __init__(
        self,
        ordered: bool,
        parent_editor=None,
        owner_row=None,
        ensure_one: bool = False,
        checks: bool = False,
        host=None,
    ) -> None:
        super().__init__()
        self.ordered = ordered
        self.checks = checks
        self.parent_editor = parent_editor
        self.owner_row = owner_row
        self.ensure_one = ensure_one
        self.host = host if host is not None else getattr(parent_editor, "host", None)
        self.rows: list[ListRow] = []
        self._building = False
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(2)

    def set_ordered(self, ordered: bool) -> None:
        nodes = self.to_nodes()
        self.ordered = ordered
        self.set_nodes(nodes)
        self.notify()

    def to_nodes(self) -> list[ListNode]:
        return [row.to_node() for row in self.rows]

    def set_nodes(self, nodes: list[ListNode], focus_path: tuple[int, ...] | None = None) -> None:
        self._building = True
        try:
            while self.lay.count():
                item = self.lay.takeAt(0)
                widget = item.widget()
                if widget is not None:
                    _silence(widget)
                    widget.hide()
                    widget.setParent(None)
                    widget.deleteLater()
            self.rows = []
            if not nodes and self.ensure_one:
                nodes = [ListNode()]
            for node in nodes:
                row = ListRow(self, node)
                self.rows.append(row)
                self.lay.addWidget(row)
            self._renumber()
        finally:
            self._building = False
        if focus_path:
            self._focus(focus_path)
        self._bind_menus()

    def set_checks(self, checks: bool) -> None:
        self.checks = checks
        for row in self.rows:
            row.child_editor.set_checks(checks)
        self._renumber()
        self._bind_menus()

    def _bind_menus(self) -> None:
        owner = self.parentWidget()
        while owner is not None and not isinstance(owner, BlockFrame):
            owner = owner.parentWidget()
        if owner is None:
            return
        for row in self.rows:
            owner.attach_editor(row.edit)
            row.child_editor._bind_menus()

    def _renumber(self) -> None:
        for index, row in enumerate(self.rows):
            row.set_marker(index)

    def _focus(self, path: tuple[int, ...]) -> None:
        if not path:
            return
        index = path[0]
        if index < 0 or index >= len(self.rows):
            return
        row = self.rows[index]
        if len(path) == 1:
            row.edit.setFocus()
            cursor = row.edit.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
            row.edit.setTextCursor(cursor)
            return
        row.child_editor._focus(path[1:])

    def focused_edit(self):
        focus = QApplication.focusWidget()
        for row in self.rows:
            if row.edit is focus:
                return row.edit
            nested = row.child_editor.focused_edit()
            if nested is not None and nested is focus:
                return nested
        if self.rows:
            return self.rows[0].edit
        return None

    def notify(self) -> None:
        if not self._building:
            self.changed.emit()

    def split_row(self, row: "ListRow", after_text: str) -> None:
        nodes = self.to_nodes()
        index = self.rows.index(row)
        nodes.insert(index + 1, ListNode(after_text))
        self.set_nodes(nodes, focus_path=(index + 1,))
        self.notify()

    def add_after(self, row: "ListRow") -> None:
        nodes = self.to_nodes()
        index = self.rows.index(row)
        nodes.insert(index + 1, ListNode())
        self.set_nodes(nodes, focus_path=(index + 1,))
        self.notify()

    def indent_row(self, row: "ListRow") -> None:
        nodes = self.to_nodes()
        index = self.rows.index(row)
        if index <= 0:
            return
        node = nodes.pop(index)
        nodes[index - 1].children.append(node)
        focus = (index - 1, len(nodes[index - 1].children) - 1)
        self.set_nodes(nodes, focus_path=focus)
        self.notify()

    def outdent_row(self, row: "ListRow") -> None:
        if self.parent_editor is None or self.owner_row is None:
            return
        nodes = self.to_nodes()
        index = self.rows.index(row)
        node = nodes.pop(index)
        self.parent_editor.outdent_child(self.owner_row, node, nodes)

    def outdent_child(self, owner_row: "ListRow", node: ListNode, remaining: list[ListNode]) -> None:
        nodes = self.to_nodes()
        parent_index = self.rows.index(owner_row)
        nodes[parent_index].children = remaining
        nodes.insert(parent_index + 1, node)
        self.set_nodes(nodes, focus_path=(parent_index + 1,))
        self.notify()

    def delete_row(self, row: "ListRow", backspace: bool = False) -> None:
        if backspace and row.child_editor.rows:
            return
        nodes = self.to_nodes()
        index = self.rows.index(row)
        nodes.pop(index)
        if not nodes and self.parent_editor is not None and self.owner_row is not None:
            self.parent_editor.child_cleared(self.owner_row)
            return
        if not nodes:
            nodes = [ListNode()]
        self.set_nodes(nodes, focus_path=(min(index, len(nodes) - 1),))
        self.notify()

    def child_cleared(self, owner_row: "ListRow") -> None:
        nodes = self.to_nodes()
        parent_index = self.rows.index(owner_row)
        nodes[parent_index].children = []
        self.set_nodes(nodes, focus_path=(parent_index,))
        self.notify()


class ListRow(QWidget):
    def __init__(self, editor: ListEditor, node: ListNode) -> None:
        super().__init__()
        self.editor = editor
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(1)
        top = QHBoxLayout()
        top.setSpacing(4)
        self.marker = QLabel("•")
        self.marker.setObjectName("marker")
        self.marker.setFixedWidth(34)
        self.marker.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
        self.box = QCheckBox()
        self.box.setChecked(bool(node.checked))
        self.box.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.box.setToolTip("Позначити виконаним")
        self.box.toggled.connect(lambda _on: editor.notify())
        self.box.hide()
        self.edit = ItemEdit(
            lambda after, row=self: editor.split_row(row, after),
            lambda row=self: editor.indent_row(row),
            lambda row=self: editor.outdent_row(row),
            lambda row=self: editor.delete_row(row, backspace=True),
        )
        load_editor(self.edit, node.text, markdown=False)
        self.edit.textChanged.connect(editor.notify)
        top.addWidget(self.box, 0, Qt.AlignmentFlag.AlignTop)
        top.addWidget(self.marker, 0, Qt.AlignmentFlag.AlignTop)
        top.addWidget(self.edit, 1)
        layout.addLayout(top)
        self.child_editor = ListEditor(
            editor.ordered,
            parent_editor=editor,
            owner_row=self,
            ensure_one=False,
            checks=editor.checks,
            host=editor.host,
        )
        self.child_wrap = QWidget()
        wrap = QHBoxLayout(self.child_wrap)
        wrap.setContentsMargins(22, 0, 0, 0)
        wrap.setSpacing(0)
        wrap.addWidget(self.child_editor)
        layout.addWidget(self.child_wrap)
        self.child_editor.changed.connect(editor.notify)
        self.child_editor.set_nodes(list(node.children))
        self.child_wrap.setVisible(bool(self.child_editor.rows))
        from quest_builder.ui.canvas import Canvas

        self.blocks_canvas = Canvas(editor.host, nested=True)
        self.blocks_canvas.list_row = self
        self.blocks_wrap = QWidget()
        block_wrap = QHBoxLayout(self.blocks_wrap)
        block_wrap.setContentsMargins(22, 0, 0, 0)
        block_wrap.setSpacing(0)
        block_wrap.addWidget(self.blocks_canvas)
        layout.addWidget(self.blocks_wrap)
        for child in node.blocks:
            widget = create_block_widget(child, self.blocks_canvas, editor.host)
            self.blocks_canvas.insert(len(self.blocks_canvas.blocks), widget)
        self.blocks_canvas.changed.connect(self._sync_blocks)
        self._sync_blocks()

    def set_marker(self, index: int) -> None:
        if self.editor.checks:
            self.marker.hide()
            self.box.show()
            return
        self.box.hide()
        self.marker.show()
        self.marker.setText(f"{index + 1}." if self.editor.ordered else "•")

    def _sync_blocks(self) -> None:
        self.blocks_wrap.setVisible(bool(self.blocks_canvas.blocks))

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if self.blocks_canvas._acceptable(event.mimeData()):
            event.acceptProposedAction()
            return
        event.ignore()

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        self.dragEnterEvent(event)

    def dropEvent(self, event) -> None:  # noqa: N802
        if self.blocks_canvas.take_drop(event.mimeData(), len(self.blocks_canvas.blocks)):
            self._sync_blocks()
            event.acceptProposedAction()
            return
        event.ignore()

    def to_node(self) -> ListNode:
        return ListNode(
            save_editor(self.edit, markdown=False),
            self.child_editor.to_nodes(),
            checked=self.box.isChecked(),
            blocks=self.blocks_canvas.to_blocks(),
        )


class ListBlock(BlockFrame):
    def __init__(self, block: Block, canvas, host) -> None:
        super().__init__(block, canvas, host)
        self.checks = block.type == "todo"
        self.is_list_block = True
        self.editor = ListEditor(block.ordered, ensure_one=True, checks=self.checks, host=host)
        self.editor.changed.connect(self.host.notify_changed)
        self.editor.set_nodes(list(block.items) if block.items else [ListNode()])
        self.body.addWidget(self.editor)
        self.editor._bind_menus()

    def to_block(self) -> Block:
        return Block(
            type="todo" if self.checks else "list",
            id=self.block_id,
            ordered=self.editor.ordered,
            items=self.editor.to_nodes(),
        )

    def event_row(self):
        focus = QApplication.focusWidget()
        rows: list[ListRow] = []

        def walk(editor: ListEditor) -> None:
            for row in editor.rows:
                rows.append(row)
                walk(row.child_editor)

        walk(self.editor)
        for row in rows:
            if row.edit is focus or (focus is not None and row.blocks_canvas.isAncestorOf(focus)):
                return row
        return rows[0] if rows else None

    def focus_editor(self) -> None:
        self.focus_at(False)

    def focus_at(self, end: bool) -> None:
        rows = self.editor.rows
        if not rows:
            return
        row = rows[-1] if end else rows[0]
        row.edit.setFocus()
        cursor = row.edit.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End if end else QTextCursor.MoveOperation.Start)
        row.edit.setTextCursor(cursor)


class DropdownBlock(BlockFrame):
    def __init__(self, block: Block, canvas, host) -> None:
        super().__init__(block, canvas, host)
        from quest_builder.ui.canvas import Canvas

        head = QHBoxLayout()
        head.setSpacing(4)
        self._foldable = bool(block.foldable)
        self._open = True if not self._foldable else bool(block.open)
        self.arrow = _mini("▼" if self._open else "▶", "Розгорнути або згорнути")
        if self._foldable:
            self.arrow.clicked.connect(self._toggle)
        else:
            self.arrow.hide()
        self.title = ButtonLine()
        self.title.setObjectName("dropTitle")
        self.title.setPlaceholderText("Назва списку")
        self.title.set_line(block.title)
        self.title.textChanged.connect(self.host.notify_changed)
        self.title_color = LineColorButton(self.title, host, block.color)
        head.addWidget(self.arrow, 0, Qt.AlignmentFlag.AlignTop)
        head.addWidget(self.title, 1)
        head.addWidget(self.title_color, 0, Qt.AlignmentFlag.AlignTop)
        self.body.addLayout(head)
        self.edit = QTextEdit()
        self.edit.setObjectName("bodyEdit")
        self.edit.setAcceptRichText(True)
        self.edit.setAcceptDrops(False)
        self.edit.setPlaceholderText("Текст…")
        self.edit.setFrameShape(QFrame.Shape.NoFrame)
        self.edit.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.edit.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.edit.document().setDocumentMargin(2)
        self.edit.setTabChangesFocus(True)
        self.edit.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._fitting = False
        self.edit.textChanged.connect(self._fit_text)
        self.edit.textChanged.connect(self.host.notify_changed)
        load_editor(self.edit, block.markdown, markdown=True)
        self.body.addWidget(self.edit)
        self.attach_editor(self.title)
        self.attach_editor(self.edit)
        self.inner = Canvas(host, nested=True)
        self._bare = bool(block.bare)
        self._focus_title = bool(block.focus_title)
        self._show_body = not self._bare
        for child in block.children:
            widget = create_block_widget(child, self.inner, host)
            self.inner.insert(len(self.inner.blocks), widget)
        self.inner.setVisible(self._open)
        self._sync_note()
        self.inner.changed.connect(self._sync_note)
        self.edit.textChanged.connect(self._sync_note)
        self.body.addWidget(self.inner)
        QTimer.singleShot(0, self._fit_text)

    def is_open(self) -> bool:
        return self._open

    def _fit_text(self, *_args) -> None:
        if not self.edit.isVisible():
            return
        _grow_text_block(self, self.edit, 52)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._fit_text()

    def _toggle(self) -> None:
        self._set_open(not self._open)
        self.host.notify_changed()

    def _sync_note(self) -> None:
        """Keep the note line until a block is added and the note is still empty."""
        if self._bare:
            self._show_body = False
        else:
            written = bool(self.edit.toPlainText().strip())
            self._show_body = written or not self.inner.blocks
        self.edit.setVisible(self._open and self._show_body)
        self._fit_frame()

    def _fit_frame(self) -> None:
        """The container grows to every block inside it, including a wide video."""
        if getattr(self, "_fitting_frame", False):
            return
        self._fitting_frame = True
        try:
            if not self._open:
                self.inner.setMinimumHeight(0)
                self.inner.setMinimumWidth(0)
                self.inner.setMaximumHeight(0)
                self.setMinimumHeight(0)
                self.setMaximumHeight(16777215)
            else:
                self.inner.setMaximumHeight(16777215)
                self.inner.setMinimumHeight(0)
                self.inner.setMinimumWidth(0)
                body = self.layout()
                if body is not None:
                    body.invalidate()
                self.updateGeometry()
            self.updateGeometry()
        finally:
            self._fitting_frame = False
        if getattr(self.host, "_loading", False):
            return
        fit = getattr(self.host, "_fit_soon", None)
        if fit:
            fit()

    def _set_open(self, open_: bool) -> None:
        if not self._foldable:
            open_ = True
        self._open = open_
        self.arrow.setText("▼" if open_ else "▶")
        self.inner.setVisible(open_)
        from quest_builder.ui.canvas import _activate_layouts

        _activate_layouts(self)
        self._sync_note()
        schedule_reflow(self)

    def insert_canvas(self):
        if not self._open:
            self._set_open(True)
        return self.inner

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if self.inner._acceptable(event.mimeData()):
            event.acceptProposedAction()
            return
        event.ignore()

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        self.dragEnterEvent(event)

    def dropEvent(self, event) -> None:  # noqa: N802
        if not self.inner._acceptable(event.mimeData()):
            event.ignore()
            return
        if not self._open:
            self._set_open(True)
        self.inner._dragging = False
        self.inner._clear_drop()
        if self.inner.take_drop(event.mimeData(), len(self.inner.blocks)):
            event.acceptProposedAction()
            return
        event.ignore()

    def to_block(self) -> Block:
        return Block(
            type="dropdown",
            id=self.block_id,
            title=self.title.text(),
            markdown=save_editor(self.edit, markdown=True),
            color=self.title_color.color,
            open=self._open,
            bare=self._bare,
            focus_title=self._focus_title,
            foldable=self._foldable,
            children=self.inner.to_blocks(),
        )

    def focus_editor(self) -> None:
        if self._focus_title:
            self.title.setFocus()
            self.title.end(False)
            return
        if self.inner.blocks:
            child = self.inner.blocks[0]
            self.host.select(child)
            child.focus_editor()
            return
        if self.title.text():
            self.title.setFocus()
            self.title.end(False)
            return
        self.title.setFocus()


class MediaBlock(BlockFrame):
    def __init__(self, block: Block, canvas, host) -> None:
        super().__init__(block, canvas, host)
        self.launch = block.type == "launch"
        if self.launch:
            self.media_kind = kind_of(block.path)
        elif block.type in ("image", "video"):
            self.media_kind = block.type
        else:
            self.media_kind = "image"
        self.path = block.path
        self.caption = str(block.caption or "")
        # 0 = size later to ~300px tall from the real aspect ratio.
        self.media_width = int(block.media_width or 0)
        self._pixmap = QPixmap()
        self._live = False
        self.view = MediaView()
        self.view.resized.connect(self._on_drag_size)
        self.view.resizeFinished.connect(self._on_drag_done)
        self.view.clicked.connect(self._toggle_play)
        self.view.seek.connect(self._scrub)
        self.path_label = QLabel()
        self.path_label.setObjectName("mediaPath")
        self.path_label.setWordWrap(True)
        self.path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.path_label.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.path_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.path_label.setMinimumWidth(0)
        path_row = QHBoxLayout()
        path_row.setSpacing(8)
        if self.launch:
            title = QLabel("Запуск медіа")
            title.setObjectName("launchTitle")
            font = QFont(title.font())
            font.setBold(True)
            title.setFont(font)
            path_row.addWidget(title, 0, Qt.AlignmentFlag.AlignTop)
        path_row.addWidget(self.path_label, 1)
        self.player = SilentPlayer()
        self.player.frame.connect(self._on_frame)
        self.player.moved.connect(self._on_moved)
        self.player.ended.connect(self._sync_play)
        self.player.failed.connect(self._on_failed)
        if self.launch:
            self.body.addLayout(path_row)
            self.body.addWidget(self.view)
        else:
            self.body.addWidget(self.view, 0, Qt.AlignmentFlag.AlignLeft)
            self.body.addLayout(path_row)
        self.view.installEventFilter(self)
        self.path_label.installEventFilter(self)
        self.host.thumbs.ready.connect(self._on_thumb)
        self._show_path()
        QTimer.singleShot(0, self._show_path)
        self._sync_play()
        self.setAcceptDrops(not bool(self.path))
        if self.path:
            self.reload_preview()

    def _empty_text(self) -> str:
        hint = str(self.caption or "").strip()
        if hint:
            return hint
        if self.launch:
            return "Перетягніть фото або відео"
        if self.media_kind == "video":
            return "Перетягніть відео. Клік запускає і ставить на паузу. Краї тягнуть розмір."
        return "Перетягніть зображення. Потягніть за край або кут, щоб змінити розмір."

    def _source(self) -> str:
        base = getattr(self.host, "_media_base", "") or ""
        return resolve_media_path(self.path, base)

    def reload_preview(self) -> None:
        if not self.path or self._live or self.player.playing:
            return
        base = getattr(self.host, "_media_base", "") or ""
        shot = exported_preview(self.path, base)
        if shot:
            self._apply_thumb(shot)
        source = self._source()
        if source and Path(source).is_file():
            self.host.thumbs.request(source)

    def _apply_thumb(self, png: str) -> bool:
        pixmap = QPixmap(png)
        if pixmap.isNull():
            return False
        self._pixmap = pixmap
        self._rescale()
        return True

    def _playable(self) -> bool:
        return kind_of(self.path) == "video" and can_play(self._source())

    def _accepts_file(self, path: str) -> bool:
        kind = kind_of(path)
        if self.path or kind not in ("image", "video"):
            return False
        if self.launch:
            return True
        return kind == self.media_kind

    def focus_editor(self) -> None:
        self.handle.setFocus()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.handle.setFocus()
        super().mousePressEvent(event)

    def _grab_focus(self) -> None:
        self.handle.setFocus()
        self.host.select(self)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if (
            event.type() == QEvent.Type.MouseButtonRelease
            and event.button() == Qt.MouseButton.LeftButton
        ):
            QTimer.singleShot(0, self._grab_focus)
        return False

    def _inside_action(self) -> bool:
        node = self.parentWidget()
        while node is not None:
            title = getattr(node, "title", None)
            if title is not None and hasattr(title, "text") and title.text().startswith("Дія"):
                return True
            node = node.parentWidget()
        return False

    def _in_action(self) -> bool:
        return self.media_kind == "video" and not self.launch and self._inside_action()

    def _show_path(self) -> None:
        if not self.path and self._in_action():
            self.path_label.hide()
            self.path_label.clear()
            self.view.show_well(self.media_width or 420)
            self._grow_to_media()
            return
        if not self.path:
            # An empty launch well inside Дія followed the block and never stopped growing.
            self.view.hide()
            self.view._stretch = False
            self.setMinimumSize(0, 0)
        self.path_label.show()
        self.path_label.setText(self.path or self._empty_text())

    def set_path(self, path: str) -> None:
        checkpoint = getattr(self.host, "checkpoint", None)
        if checkpoint:
            checkpoint()
        self.player.stop()
        self._live = False
        self.view.hide()
        self._sync_play()
        if path and self.view._stretch and self.view.width() > 100:
            self.media_width = min(1100, self.view.width())
        self.path = path
        if self.launch:
            self.media_kind = kind_of(path)
        self._pixmap = QPixmap()
        self._show_path()
        self.setAcceptDrops(not bool(self.path))
        if path:
            self.reload_preview()
        self.host.notify_changed()

    def deleteLater(self) -> None:  # noqa: N802
        self.player.stop()
        super().deleteLater()

    def _on_thumb(self, path: str, png: str, error: str) -> None:
        if path not in (self._source(), self.path):
            return
        if png and self._apply_thumb(png):
            return
        if error and self._pixmap.isNull():
            self.path_label.setText(f"{self.path}\n{error}")

    def _play_width(self) -> int:
        if self.view.isVisible() and self.view.width() > 40:
            return self.view.width()
        return self.media_width or 420

    def _on_drag_size(self, width: int) -> None:
        self.media_width = int(width)
        self._grow_to_media()
        self.host.notify_changed()

    def _on_drag_done(self, width: int) -> None:
        self.media_width = int(width)
        source = self._source()
        if self.player.playing and can_play(source):
            self._live = False
            self.player.play(source, self.media_width)
        self._sync_play()
        self.host.notify_changed()

    def _toggle_play(self) -> None:
        source = self._source()
        if not can_play(source):
            return
        self.player.toggle(source, self._play_width())
        self._sync_play()

    def _scrub(self, fraction: float) -> None:
        source = self._source()
        if not can_play(source):
            return
        if self.player.duration <= 0 and not self.player._ensure(source):
            return
        self.player.seek_to(source, self._play_width(), fraction * self.player.duration)
        self._sync_play()

    def _sync_play(self) -> None:
        duration = self.player.duration
        fraction = (self.player.position / duration) if duration else 0.0
        self.view.set_playback(
            self.player.playing,
            fraction,
            self._playable(),
        )

    def _on_moved(self, position: float, duration: float) -> None:
        fraction = (position / duration) if duration else 0.0
        self.view.set_playback(
            self.player.playing,
            fraction,
            self._playable(),
        )

    def _on_failed(self, message: str) -> None:
        self._sync_play()
        self.path_label.setText(f"{self.path}\nНе вдалося пустити відео: {message}")

    def _on_frame(self, data: bytes, width: int, height: int) -> None:
        image = QImage(data, width, height, width * 3, QImage.Format.Format_RGB888).copy()
        if image.isNull():
            return
        self._live = True
        self.view.set_frame(QPixmap.fromImage(image))
        fit = getattr(self.host, "_fit_soon", None)
        if fit:
            fit()

    def _rescale(self) -> None:
        if self._live or self._pixmap.isNull():
            return
        self.view.set_still(self._pixmap, self.media_width or 420)
        self._grow_to_media()
        self._sync_play()
        fit = getattr(self.host, "_fit_soon", None)
        if fit:
            fit()

    def _grow_to_media(self) -> None:
        """Parent lists and dropdowns follow the preview instead of squeezing it."""
        if self.view.isHidden() or self.view.height() <= 0:
            return
        self.setMaximumHeight(16777215)
        extra = 36
        if not self.path_label.isHidden():
            extra = max(self.path_label.height(), self.path_label.sizeHint().height()) + 28
        needed = self.view.height() + extra
        if self.minimumHeight() != needed:
            self.setMinimumHeight(needed)
        if self.height() < needed:
            self.resize(self.width(), needed)
        node = self.parentWidget()
        while node is not None:
            lay = node.layout()
            if lay is not None:
                lay.invalidate()
            node.updateGeometry()
            node = node.parentWidget()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self.view._stretch:
            height = self.view.height()
            if getattr(self, "_stretch_h", None) != height:
                self._stretch_h = height
                self._grow_to_media()
                schedule_reflow(self)
            return
        if self._live or getattr(self, "_rescaling", False):
            return
        if not self._pixmap.isNull() and not self.view.isHidden():
            return
        self._rescaling = True
        try:
            self._rescale()
        finally:
            self._rescaling = False

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        paths = paths_from_mime(event.mimeData())
        if len(paths) == 1 and self._accepts_file(paths[0]):
            event.acceptProposedAction()
            return
        event.ignore()

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        self.dragEnterEvent(event)

    def dropEvent(self, event) -> None:  # noqa: N802
        paths = paths_from_mime(event.mimeData())
        if len(paths) == 1 and self._accepts_file(paths[0]):
            if claim_file_drop(event.mimeData()):
                self.set_path(paths[0])
            event.acceptProposedAction()
            return
        event.ignore()

    def to_block(self) -> Block:
        return Block(
            type="launch" if self.launch else self.media_kind,
            id=self.block_id,
            path=self.path,
            caption=self.caption,
            media_width=self.media_width,
        )


class CodeBlock(BlockFrame):
    def __init__(self, block: Block, canvas, host) -> None:
        super().__init__(block, canvas, host)
        self.edit = QPlainTextEdit()
        self.edit.setObjectName("codeEdit")
        self.edit.setPlaceholderText("Код")
        self.edit.setAcceptDrops(False)
        self.edit.setFrameShape(QFrame.Shape.NoFrame)
        self.edit.setTabChangesFocus(True)
        self.edit.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        font = QFont("Menlo")
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setPointSize(12)
        self.edit.setFont(font)
        self.edit.setPlainText(block.text)
        attach_buttons(self.edit)
        realize_buttons(self.edit)
        self.edit.textChanged.connect(self.host.notify_changed)
        self.body.addWidget(self.edit)
        self.attach_editor(self.edit)

    def to_block(self) -> Block:
        document = self.edit.document()
        text = document_text(document, strip=False) if has_buttons(document) else self.edit.toPlainText()
        return Block(type="code", id=self.block_id, text=text)

    def focus_editor(self) -> None:
        self.edit.setFocus()


class ColumnsBlock(BlockFrame):
    def __init__(self, block: Block, canvas, host) -> None:
        super().__init__(block, canvas, host)
        from quest_builder.ui.canvas import Canvas

        columns = [child for child in block.children if child.type == "column"]
        if len(columns) < 2:
            columns = [Block(type="column", children=list(block.children)), Block(type="column")]
        self.left = Canvas(host, nested=True)
        self.right = Canvas(host, nested=True)
        for side, column in ((self.left, columns[0]), (self.right, columns[1])):
            for child in column.children:
                widget = create_block_widget(child, side, host)
                side.insert(len(side.blocks), widget)
        rule = QFrame()
        rule.setObjectName("divider")
        rule.setFrameShape(QFrame.Shape.VLine)
        rule.setFixedWidth(1)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.left, 1)
        row.addWidget(rule)
        row.addWidget(self.right, 1)
        self.body.addLayout(row)

    def insert_canvas(self):
        return self.left

    def to_block(self) -> Block:
        return Block(
            type="columns",
            id=self.block_id,
            children=[
                Block(type="column", children=self.left.to_blocks()),
                Block(type="column", children=self.right.to_blocks()),
            ],
        )


class DividerBlock(BlockFrame):
    def __init__(self, block: Block, canvas, host) -> None:
        super().__init__(block, canvas, host)
        line = QFrame()
        line.setObjectName("divider")
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFixedHeight(1)
        self.body.addWidget(line)

    def to_block(self) -> Block:
        return Block(type="divider", id=self.block_id)


def create_block_widget(block: Block, canvas, host) -> BlockFrame:
    kind = block.type
    if kind == "heading":
        return HeadingBlock(block, canvas, host)
    if kind == "text":
        return TextBlock(block, canvas, host)
    if kind in ("list", "todo"):
        return ListBlock(block, canvas, host)
    if kind == "dropdown":
        return DropdownBlock(block, canvas, host)
    if kind == "code":
        return CodeBlock(block, canvas, host)
    if kind == "columns":
        return ColumnsBlock(block, canvas, host)
    if kind in ("image", "video", "launch"):
        return MediaBlock(block, canvas, host)
    if kind == "divider":
        return DividerBlock(block, canvas, host)
    note = Block(type="text", id=block.id, markdown=block.markdown or f"[{kind}]")
    return TextBlock(note, canvas, host)
