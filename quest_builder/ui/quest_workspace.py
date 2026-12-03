"""Multi-quest tabs and Chrome-like side-by-side split view."""

from __future__ import annotations

import itertools
import json
from pathlib import Path
from dataclasses import dataclass, field

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QSizePolicy,
    QSplitter,
    QTabBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from quest_builder.models import Document, make_block
from quest_builder.thumbs import resolve_media_path
from quest_builder.ui.web_host import WebEditorHost


_ids = itertools.count(1)


@dataclass
class QuestSession:
    sid: int
    editor: WebEditorHost
    project_path: str | None = None
    media_base: str = ""
    dirty: bool = False
    undo: list = field(default_factory=list)
    redo: list = field(default_factory=list)
    coalesce_key: object | None = None
    loading: bool = False
    restoring: bool = False

    def tab_title(self) -> str:
        name = (self.editor.document().title or "").strip()
        if not name and self.project_path:
            from pathlib import Path

            name = Path(self.project_path).stem.replace(".quest", "")
        name = name or "Без назви"
        return f"{name} •" if self.dirty else name


class _SessionHost:
    """Per-session facade so WebEditorHost checkpoint/media stay local to that quest."""

    def __init__(self, workspace: "QuestWorkspace", session: QuestSession) -> None:
        self._workspace = workspace
        self._session = session

    @property
    def thumbs(self):
        return self._workspace.window.thumbs

    @property
    def _media_base(self) -> str:
        return self._session.media_base

    def checkpoint(self, coalesce_key=None) -> None:
        self._workspace.checkpoint_session(self._session, coalesce_key)

    def notify_changed(self, *_args) -> None:
        self._workspace.notify_session(self._session)

    def _refresh_chrome(self) -> None:
        self._workspace.window._refresh_chrome()

    def set_block_clipboard(self, payload: str) -> None:
        self._workspace.set_block_clipboard(self._session, payload)

    def get_block_clipboard(self) -> str:
        return self._workspace.get_block_clipboard()


class _PaneFrame(QFrame):
    """Clickable frame that reports focus pane index."""

    clicked = Signal(int)

    def __init__(self, index: int, parent=None) -> None:
        super().__init__(parent)
        self.index = index
        self.setObjectName("questPane")
        self.setFrameShape(QFrame.Shape.NoFrame)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.body = QWidget(self)
        body_layout = QVBoxLayout(self.body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)
        layout.addWidget(self.body)
        self._editor: WebEditorHost | None = None

    def set_editor(self, editor: WebEditorHost | None) -> None:
        layout = self.body.layout()
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
        self._editor = editor
        if editor is not None:
            layout.addWidget(editor)
            editor.show()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self.clicked.emit(self.index)
        super().mousePressEvent(event)


