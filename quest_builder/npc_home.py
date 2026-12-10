"""NPC home canvas: npc.json + schedule.json + quests.json merged into one Document."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from quest_builder.export_quest import PAGE_DIR, bundle_project_media, safe_folder_name
from quest_builder.models import (
    NPC_CARD_TITLE,
    NPC_EVENTS_TITLE,
    NPC_GG_FEATURES_TITLE,
    NPC_ITEM_INFO_TITLE,
    NPC_QUESTS_TITLE,
    NPC_SCHEDULE_TITLE,
    NPC_SECOND_SLOT_TITLES,
    Block,
    Document,
    _npc_card_section,
    _npc_events_section,
    _npc_item_info_section,
    _npc_quests_section,
    _npc_schedule_section,
    _quest_embed_group,
    is_npc_gg_features_section,
    npc_card_needs_layout_upgrade,
    npc_home_document,
    npc_schedule_needs_table_upgrade,
)
from quest_builder.project import QUEST_NAMES, _looks_like_npc_dir

NPC_JSON = "npc.json"
SCHEDULE_JSON = "schedule.json"
QUESTS_JSON = "quests.json"
EVENTS_JSON = "events.json"
ITEM_INFO_JSON = "item_info.json"
QUESTS_DIR = "quests"

_INVALID_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def is_npc_json(path: str | Path) -> bool:
    return Path(path).name.casefold() == NPC_JSON.casefold()


def looks_like_npc_home_document(document: Document) -> bool:
    """True when canvas has the locked NPC home strips (card + schedule/features)."""
    titles = {
        str(b.title or "").strip().casefold()
        for b in (document.blocks or [])
        if getattr(b, "type", "") == "dropdown"
    }
    has_second = any(t.casefold() in titles for t in NPC_SECOND_SLOT_TITLES)
    return NPC_CARD_TITLE.casefold() in titles and has_second


def resolve_npc_home_dir(
    path: str | Path,
    *,
    media_base: str = "",
) -> Path | None:
    """NPC folder when path/media_base belongs to a package that has npc.json."""
    p = Path(path).resolve()
    candidates: list[Path] = []
    if is_npc_json(p):
        candidates.append(p.parent)
    if media_base:
        candidates.append(Path(media_base).resolve())
    candidates.append(p.parent)
    if p.parent.name.casefold() == "page":
        candidates.append(p.parent.parent)
    seen: set[Path] = set()
    for folder in candidates:
        folder = folder.resolve()
        if folder in seen:
            continue
        seen.add(folder)
        if (folder / NPC_JSON).is_file():
            return folder
    return None


def package_quest_npc_dir(quest_file: str | Path) -> Path | None:
    """
    If quest_file is the package-level quest.json (root or page/), return the NPC folder.
    Quests under quests/<id>/ return None (open as normal quest).
    """
    path = Path(quest_file).resolve()
    if not path.is_file():
        return None
    if path.name.casefold() not in {n.casefold() for n in QUEST_NAMES}:
        return None
    parent = path.parent
    if parent.name.casefold() == PAGE_DIR.casefold():
        if parent.parent.name.casefold() == QUESTS_DIR.casefold():
            return None
        npc = parent.parent
    else:
        if parent.name.casefold() == QUESTS_DIR.casefold():
            return None
        if parent.parent.name.casefold() == QUESTS_DIR.casefold():
            return None
        npc = parent
    hit = _looks_like_npc_dir(npc)
    if hit is None and not (npc / NPC_JSON).is_file():
        return None
    # Prefer home whenever this file is the only package quest (legacy) or equals hit.
    if (npc / NPC_JSON).is_file():
        # Opening leftover page/quest.json after migration → still show home.
        if hit and hit.name.casefold() == NPC_JSON.casefold():
            return npc
    if hit is not None and hit.resolve() == path:
        return npc
    return None


def npc_dir_from_path(path: str | Path) -> Path:
    """Resolve the NPC folder from npc.json, quest.json, or a folder path."""
    target = Path(path).resolve()
    if target.is_dir():
        return target
    parent = target.parent
    if parent.name.casefold() == PAGE_DIR.casefold():
        return parent.parent
    # quests/<id>/quest.json → NPC is parent of quests/
    if parent.parent.name.casefold() == QUESTS_DIR.casefold():
        return parent.parent.parent
    if is_npc_json(target) or target.name.casefold() in {n.casefold() for n in QUEST_NAMES}:
        return parent
    return parent


def has_npc_home(folder: str | Path) -> bool:
    return (Path(folder) / NPC_JSON).is_file()


def legacy_quest_path(folder: str | Path) -> Path | None:
    """Existing root/page quest.json (not under quests/)."""
    return _looks_like_npc_dir(Path(folder))


def ensure_npc_home(folder: str | Path) -> Path:
    """
    Ensure npc.json / schedule.json / quests.json / events.json exist.
    Migrates a legacy root/page quest into quests/ and returns path to npc.json.
    """
    npc_dir = Path(folder).resolve()
    npc_dir.mkdir(parents=True, exist_ok=True)
    (npc_dir / "media").mkdir(parents=True, exist_ok=True)
    (npc_dir / QUESTS_DIR).mkdir(parents=True, exist_ok=True)

    quests_meta = _read_quests_meta(npc_dir)
    migrated = False

    # Legacy package at NPC root → move into quests/<name>/ once.
    if not has_npc_home(npc_dir):
        legacy = None
        for name in QUEST_NAMES:
            direct = npc_dir / name
            page = npc_dir / PAGE_DIR / name
            if direct.is_file():
                legacy = direct
                break
            if page.is_file():
                legacy = page
                break
        if legacy is not None:
            entry = _migrate_legacy_quest(npc_dir, legacy)
            if entry:
                quests_meta["quests"] = _merge_quest_entry(quests_meta.get("quests") or [], entry)
                migrated = True

    # Discover quests already under quests/
    discovered = _discover_quest_entries(npc_dir)
    for entry in discovered:
        quests_meta["quests"] = _merge_quest_entry(quests_meta.get("quests") or [], entry)

    home = npc_home_document(owner=npc_dir.name)
    if not (npc_dir / NPC_JSON).is_file():
        _write_json(npc_dir / NPC_JSON, _section_document(home, NPC_CARD_TITLE).to_dict())
    if not (npc_dir / SCHEDULE_JSON).is_file():
        _write_json(
            npc_dir / SCHEDULE_JSON,
            _section_document(home, NPC_SCHEDULE_TITLE).to_dict(),
        )
    if not (npc_dir / EVENTS_JSON).is_file():
        _write_json(
            npc_dir / EVENTS_JSON,
            _section_document(home, NPC_EVENTS_TITLE).to_dict(),
        )
    if _wants_item_info(npc_dir) and not (npc_dir / ITEM_INFO_JSON).is_file():
        items = _npc_item_info_section()
        items.open = False
        _write_json(
            npc_dir / ITEM_INFO_JSON,
            Document(title=npc_dir.name, blocks=[items]).to_dict(),
        )
    _write_json(npc_dir / QUESTS_JSON, quests_meta)
    del migrated  # kept for clarity / future logging
    return npc_dir / NPC_JSON


def load_npc_home(folder: str | Path) -> tuple[Document, Path]:
    """Load merged canvas Document and the npc.json path used as session marker."""
    npc_json = ensure_npc_home(folder)
    npc_dir = npc_json.parent
    owner = npc_dir.name

    card_doc = _load_document(npc_dir / NPC_JSON)
    schedule_doc = _load_document(npc_dir / SCHEDULE_JSON)
    events_doc = _load_document(npc_dir / EVENTS_JSON)
    item_doc = (
        _load_document(npc_dir / ITEM_INFO_JSON)
        if (npc_dir / ITEM_INFO_JSON).is_file() or _wants_item_info(npc_dir)
        else None
    )
    quests_meta = _read_quests_meta(npc_dir)

    blank = npc_home_document(owner=owner)
    card = _find_section(card_doc.blocks, NPC_CARD_TITLE) or _first_dropdown(card_doc.blocks)
    schedule = _find_second_slot(schedule_doc.blocks)
    events = _find_section(events_doc.blocks, NPC_EVENTS_TITLE) or _first_dropdown(
        events_doc.blocks
    )
    if card is None:
        card = blank.blocks[0]
    if schedule is None:
        schedule = blank.blocks[1]
    if events is None:
        events = blank.blocks[3]

    card = Block.from_dict(card.to_dict())
    schedule = Block.from_dict(schedule.to_dict())
    events = Block.from_dict(events.to_dict())
    # Upgrade mistaken legacy card → fixed Cherie-shaped template.
    upgraded = False
    if npc_card_needs_layout_upgrade(card):
        was_open = card.open
        card = _npc_card_section(owner=owner)
        card.open = was_open
        upgraded = True
    if not is_npc_gg_features_section(schedule) and npc_schedule_needs_table_upgrade(schedule):
        was_open = schedule.open
        schedule = _npc_schedule_section(owner=owner)
        schedule.open = was_open
        upgraded = True
    card.title = NPC_CARD_TITLE
    # Keep GG features title; only force «Розклад» for normal schedule strips.
    if is_npc_gg_features_section(schedule):
        schedule.title = NPC_GG_FEATURES_TITLE
    else:
        schedule.title = NPC_SCHEDULE_TITLE
    events.title = NPC_EVENTS_TITLE
    # Card + schedule always start collapsed; quests/events keep last-save open state.
    card.open = False
    schedule.open = False

    quest_blocks = []
    for q in quests_meta.get("quests") or []:
        if not isinstance(q, dict):
            continue
        embed = _embed_quest_block(npc_dir, q)
        if embed is not None:
            quest_blocks.append(embed)
    quests = _npc_quests_section(quest_blocks)
    quests.open = bool(quests_meta.get("open", False))

    blocks = [card, schedule, quests, events]
    if item_doc is not None or _wants_item_info(npc_dir):
        items = None
        if item_doc is not None:
            items = _find_section(item_doc.blocks, NPC_ITEM_INFO_TITLE) or _first_dropdown(
                item_doc.blocks
            )
        if items is None:
            items = _npc_item_info_section()
            items.open = False
            upgraded = True
        else:
            items = Block.from_dict(items.to_dict())
        items.title = NPC_ITEM_INFO_TITLE
        blocks.append(items)

    title = (card_doc.title or schedule_doc.title or owner).strip() or owner
    doc = Document(
        title=title,
        blocks=blocks,
        scroll_y=card_doc.scroll_y,
    )
    if upgraded:
        save_npc_home(npc_dir, doc)
    return doc, npc_json


def save_npc_home(
    folder: str | Path,
    document: Document,
    *,
    media_base: str = "",
) -> Path:
    """Split composite Document into npc/schedule/quests/events/item_info JSON files."""
    npc_dir = Path(folder).resolve()
    npc_dir.mkdir(parents=True, exist_ok=True)
    (npc_dir / "media").mkdir(parents=True, exist_ok=True)
    base = str(media_base or npc_dir)

    card = _find_section(document.blocks, NPC_CARD_TITLE)
    schedule = _find_second_slot(document.blocks)
    events = _find_section(document.blocks, NPC_EVENTS_TITLE)
    items = _find_section(document.blocks, NPC_ITEM_INFO_TITLE)
    if card is None or schedule is None:
        raise ValueError(
            "На canvas немає секцій «Картка NPC» / «Розклад» "
            f"(або «{NPC_GG_FEATURES_TITLE}»)."
        )
    if events is None:
        events = _npc_events_section()

    scroll_y = max(0, int(getattr(document, "scroll_y", 0) or 0))
    # Persist open flags as-is (card/schedule are force-collapsed only on next load).
    card_doc = Document(
        title=document.title or npc_dir.name,
        blocks=[Block.from_dict(card.to_dict())],
        scroll_y=scroll_y,
    )
    schedule_doc = Document(
        title=document.title or npc_dir.name,
        blocks=[Block.from_dict(schedule.to_dict())],
        scroll_y=scroll_y,
    )
    events_doc = Document(
        title=document.title or npc_dir.name,
        blocks=[Block.from_dict(events.to_dict())],
        scroll_y=scroll_y,
    )
    # Bundle NPC-level media only (quest embeds are handled per-quest below).
    bundle_project_media(card_doc, npc_dir, base)
    bundle_project_media(schedule_doc, npc_dir, base)
    bundle_project_media(events_doc, npc_dir, base)

    # Write card/schedule/events FIRST so a quest-embed failure cannot skip the card.
    _write_json(npc_dir / NPC_JSON, card_doc.to_dict())
    _write_json(npc_dir / SCHEDULE_JSON, schedule_doc.to_dict())
    _write_json(npc_dir / EVENTS_JSON, events_doc.to_dict())

    if items is not None or _wants_item_info(npc_dir):
        if items is None:
            items = _npc_item_info_section()
            items.open = False
        items_doc = Document(
            title=document.title or npc_dir.name,
            blocks=[Block.from_dict(items.to_dict())],
        )
        bundle_project_media(items_doc, npc_dir, base)
        _write_json(npc_dir / ITEM_INFO_JSON, items_doc.to_dict())

    quests_sec = _find_section(document.blocks, NPC_QUESTS_TITLE)
    quests_meta = {
        "version": 1,
        "open": bool(quests_sec.open) if quests_sec is not None else False,
        "quests": [],
    }
    if quests_sec is not None:
        quests_meta["quests"] = _save_quest_embeds(npc_dir, quests_sec, media_base=base)
    _write_json(npc_dir / QUESTS_JSON, quests_meta)
    return npc_dir / NPC_JSON


def add_quest_to_npc(
    folder: str | Path,
    *,
    name: str,
    document: Document,
) -> tuple[Path, dict]:
    """Create quests/<slug>/quest.json + media/, append quests.json entry."""
    npc_dir = Path(folder).resolve()
    ensure_npc_home(npc_dir)
    slug = safe_folder_name(name) or "quest"
    target = npc_dir / QUESTS_DIR / slug
    n = 2
    while target.exists():
        target = npc_dir / QUESTS_DIR / f"{slug}_{n}"
        n += 1
    target.mkdir(parents=False, exist_ok=False)
    (target / "media").mkdir(parents=False, exist_ok=True)
    quest_path = target / "quest.json"
    payload = document.to_dict()
    _write_json(quest_path, payload)

    rel = str(quest_path.relative_to(npc_dir)).replace("\\", "/")
    entry = {"id": target.name, "title": name.strip() or target.name, "path": rel}
    meta = _read_quests_meta(npc_dir)
    meta["quests"] = _merge_quest_entry(meta.get("quests") or [], entry)
    _write_json(npc_dir / QUESTS_JSON, meta)
    return quest_path, entry


def resolve_quest_path(npc_dir: str | Path, rel_or_abs: str) -> Path | None:
    raw = str(rel_or_abs or "").strip()
    if not raw:
        return None
    base = Path(npc_dir).resolve()
    candidate = Path(raw)
    if candidate.is_file():
        return candidate.resolve()
    joined = (base / raw).resolve()
    if joined.is_file():
        return joined
    return None


def list_project_npc_names(root: str | Path) -> list[str]:
    """Unique NPC folder names under a game project root."""
    from quest_builder.project import scan_project

    index = scan_project(root)
    names = sorted({e.npc for e in index.npcs}, key=lambda s: s.casefold())
    return names


# —— internals ——


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _load_document(path: Path) -> Document:
    if not path.is_file():
        return Document()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return Document()
    if not isinstance(data, dict):
        return Document()
    return Document.from_dict(data)


def _read_quests_meta(npc_dir: Path) -> dict:
    path = npc_dir / QUESTS_JSON
    if not path.is_file():
        return {"version": 1, "quests": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return {"version": 1, "quests": []}
    if not isinstance(data, dict):
        return {"version": 1, "quests": []}
    quests = data.get("quests")
    if not isinstance(quests, list):
        quests = []
    return {
        "version": int(data.get("version") or 1),
        "open": bool(data.get("open", False)),
        "quests": quests,
    }


def _section_document(home: Document, title: str) -> Document:
    sec = _find_section(home.blocks, title)
    if sec is None:
        return Document(title=home.title, blocks=[])
    return Document(title=home.title, blocks=[Block.from_dict(sec.to_dict())])


def _find_section(blocks: list[Block], title: str) -> Block | None:
    want = title.casefold()
    for block in blocks or []:
        if block.type == "dropdown" and str(block.title or "").strip().casefold() == want:
            return block
    return None


def _find_second_slot(blocks: list[Block]) -> Block | None:
    """Розклад or GG «Дрібні фічі…» strip stored in schedule.json."""
    for title in NPC_SECOND_SLOT_TITLES:
        hit = _find_section(blocks, title)
        if hit is not None:
            return hit
    return _first_dropdown(blocks)


def _wants_item_info(npc_dir: Path) -> bool:
    """GG / Alex home always has the «item info» strip under Івенти."""
    if (npc_dir / ITEM_INFO_JSON).is_file():
        return True
    name = npc_dir.name.casefold()
    if name in {"alex", "gg"}:
        return True
    # GG features strip lives in schedule.json → same home.
    try:
        sched = _load_document(npc_dir / SCHEDULE_JSON)
    except Exception:
        return False
    sec = _find_second_slot(sched.blocks)
    return is_npc_gg_features_section(sec)


def _first_dropdown(blocks: list[Block]) -> Block | None:
    for block in blocks or []:
        if block.type == "dropdown":
            return block
    return None


def _merge_quest_entry(entries: list, entry: dict) -> list:
    """Keep existing order. Update a match in place; append only when new."""
    out: list[dict] = []
    seen: set[str] = set()
    path = str(entry.get("path") or "").replace("\\", "/").casefold()
    eid = str(entry.get("id") or "").casefold()
    found = False
    for item in entries:
        if not isinstance(item, dict):
            continue
        ip = str(item.get("path") or "").replace("\\", "/").casefold()
        iid = str(item.get("id") or "").casefold()
        key = ip or iid
        if key and key in seen:
            continue
        if (path and ip == path) or (eid and iid == eid):
            # Same quest — keep its place in the list (do not move to the end).
            merged = dict(item)
            if entry.get("path") and not merged.get("path"):
                merged["path"] = entry["path"]
            if entry.get("title") and not merged.get("title"):
                merged["title"] = entry["title"]
            if entry.get("id") and not merged.get("id"):
                merged["id"] = entry["id"]
            out.append(merged)
            if key:
                seen.add(key)
            found = True
            continue
        if key:
            seen.add(key)
        out.append(item)
    if not found:
        out.append(entry)
    return out


def _discover_quest_entries(npc_dir: Path) -> list[dict]:
    root = npc_dir / QUESTS_DIR
    if not root.is_dir():
        return []
    found: list[dict] = []
    try:
        children = sorted(root.iterdir(), key=lambda p: p.name.casefold())
    except OSError:
        return []
    for child in children:
        if not child.is_dir() or child.name.startswith("."):
            continue
        quest = None
        for name in QUEST_NAMES:
            direct = child / name
            page = child / PAGE_DIR / name
            if direct.is_file():
                quest = direct
                break
            if page.is_file():
                quest = page
                break
        if quest is None:
            continue
        rel = str(quest.relative_to(npc_dir)).replace("\\", "/")
        found.append({"id": child.name, "title": child.name, "path": rel})
    return found


def _migrate_legacy_quest(npc_dir: Path, legacy: Path) -> dict | None:
    """Copy legacy quest into quests/<slug>/ and return quests.json entry."""
    slug = safe_folder_name(npc_dir.name) or "main"
    target = npc_dir / QUESTS_DIR / slug
    n = 2
    while target.exists():
        target = npc_dir / QUESTS_DIR / f"{slug}_{n}"
        n += 1
    try:
        target.mkdir(parents=False, exist_ok=False)
        (target / "media").mkdir(exist_ok=True)
    except OSError:
        return None

    dest_quest = target / "quest.json"
    try:
        shutil.copy2(legacy, dest_quest)
    except OSError:
        return None

    # Copy media from NPC root media/ into the quest media/ (shared assets stay at root too).
    src_media = npc_dir / "media"
    if src_media.is_dir():
        try:
            for item in src_media.iterdir():
                if item.is_file():
                    shutil.copy2(item, target / "media" / item.name)
        except OSError:
            pass

    # Keep legacy files in place for safety; home canvas uses quests.json entry.
    rel = str(dest_quest.relative_to(npc_dir)).replace("\\", "/")
    return {"id": target.name, "title": npc_dir.name, "path": rel}


def _embed_quest_block(npc_dir: Path, entry: dict) -> Block | None:
    """Load quest.json and wrap as an inline dropdown with media paths prefixed."""
    qid = str(entry.get("id") or "").strip()
    title = str(entry.get("title") or qid or "Квест").strip() or "Квест"
    rel = str(entry.get("path") or "").replace("\\", "/").strip()
    if not rel and qid:
        rel = f"{QUESTS_DIR}/{qid}/quest.json"
    if not rel:
        return None
    quest_path = resolve_quest_path(npc_dir, rel)
    if quest_path is None:
        # Keep a stub so the index entry is still editable on canvas.
        return _quest_embed_group(
            qid or Path(rel).parent.name,
            title,
            rel,
            [],
            open=bool(entry.get("open", False)),
        )
    quest_doc = _load_document(quest_path)
    children = [Block.from_dict(b.to_dict()) for b in (quest_doc.blocks or [])]
    prefix = _quest_media_prefix(rel)
    if prefix:
        _prefix_media_paths(children, prefix)
    embed_id = qid or quest_path.parent.name
    embed_title = (quest_doc.title or title or embed_id).strip() or embed_id
    rel_norm = str(quest_path.relative_to(npc_dir.resolve())).replace("\\", "/")
    return _quest_embed_group(
        embed_id,
        embed_title,
        rel_norm,
        children,
        open=bool(entry.get("open", False)),
    )


def _quest_media_prefix(rel_quest_path: str) -> str:
    """quests/Cherie/quest.json → quests/Cherie/"""
    rel = str(rel_quest_path or "").replace("\\", "/").strip()
    if not rel:
        return ""
    parent = str(Path(rel).parent).replace("\\", "/")
    if parent in (".", ""):
        return ""
    return parent.rstrip("/") + "/"


def _prefix_media_paths(blocks: list[Block], prefix: str) -> None:
    """Rewrite media/... → <prefix>media/... for NPC media_base resolution."""
    pref = str(prefix or "").replace("\\", "/").strip()
    if not pref:
        return
    if not pref.endswith("/"):
        pref += "/"
    _rewrite_media_paths(blocks, pref, strip=False)


def _strip_media_prefix(blocks: list[Block], prefix: str) -> None:
    """Rewrite <prefix>media/... → media/... before writing quest.json."""
    pref = str(prefix or "").replace("\\", "/").strip()
    if not pref:
        return
    if not pref.endswith("/"):
        pref += "/"
    _rewrite_media_paths(blocks, pref, strip=True)


def _rewrite_media_paths(blocks: list[Block], pref: str, *, strip: bool) -> None:
    for block in blocks or []:
        path = str(block.path or "").replace("\\", "/").strip()
        if path:
            if strip:
                if path.startswith(pref + "media/"):
                    block.path = path[len(pref) :]
            elif path.startswith("media/") and not path.startswith(pref):
                block.path = pref + path
        _rewrite_media_paths(block.children or [], pref, strip=strip)
        for item in block.items or []:
            _rewrite_media_paths(item.blocks or [], pref, strip=strip)
            _rewrite_list_media(item.children or [], pref, strip=strip)


def _rewrite_list_media(nodes, pref: str, *, strip: bool) -> None:
    for node in nodes or []:
        _rewrite_media_paths(node.blocks or [], pref, strip=strip)
        _rewrite_list_media(node.children or [], pref, strip=strip)


def _save_quest_embeds(npc_dir: Path, section: Block, *, media_base: str) -> list[dict]:
    """Write each quest dropdown back to quest.json; return quests.json entries.

    Removed embeds are dropped from the index only — files on disk stay.
    """
    out: list[dict] = []
    for child in section.children or []:
        if child.type != "dropdown":
            continue
        title = str(child.title or "").strip() or "Квест"
        caption = str(child.caption or "").strip()
        rel = str(child.path or "").replace("\\", "/").strip()

        if not rel:
            # User-added dropdown without a file yet → create quest package.
            slug = safe_folder_name(caption or title) or "quest"
            target = npc_dir / QUESTS_DIR / slug
            n = 2
            while target.exists():
                target = npc_dir / QUESTS_DIR / f"{slug}_{n}"
                n += 1
            target.mkdir(parents=True, exist_ok=False)
            (target / "media").mkdir(parents=True, exist_ok=True)
            rel = f"{QUESTS_DIR}/{target.name}/quest.json"
            caption = target.name

        qid = caption or Path(rel).parent.name
        prefix = _quest_media_prefix(rel)
        children = [Block.from_dict(b.to_dict()) for b in (child.children or [])]
        if prefix:
            _strip_media_prefix(children, prefix)

        quest_path = (npc_dir / rel).resolve()
        quest_path.parent.mkdir(parents=True, exist_ok=True)
        (quest_path.parent / "media").mkdir(parents=True, exist_ok=True)
        quest_doc = Document(title=title, blocks=children)
        bundle_project_media(quest_doc, quest_path.parent, media_base)
        _write_json(quest_path, quest_doc.to_dict())

        try:
            rel_out = str(quest_path.relative_to(npc_dir)).replace("\\", "/")
        except ValueError:
            rel_out = rel
        # Keep canvas metadata in sync (new embeds get path/caption after first save).
        child.path = rel_out
        child.caption = qid
        child.title = title
        out.append(
            {
                "id": qid,
                "title": title,
                "path": rel_out,
                "open": bool(child.open),
            }
        )
    return out
