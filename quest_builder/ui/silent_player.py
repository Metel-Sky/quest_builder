"""Muted MP4/WebM preview. Frames come from ffmpeg, so nothing is heard."""

from __future__ import annotations

from pathlib import Path
import re
import subprocess
import threading

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QImage

from quest_builder.models import VIDEO_EXT
from quest_builder.thumbs import close_ffmpeg, ffmpeg_exe, popen_ffmpeg

# Any container ffmpeg can decode — editor preview is muted RGB frames only.
PLAYABLE = set(VIDEO_EXT)
FRAME_RATE = 20

_DURATION = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
_SIZE = re.compile(r"(\d{2,5})x(\d{2,5})")
_FPS = re.compile(r"(\d+(?:\.\d+)?)\s*fps")


def can_play(path: str) -> bool:
    return Path(path).suffix.lower() in PLAYABLE and Path(path).is_file()


def probe_video(path: str) -> tuple[float, int, int]:
    try:
        exe = ffmpeg_exe()
    except Exception as error:
        raise RuntimeError(str(error)) from error
    process = popen_ffmpeg([exe, "-hide_banner", "-i", path], subprocess.PIPE)
    try:
        _, err = process.communicate(timeout=20)
    except subprocess.TimeoutExpired:
        close_ffmpeg(process)
        raise RuntimeError("відео не прочиталось")
    finally:
        close_ffmpeg(process)
    text = (err or b"").decode("utf-8", "replace")
    duration = 0.0
    match = _DURATION.search(text)
    if match:
        hours, minutes, seconds = match.groups()
        duration = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    width, height = 0, 0
    for line in text.splitlines():
        if "Video:" not in line:
            continue
        size = _SIZE.search(line)
        if size:
            width, height = int(size.group(1)), int(size.group(2))
            break
    if width <= 0 or height <= 0:
        raise RuntimeError("немає розміру кадру")
    return duration, width, height


def scaled_size(src_w: int, src_h: int, width: int) -> tuple[int, int]:
    width = max(2, int(width))
    if width % 2:
        width -= 1
    height = int(round(src_h * width / max(1, src_w)))
    if height % 2:
        height += 1
    return max(2, width), max(2, height)


class SilentPlayer(QObject):
    frame = Signal(bytes, int, int)
    moved = Signal(float, float)
    ended = Signal()
    failed = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.path = ""
        self.position = 0.0
        self.duration = 0.0
        self._src_w = 0
        self._src_h = 0
        self._probed = False
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._proc = None
        self.playing = False

    def stop(self) -> None:
        self.playing = False
        self._stop.set()
        close_ffmpeg(self._proc)
        self._proc = None
        thread = self._thread
        self._thread = None
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=1.5)

    def toggle(self, path: str, width: int) -> None:
        if self.playing:
            self.stop()
            return
        self.play(path, width)

    def play(self, path: str, width: int) -> None:
        self.stop()
        if not self._ensure(path):
            return
        if self.duration and self.position >= self.duration - 0.05:
            self.position = 0.0
        self._start(path, self.position, width, continuous=True)

    def seek(self, path: str, width: int, delta: float) -> None:
        self.seek_to(path, width, self.position + delta)

    def seek_to(self, path: str, width: int, position: float) -> None:
        was_playing = self.playing
        self.stop()
        if not self._ensure(path):
            return
        self.position = max(0.0, float(position))
        if self.duration:
            self.position = min(self.position, max(0.0, self.duration - 0.04))
        self.moved.emit(self.position, self.duration)
        self._start(path, self.position, width, continuous=was_playing)

    def _ensure(self, path: str) -> bool:
        if path != self.path:
            self.path = path
            self.position = 0.0
            self._probed = False
        if self._probed:
            return True
        try:
            self.duration, self._src_w, self._src_h = probe_video(path)
        except Exception as error:
            self.failed.emit(str(error))
            return False
        self._probed = True
        self.moved.emit(self.position, self.duration)
        return True

    def _start(self, path: str, start: float, width: int, continuous: bool) -> None:
        if self._src_w <= 0:
            return
        out_w, out_h = scaled_size(self._src_w, self._src_h, width)
        try:
            exe = ffmpeg_exe()
        except Exception as error:
            self.failed.emit(str(error))
            return
        cmd = [
            exe,
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            f"{max(0.0, start):.3f}",
            "-i",
            path,
            "-an",
        ]
        if not continuous:
            cmd.extend(["-frames:v", "1"])
        else:
            cmd.extend(["-r", str(FRAME_RATE)])
        cmd.extend(
            [
                "-vf",
                f"scale={out_w}:{out_h}",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "rgb24",
                "pipe:1",
            ]
        )
        try:
            self._proc = popen_ffmpeg(cmd, subprocess.DEVNULL)
        except OSError as error:
            self.failed.emit(str(error))
            return
        self._stop.clear()
        self.playing = continuous
        self._thread = threading.Thread(
            target=self._read,
            args=(self._proc, out_w, out_h, start, continuous),
            daemon=True,
        )
        self._thread.start()

    def _read(self, process, width: int, height: int, start: float, continuous: bool) -> None:
        frame_bytes = width * height * 3
        period = 1.0 / FRAME_RATE
        index = 0
        stdout = process.stdout
        try:
            while not self._stop.is_set():
                chunk = b""
                while len(chunk) < frame_bytes and not self._stop.is_set():
                    part = stdout.read(frame_bytes - len(chunk))
                    if not part:
                        break
                    chunk += part
                if len(chunk) < frame_bytes or self._stop.is_set():
                    break
                self.frame.emit(bytes(chunk), width, height)
                index += 1
                if continuous:
                    self.position = start + index * period
                    self.moved.emit(self.position, self.duration)
                    if self.duration and self.position >= self.duration:
                        break
                    self._stop.wait(period)
                else:
                    break
        finally:
            close_ffmpeg(process)
            if self._proc is process:
                self._proc = None
            if continuous and not self._stop.is_set():
                self.playing = False
                self.ended.emit()
