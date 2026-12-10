from __future__ import annotations

from dataclasses import dataclass, field
import html
import json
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
    "mirror",
    "banner",
    "table",
}

# NPC schedule table: Notion-style, fixed width columns, growable rows.
NPC_SCHEDULE_HEADERS = ("Час", "Дні", "Локація", "Дія", "Хто ще є в локації")
NPC_SCHEDULE_COL_COUNT = 5
NPC_SCHEDULE_MAX_ROWS = 50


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
    # Mirror (read-only alias) → canonical block in another NPC quest.
    ref_npc: str = ""
    ref_doc: str = ""
    ref_block_id: str = ""
    ref_title: str = ""

    def to_dict(self) -> dict:
        data = {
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
        if self.type == "mirror" or self.ref_npc or self.ref_doc or self.ref_block_id:
            data["refNpc"] = self.ref_npc
            data["refDoc"] = self.ref_doc
            data["refBlockId"] = self.ref_block_id
            data["refTitle"] = self.ref_title
        return data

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
            ref_npc=str(data.get("refNpc") or data.get("ref_npc") or ""),
            ref_doc=str(data.get("refDoc") or data.get("ref_doc") or ""),
            ref_block_id=str(data.get("refBlockId") or data.get("ref_block_id") or ""),
            ref_title=str(data.get("refTitle") or data.get("ref_title") or ""),
        )


def make_mirror_block(
    *,
    ref_npc: str,
    ref_doc: str,
    ref_block_id: str,
    ref_title: str = "",
) -> Block:
    """Read-only pointer to a block owned by another NPC."""
    return Block(
        type="mirror",
        ref_npc=str(ref_npc or ""),
        ref_doc=str(ref_doc or ""),
        ref_block_id=str(ref_block_id or ""),
        ref_title=str(ref_title or ""),
        title=str(ref_title or ""),
    )


def collapse_all_dropdowns(blocks: list[Block]) -> None:
    """Close every dropdown (and nested ones inside lists) for a compact save."""
    for block in blocks or []:
        if block.type == "dropdown":
            block.open = False
        collapse_all_dropdowns(block.children)
        for item in block.items or []:
            collapse_all_dropdowns(item.blocks)
            _collapse_dropdowns_in_list(item.children)


def _collapse_dropdowns_in_list(nodes: list[ListNode]) -> None:
    for node in nodes or []:
        collapse_all_dropdowns(node.blocks)
        _collapse_dropdowns_in_list(node.children)


