"""Native Windows action executors for AKP153 Studio."""

from __future__ import annotations

import contextlib
import ctypes
import ctypes.wintypes as w
import io
import json
import os
import random
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import Any, Callable

import httpx
import psutil

from .audio_ctrl import (
    control_app_volume,
    cycle_playback_devices,
    set_default_playback_device,
    toggle_mic_mute,
)
from .llm_ctrl import ask_ai_simple, run_ai_prompt_action
from .obs_ctrl import execute_obs_action
from .window_ctrl import clipboard_get, clipboard_set, execute_window_action

# --- Win32 SendInput structs for keyboard & mouse ---
INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_ABSOLUTE = 0x8000

WM_CLOSE = 0x0010


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", w.WORD),
        ("wScan", w.WORD),
        ("dwFlags", w.DWORD),
        ("time", w.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", w.LONG),
        ("dy", w.LONG),
        ("mouseData", w.DWORD),
        ("dwFlags", w.DWORD),
        ("time", w.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", w.DWORD), ("wParamL", w.WORD), ("wParamH", w.WORD)]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT), ("hi", _HARDWAREINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", w.DWORD), ("ii", _INPUT_UNION)]


_user32 = ctypes.WinDLL("user32", use_last_error=True)
_winmm = ctypes.WinDLL("winmm", use_last_error=True)
_powrprof = ctypes.WinDLL("PowrProf", use_last_error=True)
_user32.SendInput.argtypes = [w.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
_user32.SendInput.restype = w.UINT
_user32.GetForegroundWindow.restype = w.HWND
_user32.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
_user32.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
_user32.GetSystemMetrics.argtypes = [ctypes.c_int]
_winmm.mciSendStringW.argtypes = [w.LPCWSTR, w.LPWSTR, w.UINT, w.HWND]

VK_MAP: dict[str, int] = {
    "ctrl": 0x11, "control": 0x11, "lctrl": 0xA2, "rctrl": 0xA3,
    "shift": 0x10, "lshift": 0xA0, "rshift": 0xA1,
    "alt": 0x12, "lalt": 0xA4, "ralt": 0xA5,
    "win": 0x5B, "meta": 0x5B, "super": 0x5B, "cmd": 0x5B, "lwin": 0x5B, "rwin": 0x5C,
    "enter": 0x0D, "return": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B,
    "space": 0x20, "backspace": 0x08, "back": 0x08, "delete": 0x2E, "del": 0x2E, "insert": 0x2D, "ins": 0x2D,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "home": 0x24, "end": 0x23, "pageup": 0x21, "pgup": 0x21, "pagedown": 0x22, "pgdn": 0x22,
    "printscreen": 0x2C, "prtsc": 0x2C, "pause": 0x13, "capslock": 0x14,
    "vol_mute": 0xAD, "vol_down": 0xAE, "vol_up": 0xAF,
    "media_next": 0xB0, "media_prev": 0xB1, "media_stop": 0xB2, "media_play_pause": 0xB3,
    "-": 0xBD, "=": 0xBB, "[": 0xDB, "]": 0xDD, "\\": 0xDC, ";": 0xBA, "'": 0xDE,
    ",": 0xBC, ".": 0xBE, "/": 0xBF, "`": 0xC0,
}
for _i in range(1, 25):
    VK_MAP[f"f{_i}"] = 0x6F + _i
for _c in "abcdefghijklmnopqrstuvwxyz":
    VK_MAP[_c] = ord(_c.upper())
for _d in "0123456789":
    VK_MAP[_d] = ord(_d)

EXTENDED_VKS = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E, 0x5B, 0x5C, 0xA3, 0xA5}

MEDIA_COMMANDS = {
    "play_pause": 0xB3,
    "next": 0xB0,
    "prev": 0xB1,
    "stop": 0xB2,
    "vol_up": 0xAF,
    "vol_down": 0xAE,
    "vol_mute": 0xAD,
}

# Soundboard active MCI aliases
_sound_lock = threading.Lock()
_active_sound_aliases: list[str] = []


def _send_vk(vk: int, key_up: bool = False) -> None:
    flags = KEYEVENTF_KEYUP if key_up else 0
    if vk in EXTENDED_VKS:
        flags |= KEYEVENTF_EXTENDEDKEY
    inp = _INPUT(type=INPUT_KEYBOARD, ii=_INPUT_UNION(ki=_KEYBDINPUT(wVk=vk, wScan=0, dwFlags=flags, time=0, dwExtraInfo=0)))
    _user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))


