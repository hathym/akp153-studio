"""Cross-platform action executors for AKP153 Studio (Windows, Linux & macOS)."""

from __future__ import annotations

import contextlib
import io
import json
import os
import random
import re
import shlex
import shutil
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

from . import automation
from .audio_ctrl import (
    control_app_volume,
    cycle_playback_devices,
    set_default_playback_device,
    toggle_mic_mute,
)
from .llm_ctrl import ask_ai_simple, run_ai_prompt_action
from .obs_ctrl import execute_obs_action
from .paths import get_launch_executable, is_frozen
from .window_ctrl import clipboard_get, clipboard_set, execute_window_action

IS_WINDOWS = sys.platform == "win32"
IS_LINUX = sys.platform.startswith("linux")
IS_MACOS = sys.platform == "darwin"
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if IS_WINDOWS else 0


# --- Windows Win32 SendInput structs & DLL bindings ---
if IS_WINDOWS:
    import ctypes
    import ctypes.wintypes as w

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


# --- macOS CoreGraphics (Quartz) keyboard & mouse injection ---
if IS_MACOS:
    import ctypes

    _cg = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
    _cf_act = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")

    class _CGPoint(ctypes.Structure):
        _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]

    _kCGHIDEventTap = 0
    _kCGEventLeftMouseDown = 1
    _kCGEventLeftMouseUp = 2
    _kCGEventRightMouseDown = 3
    _kCGEventRightMouseUp = 4
    _kCGEventMouseMoved = 5
    _kCGEventOtherMouseDown = 25
    _kCGEventOtherMouseUp = 26
    _kCGMouseButtonLeft = 0
    _kCGMouseButtonRight = 1
    _kCGMouseButtonCenter = 2
    _kCGMouseEventClickState = 1
    _kCGScrollEventUnitLine = 1

    _cg.CGEventCreate.argtypes = [ctypes.c_void_p]
    _cg.CGEventCreate.restype = ctypes.c_void_p
    _cg.CGEventGetLocation.argtypes = [ctypes.c_void_p]
    _cg.CGEventGetLocation.restype = _CGPoint
    _cg.CGEventCreateKeyboardEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_bool]
    _cg.CGEventCreateKeyboardEvent.restype = ctypes.c_void_p
    _cg.CGEventSetFlags.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
    _cg.CGEventSetFlags.restype = None
    _cg.CGEventKeyboardSetUnicodeString.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_uint16)]
    _cg.CGEventKeyboardSetUnicodeString.restype = None
    _cg.CGEventCreateMouseEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint32, _CGPoint, ctypes.c_uint32]
    _cg.CGEventCreateMouseEvent.restype = ctypes.c_void_p
    _cg.CGEventSetIntegerValueField.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int64]
    _cg.CGEventSetIntegerValueField.restype = None
    _cg.CGEventCreateScrollWheelEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int32]
    _cg.CGEventCreateScrollWheelEvent.restype = ctypes.c_void_p
    _cg.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
    _cg.CGEventPost.restype = None
    _cf_act.CFRelease.argtypes = [ctypes.c_void_p]
    _cf_act.CFRelease.restype = None


# macOS virtual keycodes (HIToolbox Events.h kVK_*)
_MAC_KEYCODE_MAP: dict[str, int] = {
    "a": 0x00, "s": 0x01, "d": 0x02, "f": 0x03, "h": 0x04, "g": 0x05, "z": 0x06, "x": 0x07, "c": 0x08, "v": 0x09,
    "b": 0x0B, "q": 0x0C, "w": 0x0D, "e": 0x0E, "r": 0x0F, "y": 0x10, "t": 0x11,
    "1": 0x12, "2": 0x13, "3": 0x14, "4": 0x15, "6": 0x16, "5": 0x17, "=": 0x18, "9": 0x19, "7": 0x1A, "-": 0x1B,
    "8": 0x1C, "0": 0x1D, "]": 0x1E, "o": 0x1F, "u": 0x20, "[": 0x21, "i": 0x22, "p": 0x23,
    "enter": 0x24, "return": 0x24, "l": 0x25, "j": 0x26, "'": 0x27, "k": 0x28, ";": 0x29, "\\": 0x2A,
    ",": 0x2B, "/": 0x2C, "n": 0x2D, "m": 0x2E, ".": 0x2F, "tab": 0x30, "space": 0x31, "`": 0x32,
    "backspace": 0x33, "back": 0x33, "esc": 0x35, "escape": 0x35,
    "win": 0x37, "meta": 0x37, "super": 0x37, "cmd": 0x37, "lwin": 0x37, "rwin": 0x36,
    "shift": 0x38, "lshift": 0x38, "capslock": 0x39, "alt": 0x3A, "lalt": 0x3A, "option": 0x3A,
    "ctrl": 0x3B, "control": 0x3B, "lctrl": 0x3B, "rshift": 0x3C, "ralt": 0x3D, "rctrl": 0x3E,
    "f17": 0x40, "f18": 0x4F, "f19": 0x50, "f20": 0x5A,
    "f5": 0x60, "f6": 0x61, "f7": 0x62, "f3": 0x63, "f8": 0x64, "f9": 0x65, "f11": 0x67,
    "f13": 0x69, "printscreen": 0x69, "prtsc": 0x69, "f16": 0x6A, "f14": 0x6B, "f10": 0x6D,
    "f12": 0x6F, "f15": 0x71, "pause": 0x71, "insert": 0x72, "ins": 0x72,
    "home": 0x73, "pageup": 0x74, "pgup": 0x74, "delete": 0x75, "del": 0x75, "f4": 0x76,
    "end": 0x77, "f2": 0x78, "pagedown": 0x79, "pgdn": 0x79, "f1": 0x7A,
    "left": 0x7B, "right": 0x7C, "down": 0x7D, "up": 0x7E,
}

_MAC_MODIFIER_FLAGS: dict[str, int] = {
    "shift": 0x00020000, "lshift": 0x00020000, "rshift": 0x00020000,
    "ctrl": 0x00040000, "control": 0x00040000, "lctrl": 0x00040000, "rctrl": 0x00040000,
    "alt": 0x00080000, "lalt": 0x00080000, "ralt": 0x00080000, "option": 0x00080000,
    "win": 0x00100000, "meta": 0x00100000, "super": 0x00100000, "cmd": 0x00100000, "lwin": 0x00100000, "rwin": 0x00100000,
}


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

