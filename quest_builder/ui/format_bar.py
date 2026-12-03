"""Bold, italic, code and Notion colors for a text editor."""

from __future__ import annotations

import html
import re

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from quest_builder.colors import BG, FG, FG_NAMES
from quest_builder.markup import is_markup
from quest_builder.ui.button_text import (
    attach_buttons,
    button_markup,
    document_text,
    has_buttons,
    protect_buttons,
    realize_buttons,
    restore_tokens,
)


def _button(text: str, tip: str) -> QToolButton:
    button = QToolButton()
    button.setText(text)
    button.setToolTip(tip)
    button.setObjectName("mini")
    button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


def _hex(color: QColor) -> str:
    return color.name(QColor.NameFormat.HexRgb)


def load_editor(edit: QTextEdit, stored: str, *, markdown: bool) -> None:
    attach_buttons(edit)
    document = edit.document()
    document.setUndoRedoEnabled(False)
    try:
        text = stored or ""
        # Dialogs keep each phrase on its own line. U+2028 is otherwise one long row.
        text = text.replace("\u2029", "\u2028")
        if is_markup(text):
            edit.setHtml(text.replace("\u2028", "<br>"))
        elif markdown and text:
            text = text.replace("\u2028", "\n")
            protected, labels = protect_buttons(text)
            if protected.strip():
                document.setMarkdown(protected)
            else:
                edit.clear()
            restore_tokens(edit, labels)
        elif text:
            edit.setPlainText(text)
        else:
            edit.clear()
        realize_buttons(edit)
    finally:
        document.setUndoRedoEnabled(True)


def save_editor(edit: QTextEdit, *, markdown: bool) -> str:
    return save_document(edit.document(), markdown=markdown)


def save_document(document, *, markdown: bool) -> str:
    # Bold stays `<b>`, so a typed `**label**` is a button and not the bold marker.
    if _needs_html(document, include_bold=True):
        return fragment_html(document)
    if has_buttons(document):
        return document_text(document)
    if markdown:
        saved = document.toMarkdown().strip()
        return saved or document.toPlainText().strip()
    return document.toPlainText()


def cut_tail(edit: QTextEdit) -> str:
    """Cut everything from the cursor to the end and return it as stored text."""
    cursor = edit.textCursor()
    if cursor.hasSelection():
        cursor.removeSelectedText()
    start = cursor.position()
    tail = edit.document().clone()
    eraser = QTextCursor(tail)
    eraser.setPosition(0)
    cut_to = min(start, max(0, tail.characterCount() - 1))
    if cut_to > 0:
        eraser.setPosition(cut_to, QTextCursor.MoveMode.KeepAnchor)
        eraser.removeSelectedText()
    head = QTextCursor(edit.document())
    head.setPosition(start)
    head.movePosition(QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor)
    head.removeSelectedText()
    edit.setTextCursor(head)
    return save_document(tail, markdown=True)


def _needs_html(document, *, include_bold: bool) -> bool:
    block = document.begin()
    while block.isValid():
        it = block.begin()
        while not it.atEnd():
            fmt = it.fragment().charFormat()
            if _brush_set(fmt.foreground()) or _brush_set(fmt.background()) or _is_code(fmt):
                return True
            if fmt.fontUnderline() or fmt.fontStrikeOut() or (fmt.isAnchor() and fmt.anchorHref()):
                return True
            if include_bold and (fmt.fontItalic() or fmt.fontWeight() >= QFont.Weight.Bold):
                return True
            it += 1
        block = block.next()
    return False


def _brush_set(brush: QBrush) -> bool:
    return brush.style() != Qt.BrushStyle.NoBrush and brush.color().alpha() > 0


def _is_code(fmt: QTextCharFormat) -> bool:
    if fmt.fontFixedPitch():
        return True
    families = fmt.fontFamilies()
    if not families:
        family = ""
    elif isinstance(families, str):
        family = families
    else:
        try:
            family = " ".join(str(name) for name in families)
        except TypeError:
            family = str(families)
    family = family.lower()
    return any(name in family for name in ("mono", "menlo", "consolas", "cascadia"))


def fragment_html(document) -> str:
    """One paragraph. Lines inside it are `<br>`, not a new `<p>` per line."""
    lines: list[str] = []
    block = document.begin()
    while block.isValid():
        chunks: list[str] = []
        it = block.begin()
        while not it.atEnd():
            frag = it.fragment()
            chunks.append(_wrap(frag.text(), frag.charFormat()))
            it += 1
        lines.append("".join(chunks).rstrip())
        block = block.next()
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    if not lines:
        return ""
    return "<p>" + "<br>".join(lines) + "</p>"


