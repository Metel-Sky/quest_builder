"""Multi-quest tabs and Chrome-like side-by-side split view."""

from __future__ import annotations

import itertools
import json
from pathlib import Path
from dataclasses import dataclass, field

from PySide6.QtCore import QEvent, QMimeData, QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QDrag, QMouseEvent, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QSizePolicy,
    QSplitter,
    QTabBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

MIME_SESSION = "application/x-qb-session-id"

from quest_builder.models import MIME_FILE, MIME_NEW, Document, make_block
from quest_builder.thumbs import resolve_media_path
from quest_builder.ui.dnd import paths_from_mime
from quest_builder.ui.dnd_log import dnd_log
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
    # Absolute path to Have_it_all-style project root (locations → NPCs).
    game_project_root: str = ""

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

    def remember_scroll(self, y: int) -> None:
        path = self._session.project_path
        if not path:
            return
        self._workspace.window.remember_scroll_for(path, y)

    def set_block_clipboard(self, payload: str) -> None:
        self._workspace.set_block_clipboard(self._session, payload)

    def get_block_clipboard(self) -> str:
        return self._workspace.get_block_clipboard()

    def quest_context(self) -> dict:
        return self._workspace.quest_context(self._session)

    def open_mirror_owner(self, ref_doc: str, ref_block_id: str) -> None:
        self._workspace.window.open_mirror_owner(ref_doc, ref_block_id)

    def open_npc_quest(self, rel_path: str) -> None:
        window = self._workspace.window
        session = self._session
        npc_folder = ""
        if session.project_path and str(session.project_path).lower().endswith("npc.json"):
            npc_folder = str(Path(session.project_path).parent)
        elif session.media_base:
            npc_folder = session.media_base
        opener = getattr(window, "open_npc_quest", None)
        if callable(opener):
            opener(npc_folder, rel_path)

    @property
    def game_project_root(self) -> str:
        return self._session.game_project_root or getattr(self._workspace.window, "game_project_root", "") or ""


