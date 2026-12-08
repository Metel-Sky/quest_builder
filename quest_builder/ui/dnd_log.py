"""Tiny file log for palette→canvas DnD diagnosis."""

from __future__ import annotations

import time
from pathlib import Path

LOG_PATH = Path.home() / "AppData" / "Local" / "Temp" / "qb_dnd.log"


def dnd_log(msg: str) -> None:
    try:
        line = f"{time.strftime('%H:%M:%S')} {msg}\n"
        with LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(line)
    except Exception:
        pass
