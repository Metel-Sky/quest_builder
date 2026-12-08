from __future__ import annotations

from PySide6.QtCore import QEvent, QMimeData, QPoint, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QCursor, QDrag, QMouseEvent
from PySide6.QtWidgets import (
    QColorDialog,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from quest_builder.models import MIME_MOVE, MIME_NEW
from quest_builder.ui.dnd import qstr
from quest_builder.ui.dnd_log import dnd_log

MIME_PRESET_ORDER = "application/x-quest-preset-order"
MIME_TOOL_ORDER = "application/x-quest-tool-order"

TOOLS = (
    ("heading", "Заголовок", "Розділ на сторінці"),
    ("text", "Текст", "Рядок тексту. Enter — наступний рядок"),
    ("bullets", "Маркований список", "Enter — новий пункт, Tab — вкласти"),
    ("numbered", "Нумерований список", "Enter — новий пункт, Tab — вкласти"),
    ("dropdown", "Випадаючий список", "Курсор у цьому блоці — наступний блок ляже всередину"),
    (
        "columns",
        "2 колонки",
        "Два блоки поруч в одному рядку: ліва і права колонка",
    ),
    (
        "banner",
        "Банер",
        "Смуга з двома підблоками: текст і кнопка",
    ),
    (
        "q_if",
        "If",
        "Жовтий рядок If:. Не згортається. Умову пишете самі, всередину можна покласти інше відео",
    ),
    ("q_owner", "owner", "Рядок owner: для quest.game.json"),
    ("q_id", "id", "Рядок id: квесту або кроку"),
    ("q_where", "Де", "Жовтий рядок місця"),
    ("q_place", "Місце", "Місце: дерево з docs/locations.json проєкту"),
    ("q_who", "Кого клікаємо", "Фіолетовий рядок"),
    ("q_premise", "Передумова", "Рядок умови перед кроком"),
    (
        "q_when",
        "Коли, день",
        "Дні тижня + будні / вихідні / весь тиждень",
    ),
    (
        "q_when_time",
        "Коли, час",
        "Інтервал доби: з ГГ:ХХ до ГГ:ХХ (випадаючі списки)",
    ),
    ("q_time", "Час", "Хвилини тривалості: крутілка 10–60 або … (своє) + ХВ"),
    (
        "q_launch_hours",
        "Години запуска",
        "Час доби: дві комірки цифр з двокрапкою (ГГ:ХХ)",
    ),
    (
        "q_action",
        "Дія",
        "Екран: tap on → кнопка (коментар), діалог і кнопки",
    ),
    ("q_dialog", "Діалог", "Зелений текст. Enter лишає рядок у цьому блоці"),
    ("q_button", "Кнопки", "Рядок із кнопкою: подвійний клік — змінити текст, + — ще одна"),
    (
        "q_button_if",
        "Кнопка з if",
        "Кнопка → if (умова) → підсвічена кнопка. ПКМ на if — колір тексту умови",
    ),
    (
        "q_end",
        "Кінець кроку",
        "Стати, час, телепорт, сейв — на останню кнопку попередньої дії",
    ),
    (
        "q_stats",
        "Стати",
        "Стати (Alex) / Owner з «+» меню; дефолти: енергія / відносини+поведінка",
    ),
    ("q_flag", "Змінні", "Група: Var: (key=value) + Доп. інфо"),
    (
        "q_info",
        "Доп інфо",
        "Той самий рядок, що в групі «Змінні». Enter лишає рядок у цьому блоці",
    ),
    ("q_teleport", "Телепорт", "Куди перенести після кроку"),
    ("q_save", "Сейв", "Що записати в збереження"),
)

# NPC card field rows — same highlighting as Cherie card.
NPC_CARD_TOOLS = (
    ("npc_name", "Ім'я", "Червоний рядок Ім'я:"),
    ("npc_activity", "Активність", "Рожевий діапазон · старт з (як Хтивість на Cherie)"),
    ("npc_relationship", "Відносини", "Рожевий діапазон −300…+1000 · старт з"),
    ("npc_behavior", "Поведінка", "Рожевий діапазон 0…1000 · старт з"),
    ("npc_arousal", "Збудження", "Рожевий діапазон 0…+100 · старт з + нотатка"),
    ("npc_occupation", "Діяльність у грі", "Фіолетовий рядок діяльності / професії"),
    ("npc_age", "Вік", "Синій рядок Вік:"),
    ("npc_gender", "Стать", "Рожевий рядок Стать:"),
    ("npc_address", "Адреса", "Жовтий рядок Адреса: + дерево локацій"),
    ("npc_items", "Наявні предмети", "Зелений випадаючий список (телефон, VIP, …)"),
    ("npc_in_game", "Статус у грі", "Коричневий рядок статусу в грі"),
)

# kind → (label, tip)
PRESET_CATALOG: dict[str, tuple[str, str]] = {
    "q_start": (
        "Старт квесту",
        "Група: коли спрацьовує, кого клікаємо, кнопки, діалог, передумова",
    ),
    "q_step": (
        "Крок_01",
        "Перший крок: місце, Start trigger, Entry conditions, коли, час, змінні",
    ),
    "q_action": (
        "Дія",
        "Як у шаблоні: tap on → кнопка (коментар), діалог і кнопки",
    ),
    "q_end": (
        "Кінець кроку",
        "Не окремий екран гри: стати/час/телепорт/сейв сідають на останню кнопку попередньої дії (end)",
    ),
    "q_quest_template": (
        "Шаблон квесту",
        "Порожній каркас: група Старт (owner/місце/передумова/параметри/коли), дві дії, кінець зі статами",
    ),
    "q_media": (
        "Медіа",
        "Зелений рядок медіа:. Enter лишає рядок у цьому блоці",
    ),
}

PRESET_DEFAULT_ORDER = (
    "q_start",
    "q_step",
    "q_action",
    "q_media",
    "q_end",
    "q_quest_template",
)

# Default text color when nothing is saved (Шаблон квесту = light green).
PRESET_DEFAULT_COLORS: dict[str, tuple[str, str]] = {
    "q_quest_template": ("#7ddea0", "#9aebb5"),
}

# kind → (label, tip) for anything that can sit in the preset list.
TOOL_CATALOG: dict[str, tuple[str, str]] = {
    kind: (label, tip) for kind, label, tip in (*TOOLS, *NPC_CARD_TOOLS)
}

# Kept for any old imports.
PRESETS = tuple(
    (kind, PRESET_CATALOG[kind][0], PRESET_CATALOG[kind][1])
    for kind in PRESET_DEFAULT_ORDER
)


def _preset_settings() -> QSettings:
    return QSettings("QuestBuilder", "QuestBuilder")


def known_preset_kinds() -> set[str]:
    return set(PRESET_CATALOG) | set(TOOL_CATALOG)


def preset_meta(kind: str) -> tuple[str, str]:
    if kind in PRESET_CATALOG:
        return PRESET_CATALOG[kind]
    if kind in TOOL_CATALOG:
        return TOOL_CATALOG[kind]
    return kind, ""


def load_preset_order() -> list[str]:
    raw = str(_preset_settings().value("presets/order") or "").strip()
    known = known_preset_kinds()
    if raw:
        order = [k for k in raw.split(";") if k in known]
        for kind in PRESET_DEFAULT_ORDER:
            if kind not in order:
                order.append(kind)
        return order
    return list(PRESET_DEFAULT_ORDER)


def save_preset_order(order: list[str]) -> None:
    known = known_preset_kinds()
    clean = [k for k in order if k in known]
    _preset_settings().setValue("presets/order", ";".join(clean))


def load_preset_colors(kind: str) -> tuple[str, str]:
    settings = _preset_settings()
    text = str(settings.value(f"presets/color/{kind}") or "").strip()
    hover = str(settings.value(f"presets/hover/{kind}") or "").strip()
    if not text and not hover:
        return PRESET_DEFAULT_COLORS.get(kind, ("", ""))
    return text, hover


def save_preset_colors(kind: str, text: str, hover: str) -> None:
    settings = _preset_settings()
    settings.setValue(f"presets/color/{kind}", text)
    settings.setValue(f"presets/hover/{kind}", hover)


def clear_preset_colors(kind: str) -> None:
    settings = _preset_settings()
    settings.remove(f"presets/color/{kind}")
    settings.remove(f"presets/hover/{kind}")


def _default_tool_order() -> list[str]:
    return [kind for kind, _label, _tip in TOOLS]


def _default_npc_card_tool_order() -> list[str]:
    return [kind for kind, _label, _tip in NPC_CARD_TOOLS]


def load_tool_order() -> list[str]:
    raw = str(_preset_settings().value("tools/order") or "").strip()
    known = {kind for kind, _label, _tip in TOOLS}
    if raw:
        order = [k for k in raw.split(";") if k in known]
        for kind in _default_tool_order():
            if kind not in order:
                order.append(kind)
        return order
    return _default_tool_order()


def save_tool_order(order: list[str]) -> None:
    known = {kind for kind, _label, _tip in TOOLS}
    clean = [k for k in order if k in known]
    _preset_settings().setValue("tools/order", ";".join(clean))


def load_npc_card_tool_order() -> list[str]:
    raw = str(_preset_settings().value("tools/npc_card_order") or "").strip()
    known = {kind for kind, _label, _tip in NPC_CARD_TOOLS}
    if raw:
        order = [k for k in raw.split(";") if k in known]
        for kind in _default_npc_card_tool_order():
            if kind not in order:
                order.append(kind)
        return order
    return _default_npc_card_tool_order()


def save_npc_card_tool_order(order: list[str]) -> None:
    known = {kind for kind, _label, _tip in NPC_CARD_TOOLS}
    clean = [k for k in order if k in known]
    _preset_settings().setValue("tools/npc_card_order", ";".join(clean))


def tool_meta(kind: str) -> tuple[str, str]:
    for item_kind, label, tip in TOOLS:
        if item_kind == kind:
            return label, tip
    for item_kind, label, tip in NPC_CARD_TOOLS:
        if item_kind == kind:
            return label, tip
    return kind, ""


class ToolButton(QPushButton):
    def __init__(self, kind: str, label: str, tip: str, *, reorderable: bool = False) -> None:
        super().__init__(label)
        self.kind = kind
        self._reorderable = reorderable
        self.setToolTip(tip)
        self.setObjectName("tool")
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._press: QPoint | None = None
        self._dragged = False

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._press = event.position().toPoint()
            self._dragged = False
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._press is None or not (event.buttons() & Qt.MouseButton.LeftButton):
            super().mouseMoveEvent(event)
            return
        distance = (event.position().toPoint() - self._press).manhattanLength()
        if distance < 8:
            return
        self._dragged = True
        self.setDown(False)
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData(MIME_NEW, self.kind.encode("utf-8"))
        # Chromium often hides custom MIME; text/plain keeps the HTML5 path alive.
        mime.setText(f"quest-block:{self.kind}")
        if self._reorderable:
            mime.setData(MIME_TOOL_ORDER, self.kind.encode("utf-8"))
        drag.setMimeData(mime)
        pixmap = self.grab().scaledToWidth(180, Qt.TransformationMode.SmoothTransformation)
        drag.setPixmap(pixmap)
        drag.setHotSpot(QPoint(12, 12))
        self._press = None
        dnd_log(f"palette drag start kind={self.kind!r} class=ToolButton")
        result = drag.exec(
            Qt.DropAction.CopyAction | Qt.DropAction.MoveAction
            if self._reorderable
            else Qt.DropAction.CopyAction
        )
        dnd_log(f"palette drag end kind={self.kind!r} result={int(result)}")

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        clicked = (
            not self._dragged
            and event.button() == Qt.MouseButton.LeftButton
            and self.rect().contains(event.position().toPoint())
        )
        self._press = None
        self._dragged = False
        self.setDown(False)
        if clicked:
            self.clicked.emit(False)


class PresetButton(ToolButton):
    """Preset tool: canvas insert + in-list reorder + ПКМ colors."""

    colors_changed = Signal()
    removed = Signal(str)  # kind removed from the preset list

    def __init__(self, kind: str, label: str, tip: str) -> None:
        super().__init__(kind, label, tip)
        self.setObjectName("presetTool")
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._context_menu)
        self._color = ""
        self._hover = ""
        text, hover = load_preset_colors(kind)
        self.apply_colors(text, hover)

    def apply_colors(self, text: str, hover: str) -> None:
        self._color = (text or "").strip()
        self._hover = (hover or "").strip()
        if not self._color and not self._hover:
            self.setStyleSheet("")
            return
        color = self._color or "#ececec"
        hover_color = self._hover or color
        self.setStyleSheet(
            "QPushButton#presetTool {"
            " text-align: left; padding: 8px 10px; background: transparent;"
            " border: none; border-radius: 6px;"
            f" color: {color}; font-weight: 600;"
            "}"
            "QPushButton#presetTool:hover {"
            " background: transparent;"
            f" color: {hover_color};"
            "}"
            "QPushButton#presetTool:pressed {"
            " background: transparent;"
            f" color: {hover_color};"
            "}"
        )

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._press is None or not (event.buttons() & Qt.MouseButton.LeftButton):
            super(ToolButton, self).mouseMoveEvent(event)
            return
        distance = (event.position().toPoint() - self._press).manhattanLength()
        if distance < 8:
            return
        self._dragged = True
        self.setDown(False)
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData(MIME_NEW, self.kind.encode("utf-8"))
        mime.setText(f"quest-block:{self.kind}")
        mime.setData(MIME_PRESET_ORDER, self.kind.encode("utf-8"))
        drag.setMimeData(mime)
        pixmap = self.grab().scaledToWidth(180, Qt.TransformationMode.SmoothTransformation)
        drag.setPixmap(pixmap)
        drag.setHotSpot(QPoint(12, 12))
        self._press = None
        dnd_log(f"palette drag start kind={self.kind!r} class=PresetButton")
        result = drag.exec(Qt.DropAction.CopyAction | Qt.DropAction.MoveAction)
        dnd_log(f"palette drag end kind={self.kind!r} result={int(result)}")

    def _context_menu(self, pos: QPoint) -> None:
        menu = QMenu(self)
        act_text = menu.addAction("Колір тексту…")
        act_hover = menu.addAction("Колір hover…")
        menu.addSeparator()
        act_reset = menu.addAction("Скинути колір")
        act_remove = menu.addAction("Прибрати з пресетів")
        chosen = menu.exec(self.mapToGlobal(pos))
        if chosen is act_text:
            self._pick_color(which="text")
        elif chosen is act_hover:
            self._pick_color(which="hover")
        elif chosen is act_reset:
            clear_preset_colors(self.kind)
            text, hover = PRESET_DEFAULT_COLORS.get(self.kind, ("", ""))
            self.apply_colors(text, hover)
            self.colors_changed.emit()
        elif chosen is act_remove:
            self.removed.emit(self.kind)

    def _pick_color(self, *, which: str) -> None:
        current = QColor(self._color if which == "text" else self._hover)
        if not current.isValid():
            current = QColor("#ececec" if which == "text" else "#ffffff")
        color = QColorDialog.getColor(current, self, "Колір пресету")
        if not color.isValid():
            return
        hex_color = color.name()
        text, hover = self._color, self._hover
        if which == "text":
            text = hex_color
            if not hover:
                hover = hex_color
        else:
            hover = hex_color
            if not text:
                text = hex_color
        save_preset_colors(self.kind, text, hover)
        self.apply_colors(text, hover)
        self.colors_changed.emit()