def _parse_hotkey_vks(combo: str) -> list[int]:
    parts = [p.strip().lower() for p in combo.replace("-", "+").split("+") if p.strip()]
    vks = []
    for p in parts:
        vk = VK_MAP.get(p)
        if vk is None:
            raise ValueError(f"Unknown key name: '{p}'")
        vks.append(vk)
    return vks


def send_hotkey_down(combo: str) -> list[int]:
    vks = _parse_hotkey_vks(combo)
    for vk in vks:
        _send_vk(vk, key_up=False)
        time.sleep(0.008)
    return vks


def send_hotkey_up(vks: list[int]) -> None:
    for vk in reversed(vks):
        _send_vk(vk, key_up=True)
        time.sleep(0.008)


def send_hotkey(combo: str) -> str:
    vks = _parse_hotkey_vks(combo)
    if not vks:
        return "Empty hotkey"
    for vk in vks:
        _send_vk(vk, key_up=False)
        time.sleep(0.012)
    for vk in reversed(vks):
        _send_vk(vk, key_up=True)
        time.sleep(0.012)
    return f"Sent hotkey: {combo}"


def _send_mouse(flags: int, dx: int = 0, dy: int = 0, mouse_data: int = 0) -> None:
    inp = _INPUT(
        type=INPUT_MOUSE,
        ii=_INPUT_UNION(mi=_MOUSEINPUT(dx=dx, dy=dy, mouseData=mouse_data, dwFlags=flags, time=0, dwExtraInfo=0)),
    )
    _user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))


def execute_mouse_action(params: dict[str, Any]) -> str:
    event = str(params.get("event") or "left_click").strip().lower()
    if event == "move" or (params.get("move_first") and params.get("x") is not None):
        sw = max(1, _user32.GetSystemMetrics(0) - 1)
        sh = max(1, _user32.GetSystemMetrics(1) - 1)
        x = int(params.get("x") or 0)
        y = int(params.get("y") or 0)
        abs_x = int(x * 65535 / sw)
        abs_y = int(y * 65535 / sh)
        _send_mouse(MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE, abs_x, abs_y)
        if event == "move":
            return f"Moved cursor -> ({x}, {y})"
        time.sleep(0.015)

    if event == "left_click":
        _send_mouse(MOUSEEVENTF_LEFTDOWN)
        time.sleep(0.015)
        _send_mouse(MOUSEEVENTF_LEFTUP)
        return "Mouse Left Click"
    if event == "double_click":
        for _ in range(2):
            _send_mouse(MOUSEEVENTF_LEFTDOWN)
            time.sleep(0.012)
            _send_mouse(MOUSEEVENTF_LEFTUP)
            time.sleep(0.03)
        return "Mouse Double Click"
    if event == "right_click":
        _send_mouse(MOUSEEVENTF_RIGHTDOWN)
        time.sleep(0.015)
        _send_mouse(MOUSEEVENTF_RIGHTUP)
        return "Mouse Right Click"
    if event == "middle_click":
        _send_mouse(MOUSEEVENTF_MIDDLEDOWN)
        time.sleep(0.015)
        _send_mouse(MOUSEEVENTF_MIDDLEUP)
        return "Mouse Middle Click"
    if event == "scroll_up":
        amt = max(1, int(params.get("amount") or 3))
        _send_mouse(MOUSEEVENTF_WHEEL, mouse_data=120 * amt)
        return f"Mouse Scroll Up ({amt})"
    if event == "scroll_down":
        amt = max(1, int(params.get("amount") or 3))
        _send_mouse(MOUSEEVENTF_WHEEL, mouse_data=(-120 * amt) & 0xFFFFFFFF)
        return f"Mouse Scroll Down ({amt})"
    raise ValueError(f"Unknown mouse event: {event}")


def execute_system_action(params: dict[str, Any]) -> str:
    cmd = str(params.get("command") or "lock_screen").strip().lower()
    if cmd == "lock_screen":
        _user32.LockWorkStation()
        return "Locked Windows session"
    if cmd == "sleep_pc":
        _powrprof.SetSuspendState(0, 0, 0)
        return "Put PC to sleep"
    if cmd == "show_desktop":
        return send_hotkey("Win+D")
    if cmd == "screenshot":
        return send_hotkey("Win+Shift+S")
    if cmd == "task_manager":
        subprocess.Popen(["taskmgr.exe"])
        return "Opened Task Manager"
    if cmd == "close_active_app":
        hwnd = _user32.GetForegroundWindow()
        if hwnd:
            _user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
            return "Closed active window"
        return "No active window"
    if cmd == "switch_display":
        return send_hotkey("Win+P")
    if cmd == "dnd_notifications":
        return send_hotkey("Win+N")
    if cmd in ("screen_bright_up", "screen_bright_down"):
        delta = 10 if cmd == "screen_bright_up" else -10
        ps = (
            "$b = (Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightness).CurrentBrightness; "
            f"$n = [Math]::Max(0, [Math]::Min(100, $b + ({delta}))); "
            "(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1, $n); "
            "Write-Output $n"
        )
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        out = proc.stdout.strip()
        return f"Screen brightness -> {out}%" if out else "Adjusted screen brightness"
    raise ValueError(f"Unknown system command: {cmd}")


