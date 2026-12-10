"""Periodic cleanup for Quest Builder caches and diagnostic logs."""

from __future__ import annotations

from quest_builder.play_proxy import prune_proxy_cache
from quest_builder.thumbs import prune_cache
from quest_builder.ui.dnd_log import prune_dnd_log


def run_housekeep(
    *,
    thumb_max_age_sec: int = 14 * 24 * 3600,
    thumb_max_files: int = 2000,
    thumb_max_bytes: int = 800 * 1024 * 1024,
    thumb_min_keep_age_sec: int = 2 * 24 * 3600,
    proxy_max_age_sec: int = 14 * 24 * 3600,
    proxy_max_files: int = 300,
    proxy_max_bytes: int = 800 * 1024 * 1024,
    proxy_min_keep_age_sec: int = 2 * 24 * 3600,
) -> dict[str, int]:
    """
    Prune thumbs, play-proxy WebMs, and the DnD log.
    Safe to call from the UI thread — only deletes old/excess files.
    Recent (in-use) previews are kept via min_keep_age.
    """
    stats = {
        "thumbs": 0,
        "play_proxy": 0,
        "dnd_log_bytes": 0,
    }
    try:
        stats["thumbs"] = int(
            prune_cache(
                max_age_sec=thumb_max_age_sec,
                max_files=thumb_max_files,
                max_bytes=thumb_max_bytes,
                min_keep_age_sec=thumb_min_keep_age_sec,
            )
            or 0
        )
    except OSError:
        pass
    try:
        stats["play_proxy"] = int(
            prune_proxy_cache(
                max_age_sec=proxy_max_age_sec,
                max_files=proxy_max_files,
                max_bytes=proxy_max_bytes,
                min_keep_age_sec=proxy_min_keep_age_sec,
            )
            or 0
        )
    except OSError:
        pass
    try:
        stats["dnd_log_bytes"] = int(prune_dnd_log() or 0)
    except OSError:
        pass
    return stats
