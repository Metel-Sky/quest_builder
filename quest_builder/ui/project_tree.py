"""Left-panel project tree: browse locations → NPCs, open quest.json."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QMouseEvent, QPainter
from PySide6.QtWidgets import (
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QMessageBox,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from quest_builder.play_proxy import prune_proxy_cache
from quest_builder.project import ProjectIndex, _looks_like_npc_dir, scan_project
from quest_builder.thumbs import prune_cache
from quest_builder.ui.win_icons import back_icon, forward_icon, up_icon

ROLE_PATH = Qt.ItemDataRole.UserRole
ROLE_KIND = Qt.ItemDataRole.UserRole + 1

_SKIP = {".git", ".cursor", "__pycache__", "node_modules", "dist"}


class _TreeRowDelegate(QStyledItemDelegate):
    """One rounded hover/selection pill — avoids the square branch/decoration artifact."""

    _RADIUS = 6.0
    _HOVER = QColor("#2a2b31")
    _SELECTED = QColor("#3a3b42")

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:  # noqa: N802
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        selected = bool(opt.state & QStyle.StateFlag.State_Selected)
        hovered = bool(opt.state & QStyle.StateFlag.State_MouseOver)
        opt.state &= ~(
            QStyle.StateFlag.State_Selected
            | QStyle.StateFlag.State_MouseOver
            | QStyle.StateFlag.State_HasFocus
        )
        # Folder rows use an item widget for the label/button — keep pill only.
        if selected or hovered:
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(self._SELECTED if selected else self._HOVER)
            painter.drawRoundedRect(
                QRectF(opt.rect).adjusted(0.5, 0.5, -0.5, -0.5),
                self._RADIUS,
                self._RADIUS,
            )
            painter.restore()
        # Folder/NPC rows use an item widget for the label/button — keep pill only.
        if str(index.data(ROLE_KIND) or "") in ("folder", "npc"):
            return
        widget = opt.widget
        style = widget.style() if widget is not None else None
        if style is not None:
            style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, widget)
        else:
            super().paint(painter, opt, index)


class _FolderRowWidget(QWidget):
    """Folder row with a real «+ квест» button (delegate paint-clicks are unreliable)."""

    create_clicked = Signal()
    open_folder = Signal()

    def __init__(self, name: str, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("projectTreeFolderRow")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._selected = False
        self._hover = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 1, 4, 4)
        layout.setSpacing(6)

        self.name_label = QLabel(name)
        self.name_label.setObjectName("projectTreeFolderName")
        self.name_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(self.name_label, 1)

        self.btn = QToolButton()
        self.btn.setObjectName("treeCreateQuestBtn")
        self.btn.setText("+ квест")
        self.btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn.setToolTip("Створити порожній квест у цій папці")
        self.btn.clicked.connect(self.create_clicked.emit)
        self.btn.hide()
        layout.addWidget(self.btn, 0, Qt.AlignmentFlag.AlignVCenter)

    def set_row_active(self, *, selected: bool = False, hovered: bool = False) -> None:
        self._selected = bool(selected)
        self._hover = bool(hovered)
        self.btn.setVisible(self._selected or self._hover)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        # Select the tree row when clicking the name area (not only the button).
        if event.button() == Qt.MouseButton.LeftButton:
            tree = self.parentWidget()
            while tree is not None and not isinstance(tree, QTreeWidget):
                tree = tree.parentWidget()
            if isinstance(tree, QTreeWidget):
                for i in range(tree.topLevelItemCount()):
                    item = tree.topLevelItem(i)
                    if tree.itemWidget(item, 0) is self:
                        tree.setCurrentItem(item)
                        break
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            if not self.btn.isVisible() or not self.btn.geometry().contains(event.position().toPoint()):
                self.open_folder.emit()
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        self.set_row_active(selected=self._selected, hovered=True)
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        self.set_row_active(selected=self._selected, hovered=False)
        super().leaveEvent(event)


class ProjectTree(QWidget):
    open_quest = Signal(str)  # absolute quest.json path
    create_quest = Signal(str)  # absolute folder path → new empty quest for that NPC

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("projectTree")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._root: Path | None = None
        self._cwd: Path | None = None
        self._index: ProjectIndex | None = None
        self._back: list[Path] = []
        self._forward: list[Path] = []
        self._listing_fp: tuple | None = None

        head = QWidget()
        head_l = QHBoxLayout(head)
        head_l.setContentsMargins(0, 0, 0, 0)
        head_l.setSpacing(4)

        self.back_btn = self._icon_button(back_icon(), "Назад")
        self.forward_btn = self._icon_button(forward_icon(), "Вперед")
        self.up_btn = self._icon_button(up_icon(), "Вгору")
        self.back_btn.clicked.connect(self.go_back)
        self.forward_btn.clicked.connect(self.go_forward)
        self.up_btn.clicked.connect(self.go_up)
        head_l.addWidget(self.back_btn)
        head_l.addWidget(self.forward_btn)
        head_l.addWidget(self.up_btn)

        self.title = QLabel("Проєкт")
        self.title.setObjectName("projectTreeTitle")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        head_l.addWidget(self.title, 1)

        self.menu_btn = QToolButton()
        self.menu_btn.setObjectName("quiet")
        self.menu_btn.setText("⋯")
        self.menu_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self)
        self.act_mkdir = QAction("Створити папку", self)
        self.act_mkdir.triggered.connect(self.create_folder)
        menu.addAction(self.act_mkdir)
        self.menu_btn.setMenu(menu)
        head_l.addWidget(self.menu_btn)

        self.tree = QTreeWidget()
        self.tree.setObjectName("projectTreeView")
        self.tree.setHeaderHidden(True)
        self.tree.setAnimated(True)
        self.tree.setExpandsOnDoubleClick(False)
        self.tree.setRootIsDecorated(False)
        self.tree.setIndentation(0)
        self.tree.setAllColumnsShowFocus(False)
        self.tree.setAttribute(Qt.WidgetAttribute.WA_MacShowFocusRect, False)
        self.tree.setMouseTracking(True)
        self.tree.setItemDelegate(_TreeRowDelegate(self.tree))
        self.tree.itemDoubleClicked.connect(self._on_double)
        self.tree.itemActivated.connect(self._on_double)
        self.tree.currentItemChanged.connect(self._on_current_changed)

        self.hint = QLabel("Відкрий папку на кшталт Have_it_all Quests")
        self.hint.setObjectName("projectTreeHint")
        self.hint.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(4)
        layout.addWidget(head)
        layout.addWidget(self.tree, 1)
        layout.addWidget(self.hint)

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(1000)
        self._poll_timer.timeout.connect(self._poll_folder)
        self._poll_timer.start()

        self._cache_timer = QTimer(self)
        self._cache_timer.setInterval(60_000)
        self._cache_timer.timeout.connect(self._cleanup_cache)
        self._cache_timer.start()

        self._apply_empty()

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

    @property
    def project_root(self) -> str:
        return str(self._root) if self._root else ""

    def set_project(self, root: str | Path | None) -> None:
        if not root:
            self._root = None
            self._cwd = None
            self._index = None
            self._back.clear()
            self._forward.clear()
            self._apply_empty()
            return
        path = Path(root)
        if not path.is_dir():
            self._root = None
            self._cwd = None
            self._index = None
            self._back.clear()
            self._forward.clear()
            self._apply_empty()
            return
        self._root = path.resolve()
        self._cwd = self._root
        self._back.clear()
        self._forward.clear()
        self.refresh()

    def go(self, path: Path, *, remember: bool = True) -> None:
        if not self._root:
            return
        path = Path(path).resolve()
        try:
            path.relative_to(self._root)
        except ValueError:
            return
        if not path.is_dir():
            return
        if self._cwd is not None and self._cwd.resolve() == path:
            return
        if remember and self._cwd is not None and self._cwd != path:
            self._back.append(self._cwd)
            if len(self._back) > 40:
                self._back = self._back[-40:]
            self._forward.clear()
        self._cwd = path
        self._rebuild_list()

    def go_back(self) -> None:
        if not self._back or self._cwd is None:
            return
        self._forward.append(self._cwd)
        self.go(self._back.pop(), remember=False)

    def go_forward(self) -> None:
        if not self._forward or self._cwd is None:
            return
        self._back.append(self._cwd)
        self.go(self._forward.pop(), remember=False)

    def go_up(self) -> None:
        if not self._root or not self._cwd or self._cwd == self._root:
            return
        parent = self._cwd.parent
        try:
            parent.relative_to(self._root)
        except ValueError:
            return
        self.go(parent)

    def create_folder(self) -> None:
        if not self._root or not self._cwd or not self._cwd.is_dir():
            return
        name, ok = QInputDialog.getText(self, "Створити папку", "Назва папки:")
        if not ok:
            return
        name = name.strip()
        if not name or name in {".", ".."} or any(ch in name for ch in r'\/:*?"<>|'):
            QMessageBox.warning(self, "Створити папку", "Таку назву не можна використати.")
            return
        if name.casefold() in {"media", "page", "quests"}:
            QMessageBox.warning(self, "Створити папку", f"Назва «{name}» зарезервована.")
            return
        target = self._cwd / name
        if target.exists():
            QMessageBox.warning(self, "Створити папку", f"«{name}» уже є в цій папці.")
            return
        try:
            target.mkdir(parents=False, exist_ok=False)
        except OSError as exc:
            QMessageBox.warning(self, "Створити папку", str(exc))
            return
        self.refresh()
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            if str(item.data(0, ROLE_PATH) or "") == str(target.resolve()):
                self.tree.setCurrentItem(item)
                break

    def refresh(self) -> None:
        if not self._root or not self._root.is_dir():
            self._apply_empty()
            return
        self._index = scan_project(self._root)
        if self._cwd is None or not self._cwd.is_dir():
            self._cwd = self._root
        else:
            try:
                self._cwd.relative_to(self._root)
            except ValueError:
                self._cwd = self._root
        self._rebuild_list()

    def _cwd_children(self) -> list[Path]:
        if not self._cwd:
            return []
        try:
            return sorted(
                [
                    p
                    for p in self._cwd.iterdir()
                    if p.is_dir() and p.name not in _SKIP and not p.name.startswith(".")
                ],
                key=lambda p: p.name.casefold(),
            )
        except OSError:
            return []

    def _fingerprint(self, children: list[Path] | None = None) -> tuple:
        rows: list[tuple[str, str, str]] = []
        for child in children if children is not None else self._cwd_children():
            quest = _looks_like_npc_dir(child)
            if quest is not None:
                rows.append((child.name, "npc", str(quest.resolve())))
            else:
                rows.append((child.name, "folder", str(child.resolve())))
        return tuple(rows)

    def _selected_path(self) -> str:
        item = self.tree.currentItem()
        if item is None:
            return ""
        return str(item.data(0, ROLE_PATH) or "")

    def _restore_selection(self, path: str) -> None:
        if not path:
            return
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            if str(item.data(0, ROLE_PATH) or "") == path:
                self.tree.setCurrentItem(item)
                return

    def _poll_folder(self) -> None:
        if not self._root:
            return
        if not self._root.is_dir():
            self._root = None
            self._cwd = None
            self._back.clear()
            self._forward.clear()
            self._apply_empty()
            return
        if self._cwd is None or not self._cwd.is_dir():
            cursor = self._cwd or self._root
            while cursor is not None and cursor != self._root and not cursor.is_dir():
                cursor = cursor.parent
            self._cwd = cursor if cursor is not None and cursor.is_dir() else self._root
            self._rebuild_list()
            return
        try:
            self._cwd.relative_to(self._root)
        except ValueError:
            self._cwd = self._root
            self._rebuild_list()
            return
        fp = self._fingerprint()
        if fp == self._listing_fp:
            return
        selected = self._selected_path()
        self._rebuild_list(children_fp=fp)
        self._restore_selection(selected)

    def _cleanup_cache(self) -> None:
        if self._root and self._root.is_dir():
            selected = self._selected_path()
            self.refresh()
            self._restore_selection(selected)
        try:
            prune_cache()
        except OSError:
            pass
        try:
            prune_proxy_cache()
        except OSError:
            pass

    def _folder_row(self, item: QTreeWidgetItem | None) -> _FolderRowWidget | None:
        if item is None:
            return None
        widget = self.tree.itemWidget(item, 0)
        return widget if isinstance(widget, _FolderRowWidget) else None

    def _sync_folder_buttons(self) -> None:
        current = self.tree.currentItem()
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            row = self._folder_row(item)
            if row is None:
                continue
            row.set_row_active(selected=item is current, hovered=row._hover)

    def _on_current_changed(
        self, current: QTreeWidgetItem | None, _previous: QTreeWidgetItem | None
    ) -> None:
        del _previous
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            row = self._folder_row(item)
            if row is None:
                continue
            row.set_row_active(selected=item is current, hovered=row._hover and item is not current)

    def _npc_folder_from_quest(self, quest_path: str | Path) -> Path:
        folder = Path(quest_path).resolve().parent
        if folder.name.casefold() == "page":
            folder = folder.parent
        return folder

    def _attach_folder_row(
        self,
        item: QTreeWidgetItem,
        name: str,
        folder_path: str,
        *,
        kind: str = "folder",
        quest_path: str = "",
    ) -> None:
        row = _FolderRowWidget(name)
        if kind == "npc":
            row.btn.setToolTip("Створити ще один квест у цій папці персонажа")
        row.create_clicked.connect(lambda p=folder_path: self.create_quest.emit(p))
        if kind == "npc" and quest_path:
            row.open_folder.connect(lambda p=quest_path: self.open_quest.emit(p))
        else:
            row.open_folder.connect(lambda p=folder_path: self.go(Path(p)))
        item.setText(0, "")  # label lives in the widget
        item.setSizeHint(0, QSize(0, 28))
        self.tree.setItemWidget(item, 0, row)

    def _rebuild_list(self, children_fp: tuple | None = None) -> None:
        if not self._root or not self._cwd:
            self._apply_empty()
            return
        self.tree.clear()
        self.hint.hide()
        self.title.setText(self._cwd.name if self._cwd != self._root else self._root.name)
        self.title.setToolTip(str(self._cwd))

        children = self._cwd_children()
        if children_fp is None:
            children_fp = self._fingerprint(children)
        self._listing_fp = children_fp

        if not children and children_fp == ():
            # Distinguish empty vs inaccessible: try a probe.
            try:
                next(self._cwd.iterdir(), None)
            except OSError:
                self.hint.setText("Немає доступу до папки")
                self.hint.show()
                self._sync_nav()
                return

        for name, kind, path in children_fp:
            item = QTreeWidgetItem([name])
            item.setData(0, ROLE_KIND, kind)
            item.setData(0, ROLE_PATH, path)
            item.setToolTip(0, path)
            self.tree.addTopLevelItem(item)
            if kind == "folder":
                self._attach_folder_row(item, name, path, kind="folder")
            elif kind == "npc":
                folder = self._npc_folder_from_quest(path)
                self._attach_folder_row(
                    item,
                    name,
                    str(folder.resolve()),
                    kind="npc",
                    quest_path=path,
                )

        if not children_fp:
            self.hint.setText("У папці немає підпапок")
            self.hint.show()
        self._sync_nav()
        self._sync_folder_buttons()

    def highlight_quest(self, quest_path: str) -> None:
        if not quest_path or not self._root:
            return
        target = Path(quest_path).resolve()
        # Prefer showing the NPC’s parent folder and selecting the NPC row.
        npc_dir = target.parent
        if npc_dir.name.casefold() == "page":
            npc_dir = npc_dir.parent
        try:
            npc_dir.relative_to(self._root)
        except ValueError:
            return
        parent = npc_dir.parent if npc_dir != self._root else self._root
        # Same folder already listed — only update selection (go() rebuilds the tree).
        if self._cwd is None or self._cwd.resolve() != parent.resolve():
            self.go(parent, remember=True)
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            if str(item.data(0, ROLE_PATH) or "") == str(target):
                self.tree.setCurrentItem(item)
                return
            # npc.json or legacy quest → select the NPC row by folder
            kind = item.data(0, ROLE_KIND)
            item_path = str(item.data(0, ROLE_PATH) or "")
            if kind == "npc":
                try:
                    row_npc = Path(item_path)
                    if row_npc.name.casefold() == "npc.json":
                        row_npc = row_npc.parent
                    elif row_npc.parent.name.casefold() == "page":
                        row_npc = row_npc.parent.parent
                    else:
                        row_npc = row_npc.parent
                    if row_npc.resolve() == npc_dir.resolve():
                        self.tree.setCurrentItem(item)
                        return
                except OSError:
                    pass
            if kind == "folder" and item_path == str(npc_dir):
                self.tree.setCurrentItem(item)
                return

    def _sync_nav(self) -> None:
        has_root = self._root is not None
        self.back_btn.setEnabled(has_root and bool(self._back))
        self.forward_btn.setEnabled(has_root and bool(self._forward))
        self.up_btn.setEnabled(has_root and self._cwd is not None and self._cwd != self._root)
        self.act_mkdir.setEnabled(has_root and self._cwd is not None and self._cwd.is_dir())

    def _apply_empty(self) -> None:
        self.tree.clear()
        self._listing_fp = None
        self._index = None
        self.title.setText("Проєкт")
        self.title.setToolTip("")
        self.hint.setText("Відкрий папку на кшталт Have_it_all Quests")
        self.hint.show()
        self._sync_nav()

    def _on_double(self, item: QTreeWidgetItem, _column: int = 0) -> None:
        if not item:
            return
        kind = item.data(0, ROLE_KIND)
        path = item.data(0, ROLE_PATH)
        if not path:
            return
        if kind == "folder":
            self.go(Path(path))
            return
        if kind == "npc":
            self.open_quest.emit(str(path))
