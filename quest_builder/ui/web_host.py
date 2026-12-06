"""HTML document-flow editor hosted in QWebEngineView."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QDragEnterEvent, QDropEvent
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QVBoxLayout, QWidget

from quest_builder.models import MIME_FILE, MIME_NEW, VIDEO_EXT, Block, Document, kind_of, make_block
from quest_builder.thumbs import exported_preview, resolve_media_path
from quest_builder.ui.dnd import claim_file_drop, paths_from_mime
from quest_builder.ui.inline_video import InlineVideoOverlay
from quest_builder.ui.media_scheme import MediaSchemeHandler, media_url


def editor_index() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        bundled = Path(sys._MEIPASS) / "quest_builder" / "web_editor" / "index.html"
        if bundled.is_file():
            return bundled
    return Path(__file__).resolve().parent.parent / "web_editor" / "index.html"


class EditorBridge(QObject):
    changed = Signal(str)
    selection = Signal(str)
    stats = Signal(int, int)
    page_ready = Signal()
    need_thumb = Signal(str, str, str)
    insert_kind = Signal(str, str, int)
    want_checkpoint = Signal()
    block_clipboard = Signal(str)
    want_play_video = Signal(str, float, float, float, float)
    want_stop_video = Signal()
    want_layout_video = Signal(str, float, float, float, float)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

    @Slot()
    def ready(self) -> None:
        self.page_ready.emit()

    @Slot(str, float, float, float, float)
    def playVideo(self, block_id: str, x: float, y: float, w: float, h: float) -> None:  # noqa: N802
        self.want_play_video.emit(block_id or "", float(x), float(y), float(w), float(h))

    @Slot()
    def stopVideo(self) -> None:  # noqa: N802
        self.want_stop_video.emit()

    @Slot(str, float, float, float, float)
    def layoutVideo(self, block_id: str, x: float, y: float, w: float, h: float) -> None:  # noqa: N802
        """Reposition the Qt overlay after scroll / HTML frame resize."""
        self.want_layout_video.emit(block_id or "", float(x), float(y), float(w), float(h))

    @Slot(str)
    def documentChanged(self, payload: str) -> None:  # noqa: N802
        self.changed.emit(payload)

    @Slot(str)
    def selectionChanged(self, payload: str) -> None:  # noqa: N802
        self.selection.emit(payload)

    @Slot(int, int)
    def statsChanged(self, blocks: int, media: int) -> None:  # noqa: N802
        self.stats.emit(blocks, media)

    @Slot(str, str, str)
    def requestThumb(self, block_id: str, path: str, kind: str) -> None:  # noqa: N802
        self.need_thumb.emit(block_id, path, kind)

    @Slot(str, str, int)
    def insertKindAt(self, kind: str, path_json: str, index: int) -> None:  # noqa: N802
        self.insert_kind.emit(kind, path_json, index)

    @Slot()
    def checkpoint(self) -> None:
        self.want_checkpoint.emit()

    @Slot(str)
    def setBlockClipboard(self, payload: str) -> None:  # noqa: N802
        self.block_clipboard.emit(payload or "[]")

    @Slot()
    def clearBlockClipboard(self) -> None:  # noqa: N802
        self.block_clipboard.emit("[]")

    @Slot(int)
    def scrollChanged(self, y: int) -> None:  # noqa: N802
        """Viewport scroll — keep on the document without marking dirty."""
        host = self.parent()
        setter = getattr(host, "set_scroll_y", None)
        if callable(setter):
            setter(int(y or 0))

    @Slot(result=str)
    def getBlockClipboard(self) -> str:  # noqa: N802
        host = self.parent()
        getter = getattr(getattr(host, "host", None), "get_block_clipboard", None)
        if callable(getter):
            return str(getter() or "[]")
        return "[]"

    @Slot(result=str)
    def getQuestContext(self) -> str:  # noqa: N802
        host = self.parent()
        getter = getattr(getattr(host, "host", None), "quest_context", None)
        if callable(getter):
            try:
                return json.dumps(getter() or {}, ensure_ascii=False)
            except Exception:
                return "{}"
        return "{}"

    @Slot(str, str)
    def openMirrorOwner(self, ref_doc: str, ref_block_id: str) -> None:  # noqa: N802
        host = self.parent()
        opener = getattr(getattr(host, "host", None), "open_mirror_owner", None)
        if callable(opener):
            opener(str(ref_doc or ""), str(ref_block_id or ""))

    @Slot(str, result=str)
    def resolveMirrorsPayload(self, payload: str) -> str:  # noqa: N802
        """Re-enrich mirror blocks in a document JSON string."""
        host = self.parent()
        root = getattr(host, "_game_project_root", "") or ""
        try:
            data = json.loads(payload or "{}")
        except json.JSONDecodeError:
            return payload or "{}"
        if not isinstance(data, dict):
            return payload or "{}"
        try:
            from quest_builder.project import enrich_mirrors

            enrich_mirrors(data, root)
            return json.dumps(data, ensure_ascii=False)
        except Exception:
            return payload or "{}"


def _find(blocks: list[Block], bid: str, parent: Block | None = None):
    for index, block in enumerate(blocks or []):
        if block.id == bid:
            return block, blocks, index, parent
        hit = _find(block.children, bid, block)
        if hit:
            return hit
        for item in block.items or []:
            hit = _find(item.blocks, bid, block)
            if hit:
                return hit
            hit = _find_list(item.children, bid, block)
            if hit:
                return hit
    return None


def _find_list(nodes, bid: str, parent: Block):
    for node in nodes or []:
        hit = _find(node.blocks, bid, parent)
        if hit:
            return hit
        hit = _find_list(node.children, bid, parent)
        if hit:
            return hit
    return None


def _contains(block: Block, bid: str) -> bool:
    if block.id == bid:
        return True
    for child in block.children or []:
        if _contains(child, bid):
            return True
    for item in block.items or []:
        for nested in item.blocks or []:
            if _contains(nested, bid):
                return True
        for child in item.children or []:
            for nested in child.blocks or []:
                if _contains(nested, bid):
                    return True
    return False


def _path_for_list(parent: Block | None) -> dict:
    if parent is None:
        return {"path": "root", "parentId": "", "depth": 0}
    return {"path": f"block:{parent.id}", "parentId": parent.id, "depth": 1}


class WebEditorHost(QWidget):
    def __init__(self, host) -> None:
        super().__init__()
        self.host = host
        self._doc = Document()
        self._selected: list[str] = []
        self._blocks = 0
        self._media = 0
        self._page_ready = False
        self._pending_load: tuple[dict, str] | None = None
        self._media_base = ""
        self._game_project_root = ""
        self._thumb_wait: dict[str, list[str]] = {}
        self._play_urls: dict[str, str] = {}
        self._video_overlay: InlineVideoOverlay | None = None
        self._video_playing_id = ""
        self._video_resize_lock = False

        self.bridge = EditorBridge(self)
        self.bridge.changed.connect(self._on_changed)
        self.bridge.selection.connect(self._on_selection)
        self.bridge.stats.connect(self._on_stats)
        self.bridge.page_ready.connect(self._on_ready)
        self.bridge.need_thumb.connect(self._on_thumb)
        self.bridge.insert_kind.connect(self._on_insert_kind)
        self.bridge.want_checkpoint.connect(lambda: self.host.checkpoint())
        self.bridge.block_clipboard.connect(self._on_block_clipboard)
        # ffmpeg muted overlay (no Qt Multimedia / no HTML5 H.264).
        self.bridge.want_play_video.connect(self.play_inline_video)
        self.bridge.want_stop_video.connect(self.stop_inline_video)
        self.bridge.want_layout_video.connect(self.layout_inline_video)

        self.view = QWebEngineView(self)
        # Own profile per editor so qbmedia:// handlers do not clobber each other
        # when several quest tabs are open.
        self._profile = QWebEngineProfile(f"quest-tab-{id(self)}", self)
        self._media_handler = MediaSchemeHandler(self)
        self._profile.installUrlSchemeHandler(b"qbmedia", self._media_handler)
        page = QWebEnginePage(self._profile, self.view)
        # Match window root so square WebEngine ears outside the rounded plate blend.
        page.setBackgroundColor(QColor("#1b1b1d"))
        self.view.setPage(page)
        settings = self.view.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)

        channel = QWebChannel(self.view.page())
        channel.registerObject("host", self.bridge)
        self.view.page().setWebChannel(channel)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view)

        self.setAcceptDrops(True)
        self.view.setAcceptDrops(True)
        self.view.installEventFilter(self)

        self.view.load(QUrl.fromLocalFile(str(editor_index())))

        thumbs = getattr(host, "thumbs", None)
        if thumbs is not None:
            thumbs.ready.connect(self._thumb_ready)

    def _run(self, script: str, callback=None) -> None:
        if callback is None:
            self.view.page().runJavaScript(script)
        else:
            self.view.page().runJavaScript(script, callback)

    def _on_ready(self) -> None:
        self._page_ready = True
        if self._pending_load is not None:
            data, base = self._pending_load
            self._pending_load = None
            self.load_document(data, base)
        else:
            self.load_document(self._doc.to_dict(), getattr(self.host, "_media_base", "") or "")

    def set_game_project_root(self, root: str) -> None:
        next_root = root or ""
        if next_root == (self._game_project_root or ""):
            return
        self._game_project_root = next_root
        # Re-enrich open document mirrors when project root appears/changes.
        if self._page_ready and self._doc.blocks:
            self.load_document(self._doc, self._media_base)

    def load_document(self, data: dict | Document, media_base: str = "") -> None:
        self.stop_inline_video(restore=False)
        if isinstance(data, Document):
            self._doc = data
            payload = data.to_dict()
        else:
            self._doc = Document.from_dict(data)
            payload = self._doc.to_dict()
        self._media_base = media_base or getattr(self.host, "_media_base", "") or ""
        root = self._game_project_root or getattr(self.host, "game_project_root", "") or ""
        if root:
            try:
                from quest_builder.project import enrich_mirrors

                enrich_mirrors(payload, root)
            except Exception:
                pass
        self._thumb_wait.clear()
        self._play_urls.clear()
        if not self._page_ready:
            self._pending_load = (payload, self._media_base)
            return
        script = (
            "window.editorAPI.load("
            f"{json.dumps(payload, ensure_ascii=False)},"
            f"{json.dumps(self._media_base)}"
            ");"
        )
        self._run(script)
        # Thumbs after the page has swapped the document (and cleared its media cache).
        QTimer.singleShot(0, self.refresh_media)

    def document(self) -> Document:
        return self._doc

    def fetch_document(self, callback) -> None:
        def _done(raw) -> None:
            try:
                self._doc = Document.from_dict(json.loads(raw or "{}"))
            except (TypeError, ValueError, json.JSONDecodeError):
                pass
            callback(self._doc)

        self._run("window.editorAPI.getDocument()", _done)

    def _on_changed(self, payload: str) -> None:
        try:
            self._doc = Document.from_dict(json.loads(payload))
        except (TypeError, ValueError, json.JSONDecodeError):
            return
        playing = self._video_playing_id
        if playing and _find(self._doc.blocks, playing) is None:
            self.stop_inline_video(restore=False)
        notify = getattr(self.host, "notify_changed", None)
        if notify:
            notify()

    def _on_selection(self, payload: str) -> None:
        try:
            self._selected = list(json.loads(payload))
        except (TypeError, ValueError, json.JSONDecodeError):
            self._selected = []

    def _on_stats(self, blocks: int, media: int) -> None:
        self._blocks = int(blocks)
        self._media = int(media)
        refresh = getattr(self.host, "_refresh_chrome", None)
        if refresh:
            refresh()

    def block_count(self) -> int:
        return self._blocks

    def media_count(self) -> int:
        return self._media

    def selected_ids(self) -> list[str]:
        return list(self._selected)

    def focus_title(self) -> None:
        self._run("window.editorAPI.focusTitle()")

    def _on_block_clipboard(self, payload: str) -> None:
        handler = getattr(self.host, "set_block_clipboard", None)
        if callable(handler):
            handler(payload or "[]")

    def apply_block_clipboard(self, payload: str) -> None:
        """Push shared block clipboard into this page's JS state."""
        self._run(f"window.editorAPI.setBlockClipboard({json.dumps(payload or '[]')})")

    def delete_blocks(self, ids: list[str]) -> None:
        clean = [str(item) for item in ids if item]
        if not clean:
            return
        if self._video_playing_id in clean:
            self.stop_inline_video(restore=False)
        for bid in clean:
            self._play_urls.pop(bid, None)
        self._run(f"window.editorAPI.deleteBlocks({json.dumps(clean)})")

    def insert_block(self, block: Block, path: dict | None = None, index: int | None = None) -> None:
        path = path or {"path": "root", "parentId": "", "depth": 0}
        at = len(self._doc.blocks) if index is None else index
        script = (
            "window.editorAPI.insertBlock("
            f"{json.dumps(block.to_dict(), ensure_ascii=False)},"
            f"{json.dumps(path, ensure_ascii=False)},"
            f"{int(at)}"
            ");"
        )
        self._run(script)

    def replace_document(self, data: dict | Document) -> None:
        self.load_document(data, getattr(self.host, "_media_base", "") or "")

    def _on_insert_kind(self, kind: str, path_json: str, index: int) -> None:
        self.host.checkpoint()
        block = make_block(kind)
        try:
            path = json.loads(path_json) if path_json else {"path": "root"}
        except json.JSONDecodeError:
            path = {"path": "root"}
        self.insert_block(block, path, index)

    def add_block(self, kind: str) -> None:
        """Palette insert with Дія / крок / nest rules on the JSON tree."""
        self.host.checkpoint()
        block = make_block(kind)
        selected = self._selected[0] if self._selected else None
        hit = _find(self._doc.blocks, selected) if selected else None

        if kind == "q_action" and hit is not None:
            node, lst, index, parent = hit
            cursor = node
            cur_list, cur_index, cur_parent = lst, index, parent
            while cursor is not None:
                if (cursor.title or "").startswith("Дія"):
                    self.insert_block(block, _path_for_list(cur_parent), cur_index + 1)
                    return
                if cur_parent is None:
                    break
                up = _find(self._doc.blocks, cur_parent.id)
                if not up:
                    break
                cursor, cur_list, cur_index, cur_parent = up

        if kind in ("q_quest_template", "q_quest_example", "q_start", "q_step", "q_step_next", "q_end"):
            if selected:
                for i, root_b in enumerate(self._doc.blocks):
                    if root_b.id == selected or _contains(root_b, selected):
                        self.insert_block(block, {"path": "root", "parentId": "", "depth": 0}, i + 1)
                        return
            self.insert_block(block, {"path": "root", "parentId": "", "depth": 0}, len(self._doc.blocks))
            return

        if hit is not None:
            node, lst, index, parent = hit
            if node.type == "dropdown":
                node.open = True
                self.insert_block(
                    block,
                    {"path": f"block:{node.id}", "parentId": node.id, "depth": 1},
                    len(node.children or []),
                )
                return
            self.insert_block(block, _path_for_list(parent), index + 1)
            return

        self.insert_block(block, {"path": "root", "parentId": "", "depth": 0}, len(self._doc.blocks))

    def _push_thumb(self, block_id: str, image_path: Path | None, play_url: str = "", missing: str = "") -> None:
        # Prefer qbmedia:// over data-URLs so opening a quest with many clips stays light.
        url = ""
        if image_path is not None and image_path.is_file():
            url = media_url(image_path)
        if not url and not play_url and not missing:
            return
        kind = "video" if play_url else "image"
        self._run(
            "window.setThumb("
            f"{json.dumps(block_id)},"
            f"{json.dumps(url)},"
            f"{json.dumps(kind)},"
            f"{json.dumps(play_url)},"
            f"{json.dumps(missing)}"
            ");"
        )

    def _remember_wait(self, key: str, block_id: str) -> None:
        if not key:
            return
        bucket = self._thumb_wait.setdefault(key, [])
        if block_id not in bucket:
            bucket.append(block_id)

    def _on_thumb(self, block_id: str, path: str, kind: str) -> None:
        base = self._media_base or getattr(self.host, "_media_base", "") or ""
        resolved = resolve_media_path(path, base)
        self._remember_wait(resolved, block_id)
        self._remember_wait(path, block_id)
        source = Path(resolved)
        play_url = ""
        if source.is_file() and source.suffix.lower() in VIDEO_EXT:
            # Marker for ▶ — playback is Qt Multimedia (WebEngine has no H.264).
            play_url = media_url(source)
            self._play_urls[block_id] = play_url
        preview = exported_preview(path, base)
        if preview:
            self._push_thumb(block_id, Path(preview), play_url=play_url)
            return
        if source.is_file():
            suffix = source.suffix.lower()
            if suffix in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}:
                self._push_thumb(block_id, source)
                return
        thumbs = getattr(self.host, "thumbs", None)
        if thumbs is not None and resolved and source.is_file():
            thumbs.request(resolved)
            if play_url:
                self._push_thumb(block_id, None, play_url=play_url)
            return
        if play_url:
            self._push_thumb(block_id, None, play_url=play_url)
            return
        self._push_thumb(block_id, None, missing=path or resolved or "файл")

    def _thumb_ready(self, path: str, png: str, error: str) -> None:
        ids = list(self._thumb_wait.get(path) or [])
        if not ids or not png:
            return
        shot = Path(png)
        if not shot.is_file():
            return
        for block_id in ids:
            play_url = self._play_urls.get(block_id, "")
            self._push_thumb(block_id, shot, play_url=play_url)

    def play_inline_video(self, block_id: str, x: float, y: float, w: float, h: float) -> None:
        self.stop_inline_video(restore=False)
        hit = _find(self._doc.blocks, block_id)
        if hit is None:
            return
        block = hit[0]
        path = resolve_media_path(block.path or "", self._media_base)
        source = Path(path)
        if not source.is_file():
            return
        if self._video_overlay is None:
            self._video_overlay = InlineVideoOverlay(self.view)
            self._video_overlay.closed.connect(self._on_inline_video_closed)
            self._video_overlay.resized.connect(self._on_inline_video_resized)
            self._video_overlay.resize_finished.connect(self._on_inline_video_resize_finished)
        self._video_playing_id = block_id
        self._video_overlay.setGeometry(
            max(0, int(x)),
            max(0, int(y)),
            max(140, int(w)),
            max(90, int(h)),
        )
        self._video_overlay.play(str(source), block_id)

    def layout_inline_video(self, block_id: str, x: float, y: float, w: float, h: float) -> None:
        if self._video_resize_lock:
            return
        if not block_id or block_id != self._video_playing_id:
            return
        overlay = self._video_overlay
        if overlay is None or not overlay.isVisible():
            return
        view_w = max(1, self.view.width())
        view_h = max(1, self.view.height())
        # If the HTML frame left the viewport, tuck the overlay away (don't leave a ghost).
        if x + w < 0 or y + h < 0 or x > view_w or y > view_h:
            nx, ny, nw, nh = 0, 0, 1, 1
        else:
            nx = max(0, int(x))
            ny = max(0, int(y))
            nw = max(140, int(w))
            nh = max(90, int(h))
        geo = overlay.geometry()
        if abs(geo.x() - nx) < 2 and abs(geo.y() - ny) < 2 and abs(geo.width() - nw) < 2 and abs(geo.height() - nh) < 2:
            return
        overlay.setGeometry(nx, ny, nw, nh)

    def stop_inline_video(self, *, restore: bool = True) -> None:
        overlay = self._video_overlay
        block_id = self._video_playing_id
        self._video_playing_id = ""
        self._video_resize_lock = False
        if overlay is not None:
            overlay.stop(emit_closed=False)
        if restore and block_id:
            self._run(
                "window.endPlayingMedia && "
                f"window.endPlayingMedia({json.dumps(block_id)});"
            )

    def _on_inline_video_closed(self, block_id: str) -> None:
        self._video_playing_id = ""
        self._video_resize_lock = False
        if block_id:
            self._run(
                "window.endPlayingMedia && "
                f"window.endPlayingMedia({json.dumps(block_id)});"
            )

    def _on_inline_video_resized(self, block_id: str, width: int) -> None:
        """Remember width in the doc while dragging — no HTML/JS until release."""
        if not block_id or block_id != self._video_playing_id:
            return
        self._video_resize_lock = True
        width = max(100, min(1100, int(width)))
        hit = _find(self._doc.blocks, block_id)
        if hit is not None:
            hit[0].media_width = width

    def _on_inline_video_resize_finished(self, block_id: str, width: int) -> None:
        self._on_inline_video_resized(block_id, width)
        self._video_resize_lock = False
        if not block_id or block_id != self._video_playing_id:
            return
        width = max(100, min(1100, int(width)))
        # One DOM sync after the drag — live updates during drag made playback stutter.
        self._run(
            "window.setPlayingMediaWidth && "
            f"window.setPlayingMediaWidth({json.dumps(block_id)}, {int(width)}, true);"
        )
        checkpoint = getattr(self.host, "checkpoint", None)
        if callable(checkpoint):
            checkpoint()
        notify = getattr(self.host, "notify_changed", None)
        if callable(notify):
            notify()

    def refresh_media(self) -> None:
        self.stop_inline_video(restore=False)
        for block in self._walk(self._doc.blocks):
            if block.type in ("image", "video", "launch") and block.path:
                self._on_thumb(block.id, block.path, block.type)

    def _walk(self, blocks):
        for block in blocks or []:
            yield block
            yield from self._walk(block.children)
            for item in block.items or []:
                yield from self._walk(item.blocks)
                yield from self._walk_list(item.children)

    def _walk_list(self, nodes):
        for node in nodes or []:
            yield from self._walk(node.blocks)
            yield from self._walk_list(node.children)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        # Only steal palette/file drops. Internal HTML5 block moves must reach the page.
        if watched is self.view and event.type() in (
            QEvent.Type.DragEnter,
            QEvent.Type.DragMove,
            QEvent.Type.Drop,
        ):
            mime = event.mimeData()
            external = (
                mime.hasFormat(MIME_NEW)
                or mime.hasFormat(MIME_FILE)
                or bool(paths_from_mime(mime))
            )
            if not external:
                return False
            if event.type() == QEvent.Type.Drop:
                self._handle_drop(event)
            else:
                self._accept_drag(event)
            return True
        return super().eventFilter(watched, event)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        self._accept_drag(event)

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        self._accept_drag(event)

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        self._handle_drop(event)

    def _accept_drag(self, event) -> None:
        mime = event.mimeData()
        if mime.hasFormat(MIME_NEW) or mime.hasFormat(MIME_FILE) or paths_from_mime(mime):
            event.acceptProposedAction()
            return
        event.ignore()

    def _handle_drop(self, event) -> None:
        mime = event.mimeData()
        pos = event.position().toPoint()
        x, y = int(pos.x()), int(pos.y())
        self.host.checkpoint()

        def place(block: Block) -> None:
            def _done(raw) -> None:
                try:
                    target = json.loads(raw or "{}")
                except (TypeError, ValueError, json.JSONDecodeError):
                    target = {}
                path = {
                    "path": target.get("path") or "root",
                    "parentId": target.get("parentId") or "",
                    "depth": int(target.get("depth") or 0),
                }
                index = target.get("index")
                if index is None:
                    index = len(self._doc.blocks)
                self.insert_block(block, path, int(index))

            self._run(f"window.editorAPI.dropTargetAt({x}, {y})", _done)

        if mime.hasFormat(MIME_NEW):
            kind = bytes(mime.data(MIME_NEW)).decode("utf-8")
            place(make_block(kind))
            event.acceptProposedAction()
            return
        paths = paths_from_mime(mime)
        if len(paths) == 1:
            kind = kind_of(paths[0])
            if kind:
                if mime.hasFormat(MIME_FILE):
                    claim_file_drop(mime)
                block = make_block(kind)
                block.path = paths[0]
                place(block)
                event.acceptProposedAction()
                return
        event.ignore()
