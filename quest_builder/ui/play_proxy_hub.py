"""Background WebM play-proxies for the HTML5 editor player."""

from __future__ import annotations

from pathlib import Path
import queue
import threading

from PySide6.QtCore import QObject, QTimer, Signal

from quest_builder.play_proxy import build_play_proxy, html5_playable_path, needs_play_proxy


class PlayProxyHub(QObject):
    """Encode browser-playable WebM off the UI thread."""

    ready = Signal(str, str, str)  # source_path, webm_path, error

    def __init__(self) -> None:
        super().__init__()
        self._jobs: queue.Queue[str | None] = queue.Queue()
        self._inflight: set[str] = set()
        self._lock = threading.Lock()
        self._results: list[tuple[str, str, str]] = []
        self._stopped = False
        self._timer = QTimer(self)
        self._timer.setInterval(120)
        self._timer.timeout.connect(self._drain)
        self._timer.start()
        self._thread = threading.Thread(target=self._loop, name="play-proxy", daemon=True)
        self._thread.start()

    def shutdown(self) -> None:
        if self._stopped:
            return
        self._stopped = True
        self._timer.stop()
        while True:
            try:
                self._jobs.get_nowait()
            except queue.Empty:
                break
            else:
                self._jobs.task_done()
        self._jobs.put(None)
        self._thread.join(timeout=2)

    def request(self, path: str) -> None:
        if self._stopped or not path:
            return
        src = Path(path)
        if not src.is_file():
            self.ready.emit(path, "", "Немає файлу")
            return
        ready = html5_playable_path(src)
        if ready is not None:
            self.ready.emit(path, str(ready), "")
            return
        if not needs_play_proxy(src):
            self.ready.emit(path, str(src), "")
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
            webm = ""
            error = ""
            try:
                webm, error = build_play_proxy(Path(path))
            except Exception as exc:
                error = str(exc)
            with self._lock:
                self._inflight.discard(path)
                self._results.append((path, webm, error))
            self._jobs.task_done()

    def _drain(self) -> None:
        with self._lock:
            batch = self._results
            self._results = []
        for path, webm, error in batch:
            self.ready.emit(path, webm, error)
