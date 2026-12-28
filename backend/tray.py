"""Cross-platform System Tray icon (pystray) and Start-at-login toggle (Windows Registry, Linux XDG Autostart & macOS LaunchAgent)."""

from __future__ import annotations

import os
import plistlib
import shlex
import sys
import threading
import webbrowser
from pathlib import Path
from typing import Any, Callable, Optional

from PIL import Image, ImageDraw

from .paths import get_launch_executable, is_frozen

STARTUP_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
STARTUP_APP_NAME = "AKP153Studio"
MACOS_LAUNCH_AGENT_LABEL = "com.akp153studio.app"


def _desktop_quote(arg: str) -> str:
    """Escape an argument for a Freedesktop .desktop Exec= line (double quotes only)."""
    escaped = arg.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$").replace("`", "\\`").replace("%", "%%")
    if any(c in arg for c in (' ', '\t', '"', "'", '\\', '$', '`', ';', '&', '|', '<', '>', '(', ')', '*', '?')):
        return f'"{escaped}"'
    return escaped


def _linux_autostart_file() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    base = Path(xdg).expanduser() if xdg else (Path.home() / ".config")
    return base / "autostart" / "akp153-studio.desktop"


def _macos_launch_agent_file() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{MACOS_LAUNCH_AGENT_LABEL}.plist"


def get_start_with_windows() -> bool:
    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP_REG_PATH, 0, winreg.KEY_READ) as key:
                val, _ = winreg.QueryValueEx(key, STARTUP_APP_NAME)
                return bool(val)
        except OSError:
            return False
    if sys.platform.startswith("linux"):
        return _linux_autostart_file().is_file()
    if sys.platform == "darwin":
        return _macos_launch_agent_file().is_file()
    return False


def set_start_with_windows(enabled: bool, project_root: Path) -> bool:
    if sys.platform == "win32":
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                exe = str(get_launch_executable())
                if is_frozen():
                    cmd = f'"{exe}" --no-window --tray'
                else:
                    script = str((project_root / "run.py").resolve())
                    cmd = f'"{exe}" "{script}" --no-window --tray'
                winreg.SetValueEx(key, STARTUP_APP_NAME, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, STARTUP_APP_NAME)
                except FileNotFoundError:
                    pass
        return get_start_with_windows()

    if sys.platform.startswith("linux"):
        desktop_file = _linux_autostart_file()
        if enabled:
            desktop_file.parent.mkdir(parents=True, exist_ok=True)
            exe = str(get_launch_executable())
            if is_frozen():
                exec_line = f"{_desktop_quote(exe)} --no-window --tray"
            else:
                script = str((project_root / "run.py").resolve())
                exec_line = f"{_desktop_quote(exe)} {_desktop_quote(script)} --no-window --tray"
            desktop_file.write_text(
                "[Desktop Entry]\n"
                "Type=Application\n"
                "Version=1.0\n"
                "Name=AKP153 Studio\n"
                "Comment=Controller and Web Studio for Ajazz AKP153 macro decks\n"
                f"Exec={exec_line}\n"
                "Terminal=false\n"
                "X-GNOME-Autostart-enabled=true\n",
                encoding="utf-8",
            )
        else:
            try:
                desktop_file.unlink(missing_ok=True)
            except OSError:
                pass
        return get_start_with_windows()

    if sys.platform == "darwin":
        plist_file = _macos_launch_agent_file()
        if enabled:
            plist_file.parent.mkdir(parents=True, exist_ok=True)
            exe = str(get_launch_executable())
            if is_frozen():
                prog_args = [exe, "--no-window", "--tray"]
            else:
                script = str((project_root / "run.py").resolve())
                prog_args = [exe, script, "--no-window", "--tray"]
            plist_data = {
                "Label": MACOS_LAUNCH_AGENT_LABEL,
                "ProgramArguments": prog_args,
                "RunAtLoad": True,
                "KeepAlive": False,
                "WorkingDirectory": str(project_root.resolve()),
            }
            plist_file.write_bytes(plistlib.dumps(plist_data))
        else:
            try:
                plist_file.unlink(missing_ok=True)
            except OSError:
                pass
        return get_start_with_windows()

    return False