class QuestTabBar(QTabBar):
    """Tab strip whose background plaque extends under the canvas without moving label/×."""

    PLAQUE = 8
    tab_drop_reorder = Signal(int, int)  # from_index, to_index

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self._hover = -1
        self._press_index = -1
        self._press_pos = QPoint()
        self._dragging = False

    def tabSizeHint(self, index: int) -> QSize:  # noqa: N802
        size = super().tabSizeHint(index)
        return QSize(size.width(), size.height() + self.PLAQUE)

    def minimumTabSizeHint(self, index: int) -> QSize:  # noqa: N802
        size = super().minimumTabSizeHint(index)
        return QSize(size.width(), size.height() + self.PLAQUE)

    def tabLayoutChange(self) -> None:  # noqa: N802
        super().tabLayoutChange()
        self._place_close_buttons()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._place_close_buttons()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            self._press_index = self.tabAt(pos)
            self._press_pos = QPoint(pos)
            self._dragging = False
            # Don't start a tab drag from the close button.
            button = self.tabButton(self._press_index, QTabBar.ButtonPosition.RightSide) if self._press_index >= 0 else None
            if button is not None and button.isVisible() and button.geometry().contains(pos):
                self._press_index = -1
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        hover = self.tabAt(event.position().toPoint())
        if hover != self._hover:
            self._hover = hover
            self.update()
        if (
            self._press_index >= 0
            and not self._dragging
            and event.buttons() & Qt.MouseButton.LeftButton
            and (event.position().toPoint() - self._press_pos).manhattanLength()
            >= QApplication.startDragDistance()
        ):
            sid = self.tabData(self._press_index)
            if sid is not None:
                self._dragging = True
                drag = QDrag(self)
                mime = QMimeData()
                mime.setData(MIME_SESSION, str(int(sid)).encode("utf-8"))
                mime.setText(self.tabText(self._press_index))
                drag.setMimeData(mime)
                drag.exec(Qt.DropAction.MoveAction)
                self._press_index = -1
                self._dragging = False
                return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self._press_index = -1
        self._dragging = False
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        if self._hover != -1:
            self._hover = -1
            self.update()
        super().leaveEvent(event)

    def _session_from_mime(self, mime) -> int | None:
        if mime is None or not mime.hasFormat(MIME_SESSION):
            return None
        try:
            return int(bytes(mime.data(MIME_SESSION)).decode("utf-8"))
        except (TypeError, ValueError):
            return None

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if self._session_from_mime(event.mimeData()) is not None:
            event.acceptProposedAction()
            return
        event.ignore()

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        if self._session_from_mime(event.mimeData()) is not None:
            event.acceptProposedAction()
            return
        event.ignore()

    def dropEvent(self, event) -> None:  # noqa: N802
        sid = self._session_from_mime(event.mimeData())
        if sid is None:
            event.ignore()
            return
        from_index = -1
        for i in range(self.count()):
            if self.tabData(i) == sid:
                from_index = i
                break
        if from_index < 0:
            event.ignore()
            return
        to_index = self.tabAt(event.position().toPoint())
        if to_index < 0:
            to_index = self.count() - 1
        if to_index != from_index:
            self.tab_drop_reorder.emit(from_index, to_index)
        event.acceptProposedAction()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        for index in range(self.count()):
            self._paint_tab(painter, index)
        self._place_close_buttons()

    def _upper_rect(self, rect: QRect) -> QRect:
        return QRect(rect.x(), rect.y(), rect.width(), max(1, rect.height() - self.PLAQUE))

    def _place_close_buttons(self) -> None:
        for index in range(self.count()):
            button = self.tabButton(index, QTabBar.ButtonPosition.RightSide)
            if button is None:
                continue
            tab = self.tabRect(index)
            upper = self._upper_rect(tab)
            bw = button.width()
            bh = button.height()
            button.move(tab.right() - bw - 6, upper.y() + max(0, (upper.height() - bh) // 2))

    def _paint_tab(self, painter: QPainter, index: int) -> None:
        rect = self.tabRect(index)
        if not rect.isValid():
            return
        selected = index == self.currentIndex()
        hovered = index == self._hover and not selected
        if selected:
            bg, border = QColor("#222328"), QColor("#45464f")
            fg = QColor("#f3f3f3")
        elif hovered:
            bg, border = QColor("#2a2b31"), QColor("#2c2d33")
            fg = QColor("#ececec")
        else:
            bg, border = QColor("#1a1b1e"), QColor("#2c2d33")
            fg = QColor("#bdbdc6")

        path = QPainterPath()
        x = float(rect.x()) + 0.5
        y = float(rect.y()) + 0.5
        w = float(rect.width()) - 1.0
        h = float(rect.height()) - 0.5
        r = 6.0
        path.moveTo(x, y + h)
        path.lineTo(x, y + r)
        path.quadTo(x, y, x + r, y)
        path.lineTo(x + w - r, y)
        path.quadTo(x + w, y, x + w, y + r)
        path.lineTo(x + w, y + h)
        path.closeSubpath()
        painter.setPen(QPen(border, 1.0))
        painter.setBrush(bg)
        painter.drawPath(path)

        # Label stays in the upper band; plaque below is empty fill only.
        upper = self._upper_rect(rect).adjusted(10, 0, -22, 0)
        painter.setPen(fg)
        painter.drawText(
            upper,
            int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
            self.tabText(index),
        )


class _PaneFrame(QFrame):
    """Clickable frame that reports focus pane index and accepts tab drops."""

    clicked = Signal(int)
    session_dropped = Signal(int, int, object)  # pane, sid, local QPoint | None

    def __init__(self, index: int, parent=None) -> None:
        super().__init__(parent)
        self.index = index
        self.setObjectName("questPane")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setAcceptDrops(True)
        # Full-bleed WebEngine; rounded stroke is #canvas-chrome inside the page.
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.body = QWidget(self)
        self.body.setObjectName("questPaneBody")
        self.body.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.body.setAcceptDrops(True)
        body_layout = QVBoxLayout(self.body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)
        layout.addWidget(self.body)
        self._editor: WebEditorHost | None = None

    def set_editor(self, editor: WebEditorHost | None) -> None:
        if self._editor is editor:
            if editor is not None:
                editor.show()
            return
        if self._editor is not None:
            self._editor.removeEventFilter(self)
            view = getattr(self._editor, "view", None)
            if view is not None:
                view.removeEventFilter(self)
        layout = self.body.layout()
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.hide()
        self._editor = editor
        if editor is not None:
            layout.addWidget(editor)
            editor.show()
            editor.installEventFilter(self)
            view = getattr(editor, "view", None)
            if view is not None:
                view.installEventFilter(self)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self.clicked.emit(self.index)
        super().mousePressEvent(event)

    def _session_from_mime(self, mime) -> int | None:
        if mime is None or not mime.hasFormat(MIME_SESSION):
            return None
        try:
            return int(bytes(mime.data(MIME_SESSION)).decode("utf-8"))
        except (TypeError, ValueError):
            return None

    def _is_palette_mime(self, mime) -> bool:
        if mime is None:
            return False
        return (
            mime.hasFormat(MIME_NEW)
            or mime.hasFormat(MIME_FILE)
            or bool(paths_from_mime(mime))
        )

    def _forward_palette_drag(self, event, watched=None) -> bool:
        """Palette/file drops belong to the web editor — never ignore them here."""
        if self._editor is None or not self._is_palette_mime(event.mimeData()):
            return False
        et = event.type()
        if et == QEvent.Type.Drop:
            handle = getattr(self._editor, "_handle_drop", None)
            if callable(handle):
                handle(event, watched if watched is not None else self._editor)
            else:
                event.ignore()
                return True
        else:
            event.acceptProposedAction()
        return True

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        et = event.type()
        if et not in (QEvent.Type.DragEnter, QEvent.Type.DragMove, QEvent.Type.Drop):
            return False
        sid = self._session_from_mime(event.mimeData())
        if sid is None:
            # Palette/file drops: do not steal — WebEditorHost handles them on the view.
            return False
        if et == QEvent.Type.Drop:
            pos = event.position().toPoint() if hasattr(event, "position") else None
            if pos is not None and watched is not self:
                try:
                    pos = watched.mapTo(self, pos)
                except Exception:
                    pass
            self.session_dropped.emit(self.index, sid, pos)
            event.acceptProposedAction()
        else:
            event.acceptProposedAction()
        return True

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if self._session_from_mime(event.mimeData()) is not None:
            dnd_log("pane.dragEnter session")
            event.acceptProposedAction()
            return
        if self._forward_palette_drag(event, self):
            dnd_log("pane.dragEnter forward palette")
            return
        dnd_log(f"pane.dragEnter IGNORE formats={list(event.mimeData().formats())}")
        event.ignore()

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        if self._session_from_mime(event.mimeData()) is not None:
            event.acceptProposedAction()
            return
        if self._forward_palette_drag(event, self):
            return
        event.ignore()

    def dropEvent(self, event) -> None:  # noqa: N802
        sid = self._session_from_mime(event.mimeData())
        if sid is not None:
            pos = event.position().toPoint() if hasattr(event, "position") else None
            self.session_dropped.emit(self.index, sid, pos)
            event.acceptProposedAction()
            return
        if self._forward_palette_drag(event, self):
            dnd_log("pane.drop forward palette")
            return
        dnd_log(f"pane.drop IGNORE formats={list(event.mimeData().formats())}")
        event.ignore()


class QuestWorkspace(QWidget):
    """Tab strip + one or two editor panes with a width splitter."""

    active_changed = Signal()

    def __init__(self, window) -> None:
        super().__init__()
        # objectName may be overridden by MainWindow to "panelCard".
        self.setObjectName("questWorkspace")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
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

        self.tabs = QuestTabBar()
        self.tabs.setObjectName("questTabs")
        self.tabs.setDocumentMode(True)
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(False)
        self.tabs.setExpanding(False)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setDrawBase(False)
        self.tabs.currentChanged.connect(self._on_tab_current)
        self.tabs.tabCloseRequested.connect(self._on_tab_close)
        self.tabs.tabBarClicked.connect(self._on_tab_clicked)
        self.tabs.tab_drop_reorder.connect(self._on_tab_reorder)

        self.new_btn = QToolButton()
        self.new_btn.setObjectName("tabBarBtnPlus")
        self.new_btn.setText("+")
        self.new_btn.setToolTip("Нова вкладка (Ctrl+T)")
        self.new_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.new_btn.setAutoRaise(False)
        self.new_btn.clicked.connect(lambda: self.new_session(activate=True))

        self.split_btn = QToolButton()
        self.split_btn.setObjectName("tabBarBtn")
        self.split_btn.setText("⧉")
        self.split_btn.setCheckable(True)
        self.split_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.split_btn.setAutoRaise(False)
        self.split_btn.setToolTip(
            "Дві вкладки поруч (як у Chrome). Перетягніть вкладку на праве вікно або межу між ними."
        )
        self.split_btn.clicked.connect(self._toggle_split)

        # Left edge flush with canvas; tab plaque tucks under the canvas.
        # Manual geometry (not VBox): Qt clamps negative layout margins to 0.
        self._tab_row = QWidget(self)
        self._tab_row.setObjectName("questTabRow")
        bar = QHBoxLayout(self._tab_row)
        bar.setContentsMargins(0, 2, 6, 0)
        bar.setSpacing(6)
        bar.addWidget(self.tabs, 1)
        # Top-align with the tab label (row is taller because of the under-canvas plaque).
        bar.addWidget(self.new_btn, 0, Qt.AlignmentFlag.AlignTop)
        bar.addWidget(self.split_btn, 0, Qt.AlignmentFlag.AlignTop)

        self.pane_split = QSplitter(Qt.Orientation.Horizontal, self)
        self.pane_split.setObjectName("questPaneSplit")
        self.pane_split.setChildrenCollapsible(False)
        # 5px gutter between split canvas cards (same as main/right split).
        self.pane_split.setHandleWidth(5)
        self.left_pane = _PaneFrame(0)
        self.right_pane = _PaneFrame(1)
        self.left_pane.clicked.connect(self._set_active_pane)
        self.right_pane.clicked.connect(self._set_active_pane)
        self.left_pane.session_dropped.connect(self._on_session_dropped)
        self.right_pane.session_dropped.connect(self._on_session_dropped)
        self.pane_split.addWidget(self.left_pane)
        self.pane_split.addWidget(self.right_pane)
        self.right_pane.hide()

        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._relayout_chrome()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._relayout_chrome()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._relayout_chrome()

    def _relayout_chrome(self) -> None:
        """Stack canvas over the tab plaque so there is no black gap between them."""
        w = max(0, self.width())
        h = max(0, self.height())
        if w <= 0 or h <= 0:
            return
        # Tab row height from content (tab sizeHint already includes PLAQUE).
        bar = self._tab_row.layout()
        bar_pad = 0
        if bar is not None:
            margins = bar.contentsMargins()
            bar_pad = margins.top() + margins.bottom()
        tab_h = max(
            self.tabs.sizeHint().height() + bar_pad,
            self.new_btn.sizeHint().height() + bar_pad,
            24 + QuestTabBar.PLAQUE + bar_pad,
        )
        overlap = QuestTabBar.PLAQUE
        canvas_y = max(0, tab_h - overlap)
        self._tab_row.setGeometry(0, 0, w, tab_h)
        self.pane_split.setGeometry(0, canvas_y, w, max(0, h - canvas_y))
        # Canvas (and its top border) paints over the lower plaque of the tab.
        self.pane_split.raise_()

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
        root = getattr(self.window, "game_project_root", "") or ""
        session = QuestSession(sid=sid, editor=editor, game_project_root=root)
        host._session = session
        self.sessions[sid] = session
        self._order.append(sid)
        try:
            editor.set_game_project_root(root)
        except Exception:
            pass
        try:
            editor.set_locations_tree(
                getattr(self.window, "locations_tree", None) or [],
                getattr(self.window, "locations_by_id", None) or {},
            )
        except Exception:
            pass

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
        session.game_project_root = getattr(self.window, "game_project_root", "") or ""
        try:
            session.editor.set_game_project_root(session.game_project_root)
        except Exception:
            pass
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
                if self._right_id == sid and self._active_pane == 1:
                    self._sync_tab_selection()
                    return
                if self._left_id == sid:
                    # Swap panes if the other side already has it.
                    self._left_id, self._right_id = self._right_id, self._left_id
                else:
                    self._right_id = sid
                self._active_pane = 1
            else:
                if self._left_id == sid and self._active_pane == 0:
                    self._sync_tab_selection()
                    return
                if self._right_id == sid:
                    self._left_id, self._right_id = self._right_id, self._left_id
                else:
                    self._left_id = sid
                self._active_pane = 0
        else:
            if self._left_id == sid and self._active_pane == 0 and self._right_id is None:
                self._sync_tab_selection()
                return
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

    @staticmethod
    def _undo_snap(data: dict) -> dict:
        """Copy doc dict for undo without scroll_y (viewport is not an edit)."""
        snap = dict(data or {})
        snap.pop("scroll_y", None)
        return snap

    def checkpoint_session(self, session: QuestSession, coalesce_key=None) -> None:
        if session.loading or session.restoring:
            return
        if coalesce_key is not None and coalesce_key == session.coalesce_key:
            return
        snap = self._undo_snap(session.editor.document().to_dict())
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
        current = self._undo_snap(session.editor.document().to_dict())
        snap = session.undo.pop()
        session.redo.append(current)
        del session.redo[:-25]
        self._restore_session(session, snap)

    def redo_active(self) -> None:
        session = self.active_session()
        if not session or not session.redo:
            return
        session.coalesce_key = None
        current = self._undo_snap(session.editor.document().to_dict())
        snap = session.redo.pop()
        session.undo.append(current)
        del session.undo[:-25]
        self._restore_session(session, snap)

    def mark_clean(self, session: QuestSession) -> None:
        session.dirty = False
        self._refresh_tab(session)
        if session is self.active_session():
            self.window._refresh_chrome()

    def quest_context(self, session: QuestSession) -> dict:
        from quest_builder.project import npc_name_from_quest_path, rel_doc_for

        root = session.game_project_root or getattr(self.window, "game_project_root", "") or ""
        path = session.project_path or ""
        rel = rel_doc_for(path, root) if root and path else ""
        npc = npc_name_from_quest_path(path) if path else ""
        return {
            "projectRoot": root,
            "relDoc": rel,
            "npc": npc,
            "questPath": path,
            "mediaBase": session.media_base or "",
            "locationsTree": list(getattr(self.window, "locations_tree", None) or []),
            "locationsById": dict(getattr(self.window, "locations_by_id", None) or {}),
        }

    def push_locations(self, tree: list, by_id: dict) -> None:
        for session in self.sessions.values():
            try:
                session.editor.set_locations_tree(tree, by_id)
            except Exception:
                pass

    def _normalize_clipboard_media(self, session: QuestSession, payload: str) -> str:
        """Rewrite copied media paths; wrap with source meta for mirror paste."""
        try:
            data = json.loads(payload or "[]")
        except Exception:
            return payload or "[]"

        blocks = data
        source_meta = None
        if isinstance(data, dict) and isinstance(data.get("blocks"), list):
            blocks = data["blocks"]
            source_meta = data.get("source") if isinstance(data.get("source"), dict) else None
        elif not isinstance(data, list):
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

        walk(blocks)
        ctx = self.quest_context(session)
        if source_meta is None:
            source_meta = ctx
        elif isinstance(source_meta, dict):
            # Fill blanks from the copying tab (JS context can miss relDoc).
            for key in ("projectRoot", "relDoc", "npc", "questPath", "mediaBase"):
                if not str(source_meta.get(key) or "").strip() and ctx.get(key):
                    source_meta[key] = ctx[key]
        wrapped = {"blocks": blocks, "source": source_meta}
        try:
            return json.dumps(wrapped, ensure_ascii=False)
        except Exception:
            return payload or "[]"

    def set_block_clipboard(self, session: QuestSession, payload: str) -> None:
        """Share copied blocks across all open quest tabs/panes."""
        self._block_clipboard = self._normalize_clipboard_media(session, payload or "[]")
        for item in self.sessions.values():
            item.editor.apply_block_clipboard(self._block_clipboard)

    def get_block_clipboard(self) -> str:
        return self._block_clipboard or "[]"

    def set_game_project_root(self, root: str) -> None:
        for session in self.sessions.values():
            session.game_project_root = root or ""
            try:
                session.editor.set_game_project_root(root or "")
            except Exception:
                pass

    def any_dirty(self) -> bool:
        return any(s.dirty for s in self.sessions.values())

    def dirty_sessions(self) -> list[QuestSession]:
        return [s for s in self.sessions.values() if s.dirty]

    # --- internals ---

    def _restore_session(self, session: QuestSession, data: dict) -> None:
        session.restoring = True
        session.loading = True
        try:
            payload = dict(data or {})
            # Keep the current viewport when undoing content.
            payload["scroll_y"] = session.editor.scroll_y()
            session.editor.replace_document(payload)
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
        left = self.sessions.get(self._left_id) if self._left_id is not None else None
        right = self.sessions.get(self._right_id) if self._split and self._right_id is not None else None
        left_ed = left.editor if left else None
        right_ed = right.editor if right else None

        # Avoid reparenting every WebEngine view (very slow). Only clear a pane
        # when the editor must move between panes or leave the layout.
        if left_ed is not None and self.right_pane._editor is left_ed:
            self.right_pane.set_editor(None)
        if right_ed is not None and self.left_pane._editor is right_ed:
            self.left_pane.set_editor(None)

        self.left_pane.set_editor(left_ed)
        if self._split and right_ed is not None:
            self.right_pane.show()
            self.right_pane.set_editor(right_ed)
            total = max(self.pane_split.width(), 400)
            sizes = self.pane_split.sizes()
            if not sizes or sizes[1] == 0 or len(sizes) < 2:
                self.pane_split.setSizes([total // 2, total // 2])
        else:
            self.right_pane.set_editor(None)
            self.right_pane.hide()

        # Park editors that are no longer in a pane (keep WebEngine warm).
        shown = {id(left_ed), id(right_ed)}
        for session in self.sessions.values():
            ed = session.editor
            if id(ed) in shown:
                continue
            if ed.parent() is not self._holder:
                ed.setParent(self._holder)
                ed.hide()

        self.left_pane.setProperty("activePane", self._active_pane == 0)
        self.right_pane.setProperty("activePane", self._split and self._active_pane == 1)
        self.left_pane.style().unpolish(self.left_pane)
        self.left_pane.style().polish(self.left_pane)
        self.right_pane.style().unpolish(self.right_pane)
        self.right_pane.style().polish(self.right_pane)
        self._relayout_chrome()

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

    def _on_tab_reorder(self, frm: int, to: int) -> None:
        if frm == to or frm < 0 or to < 0:
            return
        self.tabs.blockSignals(True)
        self.tabs.moveTab(frm, to)
        self.tabs.blockSignals(False)
        order = []
        for i in range(self.tabs.count()):
            sid = self.tabs.tabData(i)
            if sid is not None:
                order.append(int(sid))
        self._order = order

    def _on_session_dropped(self, pane: int, sid: int, pos) -> None:
        if sid not in self.sessions:
            return
        target = int(pane)
        # Single canvas: drop on the right half opens / fills the second window.
        if not self._split and target == 0 and pos is not None:
            try:
                if pos.x() >= int(self.left_pane.width() * 0.55):
                    target = 1
            except Exception:
                pass
        if not self._split and target == 1:
            self._place_session_in_new_split(sid)
            return
        self.activate_session(sid, pane=target)

    def _place_session_in_new_split(self, sid: int) -> None:
        """Enable split and put the dragged quest into the right pane."""
        if sid not in self.sessions:
            return
        if self._left_id == sid:
            other = next((x for x in self._order if x != sid), None)
            if other is None:
                other = self.new_session(activate=False).sid
            self._left_id = other
        elif self._left_id is None:
            other = next((x for x in self._order if x != sid), None)
            self._left_id = other if other is not None else self.new_session(activate=False).sid
        self._right_id = sid
        self._split = True
        self.split_btn.setChecked(True)
        self.right_pane.show()
        self._active_pane = 1
        self._sync_tab_selection()
        self._relayout()
        self.active_changed.emit()
