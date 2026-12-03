"""Small HTML snippets for colored quest lines. No Qt."""

from __future__ import annotations

import html
import re

from quest_builder.colors import FG

_TAG = re.compile(r"<(?:p|span|b|i|em|strong|code|br|u|s|a)\b", re.IGNORECASE)
# A button is two asterisks, a label, two asterisks, on one line of one block.
BUTTON_RE = re.compile(r"\*\*([^*\n]+?)\*\*")
_SPLIT_TAGS = re.compile(r"(<[^>]*>)")
_BLOCK_BREAK = re.compile(
    r"^</(?:p|div|li|h[1-6]|tr|blockquote)>$|^<(?:p|div|li|h[1-6]|br|tr|blockquote)\b",
    re.IGNORECASE,
)


def button_spans(line: str):
    """Complete `**label**` pairs inside one line. Empty labels are not buttons."""
    for match in BUTTON_RE.finditer(line or ""):
        label = match.group(1).strip()
        if label:
            yield match.start(), match.end(), label


def paint_button_html(text: str) -> str:
    """Turn `**label**` into a gray button, including when color tags sit between the stars."""
    if "**" not in (text or ""):
        return text or ""
    parts = _SPLIT_TAGS.split(text)
    tokens = [("tag" if part.startswith("<") else "text", part) for part in parts]
    groups: list[list[tuple[str, str]]] = [[]]
    for kind, value in tokens:
        if kind == "tag" and _BLOCK_BREAK.match(value):
            groups.append([("tag", value)])
            groups.append([])
        else:
            groups[-1].append((kind, value))
    return "".join(_paint_group(group) for group in groups)


def _paint_group(tokens: list[tuple[str, str]]) -> str:
    positions: list[tuple[int, int]] = []
    chars: list[str] = []
    for index, (kind, value) in enumerate(tokens):
        if kind != "text":
            continue
        for offset, char in enumerate(value):
            positions.append((index, offset))
            chars.append(char)
    spans = list(button_spans("".join(chars)))
    if not spans:
        return "".join(value for _kind, value in tokens)
    texts = {index: value for index, (kind, value) in enumerate(tokens) if kind == "text"}
    drop: set[int] = set()
    for start, end, label in reversed(spans):
        button = f'<span class="quest-button">{label}</span>'
        first_index, first_offset = positions[start]
        last_index, last_offset = positions[end - 1]
        if first_index == last_index:
            chunk = texts[first_index]
            texts[first_index] = chunk[:first_offset] + button + chunk[last_offset + 1 :]
            continue
        texts[first_index] = texts[first_index][:first_offset] + button
        texts[last_index] = texts[last_index][last_offset + 1 :]
        for index in range(first_index + 1, last_index):
            if tokens[index][0] == "text":
                texts[index] = ""
            else:
                drop.add(index)
    pieces = []
    for index, (kind, value) in enumerate(tokens):
        if index in drop:
            continue
        pieces.append(texts[index] if kind == "text" else value)
    return "".join(pieces)


def is_markup(text: str) -> bool:
    return bool(_TAG.search(text or ""))


def colored(name: str, text: str, bold: bool = False) -> str:
    body = f"<b>{text}</b>" if bold else text
    return f'<span style="color:{FG[name]};">{body}</span>'


def code(text: str, name: str | None = None) -> str:
    if name:
        return f'<code style="color:{FG[name]};">{html.escape(text)}</code>'
    return f"<code>{html.escape(text)}</code>"


def paragraph(*parts: str) -> str:
    return "<p>" + "".join(parts) + "</p>"
