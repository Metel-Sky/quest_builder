from __future__ import annotations

import ctypes
import os
from pathlib import Path
import re
import shutil
from ctypes import wintypes

from PySide6.QtCore import QEvent, QMimeData, QSize, Qt, Signal, QUrl, QFileSystemWatcher, QTimer
from PySide6.QtGui import QColor, QCursor, QDesktopServices, QDrag, QIcon, QKeySequence, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QStyle,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from quest_builder.models import MIME_FILE, kind_of
from quest_builder.ui.paint import cover_tile, placeholder_tile, with_play_badge
from quest_builder.ui.thumb_hub import ThumbHub
from quest_builder.ui.win_icons import back_icon, forward_icon, up_icon

ROLE_PATH = Qt.ItemDataRole.UserRole
ROLE_KIND = Qt.ItemDataRole.UserRole + 1
TILE_W = 120
TILE_H = 72

FO_DELETE = 0x0003
FOF_ALLOWUNDO = 0x0040
FOF_NOCONFIRMATION = 0x0010
FOF_SILENT = 0x0004


class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("wFunc", wintypes.UINT),
        ("pFrom", wintypes.LPCWSTR),
        ("pTo", wintypes.LPCWSTR),
        ("fFlags", wintypes.WORD),
        ("fAnyOperationsAborted", wintypes.BOOL),
        ("hNameMappings", wintypes.LPVOID),
        ("lpszProgressTitle", wintypes.LPCWSTR),
    ]


def _send_to_recycle(paths: list[Path]) -> None:
    """Move paths to the Windows Recycle Bin (undoable)."""
    if not paths:
        return
    joined = "\0".join(str(path) for path in paths) + "\0"
    buf = ctypes.create_unicode_buffer(joined)
    op = _SHFILEOPSTRUCTW()
    op.wFunc = FO_DELETE
    op.pFrom = ctypes.cast(buf, wintypes.LPCWSTR)
    op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT
    result = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if result:
        raise OSError(f"Не вдалося видалити (код {result})")


def _nested(folder: Path, destination: Path) -> bool:
    try:
        destination.resolve().relative_to(folder.resolve())
    except ValueError:
        return False
    return True


def _natural_key(name: str):
    parts = re.split(r"(\d+)", name.casefold())
    return [int(part) if part.isdigit() else part for part in parts]


class _FileClip:
    paths: list[str] = []


_clip = _FileClip()
_browsers: list["FileBrowser"] = []


def _control(event, key) -> bool:
    mods = event.modifiers()
    return event.key() == key and bool(mods & Qt.KeyboardModifier.ControlModifier)


def _paths_from_mime(mime) -> list[str]:
    paths: list[str] = []
    seen: set[str] = set()
    if mime.hasFormat(MIME_FILE):
        text = bytes(mime.data(MIME_FILE)).decode("utf-8", errors="ignore").strip()
        if text:
            paths.append(text)
            seen.add(os.path.normcase(os.path.abspath(text)))
    if mime.hasUrls():
        for url in mime.urls():
            if not isinstance(url, QUrl) or not url.isLocalFile():
                continue
            path = url.toLocalFile()
            key = os.path.normcase(os.path.abspath(path))
            if key in seen:
                continue
            seen.add(key)
            paths.append(path)
    return paths


def _mime_has_files(mime) -> bool:
    if mime is None:
        return False
    if mime.hasFormat(MIME_FILE):
        return True
    if mime.hasUrls():
        return any(isinstance(url, QUrl) and url.isLocalFile() for url in mime.urls())
    return False


