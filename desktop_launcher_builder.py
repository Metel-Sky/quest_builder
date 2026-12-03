"""Tiny desktop launcher for Quest Builder (pin this .exe, not the .bat)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def _candidates() -> list[tuple[Path, Path]]:
    desktop = Path.home() / "Desktop"
    roots = [
        desktop / "quest_builder" / "dist" / "portable" / "QuestBuilder",
        desktop / "quest_builder" / "build" / "windows" / "QuestBuilder",
        Path(r"C:\Users\djkif\Desktop\quest_builder\dist\portable\QuestBuilder"),
        Path(r"C:\Users\djkif\Desktop\quest_builder\build\windows\QuestBuilder"),
    ]
    out: list[tuple[Path, Path]] = []
    for root in roots:
        pyw = root / "runtime" / "pythonw.exe"
        # Prefer module launch like QuestBuilder.bat
        if pyw.is_file():
            out.append((pyw, root))
    return out


def main() -> int:
    pairs = _candidates()
    if not pairs:
        import ctypes

        ctypes.windll.user32.MessageBoxW(
            0,
            "Не знайдено Quest Builder portable/runtime.",
            "Quest Builder",
            0x10,
        )
        return 1
    pyw, root = pairs[0]
    subprocess.Popen(
        [str(pyw), "-m", "quest_builder"],
        cwd=str(root),
        close_fds=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
