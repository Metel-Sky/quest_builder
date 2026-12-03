"""Pack a quest folder: page, markdown, and copies of every image and video."""

from __future__ import annotations

from dataclasses import dataclass
import html
import json
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile
import time
from typing import Callable, Optional

from quest_builder.markup import is_markup, paint_button_html
from quest_builder.models import Block, Document, ListNode, kind_of
from quest_builder.thumbs import PREVIEW_W, cache_file, extract_video_frame

Progress = Optional[Callable[[str], None]]

_INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {"CON", "PRN", "AUX", "NUL"}
_RESERVED.update(f"COM{i}" for i in range(1, 10))
_RESERVED.update(f"LPT{i}" for i in range(1, 10))


def _clear_readonly(path: Path) -> None:
    """Drop Windows read-only bits so Drive-synced trees can be replaced."""
    try:
        mode = path.stat().st_mode
        if not (mode & stat.S_IWRITE):
            os.chmod(path, mode | stat.S_IWRITE)
    except OSError:
        pass


def _rmtree_retry_entry(func, path, _exc=None) -> None:  # noqa: ANN001
    target = Path(path)
    _clear_readonly(target)
    try:
        func(path)
    except OSError:
        pass


def _access_denied_hint(path: Path | str) -> str:
    return (
        f"Немає доступу до «{path}» (часто Google Drive або відкрита папка в Провіднику). "
        "Закрий цю папку / дочекайся кінця синку і спробуй знову, "
        "або збережи квест у звичайну локальну теку."
    )


def _rename_aside(path: Path) -> Path | None:
    """Move a locked file/folder out of the way. Returns trash path or None."""
    path = Path(path)
    if not path.exists():
        return None
    for i in range(6):
        trash = path.with_name(f"{path.name}.__old__{int(time.time())}_{i}")
        try:
            _clear_readonly(path)
            path.rename(trash)
            return trash
        except OSError:
            time.sleep(0.12 + i * 0.08)
    return None


def remove_tree_resilient(path: Path | str, *, attempts: int = 8) -> None:
    """Delete a folder even when Google Drive / Explorer briefly locks files.

    Retries after clearing read-only flags. If still blocked, renames the tree
    (or locked child dirs like ``previews``) aside so the new export can proceed.
    """
    target = Path(path)
    if not target.exists():
        return
    last_error: OSError | None = None
    for attempt in range(max(1, attempts)):
        try:
            # First shove aside stubborn child dirs (Drive often locks previews/).
            if target.is_dir():
                for child in list(target.iterdir()):
                    if child.is_dir():
                        try:
                            for root, dirs, files in os.walk(child):
                                for name in files + dirs:
                                    _clear_readonly(Path(root) / name)
                            _clear_readonly(child)
                            shutil.rmtree(child, ignore_errors=True)
                        except OSError:
                            pass
                        if child.exists():
                            _rename_aside(child)
            for root, dirs, files in os.walk(target):
                for name in files + dirs:
                    _clear_readonly(Path(root) / name)
            _clear_readonly(target)
            try:
                shutil.rmtree(target, onexc=_rmtree_retry_entry)
            except TypeError:
                # Older Python: onerror instead of onexc.
                shutil.rmtree(target, onerror=_rmtree_retry_entry)
            if not target.exists():
                return
        except OSError as exc:
            last_error = exc
        time.sleep(0.2 + attempt * 0.15)

    # Last resort: move the locked tree out of the way.
    if _rename_aside(target) is not None:
        return
    message = _access_denied_hint(target)
    if last_error is not None:
        raise OSError(message) from last_error
    raise OSError(message)


