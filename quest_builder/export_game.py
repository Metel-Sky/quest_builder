"""Flat game JSON export: one screen → one step, buttons as objects."""

from __future__ import annotations

from pathlib import Path
import re
import unicodedata

from quest_builder.export_quest import _dialog_text
from quest_builder.markup import BUTTON_RE
from quest_builder.models import Block, Document

_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")
_ID_INLINE = re.compile(r"(?i)\bid\s*[:=]\s*([a-z][a-z0-9_]*)")
_OWNER_INLINE = re.compile(r"(?i)\bowner\s*[:=]\s*([a-z][a-z0-9_]*)")
_IF_MARK = re.compile(r"⟨if\s*([^⟩]*?)⟩", re.IGNORECASE)
_TIME_RANGE = re.compile(
    r"(?P<from>\d{1,2}:\d{2})\s*[-–—]\s*(?P<to>\d{1,2}:\d{2})"
)
_NPC = re.compile(r"(?i)\b(?:npc|npcPresent|хто)\s*[:=]?\s*([a-z][a-z0-9_]*)")
_FLAG_PAIR = re.compile(r"([a-zA-Z_][a-zA-Z0-9_]*)\s*[:=]\s*(-?\d+|true|false)", re.I)
_MINUTES = re.compile(r"(\d+)\s*(?:хв|хвилин|min|minutes)?", re.I)

_STAT_MAP = {
    "енергія": "energy",
    "хтивість": "lust",
    "відносини": "relationship",
    "поведінка": "behavior",
    "збудження": "arousal",
    "гроші": "money",
    "money": "money",
}

_CYR = {
    "а": "a",
    "б": "b",
    "в": "v",
    "г": "h",
    "ґ": "g",
    "д": "d",
    "е": "e",
    "є": "ye",
    "ж": "zh",
    "з": "z",
    "и": "y",
    "і": "i",
    "ї": "yi",
    "й": "y",
    "к": "k",
    "л": "l",
    "м": "m",
    "н": "n",
    "о": "o",
    "п": "p",
    "р": "r",
    "с": "s",
    "т": "t",
    "у": "u",
    "ф": "f",
    "х": "kh",
    "ц": "ts",
    "ч": "ch",
    "ш": "sh",
    "щ": "shch",
    "ь": "",
    "ю": "yu",
    "я": "ya",
    "ы": "y",
    "э": "e",
    "ё": "yo",
    "ъ": "",
}


def _plain(html_or_text: str) -> str:
    text = _dialog_text(html_or_text or "")
    text = _TAG.sub("", text)
    text = unicodedata.normalize("NFKC", text)
    return text.replace("\xa0", " ").strip()


def _after_label(text: str, *labels: str) -> str:
    raw = _plain(text)
    for label in labels:
        pattern = re.compile(rf"^{re.escape(label)}\s*", re.IGNORECASE)
        if pattern.match(raw):
            return pattern.sub("", raw).strip()
    # Label may sit mid-line after HTML stripping left it alone.
    for label in labels:
        idx = raw.lower().find(label.lower())
        if idx >= 0:
            return raw[idx + len(label) :].lstrip(" :").strip()
    return raw


def _place_id_from_markdown(text: str, *labels: str) -> str:
    """Prefer data-place-id from the location picker; fall back to plain text."""
    hit = re.search(r'data-place-id="([^"]*)"', text or "", re.I)
    if hit:
        pid = (hit.group(1) or "").strip()
        if pid:
            return pid
    body = _after_label(text, *labels)
    return body.split()[0] if body else ""


def _label_key(text: str) -> str:
    raw = _plain(text).lower()
    # Longer «коли, …» keys must win over bare «коли».
    for key in (
        "діалог",
        "кнопки",
        "кнопка",
        "місце",
        "де",
        "коли, день",
        "коли, час",
        "коли спрацьовує",
        "коли",
        "передумова",
        "змінні",
        "змінна",
        "var",
        "доп. інфо",
        "доп інфо",
        "додаткова інформація",
        "прапорці",
        "прапорець",
        "час",
        "телепорт",
        "сейв",
        "стати",
        "start trigger",
        "entry conditions",
        "кого клікаємо",
    ):
        if raw.startswith(key):
            return key
    return ""