def _wrap(text: str, fmt: QTextCharFormat) -> str:
    button = button_markup(fmt)
    if button:
        label = button[2:-2]
        label = re.sub(r"\s+", " ", label).strip()
        return f"**{html.escape(label, quote=False)}**" if label else ""
    if text and not text.strip():
        return " "
    body = html.escape(text, quote=False).replace("\n", "<br>")
    if not body:
        return ""
    if fmt.fontItalic():
        body = f"<i>{body}</i>"
    if fmt.fontWeight() >= QFont.Weight.Bold:
        body = f"<b>{body}</b>"
    if fmt.fontUnderline():
        body = f"<u>{body}</u>"
    if fmt.fontStrikeOut():
        body = f"<s>{body}</s>"
    styles: list[str] = []
    if _brush_set(fmt.foreground()):
        styles.append(f"color:{_hex(fmt.foreground().color())}")
    if _brush_set(fmt.background()):
        styles.append(f"background-color:{_hex(fmt.background().color())}")
    if styles:
        body = f'<span style="{";".join(styles)};">{body}</span>'
    if _is_code(fmt):
        body = f"<code>{body}</code>"
    href = fmt.anchorHref() if fmt.isAnchor() else ""
    if href:
        body = f'<a href="{html.escape(href, quote=True)}">{body}</a>'
    return body


def _edit_format(edit: QTextEdit, fmt: QTextCharFormat) -> None:
    cursor = edit.textCursor()
    if cursor.hasSelection():
        cursor.mergeCharFormat(fmt)
        edit.setTextCursor(cursor)
    edit.mergeCurrentCharFormat(fmt)
    edit.setFocus()


def apply_bold(edit: QTextEdit) -> None:
    fmt = QTextCharFormat()
    weight = edit.fontWeight()
    fmt.setFontWeight(QFont.Weight.Normal if weight >= QFont.Weight.Bold else QFont.Weight.Bold)
    _edit_format(edit, fmt)


def apply_italic(edit: QTextEdit) -> None:
    fmt = QTextCharFormat()
    fmt.setFontItalic(not edit.fontItalic())
    _edit_format(edit, fmt)


def apply_underline(edit: QTextEdit) -> None:
    fmt = QTextCharFormat()
    fmt.setFontUnderline(not edit.fontUnderline())
    _edit_format(edit, fmt)


def apply_strike(edit: QTextEdit) -> None:
    fmt = QTextCharFormat()
    fmt.setFontStrikeOut(not edit.currentCharFormat().fontStrikeOut())
    _edit_format(edit, fmt)


def apply_link(edit: QTextEdit, url: str) -> None:
    fmt = QTextCharFormat()
    if url:
        fmt.setAnchor(True)
        fmt.setAnchorHref(url)
        fmt.setFontUnderline(True)
        fmt.setForeground(QColor("#529CCA"))
    else:
        fmt.setAnchor(False)
        fmt.setAnchorHref("")
        fmt.setFontUnderline(False)
    _edit_format(edit, fmt)


def apply_code(edit: QTextEdit) -> None:
    fmt = QTextCharFormat()
    current = edit.currentCharFormat()
    if _is_code(current):
        fmt.setFontFixedPitch(False)
        fmt.setFontFamilies(["Segoe UI", "Helvetica Neue", "Arial"])
        fmt.setBackground(QBrush(Qt.BrushStyle.NoBrush))
    else:
        fmt.setFontFixedPitch(True)
        fmt.setFontFamilies(["Menlo", "Cascadia Mono", "monospace"])
        fmt.setBackground(QColor("#2A2B30"))
    _edit_format(edit, fmt)


def apply_foreground(edit: QTextEdit, hex_color: str) -> None:
    fmt = QTextCharFormat()
    if hex_color:
        fmt.setForeground(QColor(hex_color))
    else:
        fmt.setForeground(QBrush(Qt.BrushStyle.NoBrush))
    _edit_format(edit, fmt)


def apply_background(edit: QTextEdit, hex_color: str) -> None:
    fmt = QTextCharFormat()
    if hex_color:
        fmt.setBackground(QColor(hex_color))
    else:
        fmt.setBackground(QBrush(Qt.BrushStyle.NoBrush))
    _edit_format(edit, fmt)