class ToolGroup(QWidget):
    """Block tools list — drag inside the group to reorder (saved)."""

    def __init__(
        self,
        title: str,
        tools,
        on_insert,
        *,
        open: bool = True,
        load_order=None,
        save_order=None,
    ) -> None:
        super().__init__()
        self._title = title
        self._open = open
        self._on_insert = on_insert
        self._load_order = load_order or load_tool_order
        self._save_order = save_order or save_tool_order
        self._catalog = {kind: (label, tip) for kind, label, tip in tools}
        mark = "▼" if open else "▶"
        self._header = QPushButton(f"{mark}  {title}")
        self._header.setObjectName("sectionToggle")
        self._header.setCursor(Qt.CursorShape.PointingHandCursor)
        self._header.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._header.clicked.connect(self._toggle)
        self._body = QWidget()
        self._body.setVisible(open)
        self._body.setAcceptDrops(True)
        self._layout = QVBoxLayout(self._body)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(2)
        self._buttons: dict[str, ToolButton] = {}
        for kind in self._load_order():
            if kind not in self._catalog:
                continue
            self._add_button(kind)
        for kind, _label, _tip in tools:
            if kind not in self._buttons:
                self._add_button(kind)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._header)
        layout.addWidget(self._body)
        self.setAcceptDrops(True)

    def _add_button(self, kind: str) -> ToolButton | None:
        if kind not in self._catalog or kind in self._buttons:
            return self._buttons.get(kind)
        label, tip = self._catalog[kind]
        button = ToolButton(kind, label, tip, reorderable=True)
        button.clicked.connect(lambda _checked=False, kind=kind: self._on_insert(kind))
        button.setAcceptDrops(True)
        button.installEventFilter(self)
        self._layout.addWidget(button)
        self._buttons[kind] = button
        return button

    def _toggle(self) -> None:
        self._open = not self._open
        self._body.setVisible(self._open)
        mark = "▼" if self._open else "▶"
        self._header.setText(f"{mark}  {self._title}")

    def _current_order(self) -> list[str]:
        order = []
        for i in range(self._layout.count()):
            item = self._layout.itemAt(i)
            widget = item.widget() if item else None
            if isinstance(widget, ToolButton):
                order.append(widget.kind)
        return order

    def _persist_order(self) -> None:
        self._save_order(self._current_order())

    def _reorder(self, source_kind: str, target_kind: str) -> None:
        if source_kind == target_kind or source_kind not in self._buttons:
            return
        source = self._buttons[source_kind]
        target = self._buttons.get(target_kind)
        if target is None:
            return
        self._layout.removeWidget(source)
        index = self._layout.indexOf(target)
        if index < 0:
            self._layout.addWidget(source)
        else:
            self._layout.insertWidget(index, source)
        self._persist_order()

    def _kind_from_mime(self, mime) -> str:
        if mime is None:
            return ""
        if mime.hasFormat(MIME_TOOL_ORDER):
            return bytes(mime.data(MIME_TOOL_ORDER)).decode("utf-8").strip()
        return ""

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if not isinstance(watched, ToolButton):
            return super().eventFilter(watched, event)
        et = event.type()
        mime = getattr(event, "mimeData", lambda: None)()
        if et in (QEvent.Type.DragEnter, QEvent.Type.DragMove):
            kind = self._kind_from_mime(mime)
            if kind and kind in self._buttons:
                event.acceptProposedAction()
                return True
        elif et == QEvent.Type.Drop:
            kind = self._kind_from_mime(mime)
            if kind and kind in self._buttons:
                self._reorder(kind, watched.kind)
                event.acceptProposedAction()
                return True
        return super().eventFilter(watched, event)

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        kind = self._kind_from_mime(event.mimeData())
        if kind and kind in self._buttons:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        kind = self._kind_from_mime(event.mimeData())
        if kind and kind in self._buttons:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:  # noqa: N802
        kind = self._kind_from_mime(event.mimeData())
        if not kind or kind not in self._buttons:
            event.ignore()
            return
        btn = self._buttons[kind]
        self._layout.removeWidget(btn)
        self._layout.addWidget(btn)
        self._persist_order()
        event.acceptProposedAction()


