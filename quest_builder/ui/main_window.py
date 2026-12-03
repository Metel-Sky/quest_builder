from __future__ import annotations

import json
from pathlib import Path
import shutil
import string

from PySide6.QtCore import QEventLoop, QSettings, QThread, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QCloseEvent, QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from quest_builder.export_quest import (
    assemble,
    bundle_project_media,
    merge_tree,
    safe_folder_name,
)
from quest_builder.models import Document, make_block
from quest_builder.thumbs import resolve_media_path
from quest_builder.ui.file_browser import FileBrowser
from quest_builder.ui.palette import Palette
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


def _copy_quest_folder(source: Path, destination: Path, progress=None) -> Path:
    """Mirror an already-assembled quest folder into another parent location."""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if progress is not None:
        progress(f"Копіюю в {destination.parent.name}…")
    if destination.exists():
        for name in ("quest.md", "quest.html", "quest.json", "quest.game.json"):
            target = destination / name
            if target.exists():
                try:
                    target.unlink()
                except OSError:
                    pass
    else:
        destination.mkdir(parents=True, exist_ok=True)
    for name in ("quest.md", "quest.html", "quest.json", "quest.game.json"):
        src = source / name
        if src.is_file():
            try:
                shutil.copy2(src, destination / name)
            except OSError:
                pass
    # Never wipe destination media — only add/update files from this assemble.
    src_media = source / "media"
    if src_media.is_dir():
        merge_tree(src_media, destination / "media")
    return destination


