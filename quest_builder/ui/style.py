from __future__ import annotations

STYLESHEET = """
QMainWindow, QWidget#root { background: #1b1b1d; }
QWidget { color: #ececec; }
QWidget#palette { background: #161618; }
QWidget#palette[dropDelete="true"] {
  background: #2a1515;
  border: 2px solid #c45a5a;
}
QLabel#deleteHint {
  color: #ffd0d0;
  background: #5a2020;
  border-radius: 6px;
  padding: 8px;
  font-weight: 650;
}
QWidget#page, QWidget#rootCanvas, QWidget#nestedCanvas { background: #232428; }
QWidget#browser { background: #1a1b1e; }
QLabel#brand {
  color: #f2f2f2;
  font-size: 15px;
  font-weight: 700;
  padding: 2px 2px 8px;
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
  padding: 4px 8px;
  color: #e8e8e8;
  selection-background-color: #d4b24a;
  selection-color: #1b1b1d;
}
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
  background: #1a1b1e;
  border: none;
  color: #dedee4;
  outline: none;
}
QListWidget#files::item { padding: 2px; border-radius: 6px; }
QListWidget#files::item:selected { background: #3a3424; }
QSplitter::handle { background: #101113; }
QSplitter::handle:hover { background: #d4b24a; }
QTabBar#questTabs {
  background: #161618;
  qproperty-drawBase: false;
}
QTabBar#questTabs::tab {
  background: #1e1f23;
  color: #bdbdc6;
  border: 1px solid #2c2d33;
  border-bottom: none;
  border-top-left-radius: 6px;
  border-top-right-radius: 6px;
  padding: 6px 12px;
  margin-right: 2px;
  min-width: 80px;
}
QTabBar#questTabs::tab:selected {
  background: #232428;
  color: #f3f3f3;
  border-color: #3a3a42;
}
QTabBar#questTabs::tab:hover:!selected { background: #2a2b31; }
QFrame#questPane[activePane="true"] {
  border: 1px solid #3a3424;
}
QFrame#questPane[activePane="false"] {
  border: 1px solid transparent;
}
QScrollBar:vertical { background: transparent; width: 10px; margin: 0; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 0; }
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