@dataclass
class Document:
    title: str = ""
    blocks: list[Block] = field(default_factory=list)
    scroll_y: int = 0

    def collapse_dropdowns(self) -> None:
        collapse_all_dropdowns(self.blocks)

    def to_dict(self) -> dict:
        data = {
            "version": 1,
            "title": self.title,
            "blocks": [block.to_dict() for block in self.blocks],
        }
        if self.scroll_y:
            data["scroll_y"] = int(self.scroll_y)
        return data

    @staticmethod
    def from_dict(data: dict) -> Document:
        try:
            scroll_y = int(data.get("scroll_y") or 0)
        except (TypeError, ValueError):
            scroll_y = 0
        return Document(
            title=str(data.get("title") or ""),
            blocks=[Block.from_dict(block) for block in data.get("blocks") or []],
            scroll_y=max(0, scroll_y),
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
    if block.type in ("columns", "column", "banner"):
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


def _place_control(place_id: str = "", place_label: str = "") -> Block:
    """Місце: yellow label + tree-picker host (hydrated in the HTML editor)."""
    head = f'<span style="color:{FG["yellow"]};"><b>Місце:</b></span> '
    pid = html.escape(place_id or "")
    plabel = html.escape(place_label or "")
    ctl = (
        f'<span class="qb-place-ctl" contenteditable="false" '
        f'data-place-id="{pid}" data-place-label="{plabel}">{pid}</span>'
    )
    return Block(type="text", markdown=paragraph(head + ctl))


def _teleport_control(place_id: str = "", place_label: str = "") -> Block:
    """Телепорт: same location tree-picker as Місце (+ «на рівень вище»)."""
    head = "<b>Телепорт:</b> "
    pid = html.escape(place_id or "")
    plabel = html.escape(place_label or "")
    ctl = (
        f'<span class="qb-place-ctl" contenteditable="false" '
        f'data-place-kind="teleport" '
        f'data-place-id="{pid}" data-place-label="{plabel}">{pid}</span>'
    )
    return Block(type="text", markdown=paragraph(head + ctl))


def _labeled_value(
    color: str | None,
    label: str,
    value: str,
    *,
    soft: bool = False,
) -> Block:
    """Labeled row already filled with an example value."""
    key = label.strip().rstrip(":").casefold()
    if key == "місце":
        return _place_control(place_id=value, place_label="")
    if key == "телепорт":
        return _teleport_control(place_id=value, place_label="")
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
    """Group: Змінні — рядок Var: (key=value / requires) + Доп. інфо."""
    return _group(
        "Змінні",
        "red",
        [
            _labeled("red", "Var:"),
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


NPC_CARD_TITLE = "Картка NPC"
NPC_SCHEDULE_TITLE = "Розклад"
NPC_GG_FEATURES_TITLE = "Дрібні фічі світу Have It All"
NPC_QUESTS_TITLE = "Квести"
NPC_EVENTS_TITLE = "Івенти"
NPC_ITEM_INFO_TITLE = "item info"
# Second strip is usually «Розклад»; GG home uses features instead.
NPC_SECOND_SLOT_TITLES = (NPC_SCHEDULE_TITLE, NPC_GG_FEATURES_TITLE)
# Fixed top-level strips on every NPC home canvas (not deletable in the editor).
NPC_HOME_LOCKED_TITLES = (
    NPC_CARD_TITLE,
    NPC_SCHEDULE_TITLE,
    NPC_GG_FEATURES_TITLE,
    NPC_QUESTS_TITLE,
    NPC_EVENTS_TITLE,
    NPC_ITEM_INFO_TITLE,
)


def _when_controls() -> Block:
    """Коли, день: day toggles + будні/вихідні/весь тиждень (hydrated in editor)."""
    head = f'<span style="color:{FG["green"]};"><b>Коли, день:</b></span> '
    days = '<span class="qb-days" contenteditable="false" data-selected=""></span>'
    period = '<span class="qb-period" contenteditable="false" data-value=""></span>'
    row = f'<span class="qb-when-row">{days}{period}</span>'
    return Block(type="text", markdown=paragraph(f"{head}{row}"))


def _when_clock_controls() -> Block:
    """Коли, час: з ГГ:ХХ до ГГ:ХХ (dropdowns; hydrated in the HTML editor)."""
    head = f'<span style="color:{FG["orange"]};"><b>Коли, час:</b></span> '
    ctl = (
        '<span class="qb-clock-range" contenteditable="false" '
        'data-from-h="00" data-from-m="00" data-to-h="00" data-to-m="00"></span>'
    )
    return Block(type="text", markdown=paragraph(f"{head}{ctl}"))


def _schedule_days_controls() -> Block:
    """Розклад · Дні — same widgets as «Коли, день»."""
    head = f'<span style="color:{FG["green"]};"><b>Дні:</b></span> '
    days = '<span class="qb-days" contenteditable="false" data-selected=""></span>'
    period = '<span class="qb-period" contenteditable="false" data-value=""></span>'
    row = f'<span class="qb-when-row">{days}{period}</span>'
    return Block(type="text", markdown=paragraph(f"{head}{row}"))


def _schedule_clock_controls() -> Block:
    """Розклад · Час — same clock range as «Коли, час»."""
    head = f'<span style="color:{FG["orange"]};"><b>Час:</b></span> '
    ctl = (
        '<span class="qb-clock-range" contenteditable="false" '
        'data-from-h="00" data-from-m="00" data-to-h="00" data-to-m="00"></span>'
    )
    return Block(type="text", markdown=paragraph(f"{head}{ctl}"))


def _schedule_place_controls() -> Block:
    """Розклад · Локація — same tree picker as «Місце»."""
    head = f'<span style="color:{FG["yellow"]};"><b>Локація:</b></span> '
    ctl = (
        '<span class="qb-place-ctl" contenteditable="false" '
        'data-place-id="" data-place-label=""></span>'
    )
    return Block(type="text", markdown=paragraph(head + ctl))


def _npc_who_controls() -> Block:
    """Розклад · Хто ще тут — multi-pick of project NPC names."""
    head = f'<span style="color:{FG["purple"]};"><b>Хто ще тут:</b></span> '
    ctl = (
        '<span class="qb-npc-pick" contenteditable="false" data-selected=""></span>'
    )
    return Block(type="text", markdown=paragraph(head + ctl))


def _schedule_slot() -> Block:
    """One schedule row: days, time, location, action, who else."""
    return _group(
        "Слот",
        "green",
        [
            _schedule_days_controls(),
            _schedule_clock_controls(),
            _schedule_place_controls(),
            _labeled(None, "Дія:"),
            _npc_who_controls(),
        ],
    )


def _npc_home_place_controls(place_id: str = "", place_label: str = "") -> Block:
    """Адреса / homeRoomId — same location tree as «Місце»."""
    head = f'<span style="color:{FG["yellow"]};"><b>Адреса:</b></span> '
    pid = html.escape(place_id or "")
    plabel = html.escape(place_label or "")
    ctl = (
        f'<span class="qb-place-ctl" contenteditable="false" '
        f'data-place-id="{pid}" data-place-label="{plabel}">{pid}</span>'
    )
    return Block(type="text", markdown=paragraph(head + ctl))


def _npc_stat_range_row(label: str, span: str, start: str, note: str = "") -> Block:
    """One stat line: «Хтивість: 0 – 1000 · старт з 100»."""
    pink = FG["pink"]
    body = (
        f'<span style="color:{pink};"><b>{html.escape(label)}:</b></span> '
        f"{html.escape(span)} · старт з {html.escape(start)}"
    )
    if note:
        body += f"<br><span style=\"color:#9a9aa3;\">{html.escape(note)}</span>"
    return Block(type="text", markdown=paragraph(body), soft_enter=True)


def _npc_card_seed(owner: str) -> dict[str, str]:
    """Known profile seeds from Notion NPC cards (filled when creating/upgrading)."""
    key = str(owner or "").strip().casefold()
    # Folder may be Cyrillic «Сori» — normalize common aliases.
    if key in {"сori", "cori", "cory", "mom"}:
        key = "cory"
    if key == "cherie":
        return {
            "occupation": "Власниця магазину подарунків",
            "age": "41",
            "gender": "жіноча",
            "home_id": "rich.cherie.bedroom",
            "home_label": "rich.cherie.bedroom",
            "phone": "iPhone",
            "vip": "ні",
            "keys": "Ключі від будинку",
            "in_game": "Активний NPC",
            "bio": (
                "Близька подруга Cory. Має свій магазин квітів і подарунків. "
                "Майже весь вільний час проводить у своєму магазині. Навіть у вихідні "
                "постійно на телефоні й інколи заїжджає в свій офіс. Вигнала чоловіка "
                "за зраду; після цього не довіряє чоловікам і живе без чоловіка; "
                "у її домі також живуть Adriana і Anya. Якось підслухав, що в неї "
                "величезна колекція вібраторів — пропонувала Cory спробувати хоча б один. "
                "Дуже часто або ми їздимо до неї, або вона приїжджає до нас у гості."
            ),
            "dialog": (
                "- Добрий день Cherie. Чудово виглядаєш.\n"
                "- Дякую, ти сьогодні теж красунчик.\n"
                "- Ти мені лестиш!"
            ),
        }
    if key == "cory":
        return {
            "display_name": "Cory",
            "occupation": "Менеджерка / бізнес-леді (вдова, головна в домі ГГ)",
            "age": "37",
            "gender": "жіноча",
            "home_id": "home.bedroom",
            "home_label": "home.bedroom",
            "phone": "Дешевий телефон (Samsung)",
            "vip": "ні",
            "in_game": "Активний NPC",
            "bio": (
                "Cory Casey (id mom) — сувора, але турботлива бізнес-леді; вдова, "
                "сама тягне будинок ГГ. Доглянута, офісний стиль або облягаючі сукні. "
                "Слабкості: втома (плечі/спина), мелодрами з келихом вина; важко визнати, "
                "що ГГ став дорослим. Близькі подруги: Cherie, Alexis, Nikki; секретарка — Courtney."
            ),
            "dialog": (
                "- Привіт, мам, як справи?\n"
                "- Привіт, буде ще краще, якщо ти не будеш забувати виносити сміття.\n"
                "- Ой вибач, мам, зараз все винесу."
            ),
        }
    if key == "piper":
        return {
            "occupation": "Студентка коледжу (живе в домі ГГ)",
            "age": "18",
            "gender": "жіноча",
            "home_id": "home.room1",
            "home_label": "home.room1",
            "phone": "Nokia 8800",
            "vip": "ні",
            "in_game": "Активний NPC",
            "bio": (
                "Piper — молодша мешканка дому ГГ (кімната home.room1). "
                "Вчиться в коледжі; у розкладі пари, бібліотека, йога, дім. "
                "Квести/івенти: погані оцінки, куріння, навчання, фітнес, підглядання."
            ),
            "dialog": (
                "- Привіт малявка, ти сміття винесла??\n"
                "- Сміття - це твоя відповідальність! Я відповідаю за чистий посуд.\n"
                "- Та не бикуйте зразу, я просто пошуткував."
            ),
        }
    if key == "elsa":
        return {
            "occupation": "Студентка коледжу (живе в домі ГГ)",
            "age": "19",
            "gender": "жіноча",
            "home_id": "home.room2",
            "home_label": "home.room2",
            "phone": "Siemens M65",
            "vip": "ні",
            "in_game": "Активний NPC",
            "bio": (
                "Elsa (Ельза) — мешканка дому ГГ, кімната home.room2. "
                "Дзвінка, весела, інколи тримає дистанцію; вчиться в коледжі. "
                "Часто тусується з Arianna. План квесту: ключ від ванної (бартер із Sem)."
            ),
            "dialog": (
                "- Привіт, мала, знаєш, в коледжі, ходять чутки, що ти куриш\n"
                "- Це неправда, це тільки чутки, я не курю, це Емілі їх розпустила, "
                "тому що відбила її хлопця.\n"
                "- Добре, добре, я тобі вірю. А кого саме ти в Емілі відбила?\n"
                "- А це вже не твоє діло! Все, відчепись."
            ),
        }
    return {}


def _npc_items_group(*, seed: dict[str, str] | None = None) -> Block:
    """Green dropdown «Наявні предмети» — phone / VIP / free rows."""
    seed = seed or {}
    kids: list[Block] = []
    phone = str(seed.get("phone") or "").strip()
    vip = str(seed.get("vip") or "").strip()
    keys = str(seed.get("keys") or "").strip()
    kids.append(
        _labeled_value(None, "Телефон:", phone) if phone else _labeled(None, "Телефон:")
    )
    kids.append(
        _labeled_value(None, "VIP-абонемент у спортзал:", vip)
        if vip
        else _labeled(None, "VIP-абонемент у спортзал:")
    )
    if keys:
        kids.append(Block(type="text", markdown=paragraph(html.escape(keys))))
    else:
        kids.append(Block(type="text", markdown=""))
    return _group("Наявні предмети", "green", kids)


def _npc_info_column(*, owner: str = "") -> Block:
    """Info column — Cherie layout: name → stats → profile → items → in-game."""
    owner_name = str(owner or "").strip()
    seed = _npc_card_seed(owner_name)

    def _row(label: str, key: str, *, color: str | None = None, soft: bool = False) -> Block:
        val = str(seed.get(key) or "").strip()
        if val:
            return _labeled_value(color, label, val, soft=soft)
        return _labeled(color, label, soft=soft)

    kids: list[Block] = [
        Block(
            type="heading",
            level=3,
            text="Інфо про NPC",
            color=FG["yellow"],
        ),
        (
            _labeled_value(
                "red",
                "Ім'я:",
                str(seed.get("display_name") or owner_name),
            )
            if (seed.get("display_name") or owner_name)
            else _labeled("red", "Ім'я:")
        ),
        _npc_stat_range_row("Хтивість", "0 – 1000", "100"),
        _npc_stat_range_row("Відносини", "−300 – +1000", "+100"),
        _npc_stat_range_row("Поведінка", "0 – 1000", "+0"),
        _npc_stat_range_row(
            "Збудження",
            "0 – +100",
            "0",
            note="при відносинах >850 кожну годину +5",
        ),
        Block(type="text", markdown=paragraph("<b></b>")),
        _row("Діяльність у грі:", "occupation", color="purple"),
        _row("Вік:", "age", color="blue"),
        _row("Стать:", "gender", color="pink"),
        _npc_home_place_controls(
            place_id=seed.get("home_id", ""),
            place_label=seed.get("home_label", ""),
        ),
        _npc_items_group(seed=seed),
        _row("Статус у грі:", "in_game", color="brown"),
    ]
    return Block(type="column", media_width=62, children=kids)


def _npc_card_section(*, owner: str = "") -> Block:
    """Картка NPC: photo(+caption above) | інфо; біо+діалог під колонками."""
    owner_name = str(owner or "").strip()
    seed = _npc_card_seed(owner_name)
    # Caption is a free text block ABOVE the image (not image.caption / not «Photo»).
    media = Block(
        type="column",
        media_width=38,
        children=[
            Block(type="text", markdown=""),
            Block(type="image"),
        ],
    )
    info = _npc_info_column(owner=owner_name)

    def _row(label: str, key: str, *, color: str | None = None, soft: bool = False) -> Block:
        val = str(seed.get(key) or "").strip()
        if val:
            return _labeled_value(color, label, val, soft=soft)
        return _labeled(color, label, soft=soft)

    return _group(
        NPC_CARD_TITLE,
        "yellow",
        [
            Block(type="columns", children=[media, info]),
            _row("Біографія:", "bio", color="green", soft=True),
            _row("Стандартний діалог:", "dialog", color="green", soft=True),
        ],
    )


def npc_card_needs_layout_upgrade(card: Block) -> bool:
    """True only for clearly empty/legacy cards — never wipe a columns-based card."""
    kids = list(card.children or [])
    if not kids:
        return True
    # Once the Cherie-shaped columns layout exists, user edits are sacred
    # (renaming «Хтивість», deleting a row, etc. must NOT reset the card).
    if any(b.type == "columns" for b in kids):
        return False
    return True


def _table_payload(
    headers: list[str] | tuple[str, ...],
    rows: list[list[str]] | None = None,
    *,
    max_rows: int = NPC_SCHEDULE_MAX_ROWS,
) -> str:
    """JSON stored in block.markdown for type=table."""
    cols = max(1, min(NPC_SCHEDULE_COL_COUNT, len(headers) or NPC_SCHEDULE_COL_COUNT))
    heads = [str(h or "") for h in list(headers)[:cols]]
    while len(heads) < cols:
        heads.append("")
    clean_rows: list[list[str]] = []
    for raw in rows or []:
        if len(clean_rows) >= max_rows:
            break
        row = [str(c or "") for c in list(raw)[:cols]]
        while len(row) < cols:
            row.append("")
        clean_rows.append(row)
    if not clean_rows:
        clean_rows = [[""] * cols]
    widths = [round(100 / cols, 2) for _ in range(cols)]
    if cols:
        widths[-1] = round(100 - sum(widths[:-1]), 2)
    return json.dumps(
        {
            "headers": heads,
            "rows": clean_rows,
            "widths": widths,
            "maxRows": max_rows,
            "fixedCols": cols,
        },
        ensure_ascii=False,
    )


def _schedule_table_block(*, owner: str = "", rows: list[list[str]] | None = None) -> Block:
    """Fixed 5-column schedule table (Notion-like)."""
    seed_rows = rows
    if seed_rows is None:
        seed_rows = _npc_schedule_seed_rows(owner)
    return Block(
        type="table",
        markdown=_table_payload(NPC_SCHEDULE_HEADERS, seed_rows),
    )


def _npc_schedule_seed_rows(owner: str) -> list[list[str]]:
    """Default schedule rows from Notion / code tables, or one empty row."""
    key = str(owner or "").strip().casefold()
    if key in {"сori", "cori", "cory", "mom"}:
        key = "cory"
    if key == "cherie":
        return [
            ["23:00–06:59", "Пн–Пт", "rich.cherie.bedroom", "Спить", ""],
            ["07:00–08:59", "Пн–Пт", "rich.cherie.kitchen", "На кухні", ""],
            ["09:00–09:59", "Пн–Пт", "rich.cherie.bathroom", "У ванній", ""],
            ["10:00–18:59", "Пн–Пт", "city.mall.gift.office", "Офіс магазину подарунків", ""],
            ["19:00–22:59", "Пн–Пт", "rich.cherie.hall", "Вдома", ""],
            ["11:00–15:59", "Сб–Нд", "city.mall.gift.office", "Офіс магазину подарунків", ""],
            ["19:00–20:59", "Сб", "rich.cherie.kitchen", "На кухні", ""],
            ["00:00–23:59", "Сб–Нд", "rich.cherie.bedroom", "Вдома (fallback)", ""],
            [
                "23:00–10:59",
                "Сб–Нд",
                "rich.cherie.bedroom",
                "Спить (вихідні; ще не в коді)",
                "",
            ],
        ]
    if key == "cory":
        return [
            ["07:00–07:59", "Пн–Пт", "home.bathroom", "Ванна", ""],
            ["08:00–08:59", "Пн–Пт", "home.kitchen", "Кухня", ""],
            ["09:00–09:59", "Пн–Пт", "home.bedroom", "Кімната", ""],
            ["10:00–13:59", "Пн–Пт", "city.bc.logistics.mom", "Робота", ""],
            ["14:00–14:59", "Пн–Пт", "city.park.cafe", "Кафе", ""],
            ["15:00–17:59", "Пн–Пт", "city.bc.logistics.mom", "Робота", ""],
            ["18:00–19:59", "Вт, Чт", "", "Немає на карті", ""],
            ["18:00–19:59", "Пн", "city.gym.hall", "VIP зал", ""],
            ["18:00–19:59", "Ср", "city.gym.spa", "VIP спа", ""],
            ["18:00–19:59", "Пт", "city.gym.sauna", "VIP сауна", ""],
            ["20:00–20:59", "Пн–Пт", "home.kitchen", "Кухня", ""],
            ["21:00–21:59", "Пн–Пт", "home.hall", "Зал", ""],
            ["22:00–22:59", "Пн–Пт", "home.bathroom", "Ванна", ""],
            ["23:00–06:59", "Пн–Пт", "home.bedroom", "Спить", ""],
            ["09:00–09:59", "Сб–Нд", "home.bathroom", "Ванна", ""],
            ["10:00–10:59", "Сб–Нд", "home.kitchen", "Кухня", ""],
            ["11:00–11:59", "Сб–Нд", "home.bedroom", "Кімната", ""],
            ["12:00–13:59", "Сб–Нд", "city.park", "Парк", ""],
            ["14:00–14:59", "Сб–Нд", "city.park.cafe", "Кафе", ""],
            ["15:00–16:59", "Сб", "rich.cherie.bedroom", "У Cherie", ""],
            ["15:00–16:59", "Нд", "home.yard", "Двір", ""],
            ["17:00–19:59", "Сб", "home.bedroom", "Кімната", ""],
            ["17:00–19:59", "Нд", "street.alexis.bedroom", "У Alexis", ""],
            ["20:00–21:59", "Сб–Нд", "home.hall", "Дивиться ТВ", ""],
            ["22:00–08:59", "Сб–Нд", "home.bedroom", "Спить", ""],
        ]
    if key == "piper":
        return [
            ["06:00–06:59", "Пн–Пт", "home.bathroom", "Ванна", ""],
            ["07:00–07:59", "Пн–Пт", "home.kitchen", "Кухня", ""],
            ["08:00–08:59", "Пн–Пт", "home.hall", "Йога", ""],
            ["09:00–09:59", "Пн–Пт", "home.room1", "Кімната", ""],
            ["10:00–12:59", "Пн–Пт", "college (випадкова аудиторія)", "Пара", ""],
            ["12:00–12:59", "Пн–Пт", "college.library", "Бібліотека", ""],
            ["13:00–15:59", "Пн–Пт", "college (випадкова аудиторія)", "Пара", ""],
            ["15:00–15:59", "Пн–Пт", "college.library", "Бібліотека", ""],
            ["16:00–16:59", "Пн–Пт", "city.park", "Парк", ""],
            ["17:00–18:59", "Пн–Пт", "home.room1", "Кімната", ""],
            ["19:00–19:59", "Пн–Пт", "home.hall", "Зал", ""],
            ["20:00–20:59", "Пн–Пт", "home.kitchen", "Кухня", ""],
            ["21:00–21:59", "Пн–Пт", "home.bathroom", "Душ", ""],
            ["22:00–05:59", "щодня", "home.room1", "Спить", ""],
            ["06:00–08:59", "Сб–Нд", "home.room1", "Кімната", ""],
            ["09:00–09:59", "Сб–Нд", "home.kitchen", "Кухня", ""],
            ["10:00–10:59", "Сб–Нд", "home.bathroom", "Душ", ""],
            ["11:00–13:59", "Сб–Нд", "home.room1", "Кімната", ""],
            ["14:00–14:59", "Сб–Нд", "home.yard", "Двір", ""],
            ["15:00–15:59", "Сб–Нд", "home.room1", "Кімната", ""],
            ["16:00–16:59", "Сб–Нд", "home.hall", "Зал", ""],
            ["17:00–17:59", "Сб–Нд", "home.room1", "Кімната", ""],
            ["18:00–18:59", "Сб–Нд", "", "В гостях", ""],
            ["19:00–19:59", "Сб–Нд", "home.room1", "Кімната", ""],
            ["20:00–20:59", "Сб–Нд", "home.kitchen", "Кухня", ""],
            ["21:00–21:59", "Сб–Нд", "home.room1", "Кімната", ""],
        ]
    if key == "elsa":
        return [
            ["06:00–07:59", "Пн–Пт", "home.room2", "Кімната", ""],
            ["08:00–08:59", "Пн–Пт", "home.bathroom", "Ванна", ""],
            ["09:00–09:59", "Пн–Пт", "home.room2", "Кімната", ""],
            ["10:00–12:59", "Пн–Пт", "college (випадкова аудиторія)", "Пара", ""],
            ["12:00–12:59", "Пн–Пт", "college.library", "Бібліотека", ""],
            ["13:00–15:59", "Пн–Пт", "college (випадкова аудиторія)", "Пара", ""],
            ["15:00–15:59", "Пн–Пт", "college.gym", "Зал коледжу", ""],
            ["16:00–16:59", "Пн–Пт", "city.park.cafe", "Кафе", ""],
            ["17:00–17:59", "Пн–Пт", "home.yard", "Двір", ""],
            ["18:00–18:59", "Пн–Пт", "home.room2", "Кімната", ""],
            ["19:00–19:59", "Пн–Пт", "home.kitchen", "Кухня", ""],
            ["20:00–20:59", "Пн–Пт", "home.bathroom", "Душ", ""],
            ["21:00–21:59", "Пн–Пт", "home.room2", "Кімната", ""],
            ["22:00–22:59", "Пн–Пт", "home.hall", "Зал", ""],
            ["23:00–05:59", "Пн–Пт", "home.room2", "Спить", ""],
            ["06:00–07:59", "Сб", "home.room2", "Кімната", ""],
            ["08:00–08:59", "Сб", "home.bathroom", "Душ", ""],
            ["09:00–09:59", "Сб", "home.kitchen", "Кухня", ""],
            ["10:00–11:59", "Сб", "home.yard", "Двір", ""],
            ["12:00–12:59", "Сб", "home.room2", "Кімната", ""],
            ["13:00–15:59", "Сб–Нд", "home.hall", "Зал", ""],
            ["15:00–15:59", "Сб–Нд", "home.room2", "Кімната", ""],
            ["16:00–20:59", "Сб", "city.park", "Парк", ""],
            ["16:00–20:59", "Нд", "city.gym.hall", "VIP (або home.room2)", ""],
            ["21:00–22:59", "Сб–Нд", "home.room2", "Кімната", ""],
            ["23:00–23:59", "Сб", "city.club", "Клуб", ""],
            ["00:00–02:59", "Нд", "city.club", "Клуб", ""],
            ["04:00–11:59", "Нд", "home.room2", "Спить", ""],
        ]
    return [[""] * NPC_SCHEDULE_COL_COUNT]


def _npc_schedule_section(*, owner: str = "") -> Block:
    return _group(NPC_SCHEDULE_TITLE, "green", [_schedule_table_block(owner=owner)])


def _npc_gg_features_section() -> Block:
    """Empty notes strip for the protagonist home (replaces Розклад)."""
    return _group(
        NPC_GG_FEATURES_TITLE,
        "green",
        [Block(type="text", markdown=paragraph(""))],
    )


def is_npc_gg_features_section(block: Block | None) -> bool:
    if block is None:
        return False
    return str(block.title or "").strip().casefold() == NPC_GG_FEATURES_TITLE.casefold()


def npc_schedule_needs_table_upgrade(schedule: Block) -> bool:
    """True when Розклад still uses legacy slot widgets instead of the fixed table."""
    if is_npc_gg_features_section(schedule):
        return False
    for child in schedule.children or []:
        if child.type == "table":
            return False
        if child.type == "dropdown" and str(child.title or "").strip().casefold() == "слот":
            return True
    return not any(c.type == "table" for c in (schedule.children or []))


def _quest_link_block(quest_id: str, title: str, rel_path: str) -> Block:
    """Legacy clickable quest row (kept for old canvases / click handler)."""
    qid = html.escape(quest_id or "")
    label = html.escape(title or quest_id or "Квест")
    rel = html.escape(rel_path or "")
    body = (
        f'<span class="qb-quest-link" contenteditable="false" '
        f'data-quest-id="{qid}" data-quest-path="{rel}">{label}</span>'
    )
    return Block(type="text", markdown=paragraph(body))


def _quest_embed_group(
    quest_id: str,
    title: str,
    rel_path: str,
    children: list[Block] | None = None,
    *,
    open: bool = False,
) -> Block:
    """Inline quest dropdown on the NPC home «Квести» strip."""
    qid = str(quest_id or "").strip()
    return Block(
        type="dropdown",
        title=str(title or qid or "Квест").strip() or "Квест",
        open=bool(open),
        color=FG["orange"],
        caption=qid,
        path=str(rel_path or "").replace("\\", "/"),
        children=list(children or []),
    )


def _npc_quests_section(quest_blocks: list[Block] | None = None) -> Block:
    kids = list(quest_blocks or [])
    if not kids:
        kids = [
            Block(
                type="text",
                markdown=paragraph("Немає квестів — натисни «+ квест» у дереві NPC."),
            )
        ]
    return _group(NPC_QUESTS_TITLE, "orange", kids)


def _npc_events_section(event_blocks: list[Block] | None = None) -> Block:
    kids = list(event_blocks or [])
    if not kids:
        kids = [
            Block(
                type="text",
                markdown=paragraph("Немає івентів — додай блоки сюди."),
            )
        ]
    return _group(NPC_EVENTS_TITLE, "purple", kids)


def _npc_item_info_section(item_blocks: list[Block] | None = None) -> Block:
    """Empty notes strip under Івенти (GG / optional item_info.json)."""
    kids = list(item_blocks or [])
    if not kids:
        kids = [Block(type="text", markdown=paragraph(""))]
    return _group(NPC_ITEM_INFO_TITLE, "blue", kids)


def npc_home_document(
    *,
    owner: str = "",
    quest_blocks: list[Block] | None = None,
    event_blocks: list[Block] | None = None,
    with_item_info: bool = False,
) -> Document:
    """Composite canvas: card + schedule + quests + events (+ optional item info)."""
    name = str(owner or "").strip()
    card = _npc_card_section(owner=name)
    schedule = _npc_schedule_section(owner=name)
    quests = _npc_quests_section(quest_blocks)
    events = _npc_events_section(event_blocks)
    card.open = False
    schedule.open = False
    quests.open = False
    events.open = False
    blocks = [card, schedule, quests, events]
    if with_item_info:
        items = _npc_item_info_section()
        items.open = False
        blocks.append(items)
    return Document(title=name, blocks=blocks)


def _time_controls() -> Block:
    """Час: кнопка → стрічка 10…60 / … (своє) + суфікс хв (тривалість кроку)."""
    head = f'<span style="color:{FG["orange"]};"><b>Час:</b></span> '
    ctl = '<span class="qb-time-ctl" contenteditable="false" data-value=""></span>'
    unit = '<span class="qb-time-unit" contenteditable="false">хв</span>'
    return Block(type="text", markdown=paragraph(f"{head}{ctl}{unit}"))


def _launch_hours_controls() -> Block:
    """Години запуска: дві комірки цифр з двокрапкою (ГГ:ХХ)."""
    head = f'<span style="color:{FG["orange"]};"><b>Години запуска:</b></span> '
    ctl = (
        '<span class="qb-launch-hours" contenteditable="false" '
        'data-h="" data-m=""></span>'
    )
    return Block(type="text", markdown=paragraph(f"{head}{ctl}"))


# Catalog for the «+» picker (key → label). Item is special (name field).
_STAT_CATALOG = (
    ("energy", "Енергія"),
    ("lust", "Хтивість"),
    ("relationship", "Відносини"),
    ("behavior", "Поведінка"),
    ("arousal", "Збудження"),
    ("money", "Гроші"),
    ("item", "item"),
)


def _stat_unit(
    key: str,
    label: str,
    *,
    bag: str = "owner",
    rename: bool = False,
    op: str = "+",
) -> str:
    """One inline parameter: pink label + value cell (± before number)."""
    pink = FG["pink"]
    sign = "-" if op == "-" else "+"
    text = label if label.endswith(":") else f"{label}:"
    if rename:
        name = (
            f'<span class="qb-stat-label" contenteditable="true" '
            f'spellcheck="false" style="color:{pink};">{html.escape(text)}</span>'
        )
    else:
        name = (
            f'<span class="qb-stat-label" style="color:{pink};">'
            f"<b>{html.escape(text)}</b></span>"
        )
    if key == "item":
        ctl = (
            f'<span class="qb-stat-ctl qb-stat-item-ctl" contenteditable="false" '
            f'data-stat="item" data-bag="{html.escape(bag)}" data-item=""></span>'
        )
    else:
        ctl = (
            f'<span class="qb-stat-ctl" contenteditable="false" '
            f'data-stat="{html.escape(key)}" data-bag="{html.escape(bag)}" '
            f'data-op="{sign}" data-a="" data-item=""></span>'
        )
    return (
        f'<span class="qb-stat-unit" contenteditable="false" '
        f'data-stat-key="{html.escape(key)}">{name}{ctl}</span>'
    )


def _stats_interactive(*, owner: str = "") -> Block:
    """Стати (Alex): + defaults · Owner/NPC: + defaults — add more via + menus."""
    pink = FG["pink"]
    gap = "\u00a0\u00a0"
    owner_label = html.escape(str(owner or "").strip() or "Owner")
    alex_units = _stat_unit("energy", "Енергія", bag="alex", op="-")
    owner_units = gap.join(
        (
            _stat_unit("relationship", "Відносини", bag="owner"),
            _stat_unit("behavior", "Поведінка", bag="owner"),
        )
    )
    head = f'<span style="color:#ffffff;"><b>Стати</b></span> '
    # Exactly one space after «)» then +, then «:» and the units.
    alex = (
        f'(<span class="qb-person-name" style="color:{pink};"><b>Alex</b></span>)'
        f' <span class="qb-stat-add" contenteditable="false" data-bag="alex"></span>:'
        f'{gap}<span class="qb-stat-bag" data-bag="alex">{alex_units}</span>'
    )
    owner_part = (
        f'{gap}(<span class="qb-stat-bag-label" style="color:{pink};"><b>{owner_label}</b></span>)'
        f' <span class="qb-stat-add" contenteditable="false" data-bag="owner"></span>:'
        f'{gap}<span class="qb-stat-bag" data-bag="owner">{owner_units}</span>'
    )
    return Block(type="text", markdown=paragraph(head + alex + owner_part), soft_enter=True)


def _blank_action() -> Block:
    """Empty game screen: tap target chip + dialog + buttons."""
    return Block(
        type="dropdown",
        title="Дія: tap on -> **Кнопка** (коментар)",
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
            _time_controls(),
            _teleport_control("college.hall"),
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
            _place_control("college.director"),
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


def _quest_template(*, owner: str = "") -> Block:
    """Blank quest scaffold with interactive when/stats controls."""
    owner_name = str(owner or "").strip()
    owner_row = (
        _labeled_value(None, "owner:", owner_name)
        if owner_name
        else _labeled(None, "owner:")
    )
    start = _group(
        "Старт",
        "yellow",
        [
            owner_row,
            _place_control(),
            _labeled(None, "Передумова:"),
            _labeled("red", "Параметри:"),
            _when_controls(),
            _when_clock_controls(),
        ],
    )
    end = _group(
        "Кінець кроку",
        "red",
        [
            _stats_interactive(owner=owner_name),
            _time_controls(),
            _teleport_control(),
            _labeled(None, "Сейв:"),
        ],
    )
    return _group(
        "Крок_01",
        "orange",
        [
            start,
            _blank_action(),
            _blank_action(),
            end,
        ],
    )


def make_block(kind: str, *, owner: str = "") -> Block:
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
            children=[
                Block(type="column", children=[Block(type="text", markdown="")]),
                Block(type="column", children=[Block(type="text", markdown="")]),
            ],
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
    if kind == "banner":
        return Block(
            type="banner",
            children=[
                Block(type="text", markdown=paragraph("Текст банера")),
                Block(
                    type="text",
                    markdown=paragraph(
                        f'<span style="color:{FG["blue"]};"><b>Кнопка:</b></span> **Кнопка**'
                    ),
                ),
            ],
        )
    if kind == "q_quest_template":
        return _quest_template(owner=owner)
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
                _place_control(),
                _labeled("blue", "Start trigger:"),
                _labeled("yellow", "Entry conditions:"),
                _labeled("green", "Коли:"),
                _time_controls(),
                _variables_block(),
            ],
        )
    if kind == "q_step_next":
        return _group(
            "Крок_0...",
            "orange",
            [
                _place_control(),
                _labeled(None, "Передумова:"),
                _labeled("green", "Коли:"),
                _time_controls(),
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
        owner_name = str(owner or "").strip()
        if owner_name:
            return _labeled_value(None, "owner:", owner_name)
        return _labeled(None, "owner:")
    if kind == "q_id":
        return _labeled(None, "id:")
    if kind == "q_where":
        return _labeled("yellow", "Де:")
    if kind == "q_place":
        return _place_control()
    if kind == "q_who":
        return _labeled("purple", "Кого клікаємо:")
    if kind == "q_when":
        return _when_controls()
    if kind == "q_when_time":
        return _when_clock_controls()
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
    if kind == "q_info":
        return _labeled(None, "Доп. інфо:", soft=True)
    if kind == "q_end":
        # Not a separate game screen — fields land on the previous action's last button (end: true).
        return _group(
            "Кінець кроку",
            "red",
            [
                _stats_interactive(owner=owner),
                _time_controls(),
                _teleport_control(),
                _labeled(None, "Сейв:"),
            ],
        )
    if kind == "q_time":
        return _time_controls()
    if kind == "q_launch_hours":
        return _launch_hours_controls()
    if kind == "q_stats":
        return _stats_interactive(owner=owner)
    if kind == "q_teleport":
        return _teleport_control()
    if kind == "q_save":
        return _labeled(None, "Сейв:")
    if kind == "npc_card":
        return _npc_card_section(owner=owner)
    if kind == "schedule_slot":
        return _schedule_slot()
    if kind == "npc_home":
        return npc_home_document(owner=owner).blocks[0]
    # NPC card field rows (palette «Картка NPC») — highlighting matches Cherie.
    if kind == "npc_name":
        owner_name = str(owner or "").strip()
        if owner_name:
            return _labeled_value("red", "Ім'я:", owner_name)
        return _labeled("red", "Ім'я:")
    if kind == "npc_activity":
        # Was «Хтивість» on Cherie — pink range row.
        return _npc_stat_range_row("Активність", "0 – 1000", "100")
    if kind == "npc_relationship":
        return _npc_stat_range_row("Відносини", "−300 – +1000", "+100")
    if kind == "npc_behavior":
        return _npc_stat_range_row("Поведінка", "0 – 1000", "+0")
    if kind == "npc_arousal":
        return _npc_stat_range_row(
            "Збудження",
            "0 – +100",
            "0",
            note="при відносинах >850 кожну годину +5",
        )
    if kind == "npc_occupation":
        return _labeled("purple", "Діяльність у грі:")
    if kind == "npc_age":
        return _labeled("blue", "Вік:")
    if kind == "npc_gender":
        return _labeled("pink", "Стать:")
    if kind == "npc_address":
        return _npc_home_place_controls()
    if kind == "npc_items":
        return _npc_items_group()
    if kind == "npc_in_game":
        return _labeled("brown", "Статус у грі:")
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

