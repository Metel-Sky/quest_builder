"""Editor-only WebM proxies so HTML5 <video> works in Qt WebEngine.

Stock Qt WebEngine builds ship without H.264, so MP4/MOV fail in the page.
VP8/Vorbis WebM plays natively — we transcode once and cache beside thumbs.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path

from quest_builder.models import VIDEO_EXT
from quest_builder.thumbs import _run_kwargs, ffmpeg_exe

PLAY_W = 1280
# Native Chromium codecs in Qt WebEngine (no proprietary license needed).
_BROWSER_OK = {".webm"}


def proxy_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", str(Path.home())))
        root = base / "QuestBuilder" / "play_proxy"
    else:
        root = Path.home() / ".cache" / "QuestBuilder" / "play_proxy"
    root.mkdir(parents=True, exist_ok=True)
    return root


def prune_proxy_cache(
    *,
    max_age_sec: int = 14 * 24 * 3600,
    max_files: int = 300,
    max_bytes: int = 800 * 1024 * 1024,
    min_keep_age_sec: int = 2 * 24 * 3600,
) -> int:
    """Delete old / excess play-proxy WebMs (age first, then LRU). Returns removed count."""
    import time

    root = proxy_dir()
    now = time.time()
    removed = 0
    try:
        entries = list(root.glob("*.webm")) + list(root.glob("*.partial.webm"))
    except OSError:
        return 0

    surviving: list[tuple[float, int, Path]] = []
    for path in entries:
        try:
            st = path.stat()
            age = now - st.st_mtime
            if age < max(0, min_keep_age_sec):
                surviving.append((st.st_mtime, int(st.st_size), path))
                continue
            if max_age_sec > 0 and age > max_age_sec:
                path.unlink(missing_ok=True)
                removed += 1
                continue
            surviving.append((st.st_mtime, int(st.st_size), path))
        except OSError:
            continue

    if max_files <= 0 and max_bytes <= 0:
        return removed

    protected: list[tuple[float, int, Path]] = []
    evictable: list[tuple[float, int, Path]] = []
    for row in surviving:
        if now - row[0] < max(0, min_keep_age_sec):
            protected.append(row)
        else:
            evictable.append(row)
    evictable.sort(key=lambda row: row[0])
    total_bytes = sum(size for _mtime, size, _path in protected) + sum(
        size for _mtime, size, _path in evictable
    )
    while evictable and (
        (max_files > 0 and len(protected) + len(evictable) > max_files)
        or (max_bytes > 0 and total_bytes > max_bytes)
    ):
        _mtime, size, path = evictable.pop(0)
        try:
            path.unlink(missing_ok=True)
            removed += 1
            total_bytes = max(0, total_bytes - size)
        except OSError:
            continue
    return removed


def proxy_file(src: Path) -> Path:
    stat = src.stat()
    stamp = getattr(stat, "st_mtime_ns", int(stat.st_mtime * 1_000_000_000))
    raw = f"{src}|{stamp}|{stat.st_size}|{PLAY_W}|vp8"
    key = hashlib.sha1(raw.encode("utf-8", "surrogateescape")).hexdigest()
    return proxy_dir() / f"{key}.webm"


def needs_play_proxy(src: Path) -> bool:
    return src.suffix.lower() in VIDEO_EXT and src.suffix.lower() not in _BROWSER_OK


def html5_playable_path(src: Path) -> Path | None:
    """Return a path Qt WebEngine can play now, or None if still encoding."""
    if not src.is_file():
        return None
    if src.suffix.lower() in _BROWSER_OK:
        return src
    if not needs_play_proxy(src):
        return None
    dest = proxy_file(src)
    if dest.is_file() and dest.stat().st_size > 0:
        return dest
    return None


def build_play_proxy(src: Path) -> tuple[str, str]:
    """Encode WebM for the editor. Returns (path, error)."""
    if not src.is_file():
        return "", "Немає файлу"
    ready = html5_playable_path(src)
    if ready is not None:
        return str(ready), ""
    if not needs_play_proxy(src):
        return str(src), ""

    dest = proxy_file(src)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".partial.webm")
    try:
        exe = ffmpeg_exe()
    except Exception as exc:
        return "", str(exc)

    scale = f"scale='min({int(PLAY_W)},iw)':-2"
    cmd = [
        exe,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(src),
        "-vf",
        scale,
        "-c:v",
        "libvpx",
        "-b:v",
        "1600k",
        "-cpu-used",
        "4",
        "-deadline",
        "good",
        "-auto-alt-ref",
        "0",
        "-c:a",
        "libvorbis",
        "-q:a",
        "4",
        "-f",
        "webm",
        str(tmp),
    ]
    process = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        **_run_kwargs(),
    )
    try:
        process.communicate(timeout=900)
        code = int(process.returncode or 0)
    except subprocess.TimeoutExpired:
        try:
            process.kill()
        except OSError:
            pass
        try:
            process.communicate(timeout=5)
        except Exception:
            pass
        code = 1

    if code == 0 and tmp.is_file() and tmp.stat().st_size > 0:
        try:
            if dest.exists():
                dest.unlink()
        except OSError:
            pass
        try:
            tmp.replace(dest)
        except OSError:
            try:
                tmp.rename(dest)
            except OSError as exc:
                return "", str(exc)
        return str(dest), ""

    try:
        if tmp.exists():
            tmp.unlink()
    except OSError:
        pass
    return "", "Не вдалося підготувати відео для редактора"