class _ExportThread(QThread):
    progress = Signal(str)
    succeeded = Signal(object)  # list[str] of assembled folder paths
    failed = Signal(str)

    def __init__(
        self,
        document: Document,
        parent_dirs: list[str],
        media_base: str = "",
    ) -> None:
        super().__init__()
        self.document = document
        self.parent_dirs = [str(p).strip() for p in parent_dirs if str(p).strip()]
        self.media_base = media_base

    def run(self) -> None:
        try:
            if not self.parent_dirs:
                raise OSError("Не вказано папки для збірки.")
            # Deduplicate while keeping order. Caller puts the local (non-Drive)
            # folder first so the heavy write avoids Google Drive file locks.
            unique: list[str] = []
            seen: set[str] = set()
            for raw in self.parent_dirs:
                key = str(Path(raw).resolve()).casefold()
                if key in seen:
                    continue
                seen.add(key)
                unique.append(str(Path(raw)))
            primary = assemble(
                self.document,
                Path(unique[0]),
                self.progress.emit,
                self.media_base,
            )
            paths = [str(primary)]
            warnings: list[str] = []
            for parent in unique[1:]:
                dest = Path(parent) / primary.name
                try:
                    copied = _copy_quest_folder(primary, dest, self.progress.emit)
                    paths.append(str(copied))
                except OSError as exc:
                    # Drive sync often locks media/previews — local copy already OK.
                    warnings.append(str(exc))
                    if self.progress is not None:
                        self.progress.emit("Локально готово; Google Диск ще зайнятий синком…")
            self.succeeded.emit({"paths": paths, "warnings": warnings})
        except Exception as exc:
            self.failed.emit(str(exc))


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self._export_dir = ""
        self._export_drive_dir = ""
        self._last_project_path = ""
        self._export: _ExportThread | None = None
        self._progress: QProgressDialog | None = None
        self._split_ready = False
        self._did_split = False
        self._title_focused = False

        self.thumbs = ThumbHub()
        self.palette = Palette()
        self.workspace = QuestWorkspace(self)
        self.browser1 = FileBrowser("Каталог 1", self.thumbs)
        self.browser2 = FileBrowser("Каталог 2", self.thumbs)

        self.right_split = QSplitter(Qt.Orientation.Vertical)
        self.right_split.setChildrenCollapsible(False)
        self.right_split.setHandleWidth(6)
        self.right_split.addWidget(self.browser1)
        self.right_split.addWidget(self.browser2)

        self.split = QSplitter(Qt.Orientation.Horizontal)
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(6)
        self.split.addWidget(self.palette)
        self.split.addWidget(self.workspace)
        self.split.addWidget(self.right_split)
        self.split.setStretchFactor(0, 0)
        self.split.setStretchFactor(1, 1)
        self.split.setStretchFactor(2, 0)

        root = QWidget()
        root.setObjectName("root")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.split)
        self.setCentralWidget(root)

        self.palette.insert_requested.connect(self.add_block)
        self.palette.new_requested.connect(self.new_document)
        self.palette.open_requested.connect(self.open_project)
        self.palette.assemble_requested.connect(self.assemble_quest)
        self.palette.delete_drop_requested.connect(self._delete_dropped_blocks)
        self.browser1.message.connect(self.status)
        self.browser2.message.connect(self.status)
        self.workspace.active_changed.connect(self._refresh_chrome)

        QShortcut(QKeySequence.StandardKey.Save, self, self.save_project)
        QShortcut(QKeySequence.StandardKey.Open, self, self.open_project)
        QShortcut(QKeySequence.StandardKey.New, self, self.new_document)
        QShortcut(QKeySequence.StandardKey.Undo, self, self.undo)
        QShortcut(QKeySequence.StandardKey.Redo, self, self.redo)
        QShortcut(QKeySequence("Ctrl+T"), self, self.new_document)
        QShortcut(QKeySequence("Ctrl+W"), self, self.close_active_tab)
        QShortcut(QKeySequence("Ctrl+\\"), self, self.workspace._toggle_split)

        self.setMinimumSize(1100, 680)
        self.resize(1440, 900)
        self._restore()
        self.workspace.new_session(activate=True)
        self._refresh_chrome()

    @property
    def editor(self):
        """Active pane editor — kept for any leftover callers."""
        return self.workspace.active_editor()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        QTimer.singleShot(0, self._after_show)

    def _after_show(self) -> None:
        if not self._did_split and not self._split_ready:
            self._did_split = True
            width = max(self.split.width(), 1200)
            right = max(360, int(width * 0.34))
            left = 230
            self.split.setSizes([left, max(320, width - left - right), right])
            height = max(self.right_split.height(), 500)
            self.right_split.setSizes([height // 2, height // 2])
        if not self._title_focused:
            self._title_focused = True
            editor = self.workspace.active_editor()
            if editor:
                editor.focus_title()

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
        """Open a quest.json (or folder containing it) without a file dialog."""
        target = Path(path)
        if target.is_dir():
            for name in ("quest.json", f"{target.name}.quest.json"):
                candidate = target / name
                if candidate.is_file():
                    target = candidate
                    break
        if target.is_file():
            self._load_path(str(target.resolve()), new_tab=True)

    def _load_path(self, path: str, *, new_tab: bool = True) -> None:
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            document = Document.from_dict(data)
        except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
            QMessageBox.critical(self, "Не відкрилося", str(exc))
            return
        media_base = str(Path(path).resolve().parent)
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
        QTimer.singleShot(0, lambda: self._mark_clean(session))

    def _mark_clean(self, session: QuestSession) -> None:
        self.workspace.mark_clean(session)
        session.editor.refresh_media()

    def save_project(self) -> bool:
        session = self.workspace.active_session()
        if not session:
            return False
        if not session.project_path:
            return self.save_project_as()
        return self._write_project(session, session.project_path)

    def save_project_as(self) -> bool:
        session = self.workspace.active_session()
        if not session:
            return False
        title = (session.editor.document().title or "").strip() or "квест"
        start = str(Path(self._export_dir or default_dir()) / f"{safe_folder_name(title)}.quest.json")
        chosen, _selected = QFileDialog.getSaveFileName(
            self,
            "Зберегти квест",
            start,
            "Квест (*.quest.json)",
        )
        if not chosen:
            return False
        if not chosen.endswith(".quest.json"):
            chosen += ".quest.json"
        return self._write_project(session, chosen)

    def _write_project(self, session: QuestSession, path: str) -> bool:
        loop = QEventLoop(self)
        result = {"ok": False}

        def _finish(document: Document) -> None:
            project_dir = Path(path).resolve().parent
            try:
                bundled = bundle_project_media(document, project_dir, session.media_base)
                text = json.dumps(document.to_dict(), ensure_ascii=False, indent=2) + "\n"
                Path(path).write_text(text, encoding="utf-8")
            except OSError as exc:
                QMessageBox.critical(self, "Не збережено", str(exc))
                loop.quit()
                return
            session.project_path = path
            session.media_base = str(project_dir)
            session.loading = True
            try:
                session.editor.load_document(document, session.media_base)
            finally:
                session.loading = False
            self.workspace.mark_clean(session)
            note = f" · медіа: {bundled}" if bundled else ""
            self._remember_project(path)
            self.status(f"Збережено: {path}{note}")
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
        title, drive_dir, local_dir = asked
        self._export_drive_dir = drive_dir
        self._export_dir = local_dir
        folder_name = safe_folder_name(title)
        # Local first (stable write), Google Drive second (may be locked by sync).
        parents = [local_dir, drive_dir]
        existing = [
            Path(parent) / folder_name
            for parent in parents
            if (Path(parent) / folder_name).exists()
            and any((Path(parent) / folder_name).iterdir())
        ]
        # Unique by resolved path so the same folder isn't listed twice.
        seen_dest: set[str] = set()
        unique_existing: list[Path] = []
        for dest in existing:
            key = str(dest.resolve()).casefold()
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
                "Замінити quest.html, quest.md, quest.json і quest.game.json?\n"
                "Файли в media/ не видаляються — лише додаються нові з квесту."
            )
            box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            box.button(QMessageBox.StandardButton.Yes).setText("Замінити")
            box.button(QMessageBox.StandardButton.No).setText("Скасувати")
            if box.exec() != QMessageBox.StandardButton.Yes:
                return

        media_base = session.media_base
        project_parent = str(Path(session.project_path).resolve().parent) if session.project_path else ""
        if not media_base and project_parent:
            media_base = project_parent

        def _start(document: Document) -> None:
            if (document.title or "").strip() != title:
                document.title = title
                session.editor.load_document(document, media_base or session.media_base)
            self.palette.assemble_btn.setEnabled(False)
            dialog = QProgressDialog("Збираю квест…", "", 0, 0, self)
            dialog.setWindowTitle("Зібрати квест")
            dialog.setCancelButton(None)
            dialog.setWindowModality(Qt.WindowModality.WindowModal)
            dialog.setMinimumDuration(0)
            dialog.show()
            self._progress = dialog
            self._export = _ExportThread(document, parents, media_base)
            self._export.progress.connect(dialog.setLabelText)
            self._export.succeeded.connect(self._export_ok)
            self._export.failed.connect(self._export_fail)
            self._export.start()

        session.editor.fetch_document(_start)

    def _ask_assemble_target(self, current_title: str = "") -> tuple[str, str, str] | None:
        session = self.workspace.active_session()
        fallback = session.editor.document().title if session else ""
        dialog = QDialog(self)
        dialog.setWindowTitle("Зібрати квест")
        dialog.setMinimumWidth(520)
        name = QLineEdit((current_title or fallback or "").strip())
        name.setPlaceholderText("Назва квесту")
        drive = QLineEdit(self._export_drive_dir or default_google_drive_dir())
        drive.setPlaceholderText("Папка Google Диск (локальна синхронізація)")
        local = QLineEdit(self._export_dir or default_dir())
        local.setPlaceholderText("Твоя друга папка")

        def pick_into(target: QLineEdit, title: str) -> None:
            start = target.text().strip() or default_dir()
            chosen = QFileDialog.getExistingDirectory(dialog, title, start)
            if chosen:
                target.setText(chosen)

        drive_browse = QPushButton("Обрати…")
        drive_browse.clicked.connect(
            lambda: pick_into(drive, "Папка Google Диск")
        )
        local_browse = QPushButton("Обрати…")
        local_browse.clicked.connect(
            lambda: pick_into(local, "Друга папка для квесту")
        )
        drive_row = QHBoxLayout()
        drive_row.addWidget(drive, 1)
        drive_row.addWidget(drive_browse)
        local_row = QHBoxLayout()
        local_row.addWidget(local, 1)
        local_row.addWidget(local_browse)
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
            drive_dir = drive.text().strip()
            local_dir = local.text().strip()
            if not drive_dir or not Path(drive_dir).is_dir():
                QMessageBox.warning(
                    dialog,
                    "Google Диск",
                    "Оберіть існуючу папку Google Диск (локальний Drive for desktop).",
                )
                drive.setFocus()
                return
            if not local_dir or not Path(local_dir).is_dir():
                QMessageBox.warning(dialog, "Папка", "Оберіть другу папку, куди зберегти квест.")
                local.setFocus()
                return
            dialog.accept()

        buttons.accepted.connect(accept)
        buttons.rejected.connect(dialog.reject)
        form = QVBoxLayout(dialog)
        form.setContentsMargins(16, 16, 16, 16)
        form.setSpacing(8)
        form.addWidget(QLabel("Назва квесту"))
        form.addWidget(name)
        form.addWidget(QLabel("Google Диск"))
        form.addLayout(drive_row)
        form.addWidget(QLabel("Твоя папка"))
        form.addLayout(local_row)
        hint = QLabel(
            "Спочатку збираю в твою папку, потім копіюю на Google Диск. "
            "Якщо Drive якраз синкає файли — локальна збірка все одно збережеться; "
            "копію на Диск можна повторити пізніше."
        )
        hint.setWordWrap(True)
        hint.setObjectName("hintLabel")
        form.addWidget(hint)
        form.addWidget(buttons)
        name.setFocus()
        name.selectAll()
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        return name.text().strip(), drive.text().strip(), local.text().strip()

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
            "quest.html — сторінка, як у редакторі. Відео там не програється: кадр і посилання.\n"
            "quest.md — текст для подальшої роботи.\n"
            "quest.game.json — плоский експорт для гри (кроки, діалог, кнопки).\n"
            "media — копії відео та зображень (існуючі файли не видаляються).\n"
            "media/previews — перші кадри відео."
        )
        page_btn = box.addButton("Відкрити сторінку", QMessageBox.ButtonRole.AcceptRole)
        folder_btn = box.addButton("Показати папку", QMessageBox.ButtonRole.ActionRole)
        box.addButton("Закрити", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is page_btn:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(primary) / "quest.html")))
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

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        if self._export is not None and self._export.isRunning():
            QMessageBox.information(self, "Збірка ще йде", "Дочекайтеся, поки квест збереться в папку.")
            event.ignore()
            return
        if not self._confirm_discard_all():
            event.ignore()
            return
        self.thumbs.shutdown()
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
        self.browser1.set_directory(str(settings.value("dir1") or default_dir()), remember=False)
        self._last_project_path = str(settings.value("lastProject") or "")
        self.browser1.set_directory(str(settings.value("dir1") or default_dir()), remember=False)
        self.browser2.set_directory(str(settings.value("dir2") or default_dir()), remember=False)

    def _remember_project(self, path: str) -> None:
        resolved = str(Path(path).resolve()) if path else ""
        self._last_project_path = resolved
        settings = self._settings()
        settings.setValue("lastProject", resolved)
        settings.sync()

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
        settings.setValue("lastProject", self._last_project_path or "")
        settings.setValue("dir1", str(self.browser1.current))
        settings.setValue("dir2", str(self.browser2.current))
        settings.sync()
