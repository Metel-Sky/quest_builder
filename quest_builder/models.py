from __future__ import annotations

from dataclasses import dataclass, field
import html
from pathlib import Path
import re
import uuid

from quest_builder.colors import FG
from quest_builder.markup import paragraph


IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
VIDEO_EXT = {".webm", ".mp4", ".mov", ".mkv", ".avi", ".m4v"}

MIME_NEW = "application/x-quest-block"
MIME_MOVE = "application/x-quest-move"
MIME_FILE = "application/x-quest-file"
MIME_BLOCKS = "application/x-quest-blocks"

KNOWN_TYPES = {
    "heading",
    "text",
    "list",
    "todo",
    "dropdown",
    "code",
    "columns",
    "column",
    "image",
    "video",
    "launch",
    "divider",
}


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def reidentify(block: Block) -> Block:
    """New ids for a pasted copy, including everything nested inside."""
    block.id = new_id()
    for child in block.children:
        reidentify(child)
    for item in block.items:
        _reidentify_node(item)
    return block


def _reidentify_node(node: ListNode) -> None:
    for child in node.children:
        _reidentify_node(child)
    for nested in node.blocks:
        reidentify(nested)


def kind_of(path: str) -> str:
    ext = Path(path).suffix.lower()
    if ext in IMAGE_EXT:
        return "image"
    if ext in VIDEO_EXT:
        return "video"
    return ""


@dataclass
class ListNode:
    text: str = ""
    children: list[ListNode] = field(default_factory=list)
    checked: bool = False
    blocks: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "checked": self.checked,
            "children": [child.to_dict() for child in self.children],
            "blocks": [block.to_dict() for block in self.blocks],
        }

    @staticmethod
    def from_dict(data: dict) -> ListNode:
        return ListNode(
            text=str(data.get("text") or ""),
            checked=bool(data.get("checked")),
            children=[ListNode.from_dict(child) for child in data.get("children") or []],
            blocks=[Block.from_dict(block) for block in data.get("blocks") or []],
        )


@dataclass
class Block:
    type: str
    id: str = field(default_factory=new_id)
    level: int = 2
    text: str = ""
    markdown: str = ""
    ordered: bool = False
    items: list[ListNode] = field(default_factory=list)
    title: str = ""
    open: bool = True
    path: str = ""
    caption: str = ""
    color: str = ""
    media_width: int = 0
    soft_enter: bool = False
    bare: bool = False
    focus_title: bool = False
    foldable: bool = True
    children: list[Block] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "type": self.type,
            "level": self.level,
            "text": self.text,
            "markdown": self.markdown,
            "ordered": self.ordered,
            "items": [item.to_dict() for item in self.items],
            "title": self.title,
            "open": self.open,
            "path": self.path,
            "caption": self.caption,
            "color": self.color,
            "media_width": self.media_width,
            "soft_enter": self.soft_enter,
            "bare": self.bare,
            "focus_title": self.focus_title,
            "foldable": self.foldable,
            "children": [child.to_dict() for child in self.children],
        }

    @staticmethod
    def from_dict(data: dict) -> Block:
        level = int(data.get("level") or 2)
        if level not in (1, 2, 3, 4):
            level = 2
        return Block(
            type=str(data.get("type") or "text"),
            id=str(data.get("id") or new_id()),
            level=level,
            text=str(data.get("text") or ""),
            markdown=str(data.get("markdown") or ""),
            ordered=bool(data.get("ordered")),
            items=[ListNode.from_dict(item) for item in data.get("items") or []],
            title=str(data.get("title") or ""),
            open=bool(data.get("open", True)),
            path=str(data.get("path") or ""),
            caption=str(data.get("caption") or ""),
            color=str(data.get("color") or ""),
            media_width=_width(data.get("media_width")),
            soft_enter=bool(data.get("soft_enter")),
            bare=bool(data.get("bare")),
            focus_title=bool(data.get("focus_title")),
            foldable=_foldable(data),
            children=[Block.from_dict(child) for child in data.get("children") or []],
        )


