"""Cross-platform Window Management & Clipboard helpers for AKP153 Studio.

- Windows: native Win32 user32/kernel32 via ctypes.
- Linux: Wayland (`wl-copy`/`wl-paste`) and X11 (`xclip`/`xsel`, `wmctrl`, `xdotool`, `xrandr`).
- macOS: native `pbcopy`/`pbpaste` and AppleScript System Events window controls.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading

IS_WINDOWS = sys.platform == "win32"
IS_LINUX = sys.platform.startswith("linux")
IS_MACOS = sys.platform == "darwin"


if IS_WINDOWS:
    import ctypes
    import ctypes.wintypes as w

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    HWND_TOPMOST = w.HWND(-1)
    HWND_NOTOPMOST = w.HWND(-2)
    SWP_NOMOVE = 0x0002
    SWP_NOSIZE = 0x0001
    SWP_NOACTIVATE = 0x0010
    SWP_SHOWWINDOW = 0x0040
    GWL_EXSTYLE = -20
    WS_EX_TOPMOST = 0x00000008

    SW_RESTORE = 9
    SW_MAXIMIZE = 3
    SW_MINIMIZE = 6

    MONITOR_DEFAULTTONEAREST = 2
    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002

    class _MONITORINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", w.DWORD),
            ("rcMonitor", w.RECT),
            ("rcWork", w.RECT),
            ("dwFlags", w.DWORD),
        ]

    _MONITORENUMPROC = ctypes.WINFUNCTYPE(w.BOOL, w.HMONITOR, w.HDC, ctypes.POINTER(w.RECT), w.LPARAM)

    _user32.GetForegroundWindow.restype = w.HWND
    _user32.GetWindowLongW.argtypes = [w.HWND, ctypes.c_int]
    _user32.GetWindowLongW.restype = w.LONG
    _user32.SetWindowPos.argtypes = [w.HWND, w.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.UINT]
    _user32.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
    _user32.ShowWindow.argtypes = [w.HWND, ctypes.c_int]
    _user32.IsZoomed.argtypes = [w.HWND]
    _user32.MonitorFromWindow.argtypes = [w.HWND, w.DWORD]
    _user32.MonitorFromWindow.restype = w.HMONITOR
    _user32.GetMonitorInfoW.argtypes = [w.HMONITOR, ctypes.POINTER(_MONITORINFO)]
    _user32.EnumDisplayMonitors.argtypes = [w.HDC, ctypes.c_void_p, _MONITORENUMPROC, w.LPARAM]

    _user32.OpenClipboard.argtypes = [w.HWND]
    _user32.EmptyClipboard.restype = w.BOOL
    _user32.GetClipboardData.argtypes = [w.UINT]
    _user32.GetClipboardData.restype = w.HANDLE
    _user32.SetClipboardData.argtypes = [w.UINT, w.HANDLE]
    _user32.SetClipboardData.restype = w.HANDLE
    _kernel32.GlobalAlloc.argtypes = [w.UINT, ctypes.c_size_t]
    _kernel32.GlobalAlloc.restype = w.HGLOBAL
    _kernel32.GlobalLock.argtypes = [w.HGLOBAL]
    _kernel32.GlobalLock.restype = ctypes.c_void_p
    _kernel32.GlobalUnlock.argtypes = [w.HGLOBAL]

    def _get_all_monitors_win() -> list[tuple[int, w.RECT]]:
        mons: list[tuple[int, w.RECT]] = []

        def _cb(hmon, _hdc, _lprect, _data):
            info = _MONITORINFO()
            info.cbSize = ctypes.sizeof(info)
            if _user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
                mons.append((int(hmon), info.rcWork))
            return True

        _user32.EnumDisplayMonitors(None, None, _MONITORENUMPROC(_cb), 0)
        mons.sort(key=lambda item: (item[1].left, item[1].top))
        return mons


# --- Linux helpers ---

def _linux_get_monitors() -> list[tuple[int, int, int, int]]:
    """Return list of `(x, y, width, height)` for connected monitors via `xrandr`."""
    if not shutil.which("xrandr"):
        return []
    try:
        proc = subprocess.run(["xrandr", "--query"], capture_output=True, text=True, timeout=2.0)
        if proc.returncode != 0:
            return []
        mons: list[tuple[int, int, int, int]] = []
        for line in proc.stdout.splitlines():
            if " connected" not in line:
                continue
            m = re.search(r"(\d+)x(\d+)\+(\d+)\+(\d+)", line)
            if m:
                mw, mh, mx, my = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))
                mons.append((mx, my, mw, mh))
        mons.sort(key=lambda item: (item[0], item[1]))
        return mons
    except Exception:
        return []


def _linux_active_window_geometry() -> tuple[int, int, int, int] | None:
    if not shutil.which("xdotool"):
        return None
    try:
        proc = subprocess.run(
            ["xdotool", "getactivewindow", "getwindowgeometry", "--shell"],
            capture_output=True,
            text=True,
            timeout=2.0,
        )
        if proc.returncode != 0:
            return None
        vals: dict[str, int] = {}
        for line in proc.stdout.splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                if v.strip().lstrip("-").isdigit():
                    vals[k.strip()] = int(v.strip())
        if all(k in vals for k in ("X", "Y", "WIDTH", "HEIGHT")):
            return (vals["X"], vals["Y"], vals["WIDTH"], vals["HEIGHT"])
    except Exception:
        pass
    return None


def _execute_window_action_linux(cmd: str) -> str:
    has_wmctrl = bool(shutil.which("wmctrl"))
    has_xdotool = bool(shutil.which("xdotool"))

    if cmd == "always_on_top":
        if not has_wmctrl:
            raise RuntimeError("Install `wmctrl` for Always-on-Top window control on Linux X11")
        subprocess.run(["wmctrl", "-r", ":ACTIVE:", "-b", "toggle,above"], check=True, timeout=2.0)
        return "Toggled Always-on-Top"

    if cmd == "maximize":
        if not has_wmctrl:
            raise RuntimeError("Install `wmctrl` for Maximize window control on Linux X11")
        subprocess.run(["wmctrl", "-r", ":ACTIVE:", "-b", "toggle,maximized_vert,maximized_horz"], check=True, timeout=2.0)
        return "Toggled Maximize"

    if cmd == "minimize":
        if has_xdotool:
            subprocess.run(["xdotool", "getactivewindow", "windowminimize"], check=True, timeout=2.0)
            return "Minimized window"
        raise RuntimeError("Install `xdotool` to minimize windows on Linux X11")

    if cmd in ("snap_left", "snap_right", "snap_center", "next_monitor"):
        if not has_wmctrl:
            raise RuntimeError("Install `wmctrl` (and `xrandr`/`xdotool`) for window snapping on Linux X11")
        mons = _linux_get_monitors()
        if not mons:
            raise RuntimeError("Could not detect display geometry via `xrandr`")
        geom = _linux_active_window_geometry()
        cx = (geom[0] + geom[2] // 2) if geom else mons[0][0]
        cy = (geom[1] + geom[3] // 2) if geom else mons[0][1]
        cur_idx = 0
        for i, (mx, my, mw, mh) in enumerate(mons):
            if mx <= cx < mx + mw and my <= cy < my + mh:
                cur_idx = i
                break

        subprocess.run(["wmctrl", "-r", ":ACTIVE:", "-b", "remove,maximized_vert,maximized_horz"], timeout=2.0)

        if cmd == "next_monitor":
            if len(mons) < 2:
                return "Only 1 monitor detected"
            src = mons[cur_idx]
            dst = mons[(cur_idx + 1) % len(mons)]
            win_w = min(dst[2], max(320, geom[2] if geom else dst[2] // 2))
            win_h = min(dst[3], max(240, geom[3] if geom else dst[3] // 2))
            rel_x = ((geom[0] - src[0]) / max(1, src[2])) if geom else 0.1
            rel_y = ((geom[1] - src[1]) / max(1, src[3])) if geom else 0.1
            nx = dst[0] + max(0, min(dst[2] - win_w, int(rel_x * dst[2])))
            ny = dst[1] + max(0, min(dst[3] - win_h, int(rel_y * dst[3])))
            subprocess.run(["wmctrl", "-r", ":ACTIVE:", "-e", f"0,{nx},{ny},{win_w},{win_h}"], check=True, timeout=2.0)
            return f"Moved window -> Monitor {((cur_idx + 1) % len(mons)) + 1}"

        mx, my, mw, mh = mons[cur_idx]
        if cmd == "snap_left":
            subprocess.run(["wmctrl", "-r", ":ACTIVE:", "-e", f"0,{mx},{my},{mw // 2},{mh}"], check=True, timeout=2.0)
            return "Snapped window Left"
        if cmd == "snap_right":
            subprocess.run(
                ["wmctrl", "-r", ":ACTIVE:", "-e", f"0,{mx + mw // 2},{my},{mw - mw // 2},{mh}"],
                check=True,
                timeout=2.0,
            )
            return "Snapped window Right"
        cw, ch = int(mw * 0.72), int(mh * 0.80)
        nx, ny = mx + (mw - cw) // 2, my + (mh - ch) // 2
        subprocess.run(["wmctrl", "-r", ":ACTIVE:", "-e", f"0,{nx},{ny},{cw},{ch}"], check=True, timeout=2.0)
        return "Centered window"

    raise ValueError(f"Unknown window command: {cmd}")


def _macos_desktop_bounds() -> tuple[int, int, int, int]:
    """Return `(left, top, width, height)` of the primary macOS display workarea."""
    try:
        proc = subprocess.run(
            ["osascript", "-e", 'tell application "Finder" to get bounds of window of desktop'],
            capture_output=True,
            text=True,
            timeout=2.0,
        )
        nums = [int(x.strip()) for x in proc.stdout.strip().split(",") if x.strip().lstrip("-").isdigit()]
        if len(nums) == 4:
            l, t, r, b = nums
            top = max(t, 25)  # Menu bar height
            return (l, top, max(320, r - l), max(240, b - top))
    except Exception:
        pass
    return (0, 25, 1440, 875)


def _macos_set_front_window_frame(x: int, y: int, w_px: int, h_px: int) -> None:
    script = (
        'tell application "System Events"\n'
        '  set p to first application process whose frontmost is true\n'
        '  tell front window of p\n'
        f'    set position to {{{x}, {y}}}\n'
        f'    set size to {{{w_px}, {h_px}}}\n'
        '  end tell\n'
        'end tell'
    )
    res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=3.0)
    if res.returncode != 0:
        raise RuntimeError(
            res.stderr.strip()
            or "Window control failed (grant Accessibility permission in System Settings -> Privacy & Security)"
        )


def _execute_window_action_macos(cmd: str) -> str:
    if cmd == "always_on_top":
        raise RuntimeError("macOS does not support toggling Always-on-Top on arbitrary windows from userspace")

    if cmd == "minimize":
        script = (
            'tell application "System Events"\n'
            '  set p to first application process whose frontmost is true\n'
            '  set value of attribute "AXMinimized" of front window of p to true\n'
            'end tell'
        )
        res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=3.0)
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip() or "Failed to minimize window (check Accessibility permission)")
        return "Minimized window"

    bx, by, bw, bh = _macos_desktop_bounds()
    if cmd == "maximize":
        _macos_set_front_window_frame(bx, by, bw, bh)
        return "Maximized window"
    if cmd == "snap_left":
        _macos_set_front_window_frame(bx, by, bw // 2, bh)
        return "Snapped window Left"
    if cmd == "snap_right":
        _macos_set_front_window_frame(bx + bw // 2, by, bw - bw // 2, bh)
        return "Snapped window Right"
    if cmd == "snap_center":
        cw, ch = int(bw * 0.72), int(bh * 0.80)
        _macos_set_front_window_frame(bx + (bw - cw) // 2, by + (bh - ch) // 2, cw, ch)
        return "Centered window"
    if cmd == "next_monitor":
        raise RuntimeError("Moving windows across displays is not natively exposed by macOS System Events")

    raise ValueError(f"Unknown window command: {cmd}")


def execute_window_action(command: str) -> str:
    cmd = (command or "always_on_top").strip().lower()

    if IS_LINUX:
        return _execute_window_action_linux(cmd)

    if IS_MACOS:
        return _execute_window_action_macos(cmd)

    if not IS_WINDOWS:
        raise RuntimeError(f"Window management is not supported on {sys.platform}")

    hwnd = _user32.GetForegroundWindow()
    if not hwnd:
        return "No active window"

    if cmd == "always_on_top":
        ex = _user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        is_top = bool(ex & WS_EX_TOPMOST)
        target = HWND_NOTOPMOST if is_top else HWND_TOPMOST
        _user32.SetWindowPos(hwnd, target, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
        return "Always-on-Top OFF" if is_top else "Always-on-Top ON"

    if cmd == "maximize":
        if _user32.IsZoomed(hwnd):
            _user32.ShowWindow(hwnd, SW_RESTORE)
            return "Restored window"
        _user32.ShowWindow(hwnd, SW_MAXIMIZE)
        return "Maximized window"

    if cmd == "minimize":
        _user32.ShowWindow(hwnd, SW_MINIMIZE)
        return "Minimized window"

    if cmd in ("snap_left", "snap_right", "snap_center"):
        hmon = _user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
        info = _MONITORINFO()
        info.cbSize = ctypes.sizeof(info)
        _user32.GetMonitorInfoW(hmon, ctypes.byref(info))
        work = info.rcWork
        ww = work.right - work.left
        wh = work.bottom - work.top
        _user32.ShowWindow(hwnd, SW_RESTORE)
        if cmd == "snap_left":
            _user32.SetWindowPos(hwnd, None, work.left, work.top, ww // 2, wh, SWP_SHOWWINDOW)
            return "Snapped window Left"
        if cmd == "snap_right":
            _user32.SetWindowPos(hwnd, None, work.left + ww // 2, work.top, ww - ww // 2, wh, SWP_SHOWWINDOW)
            return "Snapped window Right"
        cw, ch = int(ww * 0.72), int(wh * 0.80)
        _user32.SetWindowPos(hwnd, None, work.left + (ww - cw) // 2, work.top + (wh - ch) // 2, cw, ch, SWP_SHOWWINDOW)
        return "Centered window"

    if cmd == "next_monitor":
        mons = _get_all_monitors_win()
        if len(mons) < 2:
            return "Only 1 monitor detected"
        cur_mon = int(_user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST))
        idx = next((i for i, (hm, _) in enumerate(mons) if hm == cur_mon), 0)
        _, src_work = mons[idx]
        _, dst_work = mons[(idx + 1) % len(mons)]
        was_max = bool(_user32.IsZoomed(hwnd))
        rect = w.RECT()
        _user32.GetWindowRect(hwnd, ctypes.byref(rect))
        _user32.ShowWindow(hwnd, SW_RESTORE)
        src_w = max(1, src_work.right - src_work.left)
        src_h = max(1, src_work.bottom - src_work.top)
        dst_w = max(1, dst_work.right - dst_work.left)
        dst_h = max(1, dst_work.bottom - dst_work.top)
        rel_x = (rect.left - src_work.left) / src_w
        rel_y = (rect.top - src_work.top) / src_h
        win_w = min(dst_w, max(320, rect.right - rect.left))
        win_h = min(dst_h, max(240, rect.bottom - rect.top))
        nx = dst_work.left + max(0, min(dst_w - win_w, int(rel_x * dst_w)))
        ny = dst_work.top + max(0, min(dst_h - win_h, int(rel_y * dst_h)))
        _user32.SetWindowPos(hwnd, None, nx, ny, win_w, win_h, SWP_SHOWWINDOW)
        if was_max:
            _user32.ShowWindow(hwnd, SW_MAXIMIZE)
        return f"Moved window -> Monitor {((idx + 1) % len(mons)) + 1}"

    raise ValueError(f"Unknown window command: {cmd}")


def clipboard_get() -> str:
    if IS_WINDOWS:
        if not _user32.OpenClipboard(None):
            return ""
        try:
            h = _user32.GetClipboardData(CF_UNICODETEXT)
            if not h:
                return ""
            ptr = _kernel32.GlobalLock(h)
            if not ptr:
                return ""
            try:
                return ctypes.wstring_at(ptr)
            finally:
                _kernel32.GlobalUnlock(h)
        finally:
            _user32.CloseClipboard()

    if IS_LINUX:
        candidates: list[list[str]] = []
        if os.environ.get("WAYLAND_DISPLAY") and shutil.which("wl-paste"):
            candidates.append(["wl-paste", "--no-newline"])
        if shutil.which("xclip"):
            candidates.append(["xclip", "-selection", "clipboard", "-o"])
        if shutil.which("xsel"):
            candidates.append(["xsel", "--clipboard", "--output"])
        if shutil.which("wl-paste") and ["wl-paste", "--no-newline"] not in candidates:
            candidates.append(["wl-paste", "--no-newline"])
        for cmd in candidates:
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=2.0)
                if proc.returncode == 0:
                    return proc.stdout
            except Exception:
                continue
        return ""

    if IS_MACOS:
        try:
            proc = subprocess.run(["pbpaste"], capture_output=True, text=True, timeout=2.0)
            if proc.returncode == 0:
                return proc.stdout
        except Exception:
            pass
        return ""

    return ""


def clipboard_set(text: str) -> None:
    data = str(text)
    if IS_MACOS:
        try:
            subprocess.run(["pbcopy"], input=data.encode("utf-8"), timeout=2.0)
        except Exception:
            pass
        return

    if IS_WINDOWS:
        encoded = (data + "\0").encode("utf-16-le")
        if not _user32.OpenClipboard(None):
            return
        try:
            _user32.EmptyClipboard()
            hmem = _kernel32.GlobalAlloc(GMEM_MOVEABLE, len(encoded))
            if not hmem:
                return
            ptr = _kernel32.GlobalLock(hmem)
            if not ptr:
                _kernel32.GlobalFree(hmem)
                return
            ctypes.memmove(ptr, encoded, len(encoded))
            _kernel32.GlobalUnlock(hmem)
            if not _user32.SetClipboardData(CF_UNICODETEXT, hmem):
                _kernel32.GlobalFree(hmem)
        finally:
            _user32.CloseClipboard()
        return

    if IS_LINUX:
        candidates: list[list[str]] = []
        if os.environ.get("WAYLAND_DISPLAY") and shutil.which("wl-copy"):
            candidates.append(["wl-copy"])
        if shutil.which("xclip"):
            candidates.append(["xclip", "-selection", "clipboard"])
        if shutil.which("xsel"):
            candidates.append(["xsel", "--clipboard", "--input"])
        if shutil.which("wl-copy") and ["wl-copy"] not in candidates:
            candidates.append(["wl-copy"])
        for cmd in candidates:
            try:
                proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                assert proc.stdin is not None
                proc.stdin.write(data.encode("utf-8"))
                proc.stdin.close()
                # wl-copy and xclip may stay resident to serve paste requests; reap asynchronously to avoid zombies
                try:
                    proc.wait(timeout=0.4)
                except subprocess.TimeoutExpired:
                    threading.Thread(target=proc.wait, daemon=True).start()
                return
            except Exception:
                continue
