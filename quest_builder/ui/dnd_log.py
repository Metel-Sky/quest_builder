"""Tiny file log for palette→canvas DnD diagnosis (size-capped)."""

from __future__ import annotations

import time
from pathlib import Path

LOG_PATH = Path.home() / "AppData" / "Local" / "Temp" / "qb_dnd.log"

# Soft cap: rotate when larger. Keep a short tail so recent drops stay visible.
MAX_LOG_BYTES = 256 * 1024
KEEP_BYTES = 64 * 1024

_writes_since_check = 0


def prune_dnd_log(*, max_bytes: int = MAX_LOG_BYTES, keep_bytes: int = KEEP_BYTES) -> int:
    """Truncate qb_dnd.log if oversized. Returns bytes removed (approx)."""
    try:
        if not LOG_PATH.is_file():
            return 0
        size = LOG_PATH.stat().st_size
        if size <= max_bytes:
            return 0
        data = LOG_PATH.read_bytes()
        keep = max(1024, int(keep_bytes))
        LOG_PATH.write_bytes(data[-keep:] if len(data) > keep else data)
        # Drop stale backups of the spam era.
        bak = LOG_PATH.with_suffix(".log.bak")
        if bak.is_file() and bak.stat().st_size > max_bytes:
            bak.unlink(missing_ok=True)
        return max(0, size - keep)
    except OSError:
        return 0


def dnd_log(msg: str) -> None:
    global _writes_since_check
    try:
        line = f"{time.strftime('%H:%M:%S')} {msg}\n"
        with LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(line)
        _writes_since_check += 1
        # Cheap periodic check — don't stat on every DragEnter.
        if _writes_since_check >= 40:
            _writes_since_check = 0
            prune_dnd_log()
    except Exception:
        pass