class QuestWorkspace(QWidget):
    """Tab strip + one or two editor panes with a width splitter."""

    active_changed = Signal()

    def __init__(self, window) -> None:
        super().__init__()
        self.window = window
        self.sessions: dict[int, QuestSession] = {}
        self._order: list[int] = []
        self._left_id: int | None = None
        self._right_id: int | None = None
        self._split = False
        self._active_pane = 0
        self._block_clipboard = "[]"
        self._holder = QWidget(self)
        self._holder.hide()

        self.tabs = QTabBar()
        self.tabs.setObjectName("questTabs")
        self.tabs.setDocumentMode(True)
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.setExpanding(False)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setDrawBase(False)
        self.tabs.currentChanged.connect(self._on_tab_current)
        self.tabs.tabCloseRequested.connect(self._on_tab_close)
        self.tabs.tabBarClicked.connect(self._on_tab_clicked)
        self.tabs.tabMoved.connect(self._on_tab_moved)

        self.new_btn = QToolButton()
        self.new_btn.setObjectName("quiet")
        self.new_btn.setText("+")
        self.new_btn.setToolTip("Нова вкладка (Ctrl+T)")
        self.new_btn.clicked.connect(lambda: self.new_session(activate=True))

        self.split_btn = QToolButton()
        self.split_btn.setObjectName("quiet")
        self.split_btn.setText("⧉")
        self.split_btn.setCheckable(True)
        self.split_btn.setToolTip("Дві вкладки поруч (як у Chrome). Тягніть межу, щоб змінити ширину.")
        self.split_btn.clicked.connect(self._toggle_split)

        bar = QHBoxLayout()
        bar.setContentsMargins(6, 4, 6, 0)
        bar.setSpacing(6)
        bar.addWidget(self.tabs, 1)
        bar.addWidget(self.new_btn, 0)
        bar.addWidget(self.split_btn, 0)

        self.pane_split = QSplitter(Qt.Orientation.Horizontal)
        self.pane_split.setObjectName("questPaneSplit")
        self.pane_split.setChildrenCollapsible(False)
        self.pane_split.setHandleWidth(6)
        self.left_pane = _PaneFrame(0)
        self.right_pane = _PaneFrame(1)
        self.left_pane.clicked.connect(self._set_active_pane)
        self.right_pane.clicked.connect(self._set_active_pane)
        self.pane_split.addWidget(self.left_pane)
        self.pane_split.addWidget(self.right_pane)
        self.right_pane.hide()

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addLayout(bar)
        root.addWidget(self.pane_split, 1)

        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    # --- public API used by MainWindow ---

    def active_session(self) -> QuestSession | None:
        sid = self._right_id if self._split and self._active_pane == 1 else self._left_id
        return self.sessions.get(sid) if sid is not None else None

    def active_editor(self) -> WebEditorHost | None:
        session = self.active_session()
        return session.editor if session else None

    def session_for_editor(self, editor: WebEditorHost) -> QuestSession | None:
        for session in self.sessions.values():
            if session.editor is editor:
                return session
        return None

    def new_session(self, *, activate: bool = True) -> QuestSession:
        sid = next(_ids)
        host = _SessionHost(self, None)  # type: ignore[arg-type]
        editor = WebEditorHost(host)
        session = QuestSession(sid=sid, editor=editor)
        host._session = session
        self.sessions[sid] = session
        self._order.append(sid)

        session.loading = True
        try:
            empty = Document(title="", blocks=[make_block("text")])
            editor.load_document(empty, "")
        finally:
            session.loading = False
        session.dirty = False

        index = self.tabs.addTab(session.tab_title())
        self.tabs.setTabData(index, sid)
        if activate:
            self._left_id = sid
            self.tabs.blockSignals(True)
            self.tabs.setCurrentIndex(index)
            self.tabs.blockSignals(False)
            self._active_pane = 0
            self._relayout()
            editor.focus_title()
        else:
            editor.setParent(self._holder)
        self.active_changed.emit()
        return session

    def open_in_new_session(self, path: str, document: Document, media_base: str) -> QuestSession:
        # Reuse tab if same path already open.
        for sid, session in self.sessions.items():
            if session.project_path and str(session.project_path) == str(path):
                self.activate_session(sid, pane=self._active_pane if self._split else 0)
                return session

        # Reuse the single blank starter tab instead of stacking empties.
        session = None
        if len(self.sessions) == 1:
            only = next(iter(self.sessions.values()))
            if not only.dirty and not only.project_path:
                session = only

        if session is None:
            session = self.new_session(activate=True)
        else:
            self.activate_session(session.sid, pane=0)

        session.project_path = path
        session.media_base = media_base
        session.loading = True
        try:
            session.editor.load_document(document, media_base)
        finally:
            session.loading = False
        session.dirty = False
        session.undo.clear()
        session.redo.clear()
        session.coalesce_key = None
        self._refresh_tab(session)
        self.active_changed.emit()
        return session

    def activate_session(self, sid: int, pane: int | None = None) -> None:
        if sid not in self.sessions:
            return
        target = self._active_pane if pane is None else pane
        if self._split:
            if target == 1:
                if self._left_id == sid:
                    # Swap panes if the other side already has it.
                    self._left_id, self._right_id = self._right_id, self._left_id
                else:
                    self._right_id = sid
                self._active_pane = 1
            else:
                if self._right_id == sid:
                    self._left_id, self._right_id = self._right_id, self._left_id
                else:
                    self._left_id = sid
                self._active_pane = 0
        else:
            self._left_id = sid
            self._right_id = None
            self._active_pane = 0
        self._sync_tab_selection()
        self._relayout()
        self.active_changed.emit()

    def close_session(self, sid: int, *, force: bool = False) -> bool:
        session = self.sessions.get(sid)
        if not session:
            return True
        if not force and session.dirty:
            if not self.window.confirm_discard_session(session):
                return False
        # Detach editor before delete.
        session.editor.setParent(self._holder)
        session.editor.hide()
        del self.sessions[sid]
        if sid in self._order:
            self._order.remove(sid)
        # Remove tab
        for i in range(self.tabs.count()):
            if self.tabs.tabData(i) == sid:
                self.tabs.blockSignals(True)
                self.tabs.removeTab(i)
                self.tabs.blockSignals(False)
                break
        if self._left_id == sid:
            self._left_id = self._order[0] if self._order else None
        if self._right_id == sid:
            self._right_id = None
            if self._split and self._right_id is None:
                # pick another for right if possible
                for other in self._order:
                    if other != self._left_id:
                        self._right_id = other
                        break
                if self._right_id is None:
                    self._set_split(False)
        if not self._order:
            self.new_session(activate=True)
            return True
        if self._left_id is None:
            self._left_id = self._order[0]
        if self._split and self._right_id is None:
            self._set_split(False)
        self._sync_tab_selection()
        self._relayout()
        self.active_changed.emit()
        # Destroy editor widget
        session.editor.deleteLater()
        return True

    def refresh_tab(self, session: QuestSession) -> None:
        self._refresh_tab(session)

    def notify_session(self, session: QuestSession) -> None:
        if session.loading or session.restoring:
            return
        session.dirty = True
        self._refresh_tab(session)
        if session is self.active_session():
            self.window._refresh_chrome()

    def checkpoint_session(self, session: QuestSession, coalesce_key=None) -> None:
        if session.loading or session.restoring:
            return
        if coalesce_key is not None and coalesce_key == session.coalesce_key:
            return
        snap = session.editor.document().to_dict()
        session.redo.clear()
        if session.undo and session.undo[-1] == snap:
            session.coalesce_key = coalesce_key
            return
        session.undo.append(snap)
        del session.undo[:-25]
        session.coalesce_key = coalesce_key

    def undo_active(self) -> None:
        session = self.active_session()
        if not session or not session.undo:
            return
        session.coalesce_key = None
        current = session.editor.document().to_dict()
        snap = session.undo.pop()
        session.redo.append(current)
        del session.redo[:-25]
        self._restore_session(session, snap)

    def redo_active(self) -> None:
        session = self.active_session()
        if not session or not session.redo:
            return
        session.coalesce_key = None
        current = session.editor.document().to_dict()
        snap = session.redo.pop()
        session.undo.append(current)
        del session.undo[:-25]
        self._restore_session(session, snap)

    def mark_clean(self, session: QuestSession) -> None:
        session.dirty = False
        self._refresh_tab(session)
        if session is self.active_session():
            self.window._refresh_chrome()

    def _normalize_clipboard_media(self, session: QuestSession, payload: str) -> str:
        """Rewrite copied media paths to source absolute files for cross-quest paste."""
        try:
            data = json.loads(payload or "[]")
        except Exception:
            return payload or "[]"
        if not isinstance(data, list):
            return payload or "[]"

        def walk(node):
            if isinstance(node, dict):
                for key, value in list(node.items()):
                    if key == "path" and isinstance(value, str) and value.strip():
                        resolved = resolve_media_path(value.strip(), session.media_base)
                        try:
                            if Path(resolved).is_file():
                                node[key] = str(Path(resolved).resolve())
                        except OSError:
                            pass
                    else:
                        walk(value)
            elif isinstance(node, list):
                for item in node:
                    walk(item)

        walk(data)
        try:
            return json.dumps(data, ensure_ascii=False)
        except Exception:
            return payload or "[]"

    def set_block_clipboard(self, session: QuestSession, payload: str) -> None:
        """Share copied blocks across all open quest tabs/panes."""
        self._block_clipboard = self._normalize_clipboard_media(session, payload or "[]")
        for item in self.sessions.values():
            item.editor.apply_block_clipboard(self._block_clipboard)

    def get_block_clipboard(self) -> str:
        return self._block_clipboard or "[]"

    def any_dirty(self) -> bool:
        return any(s.dirty for s in self.sessions.values())

    def dirty_sessions(self) -> list[QuestSession]:
        return [s for s in self.sessions.values() if s.dirty]

    # --- internals ---

    def _restore_session(self, session: QuestSession, data: dict) -> None:
        session.restoring = True
        session.loading = True
        try:
            session.editor.replace_document(data)
        finally:
            session.loading = False
            session.restoring = False
        session.dirty = True
        self._refresh_tab(session)
        self.window._refresh_chrome()

    def _refresh_tab(self, session: QuestSession) -> None:
        for i in range(self.tabs.count()):
            if self.tabs.tabData(i) == session.sid:
                self.tabs.setTabText(i, session.tab_title())
                tip = session.project_path or "Новий квест"
                self.tabs.setTabToolTip(i, tip)
                break

    def _sync_tab_selection(self) -> None:
        sid = self._right_id if self._split and self._active_pane == 1 else self._left_id
        for i in range(self.tabs.count()):
            if self.tabs.tabData(i) == sid:
                self.tabs.blockSignals(True)
                self.tabs.setCurrentIndex(i)
                self.tabs.blockSignals(False)
                break

    def _set_active_pane(self, index: int) -> None:
        if not self._split:
            index = 0
        if self._active_pane == index:
            return
        self._active_pane = index
        self._sync_tab_selection()
        self.active_changed.emit()

    def _toggle_split(self) -> None:
        self._set_split(not self._split)

    def _set_split(self, enabled: bool) -> None:
        self._split = bool(enabled)
        self.split_btn.setChecked(self._split)
        if self._split:
            if self._left_id is None and self._order:
                self._left_id = self._order[0]
            if self._right_id is None or self._right_id == self._left_id:
                self._right_id = None
                for sid in self._order:
                    if sid != self._left_id:
                        self._right_id = sid
                        break
                if self._right_id is None:
                    # Need a second quest — open a blank tab on the right.
                    other = self.new_session(activate=False)
                    self._right_id = other.sid
            self.right_pane.show()
            self._active_pane = 0
        else:
            # Keep the focused side as the only pane.
            if self._active_pane == 1 and self._right_id is not None:
                self._left_id = self._right_id
            self._right_id = None
            self._active_pane = 0
            self.right_pane.hide()
        self._sync_tab_selection()
        self._relayout()
        self.active_changed.emit()

    def _relayout(self) -> None:
        # Park every editor in the holder first.
        for session in self.sessions.values():
            if session.editor.parent() is not self._holder:
                session.editor.setParent(self._holder)
                session.editor.hide()

        left = self.sessions.get(self._left_id) if self._left_id is not None else None
        right = self.sessions.get(self._right_id) if self._split and self._right_id is not None else None
        self.left_pane.set_editor(left.editor if left else None)
        if self._split and right:
            self.right_pane.show()
            self.right_pane.set_editor(right.editor)
            total = max(self.pane_split.width(), 400)
            sizes = self.pane_split.sizes()
            if not sizes or sizes[1] == 0 or len(sizes) < 2:
                self.pane_split.setSizes([total // 2, total // 2])
        else:
            self.right_pane.set_editor(None)
            self.right_pane.hide()

        self.left_pane.setProperty("activePane", self._active_pane == 0)
        self.right_pane.setProperty("activePane", self._split and self._active_pane == 1)
        self.left_pane.style().unpolish(self.left_pane)
        self.left_pane.style().polish(self.left_pane)
        self.right_pane.style().unpolish(self.right_pane)
        self.right_pane.style().polish(self.right_pane)

    def _on_tab_current(self, index: int) -> None:
        if index < 0:
            return
        sid = self.tabs.tabData(index)
        if sid is None:
            return
        self.activate_session(int(sid))

    def _on_tab_clicked(self, index: int) -> None:
        if index < 0:
            return
        sid = self.tabs.tabData(index)
        if sid is None:
            return
        # Clicking a tab focuses the active pane and assigns that quest to it.
        self.activate_session(int(sid), pane=self._active_pane if self._split else 0)

    def _on_tab_close(self, index: int) -> None:
        sid = self.tabs.tabData(index)
        if sid is None:
            return
        self.close_session(int(sid))

    def _on_tab_moved(self, _frm: int, _to: int) -> None:
        order = []
        for i in range(self.tabs.count()):
            sid = self.tabs.tabData(i)
            if sid is not None:
                order.append(int(sid))
        self._order = order
