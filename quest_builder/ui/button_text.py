"""Draw `**label**` as a gray button when the whole pair sits in one text block."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QSizeF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPyTextObject, QTextCharFormat, QTextCursor, QTextFormat
from PySide6.QtWidgets import QFrame, QTextEdit

from quest_builder.markup import BUTTON_RE, button_spans

BUTTON_TYPE = int(QTextFormat.ObjectTypes.UserObject) + 1
BUTTON_LABEL = int(QTextFormat.Property.UserProperty) + 1
_TOKEN = "⟦b{index}⟧"


class ButtonObject(QPyTextObject):
    def intrinsicSize(self, doc, _pos, fmt) -> QSizeF:  # noqa: N802
        label = _label(fmt)
        metrics = QFontMetricsF(doc.defaultFont())
        return QSizeF(metrics.horizontalAdvance(label) + 18, max(metrics.height() + 8, 22))

    def drawObject(self, painter: QPainter, rect, doc, _pos, fmt) -> None:  # noqa: N802
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        box = rect.adjusted(1, 1, -1, -1)
        painter.setPen(QColor("#6e6e78"))
        painter.setBrush(QColor("#3a3b42"))
        painter.drawRoundedRect(box, 5, 5)
        painter.setPen(QColor("#f3f3f3"))
        painter.setFont(doc.defaultFont())
        painter.drawText(box, int(Qt.AlignmentFlag.AlignCenter), _label(fmt))
        painter.restore()


def attach_buttons(edit: QTextEdit) -> None:
    if edit.property("_btn"):
        return
    edit.setProperty("_btn", True)
    handler = ButtonObject(edit)
    edit._button_handler = handler  # type: ignore[attr-defined]

    def register() -> None:
        try:
            layout = edit.document().documentLayout()
        except RuntimeError:
            return
        if layout is not None:
            layout.registerHandler(BUTTON_TYPE, handler)

    register()
    edit.document().documentLayoutChanged.connect(register)
    edit.document().contentsChange.connect(lambda *_args: _schedule(edit))
    keys = _ButtonKeys(edit)
    edit.installEventFilter(keys)
    edit.viewport().installEventFilter(keys)
    edit._button_keys = keys  # type: ignore[attr-defined]


def protect_buttons(text: str) -> tuple[str, list[str]]:
    """Hide complete pairs so a markdown loader does not turn them into bold."""
    labels: list[str] = []

    def replace(match) -> str:
        label = match.group(1).strip()
        if not label:
            return match.group(0)
        labels.append(label)
        return _TOKEN.format(index=len(labels) - 1)

    return BUTTON_RE.sub(replace, text), labels


def restore_tokens(edit: QTextEdit, labels: list[str]) -> None:
    if not labels:
        return
    document = edit.document()
    for index, label in enumerate(labels):
        token = _TOKEN.format(index=index)
        while True:
            found = document.find(token)
            if found.isNull():
                break
            found.insertText("\ufffc", _format(label))


def realize_buttons(edit: QTextEdit) -> None:
    """Replace complete pairs in this editor. A pair split across blocks never meets here."""
    if edit.property("_btn_lock"):
        return
    try:
        document = edit.document()
    except RuntimeError:
        return
    spans: list[tuple[int, int, str]] = []
    block = document.begin()
    while block.isValid():
        base = block.position()
        for start, end, label in button_spans(block.text()):
            spans.append((base + start, base + end, label))
        block = block.next()
    if not spans:
        return
    edit.setProperty("_btn_lock", True)
    try:
        cursor = QTextCursor(document)
        cursor.joinPreviousEditBlock()
        user = edit.textCursor().position()
        shift = 0
        for start, end, label in spans:
            start -= shift
            end -= shift
            cursor.setPosition(start)
            cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            cursor.insertText("\ufffc", _format(label))
            removed = (end - start) - 1
            if user >= end:
                user -= removed
            elif user > start:
                user = start + 1
            shift += removed
        cursor.endEditBlock()
        keep = edit.textCursor()
        keep.setPosition(max(0, min(user, document.characterCount() - 1)))
        edit.setTextCursor(keep)
    finally:
        edit.setProperty("_btn_lock", False)


def has_buttons(document) -> bool:
    block = document.begin()
    while block.isValid():
        it = block.begin()
        while not it.atEnd():
            if it.fragment().charFormat().objectType() == BUTTON_TYPE:
                return True
            it += 1
        block = block.next()
    return False


class ButtonLine(QTextEdit):
    """Single-line field used by headings and list titles. `**label**` draws as a button."""

    def __init__(self) -> None:
        super().__init__()
        self.setAcceptRichText(True)
        self.setAcceptDrops(False)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.setTabChangesFocus(True)
        self.document().setDocumentMargin(1)
        self.setFixedHeight(self._line_height())

    def setFont(self, font) -> None:  # noqa: N802
        super().setFont(font)
        self.document().setDefaultFont(font)
        self.setFixedHeight(self._line_height())

    def text(self) -> str:
        return document_text(self.document())

    def set_line(self, text: str) -> None:
        from quest_builder.ui.format_bar import load_editor

        load_editor(self, text or "", markdown=False)
        self.setFixedHeight(self._line_height())

    def end(self, _mark: bool = False) -> None:
        cursor = self.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.setTextCursor(cursor)

    def home(self, _mark: bool = False) -> None:
        cursor = self.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.Start)
        self.setTextCursor(cursor)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.ignore()
            return
        super().keyPressEvent(event)

    def _line_height(self) -> int:
        return max(28, self.fontMetrics().height() + 10)


def document_text(document, *, strip: bool = True) -> str:
    parts: list[str] = []
    block = document.begin()
    first = True
    while block.isValid():
        if not first:
            parts.append("\n")
        first = False
        it = block.begin()
        while not it.atEnd():
            fragment = it.fragment()
            fmt = fragment.charFormat()
            if fmt.objectType() == BUTTON_TYPE:
                label = _label(fmt)
                if label:
                    parts.append(f"**{label}**")
            else:
                parts.append(fragment.text())
            it += 1
        block = block.next()
    text = "".join(parts)
    return text.strip() if strip else text


def selection_markup(document, start: int, end: int) -> str:
    """Selected text, with a button object written back as `**label**`."""
    if end < start:
        start, end = end, start
    parts: list[str] = []
    block = document.begin()
    while block.isValid():
        it = block.begin()
        while not it.atEnd():
            fragment = it.fragment()
            frag_start = fragment.position()
            frag_end = frag_start + fragment.length()
            if frag_end <= start or frag_start >= end:
                it += 1
                continue
            fmt = fragment.charFormat()
            if fmt.objectType() == BUTTON_TYPE:
                label = _label(fmt)
                if label:
                    parts.append(f"**{label}**")
            else:
                text = fragment.text()
                left = max(0, start - frag_start)
                right = min(len(text), end - frag_start)
                parts.append(text[left:right])
            it += 1
        block = block.next()
    return "".join(parts)


def selection_has_button(document, start: int, end: int) -> bool:
    if end < start:
        start, end = end, start
    block = document.begin()
    while block.isValid():
        it = block.begin()
        while not it.atEnd():
            fragment = it.fragment()
            frag_start = fragment.position()
            frag_end = frag_start + fragment.length()
            if frag_end > start and frag_start < end and fragment.charFormat().objectType() == BUTTON_TYPE:
                return True
            it += 1
        block = block.next()
    return False


def button_markup(fmt) -> str:
    if fmt.objectType() != BUTTON_TYPE:
        return ""
    label = _label(fmt)
    return f"**{label}**" if label else ""


def _format(label: str) -> QTextCharFormat:
    fmt = QTextCharFormat()
    fmt.setObjectType(BUTTON_TYPE)
    fmt.setProperty(BUTTON_LABEL, label)
    fmt.setVerticalAlignment(QTextCharFormat.VerticalAlignment.AlignMiddle)
    return fmt


def _label(fmt) -> str:
    value = fmt.property(BUTTON_LABEL)
    return str(value or "").strip()


class _ButtonKeys(QObject):
    """Backspace just after a button removes one star and turns it back into text."""

    def __init__(self, edit) -> None:
        super().__init__(edit)
        self.edit = edit

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if event.type() != QEvent.Type.KeyPress or obj not in (self.edit, self.edit.viewport()):
            return False
        if event.key() != Qt.Key.Key_Backspace:
            return False
        if event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier:
            return False
        return unwrap_button(self.edit)


def unwrap_button(edit) -> bool:
    try:
        cursor = edit.textCursor()
        document = edit.document()
    except RuntimeError:
        return False
    if cursor.hasSelection() or cursor.position() <= 0:
        return False
    found = _button_at(document, cursor.position() - 1)
    if found is None:
        return False
    start, label, fmt = found
    text = f"**{label}*"
    edit.setProperty("_btn_lock", True)
    try:
        cursor.beginEditBlock()
        cursor.setPosition(start)
        cursor.setPosition(start + 1, QTextCursor.MoveMode.KeepAnchor)
        cursor.insertText(text, _plain_format(fmt))
        cursor.endEditBlock()
        edit.setTextCursor(cursor)
    finally:
        edit.setProperty("_btn_lock", False)
    return True


def _button_at(document, pos: int):
    block = document.findBlock(pos)
    it = block.begin()
    while not it.atEnd():
        fragment = it.fragment()
        start = fragment.position()
        if start <= pos < start + fragment.length() and fragment.charFormat().objectType() == BUTTON_TYPE:
            fmt = fragment.charFormat()
            return start, _label(fmt), fmt
        it += 1
    return None


def _plain_format(fmt: QTextCharFormat) -> QTextCharFormat:
    plain = QTextCharFormat()
    if fmt.foreground().style() != Qt.BrushStyle.NoBrush:
        plain.setForeground(fmt.foreground())
    if fmt.background().style() != Qt.BrushStyle.NoBrush:
        plain.setBackground(fmt.background())
    return plain


def _schedule(edit: QTextEdit) -> None:
    if edit.property("_btn_lock") or edit.property("_btn_pending"):
        return
    edit.setProperty("_btn_pending", True)
    QTimer.singleShot(0, lambda edit=edit: _deferred(edit))


def _deferred(edit: QTextEdit) -> None:
    try:
        edit.setProperty("_btn_pending", False)
        realize_buttons(edit)
    except RuntimeError:
        return