class FileList(QListWidget):
    rename_requested = Signal()
    delete_requested = Signal()
    cut_requested = Signal()
    paste_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        # Own DnD on the viewport: QAbstractItemView otherwise ignores
        # external file drops (forbidden cursor) when the model can't "drop".
        self.viewport().setAcceptDrops(True)
        self.viewport().installEventFilter(self)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_F2:
            self.rename_requested.emit()
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.delete_requested.emit()
            event.accept()
            return
        if event.matches(QKeySequence.StandardKey.Cut) or _control(event, Qt.Key.Key_X):
            self.cut_requested.emit()
            event.accept()
            return
        if event.matches(QKeySequence.StandardKey.Paste) or _control(event, Qt.Key.Key_V):
            self.paste_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        item = self.itemAt(event.pos())
        menu = QMenu(self)
        if item is not None:
            if not item.isSelected():
                self.clearSelection()
                item.setSelected(True)
            self.setCurrentItem(item)
            menu.addAction("Вирізати", self.cut_requested.emit)
            menu.addAction("Перейменувати", self.rename_requested.emit)
            menu.addAction("Видалити", self.delete_requested.emit)
        menu.addAction("Вставити", self.paste_requested.emit)
        menu.exec(event.globalPos())

    def mimeData(self, items):  # noqa: N802 — Qt API
        mime = QMimeData()
        urls = []
        file_path = ""
        for item in items:
            path = item.data(ROLE_PATH)
            if not path:
                continue
            # Files and folders can move between the two explorers.
            urls.append(QUrl.fromLocalFile(path))
            if item.data(ROLE_KIND) != "dir":
                file_path = path
        if urls:
            mime.setUrls(urls)
        if len(urls) == 1 and file_path:
            mime.setData(MIME_FILE, file_path.encode("utf-8"))
        return mime

    def startDrag(self, supported_actions):  # noqa: N802 — Qt API
        items = [item for item in self.selectedItems() if item is not None]
        if not items:
            item = self.itemAt(self.viewport().mapFromGlobal(QCursor.pos()))
            if item is None:
                item = self.currentItem()
            if item is None:
                return
            items = [item]
            self.setCurrentItem(item)
            item.setSelected(True)
        mime = self.mimeData(items)
        if not mime.urls():
            return
        drag = QDrag(self)
        drag.setMimeData(mime)
        icon = items[0].icon()
        if not icon.isNull():
            pixmap = icon.pixmap(QSize(TILE_W, TILE_H))
            drag.setPixmap(pixmap)
            drag.setHotSpot(pixmap.rect().center())
        # Copy is proposed so the canvas can take a path without deleting.
        # Explorer drop still moves the file on disk.
        drag.exec(
            Qt.DropAction.CopyAction | Qt.DropAction.MoveAction,
            Qt.DropAction.CopyAction,
        )

    def _browser(self) -> "FileBrowser | None":
        parent = self.parent()
        while parent is not None:
            if isinstance(parent, FileBrowser):
                return parent
            parent = parent.parent()
        return None

    def _accept_file_drag(self, event) -> bool:
        if not _mime_has_files(event.mimeData()):
            event.ignore()
            return False
        # Match the proposed Copy action (Windows forbids forcing Move here).
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        return True

    def _drop_files(self, event) -> bool:
        browser = self._browser()
        paths = _paths_from_mime(event.mimeData())
        if browser is None or not paths:
            event.ignore()
            return False
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        browser.move_paths_here(paths)
        return True

    def eventFilter(self, obj, event):  # noqa: N802
        if obj is self.viewport():
            etype = event.type()
            if etype == QEvent.Type.DragEnter:
                return self._accept_file_drag(event)
            if etype == QEvent.Type.DragMove:
                return self._accept_file_drag(event)
            if etype == QEvent.Type.Drop:
                return self._drop_files(event)
        return super().eventFilter(obj, event)

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if not self._accept_file_drag(event):
            event.ignore()

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        if not self._accept_file_drag(event):
            event.ignore()

    def dropEvent(self, event) -> None:  # noqa: N802
        if not self._drop_files(event):
            event.ignore()