@dataclass
class Document:
    title: str = ""
    blocks: list[Block] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "version": 1,
            "title": self.title,
            "blocks": [block.to_dict() for block in self.blocks],
        }

    @staticmethod
    def from_dict(data: dict) -> Document:
        return Document(
            title=str(data.get("title") or ""),
            blocks=[Block.from_dict(block) for block in data.get("blocks") or []],
        )


_TAGS = re.compile(r"<[^>]+>")


def _plain_piece(text: str) -> str:
    if not text:
        return ""
    if "<" not in text:
        return text.strip()
    stripped = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    stripped = re.sub(r"</p\s*>", "\n", stripped, flags=re.IGNORECASE)
    stripped = _TAGS.sub("", stripped)
    return html.unescape(stripped).strip()


def _plain_items(items: list[ListNode]) -> list[str]:
    lines: list[str] = []
    for item in items:
        piece = _plain_piece(item.text)
        if piece:
            lines.append(piece)
        lines.extend(block_plain(block) for block in item.blocks)
        lines.extend(_plain_items(item.children))
    return lines


def block_plain(block: Block) -> str:
    if block.type == "heading":
        return block.text.strip()
    if block.type == "code":
        return block.text.strip()
    if block.type in ("text",):
        return _plain_piece(block.markdown)
    if block.type in ("list", "todo"):
        return "\n".join(_plain_items(block.items))
    if block.type == "dropdown":
        parts = [block.title.strip(), _plain_piece(block.markdown)]
        parts.extend(block_plain(child) for child in block.children)
        return "\n".join(part for part in parts if part.strip())
    if block.type in ("columns", "column"):
        parts = [block_plain(child) for child in block.children]
        return "\n".join(part for part in parts if part.strip())
    return ""


def block_from_turn(kind: str, source: Block) -> Block:
    plain = block_plain(source)
    lines = plain.splitlines() or [""]
    if kind == "text":
        return Block(type="text", markdown=plain)
    if kind in ("h1", "h2", "h3", "h4"):
        return Block(type="heading", level=int(kind[1]), text=lines[0], color=source.color)
    if kind == "bullets":
        return Block(type="list", ordered=False, items=[ListNode(line) for line in lines])
    if kind == "numbered":
        return Block(type="list", ordered=True, items=[ListNode(line) for line in lines])
    if kind == "todo":
        return Block(type="todo", items=[ListNode(line) for line in lines])
    if kind == "toggle":
        title = lines[0]
        rest = "\n".join(lines[1:]).strip()
        return Block(type="dropdown", title=title, markdown=rest, open=True, color=source.color)
    if kind == "code":
        return Block(type="code", text=plain)
    if kind == "columns":
        left = Block(type="text", markdown=plain) if plain.strip() else Block(type="text")
        return Block(type="columns", children=[Block(type="column", children=[left]), Block(type="column")])
    raise ValueError(kind)


def _foldable(data: dict) -> bool:
    if "foldable" in data:
        return bool(data.get("foldable"))
    title = str(data.get("title") or "").lstrip()
    return not title.lower().startswith(("if:", "if："))


def _width(value) -> int:
    try:
        width = int(value or 0)
    except (TypeError, ValueError):
        return 0
    if width < 0:
        return 0
    return min(width, 2000)


def _labeled(color: str | None, label: str, *, soft: bool = False) -> Block:
    """`Назва: ` with the caret ready after the space."""
    text = f"<b>{html.escape(label)}</b> "
    if color:
        text = f'<span style="color:{FG[color]};">{text}</span>'
    return Block(type="text", markdown=paragraph(text), soft_enter=soft)


def _labeled_value(
    color: str | None,
    label: str,
    value: str,
    *,
    soft: bool = False,
) -> Block:
    """Labeled row already filled with an example value."""
    head = f"<b>{html.escape(label)}</b> "
    if color:
        head = f'<span style="color:{FG[color]};">{head}</span>'
    body = html.escape(value).replace("\n", "<br>")
    return Block(type="text", markdown=paragraph(f"{head}{body}"), soft_enter=soft)


