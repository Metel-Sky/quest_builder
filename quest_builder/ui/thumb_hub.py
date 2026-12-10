from __future__ import annotations

from pathlib import Path
import queue
import threading

from PySide6.QtCore import QObject, QTimer, Signal

from quest_builder.models import IMAGE_EXT, VIDEO_EXT
from quest_builder.thumbs import PREVIEW_W, cache_file, render_preview, touch_cache


class ThumbHub(QObject):
    """Background first-frame / image previews. Results arrive on the UI thread."""

    ready = Signal(str, str, str)

    def __init__(self) -> None:
        super().__init__()
        self._jobs: queue.Queue[str] = queue.Queue()
        self._inflight: set[str] = set()
        self._lock = threading.Lock()
        self._results: list[tuple[str, str, str]] = []
        self._stopped = False
        self._threads: list[threading.Thread] = []
        self._timer = QTimer(self)
        self._timer.setInterval(80)
        self._timer.timeout.connect(self._drain)
        self._timer.start()
        for index in range(2):
            thread = threading.Thread(target=self._loop, name=f"thumb-{index}", daemon=True)
            self._threads.append(thread)
            thread.start()

    def shutdown(self) -> None:
        if self._stopped:
            return
        self._stopped = True
        self._timer.stop()
        from quest_builder.thumbs import stop_previews

        stop_previews()
        while True:
            try:
                self._jobs.get_nowait()
            except queue.Empty:
                break
            else:
                self._jobs.task_done()
        self._jobs.put(None)
        self._jobs.put(None)
        for thread in self._threads:
            thread.join(timeout=2)

    def request(self, path: str) -> None:
        if self._stopped or not path:
            return
        src = Path(path)
        if not src.is_file():
            self.ready.emit(path, "", "Немає файлу")
            return
        try:
            cached = cache_file(src)
        except OSError:
            cached = None
        if cached is not None and cached.is_file() and cached.stat().st_size > 0:
            touch_cache(cached)
            self.ready.emit(path, str(cached), "")
            return
        with self._lock:
            if path in self._inflight:
                return
            self._inflight.add(path)
        self._jobs.put(path)

    def _loop(self) -> None:
        while True:
            path = self._jobs.get()
            if not path:
                self._jobs.task_done()
                return
            png = ""
            error = ""
            try:
                png, error = _build(path)
            except Exception as exc:
                error = str(exc)
            with self._lock:
                self._inflight.discard(path)
                self._results.append((path, png, error))
            self._jobs.task_done()

    def _drain(self) -> None:
        with self._lock:
            batch = self._results
            self._results = []
        for path, png, error in batch:
            self.ready.emit(path, png, error)


def _build(path: str) -> tuple[str, str]:
    src = Path(path)
    if not src.is_file():
        return "", "Немає файлу"
    try:
        dest = cache_file(src)
    except OSError as exc:
        return "", str(exc)
    if dest.is_file() and dest.stat().st_size > 0:
        touch_cache(dest)
        return str(dest), ""
    ext = src.suffix.lower()
    if ext not in VIDEO_EXT and ext not in IMAGE_EXT:
        return "", "Невідомий тип файлу"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if render_preview(src, dest, PREVIEW_W):
        touch_cache(dest)
        return str(dest), ""
    if ext in VIDEO_EXT:
        return "", "Не вдалося зняти кадр"
    return "", "Не вдалося відкрити зображення"
