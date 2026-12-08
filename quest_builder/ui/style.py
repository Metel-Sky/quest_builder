from __future__ import annotations

STYLESHEET = """
QMainWindow, QWidget#root { background: #1b1b1d; }
QWidget { color: #ececec; }
QWidget#appHeader,
QWidget#panelCard {
  background-color: #222328;
  border: 1px solid #45464f;
  border-radius: 8px;
}
QWidget#appHeader {
  min-height: 34px;
  max-height: 34px;
}
QToolButton#headerMenuBtn {
  background: transparent;
  color: #cccccc;
  border: 1px solid transparent;
  border-radius: 6px;
  padding: 0 10px;
  min-height: 22px;
  max-height: 22px;
  font-size: 13px;
}
QToolButton#headerMenuBtn:hover {
  background: #2a2b31;
  color: #ffffff;
  border: 1px solid #45464f;
}
QToolButton#headerMenuBtn::menu-indicator {
  image: none;
  width: 0px;
}
QToolButton#headerIconBtn {
  background: transparent;
  border: 1px solid transparent;
  border-radius: 6px;
  padding: 0;
  min-width: 22px;
  max-width: 22px;
  min-height: 22px;
  max-height: 22px;
}
QToolButton#headerIconBtn:hover {
  background: #2a2b31;
  border: 1px solid #45464f;
}
QWidget#page,
QWidget#rootCanvas,
QWidget#nestedCanvas {
  background-color: #222328;
  border: none;
}
QWidget#leftModeRow,
QWidget#leftColumn {
  background: transparent;
  border: none;
}
/* Same gray as panelCard — no nested darker wells. */
QStackedWidget#leftStack,
QWidget#leftStack,
QWidget#palette,
QWidget#projectTree {
  background-color: #222328;
  border: none;
}
QScrollArea#paletteScroll,
QWidget#paletteTools {
  background-color: #222328;
  border: none;
}
/* Middle column: tabs sit on root; canvas pane is its own card. */
QWidget#questWorkspace {
  background: transparent;
  border: none;
}
QFrame#questPane {
  /* Root-dark: rounded canvas fill lives in the web page (#canvas-plate). */
  background-color: #1b1b1d;
  border: none;
  border-top-left-radius: 0px;
  border-top-right-radius: 8px;
  border-bottom-left-radius: 8px;
  border-bottom-right-radius: 8px;
}
QWidget#questPaneBody {
  background-color: #1b1b1d;
  border: none;
}
QWidget#questTabRow,
QSplitter#questPaneSplit {
  background: transparent;
  border: none;
}
QPushButton#leftModeBtn {
  background: #2a2b30;
  color: #b8b8c0;
  border: 1px solid #3a3a42;
  border-radius: 6px;
  padding: 6px 8px;
  font-size: 12px;
  font-weight: 600;
}
QPushButton#leftModeBtn:hover {
  background: #34353c;
  color: #ececec;
}
QPushButton#leftModeBtn:checked {
  background: #3a3b42;
  color: #ffffff;
  border-color: #45464f;
}
QLabel#projectTreeTitle { font-weight: 650; color: #ececec; }
QLabel#projectTreeHint { color: #8d8d96; font-size: 12px; }
QWidget#projectTreeFolderRow {
  background: transparent;
  border: none;
}
QLabel#projectTreeFolderName {
  background: transparent;
  color: #ececec;
  border: none;
  padding: 0;
}
QToolButton#treeCreateQuestBtn {
  background: #45464f;
  color: #ffffff;
  border: none;
  border-radius: 5px;
  padding: 2px 8px;
  font-size: 11px;
  font-weight: 600;
  min-height: 18px;
}
QToolButton#treeCreateQuestBtn:hover {
  background: #565762;
}
QToolButton#treeCreateQuestBtn:pressed {
  background: #3a3b42;
}
QTreeWidget#projectTreeView {
  background-color: #222328;
  border: none;
  padding: 4px;
  outline: none;
  show-decoration-selected: 0;
}
/* Hover/selection fill is painted by _TreeRowDelegate (no branch square). */
QTreeWidget#projectTreeView::item {
  padding: 3px 4px;
  border: none;
  outline: none;
  background: transparent;
}
QTreeWidget#projectTreeView::item:selected,
QTreeWidget#projectTreeView::item:selected:active,
QTreeWidget#projectTreeView::item:selected:!active,
QTreeWidget#projectTreeView::item:hover,
QTreeWidget#projectTreeView::item:focus {
  background: transparent;
  border: none;
  outline: none;
}
QTreeWidget#projectTreeView::item:selected {
  color: #fff;
}
QTreeWidget#projectTreeView::branch,
QTreeWidget#projectTreeView::branch:hover,
QTreeWidget#projectTreeView::branch:selected,
QTreeWidget#projectTreeView::branch:selected:active,
QTreeWidget#projectTreeView::branch:selected:!active {
  background: transparent;
  border: none;
  border-image: none;
}
QWidget#palette[dropDelete="true"] {
  background: #3a1212;
  border: none;
}
QLabel#deleteHint {
  color: #ff6b6b;
  background: transparent;
  border: none;
  border-radius: 6px;
  padding: 8px;
  font-weight: 650;
}
QWidget#paletteMenuRow {
  background: transparent;
}
QToolButton#menuWordBtn {
  background: transparent;
  color: #cccccc;
  border: none;
  border-radius: 0px;
  padding: 4px 8px;
  font-size: 13px;
}
QToolButton#menuWordBtn:hover {
  background: transparent;
  color: #ffffff;
}
QToolButton#menuWordBtn:pressed {
  background: transparent;
  color: #ffffff;
}
QToolButton#menuWordBtn::menu-indicator {
  image: none;
  width: 0px;
}
QLabel#brand {
  color: #f2f2f2;
  font-size: 15px;
  font-weight: 700;
  padding: 6px 2px 8px;
}
QLabel#section, QPushButton#sectionToggle {
  color: #9a9aa2;
  font-size: 11px;
  font-weight: 700;
  padding: 10px 2px 4px;
  text-align: left;
  background: transparent;
  border: none;
}
QLabel#hint, QLabel#folderMeta { color: #8e8e96; }
QLabel#folderTitle { font-size: 14px; font-weight: 650; color: #f3f3f3; }
QLabel#marker { color: #d4d4d8; padding-top: 4px; }
QLabel#mediaPath {
  color: #b7d7a8;
  font-family: Menlo, "Cascadia Mono", monospace;
  font-size: 11px;
}
QLabel#hint[drop="true"] {
  border: 2px solid #d4b24a;
  border-radius: 8px;
  color: #f0e2b0;
}
QPushButton#tool {
  text-align: left;
  padding: 8px 10px;
  background: transparent;
  border: none;
  border-radius: 6px;
  color: #ececec;
}
QPushButton#tool:hover { background: #2c2c31; }
QPushButton#tool:pressed { background: #3a3424; }
QPushButton#presetTool {
  text-align: left;
  padding: 8px 10px;
  background: transparent;
  border: none;
  border-radius: 6px;
  color: #ececec;
}
QPushButton#presetTool:hover { background: #2c2c31; }
QPushButton#presetTool:pressed { background: #3a3424; }
QPushButton#quiet, QToolButton#quiet {
  background: #2a2b30;
  color: #ececec;
  border: 1px solid #3a3a42;
  border-radius: 6px;
  padding: 5px 8px;
}
QPushButton#quiet:hover, QToolButton#quiet:hover { background: #34353c; }
QToolButton#tabBarBtn,
QToolButton#tabBarBtnPlus {
  background: #2a2b30;
  color: #ececec;
  border: 1px solid #3a3a42;
  border-radius: 6px;
  padding: 0 8px;
  min-height: 22px;
  max-height: 22px;
  font-size: 13px;
  text-align: center;
}
QToolButton#tabBarBtnPlus {
  font-size: 17px;
  padding-bottom: 1px;
}
QToolButton#tabBarBtn:hover,
QToolButton#tabBarBtnPlus:hover,
QToolButton#tabBarBtn:checked {
  background: #34353c;
}
QPushButton#assemble {
  background: #d4b24a;
  color: #1b1b1d;
  font-weight: 700;
  font-size: 14px;
  border: none;
  border-radius: 8px;
  padding: 12px 10px;
}
QPushButton#assemble:hover { background: #e2c56a; }
QPushButton#assemble:disabled { background: #5c5130; color: #c8c2b0; }
QToolButton#iconBtn, QToolButton#mini {
  background: transparent;
  border: none;
  color: #bdbdc6;
  padding: 0 4px;
  min-width: 18px;
}
QToolButton#iconBtn:hover, QToolButton#mini:hover {
  color: white;
  background: #3a3a42;
  border-radius: 4px;
}
QLineEdit#titleEdit {
  background: transparent;
  border: none;
  color: #ffffff;
  font-size: 28px;
  font-weight: 700;
  padding: 0 4px 8px;
}
QLineEdit#headingEdit, QLineEdit#dropTitle, QLineEdit#captionEdit,
QTextEdit#headingEdit, QTextEdit#dropTitle,
QTextEdit#bodyEdit, QTextEdit#itemEdit, QPlainTextEdit#itemEdit, QPlainTextEdit#codeEdit {
  background: transparent;
  border: none;
  color: #f3f3f3;
  selection-background-color: #d4b24a;
  selection-color: #1b1b1d;
}
QLineEdit#pathEdit {
  background: #121316;
  border: 1px solid #3a3a42;
  border-radius: 6px;
  padding: 0 8px;
  min-height: 26px;
  max-height: 26px;
  color: #e8e8e8;
  selection-background-color: #d4b24a;
  selection-color: #1b1b1d;
}
QToolButton#browserNav {
  background: #2a2b30;
  color: #ececec;
  border: 1px solid #3a3a42;
  border-radius: 6px;
  padding: 0 8px;
  min-height: 26px;
  max-height: 26px;
}
QToolButton#browserNav:hover { background: #34353c; }
QToolButton#browserNav:disabled { color: #7a7a82; }
QToolButton#browserNavIcon {
  background: #2a2b30;
  border: 1px solid #3a3a42;
  border-radius: 6px;
  padding: 0;
  min-width: 26px;
  max-width: 26px;
  min-height: 26px;
  max-height: 26px;
}
QToolButton#browserNavIcon:hover { background: #34353c; }
QToolButton#browserNavIcon:disabled { background: #24252a; border-color: #2e2f36; }
QComboBox {
  background: #2a2b30;
  border: 1px solid #3f3f46;
  border-radius: 4px;
  padding: 3px 8px;
  min-height: 22px;
}
QComboBox QAbstractItemView {
  background: #2a2b30;
  color: #f3f3f3;
  selection-background-color: #3a3424;
}
QFrame#block { background: transparent; border: 1px solid transparent; border-radius: 6px; }
QFrame#block[hot="true"] { background: #2a2b31; }
QFrame#block[grouped="true"] { border: 1px solid #6e6e78; }
QFrame#selectionBar {
  background: #25262b;
  border: 1px solid #3f3f46;
  border-radius: 10px;
}
QFrame#divider { color: #3a3a42; background: #3a3a42; max-height: 1px; }
QFrame#colorPopup { background: #25262b; border: 1px solid #3f3f46; border-radius: 8px; }
QSlider::groove:horizontal { height: 4px; background: #3a3a42; border-radius: 2px; }
QSlider::handle:horizontal { width: 14px; margin: -6px 0; background: #d4b24a; border-radius: 7px; }
QListWidget#files {
  background-color: #222328;
  border: none;
  color: #dedee4;
  outline: none;
}
QListWidget#files::item { padding: 2px; border-radius: 6px; }
QListWidget#files::item:selected { background: #3a3424; }
/* Handles act as the 5px gutters between rounded panel cards. */
QSplitter#mainSplit::handle,
QSplitter#rightSplit::handle,
QSplitter#questPaneSplit::handle,
QSplitter::handle {
  background: #1b1b1d;
}
QSplitter::handle:hover { background: #2a2b31; }
QTabBar#questTabs {
  background: transparent;
  border: none;
  qproperty-drawBase: false;
}
/* Tab chrome is painted by QuestTabBar (10px bottom plaque under canvas). */
QTabBar#questTabs::tab {
  background: transparent;
  border: none;
  margin-right: 2px;
  min-width: 80px;
  padding: 6px 12px;
}
QFrame#questPane[activePane="true"],
QFrame#questPane[activePane="false"] {
  border: none;
}
QScrollBar:vertical {
  background: transparent;
  width: 10px;
  margin: 0;
}
QScrollBar:horizontal {
  background: transparent;
  height: 10px;
  margin: 0;
}
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {
  background: #3a3a42;
  border-radius: 4px;
  min-height: 24px;
  min-width: 24px;
}
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QStatusBar { background: #141416; color: #bdbdc6; }
"""
