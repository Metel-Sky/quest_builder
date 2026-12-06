"""Thin top bar: File / Info menus."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QHBoxLayout,
    QMenu,
    QMessageBox,
    QSizePolicy,
    QToolButton,
    QWidget,
)

from quest_builder.ui.win_icons import refresh_icon


class AppHeader(QWidget):
    new_requested = Signal()
    open_requested = Signal()
    open_folder_requested = Signal()
    save_requested = Signal()
    assemble_requested = Signal()
    reload_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("appHeader")
        # Without this, Qt ignores stylesheet background / border-radius on QWidget.
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(34)

        self._file_menu = QMenu(self)
        act_new = QAction("Новий", self)
        act_new.setShortcut(QKeySequence.StandardKey.New)
        act_new.triggered.connect(self.new_requested.emit)
        act_open = QAction("Відкрити квест…", self)
        act_open.setShortcut(QKeySequence.StandardKey.Open)
        act_open.triggered.connect(self.open_requested.emit)
        act_save = QAction("Зберегти", self)
        act_save.setShortcut(QKeySequence.StandardKey.Save)
        act_save.triggered.connect(self.save_requested.emit)
        act_assemble = QAction("Зібрати квест", self)
        act_assemble.setShortcut(QKeySequence("Ctrl+Shift+S"))
        act_assemble.triggered.connect(self.assemble_requested.emit)
        self._file_menu.addAction(act_new)
        self._file_menu.addAction(act_open)
        self._file_menu.addSeparator()
        self._file_menu.addAction(act_save)
        self._file_menu.addAction(act_assemble)

        self._info_menu = QMenu(self)
        act_about = QAction("Про програму / About…", self)
        act_about.triggered.connect(self._show_about)
        self._info_menu.addAction(act_about)

        reload_btn = QToolButton()
        reload_btn.setObjectName("headerIconBtn")
        reload_btn.setIcon(refresh_icon(16))
        reload_btn.setIconSize(QSize(16, 16))
        reload_btn.setToolTip("Перезавантажити додаток")
        reload_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        reload_btn.setAutoRaise(True)
        reload_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        reload_btn.clicked.connect(self.reload_requested.emit)

        open_project_btn = self._action_btn("Open Project")
        open_project_btn.clicked.connect(self.open_folder_requested.emit)

        row = QHBoxLayout(self)
        row.setContentsMargins(8, 0, 8, 0)
        row.setSpacing(2)
        row.addWidget(self._menu_btn("File", self._file_menu))
        row.addWidget(open_project_btn)
        row.addStretch(1)
        row.addWidget(reload_btn)
        row.addWidget(self._menu_btn("Info", self._info_menu))

    def _menu_btn(self, text: str, menu: QMenu) -> QToolButton:
        btn = self._action_btn(text)
        btn.setMenu(menu)
        btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        return btn

    def _action_btn(self, text: str) -> QToolButton:
        btn = QToolButton()
        btn.setObjectName("headerMenuBtn")
        btn.setText(text)
        btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        btn.setAutoRaise(True)
        btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        return btn

    def _show_about(self) -> None:
        text = (
            "<b>Quest Builder</b><br><br>"
            "<b>Українською</b><br>"
            "Редактор квестів: блоки, медіа, умови, змінні, стати та збірка "
            "готової папки (HTML / MD / JSON / game.json).<br><br>"
            "Автор: Олександр<br>"
            "Email: <a href=\"mailto:metel.sky12@gmail.com\">metel.sky12@gmail.com</a>"
            " · <a href=\"mailto:djkif1212@gmail.com\">djkif1212@gmail.com</a>"
            "<br><br>"
            "<b>English</b><br>"
            "A quest editor: blocks, media, conditions, variables, stats, "
            "and a packaged export folder.<br><br>"
            "Created by: Oleksandr<br>"
            "Email: <a href=\"mailto:metel.sky12@gmail.com\">metel.sky12@gmail.com</a>"
            " · <a href=\"mailto:djkif1212@gmail.com\">djkif1212@gmail.com</a>"
        )
        box = QMessageBox(self)
        box.setWindowTitle("Про програму / About")
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText(text)
        box.setIcon(QMessageBox.Icon.Information)
        box.setStandardButtons(QMessageBox.StandardButton.Ok)
        box.exec()