class FileBrowser(QWidget):
    message = Signal(str)
    directory_changed = Signal(str)

    def __init__(self, title: str, thumbs: ThumbHub) -> None:
        super().__init__()
        # MainWindow may reassign objectName to "panelCard" for chrome.
        self.setObjectName("browser")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.thumbs = thumbs
        self.current = Path.home()
        self._back: list[Path] = []
        self._forward: list[Path] = []
        self.meta = QLabel("")
        self.meta.setObjectName("folderMeta")

        self.back_btn = self._icon_button(back_icon(), "Назад")
        self.forward_btn = self._icon_button(forward_icon(), "Вперед")
        self.up_btn = self._icon_button(up_icon(), "Вгору")
        self.open_btn = self._button("Відкрити", "Обрати папку")
        self.back_btn.clicked.connect(self.go_back)
        self.forward_btn.clicked.connect(self.go_forward)
        self.up_btn.clicked.connect(self.go_up)
        self.open_btn.clicked.connect(self.pick_folder)

        self.path_edit = QLineEdit()
        self.path_edit.setObjectName("pathEdit")
        self.path_edit.returnPressed.connect(self._path_entered)

        nav = QHBoxLayout()
        nav.setSpacing(4)
        nav.setContentsMargins(0, 0, 0, 0)
        nav.addWidget(self.back_btn)
        nav.addWidget(self.forward_btn)
        nav.addWidget(self.up_btn)
        nav.addWidget(self.path_edit, 1)
        nav.addWidget(self.open_btn)

        self.setAcceptDrops(True)
        self.files = FileList()
        self.files.setObjectName("files")
        self.files.setViewMode(QListWidget.ViewMode.IconMode)
        self.files.setIconSize(QSize(TILE_W, TILE_H))
        self.files.setGridSize(QSize(148, 128))
        self.files.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.files.setMovement(QListWidget.Movement.Static)
        self.files.setWrapping(True)
        self.files.setWordWrap(True)
        self.files.setSpacing(6)
        self.files.setUniformItemSizes(True)
        self.files.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.files.setSelectionRectVisible(True)
        self.files.setDragEnabled(True)
        self.files.setAcceptDrops(True)
        self.files.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.files.setDefaultDropAction(Qt.DropAction.CopyAction)
        self.files.setDropIndicatorShown(False)
        self.files.setDragDropOverwriteMode(False)
        self.files.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.files.itemDoubleClicked.connect(self._activate)
        self.files.setContextMenuPolicy(Qt.ContextMenuPolicy.DefaultContextMenu)
        self.files.rename_requested.connect(self.rename_current)
        self.files.delete_requested.connect(self.delete_current)
        self.files.cut_requested.connect(self.cut_current)
        self.files.paste_requested.connect(self.paste_clip)
        _browsers.append(self)

        self.watcher = QFileSystemWatcher(self)
        self.watcher.directoryChanged.connect(self._dir_changed)
        self._reload = QTimer(self)
        self._reload.setSingleShot(True)
        self._reload.timeout.connect(self._load)
        self.thumbs.ready.connect(self._on_thumb)

        layout = QVBoxLayout(self)
        # Right 7px: scrollbar sits on the list’s right edge → 7px from the card.
        layout.setContentsMargins(10, 8, 7, 8)
        layout.setSpacing(6)
        layout.addLayout(nav)
        layout.addWidget(self.meta)
        layout.addWidget(self.files, 1)

    def _button(self, text: str, tip: str) -> QToolButton:
        button = QToolButton()
        button.setText(text)
        button.setToolTip(tip)
        button.setObjectName("browserNav")
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return button

    def _icon_button(self, icon, tip: str) -> QToolButton:
        button = QToolButton()
        button.setIcon(icon)
        button.setIconSize(QSize(16, 16))
        button.setToolTip(tip)
        button.setObjectName("browserNavIcon")
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setAutoRaise(False)
        return button

    def set_directory(self, path: str, remember: bool = False) -> None:
        target = Path(os.path.abspath(os.path.expanduser(path))) if path else Path.home()
        if not target.is_dir():
            target = Path.home()
        self.go(target, remember=remember)

    def go(self, path: Path, remember: bool = True) -> None:
        path = Path(os.path.abspath(path))
        if not path.is_dir():
            self.message.emit("Немає такої папки")
            return
        # Tab switches often re-point at the same media folder — skip the rescan.
        if self.current is not None and Path(os.path.abspath(self.current)) == path:
            return
        if remember and self.current != path:
            self._back.append(self.current)
            if len(self._back) > 40:
                self._back = self._back[-40:]
            self._forward.clear()
        self.current = path
        self._load()
        self.directory_changed.emit(str(self.current))

    def go_back(self) -> None:
        if not self._back:
            return
        self._forward.append(self.current)
        path = self._back.pop()
        self.go(path, remember=False)

    def go_forward(self) -> None:
        if not self._forward:
            return
        self._back.append(self.current)
        path = self._forward.pop()
        self.go(path, remember=False)

    def go_up(self) -> None:
        parent = self.current.parent
        if parent == self.current:
            return
        self.go(parent)

    def pick_folder(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Відкрити папку", str(self.current))
        if chosen:
            self.go(Path(chosen))

    def _path_entered(self) -> None:
        self.go(Path(self.path_edit.text().strip()))

    def _dir_changed(self, path: str) -> None:
        if os.path.abspath(path) == str(self.current):
            self._reload.start(250)

    def _load(self) -> None:
        self.path_edit.setText(str(self.current))
        self.back_btn.setEnabled(bool(self._back))
        self.forward_btn.setEnabled(bool(self._forward))
        self.up_btn.setEnabled(self.current.parent != self.current)
        self.watcher.blockSignals(True)
        try:
            watched = self.watcher.directories()
            if watched:
                self.watcher.removePaths(watched)
            if self.current.is_dir():
                self.watcher.addPath(str(self.current))
        finally:
            self.watcher.blockSignals(False)
        self.files.clear()
        try:
            entries = list(self.current.iterdir())
        except OSError as exc:
            self.meta.setText("Немає доступу до папки")
            self.message.emit(str(exc))
            return
        folders = []
        media = []
        for entry in entries:
            if entry.name.startswith("."):
                continue
            try:
                is_dir = entry.is_dir()
            except OSError:
                continue
            if is_dir:
                folders.append(entry)
            elif kind_of(str(entry)):
                media.append(entry)
        folders.sort(key=lambda item: _natural_key(item.name))
        media.sort(key=lambda item: _natural_key(item.name))
        folder_icon = self.style().standardIcon(QStyle.StandardPixmap.SP_DirIcon)
        for entry in folders:
            self._add_item(entry.name, str(entry), "dir", folder_icon)
        for entry in media:
            kind = kind_of(str(entry))
            item = self._add_item(entry.name, str(entry), kind, QIcon(placeholder_tile(kind)))
            item.setToolTip(str(entry))
            self.thumbs.request(str(entry))
        bits = []
        if folders:
            bits.append(f"{len(folders)} папок")
        bits.append(f"{len(media)} файлів")
        self.meta.setText(" · ".join(bits))

    def _add_item(self, name: str, path: str, kind: str, icon: QIcon) -> QListWidgetItem:
        item = QListWidgetItem(icon, name)
        item.setData(ROLE_PATH, path)
        item.setData(ROLE_KIND, kind)
        item.setSizeHint(QSize(140, 120))
        if path in _clip.paths:
            item.setForeground(QColor("#9B9A97"))
        self.files.addItem(item)
        return item

    def _current_path(self) -> Path | None:
        item = self.files.currentItem()
        if item is None:
            self.message.emit("Спочатку оберіть файл")
            return None
        path = Path(item.data(ROLE_PATH))
        if not path.exists():
            self.message.emit("Файлу вже немає")
            self._load()
            return None
        return path

    def _selected_paths(self) -> list[Path]:
        paths: list[Path] = []
        missing = False
        for item in self.files.selectedItems():
            raw = item.data(ROLE_PATH)
            if not raw:
                continue
            path = Path(raw)
            if path.exists():
                paths.append(path)
            else:
                missing = True
        if missing and not paths:
            self.message.emit("Файлу вже немає")
            self._load()
            return []
        if not paths:
            self.message.emit("Спочатку оберіть файл")
        return paths

    def rename_current(self) -> None:
        path = self._current_path()
        if path is None:
            return
        name, ok = QInputDialog.getText(self, "Перейменувати", "Нова назва", text=path.name)
        if not ok:
            return
        name = name.strip()
        if not name or name in {".", ".."} or "/" in name or "\\" in name or "\x00" in name:
            self.message.emit("Таку назву не можна використати")
            return
        target = path.with_name(name)
        if target == path:
            return
        try:
            same = target.exists() and target.samefile(path)
        except OSError:
            same = False
        if target.exists() and not same:
            self.message.emit("Файл із такою назвою вже є")
            return
        try:
            if same:
                temporary = path.with_name(f".{path.name}.rename-tmp")
                path.rename(temporary)
                temporary.rename(target)
            else:
                path.rename(target)
        except OSError as exc:
            self.message.emit(str(exc))
            return
        self._load()
        self._select_path(target)

    def delete_current(self) -> None:
        paths = self._selected_paths()
        if not paths:
            return
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Видалити")
        if len(paths) == 1:
            path = paths[0]
            if path.is_dir():
                box.setText(f"Перемістити папку «{path.name}» у Кошик?")
            else:
                box.setText(f"Перемістити «{path.name}» у Кошик?")
        else:
            box.setText(f"Перемістити у Кошик: {len(paths)} елементів?")
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        box.button(QMessageBox.StandardButton.Yes).setText("Видалити")
        box.button(QMessageBox.StandardButton.No).setText("Скасувати")
        box.setDefaultButton(QMessageBox.StandardButton.No)
        if box.exec() != QMessageBox.StandardButton.Yes:
            return
        try:
            _send_to_recycle(paths)
        except OSError as exc:
            self.message.emit(str(exc))
            return
        self._load()
        for browser in list(_browsers):
            if browser is not self:
                browser._load()

    def cut_current(self) -> None:
        paths = self._selected_paths()
        if not paths:
            return
        _clip.paths = [str(path) for path in paths]
        for browser in list(_browsers):
            browser._paint_cut()
        if len(paths) == 1:
            self.message.emit(f"Вирізано: {paths[0].name}")
        else:
            self.message.emit(f"Вирізано: {len(paths)}")

    def paste_clip(self) -> None:
        if not _clip.paths:
            self.message.emit("Немає вирізаних файлів")
            return
        moved = self.move_paths_here(list(_clip.paths), from_clip=True)
        if moved:
            self.message.emit("Вставлено")

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if _mime_has_files(event.mimeData()):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            return
        event.ignore()

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        if _mime_has_files(event.mimeData()):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            return
        event.ignore()

    def dropEvent(self, event) -> None:  # noqa: N802
        paths = _paths_from_mime(event.mimeData())
        if not paths:
            event.ignore()
            return
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        self.move_paths_here(paths)

    def move_paths_here(self, paths: list[str], *, from_clip: bool = False) -> list[Path]:
        """Move files/folders into this browser's folder (delete from source)."""
        if not paths:
            return []
        moved: list[Path] = []
        leftover: list[str] = []
        here = self.current.resolve()
        for raw in paths:
            src = Path(raw)
            if not src.exists():
                continue
            try:
                src_resolved = src.resolve()
            except OSError:
                leftover.append(raw)
                continue
            if src_resolved.parent == here:
                leftover.append(raw)
                continue
            if _nested(src_resolved, here):
                self.message.emit("Не можна перемістити папку саму в себе")
                leftover.append(raw)
                continue
            dest = self.current / src.name
            if dest.exists():
                self.message.emit(f"«{src.name}» уже є в цій папці")
                leftover.append(raw)
                continue
            try:
                shutil.move(str(src), str(dest))
            except OSError as exc:
                self.message.emit(str(exc))
                leftover.append(raw)
                continue
            moved.append(dest)
        if from_clip:
            _clip.paths = leftover
            for browser in list(_browsers):
                browser._paint_cut()
        self._load()
        for browser in list(_browsers):
            if browser is not self:
                browser._load()
        if moved:
            self._select_path(moved[-1])
            if not from_clip:
                self.message.emit(f"Переміщено: {moved[-1].name}" if len(moved) == 1 else f"Переміщено: {len(moved)}")
        return moved

    def _paint_cut(self) -> None:
        for index in range(self.files.count()):
            item = self.files.item(index)
            if item is None:
                continue
            if item.data(ROLE_PATH) in _clip.paths:
                item.setForeground(QColor("#9B9A97"))
            else:
                item.setData(Qt.ItemDataRole.ForegroundRole, None)

    def _select_path(self, path: Path) -> None:
        target = str(path)
        for index in range(self.files.count()):
            item = self.files.item(index)
            if item is not None and item.data(ROLE_PATH) == target:
                self.files.setCurrentItem(item)
                return

    def _activate(self, item: QListWidgetItem) -> None:
        kind = item.data(ROLE_KIND)
        path = Path(item.data(ROLE_PATH))
        if kind == "dir":
            self.go(path)
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            self.message.emit("Не вдалося відкрити файл")

    def _on_thumb(self, path: str, png: str, _error: str) -> None:
        if not png:
            return
        for index in range(self.files.count()):
            item = self.files.item(index)
            if item is None or item.data(ROLE_PATH) != path:
                continue
            pixmap = QPixmap(png)
            if pixmap.isNull():
                return
            tile = cover_tile(pixmap, TILE_W, TILE_H)
            if item.data(ROLE_KIND) == "video":
                tile = with_play_badge(tile)
            item.setIcon(QIcon(tile))
            return