def slug_id(text: str, *, fallback: str = "step") -> str:
    """Latin snake_case id; honour explicit `id: foo` in the title."""
    raw = _plain(text)
    hit = _ID_INLINE.search(raw)
    if hit:
        return hit.group(1).lower()
    # Strip common editor prefixes.
    raw = re.sub(r"(?i)^(дія|крок|старт квесту|tap\s*on\s*->)\s*:?\s*", "", raw)
    raw = raw.strip(" .:-")
    if re.fullmatch(r"[a-z][a-z0-9_]*", raw.lower()):
        return raw.lower()
    out = []
    for ch in raw.lower():
        if ch in _CYR:
            out.append(_CYR[ch])
        elif ch.isascii() and (ch.isalnum() or ch in "._-"):
            out.append(ch if ch.isalnum() else "_")
        elif ch.isspace():
            out.append("_")
    slug = re.sub(r"_+", "_", "".join(out)).strip("_")
    if not slug or not re.match(r"[a-z]", slug):
        slug = f"{fallback}_{slug}" if slug else fallback
    if not re.match(r"[a-z]", slug):
        slug = f"s_{slug}"
    return slug[:64]


def _media_name(path: str) -> str:
    return Path(path or "").name


def _parse_requires(text: str) -> list[str]:
    body = _after_label(
        text,
        "Передумова:",
        "var:",
        "Var:",
        "Змінні:",
        "Змінна:",
        "Прапорці:",
        "Прапорець:",
        "Entry conditions:",
    )
    if not body:
        return []
    parts = re.split(r"[,;\s]+", body)
    return [p for p in parts if re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", p)]


_DAY_IDS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def _fmt_hhmm(hour: int, minute: int) -> str:
    return f"{int(hour):02d}:{int(minute):02d}"


def _export_end_time(hour: int, minute: int) -> str:
    """Round «до HH:00» becomes previous minute (18:00 → 17:59)."""
    hour = max(0, min(24, int(hour)))
    minute = max(0, min(59, int(minute)))
    if minute == 0:
        if hour <= 0:
            return "00:00"
        return _fmt_hhmm(hour - 1, 59)
    if hour >= 24:
        return "23:59"
    return _fmt_hhmm(hour, minute)


def _parse_clock_range_widget(raw_html: str) -> dict:
    """Read qb-clock-range data-from/to-h/m attrs into when.from / when.to."""
    host = re.search(
        r'<span[^>]*class="[^"]*qb-clock-range[^"]*"[^>]*>',
        raw_html or "",
        re.I,
    )
    chunk = host.group(0) if host else (raw_html or "")

    def _num(attr: str) -> int | None:
        hit = re.search(rf'data-{attr}="(\d{{1,2}})"', chunk, re.I)
        if not hit or hit.group(1) == "":
            return None
        try:
            return int(hit.group(1))
        except ValueError:
            return None

    fh, fm = _num("from-h"), _num("from-m")
    th, tm = _num("to-h"), _num("to-m")
    out: dict = {}
    if fh is not None and fm is not None:
        out["from"] = _fmt_hhmm(min(fh, 24), min(fm, 55))
    if th is not None and tm is not None:
        out["to"] = _export_end_time(th, tm)
    return out


def _parse_when(text: str) -> dict | None:
    raw_html = text or ""
    body = _after_label(
        text,
        "Коли, день:",
        "Коли:",
        "Коли спрацьовує:",
    )
    result: dict = {}
    days_hit = re.search(
        r'class="[^"]*qb-days[^"]*"[^>]*data-selected="([^"]*)"',
        raw_html,
        re.I,
    ) or re.search(
        r'data-selected="([^"]*)"[^>]*class="[^"]*qb-days[^"]*"',
        raw_html,
        re.I,
    )
    if days_hit:
        days = [d for d in days_hit.group(1).split(",") if d in _DAY_IDS]
        if days:
            result["days"] = days
    period_hit = re.search(
        r'class="[^"]*qb-period[^"]*"[^>]*data-value="([^"]*)"',
        raw_html,
        re.I,
    ) or re.search(
        r'data-value="(weekdays|weekends|all_week)"[^>]*class="[^"]*qb-period[^"]*"',
        raw_html,
        re.I,
    )
    period_val = (period_hit.group(1) if period_hit else "").strip().lower()
    if period_val == "weekdays":
        result["weekdays"] = True
    elif period_val == "weekends":
        result["weekends"] = True
    elif period_val in ("all_week", "allweek", "week"):
        result["weekdays"] = True
        result["weekends"] = True
    if not body and not result:
        return None
    low = (body or "").lower()
    if "weekday" in low or "будн" in low:
        result["weekdays"] = True
    if "weekend" in low or "вихідн" in low:
        result["weekends"] = True
    if "весь тижд" in low or "all week" in low or "all_week" in low:
        result["weekdays"] = True
        result["weekends"] = True
    rng = _TIME_RANGE.search(body or "")
    if rng:
        result["from"] = rng.group("from")
        # Plain text ranges also honour the round-hour end rule.
        try:
            th_s, tm_s = rng.group("to").split(":")
            result["to"] = _export_end_time(int(th_s), int(tm_s))
        except ValueError:
            result["to"] = rng.group("to")
    npc = _NPC.search(body or "")
    if npc:
        result["npcPresent"] = npc.group(1).lower()
    if not result:
        return {"raw": body} if body else None
    leftover = body or ""
    if rng:
        leftover = leftover.replace(rng.group(0), " ")
    if npc:
        leftover = leftover.replace(npc.group(0), " ")
    leftover = re.sub(
        r"(?i)weekdays?|weekends?|all_?week|будні|вихідні|весь\s+тиждень",
        " ",
        leftover,
    )
    leftover = _TAG.sub(" ", leftover)
    leftover = _WS.sub(" ", leftover).strip(" ,;")
    if leftover and "raw" not in result:
        if re.search(r"[a-zA-Zа-яА-ЯіІїЇєЄ0-9]", leftover):
            result["note"] = leftover
    return result


def _parse_when_clock(text: str) -> dict | None:
    """Коли, час: widget or plain з HH:MM до HH:MM."""
    raw_html = text or ""
    result = _parse_clock_range_widget(raw_html)
    if result:
        return result
    body = _after_label(text, "Коли, час:", "Коли час:")
    if not body:
        return None
    # з 10:00 до 18:00
    hit = re.search(
        r"(?i)з\s*(\d{1,2}):(\d{2})\s*до\s*(\d{1,2}):(\d{2})",
        body,
    )
    if hit:
        return {
            "from": _fmt_hhmm(int(hit.group(1)), int(hit.group(2))),
            "to": _export_end_time(int(hit.group(3)), int(hit.group(4))),
        }
    rng = _TIME_RANGE.search(body)
    if rng:
        try:
            th_s, tm_s = rng.group("to").split(":")
            to_val = _export_end_time(int(th_s), int(tm_s))
        except ValueError:
            to_val = rng.group("to")
        return {"from": rng.group("from"), "to": to_val}
    return None


def _parse_minutes(text: str) -> int | None:
    # Prefer interactive control value.
    ctl = re.search(
        r'<span[^>]*class="[^"]*qb-time-ctl[^"]*"[^>]*data-value="([^"]*)"',
        text or "",
        re.I,
    )
    if ctl and str(ctl.group(1) or "").strip().isdigit():
        try:
            return int(ctl.group(1).strip())
        except ValueError:
            pass
    body = _after_label(text, "Час:")
    if not body:
        return None
    hit = _MINUTES.search(body)
    if not hit:
        return None
    try:
        return int(hit.group(1))
    except ValueError:
        return None


def _parse_flags(text: str) -> dict:
    body = _after_label(
        text,
        "Сейв:",
        "var:",
        "Var:",
        "Змінні:",
        "Змінна:",
        "Прапорці:",
        "Прапорець:",
    )
    flags: dict = {}
    for key, value in _FLAG_PAIR.findall(body):
        low = value.lower()
        if low == "true":
            flags[key] = True
        elif low == "false":
            flags[key] = False
        else:
            try:
                flags[key] = int(value)
            except ValueError:
                flags[key] = value
    return flags


def _stat_value(op: str, a: str, b: str = "") -> int | None:
    """Combine +/–/= with a numeric field (up to 3 digits) into one signed int."""
    raw = (a or "").strip() or (b or "").strip()
    if not raw:
        return None
    try:
        n = int(raw)
    except ValueError:
        return None
    if op == "-":
        return -abs(n)
    if op == "=":
        return n
    return abs(n)


def _extract_stat_ctls(text: str) -> dict[str, dict[str, int]]:
    """Parse qb-stat-ctl spans into {bag: {stat: value}}."""
    bags: dict[str, dict[str, int]] = {}
    plain = _plain(text)
    for match in re.finditer(r'<span[^>]*class="[^"]*qb-stat-ctl[^"]*"[^>]*>', text or "", re.I):
        chunk = match.group(0)
        key_m = re.search(r'data-stat="([^"]+)"', chunk, re.I)
        if not key_m:
            continue
        key = key_m.group(1).strip()
        op_m = re.search(r'data-op="([+=\-])"', chunk)
        a_m = re.search(r'data-a="([^"]*)"', chunk)
        bag_m = re.search(r'data-bag="([^"]*)"', chunk)
        item_m = re.search(r'data-item="([^"]*)"', chunk)
        bag = (bag_m.group(1) if bag_m else "owner").lower() or "owner"
        if key == "item":
            item_name = (item_m.group(1) if item_m else "").strip()
            if not item_name:
                near = re.search(
                    r'class="[^"]*qb-stat-item-(?:name|text)[^"]*"[^>]*value="([^"]*)"',
                    text or "",
                    re.I,
                )
                item_name = (near.group(1) if near else "").strip()
            if not item_name:
                continue
            key = slug_id(item_name, fallback="item")
            # Text-only item plaque: presence counts as +1.
            value = _stat_value(
                op_m.group(1) if op_m else "+",
                a_m.group(1) if a_m else "1",
            )
            if value is None:
                value = 1
        else:
            value = _stat_value(
                op_m.group(1) if op_m else "+",
                a_m.group(1) if a_m else "",
            )
            if value is None:
                continue
        if key == "custom":
            label_m = re.search(
                rf'qb-stat-label[^>]*>([^<]+)</span>\s*'
                rf'<span[^>]*class="[^"]*qb-stat-ctl[^"]*"[^>]*data-stat="custom"',
                text or "",
                re.I,
            )
            label = _plain(label_m.group(1)) if label_m else "custom"
            key = slug_id(label, fallback="custom")
        bags.setdefault(bag, {})[key] = value
    owner_stats = bags.setdefault("owner", {})
    for uk, en in _STAT_MAP.items():
        if en in owner_stats:
            continue
        # Skip energy fallback into owner when alex bag already has it.
        if en in (bags.get("alex") or {}):
            continue
        hit = re.search(rf"{uk}\s*:?\s*([+-]?\d+)", plain, re.I)
        if hit:
            owner_stats[en] = int(hit.group(1))
    if not owner_stats:
        bags.pop("owner", None)
    return bags


def _parse_stats(text: str) -> dict:
    """Return {alex/owner/gg/…: {...}} from one or more stats rows."""
    plain = _plain(text)
    out: dict = {}
    recipient = "npc"
    m = re.search(r"стати\s*\(\s*([^)]+?)\s*\)", plain, re.I)
    if m:
        recipient = slug_id(m.group(1), fallback="npc")
    bags = _extract_stat_ctls(text)
    # Legacy single-group: bag=owner under Стати (Alex) → fold into recipient.
    if "owner" in bags and "alex" not in bags and recipient not in ("owner", "npc"):
        out[recipient] = {**out.get(recipient, {}), **bags.pop("owner")}
    for bag, stats in bags.items():
        if not stats:
            continue
        out[bag] = {**out.get(bag, {}), **stats}
    for key, value in _FLAG_PAIR.findall(plain):
        if key.lower().startswith("gg_") or key.lower().startswith("gg."):
            clean = key.split(".", 1)[-1].removeprefix("gg_").removeprefix("gg")
            clean = clean.lstrip("_") or key
            try:
                out.setdefault("gg", {})[clean] = int(value)
            except ValueError:
                out.setdefault("gg", {})[clean] = value
    return out


def _extract_buttons(markdown: str) -> list[dict]:
    """Parse `Кнопки: **A** goto cab_1_2 **B** ⟨if …⟩ **C**` into button objects."""
    plain = _plain(markdown)
    body = _after_label(plain, "Кнопки:", "Кнопка:")
    if not body and "**" not in plain:
        return []
    if not body:
        body = plain

    buttons: list[dict] = []
    # Walk **labels** and optional ⟨if …⟩ / trailing comments as goto.
    pos = 0
    pending_if = ""
    for match in BUTTON_RE.finditer(body):
        label = match.group(1).strip()
        if not label:
            continue
        between = body[pos : match.start()]
        if_hit = _IF_MARK.search(between)
        if if_hit:
            pending_if = if_hit.group(1).strip()
            # drop color token if present
            pending_if = re.sub(r"^#[0-9A-Fa-f]{3,8}\s+", "", pending_if).strip()
        comment = _IF_MARK.sub(" ", between)
        comment = _WS.sub(" ", comment).strip(" ,;→\t")
        # Comment before this button (after previous) may be goto for previous.
        if buttons and comment and not pending_if:
            prev = buttons[-1]
            if "goto" not in prev and re.fullmatch(r"[a-z][a-z0-9_]*", comment):
                prev["goto"] = comment
        btn: dict = {
            "id": slug_id(label, fallback="btn"),
            "uk": label,
        }
        if pending_if:
            btn["if"] = pending_if
            pending_if = ""
        buttons.append(btn)
        pos = match.end()
    # Trailing comment after last button → goto
    tail = body[pos:]
    tail = _IF_MARK.sub(" ", tail)
    tail = _WS.sub(" ", tail).strip(" ,;→\t")
    if buttons and tail and re.fullmatch(r"[a-z][a-z0-9_]*", tail):
        buttons[-1]["goto"] = tail
    return buttons


def _is_action(block: Block) -> bool:
    if block.type != "dropdown":
        return False
    title = _plain(block.title).lower()
    if title.startswith("if"):
        return False
    return title.startswith("дія") or "tap on" in title or (
        block.bare and not title.startswith("кінець")
    )


def _is_end_group(block: Block) -> bool:
    if block.type != "dropdown":
        return False
    title = _plain(block.title).lower()
    return title.startswith("кінець кроку") or title.startswith("кінець")


def _is_step_group(block: Block) -> bool:
    if block.type != "dropdown":
        return False
    if _is_action(block) or _is_end_group(block):
        return False
    title = _plain(block.title).lower()
    return (
        title.startswith("крок")
        or title.startswith("старт")
        or any(
            _label_key(child.markdown if child.type == "text" else child.title)
            in ("місце", "де", "коли", "передумова", "змінні", "змінна", "var", "прапорці")
            for child in block.children
            if child.type == "text"
        )
    )


def _iter_meta_text(children: list[Block]):
    """Yield text blocks, including rows inside nested «Старт» / «Змінні» groups."""
    for child in children:
        if child.type == "text":
            yield child
        elif child.type == "dropdown":
            title = _plain(child.title).lower()
            if (
                title.startswith("старт")
                or title.startswith("змінн")
                or title.startswith("прапор")
            ):
                yield from _iter_meta_text(child.children)


def _collect_step_meta(children: list[Block]) -> dict:
    meta: dict = {}
    requires: list[str] = []
    for child in _iter_meta_text(children):
        key = _label_key(child.markdown)
        if key in ("місце", "де"):
            where = _place_id_from_markdown(child.markdown, "Місце:", "Де:")
            if where:
                meta["where"] = where
        elif key in ("коли", "коли, день", "коли спрацьовує"):
            when = _parse_when(child.markdown)
            if when:
                meta["when"] = {**meta.get("when", {}), **when}
        elif key == "коли, час":
            clock = _parse_when_clock(child.markdown)
            if clock:
                meta["when"] = {**meta.get("when", {}), **clock}
        elif key in (
            "передумова",
            "змінні",
            "змінна",
            "var",
            "прапорці",
            "прапорець",
            "entry conditions",
        ):
            requires.extend(_parse_requires(child.markdown))
        elif key in ("доп. інфо", "доп інфо", "додаткова інформація"):
            note = _after_label(
                child.markdown,
                "Доп. інфо:",
                "Доп інфо:",
                "Додаткова інформація:",
            )
            if note:
                meta["info"] = note
    if requires:
        # unique, keep order
        seen = set()
        clean = []
        for item in requires:
            if item not in seen:
                seen.add(item)
                clean.append(item)
        meta["requires"] = clean
    return meta


def _parse_end_rewards(block: Block) -> dict:
    rewards: dict = {}
    stats_recipient = "npc"
    owner_acc: dict[str, int] = {}
    gg_acc: dict = {}
    for child in _iter_meta_text(block.children):
        key = _label_key(child.markdown)
        plain = child.markdown
        if key == "час":
            minutes = _parse_minutes(plain)
            if minutes is not None:
                rewards["minutes"] = minutes
        elif key == "телепорт":
            dest = _place_id_from_markdown(plain, "Телепорт:")
            if dest:
                rewards["teleport"] = dest
        elif key in ("сейв", "змінні", "змінна", "var", "прапорці", "прапорець"):
            flags = _parse_flags(plain)
            if flags:
                # split gg.* into gg bag if keys look like gg_
                gg = {}
                normal = {}
                for k, v in flags.items():
                    if k.lower().startswith("gg"):
                        gg[k.split(".", 1)[-1].removeprefix("gg_").lstrip("_") or k] = v
                    else:
                        normal[k] = v
                if normal:
                    rewards["flags"] = {**rewards.get("flags", {}), **normal}
                if gg:
                    rewards["gg"] = {**rewards.get("gg", {}), **gg}
        elif key in ("доп. інфо", "доп інфо", "додаткова інформація"):
            note = _after_label(
                plain,
                "Доп. інфо:",
                "Доп інфо:",
                "Додаткова інформація:",
            )
            if note:
                rewards["info"] = note
        elif (
            key == "стати"
            or "стати" in _plain(plain).lower()
            or "qb-stat-ctl" in (plain or "")
            or any(uk in _plain(plain).lower() for uk in _STAT_MAP)
        ):
            text_plain = _plain(plain)
            m = re.search(r"стати\s*\(\s*([^)]+?)\s*\)", text_plain, re.I)
            if m:
                stats_recipient = slug_id(m.group(1), fallback="npc")
            bags = _extract_stat_ctls(plain)
            # Legacy: only owner bag → accumulate into Стати (Name) recipient.
            if "owner" in bags and "alex" not in bags:
                owner_acc.update(bags.pop("owner"))
            for bag, stats in bags.items():
                if bag == "gg":
                    gg_acc.update(stats)
                else:
                    rewards[bag] = {**rewards.get(bag, {}), **stats}
            for flag_key, flag_val in _FLAG_PAIR.findall(text_plain):
                if flag_key.lower().startswith("gg_") or flag_key.lower().startswith("gg."):
                    clean = flag_key.split(".", 1)[-1].removeprefix("gg_").removeprefix("gg")
                    clean = clean.lstrip("_") or flag_key
                    try:
                        gg_acc[clean] = int(flag_val)
                    except ValueError:
                        gg_acc[clean] = flag_val
    if owner_acc:
        rewards[stats_recipient] = {
            **rewards.get(stats_recipient, {}),
            **owner_acc,
        }
    if gg_acc:
        rewards["gg"] = {**rewards.get("gg", {}), **gg_acc}
    return rewards


def _action_to_step(action: Block, *, meta: dict, fallback_id: str) -> dict:
    title = _plain(action.title)
    step_id = slug_id(title, fallback=fallback_id)
    step: dict = {"id": step_id}
    for key in ("where", "when", "requires", "info"):
        if key in meta:
            step[key] = meta[key]

    dialog_parts: list[str] = []
    buttons: list[dict] = []
    image = ""
    video = ""

    for child in action.children:
        if child.type in ("image", "video", "launch") and child.path:
            name = _media_name(child.path)
            kind = child.type if child.type in ("image", "video") else (
                "video" if Path(name).suffix.lower() in {".webm", ".mp4", ".mov", ".mkv", ".avi", ".m4v"} else "image"
            )
            if kind == "video" and not video:
                video = name
            elif not image:
                image = name
            continue
        if child.type != "text":
            continue
        key = _label_key(child.markdown)
        if key == "діалог":
            body = _after_label(child.markdown, "Діалог:")
            # Drop accidental button markup that authors left in dialog.
            body = BUTTON_RE.sub("", body).strip()
            if body:
                dialog_parts.append(body)
        elif key in ("кнопки", "кнопка") or "**" in (child.markdown or ""):
            buttons.extend(_extract_buttons(child.markdown))
        elif key == "":
            # unlabeled text inside action — treat as dialog continuation if non-empty
            body = _plain(child.markdown)
            if body and not body.lower().startswith("tap"):
                dialog_parts.append(body)

    dialog = "\n\n".join(p for p in dialog_parts if p).strip()
    if dialog:
        step["dialog"] = {"uk": dialog}
    if image:
        step["image"] = image
    if video:
        step["video"] = video
    if buttons:
        step["buttons"] = buttons
    return step


def _apply_end_to_last_button(steps: list[dict], rewards: dict) -> None:
    if not steps or not rewards:
        return
    buttons = steps[-1].setdefault("buttons", [])
    if not buttons:
        buttons.append({"id": "leave", "uk": "Піти"})
    last = buttons[-1]
    last["end"] = True
    # Mid-step leave should not already carry rewards; merge end rewards.
    for key, value in rewards.items():
        if key == "flags" and isinstance(value, dict):
            last["flags"] = {**last.get("flags", {}), **value}
        elif key == "gg" and isinstance(value, dict):
            last["gg"] = {**last.get("gg", {}), **value}
        elif key in last and isinstance(last[key], dict) and isinstance(value, dict):
            last[key] = {**last[key], **value}
        else:
            last[key] = value
    # Default goto absent when ending.
    last.pop("goto", None)


def _quest_header(doc: Document) -> dict:
    title = (doc.title or "").strip() or "Квест"
    header = {
        "id": slug_id(title, fallback="quest"),
        "title": title,
    }
    # Scan start area for owner:/id: (including nested «Старт» dropdown).
    for block in doc.blocks:
        texts = [
            _plain(block.title),
            _plain(block.markdown),
            _plain(block.text),
        ]
        for child in block.children:
            if child.type == "text":
                texts.append(_plain(child.markdown))
            elif child.type == "dropdown":
                title = _plain(child.title).lower()
                if title.startswith("старт"):
                    texts.append(_plain(child.title))
                    for nested in child.children:
                        if nested.type == "text":
                            texts.append(_plain(nested.markdown))
        blob = " ".join(texts)
        owner = _OWNER_INLINE.search(blob)
        if owner:
            header["owner"] = owner.group(1).lower()
        explicit = _ID_INLINE.search(_plain(block.title) + " " + blob)
        if explicit and (
            _plain(block.title).lower().startswith("старт")
            or "owner" in blob.lower()
            or block is doc.blocks[0]
            or any(
                c.type == "dropdown" and _plain(c.title).lower().startswith("старт")
                for c in block.children
            )
        ):
            # Prefer explicit quest id from start area
            if (
                _plain(block.title).lower().startswith("старт")
                or owner
                or any(
                    c.type == "dropdown" and _plain(c.title).lower().startswith("старт")
                    for c in block.children
                )
            ):
                header["id"] = explicit.group(1).lower()
        if owner:
            break
    return header


def export_game_quest(doc: Document) -> dict:
    """Convert the visual document into the flat game quest schema."""
    quest = _quest_header(doc)
    steps: list[dict] = []
    used_ids: set[str] = set()
    counter = 0

    def unique(step_id: str) -> str:
        base = step_id
        n = 2
        while step_id in used_ids:
            step_id = f"{base}_{n}"
            n += 1
        used_ids.add(step_id)
        return step_id

    def emit_action(action: Block, meta: dict) -> None:
        nonlocal counter
        counter += 1
        step = _action_to_step(action, meta=meta, fallback_id=f"step_{counter}")
        step["id"] = unique(step["id"])
        # Chain default goto to next action later.
        steps.append(step)

    def finalize_gotos() -> None:
        for index, step in enumerate(steps):
            buttons = step.get("buttons") or []
            next_id = steps[index + 1]["id"] if index + 1 < len(steps) else None
            for btn in buttons:
                if btn.get("end"):
                    continue
                if "goto" not in btn and next_id:
                    btn["goto"] = next_id

    for block in doc.blocks:
        if _is_step_group(block):
            meta = _collect_step_meta(block.children)
            pending_end: dict | None = None
            for child in block.children:
                if _is_action(child):
                    if pending_end:
                        _apply_end_to_last_button(steps, pending_end)
                        pending_end = None
                    emit_action(child, meta)
                elif _is_end_group(child):
                    pending_end = _parse_end_rewards(child)
            if pending_end:
                _apply_end_to_last_button(steps, pending_end)
            continue
        if _is_action(block):
            emit_action(block, {})
            continue
        if _is_end_group(block):
            _apply_end_to_last_button(steps, _parse_end_rewards(block))
            continue

    finalize_gotos()
    # Drop empty steps (no dialog, media, or buttons)
    clean = []
    for step in steps:
        if step.get("dialog") or step.get("image") or step.get("video") or step.get("buttons"):
            clean.append(step)
    quest["steps"] = clean
    return quest