# Linux X11 keysym mapping (xdotool) & Linux evdev keycodes (ydotool)
_X11_KEYSYM_MAP: dict[str, str] = {
    "ctrl": "Control_L", "control": "Control_L", "lctrl": "Control_L", "rctrl": "Control_R",
    "shift": "Shift_L", "lshift": "Shift_L", "rshift": "Shift_R",
    "alt": "Alt_L", "lalt": "Alt_L", "ralt": "Alt_R",
    "win": "Super_L", "meta": "Super_L", "super": "Super_L", "cmd": "Super_L", "lwin": "Super_L", "rwin": "Super_R",
    "enter": "Return", "return": "Return", "tab": "Tab", "esc": "Escape", "escape": "Escape",
    "space": "space", "backspace": "BackSpace", "back": "BackSpace", "delete": "Delete", "del": "Delete",
    "insert": "Insert", "ins": "Insert",
    "up": "Up", "down": "Down", "left": "Left", "right": "Right",
    "home": "Home", "end": "End", "pageup": "Page_Up", "pgup": "Page_Up", "pagedown": "Page_Down", "pgdn": "Page_Down",
    "printscreen": "Print", "prtsc": "Print", "pause": "Pause", "capslock": "Caps_Lock",
    "vol_mute": "XF86AudioMute", "vol_down": "XF86AudioLowerVolume", "vol_up": "XF86AudioRaiseVolume",
    "media_next": "XF86AudioNext", "media_prev": "XF86AudioPrev", "media_stop": "XF86AudioStop",
    "media_play_pause": "XF86AudioPlay",
    "-": "minus", "=": "equal", "[": "bracketleft", "]": "bracketright", "\\": "backslash",
    ";": "semicolon", "'": "apostrophe", ",": "comma", ".": "period", "/": "slash", "`": "grave",
}
for _i in range(1, 25):
    _X11_KEYSYM_MAP[f"f{_i}"] = f"F{_i}"
for _c in "abcdefghijklmnopqrstuvwxyz0123456789":
    _X11_KEYSYM_MAP[_c] = _c

_EVDEV_CODE_MAP: dict[str, int] = {
    "esc": 1, "escape": 1, "1": 2, "2": 3, "3": 4, "4": 5, "5": 6, "6": 7, "7": 8, "8": 9, "9": 10, "0": 11,
    "-": 12, "=": 13, "backspace": 14, "back": 14, "tab": 15,
    "q": 16, "w": 17, "e": 18, "r": 19, "t": 20, "y": 21, "u": 22, "i": 23, "o": 24, "p": 25,
    "[": 26, "]": 27, "enter": 28, "return": 28, "ctrl": 29, "control": 29, "lctrl": 29,
    "a": 30, "s": 31, "d": 32, "f": 33, "g": 34, "h": 35, "j": 36, "k": 37, "l": 38,
    ";": 39, "'": 40, "`": 41, "shift": 42, "lshift": 42, "\\": 43,
    "z": 44, "x": 45, "c": 46, "v": 47, "b": 48, "n": 49, "m": 50, ",": 51, ".": 52, "/": 53,
    "rshift": 54, "alt": 56, "lalt": 56, "space": 57, "capslock": 58,
    "f1": 59, "f2": 60, "f3": 61, "f4": 62, "f5": 63, "f6": 64, "f7": 65, "f8": 66, "f9": 67, "f10": 68,
    "f11": 87, "f12": 88, "rctrl": 97, "printscreen": 99, "prtsc": 99, "ralt": 100,
    "home": 102, "up": 103, "pageup": 104, "pgup": 104, "left": 105, "right": 106, "end": 107,
    "down": 108, "pagedown": 109, "pgdn": 109, "insert": 110, "ins": 110, "delete": 111, "del": 111,
    "vol_mute": 113, "vol_down": 114, "vol_up": 115, "pause": 119,
    "win": 125, "meta": 125, "super": 125, "cmd": 125, "lwin": 125, "rwin": 126,
    "media_next": 163, "media_play_pause": 164, "media_prev": 165, "media_stop": 166,
}

# Soundboard active audio handles (Windows MCI aliases / Linux Popen processes)
_sound_lock = threading.Lock()
_sound_seq = 0
_active_sound_aliases: list[str] = []
_active_sound_procs: list[subprocess.Popen[Any]] = []


def _parse_hotkey_tokens(combo: str) -> list[str]:
    text = combo.strip()
    if not text:
        return []
    if text in {"-", "+"}:
        return [text]
    if "+" in text:
        # Support literal trailing/doubled '+' (e.g. "Ctrl++") while preserving literal '-' (e.g. "Ctrl+-")
        placeholder = "\x00PLUS\x00"
        normalized = text.replace("++", f"+{placeholder}")
        if normalized.endswith("+"):
            normalized = normalized[:-1] + f"+{placeholder}"
        parts = [p.strip().lower() for p in normalized.split("+") if p.strip()]
        return ["+" if p == placeholder.lower() else p for p in parts]
    return [p.strip().lower() for p in text.split("-") if p.strip()]


def _send_vk(vk: int, key_up: bool = False) -> None:
    if not IS_WINDOWS:
        raise RuntimeError("_send_vk is only available on Windows")
    flags = KEYEVENTF_KEYUP if key_up else 0
    if vk in EXTENDED_VKS:
        flags |= KEYEVENTF_EXTENDEDKEY
    inp = _INPUT(type=INPUT_KEYBOARD, ii=_INPUT_UNION(ki=_KEYBDINPUT(wVk=vk, wScan=0, dwFlags=flags, time=0, dwExtraInfo=0)))
    _user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))


def _parse_hotkey_vks(combo: str) -> list[int]:
    vks = []
    for p in _parse_hotkey_tokens(combo):
        vk = VK_MAP.get(p)
        if vk is None:
            raise ValueError(f"Unknown key name: '{p}'")
        vks.append(vk)
    return vks


def _linux_hotkey_backend() -> str:
    is_wayland = bool(os.environ.get("WAYLAND_DISPLAY"))
    if is_wayland:
        if shutil.which("ydotool"):
            return "ydotool"
        if shutil.which("wtype"):
            return "wtype"
        if shutil.which("xdotool"):
            return "xdotool"
    else:
        if shutil.which("xdotool"):
            return "xdotool"
        if shutil.which("ydotool"):
            return "ydotool"
    return ""


def _parse_linux_keysyms(combo: str) -> list[str]:
    syms: list[str] = []
    for p in _parse_hotkey_tokens(combo):
        sym = _X11_KEYSYM_MAP.get(p)
        if sym is None:
            raise ValueError(f"Unknown key name: '{p}'")
        syms.append(sym)
    return syms


def _parse_linux_evdev_codes(combo: str) -> list[int]:
    codes: list[int] = []
    for p in _parse_hotkey_tokens(combo):
        code = _EVDEV_CODE_MAP.get(p)
        if code is None:
            raise ValueError(f"Unsupported key for ydotool: '{p}'")
        codes.append(code)
    return codes


