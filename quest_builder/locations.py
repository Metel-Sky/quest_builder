"""Load and normalize docs/locations.json for the Місце picker.

Expected shape (project ``docs/locations.json``):

- Top keys: Ukrainian area names (Вулиця Шевченка, Коледж, …).
- Node value is either:
  - a string technical id: ``"Кухня": "home.kitchen"``
  - an object with optional ``id`` / ``image`` and nested children.
- Intermediate folders may omit ``id`` (e.g. ``Дім``, ``Коледж``) — expand-only in the UI.
- Same Ukrainian name nested under itself is still collapsed into one row
  (e.g. Набережна → Набережна).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

# Not tree children — metadata on a location object.
_META_KEYS = {"id", "image", "cardimage"}


@dataclass
class LocNode:
    label: str
    id: str = ""
    image: str = ""
    path: str = ""
    children: list[LocNode] = field(default_factory=list)
    # Extra technical ids collapsed from same-UA nesting (for lookup / old quests).
    alias_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "label": self.label,
            "id": self.id,
            "image": self.image,
            "path": self.path,
            "children": [child.to_dict() for child in self.children],
        }


def locations_path(project_root: str | Path) -> Path:
    return Path(project_root).resolve() / "docs" / "locations.json"


def load_project_locations(project_root: str | Path | None) -> tuple[list[dict], dict[str, dict]]:
    """Return (tree_as_dicts, by_id) from ``{root}/docs/locations.json``.

    ``by_id`` maps technical id → {label, path, image}.
    Missing/invalid file → empty tree.
    """
    if not project_root:
        return [], {}
    path = locations_path(project_root)
    if not path.is_file():
        return [], {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return [], {}
    if not isinstance(raw, dict):
        return [], {}
    roots = parse_locations(raw)
    by_id: dict[str, dict] = {}
    _index_nodes(roots, by_id)
    return [node.to_dict() for node in roots], by_id


def parse_locations(data: dict) -> list[LocNode]:
    if not isinstance(data, dict):
        return []
    roots: list[LocNode] = []
    for label, value in data.items():
        name = str(label or "").strip()
        if not name or name.casefold() in _META_KEYS:
            continue
        roots.append(_parse_node(name, value, []))
    return roots


def _parse_node(label: str, value, path_parts: list[str]) -> LocNode:
    parts = path_parts + [label]
    path = " / ".join(parts)
    if isinstance(value, str):
        return LocNode(label=label, id=value.strip(), image="", path=path, children=[])
    if not isinstance(value, dict):
        return LocNode(label=label, id="", image="", path=path, children=[])

    # Unwrap nested objects/leaves that repeat this Ukrainian name into one row.
    seen_ids: list[str] = []
    image = ""
    child_items: list[tuple[str, object]] = []
    queue: list[dict] = [value]
    while queue:
        cur = queue.pop(0)
        cid = str(cur.get("id") or "").strip()
        if cid and cid not in seen_ids:
            seen_ids.append(cid)
        img = str(cur.get("image") or "").strip()
        if img and not image:
            image = img
        for key, child_val in cur.items():
            name = str(key or "").strip()
            if not name or name.casefold() in _META_KEYS:
                continue
            if name == label:
                if isinstance(child_val, str):
                    leaf_id = child_val.strip()
                    if leaf_id and leaf_id not in seen_ids:
                        seen_ids.append(leaf_id)
                    continue
                if isinstance(child_val, dict):
                    queue.append(child_val)
                    continue
                continue
            child_items.append((name, child_val))

    node_id = _choose_collapsed_id(seen_ids)
    alias_ids = [pid for pid in seen_ids if pid != node_id]
    children = [_parse_node(name, child_val, parts) for name, child_val in child_items]
    return LocNode(
        label=label,
        id=node_id,
        image=image,
        path=path,
        children=children,
        alias_ids=alias_ids,
    )


def _choose_collapsed_id(ids: list[str]) -> str:
    """Pick the primary id when several were merged from the same UA label.

    Prefer ``*.block`` when present (legacy Street Block); otherwise the
    deepest / last id collected while unwrapping.
    """
    if not ids:
        return ""
    for pid in ids:
        tail = pid.rsplit(".", 1)[-1].casefold()
        if tail == "block":
            return pid
    return ids[-1]


def _index_nodes(nodes: list[LocNode], by_id: dict[str, dict]) -> None:
    for node in nodes:
        info = {
            "label": node.label,
            "path": node.path,
            "image": node.image,
        }
        for pid in (node.id, *node.alias_ids):
            if pid and pid not in by_id:
                by_id[pid] = info
        if node.children:
            _index_nodes(node.children, by_id)
