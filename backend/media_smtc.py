"""Windows System Media Transport Controls (SMTC) 'Now Playing' reader with album cover art."""

from __future__ import annotations

import asyncio
import threading
import time
from typing import Any, Optional


class NowPlayingMonitor:
    """Thread-safe async-cached reader for Windows SMTC (Spotify, YouTube Music, Chrome, etc.)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cache: dict[str, Any] = {
            "active": False,
            "title": "",
            "artist": "",
            "album": "",
            "is_playing": False,
            "art_bytes": None,
        }
        self._last_ts = 0.0
        self._inflight = False

    def get_snapshot(self, max_age: float = 2.0) -> dict[str, Any]:
        now = time.monotonic()
        with self._lock:
            stale = (now - self._last_ts) >= max_age
            should_fetch = stale and not self._inflight
            if should_fetch:
                self._inflight = True
            snap = dict(self._cache)

        if should_fetch:
            threading.Thread(target=self._refresh_worker, daemon=True).start()
        return snap

    def _refresh_worker(self) -> None:
        try:
            data = asyncio.run(_query_smtc_once())
            with self._lock:
                self._cache = data
                self._last_ts = time.monotonic()
        except Exception:
            with self._lock:
                self._last_ts = time.monotonic()
        finally:
            with self._lock:
                self._inflight = False


async def _query_smtc_once() -> dict[str, Any]:
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as SessionManager,
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as PlaybackStatus,
    )
    from winrt.windows.storage.streams import Buffer, DataReader, InputStreamOptions

    mgr = await SessionManager.request_async()
    session = mgr.get_current_session()
    if session is None:
        return {
            "active": False,
            "title": "",
            "artist": "",
            "album": "",
            "is_playing": False,
            "art_bytes": None,
        }

    pb = session.get_playback_info()
    is_playing = bool(pb and pb.playback_status == PlaybackStatus.PLAYING)
    props = await session.try_get_media_properties_async()
    title = (props.title or "").strip() if props else ""
    artist = (props.artist or "").strip() if props else ""
    album = (props.album_title or "").strip() if props else ""

    art_bytes: Optional[bytes] = None
    try:
        if props and props.thumbnail:
            stream = await props.thumbnail.open_read_async()
            size = int(stream.size)
            if 0 < size <= 4_000_000:
                buf = Buffer(size)
                await stream.read_async(buf, size, InputStreamOptions.READ_AHEAD)
                reader = DataReader.from_buffer(buf)
                raw = bytearray(size)
                reader.read_bytes(raw)
                art_bytes = bytes(raw)
    except Exception:
        art_bytes = None

    return {
        "active": bool(title or artist),
        "title": title,
        "artist": artist,
        "album": album,
        "is_playing": is_playing,
        "art_bytes": art_bytes,
    }


_monitor = NowPlayingMonitor()


def get_now_playing() -> dict[str, Any]:
    return _monitor.get_snapshot()