def _parse_macos_keycodes(combo: str) -> tuple[list[int], int]:
    """Parse hotkey string into `(mac_keycodes, cg_modifier_flags)`."""
    codes: list[int] = []
    flags = 0
    for p in _parse_hotkey_tokens(combo):
        code = _MAC_KEYCODE_MAP.get(p)
        if code is None:
            raise ValueError(f"Unknown key name for macOS: '{p}'")
        codes.append(code)
        flags |= _MAC_MODIFIER_FLAGS.get(p, 0)
    return (codes, flags)


def _mac_send_key(keycode: int, key_down: bool, flags: int = 0) -> None:
    ev = _cg.CGEventCreateKeyboardEvent(None, keycode, key_down)
    if not ev:
        raise RuntimeError("Failed to create macOS CGEvent (grant Accessibility permission)")
    try:
        if flags:
            _cg.CGEventSetFlags(ev, flags)
        _cg.CGEventPost(_kCGHIDEventTap, ev)
    finally:
        _cf_act.CFRelease(ev)


def send_hotkey_down(combo: str) -> list[Any]:
    if IS_WINDOWS:
        vks = _parse_hotkey_vks(combo)
        for vk in vks:
            _send_vk(vk, key_up=False)
            time.sleep(0.008)
        return vks

    if IS_MACOS:
        codes, flags = _parse_macos_keycodes(combo)
        for code in codes:
            _mac_send_key(code, True, flags)
            time.sleep(0.008)
        return [("macos", code, flags) for code in codes]

    if IS_LINUX:
        backend = _linux_hotkey_backend()
        if backend == "xdotool":
            syms = _parse_linux_keysyms(combo)
            for sym in syms:
                subprocess.run(["xdotool", "keydown", sym], timeout=2.0)
            return [("xdotool", sym) for sym in syms]
        if backend == "ydotool":
            codes = _parse_linux_evdev_codes(combo)
            subprocess.run(["ydotool", "key", *[f"{c}:1" for c in codes]], timeout=2.0)
            return [("ydotool", c) for c in codes]
        raise RuntimeError("Install `xdotool` (X11) or `ydotool` (Wayland/X11) for held hotkeys on Linux")

    raise RuntimeError(f"Hotkeys are not supported on {sys.platform}")


def send_hotkey_up(vks: list[Any]) -> None:
    if IS_WINDOWS:
        for vk in reversed(vks):
            _send_vk(int(vk), key_up=True)
            time.sleep(0.008)
        return

    if IS_MACOS and vks:
        for item in reversed(vks):
            if isinstance(item, tuple) and item[0] == "macos":
                _mac_send_key(int(item[1]), False, 0)
                time.sleep(0.008)
        return

    if IS_LINUX and vks:
        if isinstance(vks[0], tuple):
            backend = vks[0][0]
            if backend == "xdotool":
                for _, sym in reversed(vks):
                    subprocess.run(["xdotool", "keyup", str(sym)], timeout=2.0)
            elif backend == "ydotool":
                codes = [c for _, c in reversed(vks)]
                subprocess.run(["ydotool", "key", *[f"{c}:0" for c in codes]], timeout=2.0)


def send_hotkey(combo: str) -> str:
    tokens = _parse_hotkey_tokens(combo)
    if not tokens:
        return "Empty hotkey"

    if IS_WINDOWS:
        vks = _parse_hotkey_vks(combo)
        for vk in vks:
            _send_vk(vk, key_up=False)
            time.sleep(0.012)
        for vk in reversed(vks):
            _send_vk(vk, key_up=True)
            time.sleep(0.012)
        return f"Sent hotkey: {combo}"

    if IS_MACOS:
        codes, flags = _parse_macos_keycodes(combo)
        for code in codes:
            _mac_send_key(code, True, flags)
            time.sleep(0.012)
        for code in reversed(codes):
            _mac_send_key(code, False, 0)
            time.sleep(0.012)
        return f"Sent hotkey: {combo}"

    if IS_LINUX:
        backend = _linux_hotkey_backend()
        if backend == "xdotool":
            syms = _parse_linux_keysyms(combo)
            subprocess.run(["xdotool", "key", "--clearmodifiers", "+".join(syms)], check=True, timeout=3.0)
            return f"Sent hotkey: {combo}"
        if backend == "ydotool":
            codes = _parse_linux_evdev_codes(combo)
            seq = [f"{c}:1" for c in codes] + [f"{c}:0" for c in reversed(codes)]
            subprocess.run(["ydotool", "key", *seq], check=True, timeout=3.0)
            return f"Sent hotkey: {combo}"
        if backend == "wtype":
            mods = {"ctrl": "ctrl", "control": "ctrl", "lctrl": "ctrl", "rctrl": "ctrl",
                    "shift": "shift", "lshift": "shift", "rshift": "shift",
                    "alt": "alt", "lalt": "alt", "ralt": "alt",
                    "win": "logo", "meta": "logo", "super": "logo", "cmd": "logo", "lwin": "logo", "rwin": "logo"}
            cmd = ["wtype"]
            held_mods: list[str] = []
            keys: list[str] = []
            for t in tokens:
                if t in mods:
                    held_mods.append(mods[t])
                    cmd.extend(["-M", mods[t]])
                else:
                    sym = _X11_KEYSYM_MAP.get(t)
                    if sym is None:
                        raise ValueError(f"Unknown key name: '{t}'")
                    keys.append(sym)
            for k in keys:
                cmd.extend(["-k", k])
            for m in reversed(held_mods):
                cmd.extend(["-m", m])
            subprocess.run(cmd, check=True, timeout=3.0)
            return f"Sent hotkey: {combo}"
        raise RuntimeError("Install `xdotool` (X11), `ydotool` (Wayland/X11), or `wtype` (Wayland) for hotkeys")

    raise RuntimeError(f"Hotkeys are not supported on {sys.platform}")