def _buttons_line() -> Block:
    """Plain buttons row; editor + adds more chips."""
    label = f'<span style="color:{FG["blue"]};"><b>Кнопки:</b></span> '
    return Block(type="text", markdown=paragraph(f"{label}**Кнопка**"))


def _buttons_row(*parts: str) -> Block:
    """Кнопки: **A** goto **B** … — comment after a chip becomes buttons[].goto."""
    label = f'<span style="color:{FG["blue"]};"><b>Кнопки:</b></span> '
    return Block(type="text", markdown=paragraph(label + " ".join(parts)))


def _buttons_if_line() -> Block:
    """Button → ⟨if …⟩ → lit button chain."""
    label = f'<span style="color:{FG["blue"]};"><b>Кнопки:</b></span> '
    body = f"{label}**Кнопка** ⟨if Хтивість ≥ 50⟩ **Кнопка**"
    return Block(type="text", markdown=paragraph(body))


def _group(title: str, color: str, children: list[Block], *, focus_title: bool = False) -> Block:
    return Block(
        type="dropdown",
        title=title,
        open=True,
        color=FG[color],
        focus_title=focus_title,
        children=children,
    )


def _variables_block() -> Block:
    """Group: Змінні (key=value / requires) + Доп. інфо (вільні нотатки)."""
    return _group(
        "Змінні",
        "red",
        [
            _labeled("red", "Змінні:"),
            _labeled(None, "Доп. інфо:"),
        ],
    )


def _action_screen(
    step_id: str,
    dialog: str,
    *button_parts: str,
    image_hint: str = "",
) -> Block:
    """One game screen (Дія) with stable latin id, dialog, media slot, buttons."""
    kids: list[Block] = [
        _labeled_value("green", "Діалог:", dialog, soft=True),
        Block(type="image", caption=image_hint or ""),
    ]
    if button_parts:
        kids.append(_buttons_row(*button_parts))
    return Block(
        type="dropdown",
        title=f"Дія: id: {step_id}",
        open=True,
        color=FG["blue"],
        bare=True,
        children=kids,
    )


def _when_controls() -> Block:
    """Коли: day toggles + будні/вихідні popup (hydrated in the HTML editor)."""
    head = f'<span style="color:{FG["green"]};"><b>Коли:</b></span> '
    days = '<span class="qb-days" contenteditable="false" data-selected=""></span>'
    period = '<span class="qb-period" contenteditable="false" data-value=""></span>'
    row = f'<span class="qb-when-row">{days}{period}</span>'
    return Block(type="text", markdown=paragraph(f"{head}{row}"))


def _stat_unit(key: str, label: str, *, bag: str = "owner", rename: bool = False) -> str:
    """One inline parameter: label + op buttons + single 2-digit field."""
    pink = FG["pink"]
    if rename:
        name = (
            f'<span class="qb-stat-label" contenteditable="true" '
            f'spellcheck="false" style="color:{pink};">{html.escape(label)}</span>'
        )
    else:
        name = (
            f'<span class="qb-stat-label" style="color:{pink};">'
            f"<b>{html.escape(label)}</b></span>"
        )
    ctl = (
        f'<span class="qb-stat-ctl" contenteditable="false" '
        f'data-stat="{html.escape(key)}" data-bag="{html.escape(bag)}" '
        f'data-op="+" data-a=""></span>'
    )
    return (
        f'<span class="qb-stat-unit" contenteditable="false">{name}{ctl}</span>'
    )


def _stats_interactive() -> Block:
    """Owner stats row + Alex stats row (energy / arousal / custom)."""
    pink = FG["pink"]
    # 4 spaces + tab before the first parameter.
    gap = ("\u00a0" * 4) + "\t"
    owner_head = (
        f'<span style="color:#ffffff;"><b>Стати</b></span> '
        f'(<span style="color:{pink};"><b>owner</b></span>):{gap}'
    )
    owner = owner_head + "".join(
        _stat_unit(key, label)
        for key, label in (
            ("lust", "Хтивість"),
            ("relationship", "Відносини"),
            ("behavior", "Поведінка"),
            ("arousal", "Збудження"),
        )
    )
    alex_head = (
        f'<span style="color:#ffffff;"><b>Стати</b></span> '
        f'(<span style="color:{pink};"><b>Алекса</b></span>):{gap}'
    )
    alex = alex_head + "".join(
        [
            _stat_unit("energy", "Енергія", bag="gg"),
            _stat_unit("arousal", "Збудження", bag="gg"),
            _stat_unit("custom", "тощо", bag="gg", rename=True),
        ]
    )
    return Block(
        type="text",
        markdown=paragraph(owner) + paragraph(alex),
        soft_enter=True,
    )


