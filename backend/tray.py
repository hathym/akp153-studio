"""Windows System Tray icon (pystray) and Start-with-Windows registry toggle."""

from __future__ import annotations

import os
import sys
import threading
import webbrowser
from pathlib import Path
from typing import Callable, Optional

from PIL import Image, ImageDraw

STARTUP_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
STARTUP_APP_NAME = "AKP153Studio"


def get_start_with_windows() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP_REG_PATH, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, STARTUP_APP_NAME)
            return bool(val)
    except OSError:
        return False


def set_start_with_windows(enabled: bool, project_root: Path) -> bool:
    if sys.platform != "win32":
        return False
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            pythonw = Path(sys.executable).with_name("pythonw.exe")
            exe = str(pythonw if pythonw.is_file() else sys.executable)
            script = str((project_root / "run.py").resolve())
            cmd = f'"{exe}" "{script}" --no-browser --tray'
            winreg.SetValueEx(key, STARTUP_APP_NAME, 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(key, STARTUP_APP_NAME)
            except FileNotFoundError:
                pass
    return get_start_with_windows()


def _build_tray_icon_image() -> Image.Image:
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([2, 2, 61, 61], radius=16, fill=(23, 23, 23, 255))
    colors = [
        (255, 120, 79, 255),
        (255, 120, 79, 255),
        (229, 245, 188, 255),
        (255, 120, 79, 255),
        (255, 120, 79, 255),
        (229, 245, 188, 255),
    ]
    pad = 12
    gap = 4
    cw = (size - 2 * pad - 2 * gap) // 3
    ch = (size - 2 * pad - gap) // 2
    idx = 0
    for r in range(2):
        for c in range(3):
            x0 = pad + c * (cw + gap)
            y0 = pad + r * (ch + gap)
            draw.rounded_rectangle([x0, y0, x0 + cw, y0 + ch], radius=4, fill=colors[idx])
            idx += 1
    return img


class StudioTray:
    """Runs a background Windows system tray icon without blocking uvicorn."""

    def __init__(
        self,
        url: str,
        on_toggle_sleep: Optional[Callable[[], None]] = None,
        on_quit: Optional[Callable[[], None]] = None,
    ) -> None:
        self.url = url
        self.on_toggle_sleep = on_toggle_sleep
        self.on_quit = on_quit
        self._icon = None

    def start_background(self) -> None:
        try:
            import pystray
        except Exception:
            return

        def _open(_icon, _item) -> None:
            webbrowser.open(self.url)

        def _sleep(_icon, _item) -> None:
            if self.on_toggle_sleep:
                self.on_toggle_sleep()

        def _quit(icon, _item) -> None:
            icon.stop()
            if self.on_quit:
                self.on_quit()
            else:
                os._exit(0)

        menu = pystray.Menu(
            pystray.MenuItem("Open AKP153 Studio", _open, default=True),
            pystray.MenuItem("Toggle Deck Sleep", _sleep),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", _quit),
        )
        self._icon = pystray.Icon("AKP153Studio", _build_tray_icon_image(), "AKP153 Studio", menu)
        threading.Thread(target=self._icon.run, name="akp153-tray", daemon=True).start()

    def stop(self) -> None:
        if self._icon is not None:
            try:
                self._icon.stop()
            except Exception:
                pass
            self._icon = None
