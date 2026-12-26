"""Native Win32 Window Management & Clipboard helpers for AKP153 Studio."""

from __future__ import annotations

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


def _get_all_monitors() -> list[tuple[int, w.RECT]]:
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


def execute_window_action(command: str) -> str:
    hwnd = _user32.GetForegroundWindow()
    if not hwnd:
        return "No active window"

    cmd = (command or "always_on_top").strip().lower()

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
        mons = _get_all_monitors()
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


def clipboard_set(text: str) -> None:
    data = str(text)
    encoded = (data + "\0").encode("utf-16-le")
    if not _user32.OpenClipboard(None):
        return
    try:
        _user32.EmptyClipboard()
        hmem = _kernel32.GlobalAlloc(GMEM_MOVEABLE, len(encoded))
        if not hmem:
            return
        ptr = _kernel32.GlobalLock(hmem)
        if ptr:
            ctypes.memmove(ptr, encoded, len(encoded))
            _kernel32.GlobalUnlock(hmem)
            _user32.SetClipboardData(CF_UNICODETEXT, hmem)
    finally:
        _user32.CloseClipboard()
