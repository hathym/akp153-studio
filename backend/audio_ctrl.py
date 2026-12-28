"""Cross-platform Audio Device Switcher, Microphone Mute, Per-App Mixer, and Audio Peak Meter.

- Windows: thread-safe dedicated STA COM worker using `pycaw` / `comtypes`.
- Linux: PipeWire / PulseAudio control via `pactl` (with `wpctl` fallback for mic mute).
- macOS: native `osascript` / `system_profiler` + optional `SwitchAudioSource` (`brew install switchaudio-osx`).
"""

from __future__ import annotations

import json
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Optional, TypeVar

IS_WINDOWS = sys.platform == "win32"
IS_LINUX = sys.platform.startswith("linux")
IS_MACOS = sys.platform == "darwin"

_mac_prev_mic_vol = 75

T = TypeVar("T")

if IS_WINDOWS:
    import ctypes

    import comtypes
    from comtypes import COMMETHOD, GUID, HRESULT, IUnknown

    from .paths import ensure_comtypes_cache_dir

    CLSID_PolicyConfigClient = GUID("{870af99c-171d-4f9e-af0d-e63df40c2bc9}")

    class IPolicyConfig(IUnknown):
        _iid_ = GUID("{f8679f50-850a-41cf-9c72-430f290290c8}")
        _methods_ = [
            COMMETHOD([], HRESULT, "GetMixFormat", (["in"], ctypes.c_wchar_p, "pszDeviceName"), (["out"], ctypes.c_void_p, "ppFormat")),
            COMMETHOD([], HRESULT, "GetDeviceFormat", (["in"], ctypes.c_wchar_p, "pszDeviceName"), (["in"], ctypes.c_int, "bDefault"), (["out"], ctypes.c_void_p, "ppFormat")),
            COMMETHOD([], HRESULT, "ResetDeviceFormat", (["in"], ctypes.c_wchar_p, "pszDeviceName")),
            COMMETHOD([], HRESULT, "SetDeviceFormat", (["in"], ctypes.c_wchar_p, "pszDeviceName"), (["in"], ctypes.c_void_p, "pEndpointFormat"), (["in"], ctypes.c_void_p, "pMixFormat")),
            COMMETHOD([], HRESULT, "GetProcessingPeriod", (["in"], ctypes.c_wchar_p, "pszDeviceName"), (["in"], ctypes.c_int, "bDefault"), (["out"], ctypes.c_void_p, "pmftDefaultPeriod"), (["out"], ctypes.c_void_p, "pmftMinimumPeriod")),
            COMMETHOD([], HRESULT, "SetProcessingPeriod", (["in"], ctypes.c_wchar_p, "pszDeviceName"), (["in"], ctypes.c_void_p, "pmftPeriod")),
            COMMETHOD([], HRESULT, "GetShareMode", (["in"], ctypes.c_wchar_p, "pszDeviceName"), (["out"], ctypes.c_void_p, "pMode")),
            COMMETHOD([], HRESULT, "SetShareMode", (["in"], ctypes.c_wchar_p, "pszDeviceName"), (["in"], ctypes.c_void_p, "pMode")),
            COMMETHOD([], HRESULT, "GetPropertyValue", (["in"], ctypes.c_wchar_p, "pszDeviceName"), (["in"], ctypes.c_void_p, "key"), (["out"], ctypes.c_void_p, "pv")),
            COMMETHOD([], HRESULT, "SetPropertyValue", (["in"], ctypes.c_wchar_p, "pszDeviceName"), (["in"], ctypes.c_void_p, "key"), (["in"], ctypes.c_void_p, "pv")),
            COMMETHOD([], HRESULT, "SetDefaultEndpoint", (["in"], ctypes.c_wchar_p, "pszDeviceName"), (["in"], ctypes.c_int, "eRole")),
            COMMETHOD([], HRESULT, "SetEndpointVisibility", (["in"], ctypes.c_wchar_p, "pszDeviceName"), (["in"], ctypes.c_int, "bVisible")),
        ]

    class _ComWorker:
        """Dedicated single-threaded STA COM apartment for all Windows Core Audio operations."""

        def __init__(self) -> None:
            self._queue: queue.Queue[tuple[Callable[[], Any], queue.Queue[tuple[bool, Any]], float]] = queue.Queue(maxsize=32)
            self._started = False
            self._start_lock = threading.Lock()
            self._cached_meter: Any = None
            self._meter_device_id: str = ""

        def _ensure_started(self) -> None:
            if self._started:
                return
            with self._start_lock:
                if self._started:
                    return
                t = threading.Thread(target=self._loop, name="akp153-com-audio", daemon=True)
                t.start()
                self._started = True

        def _loop(self) -> None:
            ensure_comtypes_cache_dir()
            comtypes.CoInitialize()
            while True:
                fn, reply, deadline = self._queue.get()
                if time.monotonic() > deadline:
                    continue
                try:
                    res = fn()
                    reply.put_nowait((True, res))
                except Exception as exc:
                    try:
                        reply.put_nowait((False, exc))
                    except queue.Full:
                        pass

        def call(self, fn: Callable[[], T], timeout: float = 4.0) -> T:
            self._ensure_started()
            reply: queue.Queue[tuple[bool, Any]] = queue.Queue(maxsize=1)
            deadline = time.monotonic() + timeout
            self._queue.put((fn, reply, deadline), timeout=min(timeout, 0.5))
            ok, payload = reply.get(timeout=timeout)
            if not ok:
                raise payload
            return payload

        def reset_meter(self) -> None:
            self._cached_meter = None
            self._meter_device_id = ""

    _worker = _ComWorker()


