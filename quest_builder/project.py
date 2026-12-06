"""Quest project tree: locations → NPCs → quest.json, plus mirror resolution."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from quest_builder.models import Block, Document

PROJECT_MARKER = "quest.project.json"
QUEST_NAMES = ("quest.json",)


@dataclass
class NpcEntry:
    location: str
    npc: str
    quest_path: Path
    media_dir: Path
    project_root: Path

    @property
    def rel_doc(self) -> str:
        """Path relative to project root using forward slashes."""
        try:
            return self.quest_path.resolve().relative_to(self.project_root.resolve()).as_posix()
        except ValueError:
            return self.quest_path.name


@dataclass
class ProjectIndex:
    root: Path
    npcs: list[NpcEntry]

    def by_npc(self, name: str) -> list[NpcEntry]:
        key = (name or "").casefold()
        return [n for n in self.npcs if n.npc.casefold() == key]

    def find_quest(self, rel_doc: str) -> Path | None:
        if not rel_doc:
            return None
        candidate = (self.root / Path(rel_doc.replace("\\", "/"))).resolve()
        try:
            candidate.relative_to(self.root.resolve())
        except ValueError:
            return None
        return candidate if candidate.is_file() else None


def _looks_like_npc_dir(folder: Path) -> Path | None:
    """Return quest.json path if this folder is an NPC quest package."""
    for name in QUEST_NAMES:
        direct = folder / name
        if direct.is_file():
            return direct
        page = folder / "page" / name
        if page.is_file():
            return page
    return None


def scan_project(root: str | Path) -> ProjectIndex:
    root_path = Path(root).resolve()
    npcs: list[NpcEntry] = []
    if not root_path.is_dir():
        return ProjectIndex(root=root_path, npcs=npcs)

    # Skip hidden / tooling folders.
    skip = {".git", ".cursor", "__pycache__", "node_modules", "dist"}
    try:
        locations = sorted(
            [p for p in root_path.iterdir() if p.is_dir() and p.name not in skip and not p.name.startswith(".")],
            key=lambda p: p.name.casefold(),
        )
    except OSError:
        return ProjectIndex(root=root_path, npcs=npcs)

    for loc in locations:
        # NPC may sit directly under root (flat) or under a location folder.
        quest = _looks_like_npc_dir(loc)
        if quest is not None:
            media = loc / "media"
            npcs.append(
                NpcEntry(
                    location="",
                    npc=loc.name,
                    quest_path=quest,
                    media_dir=media if media.is_dir() else loc,
                    project_root=root_path,
                )
            )
            continue
        try:
            children = sorted(
                [p for p in loc.iterdir() if p.is_dir() and not p.name.startswith(".")],
                key=lambda p: p.name.casefold(),
            )
        except OSError:
            continue
        for child in children:
            quest = _looks_like_npc_dir(child)
            if quest is None:
                continue
            media = child / "media"
            npcs.append(
                NpcEntry(
                    location=loc.name,
                    npc=child.name,
                    quest_path=quest,
                    media_dir=media if media.is_dir() else child,
                    project_root=root_path,
                )
            )
    return ProjectIndex(root=root_path, npcs=npcs)


def write_project_marker(root: str | Path, *, last_quest: str = "") -> Path:
    root_path = Path(root).resolve()
    marker = root_path / PROJECT_MARKER
    data = {"version": 1, "last_quest": last_quest or ""}
    marker.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return marker


def read_project_marker(root: str | Path) -> dict:
    marker = Path(root) / PROJECT_MARKER
    if not marker.is_file():
        return {}
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def rel_doc_for(quest_path: str | Path, project_root: str | Path) -> str:
    quest = Path(quest_path).resolve()
    root = Path(project_root).resolve()
    try:
        return quest.relative_to(root).as_posix()
    except ValueError:
        return quest.name


def npc_name_from_quest_path(quest_path: str | Path) -> str:
    path = Path(quest_path)
    # …/Npc/page/quest.json or …/Npc/quest.json
    if path.parent.name.casefold() == "page":
        return path.parent.parent.name
    return path.parent.name


def media_base_for_quest(quest_path: str | Path) -> str:
    path = Path(quest_path)
    if path.parent.name.casefold() == "page":
        return str(path.parent.parent)
    return str(path.parent)


def load_document(path: str | Path) -> Document | None:
    target = Path(path)
    if not target.is_file():
        return None
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return None
    try:
        return Document.from_dict(data)
    except (TypeError, ValueError):
        return None


def find_block_by_id(blocks: list[Block], block_id: str) -> Block | None:
    if not block_id:
        return None
    for block in blocks or []:
        if block.id == block_id:
            return block
        hit = find_block_by_id(block.children, block_id)
        if hit:
            return hit
        for item in block.items or []:
            hit = find_block_by_id(item.blocks, block_id)
            if hit:
                return hit
            hit = _find_in_list(item.children, block_id)
            if hit:
                return hit
    return None


def _find_in_list(nodes, block_id: str) -> Block | None:
    for node in nodes or []:
        hit = find_block_by_id(node.blocks, block_id)
        if hit:
            return hit
        hit = _find_in_list(node.children, block_id)
        if hit:
            return hit
    return None


def block_label(block: Block) -> str:
    if not block:
        return ""
    if block.type == "heading":
        return (block.text or "").strip()
    if block.type == "dropdown":
        return (block.title or "").strip()
    if block.type == "text":
        plain = (block.markdown or "").replace("<br>", " ").replace("<br/>", " ")
        # crude strip tags
        out = []
        skip = False
        for ch in plain:
            if ch == "<":
                skip = True
                continue
            if ch == ">":
                skip = False
                continue
            if not skip:
                out.append(ch)
        return "".join(out).strip()[:80]
    if block.type == "mirror":
        return (block.ref_title or block.title or "дзеркало").strip()
    return block.type


def resolve_mirror_block(
    project_root: str | Path,
    *,
    ref_doc: str,
    ref_block_id: str,
) -> tuple[Block | None, str]:
    """Return (source_block, media_base) or (None, "")."""
    index = scan_project(project_root)
    path = index.find_quest(ref_doc)
    if path is None and ref_doc:
        # Try matching by npc folder name in ref_doc.
        parts = Path(ref_doc.replace("\\", "/")).parts
        npc = parts[-2] if len(parts) >= 2 and parts[-1] == "quest.json" else ""
        if parts and parts[-1] == "quest.json" and len(parts) >= 3 and parts[-2].casefold() == "page":
            npc = parts[-3]
        for entry in index.by_npc(npc):
            path = entry.quest_path
            break
    if path is None:
        return None, ""
    doc = load_document(path)
    if not doc:
        return None, ""
    hit = find_block_by_id(doc.blocks, ref_block_id)
    return hit, media_base_for_quest(path)


def _absolutize_media(node, media_base: str) -> None:
    from quest_builder.thumbs import resolve_media_path

    if isinstance(node, dict):
        path = node.get("path")
        if isinstance(path, str) and path.strip() and node.get("type") in ("image", "video", "launch"):
            resolved = resolve_media_path(path.strip(), media_base)
            try:
                if Path(resolved).is_file():
                    node["path"] = str(Path(resolved).resolve())
            except OSError:
                pass
        for value in node.values():
            _absolutize_media(value, media_base)
    elif isinstance(node, list):
        for item in node:
            _absolutize_media(item, media_base)


def enrich_mirrors(payload: dict, project_root: str | Path | None) -> dict:
    """Attach resolved snapshots onto mirror blocks for the editor (not persisted)."""
    if not project_root or not isinstance(payload, dict):
        return payload

    def walk(blocks):
        for block in blocks or []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "mirror":
                src, media_base = resolve_mirror_block(
                    project_root,
                    ref_doc=str(block.get("refDoc") or block.get("ref_doc") or ""),
                    ref_block_id=str(block.get("refBlockId") or block.get("ref_block_id") or ""),
                )
                if src is not None:
                    snap = src.to_dict()
                    _absolutize_media(snap, media_base)
                    block["resolved"] = snap
                    block["resolvedMediaBase"] = media_base
                    if not block.get("refTitle") and not block.get("ref_title"):
                        block["refTitle"] = block_label(src)
                else:
                    block["resolved"] = None
                    block["resolvedMediaBase"] = ""
            walk(block.get("children") or [])
            for item in block.get("items") or []:
                if isinstance(item, dict):
                    walk(item.get("blocks") or [])
                    walk_list(item.get("children") or [])

    def walk_list(nodes):
        for node in nodes or []:
            if isinstance(node, dict):
                walk(node.get("blocks") or [])
                walk_list(node.get("children") or [])

    walk(payload.get("blocks") or [])
    return payload


def strip_resolved(payload: dict) -> dict:
    """Remove ephemeral resolved* keys before save."""

    def walk(node):
        if isinstance(node, dict):
            node.pop("resolved", None)
            node.pop("resolvedMediaBase", None)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(payload)
    return payload


def materialize_mirrors(doc: Document, project_root: str | Path | None) -> Document:
    """Deep-ish copy: replace mirror blocks with a marked dropdown of resolved content."""
    from copy import deepcopy

    out = Document.from_dict(deepcopy(doc.to_dict()))
    if not project_root:
        return out

    def convert(blocks: list[Block]) -> list[Block]:
        result: list[Block] = []
        for block in blocks or []:
            if block.type == "mirror":
                src, _media = resolve_mirror_block(
                    project_root,
                    ref_doc=block.ref_doc,
                    ref_block_id=block.ref_block_id,
                )
                owner = block.ref_npc or "NPC"
                title = block.ref_title or (block_label(src) if src else "втрата джерела")
                badge = f"↗ {owner} · {title}"
                if src is None:
                    result.append(
                        Block(
                            type="dropdown",
                            title=badge,
                            open=True,
                            color="#E255A1",
                            children=[
                                Block(
                                    type="text",
                                    markdown="<p><i>Джерело дзеркала не знайдено.</i></p>",
                                )
                            ],
                        )
                    )
                else:
                    cloned = Block.from_dict(src.to_dict())
                    result.append(
                        Block(
                            type="dropdown",
                            title=badge,
                            open=True,
                            color="#E255A1",
                            children=[cloned],
                        )
                    )
                continue
            block.children = convert(block.children)
            for item in block.items or []:
                item.blocks = convert(item.blocks)
                _convert_list(item.children)
            result.append(block)
        return result

    def _convert_list(nodes):
        for node in nodes or []:
            node.blocks = convert(node.blocks)
            _convert_list(node.children)

    out.blocks = convert(out.blocks)
    return out