class PresetGroup(QWidget):
    """Reorderable preset list with persistent colors."""

    def __init__(self, on_insert, *, open: bool = True) -> None:
        super().__init__()
        self._on_insert = on_insert
        self._title = "ПРЕСЕТИ"
        self._open = open
        mark = "▼" if open else "▶"
        self._header = QPushButton(f"{mark}  {self._title}")
        self._header.setObjectName("sectionToggle")
        self._header.setCursor(Qt.CursorShape.PointingHandCursor)
        self._header.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._header.clicked.connect(self._toggle)
        self._body = QWidget()
        self._body.setVisible(open)
        self._body.setAcceptDrops(True)
        self._layout = QVBoxLayout(self._body)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(2)
        self._buttons: dict[str, PresetButton] = {}
        for kind in load_preset_order():
            self._add_button(kind)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._header)
        root.addWidget(self._body)

    def _add_button(self, kind: str) -> PresetButton | None:
        if kind not in known_preset_kinds() or kind in self._buttons:
            return self._buttons.get(kind)
        label, tip = preset_meta(kind)
        button = PresetButton(kind, label, tip)
        button.clicked.connect(lambda _checked=False, kind=kind: self._on_insert(kind))
        button.removed.connect(self._remove_kind)
        button.setAcceptDrops(True)
        button.installEventFilter(self)
        self._layout.addWidget(button)
        self._buttons[kind] = button
        return button

    def _remove_kind(self, kind: str) -> None:
        button = self._buttons.pop(kind, None)
        if button is None:
            return
        self._layout.removeWidget(button)
        button.deleteLater()
        clear_preset_colors(kind)
        self._persist_order()

    def _toggle(self) -> None:
        self._open = not self._open
        self._body.setVisible(self._open)
        mark = "▼" if self._open else "▶"
        self._header.setText(f"{mark}  {self._title}")

    def _current_order(self) -> list[str]:
        order = []
        for i in range(self._layout.count()):
            item = self._layout.itemAt(i)
            widget = item.widget() if item else None
            if isinstance(widget, PresetButton):
                order.append(widget.kind)
        return order

    def _persist_order(self) -> None:
        save_preset_order(self._current_order())

    def _reorder(self, source_kind: str, target_kind: str) -> None:
        if source_kind == target_kind or source_kind not in self._buttons:
            return
        source = self._buttons[source_kind]
        target = self._buttons.get(target_kind)
        if target is None:
            return
        self._layout.removeWidget(source)
        index = self._layout.indexOf(target)
        if index < 0:
            self._layout.addWidget(source)
        else:
            self._layout.insertWidget(index, source)
        self._persist_order()

    def _kind_from_mime(self, mime) -> str:
        if mime is None:
            return ""
        if mime.hasFormat(MIME_PRESET_ORDER):
            return bytes(mime.data(MIME_PRESET_ORDER)).decode("utf-8").strip()
        if mime.hasFormat(MIME_NEW):
            return bytes(mime.data(MIME_NEW)).decode("utf-8").strip()
        return ""

    def _accept_preset_drag(self, mime) -> bool:
        kind = self._kind_from_mime(mime)
        return bool(kind) and kind in known_preset_kinds()

    def _drop_kind(self, kind: str, *, before: str | None = None) -> None:
        if kind not in known_preset_kinds():
            return
        if kind in self._buttons:
            if before:
                self._reorder(kind, before)
            else:
                btn = self._buttons[kind]
                self._layout.removeWidget(btn)
                self._layout.addWidget(btn)
                self._persist_order()
            return
        button = self._add_button(kind)
        if button is None:
            return
        if before and before in self._buttons and before != kind:
            self._layout.removeWidget(button)
            index = self._layout.indexOf(self._buttons[before])
            if index < 0:
                self._layout.addWidget(button)
            else:
                self._layout.insertWidget(index, button)
        self._persist_order()

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if not isinstance(watched, PresetButton):
            return super().eventFilter(watched, event)
        et = event.type()
        mime = getattr(event, "mimeData", lambda: None)()
        if et in (QEvent.Type.DragEnter, QEvent.Type.DragMove):
            if self._accept_preset_drag(mime):
                event.acceptProposedAction()
                return True
        elif et == QEvent.Type.Drop:
            kind = self._kind_from_mime(mime)
            if kind:
                self._drop_kind(kind, before=watched.kind)
                event.acceptProposedAction()
                return True
        return super().eventFilter(watched, event)

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if self._accept_preset_drag(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        if self._accept_preset_drag(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:  # noqa: N802
        kind = self._kind_from_mime(event.mimeData())
        if not kind:
            event.ignore()
            return
        # Drop on empty body space → append (or move to end).
        self._drop_kind(kind, before=None)
        event.acceptProposedAction()


def move_ids_from_mime(mime) -> list[str]:
    """Block ids dragged from the canvas (HTML5 or Qt MIME_MOVE)."""
    if mime is None:
        return []
    if mime.hasFormat(MIME_MOVE):
        text = qstr(mime.data(MIME_MOVE)).strip()
        if text:
            return [part for part in text.split() if part]
    if mime.hasFormat(MIME_NEW) or mime.hasFormat(MIME_PRESET_ORDER):
        return []
    plain = mime.text() if mime.hasText() else ""
    if plain.startswith("quest-move:"):
        return [part for part in plain[len("quest-move:") :].split() if part]
    return []


class Palette(QWidget):
    insert_requested = Signal(str)
    assemble_requested = Signal()
    delete_drop_requested = Signal(list)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("palette")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setMinimumWidth(200)
        self.setAcceptDrops(True)

        tools = QWidget()
        tools.setObjectName("paletteTools")
        tools.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        tools_layout = QVBoxLayout(tools)
        tools_layout.setContentsMargins(0, 0, 0, 0)
        tools_layout.setSpacing(2)
        tools_layout.addWidget(
            ToolGroup("БЛОКИ", TOOLS, self.insert_requested.emit, open=False)
        )
        tools_layout.addWidget(
            ToolGroup(
                "Картка NPC",
                NPC_CARD_TOOLS,
                self.insert_requested.emit,
                open=False,
                load_order=load_npc_card_tool_order,
                save_order=save_npc_card_tool_order,
            )
        )
        tools_layout.addWidget(PresetGroup(self.insert_requested.emit, open=True))
        tools_layout.addStretch(1)

        scroll = QScrollArea()
        scroll.setObjectName("paletteScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(tools)
        scroll.setAcceptDrops(True)
        # Qt Base role is darker than panelCard — force the same gray as the rail.
        scroll.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        scroll.viewport().setAutoFillBackground(True)
        scroll.viewport().setStyleSheet("background-color: #222328;")

        # Owned here; MainWindow places it under the left panelCard (5px gap).
        self.assemble_btn = self._quiet("Зібрати квест")
        self.assemble_btn.setObjectName("assemble")
        self.assemble_btn.setToolTip(
            "Копіює відео й зображення в папку з назвою квесту, "
            "робить сторінку quest.html і текст quest.md."
        )
        self.assemble_btn.clicked.connect(self.assemble_requested.emit)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 12)
        layout.setSpacing(6)
        layout.addWidget(scroll, 1)

        # Children sit under the cursor; filter so canvas→palette drops still land.
        for widget in self.findChildren(QWidget):
            widget.installEventFilter(self)
            widget.setAcceptDrops(True)

        self._delete_hint = QLabel("Відпустіть, щоб видалити")
        self._delete_hint.setObjectName("deleteHint")
        self._delete_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._delete_hint.hide()
        self._delete_hint.setAcceptDrops(True)
        self._delete_hint.installEventFilter(self)
        layout.addWidget(self._delete_hint)

        # While a delete-drag is hot, poll cursor so highlight clears when
        # the pointer leaves for the canvas (WebEngine often skips DragLeave).
        self._hot_timer = QTimer(self)
        self._hot_timer.setInterval(50)
        self._hot_timer.timeout.connect(self._sync_hot)

    def _quiet(self, text: str) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName("quiet")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        return button

    def _set_hot(self, hot: bool) -> None:
        self.setProperty("dropDelete", "true" if hot else "false")
        self.style().unpolish(self)
        self.style().polish(self)
        self._delete_hint.setVisible(hot)
        if hot:
            if not self._hot_timer.isActive():
                self._hot_timer.start()
        else:
            self._hot_timer.stop()

    def _accept_move(self, event) -> bool:
        ids = move_ids_from_mime(event.mimeData())
        if not ids:
            return False
        event.acceptProposedAction()
        self._set_hot(True)
        return True

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        et = event.type()
        # Count presses on File; do not swallow — menu still opens.
        if getattr(watched, "_lm_src", False) and et == QEvent.Type.MouseButtonPress:
            if event.button() == Qt.MouseButton.LeftButton:
                try:
                    from quest_builder.ui.layout_metrics import tick

                    tick(watched)
                except Exception:
                    pass
            return False
        # Let preset list handle reorder + drops from «Блоки».
        mime = getattr(event, "mimeData", lambda: None)()
        if mime is not None and (
            mime.hasFormat(MIME_PRESET_ORDER) or mime.hasFormat(MIME_NEW)
        ):
            if et in (
                QEvent.Type.DragEnter,
                QEvent.Type.DragMove,
                QEvent.Type.Drop,
            ):
                return False
        if et == QEvent.Type.DragEnter:
            if self._accept_move(event):
                return True
        elif et == QEvent.Type.DragMove:
            if move_ids_from_mime(event.mimeData()):
                event.acceptProposedAction()
                self._set_hot(True)
                return True
        elif et == QEvent.Type.DragLeave:
            QTimer.singleShot(0, self._sync_hot)
            return False
        elif et == QEvent.Type.Drop:
            ids = move_ids_from_mime(event.mimeData())
            self._set_hot(False)
            if ids:
                self.delete_drop_requested.emit(ids)
                event.acceptProposedAction()
                return True
        return super().eventFilter(watched, event)

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        mime = event.mimeData()
        if mime.hasFormat(MIME_PRESET_ORDER) or mime.hasFormat(MIME_NEW):
            event.ignore()
            return
        if not self._accept_move(event):
            event.ignore()

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        mime = event.mimeData()
        if mime.hasFormat(MIME_PRESET_ORDER) or mime.hasFormat(MIME_NEW):
            event.ignore()
            return
        if move_ids_from_mime(event.mimeData()):
            event.acceptProposedAction()
            self._set_hot(True)
        else:
            event.ignore()

    def dragLeaveEvent(self, _event) -> None:  # noqa: N802
        # Moving onto a child fires leave on the parent — check after the hop.
        QTimer.singleShot(0, self._sync_hot)

    def dropEvent(self, event) -> None:  # noqa: N802
        mime = event.mimeData()
        if mime.hasFormat(MIME_PRESET_ORDER) or mime.hasFormat(MIME_NEW):
            event.ignore()
            return
        ids = move_ids_from_mime(event.mimeData())
        self._set_hot(False)
        if ids:
            self.delete_drop_requested.emit(ids)
            event.acceptProposedAction()
            return
        event.ignore()

    def _sync_hot(self) -> None:
        pos = self.mapFromGlobal(QCursor.pos())
        if not self.rect().contains(pos):
            self._set_hot(False)
