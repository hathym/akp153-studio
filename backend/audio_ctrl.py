"""Native Windows Audio Device Switcher, Microphone Mute, and Audio Peak Meter via dedicated STA COM worker.

All COM calls execute on a single persistent STA thread so `CoInitialize()` runs once and COM
pointers are always created and released on the same apartment thread — preventing `comtypes`
access violations on garbage collection.
"""

from __future__ import annotations

import ctypes
import queue
import threading
from typing import Any, Callable, Optional, TypeVar

import comtypes
from comtypes import COMMETHOD, GUID, HRESULT, IUnknown

T = TypeVar("T")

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
        self._queue: queue.Queue[tuple[Callable[[], Any], queue.Queue[tuple[bool, Any]]]] = queue.Queue()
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
        comtypes.CoInitialize()
        while True:
            fn, reply = self._queue.get()
            try:
                res = fn()
                reply.put((True, res))
            except Exception as exc:
                reply.put((False, exc))

    def call(self, fn: Callable[[], T], timeout: float = 4.0) -> T:
        self._ensure_started()
        reply: queue.Queue[tuple[bool, Any]] = queue.Queue(maxsize=1)
        self._queue.put((fn, reply))
        ok, payload = reply.get(timeout=timeout)
        if not ok:
            raise payload
        return payload

    def reset_meter(self) -> None:
        self._cached_meter = None
        self._meter_device_id = ""


_worker = _ComWorker()


def list_playback_devices() -> list[dict[str, Any]]:
    """Return active Windows audio output devices with id, name, and is_default flag."""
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


def set_default_playback_device(device_id: str) -> str:
    """Switch Windows default playback device across Console, Multimedia, and Communications roles."""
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


def cycle_playback_devices(preferred_ids: list[str] | None = None) -> str:
    """Cycle default playback device among all active outputs or a chosen pair."""
    devs = list_playback_devices()
    if not devs:
        raise RuntimeError("No active Windows playback devices found")
    candidates = [d for d in devs if d["id"] in preferred_ids] if preferred_ids else devs
    if not candidates:
        candidates = devs
    cur_idx = next((i for i, d in enumerate(candidates) if d["is_default"]), -1)
    nxt = candidates[(cur_idx + 1) % len(candidates)]
    return set_default_playback_device(nxt["id"])


def toggle_mic_mute(target: Optional[bool] = None) -> tuple[bool, str]:
    """Toggle (or set) Windows default microphone mute state."""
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


def get_master_audio_peak() -> Optional[float]:
    """Return current Windows master audio output peak [0.0..1.0], or None if unavailable."""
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


def list_audio_sessions() -> list[dict[str, Any]]:
    """Return currently active Windows per-app audio sessions (name, volume %, muted)."""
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


def control_app_volume(
    process_name: str,
    mode: str = "mute",
    step: int = 10,
    value: int = 50,
) -> str:
    """Mute or adjust volume for a specific Windows process (e.g. spotify.exe, discord.exe)."""
    target = process_name.strip().lower()
    if not target:
        raise ValueError("Specify an application process name (e.g. spotify.exe)")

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