# --- Linux & macOS CLI helpers ---

def _run_cmd(args: list[str], timeout: float = 3.0) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout)


def _pactl_default_sink() -> str:
    if not shutil.which("pactl"):
        return ""
    try:
        res = _run_cmd(["pactl", "get-default-sink"])
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
        info = _run_cmd(["pactl", "info"])
        for line in info.stdout.splitlines():
            if line.lower().startswith("default sink:"):
                return line.split(":", 1)[1].strip()
    except Exception:
        pass
    return ""


def _parse_pactl_sinks_text(text: str, default_sink: str) -> list[dict[str, Any]]:
    """Fallback parser for older `pactl list sinks` without `--format=json`."""
    out: list[dict[str, Any]] = []
    cur_name = ""
    cur_desc = ""
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("Sink #"):
            if cur_name:
                out.append({"id": cur_name, "name": cur_desc or cur_name, "is_default": cur_name == default_sink})
            cur_name = ""
            cur_desc = ""
        elif line.startswith("Name:"):
            cur_name = line.split(":", 1)[1].strip()
        elif line.startswith("Description:"):
            cur_desc = line.split(":", 1)[1].strip()
    if cur_name:
        out.append({"id": cur_name, "name": cur_desc or cur_name, "is_default": cur_name == default_sink})
    return out


def _extract_pactl_volume_pct(volume_obj: Any) -> int:
    if isinstance(volume_obj, dict):
        vals: list[int] = []
        for ch in volume_obj.values():
            if isinstance(ch, dict):
                pct_str = str(ch.get("value_percent") or "").strip().rstrip("%")
                if pct_str.isdigit():
                    vals.append(int(pct_str))
        if vals:
            return int(round(sum(vals) / len(vals)))
    return 100


def _parse_pactl_sink_inputs_text(text: str) -> list[dict[str, Any]]:
    """Fallback parser for `pactl list sink-inputs` without `--format=json`."""
    items: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("Sink Input #"):
            if cur is not None:
                items.append(cur)
            idx_str = line.split("#", 1)[1].strip()
            cur = {"index": int(idx_str) if idx_str.isdigit() else -1, "process": "", "volume": 100, "muted": False}
        elif cur is not None:
            if line.startswith("Mute:"):
                cur["muted"] = line.split(":", 1)[1].strip().lower() == "yes"
            elif line.startswith("Volume:"):
                m = re.search(r"(\d+)%", line)
                if m:
                    cur["volume"] = int(m.group(1))
            elif line.startswith("application.process.binary ="):
                cur["process"] = line.split("=", 1)[1].strip().strip('"')
            elif line.startswith("application.name =") and not cur["process"]:
                cur["process"] = line.split("=", 1)[1].strip().strip('"')
    if cur is not None:
        items.append(cur)
    return [i for i in items if i["index"] >= 0 and i["process"]]