def send_media_command(cmd: str) -> str:
    """Send media transport or master volume command across Windows & Linux."""
    norm = (cmd or "play_pause").strip().lower()
    if norm not in MEDIA_COMMANDS:
        raise ValueError(f"Unknown media command: {norm}")

    if IS_WINDOWS:
        vk = MEDIA_COMMANDS[norm]
        _send_vk(vk, key_up=False)
        time.sleep(0.02)
        _send_vk(vk, key_up=True)
        return f"Media: {norm}"

    if IS_LINUX:
        # Transport keys via MPRIS (playerctl works on both Wayland & X11)
        mpris_map = {"play_pause": "play-pause", "next": "next", "prev": "previous", "stop": "stop"}
        if norm in mpris_map and shutil.which("playerctl"):
            res = subprocess.run(["playerctl", mpris_map[norm]], capture_output=True, text=True, timeout=2.0)
            if res.returncode == 0:
                return f"Media: {norm}"

        # Master volume via PipeWire/PulseAudio
        if norm in ("vol_up", "vol_down", "vol_mute"):
            if shutil.which("pactl"):
                if norm == "vol_up":
                    subprocess.run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", "+5%"], check=True, timeout=2.0)
                elif norm == "vol_down":
                    subprocess.run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", "-5%"], check=True, timeout=2.0)
                else:
                    subprocess.run(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"], check=True, timeout=2.0)
                return f"Media: {norm}"
            if shutil.which("wpctl"):
                if norm == "vol_up":
                    subprocess.run(["wpctl", "set-volume", "-l", "1.5", "@DEFAULT_AUDIO_SINK@", "5%+"], check=True, timeout=2.0)
                elif norm == "vol_down":
                    subprocess.run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "5%-"], check=True, timeout=2.0)
                else:
                    subprocess.run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"], check=True, timeout=2.0)
                return f"Media: {norm}"

        # Fallback to media keysym injection
        key_alias = {
            "play_pause": "media_play_pause",
            "next": "media_next",
            "prev": "media_prev",
            "stop": "media_stop",
            "vol_up": "vol_up",
            "vol_down": "vol_down",
            "vol_mute": "vol_mute",
        }[norm]
        send_hotkey(key_alias)
        return f"Media: {norm}"

    if IS_MACOS:
        if norm == "vol_up":
            subprocess.run(
                ["osascript", "-e", "set volume output volume ((output volume of (get volume settings)) + 6)"],
                check=True,
                timeout=2.0,
            )
            return "Media: vol_up"
        if norm == "vol_down":
            subprocess.run(
                ["osascript", "-e", "set volume output volume ((output volume of (get volume settings)) - 6)"],
                check=True,
                timeout=2.0,
            )
            return "Media: vol_down"
        if norm == "vol_mute":
            subprocess.run(
                ["osascript", "-e", "set volume output muted (not (output muted of (get volume settings)))"],
                check=True,
                timeout=2.0,
            )
            return "Media: vol_mute"

        if shutil.which("nowplaying-cli"):
            np_map = {"play_pause": "togglePlayPause", "next": "next", "prev": "previous", "stop": "pause"}
            res = subprocess.run(["nowplaying-cli", np_map[norm]], capture_output=True, text=True, timeout=2.0)
            if res.returncode == 0:
                return f"Media: {norm}"

        as_map = {"play_pause": "playpause", "next": "next track", "prev": "previous track", "stop": "pause"}
        verb = as_map[norm]
        script = (
            f'if application "Spotify" is running then\n'
            f'  tell application "Spotify" to {verb}\n'
            f'else if application "Music" is running then\n'
            f'  tell application "Music" to {verb}\n'
            f'end if'
        )
        subprocess.run(["osascript", "-e", script], timeout=2.0)
        return f"Media: {norm}"

    raise RuntimeError(f"Media controls are not supported on {sys.platform}")


def _send_mouse(flags: int, dx: int = 0, dy: int = 0, mouse_data: int = 0) -> None:
    inp = _INPUT(
        type=INPUT_MOUSE,
        ii=_INPUT_UNION(mi=_MOUSEINPUT(dx=dx, dy=dy, mouseData=mouse_data, dwFlags=flags, time=0, dwExtraInfo=0)),
    )
    _user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))


def _execute_mouse_action_linux(params: dict[str, Any]) -> str:
    event = str(params.get("event") or "left_click").strip().lower()
    backend = _linux_hotkey_backend()

    if backend == "xdotool":
        if event == "move" or (params.get("move_first") and params.get("x") is not None):
            x = int(params.get("x") or 0)
            y = int(params.get("y") or 0)
            subprocess.run(["xdotool", "mousemove", str(x), str(y)], check=True, timeout=2.0)
            if event == "move":
                return f"Moved cursor -> ({x}, {y})"
            time.sleep(0.015)

        if event == "left_click":
            subprocess.run(["xdotool", "click", "1"], check=True, timeout=2.0)
            return "Mouse Left Click"
        if event == "double_click":
            subprocess.run(["xdotool", "click", "--repeat", "2", "--delay", "35", "1"], check=True, timeout=2.0)
            return "Mouse Double Click"
        if event == "right_click":
            subprocess.run(["xdotool", "click", "3"], check=True, timeout=2.0)
            return "Mouse Right Click"
        if event == "middle_click":
            subprocess.run(["xdotool", "click", "2"], check=True, timeout=2.0)
            return "Mouse Middle Click"
        if event == "scroll_up":
            amt = max(1, int(params.get("amount") or 3))
            subprocess.run(["xdotool", "click", "--repeat", str(amt), "4"], check=True, timeout=2.0)
            return f"Mouse Scroll Up ({amt})"
        if event == "scroll_down":
            amt = max(1, int(params.get("amount") or 3))
            subprocess.run(["xdotool", "click", "--repeat", str(amt), "5"], check=True, timeout=2.0)
            return f"Mouse Scroll Down ({amt})"
        raise ValueError(f"Unknown mouse event: {event}")

    if backend == "ydotool":
        if event == "move" or (params.get("move_first") and params.get("x") is not None):
            x = int(params.get("x") or 0)
            y = int(params.get("y") or 0)
            subprocess.run(["ydotool", "mousemove", "--absolute", "-x", str(x), "-y", str(y)], check=True, timeout=2.0)
            if event == "move":
                return f"Moved cursor -> ({x}, {y})"
            time.sleep(0.015)

        if event == "left_click":
            subprocess.run(["ydotool", "click", "0xC0"], check=True, timeout=2.0)
            return "Mouse Left Click"
        if event == "double_click":
            subprocess.run(["ydotool", "click", "--repeat", "2", "0xC0"], check=True, timeout=2.0)
            return "Mouse Double Click"
        if event == "right_click":
            subprocess.run(["ydotool", "click", "0xC1"], check=True, timeout=2.0)
            return "Mouse Right Click"
        if event == "middle_click":
            subprocess.run(["ydotool", "click", "0xC2"], check=True, timeout=2.0)
            return "Mouse Middle Click"
        if event == "scroll_up":
            amt = max(1, int(params.get("amount") or 3))
            subprocess.run(["ydotool", "mousemove", "-w", "--", "0", str(amt)], check=True, timeout=2.0)
            return f"Mouse Scroll Up ({amt})"
        if event == "scroll_down":
            amt = max(1, int(params.get("amount") or 3))
            subprocess.run(["ydotool", "mousemove", "-w", "--", "0", str(-amt)], check=True, timeout=2.0)
            return f"Mouse Scroll Down ({amt})"
        raise ValueError(f"Unknown mouse event: {event}")

    raise RuntimeError("Install `xdotool` (X11) or `ydotool` (Wayland/X11) for mouse macros on Linux")


def _mac_current_mouse_pos() -> "_CGPoint":
    ev = _cg.CGEventCreate(None)
    if not ev:
        return _CGPoint(0.0, 0.0)
    try:
        return _cg.CGEventGetLocation(ev)
    finally:
        _cf_act.CFRelease(ev)


