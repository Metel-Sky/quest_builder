"""First-frame previews. No Qt here — safe to call from export and tests."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
import subprocess
import sys
import threading

from quest_builder.models import IMAGE_EXT, VIDEO_EXT

PREVIEW_W = 1280


def cache_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", str(Path.home())))
        root = base / "QuestBuilder" / "thumbs"
    else:
        root = Path.home() / ".cache" / "QuestBuilder" / "thumbs"
    root.mkdir(parents=True, exist_ok=True)
    return root


def prune_cache(*, max_age_sec: int = 7 * 24 * 3600) -> int:
    """Delete thumb PNGs older than max_age_sec. Returns how many were removed."""
    import time

    root = cache_dir()
    now = time.time()
    removed = 0
    try:
        entries = list(root.glob("*.png"))
    except OSError:
        return 0
    for path in entries:
        try:
            if now - path.stat().st_mtime > max_age_sec:
                path.unlink(missing_ok=True)
                removed += 1
        except OSError:
            continue
    return removed


def resolve_media_path(path: str, base: str = "") -> str:
    """Absolute file if it exists, otherwise the copy next to the open quest."""
    if not path:
        return ""
    direct = Path(path)
    if direct.is_file():
        return str(direct.resolve())
    candidates: list[Path] = []
    if base:
        root = Path(base)
        candidates.append(root / path)
        name = Path(path).name
        if name:
            candidates.append(root / "media" / name)
            candidates.append(root / name)
        # Normalise slashes: media\file.webm from older Windows saves.
        candidates.append(root / Path(path.replace("\\", "/")))
    for local in candidates:
        try:
            if local.is_file():
                return str(local.resolve())
        except OSError:
            continue
    return path


def exported_preview(path: str, base: str = "") -> str:
    """Still frame written beside an assembled quest: media/previews/<file>.png."""
    if not path:
        return ""
    names = [Path(path)]
    if base and not Path(path).is_absolute():
        names.append(Path(base) / path)
    for src in names:
        shot = src.parent / "previews" / f"{src.name}.png"
        if shot.is_file():
            return str(shot)
    return ""


def cache_file(src: Path) -> Path:
    stat = src.stat()
    stamp = getattr(stat, "st_mtime_ns", int(stat.st_mtime * 1_000_000_000))
    raw = f"{src}|{stamp}|{stat.st_size}|{PREVIEW_W}"
    key = hashlib.sha1(raw.encode("utf-8", "surrogateescape")).hexdigest()
    return cache_dir() / f"{key}.png"


def ffmpeg_exe() -> str:
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


_processes: list = []
_process_lock = threading.Lock()


def _run_kwargs() -> dict:
    if sys.platform != "win32":
        return {}
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return {"startupinfo": startup, "creationflags": flags}


def stop_previews() -> None:
    with _process_lock:
        running = list(_processes)
    for process in running:
        try:
            process.kill()
        except OSError:
            pass


def popen_ffmpeg(cmd: list[str], stderr):
    process = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=stderr,
        **_run_kwargs(),
    )
    with _process_lock:
        _processes.append(process)
    return process


def close_ffmpeg(process) -> None:
    if process is None:
        return
    try:
        process.kill()
    except OSError:
        pass
    try:
        process.wait(timeout=1)
    except Exception:
        pass
    with _process_lock:
        if process in _processes:
            _processes.remove(process)


def _run_ffmpeg(cmd: list[str]) -> int:
    process = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        **_run_kwargs(),
    )
    with _process_lock:
        _processes.append(process)
    try:
        process.communicate(timeout=45)
        return process.returncode
    except subprocess.TimeoutExpired:
        process.kill()
        process.communicate()
        return 1
    finally:
        with _process_lock:
            if process in _processes:
                _processes.remove(process)


def render_preview(src: Path, dest: Path, width: int = PREVIEW_W) -> bool:
    """Write a PNG preview. Video stays a still of the first frame."""
    if src.suffix.lower() not in VIDEO_EXT and src.suffix.lower() not in IMAGE_EXT:
        return False
    if not src.is_file():
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        exe = ffmpeg_exe()
    except Exception:
        return False
    scale = f"scale='min({int(width)},iw)':-2"
    attempts = (
        [exe, "-hide_banner", "-loglevel", "error", "-y", "-ss", "0", "-i", str(src), "-frames:v", "1", "-vf", scale, str(dest)],
        [exe, "-hide_banner", "-loglevel", "error", "-y", "-i", str(src), "-frames:v", "1", "-vf", scale, str(dest)],
        [exe, "-hide_banner", "-loglevel", "error", "-y", "-i", str(src), "-frames:v", "1", str(dest)],
    )
    for cmd in attempts:
        if dest.exists():
            dest.unlink()
        try:
            code = _run_ffmpeg(cmd)
        except OSError:
            continue
        if code == 0 and dest.is_file() and dest.stat().st_size > 0:
            return True
    if dest.exists():
        dest.unlink()
    return False


def extract_video_frame(src: Path, dest: Path, width: int = PREVIEW_W) -> bool:
    if src.suffix.lower() not in VIDEO_EXT:
        return False
    return render_preview(src, dest, width)