def _list_linux_sink_inputs_raw() -> list[dict[str, Any]]:
    if not shutil.which("pactl"):
        return []
    try:
        res = _run_cmd(["pactl", "--format=json", "list", "sink-inputs"])
        if res.returncode == 0 and res.stdout.strip():
            data = json.loads(res.stdout)
            items: list[dict[str, Any]] = []
            for entry in data:
                if not isinstance(entry, dict):
                    continue
                props = entry.get("properties") or {}
                proc = str(props.get("application.process.binary") or props.get("application.name") or "").strip()
                if not proc:
                    continue
                items.append({
                    "index": int(entry.get("index", -1)),
                    "process": proc,
                    "volume": _extract_pactl_volume_pct(entry.get("volume")),
                    "muted": bool(entry.get("mute", False)),
                })
            return [i for i in items if i["index"] >= 0]
    except Exception:
        pass
    try:
        res = _run_cmd(["pactl", "list", "sink-inputs"])
        if res.returncode == 0:
            return _parse_pactl_sink_inputs_text(res.stdout)
    except Exception:
        pass
    return []


def _parse_macos_spaudio_outputs(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Parse output audio devices from `system_profiler SPAudioDataType -json`."""
    out: list[dict[str, Any]] = []
    for section in data.get("SPAudioDataType") or []:
        if not isinstance(section, dict):
            continue
        for item in section.get("_items") or []:
            if not isinstance(item, dict):
                continue
            out_ch = item.get("coreaudio_device_output")
            if not out_ch:
                continue
            name = str(item.get("_name") or "").strip()
            if not name:
                continue
            is_def = str(item.get("coreaudio_default_audio_output_device") or "").lower() == "spaudio_yes"
            out.append({"id": name, "name": name, "is_default": is_def})
    return out


def list_playback_devices() -> list[dict[str, Any]]:
    """Return active audio output devices with id, name, and is_default flag."""
    if IS_WINDOWS:
        def _run() -> list[dict[str, Any]]:
            from pycaw.constants import AudioDeviceState, EDataFlow
            from pycaw.pycaw import AudioUtilities

            default_id = ""
            try:
                speakers = AudioUtilities.GetSpeakers()
                if speakers is not None:
                    default_id = getattr(speakers, "id", "") or ""
            except Exception:
                pass

            devices = AudioUtilities.GetAllDevices(
                data_flow=EDataFlow.eRender.value,
                device_state=AudioDeviceState.Active.value,
            )
            out: list[dict[str, Any]] = []
            for d in devices:
                did = getattr(d, "id", "") or ""
                name = getattr(d, "FriendlyName", "") or did
                if did:
                    out.append({
                        "id": did,
                        "name": name,
                        "is_default": did == default_id,
                    })
            return out

        try:
            return _worker.call(_run)
        except Exception:
            return []

    if IS_LINUX:
        if not shutil.which("pactl"):
            return []
        default_sink = _pactl_default_sink()
        try:
            res = _run_cmd(["pactl", "--format=json", "list", "sinks"])
            if res.returncode == 0 and res.stdout.strip():
                data = json.loads(res.stdout)
                out: list[dict[str, Any]] = []
                for s in data:
                    if not isinstance(s, dict):
                        continue
                    sid = str(s.get("name") or "").strip()
                    desc = str(s.get("description") or sid).strip()
                    if sid:
                        out.append({"id": sid, "name": desc, "is_default": sid == default_sink})
                return out
        except Exception:
            pass
        try:
            res = _run_cmd(["pactl", "list", "sinks"])
            if res.returncode == 0:
                return _parse_pactl_sinks_text(res.stdout, default_sink)
        except Exception:
            pass
        return []

    if IS_MACOS:
        if shutil.which("SwitchAudioSource"):
            try:
                cur_res = _run_cmd(["SwitchAudioSource", "-c", "-t", "output"])
                cur_name = cur_res.stdout.strip() if cur_res.returncode == 0 else ""
                all_res = _run_cmd(["SwitchAudioSource", "-a", "-t", "output"])
                if all_res.returncode == 0:
                    out = []
                    for line in all_res.stdout.splitlines():
                        name = line.strip()
                        if name:
                            out.append({"id": name, "name": name, "is_default": name == cur_name})
                    return out
            except Exception:
                pass
        try:
            res = _run_cmd(["system_profiler", "SPAudioDataType", "-json"], timeout=4.0)
            if res.returncode == 0 and res.stdout.strip():
                data = json.loads(res.stdout)
                return _parse_macos_spaudio_outputs(data)
        except Exception:
            pass
        return []

    return []


def set_default_playback_device(device_id: str) -> str:
    """Switch default playback device (Windows Core Audio, Linux PipeWire/PulseAudio, or macOS SwitchAudioSource)."""
    if IS_WINDOWS:
        def _run() -> str:
            policy = comtypes.CoCreateInstance(
                CLSID_PolicyConfigClient,
                interface=IPolicyConfig,
                clsctx=comtypes.CLSCTX_ALL,
            )
            for role in (0, 1, 2):
                policy.SetDefaultEndpoint(device_id, role)
            _worker.reset_meter()
            return device_id

        _worker.call(_run)
        devs = list_playback_devices()
        matched = next((d["name"] for d in devs if d["id"] == device_id), device_id)
        return f"Audio output -> {matched}"

    if IS_LINUX:
        if not shutil.which("pactl"):
            raise RuntimeError("Install pulseaudio-utils / pipewire-pulse (`pactl`) to switch audio outputs on Linux")
        res = _run_cmd(["pactl", "set-default-sink", device_id])
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip() or f"Failed to switch sink to {device_id}")
        try:
            si = _run_cmd(["pactl", "list", "short", "sink-inputs"])
            if si.returncode == 0:
                for line in si.stdout.splitlines():
                    parts = line.split()
                    if parts and parts[0].isdigit():
                        _run_cmd(["pactl", "move-sink-input", parts[0], device_id])
        except Exception:
            pass
        devs = list_playback_devices()
        matched = next((d["name"] for d in devs if d["id"] == device_id), device_id)
        return f"Audio output -> {matched}"

    if IS_MACOS:
        if not shutil.which("SwitchAudioSource"):
            raise RuntimeError("Install SwitchAudioSource (`brew install switchaudio-osx`) to switch audio outputs on macOS")
        res = _run_cmd(["SwitchAudioSource", "-s", device_id, "-t", "output"])
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip() or f"Failed to switch output to {device_id}")
        return f"Audio output -> {device_id}"

    raise RuntimeError(f"Audio output switching is not supported on {sys.platform}")


def cycle_playback_devices(preferred_ids: list[str] | None = None) -> str:
    """Cycle default playback device among all active outputs or a chosen pair."""
    devs = list_playback_devices()
    if not devs:
        raise RuntimeError("No active playback devices found")
    candidates = [d for d in devs if d["id"] in preferred_ids] if preferred_ids else devs
    if not candidates:
        candidates = devs
    cur_idx = next((i for i, d in enumerate(candidates) if d["is_default"]), -1)
    nxt = candidates[(cur_idx + 1) % len(candidates)]
    return set_default_playback_device(nxt["id"])


def toggle_mic_mute(target: Optional[bool] = None) -> tuple[bool, str]:
    """Toggle (or set) default microphone mute state."""
    if IS_WINDOWS:
        def _run() -> bool:
            from pycaw.pycaw import AudioUtilities

            mic = AudioUtilities.GetMicrophone()
            if mic is None:
                raise RuntimeError("No default Windows microphone found")
            ep = mic.EndpointVolume
            cur = bool(ep.GetMute())
            nxt = (not cur) if target is None else bool(target)
            ep.SetMute(1 if nxt else 0, None)
            return nxt

        muted = _worker.call(_run)
        return (muted, "Mic MUTED" if muted else "Mic LIVE")

    if IS_LINUX:
        if shutil.which("pactl"):
            arg = "toggle" if target is None else ("1" if target else "0")
            res = _run_cmd(["pactl", "set-source-mute", "@DEFAULT_SOURCE@", arg])
            if res.returncode != 0:
                raise RuntimeError(res.stderr.strip() or "Failed to toggle microphone mute via pactl")
            state = _run_cmd(["pactl", "get-source-mute", "@DEFAULT_SOURCE@"])
            muted = "yes" in state.stdout.lower()
            return (muted, "Mic MUTED" if muted else "Mic LIVE")
        if shutil.which("wpctl"):
            arg = "toggle" if target is None else ("1" if target else "0")
            res = _run_cmd(["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", arg])
            if res.returncode != 0:
                raise RuntimeError(res.stderr.strip() or "Failed to toggle microphone mute via wpctl")
            state = _run_cmd(["wpctl", "get-volume", "@DEFAULT_AUDIO_SOURCE@"])
            muted = "MUTED" in state.stdout.upper()
            return (muted, "Mic MUTED" if muted else "Mic LIVE")
        raise RuntimeError("Install `pactl` (pulseaudio-utils/pipewire-pulse) or `wpctl` (wireplumber) for mic mute")

    if IS_MACOS:
        global _mac_prev_mic_vol
        cur_res = _run_cmd(["osascript", "-e", "input volume of (get volume settings)"])
        cur_str = cur_res.stdout.strip()
        if not cur_str.isdigit():
            raise RuntimeError("No adjustable macOS microphone input found")
        cur_vol = int(cur_str)
        cur_muted = cur_vol == 0
        nxt_muted = (not cur_muted) if target is None else bool(target)
        if nxt_muted:
            if cur_vol > 0:
                _mac_prev_mic_vol = cur_vol
            _run_cmd(["osascript", "-e", "set volume input volume 0"])
            return (True, "Mic MUTED")
        restore = max(20, min(100, _mac_prev_mic_vol or 75))
        _run_cmd(["osascript", "-e", f"set volume input volume {restore}"])
        return (False, "Mic LIVE")

    raise RuntimeError(f"Microphone mute is not supported on {sys.platform}")


def get_master_audio_peak() -> Optional[float]:
    """Return current master audio output peak [0.0..1.0], or None if unavailable."""
    if IS_WINDOWS:
        def _run() -> Optional[float]:
            from pycaw.pycaw import AudioUtilities, IAudioMeterInformation

            if _worker._cached_meter is None:
                speakers = AudioUtilities.GetSpeakers()
                if speakers is None:
                    return None
                raw_iface = speakers._dev.Activate(IAudioMeterInformation._iid_, comtypes.CLSCTX_ALL, None)
                _worker._cached_meter = raw_iface.QueryInterface(IAudioMeterInformation)
                _worker._meter_device_id = getattr(speakers, "id", "") or ""
            try:
                return float(_worker._cached_meter.GetPeakValue())
            except Exception:
                _worker.reset_meter()
                return None

        try:
            return _worker.call(_run, timeout=0.5)
        except Exception:
            return None

    return None


def list_audio_sessions() -> list[dict[str, Any]]:
    """Return currently active per-app audio sessions (process, volume %, muted)."""
    if IS_WINDOWS:
        def _run() -> list[dict[str, Any]]:
            from pycaw.pycaw import AudioUtilities

            sessions = AudioUtilities.GetAllSessions()
            by_proc: dict[str, dict[str, Any]] = {}
            for s in sessions:
                proc = getattr(s, "Process", None)
                if proc is None:
                    continue
                try:
                    name = proc.name()
                    vol_iface = s.SimpleAudioVolume
                    vol = int(round(float(vol_iface.GetMasterVolume()) * 100))
                    muted = bool(vol_iface.GetMute())
                    key = name.lower()
                    if key not in by_proc:
                        by_proc[key] = {"process": name, "volume": vol, "muted": muted}
                except Exception:
                    continue
            return sorted(by_proc.values(), key=lambda x: x["process"].lower())

        try:
            return _worker.call(_run)
        except Exception:
            return []

    if IS_LINUX:
        by_proc: dict[str, dict[str, Any]] = {}
        for item in _list_linux_sink_inputs_raw():
            key = item["process"].lower()
            if key not in by_proc:
                by_proc[key] = {
                    "process": item["process"],
                    "volume": item["volume"],
                    "muted": item["muted"],
                }
        return sorted(by_proc.values(), key=lambda x: x["process"].lower())

    return []


def control_app_volume(
    process_name: str,
    mode: str = "mute",
    step: int = 10,
    value: int = 50,
) -> str:
    """Mute or adjust volume for a specific application process."""
    target = process_name.strip().lower()
    if not target:
        raise ValueError("Specify an application process name (e.g. spotify, firefox, discord)")

    if IS_WINDOWS:
        def _run() -> str:
            from pycaw.pycaw import AudioUtilities

            sessions = AudioUtilities.GetAllSessions()
            matched = []
            for s in sessions:
                proc = getattr(s, "Process", None)
                if proc is None:
                    continue
                try:
                    pname = proc.name().lower()
                    if pname == target or target in pname:
                        matched.append((proc.name(), s.SimpleAudioVolume))
                except Exception:
                    continue

            if not matched:
                raise RuntimeError(f"No active audio session found for '{process_name}'")

            m = mode.strip().lower()
            display = matched[0][0]
            if m == "mute":
                cur = bool(matched[0][1].GetMute())
                nxt = not cur
                for _, sv in matched:
                    sv.SetMute(1 if nxt else 0, None)
                return f"{display}: {'MUTED' if nxt else 'UNMUTED'}"

            cur_pct = int(round(float(matched[0][1].GetMasterVolume()) * 100))
            if m == "up":
                nxt_pct = min(100, cur_pct + max(1, int(step)))
            elif m == "down":
                nxt_pct = max(0, cur_pct - max(1, int(step)))
            else:
                nxt_pct = max(0, min(100, int(value)))

            for _, sv in matched:
                sv.SetMasterVolume(nxt_pct / 100.0, None)
            return f"{display} volume -> {nxt_pct}%"

        return _worker.call(_run)

    if IS_LINUX:
        if not shutil.which("pactl"):
            raise RuntimeError("Install `pactl` (pulseaudio-utils/pipewire-pulse) for per-app volume control")
        target_base = target[:-4] if target.endswith(".exe") else target
        raw = _list_linux_sink_inputs_raw()
        matched = [
            it for it in raw
            if target == it["process"].lower()
            or target in it["process"].lower()
            or (target_base and target_base in it["process"].lower())
        ]
        if not matched:
            raise RuntimeError(f"No active audio session found for '{process_name}'")

        m = mode.strip().lower()
        display = matched[0]["process"]
        if m == "mute":
            nxt = not bool(matched[0]["muted"])
            for it in matched:
                _run_cmd(["pactl", "set-sink-input-mute", str(it["index"]), "1" if nxt else "0"])
            return f"{display}: {'MUTED' if nxt else 'UNMUTED'}"

        cur_pct = int(matched[0]["volume"])
        if m == "up":
            nxt_pct = min(150, cur_pct + max(1, int(step)))
        elif m == "down":
            nxt_pct = max(0, cur_pct - max(1, int(step)))
        else:
            nxt_pct = max(0, min(150, int(value)))

        for it in matched:
            _run_cmd(["pactl", "set-sink-input-volume", str(it["index"]), f"{nxt_pct}%"])
        return f"{display} volume -> {nxt_pct}%"

    if IS_MACOS:
        raise RuntimeError("macOS CoreAudio does not expose native per-app volume control (use Master Volume or OBS audio mute)")

    raise RuntimeError(f"Per-app volume control is not supported on {sys.platform}")


def audio_status(kind: str) -> Optional[float]:
    """Read output volume or mute state without changing the device."""
    mic = kind == "mic_mute"
    volume = kind == "volume"
    if IS_WINDOWS:
        def read():
            from pycaw.pycaw import AudioUtilities
            device = AudioUtilities.GetMicrophone() if mic else AudioUtilities.GetSpeakers()
            if device is None:
                return None
            ep = device.EndpointVolume
            return ep.GetMasterVolumeLevelScalar() * 100 if volume else bool(ep.GetMute())
        return _worker.call(read)
    if IS_MACOS:
        field = "input volume" if mic else ("output volume" if volume else "output muted")
        result = _run_cmd(["osascript", "-e", field + " of (get volume settings)"])
        value = result.stdout.strip()
        if result.returncode == 0:
            return float(value) == 0 if mic else (float(value) if volume else value == "true")
    if IS_LINUX:
        if shutil.which("wpctl"):
            result = _run_cmd(["wpctl", "get-volume", "@DEFAULT_AUDIO_SOURCE@" if mic else "@DEFAULT_AUDIO_SINK@"])
            if result.returncode == 0:
                return float(result.stdout.split()[1]) * 100 if volume else "[MUTED]" in result.stdout
        if shutil.which("pactl"):
            import os
            cmd = "get-source-mute" if mic else ("get-sink-volume" if volume else "get-sink-mute")
            result = subprocess.run(["pactl", cmd, "@DEFAULT_SOURCE@" if mic else "@DEFAULT_SINK@"],
                                    capture_output=True, text=True, timeout=2, env={**os.environ, "LC_ALL": "C"})
            if result.returncode == 0:
                return float(result.stdout.split("%")[0].split()[-1]) if volume else "yes" in result.stdout
    return None
