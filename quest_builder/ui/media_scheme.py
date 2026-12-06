"""Serve local media files into QWebEngine via qbmedia:// URLs."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import quote, unquote

from PySide6.QtCore import QBuffer, QByteArray, QFile, QIODevice, QObject, QUrl, QUrlQuery
from PySide6.QtWebEngineCore import QWebEngineUrlRequestJob, QWebEngineUrlScheme, QWebEngineUrlSchemeHandler

SCHEME = b"qbmedia"
_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
    ".mp4": "video/mp4",
    ".webm": "video/webm",
    ".mov": "video/quicktime",
    ".mkv": "video/x-matroska",
    ".avi": "video/x-msvideo",
    ".m4v": "video/x-m4v",
}

_RANGE = re.compile(rb"bytes=(\d*)-(\d*)", re.I)

_registered = False


def register_scheme() -> None:
    """Must run before QApplication exists."""
    global _registered
    if _registered:
        return
    scheme = QWebEngineUrlScheme(SCHEME)
    scheme.setSyntax(QWebEngineUrlScheme.Syntax.Path)
    scheme.setFlags(
        QWebEngineUrlScheme.Flag.SecureScheme
        | QWebEngineUrlScheme.Flag.LocalScheme
        | QWebEngineUrlScheme.Flag.LocalAccessAllowed
        | QWebEngineUrlScheme.Flag.CorsEnabled
    )
    QWebEngineUrlScheme.registerScheme(scheme)
    _registered = True


def media_url(path: str | Path) -> str:
    target = Path(path).resolve()
    return f"qbmedia://local/?p={quote(str(target), safe='')}"


def file_url(path: str | Path) -> str:
    """Percent-encoded file:// URL (Cyrillic paths included)."""
    return QUrl.fromLocalFile(str(Path(path).resolve())).toString(
        QUrl.ComponentFormattingOption.FullyEncoded
    )


def _header(headers, name: bytes) -> bytes:
    if headers is None:
        return b""
    raw = b""
    try:
        raw = headers.value(name)  # type: ignore[attr-defined]
    except Exception:
        raw = b""
    if not raw:
        try:
            raw = headers.get(name) or headers.get(name.decode("ascii")) or b""  # type: ignore[attr-defined]
        except Exception:
            raw = b""
    if isinstance(raw, str):
        return raw.encode("ascii", "ignore")
    return bytes(raw or b"")


def _parse_range(header: bytes, size: int) -> tuple[int, int] | None:
    if not header or size <= 0:
        return None
    match = _RANGE.search(header.strip())
    if not match:
        return None
    start_s, end_s = match.group(1), match.group(2)
    start = int(start_s) if start_s else 0
    end = int(end_s) if end_s else size - 1
    if start < 0 or start >= size:
        return None
    end = min(end, size - 1)
    if end < start:
        return None
    return start, end


class MediaSchemeHandler(QWebEngineUrlSchemeHandler):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._keep: list[QObject] = []

    def _retain(self, device: QObject, job: QWebEngineUrlRequestJob) -> None:
        self._keep.append(device)
        job.destroyed.connect(device.deleteLater)
        if len(self._keep) > 32:
            old = self._keep.pop(0)
            try:
                if hasattr(old, "close"):
                    old.close()
            except Exception:
                pass
            old.deleteLater()

    def requestStarted(self, job: QWebEngineUrlRequestJob) -> None:  # noqa: N802
        query = QUrlQuery(job.requestUrl())
        raw = query.queryItemValue("p")
        # QUrlQuery may leave some percent-escapes (e.g. %3A); fully unquote.
        path = Path(unquote(raw)) if raw else Path()
        if not path.is_file():
            # Fallback: parse from the raw URL string if query decoding mangled separators.
            href = job.requestUrl().toString()
            marker = "p="
            if marker in href:
                tail = href.split(marker, 1)[1]
                path = Path(unquote(tail))
        if not path.is_file():
            job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
            return

        try:
            size = path.stat().st_size
        except OSError:
            job.fail(QWebEngineUrlRequestJob.Error.RequestDenied)
            return

        mime = _MIME.get(path.suffix.lower(), "application/octet-stream").encode("ascii")
        range_hdr = _header(job.requestHeaders(), b"Range")
        span = _parse_range(range_hdr, size)

        # Full-file replies: stream via QFile (video can be hundreds of MB).
        if span is None:
            handle = QFile(str(path))
            if not handle.open(QIODevice.OpenModeFlag.ReadOnly):
                job.fail(QWebEngineUrlRequestJob.Error.RequestDenied)
                return
            self._retain(handle, job)
            headers = {
                QByteArray(b"Accept-Ranges"): QByteArray(b"bytes"),
                QByteArray(b"Content-Length"): QByteArray(str(size).encode("ascii")),
                QByteArray(b"Access-Control-Allow-Origin"): QByteArray(b"*"),
            }
            try:
                job.setAdditionalResponseHeaders(headers)
            except Exception:
                pass
            job.reply(mime, handle)
            return

        start, end = span
        length = max(0, end - start + 1) if size else 0
        # Prefer a sliced QBuffer so Range responses are exact without relying on 206 status.
        try:
            with path.open("rb") as handle:
                if start:
                    handle.seek(start)
                data = handle.read(length) if size else b""
        except OSError:
            job.fail(QWebEngineUrlRequestJob.Error.RequestDenied)
            return

        buffer = QBuffer(parent=job)
        buffer.setData(QByteArray(data))
        if not buffer.open(QIODevice.OpenModeFlag.ReadOnly):
            job.fail(QWebEngineUrlRequestJob.Error.RequestFailed)
            return
        self._retain(buffer, job)

        headers = {
            QByteArray(b"Accept-Ranges"): QByteArray(b"bytes"),
            QByteArray(b"Content-Length"): QByteArray(str(len(data)).encode("ascii")),
            QByteArray(b"Access-Control-Allow-Origin"): QByteArray(b"*"),
            QByteArray(b"Content-Range"): QByteArray(
                f"bytes {start}-{start + len(data) - 1}/{size}".encode("ascii")
            ),
        }
        try:
            job.setAdditionalResponseHeaders(headers)
        except Exception:
            # Older bindings may reject dict form — still reply with body.
            pass
        job.reply(mime, buffer)