def _blank_action() -> Block:
    """Empty game screen: tap target chip + dialog + buttons."""
    return Block(
        type="dropdown",
        title="Дія: tap on -> (місце / NPC): **Кнопка**",
        open=True,
        color=FG["blue"],
        bare=True,
        children=[
            _labeled("green", "Діалог:", soft=True),
            _buttons_line(),
        ],
    )


def _quest_template_example() -> Block:
    """Filled mini-quest matching flat game export recommendations."""
    end = _group(
        "Кінець кроку",
        "red",
        [
            _labeled_value(
                "pink",
                "Стати (lisa):",
                "Хтивість 10 Відносини 15 Поведінка 15 Збудження 15",
            ),
            _labeled_value("orange", "Час:", "60 хв"),
            _labeled_value(None, "Телепорт:", "college.hall"),
            _labeled_value(None, "Сейв:", "foto_cab=1 gg_lisa_slut=1"),
        ],
    )
    return _group(
        "Крок_01",
        "orange",
        [
            # Quest-level keys for quest.game.json (not a game screen).
            _labeled_value(None, "owner:", "lisa"),
            _labeled_value(None, "id:", "lisa_quest_002_promise"),
            _labeled_value("yellow", "Місце:", "college.director"),
            _labeled_value(
                "green",
                "Коли:",
                "weekdays 10:00-18:59 npc: lisa",
            ),
            _labeled_value(None, "Передумова:", "lisa_model"),
            _action_screen(
                "cab_1_1",
                "Я дістав камеру і приготувався фоткать. Лізавета невпевнено "
                "підійшла до стіни і обперлась на неї. Я натиснув на кнопку.",
                "**Розкутіше**",
                "cab_1_2",
                image_hint="photo_cabinet_1_1.jpg",
            ),
            _action_screen(
                "cab_1_end",
                "«Ну добре, на сьогодні досить», сказав я.",
                "**Піти**",
                image_hint="photo_cabinet_1_4_2.jpg",
            ),
            end,
        ],
    )


def _quest_template() -> Block:
    """Blank quest scaffold with interactive when/stats controls."""
    end = _group(
        "Кінець кроку",
        "red",
        [
            _stats_interactive(),
            _labeled("orange", "Час:"),
            _labeled(None, "Телепорт:"),
            _labeled(None, "Сейв:"),
        ],
    )
    return _group(
        "Крок_01",
        "orange",
        [
            _labeled(None, "owner:"),
            _labeled(None, "id:"),
            _labeled("yellow", "Місце:"),
            _labeled(None, "Передумова:"),
            _when_controls(),
            _labeled("orange", "Час:"),
            _blank_action(),
            _blank_action(),
            end,
        ],
    )