def type_unicode_text(text: str) -> str:
    if not text:
        return "Empty text"
    events = []
    for ch in text:
        if ch == "\n":
            events.append(_INPUT(type=INPUT_KEYBOARD, ii=_INPUT_UNION(ki=_KEYBDINPUT(wVk=0x0D, wScan=0, dwFlags=0, time=0, dwExtraInfo=0))))
            events.append(_INPUT(type=INPUT_KEYBOARD, ii=_INPUT_UNION(ki=_KEYBDINPUT(wVk=0x0D, wScan=0, dwFlags=KEYEVENTF_KEYUP, time=0, dwExtraInfo=0))))
            continue
        code = ord(ch)
        events.append(_INPUT(type=INPUT_KEYBOARD, ii=_INPUT_UNION(ki=_KEYBDINPUT(wVk=0, wScan=code, dwFlags=KEYEVENTF_UNICODE, time=0, dwExtraInfo=0))))
        events.append(_INPUT(type=INPUT_KEYBOARD, ii=_INPUT_UNION(ki=_KEYBDINPUT(wVk=0, wScan=code, dwFlags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, time=0, dwExtraInfo=0))))
    arr = (_INPUT * len(events))(*events)
    _user32.SendInput(len(events), arr, ctypes.sizeof(_INPUT))
    return f"Typed {len(text)} characters"


def stop_all_sounds() -> str:
    with _sound_lock:
        aliases = list(_active_sound_aliases)
        _active_sound_aliases.clear()
    for alias in aliases:
        _winmm.mciSendStringW(f"stop {alias}", None, 0, None)
        _winmm.mciSendStringW(f"close {alias}", None, 0, None)
    return f"Stopped {len(aliases)} audio clip(s)"


def play_sound_file(path_str: str, *, volume: int = 100, overlap: bool = True) -> str:
    if not overlap:
        stop_all_sounds()
    p = Path(path_str).expanduser()
    if not p.is_file():
        raise FileNotFoundError(f"Audio file not found: {p}")
    alias = f"akp_snd_{int(time.time() * 1000) % 1000000}"
    _winmm.mciSendStringW(f'open "{p}" alias {alias}', None, 0, None)
    vol_mci = max(0, min(1000, int(volume) * 10))
    _winmm.mciSendStringW(f"setaudio {alias} volume to {vol_mci}", None, 0, None)
    _winmm.mciSendStringW(f"play {alias}", None, 0, None)
    with _sound_lock:
        _active_sound_aliases.append(alias)
        if len(_active_sound_aliases) > 24:
            old = _active_sound_aliases.pop(0)
            _winmm.mciSendStringW(f"close {old}", None, 0, None)
    return f"Playing audio: {p.name} ({volume}%)"


def get_foreground_process_name() -> str:
    try:
        hwnd = _user32.GetForegroundWindow()
        if not hwnd:
            return ""
        pid = w.DWORD(0)
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value <= 0:
            return ""
        return psutil.Process(pid.value).name().lower()
    except Exception:
        return ""


