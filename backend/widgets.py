"""Live telemetry, weather, world clock, calendar, timers, GPU, battery, notes, and audio visualizer widgets."""

from __future__ import annotations

import contextlib
import datetime
import io
import json
import math
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Optional
from zoneinfo import ZoneInfo

import httpx
import psutil

from .media_smtc import get_now_playing
from .window_ctrl import clipboard_get

IS_WINDOWS = sys.platform == "win32"
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if IS_WINDOWS else 0


class WidgetManager:
    """Thread-safe cache and interactive state for all live AKP153 Studio widgets."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._net_last = psutil.net_io_counters()
        self._net_ts = time.monotonic()
        self._net_down_bps = 0.0
        self._net_up_bps = 0.0

        # Weather cache: city_lower -> {ts, temp_c, code, condition, city}
        self._weather_cache: dict[str, dict[str, Any]] = {}
        self._weather_inflight: set[str] = set()

        # GPU cache (nvidia-smi)
        self._gpu_ts = 0.0
        self._gpu_util: Optional[float] = None
        self._gpu_temp: Optional[float] = None
        self._gpu_available = True

        # Interactive stopwatch state per slot key_id -> {running, elapsed, started_at}
        self._stopwatches: dict[str, dict[str, Any]] = {}
        # Interactive countdown state per slot key_id -> {running, remaining, duration, started_at, finished}
        self._countdowns: dict[str, dict[str, Any]] = {}
        # Interactive sticky note counter per slot key_id -> int
        self._note_counts: dict[str, int] = {}

        # Custom scheduled Python live widgets: slot_uid -> {ts, code, value, sub, pct, accent, error}
        self._py_widget_cache: dict[str, dict[str, Any]] = {}
        self._py_widget_inflight: set[str] = set()

    def sample_telemetry(self, *, gpu=True) -> None:
        now = time.monotonic()
        dt = max(0.2, now - self._net_ts)
        net = psutil.net_io_counters()
        self._net_down_bps = max(0.0, (net.bytes_recv - self._net_last.bytes_recv) / dt)
        self._net_up_bps = max(0.0, (net.bytes_sent - self._net_last.bytes_sent) / dt)
        self._net_last = net
        self._net_ts = now

        if gpu and self._gpu_available and now - self._gpu_ts >= 2.5:
            self._gpu_ts = now
            try:
                proc = subprocess.run(
                    [
                        "nvidia-smi",
                        "--query-gpu=utilization.gpu,temperature.gpu",
                        "--format=csv,noheader,nounits",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=1.5,
                    creationflags=_NO_WINDOW,
                )
                if proc.returncode == 0 and proc.stdout.strip():
                    parts = [p.strip() for p in proc.stdout.strip().splitlines()[0].split(",")]
                    self._gpu_util = float(parts[0])
                    self._gpu_temp = float(parts[1]) if len(parts) > 1 else None
                else:
                    self._gpu_available = False
            except Exception:
                self._gpu_available = False

    @staticmethod
    def _fmt_speed(bps: float) -> str:
        kb = bps / 1024.0
        if kb < 1024:
            return f"{kb:.0f}K"
        return f"{kb / 1024.0:.1f}M"

    @staticmethod
    def _fmt_duration(sec: float) -> str:
        s = max(0, int(round(sec)))
        h, rem = divmod(s, 3600)
        m, sec_i = divmod(rem, 60)
        if h > 0:
            return f"{h}:{m:02d}:{sec_i:02d}"
        return f"{m:02d}:{sec_i:02d}"

    def _fetch_weather_async(self, city: str) -> None:
        key = city.strip().lower()
        with self._lock:
            if key in self._weather_inflight:
                return
            self._weather_inflight.add(key)

        def worker() -> None:
            try:
                with httpx.Client(timeout=8.0) as client:
                    geo = client.get(
                        "https://geocoding-api.open-meteo.com/v1/search",
                        params={"name": city, "count": 1, "language": "en", "format": "json"},
                    ).json()
                    results = geo.get("results") or []
                    if not results:
                        return
                    loc = results[0]
                    lat, lon = loc["latitude"], loc["longitude"]
                    resolved_name = loc.get("name") or city
                    wx = client.get(
                        "https://api.open-meteo.com/v1/forecast",
                        params={
                            "latitude": lat,
                            "longitude": lon,
                            "current": "temperature_2m,weather_code",
                        },
                    ).json()
                    cur = wx.get("current") or {}
                    temp_c = float(cur.get("temperature_2m", 0.0))
                    wcode = int(cur.get("weather_code", 0))
                    cond = _wmo_condition(wcode)
                    with self._lock:
                        self._weather_cache[key] = {
                            "ts": time.monotonic(),
                            "temp_c": temp_c,
                            "code": wcode,
                            "condition": cond,
                            "city": resolved_name,
                        }
            except Exception:
                pass
            finally:
                with self._lock:
                    self._weather_inflight.discard(key)

        threading.Thread(target=worker, daemon=True).start()

    def sync_countdown_duration(self, slot_uid: str, duration_sec: int) -> None:
        dur = max(5, int(duration_sec or 300))
        with self._lock:
            cd = self._countdowns.get(slot_uid)
            if cd is not None and abs(cd["duration"] - float(dur)) > 0.01:
                cd["running"] = False
                cd["duration"] = float(dur)
                cd["remaining"] = float(dur)
                cd["finished"] = False
                cd["started_once"] = False

    # --- Interactive Widget Actions ---
    def handle_widget_press(
        self,
        kind: str,
        slot_uid: str,
        params: dict[str, Any],
        *,
        is_long: bool = False,
    ) -> str:
        with self._lock:
            if kind == "stopwatch":
                st = self._stopwatches.setdefault(
                    slot_uid, {"running": False, "elapsed": 0.0, "started_at": 0.0}
                )
                if is_long:
                    st["running"] = False
                    st["elapsed"] = 0.0
                    return "Stopwatch reset"
                if st["running"]:
                    st["elapsed"] += time.monotonic() - st["started_at"]
                    st["running"] = False
                    return f"Stopwatch paused at {self._fmt_duration(st['elapsed'])}"
                st["started_at"] = time.monotonic()
                st["running"] = True
                return "Stopwatch started"

            if kind == "countdown":
                dur = max(5, int(params.get("duration_sec") or 300))
                cd = self._countdowns.get(slot_uid)
                if cd is None:
                    cd = {
                        "running": False,
                        "remaining": float(dur),
                        "duration": float(dur),
                        "started_at": 0.0,
                        "finished": False,
                        "started_once": False,
                    }
                    self._countdowns[slot_uid] = cd
                elif not cd["running"] and abs(cd["duration"] - float(dur)) > 0.01:
                    # User changed duration in UI while stopped -> adopt new duration cleanly
                    cd["duration"] = float(dur)
                    cd["remaining"] = float(dur)
                    cd["finished"] = False
                    cd["started_once"] = False

                if is_long or cd["finished"] or cd["remaining"] <= 0.5:
                    cd["running"] = False
                    cd["remaining"] = float(dur)
                    cd["duration"] = float(dur)
                    cd["finished"] = False
                    cd["started_once"] = False
                    return f"Countdown reset ({self._fmt_duration(dur)})"
                if cd["running"]:
                    elapsed = time.monotonic() - cd["started_at"]
                    cd["remaining"] = max(0.0, cd["remaining"] - elapsed)
                    cd["running"] = False
                    return f"Countdown paused ({self._fmt_duration(cd['remaining'])})"
                cd["started_at"] = time.monotonic()
                cd["running"] = True
                cd["started_once"] = True
                return f"Countdown started ({self._fmt_duration(cd['remaining'])})"

            if kind == "note":
                if is_long:
                    self._note_counts[slot_uid] = 0
                    return "Counter reset to 0"
                val = self._note_counts.get(slot_uid, 0) + 1
                self._note_counts[slot_uid] = val
                return f"Note count -> {val}"

            if kind == "weather":
                city = str(params.get("city") or "Paris").strip() or "Paris"
                self._weather_cache.pop(city.lower(), None)
                self._fetch_weather_async(city)
                return f"Refreshing weather for {city}"

            if kind == "python_widget":
                self._py_widget_cache.pop(slot_uid, None)
                code = str(params.get("code") or "")
                self._run_python_widget_async(slot_uid, code)
                return "Refreshed Python widget"

        if kind == "now_playing":
            from .actions import send_media_command
            send_media_command("play_pause")
            return "Toggled Play / Pause"

        if kind in ("cpu", "ram", "disk", "gpu", "net_down", "net_up"):
            from .actions import execute_system_action
            return execute_system_action({"command": "task_manager"})
        return f"Widget ({kind})"

    # --- Render Data Extraction ---
    def get_render_data(
        self,
        kind: str,
        slot_uid: str,
        params: dict[str, Any],
        *,
        page_index: int = 0,
        page_count: int = 1,
        page_name: str = "",
        audio_peak: Optional[float] = None,
    ) -> dict[str, Any]:
        """Return rich widget render payload consumed by renderer.render_tile."""
        now_dt = datetime.datetime.now()

        if kind == "clock":
            return {"mode": "value", "value": now_dt.strftime("%H:%M"), "sub": now_dt.strftime("%a %d")}

        if kind == "calendar":
            return {
                "mode": "calendar",
                "month": now_dt.strftime("%b").upper(),
                "day": now_dt.strftime("%d"),
                "weekday": now_dt.strftime("%a").upper(),
            }

        if kind == "world_clock":
            tz_str = str(params.get("timezone") or "UTC").strip()
            label = str(params.get("label") or tz_str.split("/")[-1].replace("_", " "))[:10]
            dt_tz = _resolve_tz_now(tz_str)
            return {
                "mode": "value",
                "value": dt_tz.strftime("%H:%M"),
                "sub": f"{label}",
            }

        if kind == "weather":
            city = str(params.get("city") or "Paris").strip() or "Paris"
            unit = str(params.get("unit") or "C").upper()
            key = city.lower()
            with self._lock:
                entry = self._weather_cache.get(key)
            if not entry or (time.monotonic() - entry["ts"] > 900):
                self._fetch_weather_async(city)
            if not entry:
                return {"mode": "weather", "temp": "--°", "condition": "cloud", "city": city[:10]}
            temp = entry["temp_c"]
            if unit == "F":
                temp = temp * 9.0 / 5.0 + 32.0
            return {
                "mode": "weather",
                "number": temp,
                "temp": f"{temp:.0f}°{unit}",
                "condition": entry["condition"],
                "city": entry["city"][:11],
            }

        if kind == "stopwatch":
            with self._lock:
                st = self._stopwatches.get(slot_uid)
                if not st:
                    elapsed, running = 0.0, False
                else:
                    running = bool(st["running"])
                    elapsed = st["elapsed"] + (time.monotonic() - st["started_at"] if running else 0.0)
            return {
                "mode": "value",
                "value": self._fmt_duration(elapsed),
                "sub": "RUNNING" if running else "STOPWATCH",
                "highlight": running,
            }

        if kind == "countdown":
            dur = max(5, int(params.get("duration_sec") or 300))
            just_finished = False
            with self._lock:
                cd = self._countdowns.get(slot_uid)
                if not cd:
                    rem, running, finished, started_once = float(dur), False, False, False
                else:
                    if not cd["running"] and abs(cd["duration"] - float(dur)) > 0.01:
                        cd["duration"] = float(dur)
                        cd["remaining"] = float(dur)
                        cd["finished"] = False
                        cd["started_once"] = False
                    running = bool(cd["running"])
                    if running:
                        rem = max(0.0, cd["remaining"] - (time.monotonic() - cd["started_at"]))
                        if rem <= 0.0:
                            cd["remaining"] = 0.0
                            cd["running"] = False
                            cd["finished"] = True
                            running = False
                            just_finished = True
                    else:
                        rem = cd["remaining"]
                    finished = bool(cd["finished"])
                    started_once = bool(cd.get("started_once"))
            if just_finished:
                _play_timer_beep()
            pct = (rem / max(1.0, float(dur))) * 100.0
            sub = (
                "TAP RESET"
                if finished
                else ("RUNNING" if running else ("PAUSED" if started_once else "TAP START"))
            )
            return {
                "mode": "gauge",
                "value": "DONE!" if finished else self._fmt_duration(rem),
                "sub": sub,
                "pct": pct,
                "highlight": finished or running,
            }

        if kind == "page_indicator":
            return {
                "mode": "value",
                "value": f"{page_index + 1}/{page_count}",
                "sub": (page_name or "PAGE")[:11].upper(),
            }

        if kind == "cpu":
            val = psutil.cpu_percent(interval=None)
            return {"mode": "gauge", "value": f"{val:.0f}%", "sub": "CPU", "pct": val}

        if kind == "ram":
            val = psutil.virtual_memory().percent
            return {"mode": "gauge", "value": f"{val:.0f}%", "sub": "RAM", "pct": val}

        if kind == "disk":
            mount = "C:\\" if IS_WINDOWS else "/"
            label = "DISK C:" if IS_WINDOWS else "DISK /"
            val = psutil.disk_usage(mount).percent
            return {"mode": "gauge", "value": f"{val:.0f}%", "sub": label, "pct": val}

        if kind == "gpu":
            if self._gpu_util is not None:
                sub = f"GPU {self._gpu_temp:.0f}°C" if self._gpu_temp is not None else "GPU"
                return {"mode": "gauge", "value": f"{self._gpu_util:.0f}%", "sub": sub, "pct": self._gpu_util}
            return {"mode": "value", "value": "N/A", "sub": "GPU"}

        if kind == "battery":
            bat = psutil.sensors_battery()
            if bat is None:
                return {"mode": "value", "value": "AC", "sub": "DESKTOP"}
            sub = "CHARGING" if bat.power_plugged else "BATTERY"
            return {"mode": "gauge", "value": f"{bat.percent:.0f}%", "sub": sub, "pct": bat.percent}

        if kind == "net_down":
            return {"mode": "value", "number": self._net_down_bps / 1024, "value": self._fmt_speed(self._net_down_bps), "sub": "DOWN/s"}

        if kind == "net_up":
            return {"mode": "value", "number": self._net_up_bps / 1024, "value": self._fmt_speed(self._net_up_bps), "sub": "UP/s"}

        if kind == "note":
            note_text = str(params.get("text") or "NOTE")
            show_count = bool(params.get("counter", True))
            with self._lock:
                cnt = self._note_counts.get(slot_uid, 0)
            if show_count:
                return {"mode": "value", "value": str(cnt), "sub": note_text[:11]}
            return {"mode": "value", "value": note_text[:8], "sub": note_text[8:18]}

        if kind == "audio_meter":
            t = time.monotonic()
            level = audio_peak if audio_peak is not None else (0.18 + 0.12 * abs(math.sin(t * 2.2)))
            bars = [
                max(0.08, min(1.0, level * (0.65 + 0.35 * abs(math.sin(t * 4.5 + i * 0.9)))))
                for i in range(6)
            ]
            return {"mode": "spectrum", "bars": bars, "sub": "AUDIO"}

        if kind == "now_playing":
            np_data = get_now_playing()
            return {
                "mode": "now_playing",
                "pct": np_data.get("progress"),
                "active": bool(np_data.get("active")),
                "title": str(np_data.get("title") or "No Media"),
                "artist": str(np_data.get("artist") or "Play audio"),
                "is_playing": bool(np_data.get("is_playing")),
                "art_bytes": np_data.get("art_bytes"),
            }

        if kind == "python_widget":
            code = str(params.get("code") or "")
            interval = max(2, min(3600, int(params.get("interval_sec") or 5)))
            with self._lock:
                entry = self._py_widget_cache.get(slot_uid)
            need_run = (
                entry is None
                or entry.get("code") != code
                or (time.monotonic() - float(entry.get("ts", 0.0))) >= interval
            )
            if need_run and code.strip():
                self._run_python_widget_async(slot_uid, code)
            if not entry:
                return {"mode": "value", "value": "…", "sub": "PYTHON"}
            if entry.get("pct") is not None:
                return {
                    "mode": "gauge",
                    "value": str(entry.get("value", "--")),
                    "sub": str(entry.get("sub", "")),
                    "pct": float(entry["pct"]),
                    "accent_override": entry.get("accent"),
                }
            return {
                "mode": "value",
                "value": str(entry.get("value", "--")),
                "sub": str(entry.get("sub", "")),
                "accent_override": entry.get("accent"),
            }

        return {"mode": "value", "value": "--", "sub": kind.upper()}

    def _run_python_widget_async(self, slot_uid: str, code: str) -> None:
        with self._lock:
            if slot_uid in self._py_widget_inflight:
                return
            self._py_widget_inflight.add(slot_uid)

        def worker() -> None:
            val_str = "--"
            sub_str = ""
            pct_val: Optional[float] = None
            accent_ov: Optional[str] = None
            try:
                buf = io.StringIO()
                ns: dict[str, Any] = {
                    "__name__": "__akp153_widget__",
                    "httpx": httpx,
                    "psutil": psutil,
                    "datetime": datetime,
                    "json": json,
                    "math": math,
                    "clipboard_get": clipboard_get,
                    "value": None,
                    "subtitle": None,
                    "pct": None,
                    "accent": None,
                }
                with contextlib.redirect_stdout(buf):
                    exec(compile(code, "<akp153:py-widget>", "exec"), ns, ns)
                out_lines = [ln.strip() for ln in buf.getvalue().splitlines() if ln.strip()]
                if ns.get("value") is not None:
                    val_str = str(ns["value"])[:14]
                elif out_lines:
                    val_str = out_lines[0][:14]
                if ns.get("subtitle") is not None:
                    sub_str = str(ns["subtitle"])[:14]
                elif len(out_lines) > 1:
                    sub_str = out_lines[1][:14]
                if ns.get("pct") is not None:
                    pct_val = float(ns["pct"])
                if isinstance(ns.get("accent"), str) and ns["accent"].startswith("#"):
                    accent_ov = ns["accent"]
            except Exception as exc:
                val_str = "ERR"
                sub_str = str(exc)[:14]
            finally:
                with self._lock:
                    self._py_widget_cache[slot_uid] = {
                        "ts": time.monotonic(),
                        "code": code,
                        "value": val_str,
                        "sub": sub_str,
                        "pct": pct_val,
                        "accent": accent_ov,
                    }
                    self._py_widget_inflight.discard(slot_uid)

        threading.Thread(target=worker, daemon=True).start()


def _play_timer_beep() -> None:
    def _beep() -> None:
        try:
            if IS_WINDOWS:
                import winsound

                winsound.MessageBeep(winsound.MB_ICONASTERISK)
                return
            if sys.platform == "darwin":
                mac_snd = Path("/System/Library/Sounds/Glass.aiff")
                if mac_snd.is_file() and shutil.which("afplay"):
                    subprocess.run(["afplay", str(mac_snd)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3.0)
                return
            sound_file = Path("/usr/share/sounds/freedesktop/stereo/complete.oga")
            if sound_file.is_file():
                if shutil.which("paplay"):
                    subprocess.run(["paplay", str(sound_file)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3.0)
                    return
                if shutil.which("pw-play"):
                    subprocess.run(["pw-play", str(sound_file)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3.0)
                    return
            if shutil.which("canberra-gtk-play"):
                subprocess.run(["canberra-gtk-play", "-i", "complete"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3.0)
        except Exception:
            pass

    threading.Thread(target=_beep, daemon=True).start()


def _wmo_condition(code: int) -> str:
    if code == 0:
        return "sun"
    if code in (1, 2, 3, 45, 48):
        return "cloud"
    if code in (51, 53, 55, 61, 63, 65, 80, 81, 82):
        return "rain"
    if code in (71, 73, 75, 77, 85, 86):
        return "snow"
    if code >= 95:
        return "storm"
    return "cloud"


def _resolve_tz_now(tz_str: str) -> datetime.datetime:
    s = tz_str.strip()
    if s.upper().startswith("UTC"):
        rest = s[3:].strip()
        if not rest:
            return datetime.datetime.now(datetime.timezone.utc)
        try:
            hours = float(rest)
            return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=hours)))
        except ValueError:
            pass
    try:
        return datetime.datetime.now(ZoneInfo(s))
    except Exception:
        return datetime.datetime.now(datetime.timezone.utc)
