from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import string
import sys

from PySide6.QtCore import QEventLoop, QProcess, QSettings, QThread, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QCloseEvent, QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from quest_builder.export_quest import (
    PAGE_DIR,
    assemble,
    bundle_project_media,
    merge_tree,
    quest_media_base,
    safe_folder_name,
)
from quest_builder.models import Document, make_block
from quest_builder.npc_home import (
    add_quest_to_npc,
    ensure_npc_home,
    has_npc_home,
    is_npc_json,
    list_project_npc_names,
    load_npc_home,
    looks_like_npc_home_document,
    npc_dir_from_path,
    package_quest_npc_dir,
    resolve_npc_home_dir,
    resolve_quest_path,
    save_npc_home,
)
from quest_builder.project import (
    _looks_like_npc_dir,
    read_project_marker,
    rel_doc_for,
    scan_project,
    strip_resolved,
    write_project_marker,
)
from quest_builder.housekeep import run_housekeep
from quest_builder.thumbs import resolve_media_path
from quest_builder.ui.app_header import AppHeader
from quest_builder.ui.file_browser import FileBrowser
from quest_builder.ui.palette import Palette
from quest_builder.ui.project_tree import ProjectTree
from quest_builder.ui.quest_workspace import QuestSession, QuestWorkspace
from quest_builder.ui.thumb_hub import ThumbHub


def default_dir() -> str:
    for candidate in (
        Path.home() / "Desktop" / "будинки",
        Path.home() / "Desktop",
        Path.home(),
    ):
        if candidate.is_dir():
            return str(candidate)
    return str(Path.home())


def default_google_drive_dir() -> str:
    """Best-effort local Google Drive / My Drive folder (Drive for desktop)."""
    home = Path.home()
    candidates: list[Path] = [
        home / "Google Drive",
        home / "My Drive",
        home / "GoogleDrive",
        home / "Google Drive Streaming" / "My Drive",
    ]
    # Streaming mode often mounts as G:\My Drive (never suggest a bare drive root).
    for letter in string.ascii_uppercase:
        root = Path(f"{letter}:/")
        try:
            if not root.exists():
                continue
        except OSError:
            continue
        candidates.extend(
            [
                root / "My Drive",
                root / "Google Drive",
            ]
        )
    for candidate in candidates:
        try:
            if candidate.is_dir():
                return str(candidate)
        except OSError:
            continue
    return ""


def drive_mirror_destination(
    local_path: str | Path,
    project_root: str | Path | None,
    drive_root: str | Path,
) -> Path:
    """Map a local quest folder onto Google Drive, 1:1 from the project root name.

    Example:
      local   C:/…/Have_it_all Quests/foo/MyQuest
      drive   G:/My Drive
      →       G:/My Drive/Have_it_all Quests/foo/MyQuest
    """
    local = Path(local_path).resolve()
    drive = Path(drive_root).resolve()
    if not project_root:
        return drive / local.name
    project = Path(project_root).resolve()
    project_name = project.name
    if drive.name.casefold() == project_name.casefold():
        drive_project = drive
    else:
        drive_project = drive / project_name
    try:
        rel = local.relative_to(project)
    except ValueError:
        return drive_project / local.name
    return drive_project / rel


def _copy_quest_folder(source: Path, destination: Path, progress=None) -> Path:
    """Mirror an already-assembled quest folder into another parent location."""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if progress is not None:
        progress(f"Копіюю в {destination.parent.name}…")
    destination.mkdir(parents=True, exist_ok=True)
    dest_page = destination / PAGE_DIR
    dest_page.mkdir(parents=True, exist_ok=True)
    src_page = source / PAGE_DIR
    md = source / "quest.md"
    if md.is_file():
        try:
            shutil.copy2(md, destination / "quest.md")
        except OSError:
            pass
    for name in ("quest.html", "quest.json", "quest.game.json"):
        src = src_page / name
        if not src.is_file():
            # Older assemblies kept these at the quest root.
            src = source / name
        if src.is_file():
            try:
                shutil.copy2(src, dest_page / name)
            except OSError:
                pass
        legacy = destination / name
        if legacy.is_file():
            try:
                legacy.unlink()
            except OSError:
                pass
    # Never wipe destination media — only add files that are not there yet.
    src_media = source / "media"
    if src_media.is_dir():
        merge_tree(src_media, destination / "media", skip_existing=True)
    return destination