def _build_tray_icon_image(size: int = 64) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    scale = size / 64.0
    margin = max(1, round(2 * scale))
    radius = max(2, round(16 * scale))
    draw.rounded_rectangle([margin, margin, size - margin - 1, size - margin - 1], radius=radius, fill=(23, 23, 23, 255))
    colors = [
        (255, 120, 79, 255),
        (255, 120, 79, 255),
        (229, 245, 188, 255),
        (255, 120, 79, 255),
        (255, 120, 79, 255),
        (229, 245, 188, 255),
    ]
    pad = max(2, round(12 * scale))
    gap = max(1, round(4 * scale))
    cw = (size - 2 * pad - 2 * gap) // 3
    ch = (size - 2 * pad - gap) // 2
    cell_r = max(1, round(4 * scale))
    idx = 0
    for r in range(2):
        for c in range(3):
            x0 = pad + c * (cw + gap)
            y0 = pad + r * (ch + gap)
            draw.rounded_rectangle([x0, y0, x0 + cw, y0 + ch], radius=cell_r, fill=colors[idx])
            idx += 1
    return img


def save_app_icon_ico(dest: Path) -> Path:
    """Write a multi-resolution Windows .ico matching the AKP153 Studio brand mark."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    base = _build_tray_icon_image(256)
    base.save(dest, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return dest


def save_app_icon_png(dest: Path, size: int = 256) -> Path:
    """Write a square PNG app icon (used on Linux desktop windows)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    _build_tray_icon_image(size).save(dest, format="PNG")
    return dest


def save_app_icon_icns(dest: Path) -> Path:
    """Write a native multi-resolution macOS .icns icon matching the AKP153 Studio brand mark."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    base = _build_tray_icon_image(1024)
    base.save(dest, format="ICNS")
    return dest


class StudioTray:
    """Runs a background system tray icon without blocking uvicorn or pywebview."""

    def __init__(
        self,
        url: str,
        on_open_window: Optional[Callable[[], None]] = None,
        on_open_browser: Optional[Callable[[], None]] = None,
        on_toggle_sleep: Optional[Callable[[], None]] = None,
        on_quit: Optional[Callable[[], None]] = None,
    ) -> None:
        self.url = url
        self.on_open_window = on_open_window
        self.on_open_browser = on_open_browser
        self.on_toggle_sleep = on_toggle_sleep
        self.on_quit = on_quit
        self._icon = None

    def _build_icon(self) -> Any:
        try:
            import pystray
        except Exception:
            return None

        def _open_window(_icon, _item) -> None:
            if self.on_open_window:
                self.on_open_window()
            else:
                webbrowser.open(self.url)

        def _open_browser(_icon, _item) -> None:
            if self.on_open_browser:
                self.on_open_browser()
            else:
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

        items = [
            pystray.MenuItem("Open AKP153 Studio", _open_window, default=True),
            pystray.MenuItem("Open in Default Browser", _open_browser),
            pystray.MenuItem("Toggle Deck Sleep", _sleep),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", _quit),
        ]
        menu = pystray.Menu(*items)
        try:
            return pystray.Icon("AKP153Studio", _build_tray_icon_image(64), "AKP153 Studio", menu)
        except Exception:
            return None

    def start_background(self) -> None:
        # macOS AppKit forbids creating NSStatusItem on a background thread; use run_blocking() on main thread instead.
        if sys.platform == "darwin":
            return
        if sys.platform.startswith("linux") and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            return
        icon = self._build_icon()
        if icon is None:
            return
        self._icon = icon

        def _run_safe(ic: Any = icon) -> None:
            try:
                ic.run()
            except Exception:
                pass

        threading.Thread(target=_run_safe, name="akp153-tray", daemon=True).start()

    def run_blocking(self) -> bool:
        """Run the system tray loop on the calling (main) thread — required on macOS AppKit."""
        self._icon = self._build_icon()
        if self._icon is None:
            return False
        try:
            self._icon.run()
            return True
        except Exception:
            return False

    def stop(self) -> None:
        if self._icon is not None:
            try:
                self._icon.stop()
            except Exception:
                pass
            self._icon = None
