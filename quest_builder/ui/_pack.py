"""Internal pack reader for UI assets (opaque .pak)."""

from __future__ import annotations

from pathlib import Path
import zlib


def _u(buf: bytes) -> bytes:
    if len(buf) < 8 or buf[:4] != b"QB7\x00":
        return b""
    n = int.from_bytes(buf[4:8], "little")
    body = buf[8 : 8 + n]
    seed = 0xC3A5F17B
    plain = bytearray()
    for i, b in enumerate(body):
        seed = (seed * 1103515245 + 12345 + i) & 0xFFFFFFFF
        plain.append(b ^ ((seed >> 16) & 0xFF))
    try:
        return zlib.decompress(bytes(plain))
    except zlib.error:
        return b""


def caption() -> str:
    path = Path(__file__).with_name("_qb7.pak")
    try:
        data = path.read_bytes()
    except OSError:
        return ""
    text = _u(data)
    return text.decode("utf-8", "replace") if text else ""


# Compat alias used by a couple of call sites.
load_note = caption
