from __future__ import annotations

import os
import time
import unicodedata

from PySide6.QtCore import QUrl

from quest_builder.models import MIME_FILE, kind_of


def qstr(data) -> str:
    if data is None:
        return ""
    if isinstance(data, str):
        return data
    try:
        return bytes(data).decode("utf-8")
    except Exception:
        return ""


def _same_path(left: str, right: str) -> bool:
    if os.path.normcase(left) == os.path.normcase(right):
        return True
    try:
        return os.path.samefile(left, right)
    except OSError:
        return False


def paths_from_mime(mime) -> list[str]:
    raw: list[str] = []
    if mime.hasFormat(MIME_FILE):
        text = qstr(mime.data(MIME_FILE)).strip()
        if text:
            raw.append(text)
    if mime.hasUrls():
        for url in mime.urls():
            if not isinstance(url, QUrl) or not url.isLocalFile():
                continue
            raw.append(url.toLocalFile())
    found: list[str] = []
    for path in raw:
        path = unicodedata.normalize("NFC", os.path.normpath(path.strip()))
        if not path or not kind_of(path):
            continue
        if any(_same_path(path, old) for old in found):
            continue
        found.append(path)
    return found


def claim_file_drop(mime) -> bool:
    """One file drag must fill or create blocks only once, even if Qt delivers the drop twice."""
    key = "\n".join(paths_from_mime(mime))
    now = time.monotonic()
    last = getattr(claim_file_drop, "last", None)
    if last is not None and last[0] == key and now - last[1] < 0.35:
        return False
    claim_file_drop.last = (key, now)
    return True