def _mac_post_mouse(ev_type: int, pt: "_CGPoint", button: int = 0, click_state: int = 1) -> None:
    ev = _cg.CGEventCreateMouseEvent(None, ev_type, pt, button)
    if not ev:
        raise RuntimeError("Failed to create macOS mouse CGEvent (grant Accessibility permission)")
    try:
        if click_state > 1:
            _cg.CGEventSetIntegerValueField(ev, _kCGMouseEventClickState, click_state)
        _cg.CGEventPost(_kCGHIDEventTap, ev)
    finally:
        _cf_act.CFRelease(ev)


def _execute_mouse_action_macos(params: dict[str, Any]) -> str:
    event = str(params.get("event") or "left_click").strip().lower()
    if event == "move" or (params.get("move_first") and params.get("x") is not None):
        x = float(params.get("x") or 0)
        y = float(params.get("y") or 0)
        pt = _CGPoint(x, y)
        _mac_post_mouse(_kCGEventMouseMoved, pt, _kCGMouseButtonLeft)
        if event == "move":
            return f"Moved cursor -> ({int(x)}, {int(y)})"
        time.sleep(0.015)
    else:
        pt = _mac_current_mouse_pos()

    if event == "left_click":
        _mac_post_mouse(_kCGEventLeftMouseDown, pt, _kCGMouseButtonLeft)
        time.sleep(0.015)
        _mac_post_mouse(_kCGEventLeftMouseUp, pt, _kCGMouseButtonLeft)
        return "Mouse Left Click"
    if event == "double_click":
        for count in (1, 2):
            _mac_post_mouse(_kCGEventLeftMouseDown, pt, _kCGMouseButtonLeft, click_state=count)
            time.sleep(0.012)
            _mac_post_mouse(_kCGEventLeftMouseUp, pt, _kCGMouseButtonLeft, click_state=count)
            time.sleep(0.025)
        return "Mouse Double Click"
    if event == "right_click":
        _mac_post_mouse(_kCGEventRightMouseDown, pt, _kCGMouseButtonRight)
        time.sleep(0.015)
        _mac_post_mouse(_kCGEventRightMouseUp, pt, _kCGMouseButtonRight)
        return "Mouse Right Click"
    if event == "middle_click":
        _mac_post_mouse(_kCGEventOtherMouseDown, pt, _kCGMouseButtonCenter)
        time.sleep(0.015)
        _mac_post_mouse(_kCGEventOtherMouseUp, pt, _kCGMouseButtonCenter)
        return "Mouse Middle Click"
    if event in ("scroll_up", "scroll_down"):
        amt = max(1, int(params.get("amount") or 3))
        delta = amt if event == "scroll_up" else -amt
        ev = _cg.CGEventCreateScrollWheelEvent(None, _kCGScrollEventUnitLine, 1, delta)
        if ev:
            try:
                _cg.CGEventPost(_kCGHIDEventTap, ev)
            finally:
                _cf_act.CFRelease(ev)
        return f"Mouse Scroll {'Up' if delta > 0 else 'Down'} ({amt})"
    raise ValueError(f"Unknown mouse event: {event}")


def execute_mouse_action(params: dict[str, Any]) -> str:
    if IS_LINUX:
        return _execute_mouse_action_linux(params)
    if IS_MACOS:
        return _execute_mouse_action_macos(params)
    if not IS_WINDOWS:
        raise RuntimeError(f"Mouse macros are not supported on {sys.platform}")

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


def _spawn_first_available(candidates: list[list[str]]) -> str | None:
    for cmd in candidates:
        if shutil.which(cmd[0]):
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            return cmd[0]
    return None


def _execute_system_action_linux(cmd: str) -> str:
    if cmd == "lock_screen":
        if shutil.which("loginctl"):
            subprocess.run(["loginctl", "lock-session"], timeout=3.0)
            return "Locked Linux session"
        if shutil.which("xdg-screensaver"):
            subprocess.run(["xdg-screensaver", "lock"], timeout=3.0)
            return "Locked Linux session"
        raise RuntimeError("Neither `loginctl` nor `xdg-screensaver` found")

    if cmd == "sleep_pc":
        if shutil.which("systemctl"):
            subprocess.run(["systemctl", "suspend"], timeout=5.0)
            return "Suspended system"
        raise RuntimeError("`systemctl` not found for system suspend")

    if cmd == "show_desktop":
        if shutil.which("wmctrl"):
            proc = subprocess.run(["wmctrl", "-m"], capture_output=True, text=True, timeout=2.0)
            is_on = "showing the desktop\" mode: on" in proc.stdout.lower()
            subprocess.run(["wmctrl", "-k", "off" if is_on else "on"], timeout=2.0)
            return "Toggled Show Desktop"
        return send_hotkey("Super+D")

    if cmd == "screenshot":
        launched = _spawn_first_available([
            ["gnome-screenshot", "-i"],
            ["spectacle"],
            ["flameshot", "gui"],
            ["xfce4-screenshooter"],
        ])
        if launched:
            return f"Opened screenshot tool ({launched})"
        return send_hotkey("PrintScreen")

    if cmd == "task_manager":
        launched = _spawn_first_available([
            ["gnome-system-monitor"],
            ["plasma-systemmonitor"],
            ["ksysguard"],
            ["xfce4-taskmanager"],
            ["mate-system-monitor"],
            ["missioncenter"],
        ])
        if launched:
            return f"Opened System Monitor ({launched})"
        raise RuntimeError("No graphical system monitor found (e.g. gnome-system-monitor, plasma-systemmonitor)")

    if cmd == "close_active_app":
        if shutil.which("xdotool"):
            subprocess.run(["xdotool", "getactivewindow", "windowclose"], timeout=2.0)
            return "Closed active window"
        if shutil.which("wmctrl"):
            subprocess.run(["wmctrl", "-c", ":ACTIVE:"], timeout=2.0)
            return "Closed active window"
        return send_hotkey("Alt+F4")

    if cmd == "switch_display":
        return send_hotkey("Super+P")

    if cmd == "dnd_notifications":
        if shutil.which("dunstctl"):
            subprocess.run(["dunstctl", "set-paused", "toggle"], timeout=2.0)
            return "Toggled Do Not Disturb (dunst)"
        return send_hotkey("Super+V")

    if cmd in ("screen_bright_up", "screen_bright_down"):
        up = cmd == "screen_bright_up"
        if shutil.which("brightnessctl"):
            arg = "+10%" if up else "10%-"
            proc = subprocess.run(["brightnessctl", "set", arg], capture_output=True, text=True, timeout=3.0)
            m = re.search(r"\((\d+%)\)", proc.stdout)
            return f"Screen brightness -> {m.group(1)}" if m else "Adjusted screen brightness"
        if shutil.which("light"):
            subprocess.run(["light", "-A" if up else "-U", "10"], timeout=3.0)
            return "Adjusted screen brightness"
        raise RuntimeError("Install `brightnessctl` or `light` for screen brightness control on Linux")

    raise ValueError(f"Unknown system command: {cmd}")


