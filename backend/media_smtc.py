"""Cross-platform 'Now Playing' reader with album cover art.

- Windows: System Media Transport Controls (SMTC) via `winrt`.
- Linux: MPRIS D-Bus players via `playerctl` (Spotify, Firefox, Chromium, VLC, etc.).
- macOS: `nowplaying-cli` (if installed) or native AppleScript for Spotify & Apple Music.
"""

from __future__ import annotations

import asyncio
import base64
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any, Optional

import httpx

IS_WINDOWS = sys.platform == "win32"
IS_LINUX = sys.platform.startswith("linux")
IS_MACOS = sys.platform == "darwin"


class NowPlayingMonitor:
    """Thread-safe cached reader for Windows SMTC and Linux MPRIS players."""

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
        self._last_art_url = ""
        self._last_art_bytes: Optional[bytes] = None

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
            if IS_WINDOWS:
                data = asyncio.run(_query_smtc_once())
            elif IS_LINUX:
                data = self._query_mpris_once()
            elif IS_MACOS:
                data = self._query_macos_once()
            else:
                data = _empty_now_playing()
            with self._lock:
                self._cache = data
                self._last_ts = time.monotonic()
        except Exception:
            with self._lock:
                self._last_ts = time.monotonic()
        finally:
            with self._lock:
                self._inflight = False

    def _load_art_url(self, art_url: str) -> Optional[bytes]:
        if not art_url:
            return None
        if art_url == self._last_art_url:
            return self._last_art_bytes
        raw: Optional[bytes] = None
        try:
            if art_url.startswith("file://"):
                parsed = urllib.parse.urlparse(art_url)
                p = Path(urllib.parse.unquote(parsed.path))
                if p.is_file() and p.stat().st_size <= 4_000_000:
                    raw = p.read_bytes()
            elif art_url.startswith(("http://", "https://")):
                with httpx.Client(timeout=4.0, follow_redirects=True) as client:
                    resp = client.get(art_url)
                    if resp.status_code == 200 and len(resp.content) <= 4_000_000:
                        raw = resp.content
        except Exception:
            raw = None
        self._last_art_url = art_url
        self._last_art_bytes = raw
        return raw

    def _query_mpris_once(self) -> dict[str, Any]:
        if not shutil.which("playerctl"):
            return _empty_now_playing()
        fmt = "{{status}}\t{{title}}\t{{artist}}\t{{album}}\t{{mpris:artUrl}}\t{{position}}\t{{mpris:length}}"
        proc = subprocess.run(
            ["playerctl", "metadata", "--format", fmt],
            capture_output=True,
            text=True,
            timeout=2.0,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return _empty_now_playing()
        line = proc.stdout.splitlines()[0]
        parts = line.split("\t")
        while len(parts) < 5:
            parts.append("")
        status, title, artist, album, art_url = (p.strip() for p in parts[:5])
        art_bytes = self._load_art_url(art_url) if art_url else None
        return {
            "active": bool(title or artist),
            "title": title,
            "artist": artist,
            "album": album,
            "is_playing": status.lower() == "playing",
            "progress": _progress(*parts[5:7]) if len(parts) >= 7 else None,
            "art_bytes": art_bytes,
        }

    def _query_macos_once(self) -> dict[str, Any]:
        # 1. System-wide Now Playing via `nowplaying-cli` (`brew install nowplaying-cli`)
        if shutil.which("nowplaying-cli"):
            try:
                proc = subprocess.run(
                    ["nowplaying-cli", "get", "playbackRate", "title", "artist", "album", "artworkData", "elapsedTime", "duration"],
                    capture_output=True,
                    text=True,
                    timeout=2.0,
                )
                if proc.returncode == 0:
                    lines = proc.stdout.splitlines()
                    while len(lines) < 5:
                        lines.append("")
                    rate, title, artist, album, art_b64 = (s.strip() for s in lines[:5])
                    if title == "null":
                        title = ""
                    if artist == "null":
                        artist = ""
                    if album == "null":
                        album = ""
                    art_bytes: Optional[bytes] = None
                    if art_b64 and art_b64 != "null":
                        try:
                            art_bytes = base64.b64decode(art_b64)
                        except Exception:
                            art_bytes = None
                    if title or artist:
                        return {
                            "active": True,
                            "title": title,
                            "artist": artist,
                            "album": album,
                            "progress": _progress(*lines[5:7]) if len(lines) >= 7 else None,
                            "is_playing": rate not in ("", "0", "0.0", "null"),
                            "art_bytes": art_bytes,
                        }
            except Exception:
                pass

        # 2. Native AppleScript fallback for Spotify & Apple Music (zero external dependencies)
        script = (
            'if application "Spotify" is running then\n'
            '  tell application "Spotify"\n'
            '    if player state is not stopped then\n'
            '      return (player state as text) & "\t" & (name of current track) & "\t" & '
            '(artist of current track) & "\t" & (album of current track) & "\t" & (artwork url of current track)\n'
            '    end if\n'
            '  end tell\n'
            'end if\n'
            'if application "Music" is running then\n'
            '  tell application "Music"\n'
            '    if player state is not stopped then\n'
            '      return (player state as text) & "\t" & (name of current track) & "\t" & '
            '(artist of current track) & "\t" & (album of current track) & "\t"\n'
            '    end if\n'
            '  end tell\n'
            'end if\n'
            'return ""\n'
        )
        proc = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=2.0)
        if proc.returncode != 0 or not proc.stdout.strip():
            return _empty_now_playing()
        parts = proc.stdout.splitlines()[0].split("\t")
        while len(parts) < 5:
            parts.append("")
        status, title, artist, album, art_url = (p.strip() for p in parts[:5])
        art_bytes = self._load_art_url(art_url) if art_url else None
        return {
            "active": bool(title or artist),
            "title": title,
            "artist": artist,
            "album": album,
            "is_playing": status.lower() == "playing",
            "art_bytes": art_bytes,
        }


def _progress(position, duration):
    try:
        return max(0, min(100, 100 * float(position) / float(duration))) if float(duration) > 0 else None
    except (ValueError, TypeError):
        return None


def _empty_now_playing() -> dict[str, Any]:
    return {
        "active": False,
        "title": "",
        "artist": "",
        "album": "",
        "is_playing": False,
        "art_bytes": None,
    }


async def _query_smtc_once() -> dict[str, Any]:
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as SessionManager,
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as PlaybackStatus,
    )
    from winrt.windows.storage.streams import Buffer, DataReader, InputStreamOptions

    mgr = await SessionManager.request_async()
    session = mgr.get_current_session()
    if session is None:
        return _empty_now_playing()

    progress = None
    try:
        timeline = session.get_timeline_properties()
        progress = _progress((timeline.position - timeline.start_time).total_seconds(),
                             (timeline.end_time - timeline.start_time).total_seconds())
    except Exception:
        pass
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
        "progress": progress,
        "art_bytes": art_bytes,
    }


_monitor = NowPlayingMonitor()


def get_now_playing() -> dict[str, Any]:
    return _monitor.get_snapshot()
