from __future__ import annotations

from pathlib import Path
import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap, QPalette
from PySide6.QtWidgets import QApplication

from quest_builder import __version__
from quest_builder.ui.main_window import MainWindow
from quest_builder.ui.style import STYLESHEET


def _startup_quest(argv: list[str]) -> str | None:
    """First positional arg: quest.json path, or a folder that contains it."""
    for arg in argv[1:]:
        if not arg or arg.startswith("-"):
            continue
        path = Path(arg)
        if path.is_dir():
            for name in ("quest.json", f"{path.name}.quest.json"):
                candidate = path / name
                if candidate.is_file():
                    return str(candidate.resolve())
            continue
        if path.is_file():
            return str(path.resolve())
    return None


def _dark_palette() -> QPalette:
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#1e1e1e"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#ececec"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#252526"))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#2a2b30"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#ececec"))
    palette.setColor(QPalette.ColorRole.Button, QColor("#2d2d30"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor("#ececec"))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#d4b24a"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#1b1b1d"))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor("#8d8d96"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#2a2b30"))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#ececec"))
    return palette


def _assets_dir() -> Path:
    """Dev tree or portable QuestBuilder/assets next to runtime/."""
    here = Path(__file__).resolve()
    candidates = [
        here.parents[1] / "assets",  # repo: quest_builder/assets
        here.parents[4] / "assets" if len(here.parents) > 4 else None,  # portable root
        Path(sys.executable).resolve().parent.parent / "assets",
    ]
    for path in candidates:
        if path is None:
            continue
        if (path / "quest_builder_icon_256.png").is_file() or (path / "quest_builder_icon.ico").is_file():
            return path
    return here.parents[1] / "assets"


def _app_icon() -> QIcon:
    icon = QIcon()
    assets = _assets_dir()
    loaded = 0
    for size in (16, 24, 32, 48, 64, 128, 256):
        path = assets / f"quest_builder_icon_{size}.png"
        if not path.is_file():
            continue
        pix = QPixmap(str(path))
        if pix.isNull():
            continue
        icon.addPixmap(pix)
        loaded += 1
    ico = assets / "quest_builder_icon.ico"
    if ico.is_file():
        icon.addFile(str(ico))
        loaded += 1
    if loaded:
        return icon
    for size in (16, 24, 32, 48, 64, 128, 256):
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#d4b24a"))
        margin = max(1, size // 16)
        radius = max(3, size * 12 // 64)
        painter.drawRoundedRect(
            margin, margin, size - 2 * margin, size - 2 * margin, radius, radius
        )
        painter.setPen(QColor("#1b1b1d"))
        font = QFont("Segoe UI")
        font.setBold(True)
        font.setPixelSize(max(9, int(size * 0.42)))
        painter.setFont(font)
        painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "QB")
        painter.end()
        icon.addPixmap(pixmap)
    return icon


def _set_windows_app_id(app_id: str) -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except Exception:
        pass


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    _set_windows_app_id("QuestBuilder.App.QB.v2")
    # QtWebEngine must see these before QApplication exists.
    from quest_builder.ui.media_scheme import register_scheme

    register_scheme()
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName("QuestBuilder")
    app.setOrganizationName("QuestBuilder")
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")
    font = QFont()
    font.setFamilies(["Segoe UI", "Helvetica Neue", "Arial"])
    font.setPointSize(11)
    app.setFont(font)
    app.setPalette(_dark_palette())
    app.setStyleSheet(STYLESHEET)
    icon = _app_icon()
    app.setWindowIcon(icon)
    window = MainWindow()
    window.setWindowIcon(icon)
    window.show()
    quest = _startup_quest(sys.argv)
    if quest:
        QTimer.singleShot(0, lambda: window.open_path(quest))
    else:
        QTimer.singleShot(0, window.restore_last_project)
    code = app.exec()
    # Qt on macOS crashes if these wrappers are left for interpreter shutdown.
    window.deleteLater()
    app.processEvents()
    del window
    del app
    sys.exit(code)