def _execute_system_action_macos(cmd: str) -> str:
    if cmd == "lock_screen":
        subprocess.run(["pmset", "displaysleepnow"], timeout=3.0)
        return "Locked macOS display"
    if cmd == "sleep_pc":
        subprocess.run(["pmset", "sleepnow"], timeout=3.0)
        return "Put Mac to sleep"
    if cmd == "show_desktop":
        return send_hotkey("F11")
    if cmd == "screenshot":
        subprocess.Popen(["screencapture", "-i", "-c"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return "Started interactive screenshot (to clipboard)"
    if cmd == "task_manager":
        subprocess.Popen(["open", "-a", "Activity Monitor"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return "Opened Activity Monitor"
    if cmd == "close_active_app":
        return send_hotkey("Cmd+W")
    if cmd == "switch_display":
        subprocess.Popen(["open", "x-apple.systempreferences:com.apple.Displays-Settings.extension"])
        return "Opened Display Settings"
    if cmd == "dnd_notifications":
        subprocess.Popen(["open", "x-apple.systempreferences:com.apple.Focus-Settings.extension"])
        return "Opened Focus / Do Not Disturb Settings"
    if cmd in ("screen_bright_up", "screen_bright_down"):
        up = cmd == "screen_bright_up"
        if shutil.which("brightness"):
            proc = subprocess.run(["brightness", "-l"], capture_output=True, text=True, timeout=2.0)
            m = re.search(r"brightness\s+([0-9.]+)", proc.stdout)
            cur = float(m.group(1)) if m else 0.5
            nxt = max(0.0, min(1.0, cur + (0.1 if up else -0.1)))
            subprocess.run(["brightness", f"{nxt:.2f}"], timeout=2.0)
            return f"Screen brightness -> {int(round(nxt * 100))}%"
        kc = 144 if up else 145
        subprocess.run(["osascript", "-e", f'tell application "System Events" to key code {kc}'], timeout=2.0)
        return "Adjusted screen brightness"
    raise ValueError(f"Unknown system command: {cmd}")


def execute_system_action(params: dict[str, Any]) -> str:
    cmd = str(params.get("command") or "lock_screen").strip().lower()
    if IS_LINUX:
        return _execute_system_action_linux(cmd)
    if IS_MACOS:
        return _execute_system_action_macos(cmd)
    if not IS_WINDOWS:
        raise RuntimeError(f"System controls are not supported on {sys.platform}")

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
            creationflags=_NO_WINDOW,
        )
        out = proc.stdout.strip()
        return f"Screen brightness -> {out}%" if out else "Adjusted screen brightness"
    raise ValueError(f"Unknown system command: {cmd}")


def type_unicode_text(text: str) -> str:
    if not text:
        return "Empty text"

    if IS_WINDOWS:
        events = []
        for ch in text:
            if ch == "\n":
                events.append(_INPUT(type=INPUT_KEYBOARD, ii=_INPUT_UNION(ki=_KEYBDINPUT(wVk=0x0D, wScan=0, dwFlags=0, time=0, dwExtraInfo=0))))
                events.append(_INPUT(type=INPUT_KEYBOARD, ii=_INPUT_UNION(ki=_KEYBDINPUT(wVk=0x0D, wScan=0, dwFlags=KEYEVENTF_KEYUP, time=0, dwExtraInfo=0))))
                continue
            utf16 = ch.encode("utf-16-le")
            for i in range(0, len(utf16), 2):
                code = int.from_bytes(utf16[i : i + 2], "little")
                events.append(_INPUT(type=INPUT_KEYBOARD, ii=_INPUT_UNION(ki=_KEYBDINPUT(wVk=0, wScan=code, dwFlags=KEYEVENTF_UNICODE, time=0, dwExtraInfo=0))))
                events.append(_INPUT(type=INPUT_KEYBOARD, ii=_INPUT_UNION(ki=_KEYBDINPUT(wVk=0, wScan=code, dwFlags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, time=0, dwExtraInfo=0))))
        arr = (_INPUT * len(events))(*events)
        _user32.SendInput(len(events), arr, ctypes.sizeof(_INPUT))
        return f"Typed {len(text)} characters"

    if IS_LINUX:
        is_wayland = bool(os.environ.get("WAYLAND_DISPLAY"))
        if is_wayland and shutil.which("wtype"):
            subprocess.run(["wtype", "--", text], check=True, timeout=5.0)
            return f"Typed {len(text)} characters"
        if is_wayland and shutil.which("ydotool"):
            subprocess.run(["ydotool", "type", "--", text], check=True, timeout=5.0)
            return f"Typed {len(text)} characters"
        if shutil.which("xdotool"):
            subprocess.run(["xdotool", "type", "--clearmodifiers", "--delay", "12", "--", text], check=True, timeout=5.0)
            return f"Typed {len(text)} characters"
        if shutil.which("ydotool"):
            subprocess.run(["ydotool", "type", "--", text], check=True, timeout=5.0)
            return f"Typed {len(text)} characters"
        raise RuntimeError("Install `xdotool` (X11), `wtype` (Wayland), or `ydotool` for text typing on Linux")

    if IS_MACOS:
        for ch in text:
            if ch == "\n":
                _mac_send_key(_MAC_KEYCODE_MAP["enter"], True)
                _mac_send_key(_MAC_KEYCODE_MAP["enter"], False)
                continue
            utf16 = ch.encode("utf-16-le")
            units = [int.from_bytes(utf16[i : i + 2], "little") for i in range(0, len(utf16), 2)]
            arr = (ctypes.c_uint16 * len(units))(*units)
            for down in (True, False):
                ev = _cg.CGEventCreateKeyboardEvent(None, 0, down)
                if ev:
                    try:
                        _cg.CGEventKeyboardSetUnicodeString(ev, len(units), arr)
                        _cg.CGEventPost(_kCGHIDEventTap, ev)
                    finally:
                        _cf_act.CFRelease(ev)
            time.sleep(0.004)
        return f"Typed {len(text)} characters"

    raise RuntimeError(f"Text typing is not supported on {sys.platform}")


def stop_all_sounds() -> str:
    if IS_WINDOWS:
        with _sound_lock:
            aliases = list(_active_sound_aliases)
            _active_sound_aliases.clear()
        for alias in aliases:
            _winmm.mciSendStringW(f"stop {alias}", None, 0, None)
            _winmm.mciSendStringW(f"close {alias}", None, 0, None)
        return f"Stopped {len(aliases)} audio clip(s)"

    with _sound_lock:
        procs = list(_active_sound_procs)
        _active_sound_procs.clear()
    stopped = 0
    for proc in procs:
        if proc.poll() is None:
            try:
                proc.terminate()
                stopped += 1
            except Exception:
                pass
    return f"Stopped {stopped} audio clip(s)"


def play_sound_file(path_str: str, *, volume: int = 100, overlap: bool = True) -> str:
    if not overlap:
        stop_all_sounds()
    p = Path(path_str).expanduser()
    if not p.is_file():
        raise FileNotFoundError(f"Audio file not found: {p}")

    vol_pct = max(0, min(100, int(volume)))

    if IS_WINDOWS:
        global _sound_seq
        path_text = str(p.resolve())
        if any(c in path_text for c in ('"', "\r", "\n", "\x00")):
            raise ValueError("Audio file path contains unsupported characters")
        with _sound_lock:
            _sound_seq += 1
            alias = f"akp_snd_{_sound_seq}"
        err = _winmm.mciSendStringW(f'open "{path_text}" alias {alias}', None, 0, None)
        if err != 0:
            raise RuntimeError(f"Failed to open audio file (MCI error {err})")
        vol_mci = vol_pct * 10
        _winmm.mciSendStringW(f"setaudio {alias} volume to {vol_mci}", None, 0, None)
        play_err = _winmm.mciSendStringW(f"play {alias}", None, 0, None)
        if play_err != 0:
            _winmm.mciSendStringW(f"close {alias}", None, 0, None)
            raise RuntimeError(f"Failed to play audio file (MCI error {play_err})")
        with _sound_lock:
            _active_sound_aliases.append(alias)
            if len(_active_sound_aliases) > 24:
                old = _active_sound_aliases.pop(0)
                _winmm.mciSendStringW(f"close {old}", None, 0, None)
        return f"Playing audio: {p.name} ({vol_pct}%)"

    if IS_LINUX:
        cmd: list[str] | None = None
        if shutil.which("ffplay"):
            cmd = ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", "-volume", str(vol_pct), str(p)]
        elif shutil.which("mpv"):
            cmd = ["mpv", "--no-video", "--really-quiet", f"--volume={vol_pct}", str(p)]
        elif shutil.which("pw-play"):
            cmd = ["pw-play", f"--volume={vol_pct / 100.0:.2f}", str(p)]
        elif shutil.which("paplay"):
            cmd = ["paplay", f"--volume={int(round(vol_pct * 655.36))}", str(p)]
        elif shutil.which("aplay"):
            cmd = ["aplay", "-q", str(p)]
        if cmd is None:
            raise RuntimeError("Install `ffmpeg` (ffplay), `mpv`, `pipewire-utils` (pw-play), or `pulseaudio-utils` (paplay) for soundboard playback")
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with _sound_lock:
            _active_sound_procs[:] = [pr for pr in _active_sound_procs if pr.poll() is None]
            _active_sound_procs.append(proc)
            if len(_active_sound_procs) > 24:
                old_proc = _active_sound_procs.pop(0)
                if old_proc.poll() is None:
                    old_proc.terminate()
        return f"Playing audio: {p.name} ({vol_pct}%)"

    if IS_MACOS:
        cmd = ["afplay", "-v", f"{vol_pct / 100.0:.2f}", str(p)]
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with _sound_lock:
            _active_sound_procs[:] = [pr for pr in _active_sound_procs if pr.poll() is None]
            _active_sound_procs.append(proc)
            if len(_active_sound_procs) > 24:
                old_proc = _active_sound_procs.pop(0)
                if old_proc.poll() is None:
                    old_proc.terminate()
        return f"Playing audio: {p.name} ({vol_pct}%)"

    raise RuntimeError(f"Soundboard playback is not supported on {sys.platform}")


def get_foreground_process_name() -> str:
    if IS_WINDOWS:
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

    if IS_LINUX:
        try:
            if shutil.which("xdotool"):
                proc = subprocess.run(
                    ["xdotool", "getactivewindow", "getwindowpid"],
                    capture_output=True,
                    text=True,
                    timeout=0.5,
                )
                if proc.returncode == 0 and proc.stdout.strip().isdigit():
                    return psutil.Process(int(proc.stdout.strip())).name().lower()
            elif shutil.which("xprop"):
                r1 = subprocess.run(
                    ["xprop", "-root", "_NET_ACTIVE_WINDOW"],
                    capture_output=True,
                    text=True,
                    timeout=0.5,
                )
                m_wid = re.search(r"0x[0-9a-fA-F]+", r1.stdout)
                if m_wid and m_wid.group(0) != "0x0":
                    r2 = subprocess.run(
                        ["xprop", "-id", m_wid.group(0), "_NET_WM_PID"],
                        capture_output=True,
                        text=True,
                        timeout=0.5,
                    )
                    m_pid = re.search(r"=\s*(\d+)", r2.stdout)
                    if m_pid:
                        return psutil.Process(int(m_pid.group(1))).name().lower()
        except Exception:
            return ""

    if IS_MACOS:
        try:
            front = subprocess.run(["lsappinfo", "front"], capture_output=True, text=True, timeout=0.5)
            asn = front.stdout.strip()
            if front.returncode == 0 and asn:
                info = subprocess.run(
                    ["lsappinfo", "info", "-only", "pid", "-only", "name", asn],
                    capture_output=True,
                    text=True,
                    timeout=0.5,
                )
                m_pid = re.search(r'"?pid"?\s*=\s*(\d+)', info.stdout)
                if m_pid:
                    try:
                        return psutil.Process(int(m_pid.group(1))).name().lower()
                    except Exception:
                        pass
                m_name = re.search(r'"LSDisplayName"\s*=\s*"([^"]+)"', info.stdout) or re.match(
                    r'\s*"([^"]+)"', info.stdout
                )
                if m_name:
                    return m_name.group(1).strip().lower()
        except Exception:
            return ""
    return ""


def _build_shell_command(cmd: str, shell_kind: str) -> list[str]:
    default_shell = "powershell" if IS_WINDOWS else ("zsh" if IS_MACOS else "bash")
    kind = (shell_kind or default_shell).strip().lower()
    if IS_WINDOWS:
        if kind == "cmd":
            return ["cmd.exe", "/c", cmd]
        if kind == "bash" and shutil.which("bash"):
            return ["bash", "-c", cmd]
        return ["powershell.exe", "-NoProfile", "-Command", cmd]

    # macOS / Linux / POSIX
    if kind in ("powershell", "pwsh"):
        pwsh = shutil.which("pwsh")
        if pwsh:
            return [pwsh, "-NoProfile", "-Command", cmd]
    if kind == "zsh":
        zsh = shutil.which("zsh")
        if zsh:
            return [zsh, "-c", cmd]
    if kind == "bash":
        bash = shutil.which("bash")
        if bash:
            return [bash, "-c", cmd]
    if kind == "sh":
        return ["/bin/sh", "-c", cmd]
    preferred = shutil.which("zsh" if IS_MACOS else "bash") or shutil.which("bash") or "/bin/sh"
    return [preferred, "-c", cmd]


def execute_action(
    action: dict[str, Any],
    *,
    engine: Any,
    slot_key: int,
    toggled: bool = False,
    is_long: bool = False,
    log_fn: Callable[[str, str], None] | None = None,
    in_sequence: bool = False,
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
            args_str = str(params.get("args") or "")
            extra_args = shlex.split(args_str, posix=not IS_WINDOWS) if args_str.strip() else []
            if is_frozen():
                cmd = [str(get_launch_executable()), "--run-script", str(script_path)] + extra_args
            else:
                cmd = [sys.executable, str(script_path)] + extra_args
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30,
                creationflags=_NO_WINDOW,
            )
            out = (proc.stdout or proc.stderr or f"Exited with code {proc.returncode}").strip()
            return out[:400]
        code = params.get("code", "")
        if not code.strip():
            return "Empty Python code"
        buf = io.StringIO()
        def _safe_print(*args: Any, sep: str = " ", end: str = "\n", **_kw: Any) -> None:
            buf.write(sep.join(str(a) for a in args) + end)
        ns: dict[str, Any] = {
            "__name__": "__akp153__",
            "print": _safe_print,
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
            "notify_deck": lambda title, choices=None, *, priority=1, ttl=60, progress=None, uid=None: engine.live.post(
                title, choices, source="python", priority=priority, ttl=ttl, progress=progress, uid=uid
            ),
            "notification_result": lambda uid: engine.live.result(uid, source="python"),
            "ask_ai": lambda prompt, system="", model="": ask_ai_simple(
                engine.config.get("llm") or {}, prompt, system=system, model=model
            ),
        }
        exec(compile(code, f"<akp153:slot-{slot_key}>", "exec"), ns, ns)
        out = buf.getvalue().strip()
        return out[:400] if out else "Python executed cleanly"

    if atype == "shell":
        cmd = (params.get("command") or "").strip()
        if not cmd:
            return "Empty command"
        shell_kind = str(params.get("shell") or ("powershell" if IS_WINDOWS else "bash"))
        full_cmd = _build_shell_command(cmd, shell_kind)
        if params.get("detached"):
            popen_kwargs: dict[str, Any] = {"creationflags": _NO_WINDOW} if IS_WINDOWS else {"start_new_session": True}
            subprocess.Popen(full_cmd, **popen_kwargs)
            return f"Launched command: {cmd[:80]}"
        proc = subprocess.run(full_cmd, capture_output=True, text=True, timeout=20, creationflags=_NO_WINDOW)
        out = (proc.stdout or proc.stderr or f"Exit {proc.returncode}").strip()
        if in_sequence and proc.returncode:
            raise RuntimeError(f"Shell exited with {proc.returncode}: {out[:200]}")
        return out[:400]

    if atype == "hotkey":
        return send_hotkey(params.get("keys", ""))

    if atype == "variable":
        engine.change_variable(params)
        return f"Updated variable {params['name']}"

    if atype == "if_else":
        if params.get("condition", "always") == "always":
            return "Choose a condition"
        matched = automation.matches(params, engine)
        if matched is None:
            return "Skipped (OBS disconnected)"
        branch = "then" if matched else "else"
        selected = params.get(branch) or {"type": "none"}
        result = execute_action(selected, engine=engine, slot_key=slot_key, toggled=toggled,
                                is_long=is_long, log_fn=log_fn, in_sequence=in_sequence)
        return f"{branch}: {result}"

    if atype == "text":
        text = params.get("text", "")
        return type_unicode_text(automation.expand(text, engine.variables) if "{{" in text else text)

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
        if IS_WINDOWS:
            if args:
                argv = [target, *shlex.split(args, posix=False)]
                subprocess.Popen(argv, creationflags=_NO_WINDOW)
            else:
                try:
                    os.startfile(target)  # type: ignore[attr-defined]
                except OSError:
                    subprocess.Popen(shlex.split(target, posix=False), creationflags=_NO_WINDOW)
        elif IS_MACOS:
            expanded = os.path.expanduser(target)
            if os.path.exists(expanded) and not expanded.endswith(".app"):
                cmd_list = ["open", expanded]
                if args:
                    cmd_list.extend(["--args", *shlex.split(args)])
                subprocess.Popen(cmd_list, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            elif shutil.which(target) and not expanded.endswith(".app"):
                argv = [target, *(shlex.split(args) if args else [])]
                subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            else:
                cmd_list = ["open", "-a", expanded]
                if args:
                    cmd_list.extend(["--args", *shlex.split(args)])
                subprocess.Popen(cmd_list, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        else:
            expanded = os.path.expanduser(target)
            if args:
                argv = [expanded, *shlex.split(args)]
                subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            elif shutil.which(target):
                subprocess.Popen([target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            elif os.path.exists(expanded) and os.access(expanded, os.X_OK) and not os.path.isdir(expanded):
                subprocess.Popen([expanded], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            elif shutil.which("xdg-open"):
                subprocess.Popen(["xdg-open", expanded], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            else:
                argv = shlex.split(target)
                if not argv:
                    raise ValueError("No target specified")
                subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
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
        return send_media_command(str(params.get("command") or "play_pause"))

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
        if in_sequence and resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code}")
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
        indices = range(len(steps))
        if mode == "cycle":
            indices = [engine.next_cycle_index(slot_key, len(steps))]
        elif mode == "random":
            indices = [random.randrange(len(steps))]
        results = []
        for idx in indices:
            if engine._stop_event.is_set():
                break
            step = steps[idx]
            label = f"{mode.title()} #{idx + 1}/{len(steps)}"
            try:
                if not automation.matches(step, engine):
                    results.append(f"{label} skipped (condition)")
                    continue
                if step.get("type") == "delay":
                    res = "Wait"
                else:
                    res = execute_action(step, engine=engine, slot_key=slot_key, toggled=toggled,
                                         log_fn=log_fn, in_sequence=True)
                results.append(f"{label} {res}")
            except Exception as exc:
                if mode != "sequence" or not step.get("continue_on_error"):
                    raise RuntimeError(f"{label} failed: {exc}") from exc
                if log_fn:
                    log_fn("error", f"{label} failed: {exc}")
                results.append(f"{label} failed")
            if mode == "sequence" or step.get("type") == "delay":
                delay_ms = int(step.get("delay_ms") or 0)
                if delay_ms > 0 and engine._stop_event.wait(delay_ms / 1000):
                    break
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
        try:
            msg = engine.widgets.handle_widget_press(kind, slot_uid, params, is_long=is_long)
        finally:
            engine.render_slot(slot_key)
        return msg

    if atype == "elgato_plugin":
        return engine.plugins.trigger_click(slot_key, {"action": action})

    raise ValueError(f"Unknown action type: {atype}")