class ColorPopup(QFrame):
    picked = Signal(str, str)

    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setObjectName("colorPopup")
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(6)
        root.addWidget(self._label("Колір тексту"))
        root.addLayout(self._swatches("fg", FG))
        root.addWidget(self._label("Фон"))
        root.addLayout(self._swatches("bg", BG))
        clear = _button("Без кольору", "Прибрати колір тексту і фон")
        clear.clicked.connect(lambda: self._choose("clear", ""))
        root.addWidget(clear)

    def popup_under(self, widget: QWidget) -> None:
        self.adjustSize()
        point = widget.mapToGlobal(QPoint(0, widget.height() + 4))
        self.move(point)
        self.show()

    def _label(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("hint")
        return label

    def _swatches(self, kind: str, table: dict[str, str]) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(4)
        for key, title in FG_NAMES:
            color = table[key]
            button = QToolButton()
            button.setFixedSize(22, 22)
            button.setToolTip(title)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            mark = "A" if kind == "fg" else ""
            button.setText(mark)
            button.setStyleSheet(
                f"QToolButton {{ background: {color}; color: #1b1b1d; border: none; border-radius: 4px; font-weight: 700; }}"
                f"QToolButton:hover {{ border: 1px solid #ffffff; }}"
            )
            button.clicked.connect(lambda _checked=False, kind=kind, color=color: self._choose(kind, color))
            row.addWidget(button)
        return row

    def _choose(self, kind: str, color: str) -> None:
        self.picked.emit(kind, color)
        self.close()


class FormatBar(QWidget):
    def __init__(self, editor_of, host) -> None:
        super().__init__()
        self._editor_of = editor_of
        self._host = host
        self._popup: ColorPopup | None = None
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        bold = _button("Ж", "Жирний")
        italic = _button("К", "Курсив")
        code = _button("</>", "Код, як у Notion")
        self.color_btn = _button("A", "Колір тексту і фон, як у Notion")
        bold.clicked.connect(lambda: self._run(apply_bold))
        italic.clicked.connect(lambda: self._run(apply_italic))
        code.clicked.connect(lambda: self._run(apply_code))
        self.color_btn.clicked.connect(self._open_colors)
        row.addWidget(bold)
        row.addWidget(italic)
        row.addWidget(code)
        row.addWidget(self.color_btn)
        row.addStretch(1)

    def editor(self) -> QTextEdit | None:
        edit = self._editor_of()
        return edit if isinstance(edit, QTextEdit) else None

    def _run(self, action) -> None:
        edit = self.editor()
        if edit is None:
            return
        action(edit)
        self._host.notify_changed()

    def _open_colors(self) -> None:
        edit = self.editor()
        if edit is None:
            return
        self._cursor = QTextCursor(edit.textCursor())
        popup = ColorPopup()
        popup.picked.connect(self._picked)
        popup.popup_under(self.color_btn)
        self._popup = popup

    def _picked(self, kind: str, color: str) -> None:
        edit = self.editor()
        if edit is None:
            return
        if getattr(self, "_cursor", None) is not None:
            edit.setTextCursor(self._cursor)
        if kind == "bg":
            apply_background(edit, color)
        elif kind == "fg":
            apply_foreground(edit, color)
        else:
            apply_foreground(edit, "")
            apply_background(edit, "")
        self._host.notify_changed()


def paint_line(edit, color: str) -> None:
    kind = "QTextEdit" if isinstance(edit, QTextEdit) else "QLineEdit"
    if color:
        edit.setStyleSheet(
            f"{kind} {{ color: {color}; background: transparent; border: none; }}"
        )
    else:
        edit.setStyleSheet("")


class LineColorButton(QToolButton):
    def __init__(self, edit, host, initial: str = "") -> None:
        super().__init__()
        self.edit = edit
        self.host = host
        self.color = initial or ""
        self.setText("A")
        self.setToolTip("Колір рядка")
        self.setObjectName("mini")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(self._open)
        paint_line(self.edit, self.color)
        self._mark()

    def _mark(self) -> None:
        color = self.color or "#f3f3f3"
        self.setStyleSheet(f"QToolButton {{ color: {color}; background: transparent; border: none; font-weight: 700; }}")

    def _open(self) -> None:
        popup = ColorPopup()
        popup.picked.connect(self._picked)
        popup.popup_under(self)
        self._popup = popup

    def _picked(self, kind: str, color: str) -> None:
        if kind == "fg":
            self.color = color
        elif kind == "clear":
            self.color = ""
        else:
            return
        paint_line(self.edit, self.color)
        self._mark()
        self.host.notify_changed()


def _widget_contains(widget: QWidget | None, obj) -> bool:
    if widget is None or not isinstance(obj, QWidget):
        return False
    node: QWidget | None = obj
    while node is not None:
        if node is widget:
            return True
        node = node.parentWidget()
    return False


class SelectionBar(QFrame):
    """Notion-like bar above a selected word: color, bold, italic, underline, strike, link."""

    def __init__(self, host) -> None:
        super().__init__(
            None,
            Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.host = host
        self.setObjectName("selectionBar")
        self._edit: QTextEdit | None = None
        self._cursor: QTextCursor | None = None
        self._popup: ColorPopup | None = None
        row = QHBoxLayout(self)
        row.setContentsMargins(6, 4, 6, 4)
        row.setSpacing(2)
        color = _button("A", "Колір слова")
        bold = _button("B", "Жирний")
        italic = _button("I", "Курсив")
        under = _button("U", "Підкреслений")
        strike = _button("S", "Закреслений")
        link = _button("↗", "Посилання")
        under_font = under.font()
        under_font.setUnderline(True)
        under.setFont(under_font)
        strike_font = strike.font()
        strike_font.setStrikeOut(True)
        strike.setFont(strike_font)
        color.clicked.connect(self._open_color)
        bold.clicked.connect(lambda: self._run(apply_bold))
        italic.clicked.connect(lambda: self._run(apply_italic))
        under.clicked.connect(lambda: self._run(apply_underline))
        strike.clicked.connect(lambda: self._run(apply_strike))
        link.clicked.connect(self._link)
        self._color_btn = color
        for button in (color, bold, italic, under, strike, link):
            row.addWidget(button)
        self.hide()

    def watch(self, edit: QTextEdit) -> None:
        if edit.property("selectionBar"):
            return
        edit.setProperty("selectionBar", True)
        edit.selectionChanged.connect(lambda edit=edit: self.sync(edit))

    def dismiss_outside(self, obj) -> None:
        """Hide when the click is anywhere but this bar, its color popup, or the text being selected."""
        if not self.isVisible():
            return
        if _widget_contains(self, obj) or _widget_contains(self._popup, obj):
            return
        if _widget_contains(self._edit, obj):
            return
        self.hide()

    def sync(self, edit: QTextEdit) -> None:
        try:
            cursor = edit.textCursor()
        except RuntimeError:
            self.hide()
            return
        if not cursor.hasSelection():
            if self._edit is edit:
                self.hide()
            return
        self._edit = edit
        self._cursor = QTextCursor(cursor)
        self.adjustSize()
        probe = QTextCursor(cursor)
        probe.setPosition(cursor.selectionStart())
        rect = edit.cursorRect(probe)
        point = edit.viewport().mapToGlobal(rect.topLeft())
        x = point.x()
        y = point.y() - self.height() - 8
        if y < 8:
            y = point.y() + rect.height() + 8
        self.move(x, y)
        self.show()

    def _restore(self) -> QTextEdit | None:
        edit = self._edit
        if edit is None or self._cursor is None:
            return None
        try:
            edit.setTextCursor(self._cursor)
        except RuntimeError:
            return None
        return edit

    def _run(self, action) -> None:
        edit = self._restore()
        if edit is None:
            return
        self.host.checkpoint()
        action(edit)
        self._cursor = QTextCursor(edit.textCursor())
        self.host.notify_changed()

    def _open_color(self) -> None:
        edit = self._restore()
        if edit is None:
            return
        popup = ColorPopup()
        popup.picked.connect(self._picked_color)
        popup.popup_under(self._color_btn)
        self._popup = popup

    def _picked_color(self, kind: str, color: str) -> None:
        edit = self._restore()
        if edit is None:
            return
        self.host.checkpoint()
        if kind == "bg":
            apply_background(edit, color)
        elif kind == "fg":
            apply_foreground(edit, color)
        else:
            apply_foreground(edit, "")
            apply_background(edit, "")
        self._cursor = QTextCursor(edit.textCursor())
        self.host.notify_changed()

    def _link(self) -> None:
        edit = self._restore()
        if edit is None:
            return
        current = edit.currentCharFormat().anchorHref() if edit.currentCharFormat().isAnchor() else ""
        url, ok = QInputDialog.getText(edit.window(), "Посилання", "Адреса:", text=current)
        if not ok:
            return
        edit = self._restore()
        if edit is None:
            return
        self.host.checkpoint()
        apply_link(edit, url.strip())
        self._cursor = QTextCursor(edit.textCursor())
        self.host.notify_changed()