def make_block(kind: str) -> Block:
    if kind == "heading":
        return Block(type="heading", level=2, text="")
    if kind in ("h1", "h2", "h3", "h4"):
        return Block(type="heading", level=int(kind[1]), text="")
    if kind == "todo":
        return Block(type="todo", items=[ListNode()])
    if kind == "code":
        return Block(type="code", text="")
    if kind == "columns":
        return Block(
            type="columns",
            children=[Block(type="column"), Block(type="column")],
        )
    if kind == "text":
        return Block(type="text", markdown="")
    if kind == "bullets":
        return Block(type="list", ordered=False, items=[ListNode()])
    if kind == "numbered":
        return Block(type="list", ordered=True, items=[ListNode()])
    if kind == "nested":
        return Block(
            type="list",
            ordered=False,
            items=[ListNode("Пункт", [ListNode("Вкладений пункт")])],
        )
    if kind == "dropdown":
        return Block(type="dropdown", title="", open=True, markdown="")
    if kind == "image":
        return Block(type="image")
    if kind == "video":
        return Block(type="video")
    if kind == "launch":
        return Block(type="launch")
    if kind == "divider":
        return Block(type="divider")
    if kind == "q_quest_template":
        return _quest_template()
    if kind == "q_quest_example":
        return _quest_template_example()
    if kind == "q_start":
        return _group(
            "Старт квесту",
            "orange",
            [
                _labeled(None, "Коли спрацьовує:"),
                _labeled("yellow", "Де:"),
                _labeled("purple", "Кого клікаємо:"),
                _buttons_line(),
                _labeled("green", "Діалог:", soft=True),
                _labeled(None, "Передумова:"),
            ],
        )
    if kind == "q_step":
        return _group(
            "Крок_01",
            "orange",
            [
                _labeled("yellow", "Місце:"),
                _labeled("blue", "Start trigger:"),
                _labeled("yellow", "Entry conditions:"),
                _labeled("green", "Коли:"),
                _labeled("orange", "Час:"),
                _variables_block(),
            ],
        )
    if kind == "q_step_next":
        return _group(
            "Крок_0...",
            "orange",
            [
                _labeled("yellow", "Місце:"),
                _labeled(None, "Передумова:"),
                _labeled("green", "Коли:"),
                _labeled("orange", "Час:"),
                _variables_block(),
            ],
            focus_title=True,
        )
    if kind == "q_action":
        # Same structure as in «Шаблон квесту».
        return _blank_action()
    if kind == "q_if":
        return Block(
            type="dropdown",
            title="If: ",
            open=True,
            color=FG["yellow"],
            bare=True,
            focus_title=True,
            foldable=False,
        )
    if kind == "q_event":
        # Kept for old projects; removed from the palette.
        return Block(type="dropdown", title="Подія: ", open=True)
    if kind == "q_owner":
        return _labeled(None, "owner:")
    if kind == "q_id":
        return _labeled(None, "id:")
    if kind == "q_where":
        return _labeled("yellow", "Де:")
    if kind == "q_place":
        return _labeled("yellow", "Місце:")
    if kind == "q_who":
        return _labeled("purple", "Кого клікаємо:")
    if kind == "q_when":
        return _when_controls()
    if kind == "q_button":
        return _buttons_line()
    if kind == "q_button_if":
        return _buttons_if_line()
    if kind == "q_dialog":
        return _labeled("green", "Діалог:", soft=True)
    if kind == "q_media":
        return _labeled("green", "медіа:", soft=True)
    if kind == "q_premise":
        return _labeled(None, "Передумова:")
    if kind == "q_flag":
        return _variables_block()
    if kind == "q_end":
        # Not a separate game screen — fields land on the previous action's last button (end: true).
        return _group(
            "Кінець кроку",
            "red",
            [
                _stats_interactive(),
                _labeled("orange", "Час:"),
                _labeled(None, "Телепорт:"),
                _labeled(None, "Сейв:"),
            ],
        )
    if kind == "q_time":
        return _labeled("orange", "Час:")
    if kind == "q_stats":
        return _stats_interactive()
    if kind == "q_teleport":
        return _labeled(None, "Телепорт:")
    if kind == "q_save":
        return _labeled(None, "Сейв:")
    raise ValueError(kind)


def _stats_block() -> Block:
    """One text row: recipient (NPC) + four pink metrics to fill in."""
    gap = "\u00a0" * 10
    pink = FG["pink"]
    # "(кому)" is a placeholder — replace with the NPC name.
    head = (
        f'<b>Стати додаються (</b>'
        f'<span style="color:{pink};"><b>кому</b></span>'
        f'<b>)</b>{gap}'
    )
    parts = [head]
    for label in ("Хтивість:", "Відносини:", "Поведінка:", "Збудження:"):
        parts.append(
            f'<span style="color:{pink};"><b>{html.escape(label)}</b></span>{gap}'
        )
    return Block(type="text", markdown=paragraph("".join(parts)))