def _copy_file_resilient(src: Path, dest: Path, *, attempts: int = 6) -> None:
    """Overwrite ``dest`` even when the previous file is briefly locked."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    last_error: OSError | None = None
    for attempt in range(max(1, attempts)):
        tmp = dest.with_name(f"{dest.name}.__tmp__{os.getpid()}_{attempt}")
        try:
            if dest.exists():
                _clear_readonly(dest)
                try:
                    dest.unlink()
                except OSError:
                    pass
            shutil.copy2(src, tmp)
            try:
                os.replace(str(tmp), str(dest))
            except OSError:
                shutil.copyfile(tmp, dest)
                try:
                    tmp.unlink()
                except OSError:
                    pass
            return
        except OSError as exc:
            last_error = exc
            try:
                if tmp.exists():
                    tmp.unlink()
            except OSError:
                pass
            if dest.exists() and attempt == attempts - 2:
                _rename_aside(dest)
            time.sleep(0.15 + attempt * 0.1)
    raise OSError(_access_denied_hint(dest)) from last_error


def merge_tree(source: Path | str, destination: Path | str) -> None:
    """Copy ``source`` onto ``destination`` file-by-file (safe under Drive locks)."""
    source = Path(source)
    destination = Path(destination)
    if not source.is_dir():
        raise OSError(f"Немає папки: {source}")
    try:
        destination.mkdir(parents=True, exist_ok=True)
    except OSError:
        if destination.exists() and _rename_aside(destination) is None:
            raise OSError(_access_denied_hint(destination)) from None
        destination.mkdir(parents=True, exist_ok=True)

    for src_root, _dirs, files in os.walk(source):
        rel = Path(src_root).relative_to(source)
        dest_root = destination if str(rel) == "." else destination / rel
        if not dest_root.exists():
            try:
                dest_root.mkdir(parents=True, exist_ok=True)
            except OSError:
                if dest_root.exists() and _rename_aside(dest_root) is None:
                    raise OSError(_access_denied_hint(dest_root)) from None
                dest_root.mkdir(parents=True, exist_ok=True)
        elif not dest_root.is_dir():
            if _rename_aside(dest_root) is None:
                raise OSError(_access_denied_hint(dest_root))
            dest_root.mkdir(parents=True, exist_ok=True)
        for name in files:
            _copy_file_resilient(Path(src_root) / name, dest_root / name)


def replace_tree(source: Path | str, destination: Path | str) -> None:
    """Replace ``destination`` with ``source``, resilient to locked files."""
    source = Path(source)
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)

    # Fast path: clear old tree and move staging in place.
    try:
        if destination.exists():
            remove_tree_resilient(destination)
        shutil.move(str(source), str(destination))
        return
    except OSError:
        pass

    # Drive / Explorer often keeps media/previews locked — overlay instead.
    try:
        merge_tree(source, destination)
    except OSError as exc:
        raise OSError(_access_denied_hint(destination)) from exc
    try:
        remove_tree_resilient(source)
    except OSError:
        shutil.rmtree(source, ignore_errors=True)


@dataclass
class MediaRef:
    kind: str
    source: str
    name: str
    rel: str = ""
    preview_rel: str = ""
    missing: bool = False


def safe_folder_name(title: str) -> str:
    name = _INVALID.sub(" ", title).strip(" .")
    name = re.sub(r"\s+", " ", name)
    name = name[:80].strip(" .")
    if not name:
        name = "Квест"
    if name.upper() in _RESERVED:
        name = name + "_"
    return name


def safe_file_name(name: str) -> str:
    base = _INVALID.sub("_", Path(name).name).strip(" .")
    base = base[:120].strip(" .")
    return base or "file"


def _allocate(filename: str, taken: set[str]) -> str:
    filename = safe_file_name(filename)
    if filename not in taken:
        taken.add(filename)
        return filename
    stem = Path(filename).stem
    suffix = Path(filename).suffix
    number = 2
    while True:
        candidate = f"{stem}_{number}{suffix}"
        if candidate not in taken:
            taken.add(candidate)
            return candidate
        number += 1


def _name_key(name: str) -> str:
    """Deduplicate media by file name only (ignore folder / drive)."""
    return Path(name).name.casefold()


def _say(progress: Progress, message: str) -> None:
    if progress is not None:
        progress(message)


def _button_text(text: str) -> str:
    return paint_button_html(html.escape(text, quote=False))


def _clean_buttons(text: str) -> str:
    """`**  Піти  **` is the same button as `**Піти**`."""

    def repl(match: re.Match) -> str:
        label = re.sub(r"\s+", " ", match.group(1)).strip()
        if not label:
            return match.group(0)
        return f"**{label}**"

    return re.sub(r"\*\*([^*\n]+?)\*\*", repl, text)


def _dialog_text(stored: str) -> str:
    """One dialog block: real line breaks, apostrophes, buttons without side spaces."""
    text = html.unescape(stored or "")
    text = text.replace("\u2028", "\n").replace("\u2029", "\n")
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</p>\s*<p\b[^>]*>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<span\b[^>]*>\s*</span>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", text)
    text = _clean_buttons(text)
    lines = [re.sub(r"[ \t]{2,}", " ", line).rstrip() for line in text.split("\n")]
    return "\n".join(lines).strip()


def _tidy_text(stored: str) -> str:
    text = html.unescape(stored or "")
    text = re.sub(r"<span\b[^>]*>\s*</span>", " ", text, flags=re.IGNORECASE)
    text = _clean_buttons(text)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def _button_title(title: str, color: str) -> str:
    body = _button_text(title.strip() or "Список")
    if color:
        return f'<span style="color:{html.escape(color, quote=True)};">{body}</span>'
    return body


def _list_empty(items: list[ListNode]) -> bool:
    return all(
        not item.text.strip() and not item.blocks and _list_empty(item.children)
        for item in items
    )


def _inline_md(text: str) -> str:
    escaped = html.escape(text, quote=False)
    escaped = paint_button_html(escaped)
    escaped = re.sub(r"(?<!\*)\*(.+?)\*(?!\*)", r"<em>\1</em>", escaped)
    return escaped


def _md_to_html(markdown: str) -> str:
    text = markdown.replace("\r\n", "\n").strip()
    if not text:
        return ""
    if is_markup(text):
        return paint_button_html(text)
    parts = []
    for paragraph in re.split(r"\n\s*\n", text):
        lines = [line.strip() for line in paragraph.split("\n")]
        lines = [line for line in lines if line]
        if not lines:
            continue
        # A single newline inside a paragraph is a line the author broke on purpose.
        body = "<br>".join(_inline_md(line) for line in lines)
        parts.append(f"<p>{body}</p>")
    return "\n".join(parts)


def _list_md(
    items: list[ListNode],
    ordered: bool,
    depth: int,
    todo: bool = False,
    refs: dict | None = None,
) -> str:
    lines: list[str] = []
    number = 1
    pad = "  " * (depth + 1)
    for item in items:
        empty = not item.text.strip() and not item.blocks and _list_empty(item.children)
        if empty:
            continue
        if todo:
            mark = "x" if item.checked else " "
            prefix = f"- [{mark}]"
        else:
            prefix = f"{number}." if ordered else "-"
        number += 1
        indent = "  " * depth
        if is_markup(item.text):
            lines.append(f"{indent}{prefix} {item.text.strip()}")
        else:
            chunks = (item.text or "").splitlines() or [""]
            lines.append(f"{indent}{prefix} {chunks[0]}")
            continuation = " " * (len(indent) + len(prefix) + 1)
            for extra in chunks[1:]:
                lines.append(f"{continuation}{extra}")
        nested = _list_md(item.children, ordered, depth + 1, todo, refs)
        if nested:
            lines.append(nested)
        if item.blocks:
            body = _blocks_md(item.blocks, refs or {}).strip()
            if body:
                lines.extend(f"{pad}{line}" if line else "" for line in body.splitlines())
    return "\n".join(lines)


def _list_html(
    items: list[ListNode],
    ordered: bool,
    todo: bool = False,
    refs: dict | None = None,
) -> str:
    tag = "ul" if todo or not ordered else "ol"
    rows = []
    for item in items:
        if not item.text.strip() and not item.blocks and _list_empty(item.children):
            continue
        if is_markup(item.text):
            body = paint_button_html(item.text.strip())
        else:
            chunks = (item.text or "").splitlines() or [""]
            body = "<br>".join(_inline_md(chunk) for chunk in chunks)
        if todo:
            mark = " checked" if item.checked else ""
            body = f"<input type='checkbox' disabled{mark}> {body}"
        nested = _list_html(item.children, ordered, todo, refs) if item.children else ""
        extra = _blocks_html(item.blocks, refs or {}) if item.blocks else ""
        rows.append(f"<li>{body}{nested}{extra}</li>")
    if not rows:
        return ""
    return f"<{tag}>{''.join(rows)}</{tag}>"


def _column_children(block: Block) -> list[Block]:
    columns = [child for child in block.children if child.type == "column"]
    if len(columns) >= 2:
        return columns[:2]
    if columns:
        return columns
    return [Block(type="column", children=list(block.children)), Block(type="column")]


def _columns_md(block: Block, refs: dict[str, MediaRef]) -> str:
    parts = []
    for column in _column_children(block):
        body = _blocks_md(column.children, refs).strip()
        parts.append(body)
    if not any(parts):
        return ""
    cells = "".join(f"<div>{part}</div>" for part in parts)
    return f"<div class='cols'>{cells}</div>"


def _local_path(path: str, refs: dict[str, MediaRef]) -> str:
    ref = refs.get(path)
    if ref is not None and ref.rel and not ref.missing:
        return ref.rel
    return path


def _rewritten(text: str, refs: dict[str, MediaRef]) -> str:
    if not text or not refs:
        return text
    for source in sorted(refs, key=len, reverse=True):
        ref = refs[source]
        if not source or ref.missing or not ref.rel or source == ref.rel:
            continue
        text = text.replace(source, ref.rel)
        escaped = html.escape(source)
        if escaped != source:
            text = text.replace(escaped, html.escape(ref.rel))
        quoted = html.escape(source, quote=True)
        if quoted not in (source, escaped):
            text = text.replace(quoted, html.escape(ref.rel, quote=True))
    return text


def _local_tree(node, refs: dict[str, MediaRef]) -> None:
    if isinstance(node, dict):
        for key, value in list(node.items()):
            if isinstance(value, str):
                node[key] = _local_path(value, refs) if key == "path" else _rewritten(value, refs)
            else:
                _local_tree(value, refs)
    elif isinstance(node, list):
        for item in node:
            _local_tree(item, refs)


def _block_md(block: Block, refs: dict[str, MediaRef]) -> str:
    if block.type == "heading":
        if not block.text.strip():
            return ""
        level = min(max(block.level, 1), 4) + 1
        if block.color:
            return (
                f'<h{level} style="color:{html.escape(block.color, quote=True)}">'
                f"{_button_text(block.text.strip())}</h{level}>"
            )
        shown = block.text.strip()
        if "**" in shown:
            shown = _button_text(shown)
        return f"{'#' * level} {shown}"
    if block.type == "text":
        stored = block.markdown.strip()
        if not stored:
            return ""
        split = stored.lower().count("<p") > 1 or "<br" in stored.lower() or "\u2028" in stored
        if block.soft_enter or split or "&#" in stored:
            return _dialog_text(stored)
        return _tidy_text(stored)
    if block.type in ("list", "todo"):
        if _list_empty(block.items):
            return ""
        return _list_md(block.items, block.ordered, 0, block.type == "todo", refs)
    if block.type == "code":
        if not block.text.strip():
            return ""
        return f"```\n{block.text.rstrip()}\n```"
    if block.type == "columns":
        return _columns_md(block, refs)
    if block.type == "dropdown":
        title = _button_title(_tidy_text(block.title), block.color)
        parts = []
        if block.markdown.strip():
            parts.append(block.markdown.strip())
        nested = _blocks_md(block.children, refs).strip()
        if nested:
            parts.append(nested)
        body = "\n\n".join(parts)
        if not block.foldable:
            return f"{title}\n\n{body}".strip()
        return f"<details open>\n<summary>{title}</summary>\n\n{body}\n\n</details>"
    if block.type == "divider":
        return "---"
    if block.type in ("image", "video"):
        return _media_md(block, refs)
    if block.type == "launch":
        return _launch_md(block, refs)
    return ""


def _as_media(block: Block) -> Block:
    if block.type in ("image", "video"):
        return block
    return Block(
        type=kind_of(block.path) or "image",
        id=block.id,
        path=block.path,
        caption=block.caption,
        media_width=block.media_width,
    )


def _launch_md(block: Block, refs: dict[str, MediaRef]) -> str:
    head = "**Запуск медіа:**"
    if block.path:
        head += f" `{_local_path(block.path, refs)}`"
    body = _media_md(_as_media(block), refs) if block.path else ""
    return "\n\n".join(part for part in (head, body) if part)


def _media_md(block: Block, refs: dict[str, MediaRef]) -> str:
    if not block.path and not block.caption.strip():
        return ""
    lines = []
    if block.caption.strip():
        lines.append(block.caption.strip())
    ref = refs.get(block.path)
    if ref is None or ref.missing or not ref.rel:
        shown = block.path or "файл не обрано"
        lines.append(f"**Файл не знайдено:** `{shown}`")
        return "\n\n".join(lines)
    if block.type == "image":
        alt = (block.caption.strip() or ref.name).replace("[", "").replace("]", "")
        lines.append(f"![{alt}]({ref.rel})")
    else:
        lines.append(f"**Відео:** [{ref.name}]({ref.rel})")
        if ref.preview_rel:
            lines.append(f"![{ref.name}]({ref.preview_rel})")
        else:
            lines.append("_(перший кадр зняти не вдалося, нижче лише посилання на файл)_")
    return "\n\n".join(lines)


def _blocks_md(blocks: list[Block], refs: dict[str, MediaRef]) -> str:
    parts = [part for part in (_block_md(block, refs) for block in blocks) if part]
    return "\n\n".join(parts)


def render_markdown(doc: Document, refs: dict[str, MediaRef]) -> str:
    title = doc.title.strip() or "Квест"
    body = _blocks_md(doc.blocks, refs).strip()
    if body:
        return f"# {title}\n\n{body}\n"
    return f"# {title}\n"


def _launch_html(block: Block, refs: dict[str, MediaRef]) -> str:
    shown = html.escape(_local_path(block.path, refs)) if block.path else ""
    path = f" <code>{shown}</code>" if shown else ""
    head = f"<p><b>Запуск медіа:</b>{path}</p>"
    body = _media_html(_as_media(block), refs) if block.path else ""
    return head + body


def _media_html(block: Block, refs: dict[str, MediaRef]) -> str:
    if not block.path and not block.caption.strip():
        return ""
    caption = f"<figcaption>{html.escape(block.caption.strip())}</figcaption>" if block.caption.strip() else ""
    ref = refs.get(block.path)
    if ref is None or ref.missing or not ref.rel:
        shown = html.escape(block.path or "файл не обрано")
        return f"<figure>{caption}<p class='missing'>Файл не знайдено: <code>{shown}</code></p></figure>"
    link = html.escape(ref.rel, quote=True)
    name = html.escape(ref.name)
    width = f' style="width:{int(block.media_width)}px"' if block.media_width else ""
    if block.type == "image":
        alt = html.escape(block.caption.strip() or ref.name, quote=True)
        return (
            f"<figure>{caption}"
            f"<img src=\"{link}\" alt=\"{alt}\"{width}>"
            f"<p class='path'><a href=\"{link}\">{name}</a></p>"
            f"</figure>"
        )
    if ref.preview_rel:
        preview = html.escape(ref.preview_rel, quote=True)
        shot = (
            f"<div class='shot'><img src=\"{preview}\" alt=\"{name}\"{width}>"
            f"<span class='badge' aria-hidden='true'></span></div>"
        )
    else:
        shot = "<div class='shot shot-empty'>Немає кадру</div>"
    return (
        f"<figure class='video'>{caption}{shot}"
        f"<p class='path'><a href=\"{link}\">{name}</a></p>"
        f"</figure>"
    )


def _block_html(block: Block, refs: dict[str, MediaRef]) -> str:
    if block.type == "heading":
        if not block.text.strip():
            return ""
        level = min(max(block.level, 1), 4) + 1
        style = f' style="color:{html.escape(block.color, quote=True)}"' if block.color else ""
        return f"<h{level}{style}>{_button_text(block.text.strip())}</h{level}>"
    if block.type == "text":
        return _md_to_html(block.markdown)
    if block.type in ("list", "todo"):
        return _list_html(block.items, block.ordered, block.type == "todo", refs)
    if block.type == "code":
        if not block.text.strip():
            return ""
        return f"<pre><code>{_button_text(block.text.rstrip())}</code></pre>"
    if block.type == "columns":
        cells = []
        for column in _column_children(block):
            cells.append(f"<div>{_blocks_html(column.children, refs)}</div>")
        if not any(cell != "<div></div>" for cell in cells):
            return ""
        return f"<div class='cols'>{''.join(cells)}</div>"
    if block.type == "dropdown":
        title = _button_title(_tidy_text(block.title), block.color)
        parts = []
        if block.markdown.strip():
            parts.append(_md_to_html(block.markdown))
        nested = _blocks_html(block.children, refs)
        if nested:
            parts.append(nested)
        body = "\n".join(parts)
        if not block.foldable:
            return f"<p>{title}</p>{body}"
        return f"<details open><summary>{title}</summary><div class='drop'>{body}</div></details>"
    if block.type == "divider":
        return "<hr>"
    if block.type in ("image", "video"):
        return _media_html(block, refs)
    if block.type == "launch":
        return _launch_html(block, refs)
    return ""


def _blocks_html(blocks: list[Block], refs: dict[str, MediaRef]) -> str:
    return "\n".join(part for part in (_block_html(block, refs) for block in blocks) if part)


def render_html(doc: Document, refs: dict[str, MediaRef]) -> str:
    title = html.escape(doc.title.strip() or "Квест")
    body = _blocks_html(doc.blocks, refs)
    return f"""<!DOCTYPE html>