class _ExportThread(QThread):
    progress = Signal(str)
    succeeded = Signal(object)  # list[str] of assembled folder paths
    failed = Signal(str)

    def __init__(
        self,
        document: Document,
        local_parent: str,
        media_base: str = "",
        drive_dest: str | None = None,
        *,
        destination: str | None = None,
    ) -> None:
        super().__init__()
        self.document = document
        self.local_parent = str(local_parent or "").strip()
        self.media_base = media_base
        self.drive_dest = str(drive_dest).strip() if drive_dest else ""
        self.destination = str(destination).strip() if destination else ""

    def run(self) -> None:
        try:
            if not self.local_parent and not self.destination:
                raise OSError("Не вказано папки для збірки.")
            primary = assemble(
                self.document,
                Path(self.local_parent or self.destination),
                self.progress.emit,
                self.media_base,
                destination=Path(self.destination) if self.destination else None,
            )
            paths = [str(primary)]
            warnings: list[str] = []
            if self.drive_dest:
                dest = Path(self.drive_dest)
                # Same folder as local → nothing extra to copy.
                try:
                    same = dest.resolve() == primary.resolve()
                except OSError:
                    same = False
                if not same:
                    try:
                        copied = _copy_quest_folder(primary, dest, self.progress.emit)
                        paths.append(str(copied))
                    except OSError as exc:
                        # Drive sync often locks media/previews — local copy already OK.
                        warnings.append(str(exc))
                        if self.progress is not None:
                            self.progress.emit(
                                "Локально готово; Google Диск ще зайнятий синком…"
                            )
            self.succeeded.emit({"paths": paths, "warnings": warnings})
        except Exception as exc:
            self.failed.emit(str(exc))


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self._export_dir = ""
        self._export_drive_dir = ""
        self._export_to_drive = True
        self._last_project_path = ""
        self.game_project_root = ""
        self.locations_tree: list = []
        self.locations_by_id: dict = {}
        self._locations_mtime: float | None = None
        self._export: _ExportThread | None = None
        self._progress: QProgressDialog | None = None
        self._split_ready = False
        self._did_split = False
        self._title_focused = False
        self._exit_confirmed = False

        self.thumbs = ThumbHub()
        self.header = AppHeader()
        self.palette = Palette()
        self.project_tree = ProjectTree()
        self.workspace = QuestWorkspace(self)
        self.browser1 = FileBrowser("Каталог 1", self.thumbs)
        self.browser2 = FileBrowser("Каталог 2", self.thumbs)

        self.left_stack = QStackedWidget()
        self.left_stack.setObjectName("leftStack")
        self.left_stack.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.left_stack.addWidget(self.project_tree)  # 0 — дерево NPC
        self.left_stack.addWidget(self.palette)  # 1 — редактор блоків

        mode_row = QWidget()
        mode_row.setObjectName("leftModeRow")
        mode_row.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        mode_l = QHBoxLayout(mode_row)
        mode_l.setContentsMargins(0, 0, 0, 0)
        mode_l.setSpacing(4)
        self.btn_tree = QPushButton("дерево NPC")
        self.btn_tree.setObjectName("leftModeBtn")
        self.btn_tree.setCheckable(True)
        self.btn_tree.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_tree.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.btn_blocks = QPushButton("Редактор блоків")
        self.btn_blocks.setObjectName("leftModeBtn")
        self.btn_blocks.setCheckable(True)
        self.btn_blocks.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_blocks.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.btn_tree.clicked.connect(lambda: self.set_left_mode("tree"))
        self.btn_blocks.clicked.connect(lambda: self.set_left_mode("blocks"))
        mode_l.addWidget(self.btn_tree)
        mode_l.addWidget(self.btn_blocks)

        left_rail = QWidget()
        left_rail.setObjectName("panelCard")
        left_rail.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        left_rail.setMinimumWidth(200)
        left_l = QVBoxLayout(left_rail)
        # Inset so panelCard radius/border stay visible (same idea as file browsers).
        left_l.setContentsMargins(8, 8, 7, 8)
        left_l.setSpacing(6)
        left_l.addWidget(mode_row)
        left_l.addWidget(self.left_stack, 1)

        # Assemble sits under the left card; bottom aligns with canvas / browsers.
        left_column = QWidget()
        left_column.setObjectName("leftColumn")
        left_column.setMinimumWidth(200)
        left_col_l = QVBoxLayout(left_column)
        left_col_l.setContentsMargins(0, 0, 0, 0)
        left_col_l.setSpacing(5)
        left_col_l.addWidget(left_rail, 1)
        assemble = self.palette.assemble_btn
        assemble.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        left_col_l.addWidget(assemble, 0)

        # Each file browser is its own rounded card (same chrome as header).
        for browser in (self.browser1, self.browser2):
            browser.setObjectName("panelCard")
            browser.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        self.right_split = QSplitter(Qt.Orientation.Vertical)
        self.right_split.setObjectName("rightSplit")
        self.right_split.setChildrenCollapsible(False)
        self.right_split.setHandleWidth(5)
        self.right_split.addWidget(self.browser1)
        self.right_split.addWidget(self.browser2)

        # Canvas card chrome lives on questPane; workspace itself stays transparent.
        self.workspace.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        self.split = QSplitter(Qt.Orientation.Horizontal)
        self.split.setObjectName("mainSplit")
        self.split.setChildrenCollapsible(False)
        # 5px visual gap between panel cards (handle paints as root background).
        self.split.setHandleWidth(5)
        self.split.addWidget(left_column)
        self.split.addWidget(self.workspace)
        self.split.addWidget(self.right_split)
        self.split.setStretchFactor(0, 0)
        self.split.setStretchFactor(1, 1)
        self.split.setStretchFactor(2, 0)

        root = QWidget()
        root.setObjectName("root")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(5)
        layout.addWidget(self.header)
        layout.addWidget(self.split, 1)
        self.setCentralWidget(root)

        self.header.new_requested.connect(self.new_document)
        self.header.open_requested.connect(self.open_project)
        self.header.open_folder_requested.connect(self.open_game_project)
        self.header.save_requested.connect(self.save_project)
        self.header.assemble_requested.connect(self.assemble_quest)
        self.header.reload_requested.connect(self.reload_app)
        self.palette.insert_requested.connect(self.add_block)
        self.palette.assemble_requested.connect(self.assemble_quest)
        self.palette.delete_drop_requested.connect(self._delete_dropped_blocks)
        self.project_tree.open_quest.connect(self.open_path)
        self.project_tree.create_quest.connect(self.create_quest_for_npc)
        self.browser1.message.connect(self.status)
        self.browser2.message.connect(self.status)
        self.workspace.active_changed.connect(self._on_active_changed)
        self.set_left_mode("blocks")

        QShortcut(QKeySequence.StandardKey.Save, self, self.save_project)
        QShortcut(QKeySequence.StandardKey.Open, self, self.open_project)
        QShortcut(QKeySequence.StandardKey.New, self, self.new_document)
        # When the web editor has focus, editor.js intercepts Ctrl+Z/Y and calls the bridge.
        # These shortcuts cover focus on Qt chrome (tree, palette, tabs).
        QShortcut(QKeySequence.StandardKey.Undo, self, self.undo)
        QShortcut(QKeySequence.StandardKey.Redo, self, self.redo)
        QShortcut(QKeySequence("Ctrl+Shift+S"), self, self.assemble_quest)
        QShortcut(QKeySequence("Ctrl+T"), self, self.new_document)
        QShortcut(QKeySequence("Ctrl+W"), self, self.close_active_tab)
        QShortcut(QKeySequence("Ctrl+\\"), self, self.workspace._toggle_split)

        self.setMinimumSize(1100, 680)
        self.resize(1440, 900)
        self._restore()
        self.workspace.new_session(activate=True)
        self._refresh_chrome()

        self._locations_timer = QTimer(self)
        self._locations_timer.setInterval(2000)
        self._locations_timer.timeout.connect(self._maybe_reload_locations)
        self._locations_timer.start()

        # Cache / log GC — startup + every 5 minutes during long sessions.
        self._housekeep_timer = QTimer(self)
        self._housekeep_timer.setInterval(5 * 60 * 1000)
        self._housekeep_timer.timeout.connect(self._run_housekeep)
        self._housekeep_timer.start()

    @property
    def editor(self):
        """Active pane editor — kept for any leftover callers."""
        return self.workspace.active_editor()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        QTimer.singleShot(0, self._after_show)

    def _refresh_all_media(self) -> None:
        """Re-push posters after cache GC so qbmedia:// URLs stay valid."""
        for session in self.workspace.sessions.values():
            editor = getattr(session, "editor", None)
            if editor is None:
                continue
            try:
                editor.refresh_media()
            except Exception:
                continue

    def _run_housekeep(self) -> None:
        try:
            stats = run_housekeep()
        except Exception:
            return
        dropped = int(stats.get("thumbs") or 0) + int(stats.get("play_proxy") or 0)
        log_bytes = int(stats.get("dnd_log_bytes") or 0)
        if dropped:
            # Deleted preview files → refresh open canvases so thumbs regenerate.
            QTimer.singleShot(0, self._refresh_all_media)
        if dropped or log_bytes:
            parts = []
            if stats.get("thumbs"):
                parts.append(f"thumbs −{stats['thumbs']}")
            if stats.get("play_proxy"):
                parts.append(f"proxy −{stats['play_proxy']}")
            if log_bytes:
                parts.append(f"log −{max(1, log_bytes // 1024)} KB")
            self.status("Прибрано кеш: " + ", ".join(parts))

    def _after_show(self) -> None:
        if not self._did_split and not self._split_ready:
            self._did_split = True
            width = max(self.split.width(), 1200)
            right = max(360, int(width * 0.34))
            left = 250
            self.split.setSizes([left, max(320, width - left - right), right])
            height = max(self.right_split.height(), 500)
            self.right_split.setSizes([height // 2, height // 2])
        if not self._title_focused:
            self._title_focused = True
            editor = self.workspace.active_editor()
            if editor:
                editor.focus_title()
        # First GC after thumbs for the open quest had a chance to load/touch.
        QTimer.singleShot(30_000, self._run_housekeep)

    def media_file(self, path: str) -> str:
        session = self.workspace.active_session()
        base = session.media_base if session else ""
        return resolve_media_path(path, base)

    def refresh_view(self, force_media: bool = False) -> None:
        editor = self.workspace.active_editor()
        if editor:
            editor.refresh_media()

    def status(self, text: str) -> None:
        self.statusBar().showMessage(text, 5000)

    def checkpoint(self, coalesce_key=None) -> None:
        session = self.workspace.active_session()
        if session:
            self.workspace.checkpoint_session(session, coalesce_key)

    def notify_changed(self, *_args) -> None:
        session = self.workspace.active_session()
        if session:
            self.workspace.notify_session(session)

    def undo(self) -> None:
        self.workspace.undo_active()

    def redo(self) -> None:
        self.workspace.redo_active()

    def add_block(self, kind: str) -> None:
        editor = self.workspace.active_editor()
        if editor:
            editor.add_block(kind)

    def _delete_dropped_blocks(self, ids) -> None:
        editor = self.workspace.active_editor()
        if editor:
            editor.delete_blocks(list(ids or []))
            self.status("Видалено")

    def _refresh_chrome(self) -> None:
        session = self.workspace.active_session()
        if not session:
            self.setWindowTitle("Конструктор квестів")
            return
        # Keep "last project" in sync with the active tab (open / switch tabs).
        if session.project_path:
            self._remember_project(session.project_path)
        name = (session.editor.document().title or "").strip() or "Без назви"
        mark = " •" if session.dirty else ""
        split = " · split" if self.workspace._split else ""
        self.setWindowTitle(f"{name} — Конструктор квестів{mark}{split}")
        blocks = session.editor.block_count()
        media = session.editor.media_count()
        state = "є незбережені зміни" if session.dirty else "збережено"
        n = len(self.workspace.sessions)
        self.statusBar().showMessage(f"{state} · вкладок: {n} · блоків: {blocks} · медіа: {media}")
        self.workspace.refresh_tab(session)

    def new_document(self) -> None:
        self.workspace.new_session(activate=True)
        self._refresh_chrome()

    def close_active_tab(self) -> None:
        session = self.workspace.active_session()
        if session:
            self.workspace.close_session(session.sid)

    def open_project(self) -> None:
        session = self.workspace.active_session()
        start = (
            str(Path(session.project_path).parent)
            if session and session.project_path
            else default_dir()
        )
        chosen, _selected = QFileDialog.getOpenFileName(
            self,
            "Відкрити квест",
            start,
            "Квест (*.quest.json *.json)",
        )
        if chosen:
            self._load_path(chosen, new_tab=True)

    def open_path(self, path: str) -> None:
        """Open NPC home (npc.json) or a quest.json without a file dialog."""
        target = Path(path)
        if target.is_dir():
            # Prefer NPC home canvas when this is an NPC package.
            if has_npc_home(target) or _looks_like_npc_dir(target) is not None:
                try:
                    npc_json = ensure_npc_home(target)
                    self._load_path(str(npc_json.resolve()), new_tab=True)
                    return
                except OSError as exc:
                    QMessageBox.critical(self, "NPC", str(exc))
                    return
            candidates = (
                target / "npc.json",
                target / PAGE_DIR / "quest.json",
                target / "quest.json",
                target / f"{target.name}.quest.json",
            )
            for candidate in candidates:
                if candidate.is_file():
                    target = candidate
                    break
        if target.is_file():
            resolved = target.resolve()
            if is_npc_json(resolved):
                self._load_path(str(resolved), new_tab=True)
                return
            # Legacy package quest at NPC root/page → open home canvas instead.
            pkg = package_quest_npc_dir(resolved)
            if pkg is not None:
                try:
                    npc_json = ensure_npc_home(pkg)
                    self._load_path(str(npc_json.resolve()), new_tab=True)
                except OSError as exc:
                    QMessageBox.critical(self, "NPC", str(exc))
                return
            self._load_path(str(resolved), new_tab=True)

    def open_npc_quest(self, npc_folder: str, rel_path: str) -> None:
        """Open a quest listed on the NPC home canvas."""
        quest = resolve_quest_path(npc_folder, rel_path)
        if quest is None or not quest.is_file():
            QMessageBox.warning(self, "Квест", f"Не знайдено квест:\n{rel_path}")
            return
        self._load_path(str(quest.resolve()), new_tab=True)

    def create_quest_for_npc(self, folder: str) -> None:
        """Create a quest under NPC/quests/ and open it; ensure NPC home exists."""
        npc_dir = Path(folder)
        if not npc_dir.is_dir():
            QMessageBox.warning(self, "Квест", f"Немає папки:\n{folder}")
            return

        owner_name = npc_dir.name
        try:
            ensure_npc_home(npc_dir)
        except OSError as exc:
            QMessageBox.critical(self, "Квест", str(exc))
            return

        name, ok = QInputDialog.getText(
            self,
            "Новий квест",
            f"Назва нового квесту для «{owner_name}»:",
        )
        if not ok:
            return
        name = name.strip()
        if not name or name in {".", ".."} or any(ch in name for ch in r'\/:*?"<>|'):
            QMessageBox.warning(self, "Квест", "Таку назву не можна використати.")
            return
        if name.casefold() in {"media", "page", "quests"}:
            QMessageBox.warning(self, "Квест", f"Назва «{name}» зарезервована.")
            return

        document = Document(
            title=name,
            blocks=[make_block("q_quest_template", owner=owner_name)],
        )
        try:
            quest_path, _entry = add_quest_to_npc(npc_dir, name=name, document=document)
            npc_json = ensure_npc_home(npc_dir)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Квест", f"Не вдалося створити квест:\n{exc}")
            return

        # Open/refresh NPC home so the new quest appears as an inline embed.
        self._open_or_reload_npc_home(npc_json)
        self.project_tree.refresh()
        self.project_tree.highlight_quest(str(npc_json.resolve()))
        self._point_browser_at_media(npc_dir / "media")
        self.status(f"Створено квест: {name} · owner {owner_name}")

    def _point_browser_at_media(self, media_dir: str | Path) -> None:
        """Show the NPC media folder in the top-right file browser."""
        target = Path(media_dir)
        if not target.is_dir():
            return
        self.browser1.set_directory(str(target.resolve()), remember=False)

    def _open_or_reload_npc_home(self, npc_json: str | Path) -> None:
        """Open NPC home, or reload the document if that tab is already open."""
        path = str(Path(npc_json).resolve())
        try:
            document, resolved = load_npc_home(Path(path).parent)
            path = str(resolved.resolve())
            media_base = str(resolved.parent.resolve())
        except (OSError, TypeError, ValueError) as exc:
            QMessageBox.critical(self, "Не відкрилося", str(exc))
            return
        self._apply_open_scroll(document, path)

        existing = None
        for session in self.workspace.sessions.values():
            if session.project_path and str(session.project_path) == path:
                existing = session
                break
        if existing is None:
            self.workspace.open_in_new_session(path, document, media_base)
            return

        existing.media_base = media_base
        existing.loading = True
        try:
            existing.editor.load_document(document, media_base)
        finally:
            existing.loading = False
        existing.dirty = False
        existing.undo.clear()
        existing.redo.clear()
        existing.coalesce_key = None
        self.workspace.activate_session(existing.sid, pane=self.workspace._active_pane if self.workspace._split else 0)
        self.workspace._refresh_tab(existing)
        self.workspace.active_changed.emit()

    def _load_path(self, path: str, *, new_tab: bool = True) -> None:
        target = Path(path)
        media_base = ""
        try:
            if is_npc_json(target) or (
                target.is_file()
                and target.name.casefold() == "npc.json"
            ):
                document, npc_json = load_npc_home(target.parent)
                path = str(npc_json.resolve())
                media_base = str(npc_json.parent.resolve())
            else:
                data = json.loads(target.read_text(encoding="utf-8"))
                document = Document.from_dict(data)
                media_base = quest_media_base(path)
        except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
            QMessageBox.critical(self, "Не відкрилося", str(exc))
            return
        # Prefer scroll from last file save; else machine memory.
        self._apply_open_scroll(document, path)
        if new_tab:
            session = self.workspace.open_in_new_session(path, document, media_base)
        else:
            session = self.workspace.active_session()
            if not session:
                session = self.workspace.new_session(activate=True)
            session.project_path = path
            session.media_base = media_base
            session.loading = True
            try:
                session.editor.load_document(document, media_base)
            finally:
                session.loading = False
            session.undo.clear()
            session.redo.clear()
            session.coalesce_key = None
        self._remember_project(path)
        self._push_npc_names_to_session(session)
        QTimer.singleShot(0, lambda: self._mark_clean(session))

    def _push_npc_names_to_session(self, session: QuestSession | None = None) -> None:
        session = session or self.workspace.active_session()
        if not session:
            return
        root = self.game_project_root or session.game_project_root or ""
        names: list[str] = []
        if root:
            try:
                names = list_project_npc_names(root)
            except OSError:
                names = []
        # Exclude current NPC from «хто ще» suggestions when possible.
        try:
            current = npc_dir_from_path(session.project_path or session.media_base or "").name
            names = [n for n in names if n.casefold() != current.casefold()]
        except Exception:
            pass
        try:
            session.editor.set_npc_names(names)
        except Exception:
            pass

    def _mark_clean(self, session: QuestSession) -> None:
        self.workspace.mark_clean(session)
        session.editor.refresh_media()

    def set_left_mode(self, mode: str) -> None:
        """Switch left rail between NPC tree and block palette."""
        tree = mode == "tree"
        self.left_stack.setCurrentIndex(0 if tree else 1)
        self.btn_tree.setChecked(tree)
        self.btn_blocks.setChecked(not tree)
        self._settings().setValue("leftMode", "tree" if tree else "blocks")

    def _on_active_changed(self) -> None:
        self._refresh_chrome()
        session = self.workspace.active_session()
        if not session:
            return
        if self.game_project_root:
            session.game_project_root = self.game_project_root
            try:
                session.editor.set_game_project_root(self.game_project_root)
            except Exception:
                pass
            # Do not refreshMirrors/render here — that rewrote the whole canvas
            # on every tab switch. Mirrors are enriched when the quest loads.
        self._push_npc_names_to_session(session)
        if session.project_path:
            self.project_tree.highlight_quest(session.project_path)
            # Prefer the NPC media/ folder in the top-right explorer.
            media = Path(session.media_base or "")
            if media.is_dir():
                media_dir = media / "media" if (media / "media").is_dir() else media
                self._point_browser_at_media(media_dir)

    def open_game_project(self) -> None:
        start = self.game_project_root or self._last_project_path or default_dir()
        if Path(start).is_file():
            start = str(Path(start).parent)
        chosen = QFileDialog.getExistingDirectory(self, "Відкрити проєкт (папка квестів)", start)
        if not chosen:
            return
        self.set_game_project(chosen)

    def close_game_project(self) -> None:
        self.set_game_project("")

    def _restore_game_project_tree(self, root: str) -> None:
        """Restore project tree on startup without forcing a quest open."""
        if not root or not Path(root).is_dir():
            return
        self.game_project_root = str(Path(root).resolve())
        self.workspace.set_game_project_root(self.game_project_root)
        self.project_tree.set_project(self.game_project_root)
        self._reload_locations()

    def _reload_locations(self) -> None:
        from quest_builder.locations import load_project_locations, locations_path

        root = self.game_project_root or None
        tree, by_id = load_project_locations(root)
        self.locations_tree = tree
        self.locations_by_id = by_id
        mtime = None
        if root:
            path = locations_path(root)
            try:
                if path.is_file():
                    mtime = path.stat().st_mtime
            except OSError:
                mtime = None
        self._locations_mtime = mtime
        self.workspace.push_locations(tree, by_id)
        self._push_npc_names_to_session()

    def _maybe_reload_locations(self) -> None:
        """Hot-reload docs/locations.json when the project file changes on disk."""
        root = self.game_project_root or ""
        if not root:
            if self._locations_mtime is not None or self.locations_tree or self.locations_by_id:
                self._locations_mtime = None
                self.locations_tree = []
                self.locations_by_id = {}
                self.workspace.push_locations([], {})
            return
        from quest_builder.locations import locations_path

        path = locations_path(root)
        try:
            mtime = path.stat().st_mtime if path.is_file() else None
        except OSError:
            mtime = None
        if mtime == self._locations_mtime:
            return
        self._reload_locations()

    def set_game_project(self, root: str) -> None:
        root = str(Path(root).resolve()) if root else ""
        if root and not Path(root).is_dir():
            QMessageBox.warning(self, "Проєкт", f"Немає папки:\n{root}")
            return
        self.game_project_root = root
        self.workspace.set_game_project_root(root)
        self.project_tree.set_project(root or None)
        self._reload_locations()
        if root:
            self.set_left_mode("tree")
            try:
                write_project_marker(root)
            except OSError:
                pass
            index = scan_project(root)
            n_loc = len(self.locations_by_id)
            self.status(
                f"Проєкт: {Path(root).name} · NPC: {len(index.npcs)}"
                + (f" · локацій: {n_loc}" if n_loc else "")
            )
            marker = read_project_marker(root)
            last = str(marker.get("last_quest") or "")
            if last:
                candidate = Path(root) / last
                if candidate.is_file():
                    self.open_path(str(candidate))
        else:
            self.status("Проєкт закрито")
        self._settings().setValue("gameProjectRoot", root)
        self._settings().sync()

    def open_mirror_owner(self, ref_doc: str, ref_block_id: str) -> None:
        root = self.game_project_root
        if not root:
            QMessageBox.information(
                self,
                "Дзеркало",
                "Спочатку відкрий проєкт (папку з локаціями / NPC).",
            )
            return
        index = scan_project(root)
        path = index.find_quest(ref_doc)
        if path is None:
            QMessageBox.warning(self, "Дзеркало", f"Не знайдено файл owner:\n{ref_doc}")
            return
        self.open_path(str(path))
        # Best-effort scroll/highlight after load.
        if ref_block_id:
            QTimer.singleShot(
                350,
                lambda: self._focus_block_in_active(ref_block_id),
            )

    def _focus_block_in_active(self, block_id: str) -> None:
        editor = self.workspace.active_editor()
        if not editor or not block_id:
            return
        script = (
            "(function(id){"
            "const el=document.querySelector('.block[data-id=\"'+id+'\"]');"
            "if(!el)return;"
            "el.scrollIntoView({block:'center',behavior:'smooth'});"
            "el.classList.add('selected');"
            "})(" + json.dumps(block_id) + ")"
        )
        try:
            editor._run(script)
        except Exception:
            pass

    def _owner_dir(self, session: QuestSession | None = None) -> Path | None:
        """NPC/owner folder for the active (or given) quest, if known."""
        session = session or self.workspace.active_session()
        if not session:
            return None
        if session.media_base:
            base = Path(session.media_base)
            if base.is_dir():
                return base.resolve()
        if session.project_path:
            try:
                return Path(quest_media_base(session.project_path)).resolve()
            except OSError:
                pass
        return None

    def _owner_quest_json_path(self, session: QuestSession | None = None) -> str | None:
        """Path to save target inside the owner folder (npc.json preferred for NPC home)."""
        session = session or self.workspace.active_session()
        owner = self._owner_dir(session)
        if session and session.project_path:
            pp = Path(session.project_path).resolve()
            # Quests under NPC/quests/<id>/ stay as normal quest files.
            if owner is not None:
                try:
                    pp.relative_to((owner / "quests").resolve())
                    return str(pp)
                except ValueError:
                    pass
            if is_npc_json(pp):
                return str(pp)
            # page/quest.json or root package quest while npc home exists → npc.json
            if owner is not None and has_npc_home(owner):
                return str((owner / "npc.json").resolve())
            return str(pp)
        if owner is not None and has_npc_home(owner):
            return str((owner / "npc.json").resolve())
        if owner is None:
            return None
        for candidate in (owner / PAGE_DIR / "quest.json", owner / "quest.json"):
            if candidate.is_file():
                return str(candidate.resolve())
        return str((owner / "quest.json").resolve())

    def save_project(self) -> bool:
        session = self.workspace.active_session()
        if not session:
            return False
        # Always prefer the owner folder where the quest was created / opened.
        path = self._owner_quest_json_path(session)
        if path:
            try:
                Path(path).parent.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                QMessageBox.critical(self, "Не збережено", str(exc))
                return False
            return self._write_project(session, path)
        return self.save_project_as()

    def save_project_as(self) -> bool:
        session = self.workspace.active_session()
        if not session:
            return False
        title = (session.editor.document().title or "").strip() or "квест"
        # Prefer the bound NPC/owner folder so quests stay where they were created.
        owner_path = self._owner_quest_json_path(session)
        if owner_path:
            start = owner_path
        elif self.game_project_root:
            cwd = getattr(self.project_tree, "_cwd", None)
            folder = Path(cwd) if cwd else Path(self.game_project_root)
            start = str(folder / "quest.json")
        else:
            start = str(
                Path(self._export_dir or default_dir())
                / f"{safe_folder_name(title)}.quest.json"
            )
        chosen, _selected = QFileDialog.getSaveFileName(
            self,
            "Зберегти квест",
            start,
            "Квест (quest.json *.quest.json);;Усі файли (*.*)",
        )
        if not chosen:
            return False
        name = Path(chosen).name.casefold()
        if name not in {"quest.json", "quest.quest.json"} and not name.endswith(".quest.json"):
            # Loose save outside a project package.
            chosen = str(Path(chosen).with_suffix("")) + ".quest.json"
            if chosen.casefold().endswith(".quest.quest.json"):
                chosen = chosen[: -len(".quest.json")] + ".quest.json"
        return self._write_project(session, chosen)

    def _write_project(self, session: QuestSession, path: str) -> bool:
        loop = QEventLoop(self)
        result = {"ok": False}

        def _finish(document: Document) -> None:
            try:
                reload_editor = True
                # NPC home canvas (Картка+Розклад) must always split into npc.json —
                # never dump the whole home into page/quest.json.
                home_doc = looks_like_npc_home_document(document)
                npc_dir = resolve_npc_home_dir(path, media_base=session.media_base or "")
                if npc_dir is None and home_doc:
                    npc_dir = self._owner_dir(session)
                if home_doc or is_npc_json(path) or (
                    npc_dir is not None and has_npc_home(npc_dir) and home_doc
                ):
                    if npc_dir is None:
                        npc_dir = Path(path).resolve().parent
                        if npc_dir.name.casefold() == "page":
                            npc_dir = npc_dir.parent
                    bundled = 0
                    save_npc_home(
                        npc_dir,
                        document,
                        media_base=session.media_base or str(npc_dir),
                    )
                    path_out = str((npc_dir / "npc.json").resolve())
                    media_base = str(npc_dir.resolve())
                    # Keep the live canvas; pin session back to npc.json.
                    reload_editor = False
                else:
                    media_base = quest_media_base(path)
                    project_dir = Path(media_base)
                    project_dir.mkdir(parents=True, exist_ok=True)
                    (project_dir / "media").mkdir(parents=True, exist_ok=True)
                    # Keep dropdown open/closed state as in the editor (do not collapse on save).
                    bundled = bundle_project_media(document, project_dir, session.media_base)
                    Path(path).parent.mkdir(parents=True, exist_ok=True)
                    payload = strip_resolved(document.to_dict())
                    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
                    Path(path).write_text(text, encoding="utf-8")
                    path_out = path
            except (OSError, ValueError) as exc:
                QMessageBox.critical(self, "Не збережено", str(exc))
                loop.quit()
                return
            if self.game_project_root:
                try:
                    write_project_marker(
                        self.game_project_root,
                        last_quest=rel_doc_for(path_out, self.game_project_root),
                    )
                except OSError:
                    pass
            session.project_path = path_out
            session.media_base = media_base
            if reload_editor:
                session.loading = True
                try:
                    session.editor.load_document(document, session.media_base)
                finally:
                    session.loading = False
            self.workspace.mark_clean(session)
            note = f" · медіа: {bundled}" if bundled else ""
            self._remember_project(path_out)
            self._point_browser_at_media(Path(media_base) / "media")
            self._push_npc_names_to_session(session)
            self.status(f"Збережено: {path_out}{note}")
            result["ok"] = True
            loop.quit()

        session.editor.fetch_document(_finish)
        loop.exec()
        return bool(result["ok"])

    def assemble_quest(self) -> None:
        session = self.workspace.active_session()
        if not session:
            return
        if self._export is not None and self._export.isRunning():
            return
        asked = self._ask_assemble_target(session.editor.document().title)
        if asked is None:
            return
        title, local_dir, to_drive, drive_dir = asked
        self._export_dir = local_dir
        self._export_to_drive = to_drive
        if to_drive:
            self._export_drive_dir = drive_dir

        owner = self._owner_dir(session)
        local_path = Path(local_dir)
        # If the chosen folder is the NPC/owner folder — assemble into it directly.
        into_owner = False
        if owner is not None:
            try:
                into_owner = local_path.resolve() == owner.resolve()
            except OSError:
                into_owner = False
        if into_owner:
            local_dest = owner
            assemble_destination = str(owner)
            assemble_parent = str(owner.parent)
        else:
            folder_name = safe_folder_name(title)
            local_dest = local_path / folder_name
            assemble_destination = None
            assemble_parent = local_dir

        drive_dest: Path | None = None
        if to_drive:
            drive_dest = drive_mirror_destination(
                local_dest,
                self.game_project_root or None,
                drive_dir,
            )
        existing = []
        for dest in (local_dest, drive_dest):
            if dest is None:
                continue
            try:
                if dest.exists() and any(dest.iterdir()):
                    existing.append(dest)
            except OSError:
                continue
        # Unique by resolved path so the same folder isn't listed twice.
        seen_dest: set[str] = set()
        unique_existing: list[Path] = []
        for dest in existing:
            try:
                key = str(dest.resolve()).casefold()
            except OSError:
                key = str(dest).casefold()
            if key in seen_dest:
                continue
            seen_dest.add(key)
            unique_existing.append(dest)
        if unique_existing:
            box = QMessageBox(self)
            box.setWindowTitle("Папка вже є")
            names = "\n".join(f"• {path}" for path in unique_existing)
            box.setText("У вибраних місцях уже є папка квесту:")
            box.setInformativeText(
                f"{names}\n\n"
                f"Переписати quest.md і файли в {PAGE_DIR}/ "
                "(quest.html, quest.json, quest.game.json)?\n"
                "У media/ існуючі файли з такою ж назвою не чіпаються — "
                "лише додаються відсутні. Зайві файли в папці не чіпаються."
            )
            box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            box.button(QMessageBox.StandardButton.Yes).setText("Замінити")
            box.button(QMessageBox.StandardButton.No).setText("Скасувати")
            if box.exec() != QMessageBox.StandardButton.Yes:
                return

        media_base = session.media_base
        if not media_base and owner is not None:
            media_base = str(owner)
        project_parent = str(Path(session.project_path).resolve().parent) if session.project_path else ""
        if not media_base and project_parent:
            media_base = project_parent

        def _start(document: Document) -> None:
            if (document.title or "").strip() != title:
                document.title = title
                session.editor.load_document(document, media_base or session.media_base)
            from quest_builder.project import materialize_mirrors

            export_doc = materialize_mirrors(document, self.game_project_root or None)
            self.palette.assemble_btn.setEnabled(False)
            dialog = QProgressDialog("Збираю квест…", "", 0, 0, self)
            dialog.setWindowTitle("Зібрати квест")
            dialog.setCancelButton(None)
            dialog.setWindowModality(Qt.WindowModality.WindowModal)
            dialog.setMinimumDuration(0)
            dialog.show()
            self._progress = dialog
            self._export = _ExportThread(
                export_doc,
                assemble_parent,
                media_base,
                str(drive_dest) if drive_dest is not None else None,
                destination=assemble_destination,
            )
            self._export.progress.connect(dialog.setLabelText)
            self._export.succeeded.connect(self._export_ok)
            self._export.failed.connect(self._export_fail)
            self._export.start()

        session.editor.fetch_document(_start)

    def _ask_assemble_target(
        self, current_title: str = ""
    ) -> tuple[str, str, bool, str] | None:
        """Return (title, local_dir, to_drive, drive_dir) or None if cancelled."""
        session = self.workspace.active_session()
        fallback = session.editor.document().title if session else ""
        dialog = QDialog(self)
        dialog.setWindowTitle("Зібрати квест")
        dialog.setMinimumWidth(520)
        name = QLineEdit((current_title or fallback or "").strip())
        name.setPlaceholderText("Назва квесту")
        owner = self._owner_dir(session)
        default_local = str(owner) if owner is not None else (self._export_dir or default_dir())
        local = QLineEdit(default_local)
        local.setPlaceholderText("Папка owner / локальна папка для збірки")
        to_drive = QCheckBox("Зберігати на Google Диск")
        to_drive.setChecked(bool(self._export_to_drive))
        to_drive.setStyleSheet(
            """
            QCheckBox {
                spacing: 8px;
                font-weight: 700;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
                border-radius: 4px;
                border: 2px solid #5a5d66;
                background: #2a2b30;
            }
            QCheckBox::indicator:checked {
                border: 2px solid #00ff55;
                background: #00ff55;
            }
            QCheckBox:checked {
                color: #00ff55;
            }
            """
        )
        drive = QLineEdit(self._export_drive_dir or default_google_drive_dir())
        drive.setPlaceholderText("Корінь Google Диск (My Drive)")
        drive_browse = QPushButton("Обрати…")
        local_browse = QPushButton("Обрати…")
        drive_row_w = QWidget()
        drive_row = QHBoxLayout(drive_row_w)
        drive_row.setContentsMargins(0, 0, 0, 0)
        drive_row.setSpacing(6)
        drive_row.addWidget(drive, 1)
        drive_row.addWidget(drive_browse)
        drive_label = QLabel("Google Диск (корінь My Drive)")
        project_name = Path(self.game_project_root).name if self.game_project_root else ""
        mirror_hint = QLabel(
            (
                f"На Диску шлях повторить проєкт від папки «{project_name}» "
                "(ті самі вкладені папки, що локально)."
                if project_name
                else "Відкрий проєкт — тоді на Диску з’явиться така сама структура від кореня проєкту."
            )
        )
        mirror_hint.setWordWrap(True)
        mirror_hint.setObjectName("hintLabel")

        def pick_into(target: QLineEdit, title: str) -> None:
            start = target.text().strip() or default_dir()
            chosen = QFileDialog.getExistingDirectory(dialog, title, start)
            if chosen:
                target.setText(chosen)

        drive_browse.clicked.connect(lambda: pick_into(drive, "Папка Google Диск"))
        local_browse.clicked.connect(lambda: pick_into(local, "Локальна папка для квесту"))
        local_row = QHBoxLayout()
        local_row.addWidget(local, 1)
        local_row.addWidget(local_browse)

        def sync_drive_widgets() -> None:
            on = to_drive.isChecked()
            drive_label.setEnabled(on)
            drive_row_w.setEnabled(on)
            mirror_hint.setEnabled(on)

        to_drive.toggled.connect(lambda _checked: sync_drive_widgets())
        sync_drive_widgets()

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Зібрати")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Скасувати")

        def accept() -> None:
            quest_name = name.text().strip()
            if not quest_name:
                QMessageBox.warning(dialog, "Назва квесту", "Вкажіть назву квесту.")
                name.setFocus()
                return
            local_dir = local.text().strip()
            if not local_dir or not Path(local_dir).is_dir():
                QMessageBox.warning(dialog, "Папка", "Оберіть локальну папку, куди зберегти квест.")
                local.setFocus()
                return
            if to_drive.isChecked():
                drive_dir = drive.text().strip()
                if not drive_dir or not Path(drive_dir).is_dir():
                    QMessageBox.warning(
                        dialog,
                        "Google Диск",
                        "Оберіть існуючу папку Google Диск (локальний Drive for desktop).",
                    )
                    drive.setFocus()
                    return
            dialog.accept()

        buttons.accepted.connect(accept)
        buttons.rejected.connect(dialog.reject)
        form = QVBoxLayout(dialog)
        form.setContentsMargins(16, 16, 16, 16)
        form.setSpacing(8)
        form.addWidget(QLabel("Назва квесту"))
        form.addWidget(name)
        form.addWidget(QLabel("Локальна папка"))
        form.addLayout(local_row)
        form.addWidget(to_drive)
        form.addWidget(drive_label)
        form.addWidget(drive_row_w)
        form.addWidget(mirror_hint)
        hint = QLabel(
            "Спочатку збираю локально. Якщо увімкнено Google Диск — копіюю туди "
            "з тим самим шляхом від назви кореня проєкту. "
            "Якщо Диск синкає файли, локальна збірка все одно залишиться."
        )
        hint.setWordWrap(True)
        hint.setObjectName("hintLabel")
        form.addWidget(hint)
        form.addWidget(buttons)
        name.setFocus()
        name.selectAll()
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        return (
            name.text().strip(),
            local.text().strip(),
            to_drive.isChecked(),
            drive.text().strip(),
        )

    def _export_ok(self, payload) -> None:
        self._finish_export()
        warnings: list[str] = []
        if isinstance(payload, dict):
            path_list = [str(p) for p in (payload.get("paths") or []) if str(p).strip()]
            warnings = [str(w) for w in (payload.get("warnings") or []) if str(w).strip()]
        else:
            path_list = [str(p) for p in (payload or []) if str(p).strip()]
        if not path_list:
            QMessageBox.information(self, "Квест зібрано", "Квест зібрано.")
            return
        primary = path_list[0]
        # Keep the open tab bound to the assembled quest inside the owner folder.
        session = self.workspace.active_session()
        if session:
            assembled_json = Path(primary) / PAGE_DIR / "quest.json"
            if not assembled_json.is_file():
                assembled_json = Path(primary) / "quest.json"
            if assembled_json.is_file():
                session.project_path = str(assembled_json.resolve())
                session.media_base = quest_media_base(session.project_path)
                self._remember_project(session.project_path)
                self.project_tree.highlight_quest(session.project_path)
                media_dir = Path(session.media_base) / "media"
                if media_dir.is_dir():
                    self._point_browser_at_media(media_dir)
        box = QMessageBox(self)
        box.setWindowTitle("Квест зібрано")
        if warnings and len(path_list) == 1:
            box.setText(
                f"Папка «{Path(primary).name}» зібрана локально.\n"
                "На Google Диск зараз не скопіювалось — він зайнятий синхронізацією."
            )
        else:
            box.setText(f"Папка «{Path(primary).name}» готова в {len(path_list)} місцях.")
        places = "\n".join(f"• {p}" for p in path_list)
        warn_text = ""
        if warnings:
            warn_text = (
                "\n\nGoogle Диск:\n"
                + "\n".join(f"• {w}" for w in warnings[:3])
                + "\nЗачекай кінця синку і збережи ще раз — локальна копія вже є."
            )
        box.setInformativeText(
            f"{places}{warn_text}\n\n"
            f"{PAGE_DIR}/quest.html — сторінка з медіа; відео можна запускати в браузері.\n"
            f"{PAGE_DIR}/quest.json і quest.game.json — дані квесту.\n"
            "quest.md — текст для подальшої роботи.\n"
            "media — копії відео та зображень (існуючі файли не видаляються)."
        )
        page_btn = box.addButton("Відкрити сторінку", QMessageBox.ButtonRole.AcceptRole)
        folder_btn = box.addButton("Показати папку", QMessageBox.ButtonRole.ActionRole)
        box.addButton("Закрити", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is page_btn:
            html_path = Path(primary) / PAGE_DIR / "quest.html"
            if not html_path.is_file():
                html_path = Path(primary) / "quest.html"
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(html_path)))
        elif clicked is folder_btn:
            QDesktopServices.openUrl(QUrl.fromLocalFile(primary))

    def _export_fail(self, message: str) -> None:
        self._finish_export()
        text = (message or "").strip()
        low = text.casefold()
        if "access is denied" in low or "winerror 5" in low:
            text = (
                "Немає доступу до папки квесту (часто Google Drive або відкритий Провідник).\n"
                "Закрий папку Piper / дочекайся кінця синку і збережи ще раз, "
                "або вибери звичайну локальну теку.\n\n"
                f"{text}"
            )
        QMessageBox.critical(self, "Не вдалося зібрати", text)

    def _finish_export(self) -> None:
        if self._progress is not None:
            self._progress.close()
            self._progress = None
        self.palette.assemble_btn.setEnabled(True)

    def confirm_discard_session(self, session: QuestSession) -> bool:
        if not session.dirty:
            return True
        box = QMessageBox(self)
        box.setWindowTitle("Квест не збережено")
        name = session.tab_title().rstrip(" •")
        box.setText(f"«{name}» має незбережені зміни. Зберегти перед закриттям?")
        box.setStandardButtons(
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel
        )
        box.button(QMessageBox.StandardButton.Save).setText("Зберегти")
        box.button(QMessageBox.StandardButton.Discard).setText("Не зберігати")
        box.button(QMessageBox.StandardButton.Cancel).setText("Скасувати")
        result = box.exec()
        if result == QMessageBox.StandardButton.Cancel:
            return False
        if result == QMessageBox.StandardButton.Save:
            # Temporarily activate this session for save.
            self.workspace.activate_session(session.sid)
            return self.save_project()
        return True

    def _confirm_discard_all(self) -> bool:
        dirty = self.workspace.dirty_sessions()
        if not dirty:
            return True
        if len(dirty) == 1:
            return self.confirm_discard_session(dirty[0])
        box = QMessageBox(self)
        box.setWindowTitle("Незбережені квести")
        box.setText(f"Відкрито {len(dirty)} квестів зі змінами. Зберегти їх перед виходом?")
        box.setStandardButtons(
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel
        )
        box.button(QMessageBox.StandardButton.Save).setText("Зберегти все")
        box.button(QMessageBox.StandardButton.Discard).setText("Не зберігати")
        box.button(QMessageBox.StandardButton.Cancel).setText("Скасувати")
        result = box.exec()
        if result == QMessageBox.StandardButton.Cancel:
            return False
        if result == QMessageBox.StandardButton.Discard:
            return True
        for session in dirty:
            self.workspace.activate_session(session.sid)
            if not self.save_project():
                return False
        return True

    def reload_app(self) -> None:
        """Quit and start the same process again (picks up portable code changes)."""
        if self._export is not None and self._export.isRunning():
            QMessageBox.information(self, "Збірка ще йде", "Дочекайтеся, поки квест збереться в папку.")
            return
        if not self._confirm_discard_all():
            return
        # quit() triggers closeEvent — don't ask to save a second time.
        self._exit_confirmed = True
        self.thumbs.shutdown()
        self._flush_scroll_settings()
        self._save_settings()
        args = list(sys.argv[1:])
        if not args:
            args = ["-m", "quest_builder"]
        cwd = os.getcwd() or str(Path(sys.executable).resolve().parent)
        if not QProcess.startDetached(sys.executable, args, cwd):
            self._exit_confirmed = False
            QMessageBox.warning(self, "Перезапуск", "Не вдалося запустити Quest Builder знову.")
            return
        QApplication.instance().quit()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        if self._export is not None and self._export.isRunning():
            QMessageBox.information(self, "Збірка ще йде", "Дочекайтеся, поки квест збереться в папку.")
            event.ignore()
            return
        if not self._exit_confirmed:
            if not self._confirm_discard_all():
                event.ignore()
                return
            self._exit_confirmed = True
        self.thumbs.shutdown()
        self._flush_scroll_settings()
        self._save_settings()
        event.accept()

    def _settings(self) -> QSettings:
        return QSettings("QuestBuilder", "QuestBuilder")

    def _restore(self) -> None:
        settings = self._settings()
        try:
            geometry = settings.value("geo")
            if geometry is not None:
                self.restoreGeometry(geometry)
        except Exception:
            pass
        try:
            state = settings.value("split")
            right = settings.value("right")
            if state is not None:
                self.split.restoreState(state)
                self._split_ready = True
            if right is not None:
                self.right_split.restoreState(right)
        except Exception:
            self._split_ready = False
        export_dir = settings.value("exportDir") or ""
        self._export_dir = str(export_dir)
        drive_dir = settings.value("exportDriveDir") or ""
        self._export_drive_dir = str(drive_dir) or default_google_drive_dir()
        raw_to_drive = settings.value("exportToDrive")
        if raw_to_drive is None or raw_to_drive == "":
            self._export_to_drive = True
        else:
            self._export_to_drive = str(raw_to_drive).strip().lower() in {
                "1",
                "true",
                "yes",
                "on",
            }
        self.browser1.set_directory(str(settings.value("dir1") or default_dir()), remember=False)
        self._last_project_path = str(settings.value("lastProject") or "")
        self.browser1.set_directory(str(settings.value("dir1") or default_dir()), remember=False)
        self.browser2.set_directory(str(settings.value("dir2") or default_dir()), remember=False)
        left_mode = str(settings.value("leftMode") or "blocks")
        self.set_left_mode("tree" if left_mode == "tree" else "blocks")
        game_root = str(settings.value("gameProjectRoot") or "")
        if game_root and Path(game_root).is_dir():
            # Only restore the tree; do not auto-open marker quest (lastProject handles that).
            QTimer.singleShot(0, lambda r=game_root: self._restore_game_project_tree(r))

    def _remember_project(self, path: str) -> None:
        resolved = str(Path(path).resolve()) if path else ""
        self._last_project_path = resolved
        settings = self._settings()
        settings.setValue("lastProject", resolved)
        settings.sync()

    @staticmethod
    def _scroll_key(path: str) -> str:
        return str(Path(path).resolve()).replace("\\", "/")

    @staticmethod
    def _file_has_scroll_y(path: str) -> bool:
        """True when the saved JSON already stores scroll_y from a prior save."""
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            return False
        return isinstance(data, dict) and "scroll_y" in data

    def _apply_open_scroll(self, document: Document, path: str) -> None:
        """Restore viewport: last save in file wins over QSettings memory."""
        if path and self._file_has_scroll_y(path):
            return
        remembered = self._read_scroll(path)
        if remembered is not None:
            document.scroll_y = remembered

    def remember_scroll_for(self, path: str, y: int) -> None:
        """Persist editor scroll for a quest path (no dirty flag)."""
        if not path:
            return
        settings = self._settings()
        settings.beginGroup("scrollY")
        settings.setValue(self._scroll_key(path), max(0, int(y or 0)))
        settings.endGroup()

    def remember_scroll(self, y: int) -> None:
        session = self.workspace.active_session()
        if not session or not session.project_path:
            return
        self.remember_scroll_for(session.project_path, y)

    def _read_scroll(self, path: str) -> int | None:
        if not path:
            return None
        settings = self._settings()
        settings.beginGroup("scrollY")
        raw = settings.value(self._scroll_key(path))
        settings.endGroup()
        if raw is None or raw == "":
            return None
        try:
            return max(0, int(raw))
        except (TypeError, ValueError):
            return None

    def _flush_scroll_settings(self) -> None:
        for session in self.workspace.sessions.values():
            if not session.project_path:
                continue
            try:
                y = int(session.editor.scroll_y())
            except Exception:
                y = 0
            self.remember_scroll_for(session.project_path, y)

    def restore_last_project(self) -> None:
        """Open the last saved/opened quest, or warn and keep a new blank quest."""
        path = (self._last_project_path or "").strip()
        if not path:
            # Fallback: re-read settings in case memory was empty.
            path = str(self._settings().value("lastProject") or "").strip()
            self._last_project_path = path
        if not path:
            return
        if Path(path).is_file():
            self._load_path(path, new_tab=True)
            return
        QMessageBox.warning(
            self,
            "Файл не знайдено",
            f"Останній відкритий квест більше недоступний:\n{path}\n\nСтворено новий квест.",
        )
        self._remember_project("")
        # Blank session already created at startup; ensure an active empty tab.
        session = self.workspace.active_session()
        if session is None or session.project_path or session.dirty:
            self.workspace.new_session(activate=True)
        self._refresh_chrome()

    def _save_settings(self) -> None:
        session = self.workspace.active_session()
        if session and session.project_path:
            self._last_project_path = str(Path(session.project_path).resolve())
        settings = self._settings()
        settings.setValue("geo", self.saveGeometry())
        settings.setValue("split", self.split.saveState())
        settings.setValue("right", self.right_split.saveState())
        settings.setValue("exportDir", self._export_dir)
        settings.setValue("exportDriveDir", self._export_drive_dir)
        settings.setValue("exportToDrive", "true" if self._export_to_drive else "false")
        settings.setValue("lastProject", self._last_project_path or "")
        settings.setValue("gameProjectRoot", self.game_project_root or "")
        settings.setValue(
            "leftMode",
            "tree" if self.left_stack.currentIndex() == 0 else "blocks",
        )
        settings.setValue("dir1", str(self.browser1.current))
        settings.setValue("dir2", str(self.browser2.current))
        settings.sync()