def execute_action(
    action: dict[str, Any],
    *,
    engine: Any,
    slot_key: int,
    toggled: bool = False,
    is_long: bool = False,
    log_fn: Callable[[str, str], None] | None = None,
) -> str:
    """Execute one action dict and return a short human-readable result summary."""
    atype = (action.get("type") or "none").strip().lower()
    params = action.get("params") or {}

    if atype == "none":
        return "No action configured"

    if atype == "python":
        mode = params.get("mode", "inline")
        if mode == "file":
            script_path = Path(params.get("file", "")).expanduser()
            if not script_path.is_file():
                raise FileNotFoundError(f"Python file not found: {script_path}")
            args_str = params.get("args", "")
            cmd = [sys.executable, str(script_path)] + (args_str.split() if args_str else [])
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            out = (proc.stdout or proc.stderr or f"Exited with code {proc.returncode}").strip()
            return out[:400]
        code = params.get("code", "")
        if not code.strip():
            return "Empty Python code"
        buf = io.StringIO()
        ns: dict[str, Any] = {
            "__name__": "__akp153__",
            "slot": slot_key,
            "toggled": toggled,
            "httpx": httpx,
            "psutil": psutil,
            "set_brightness": engine.set_brightness,
            "set_tile_text": lambda title, subtitle="": engine.update_slot_text_live(slot_key, title, subtitle),
            "set_tile_color": lambda bg, accent=None, bg2=None, fg=None: engine.update_slot_style_live(
                slot_key, bg=bg, accent=accent, bg2=bg2, fg=fg
            ),
            "set_tile_icon": lambda icon: engine.update_slot_style_live(slot_key, icon=icon, image="", emoji=""),
            "set_tile_emoji": lambda emoji: engine.update_slot_style_live(slot_key, emoji=emoji, image=""),
            "switch_profile": engine.switch_profile,
            "goto_page": engine.set_page,
            "enter_folder": engine.enter_folder,
            "exit_folder": engine.exit_folder,
            "clipboard_get": clipboard_get,
            "clipboard_set": clipboard_set,
            "toast": engine.push_toast,
            "ask_ai": lambda prompt, system="", model="": ask_ai_simple(
                engine.config.get("llm") or {}, prompt, system=system, model=model
            ),
        }
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            exec(compile(code, f"<akp153:slot-{slot_key}>", "exec"), ns, ns)
        out = buf.getvalue().strip()
        return out[:400] if out else "Python executed cleanly"

    if atype == "shell":
        cmd = (params.get("command") or "").strip()
        if not cmd:
            return "Empty command"
        shell_kind = params.get("shell", "powershell")
        full_cmd = ["cmd.exe", "/c", cmd] if shell_kind == "cmd" else ["powershell.exe", "-NoProfile", "-Command", cmd]
        if params.get("detached"):
            subprocess.Popen(full_cmd, creationflags=subprocess.CREATE_NO_WINDOW)
            return f"Launched command: {cmd[:80]}"
        proc = subprocess.run(full_cmd, capture_output=True, text=True, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
        out = (proc.stdout or proc.stderr or f"Exit {proc.returncode}").strip()
        return out[:400]

    if atype == "hotkey":
        return send_hotkey(params.get("keys", ""))

    if atype == "text":
        return type_unicode_text(params.get("text", ""))

    if atype == "mouse":
        return execute_mouse_action(params)

    if atype == "system":
        return execute_system_action(params)

    if atype == "window":
        return execute_window_action(str(params.get("command") or "always_on_top"))

    if atype == "app_volume":
        return control_app_volume(
            str(params.get("process") or ""),
            mode=str(params.get("mode") or "mute"),
            step=int(params.get("step") or 10),
            value=int(params.get("value") if params.get("value") is not None else 50),
        )

    if atype == "open_app":
        target = (params.get("target") or "").strip()
        args = (params.get("args") or "").strip()
        if not target:
            return "No target specified"
        if args:
            subprocess.Popen(f'"{target}" {args}', shell=True)
        else:
            try:
                os.startfile(target)  # type: ignore[attr-defined]
            except OSError:
                subprocess.Popen(target, shell=True)
        return f"Opened: {target}"

    if atype == "open_url":
        url = (params.get("url") or "").strip()
        if not url:
            return "Empty URL"
        if "://" not in url:
            url = "https://" + url
        webbrowser.open(url)
        return f"Opened URL: {url}"

    if atype == "media":
        cmd = (params.get("command") or "play_pause").strip().lower()
        vk = MEDIA_COMMANDS.get(cmd)
        if vk is None:
            raise ValueError(f"Unknown media command: {cmd}")
        _send_vk(vk, key_up=False)
        time.sleep(0.02)
        _send_vk(vk, key_up=True)
        return f"Media: {cmd}"

    if atype == "audio_device":
        mode = str(params.get("mode") or "cycle").strip().lower()
        if mode == "mic_mute":
            _muted, msg = toggle_mic_mute()
            return msg
        if mode == "switch":
            did = str(params.get("device_id") or "").strip()
            if not did:
                raise ValueError("Select a playback device")
            return set_default_playback_device(did)
        pair = [x for x in [params.get("device_a"), params.get("device_b")] if x]
        return cycle_playback_devices(pair if len(pair) >= 2 else None)

    if atype == "sound":
        mode = str(params.get("mode") or "play").strip().lower()
        if mode == "stop_all":
            return stop_all_sounds()
        return play_sound_file(
            params.get("file", ""),
            volume=int(params.get("volume") if params.get("volume") is not None else 100),
            overlap=bool(params.get("overlap", True)),
        )

    if atype == "obs":
        obs_cfg = engine.config.get("obs") or {}
        return execute_obs_action(obs_cfg, params, tally_monitor=engine.obs_tally)

    if atype == "ai_prompt":
        llm_cfg = engine.config.get("llm") or {}
        return run_ai_prompt_action(
            llm_cfg,
            params,
            send_hotkey_fn=send_hotkey,
            type_text_fn=type_unicode_text,
            engine=engine,
            slot_key=slot_key,
        )

    if atype == "http":
        method = (params.get("method") or "GET").upper()
        url = (params.get("url") or "").strip()
        if not url:
            return "Empty HTTP URL"
        headers = params.get("headers") or {}
        if isinstance(headers, str):
            headers = json.loads(headers) if headers.strip() else {}
        body = params.get("body") or ""
        req_kwargs: dict[str, Any] = {"headers": headers, "timeout": 10.0}
        if method in ("POST", "PUT", "PATCH") and body:
            try:
                req_kwargs["json"] = json.loads(body)
            except json.JSONDecodeError:
                req_kwargs["content"] = body
        resp = httpx.request(method, url, **req_kwargs)
        snippet = resp.text.strip().replace("\n", " ")[:180]
        return f"HTTP {resp.status_code}: {snippet}"

    if atype == "udp":
        host = str(params.get("host") or "127.0.0.1").strip() or "127.0.0.1"
        port = int(params.get("port") or 9000)
        payload_str = str(params.get("payload") or "")
        encoding = str(params.get("encoding") or "utf8").lower()
        data = bytes.fromhex(payload_str.replace(" ", "")) if encoding == "hex" else payload_str.encode("utf-8")
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.sendto(data, (host, port))
        return f"UDP sent {len(data)}B -> {host}:{port}"

    if atype == "multi":
        steps = params.get("steps") or []
        if not steps:
            return "Empty multi-action"
        mode = str(params.get("mode") or "sequence").strip().lower()
        if mode == "cycle":
            idx = engine.next_cycle_index(slot_key, len(steps))
            res = execute_action(steps[idx], engine=engine, slot_key=slot_key, toggled=toggled, log_fn=log_fn)
            return f"Cycle #{idx + 1}/{len(steps)}: {res}"
        if mode == "random":
            idx = random.randrange(len(steps))
            res = execute_action(steps[idx], engine=engine, slot_key=slot_key, toggled=toggled, log_fn=log_fn)
            return f"Random #{idx + 1}: {res}"
        results = []
        for idx, step in enumerate(steps):
            res = execute_action(step, engine=engine, slot_key=slot_key, toggled=toggled, log_fn=log_fn)
            results.append(f"#{idx + 1} {res}")
            delay_ms = int(step.get("delay_ms") or 0)
            if delay_ms > 0:
                time.sleep(delay_ms / 1000.0)
        return " | ".join(results)

    if atype == "folder":
        engine.enter_folder(slot_key)
        return "Opened folder"

    if atype == "folder_back":
        engine.exit_folder()
        return "Exited folder"

    if atype == "page":
        mode = params.get("mode", "next")
        if mode == "next":
            idx = engine.next_page()
            return f"Switched to page {idx + 1}"
        if mode == "prev":
            idx = engine.prev_page()
            return f"Switched to page {idx + 1}"
        idx = int(params.get("page_index", 0))
        engine.set_page(idx)
        return f"Switched to page {idx + 1}"

    if atype == "profile":
        pid = params.get("profile_id", "")
        if pid:
            engine.switch_profile(pid)
            return f"Switched profile -> {pid}"
        return "No profile selected"

    if atype == "brightness":
        mode = params.get("mode", "set")
        step = int(params.get("step", 20))
        cur = engine.config.get("brightness", 80)
        if mode == "up":
            val = min(100, cur + step)
        elif mode == "down":
            val = max(5, cur - step)
        else:
            val = max(0, min(100, int(params.get("value", 80))))
        engine.set_brightness(val)
        return f"Brightness -> {val}%"

    if atype == "sleep":
        asleep = engine.toggle_sleep()
        return "Deck asleep" if asleep else "Deck awake"

    if atype == "widget":
        kind = str(params.get("kind") or "clock")
        slot_uid = engine.slot_uid(slot_key)
        msg = engine.widgets.handle_widget_press(kind, slot_uid, params, is_long=is_long)
        engine.render_slot(slot_key)
        return msg

    raise ValueError(f"Unknown action type: {atype}")