<html lang="uk">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="generator" content="QuestBuilder">
<title>{title}</title>
<style>
:root {{ color-scheme: dark; }}
* {{ box-sizing: border-box; }}
body {{
  margin: 0;
  background: #1b1b1d;
  color: #ececec;
  font: 18px/1.55 "Segoe UI", "Helvetica Neue", sans-serif;
}}
.page {{
  max-width: 920px;
  margin: 0 auto;
  padding: 40px 36px 88px;
}}
h1 {{ font-size: 34px; line-height: 1.2; font-weight: 700; margin: 0 0 22px; }}
h2 {{ font-size: 26px; line-height: 1.25; margin: 28px 0 8px; }}
h3 {{ font-size: 21px; line-height: 1.3; margin: 22px 0 8px; }}
h4 {{ font-size: 17px; margin: 18px 0 6px; }}
p {{ margin: 8px 0; }}
code {{
  font-family: Menlo, "Cascadia Mono", ui-monospace, monospace;
  background: #2a2b30;
  padding: 0 4px;
  border-radius: 4px;
}}
ul, ol {{ margin: 8px 0; padding-left: 1.35em; }}
li {{ margin: 4px 0; }}
li > ul, li > ol {{ margin: 4px 0; }}
hr {{ border: none; border-top: 1px solid #3a3a40; margin: 18px 0; }}
.cols {{ display: flex; gap: 18px; align-items: flex-start; }}
.cols > div {{ flex: 1; min-width: 0; }}
pre {{
  background: #141416;
  border-radius: 8px;
  padding: 12px 14px;
  overflow: auto;
}}
pre code {{ background: transparent; padding: 0; }}
img {{ max-width: 100%; height: auto; border-radius: 8px; display: block; }}
figure {{ margin: 14px 0 18px; }}
figcaption {{ margin-bottom: 8px; }}
.path {{ margin: 8px 0 0; }}
.path a, p.missing code, .path a:visited {{
  font-family: Consolas, "Cascadia Mono", ui-monospace, monospace;
  font-size: 12.5px;
  color: #b7d7a8;
  background: #141416;
  padding: 3px 6px;
  border-radius: 4px;
  text-decoration: none;
}}
.missing {{ color: #e0a0a0; }}
.shot {{ position: relative; display: inline-block; max-width: 100%; }}
.shot img {{ display: block; }}
.badge {{
  position: absolute;
  left: 50%;
  top: 50%;
  width: 58px;
  height: 58px;
  margin: -29px 0 0 -29px;
  border-radius: 50%;
  background: rgba(0, 0, 0, 0.45);
  border: 2px solid #fff;
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.35);
}}
.badge:after {{
  content: "";
  position: absolute;
  left: 23px;
  top: 16px;
  border-style: solid;
  border-width: 12px 0 12px 18px;
  border-color: transparent transparent transparent #fff;
}}
.shot-empty {{
  min-width: 240px;
  min-height: 120px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #2a2b30;
  color: #aaa;
  border-radius: 8px;
}}
details {{ margin: 12px 0; }}
summary {{ cursor: pointer; font-weight: 650; }}
.drop {{
  margin: 8px 0 4px;
  padding-left: 14px;
  border-left: 2px solid #3c3c44;
}}
a {{ color: #e0c56a; }}
.quest-button {{
  display: inline-block;
  background: #3a3b42;
  color: #f3f3f3;
  border: 1px solid #6e6e78;
  border-radius: 6px;
  padding: 1px 8px;
  line-height: 1.4;
}}
</style>
</head>
<body>
<main class="page">
<h1>{title}</h1>
{body}
</main>
</body>
</html>
"""


def _walk_items(items: list[ListNode]) -> list[Block]:
    found: list[Block] = []
    for item in items:
        found.extend(_walk(item.blocks))
        found.extend(_walk_items(item.children))
    return found


def _walk(blocks: list[Block]) -> list[Block]:
    found: list[Block] = []
    for block in blocks:
        if block.path and block.type in ("image", "video", "launch"):
            found.append(block)
        if block.children:
            found.extend(_walk(block.children))
        if block.type in ("list", "todo"):
            found.extend(_walk_items(block.items))
    return found


def bundle_project_media(doc: Document, project_dir: Path, media_base: str = "") -> int:
    """Copy every referenced media file into ``<project>/media/`` and rewrite paths.

    Matching is by **file name only**: ``D:\\…\\Alex.jpg`` and ``media/Alex.jpg``
    become the same link. Different names (``open_door.webm`` vs ``open_door_2.webm``)
    stay separate. Returns how many block paths were normalized.
    """
    from quest_builder.thumbs import resolve_media_path

    project_dir = Path(project_dir)
    media_root = project_dir / "media"
    media_root.mkdir(parents=True, exist_ok=True)
    # file name (casefold) → media/Name.ext already in the quest
    by_name: dict[str, str] = {}
    for existing in media_root.iterdir():
        if existing.is_file():
            by_name[_name_key(existing.name)] = f"media/{existing.name}"
    mapped: dict[str, str] = {}
    changed = 0
    for block in _walk(doc.blocks):
        original = (block.path or "").strip()
        if not original:
            continue
        if original in mapped:
            if block.path != mapped[original]:
                block.path = mapped[original]
                changed += 1
            continue
        nkey = _name_key(original)
        if nkey in by_name:
            rel = by_name[nkey]
            mapped[original] = rel
            if block.path != rel:
                block.path = rel
                changed += 1
            continue
        resolved = resolve_media_path(original, media_base)
        src = Path(resolved)
        if not src.is_file():
            continue
        nkey = _name_key(src.name)
        if nkey in by_name:
            rel = by_name[nkey]
            mapped[original] = rel
            if block.path != rel:
                block.path = rel
                changed += 1
            continue
        filename = safe_file_name(src.name)
        dest = media_root / filename
        try:
            if not dest.exists():
                shutil.copy2(src, dest)
        except OSError:
            continue
        rel = f"media/{dest.name}"
        by_name[_name_key(dest.name)] = rel
        mapped[original] = rel
        if block.path != rel:
            block.path = rel
            changed += 1
    return changed


def _collect(
    doc: Document,
    media_root: Path,
    progress: Progress,
    media_base: str = "",
) -> dict[str, MediaRef]:
    from quest_builder.thumbs import resolve_media_path

    previews = media_root / "previews"
    previews.mkdir(parents=True, exist_ok=True)
    refs: dict[str, MediaRef] = {}
    by_name: dict[str, MediaRef] = {}
    for block in _walk(doc.blocks):
        source = block.path
        if not source or source in refs:
            continue
        kind = block.type if block.type in ("image", "video") else (kind_of(source) or "image")
        nkey = _name_key(source)
        if nkey in by_name:
            prev = by_name[nkey]
            refs[source] = MediaRef(
                kind=kind,
                source=source,
                name=prev.name,
                rel=prev.rel,
                preview_rel=prev.preview_rel,
                missing=False,
            )
            continue
        resolved = resolve_media_path(source, media_base)
        src = Path(resolved)
        if not src.is_file():
            refs[source] = MediaRef(
                kind=kind,
                source=source,
                name=Path(source).name or "файл",
                missing=True,
            )
            continue
        nkey = _name_key(src.name)
        if nkey in by_name:
            prev = by_name[nkey]
            refs[source] = MediaRef(
                kind=kind,
                source=source,
                name=prev.name,
                rel=prev.rel,
                preview_rel=prev.preview_rel,
                missing=False,
            )
            continue
        filename = safe_file_name(src.name)
        dest = media_root / filename
        if dest.exists():
            _say(progress, f"Вже є {filename}")
        else:
            _say(progress, f"Копіюю {filename}")
            shutil.copy2(src, dest)
        preview_rel = ""
        if kind == "video":
            preview_name = filename + ".png"
            preview_dest = previews / preview_name
            _say(progress, f"Кадр {filename}")
            cached = None
            try:
                cached = cache_file(src)
            except OSError:
                cached = None
            ok = False
            if cached is not None and cached.is_file() and cached.stat().st_size > 0:
                shutil.copy2(cached, preview_dest)
                ok = True
            else:
                ok = extract_video_frame(src, preview_dest, PREVIEW_W)
                if ok and cached is not None:
                    try:
                        shutil.copy2(preview_dest, cached)
                    except OSError:
                        pass
            if ok and preview_dest.is_file():
                preview_rel = f"media/previews/{preview_name}"
        ref = MediaRef(
            kind=kind,
            source=source,
            name=filename,
            rel=f"media/{filename}",
            preview_rel=preview_rel,
            missing=False,
        )
        refs[source] = ref
        by_name[_name_key(filename)] = ref
    return refs


def assemble(
    doc: Document,
    parent: Path,
    progress: Progress = None,
    media_base: str = "",
) -> Path:
    """Create `<parent>/<quest name>/` with the page, markdown, and media copies."""
    parent = Path(parent)
    if not parent.is_dir():
        raise OSError(f"Немає папки: {parent}")
    folder_name = safe_folder_name(doc.title)
    destination = parent / folder_name
    _say(progress, "Збираю файли")
    staging = Path(tempfile.mkdtemp(prefix="questbuild_"))
    try:
        root = staging / "out"
        media = root / "media"
        media.mkdir(parents=True)
        # Resolve relative media/… against the open project, not the process cwd.
        refs = _collect(doc, media, progress, media_base)
        _say(progress, "Записую сторінку")
        packed = doc.to_dict()
        _local_tree(packed, refs)
        (root / "quest.md").write_text(_rewritten(render_markdown(doc, refs), refs), encoding="utf-8")
        (root / "quest.html").write_text(_rewritten(render_html(doc, refs), refs), encoding="utf-8")
        (root / "quest.json").write_text(
            json.dumps(packed, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        _say(progress, "Пишу quest.game.json")
        from quest_builder.export_game import export_game_quest

        game_payload = export_game_quest(doc)
        # Prefer assembled media basenames when the visual doc still has full paths.
        for step in game_payload.get("steps") or []:
            for key in ("image", "video"):
                value = step.get(key)
                if not value:
                    continue
                name = Path(value).name
                if name and (media / name).is_file():
                    step[key] = name
        (root / "quest.game.json").write_text(
            json.dumps(game_payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        destination.mkdir(parents=True, exist_ok=True)
        for name in ("quest.md", "quest.html", "quest.json", "quest.game.json"):
            target = destination / name
            if target.exists():
                try:
                    _clear_readonly(target)
                    target.unlink()
                except OSError:
                    # Overwrite in place if delete is locked.
                    pass
            try:
                shutil.move(str(root / name), str(target))
            except OSError:
                shutil.copy2(root / name, target)
                try:
                    (root / name).unlink()
                except OSError:
                    pass
        # Keep any media the user already put in the quest folder; only add/update
        # files needed for this assemble. Never wipe destination/media.
        dest_media = destination / "media"
        merge_tree(media, dest_media)
        shutil.rmtree(media, ignore_errors=True)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return destination
