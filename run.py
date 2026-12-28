"""Launch AKP153 Studio — Native Desktop Window (pywebview), System Tray & Hardware Controller."""

from __future__ import annotations

import os
import runpy
import sys


def _maybe_run_user_script() -> None:
    """Fast-path for frozen `--run-script <path> [args...]` used by Python file actions."""
    if len(sys.argv) >= 3 and sys.argv[1] == "--run-script":
        script_path = sys.argv[2]
        sys.argv = [script_path, *sys.argv[3:]]
        runpy.run_path(script_path, run_name="__main__")
        sys.exit(0)


_maybe_run_user_script()

import argparse
import socket
import threading
import time
import urllib.request
import webbrowser
from typing import Any

import uvicorn

from backend.paths import get_data_dir, is_frozen
from backend.server import app, engine, set_studio_url
from backend.tray import StudioTray, save_app_icon_ico, save_app_icon_png


def _configure_headless_stdio() -> bool:
    """Redirect None stdout/stderr in windowed (--windows-console-mode=disable) builds.

    Returns True when running without an attached console.
    """
    headless = sys.stdout is None or sys.stderr is None
    if headless:
        try:
            log_dir = get_data_dir()
            log_dir.mkdir(parents=True, exist_ok=True)
            log_file = open(log_dir / "studio.log", "a", encoding="utf-8", buffering=1)
        except OSError:
            log_file = open(os.devnull, "w", encoding="utf-8")
        if sys.stdout is None:
            sys.stdout = log_file
        if sys.stderr is None:
            sys.stderr = log_file
    return headless


def _wait_for_port(host: str, port: int, timeout: float = 8.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((host, port), timeout=0.2):
                return True
        except OSError:
            time.sleep(0.05)
    return False


def _is_studio_already_running(host: str, port: int) -> bool:
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"http://{host}:{port}/api/state", timeout=0.4) as resp:
            return resp.status == 200
    except Exception:
        return False


def _has_linux_webview_backend() -> bool:
    """Return True if a graphical display and GTK/Qt webview backend are available on Linux."""
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return False
    for mod in ("gi", "qtpy", "PyQt6", "PyQt5", "PySide6"):
        try:
            __import__(mod)
            return True
        except Exception:
            continue
    return False


def _run_with_native_window(
    *,
    bind_host: str,
    browser_host: str,
    port: int,
    url: str,
    start_hidden: bool,
    enable_tray: bool,
    log_config: Any,
) -> bool:
    """Start uvicorn in the background and run the native WebView window on the main thread.

    Returns False if pywebview (or its Linux GUI toolkit) is unavailable so the caller can fall back to browser mode.
    """
    if sys.platform.startswith("linux") and not _has_linux_webview_backend():
        return False
    try:
        import webview
    except Exception:
        return False

    config = uvicorn.Config(
        app,
        host=bind_host,
        port=port,
        log_level="warning",
        log_config=log_config,
    )
    server = uvicorn.Server(config)
    server.install_signal_handlers = lambda: None  # type: ignore[method-assign]

    server_thread = threading.Thread(target=server.run, name="akp153-uvicorn", daemon=True)
    server_thread.start()
    _wait_for_port(browser_host, port, timeout=8.0)

    quitting = threading.Event()
    window = webview.create_window(
        "AKP153 Studio",
        url,
        width=1380,
        height=880,
        min_size=(960, 640),
        hidden=start_hidden,
        background_color="#0b0f19",
    )

    def _show_window() -> None:
        try:
            window.show()
            window.restore()
        except Exception:
            webbrowser.open(url)

    def _open_browser() -> None:
        webbrowser.open(url)

    def _quit_all() -> None:
        quitting.set()
        try:
            window.destroy()
        except Exception:
            pass
        server.should_exit = True
        try:
            engine.stop()
        except Exception:
            pass
        os._exit(0)

    # On macOS, AppKit forbids running a pystray menu bar item on a background thread alongside pywebview's Cocoa loop;
    # closing the window quits cleanly unless the user runs in `--browser` mode where the menu bar icon owns the main thread.
    allow_bg_tray = enable_tray and sys.platform != "darwin"

    if allow_bg_tray:
        def _on_closing() -> bool:
            if quitting.is_set():
                return True
            try:
                window.hide()
            except Exception:
                pass
            return False

        window.events.closing += _on_closing

    tray: StudioTray | None = None
    if allow_bg_tray:
        tray = StudioTray(
            url=url,
            on_open_window=_show_window,
            on_open_browser=_open_browser,
            on_toggle_sleep=lambda: engine.toggle_sleep(),
            on_quit=_quit_all,
        )
        tray.start_background()

    storage_dir = get_data_dir() / "webview"
    storage_dir.mkdir(parents=True, exist_ok=True)
    icon_path: Any = None
    try:
        if sys.platform == "win32":
            p = get_data_dir() / "akp153_studio.ico"
            if not p.is_file():
                save_app_icon_ico(p)
            icon_path = p
        else:
            p = get_data_dir() / "akp153_studio.png"
            if not p.is_file():
                save_app_icon_png(p)
            icon_path = p
    except Exception:
        icon_path = None

    start_kwargs: dict[str, Any] = {
        "private_mode": False,
        "storage_path": str(storage_dir),
    }
    if sys.platform == "win32":
        start_kwargs["gui"] = "edgechromium"
    if icon_path is not None:
        start_kwargs["icon"] = str(icon_path)

    print(f"AKP153 Studio running at {url} (native desktop window, bound to {bind_host}:{port})", flush=True)
    try:
        try:
            webview.start(**start_kwargs)
        except TypeError:
            # Older pywebview versions may not accept `icon` on Windows
            start_kwargs.pop("icon", None)
            webview.start(**start_kwargs)
    finally:
        quitting.set()
        if tray is not None:
            tray.stop()
        server.should_exit = True
        engine.stop()

    return True


def main() -> None:
    headless = _configure_headless_stdio()

    parser = argparse.ArgumentParser(description="AKP153 Studio — Desktop UI & Python Controller for Ajazz AKP153")
    parser.add_argument("--host", default="", help="Bind host (default: 0.0.0.0 when LAN Companion is enabled, else 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765)")
    parser.add_argument("--lan", action="store_true", help="Bind to 0.0.0.0 for phone/tablet LAN Companion access")
    parser.add_argument("--browser", action="store_true", help="Open in default web browser instead of native desktop window")
    parser.add_argument("--window", action="store_true", help="Force native desktop window (overrides saved browser setting)")
    parser.add_argument("--no-window", action="store_true", help="Start minimized to system tray without showing a window")
    parser.add_argument("--no-browser", action="store_true", help="Do not automatically open the browser or window on launch")
    parser.add_argument("--tray", action="store_true", default=True, help="Show system tray icon")
    parser.add_argument("--no-tray", action="store_true", help="Disable system tray icon")
    args = parser.parse_args()

    lan_enabled = args.lan or bool(engine.config.get("lan_access"))
    bind_host = args.host or ("0.0.0.0" if lan_enabled else "127.0.0.1")
    browser_host = "127.0.0.1" if bind_host == "0.0.0.0" else bind_host
    url = f"http://{browser_host}:{args.port}"
    set_studio_url(url)

    linux_headless = sys.platform.startswith("linux") and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
    enable_tray = args.tray and not args.no_tray and not linux_headless
    start_hidden = args.no_window or args.no_browser or linux_headless
    use_browser = args.browser or linux_headless or (bool(engine.config.get("open_in_browser")) and not args.window)

    # Single-instance guard: if AKP153 Studio is already running on this port, open its UI and exit.
    if _is_studio_already_running(browser_host, args.port):
        if not start_hidden:
            webbrowser.open(url)
        return

    log_config = None if (headless or is_frozen()) else uvicorn.config.LOGGING_CONFIG

    if not use_browser:
        started_native = _run_with_native_window(
            bind_host=bind_host,
            browser_host=browser_host,
            port=args.port,
            url=url,
            start_hidden=start_hidden,
            enable_tray=enable_tray,
            log_config=log_config,
        )
        if started_native:
            return

    # Browser mode (explicit `--browser`, saved setting, or fallback if pywebview isn't installed)
    if not start_hidden:
        def _open() -> None:
            if _wait_for_port(browser_host, args.port, timeout=6.0):
                webbrowser.open(url)

        threading.Thread(target=_open, daemon=True).start()

    tray: StudioTray | None = None
    if enable_tray:
        tray = StudioTray(
            url=url,
            on_open_window=lambda: webbrowser.open(url),
            on_open_browser=lambda: webbrowser.open(url),
            on_toggle_sleep=lambda: engine.toggle_sleep(),
            on_quit=lambda: (engine.stop(), os._exit(0)),
        )
        if sys.platform == "darwin":
            # On macOS, run uvicorn in a background thread so pystray's Cocoa status bar item runs on the main thread.
            config = uvicorn.Config(app, host=bind_host, port=args.port, log_level="warning", log_config=log_config)
            server = uvicorn.Server(config)
            server.install_signal_handlers = lambda: None  # type: ignore[method-assign]
            threading.Thread(target=server.run, name="akp153-uvicorn", daemon=True).start()
            print(f"AKP153 Studio running at {url} (macOS browser + menu bar mode, bound to {bind_host}:{args.port})", flush=True)
            if tray.run_blocking():
                server.should_exit = True
                engine.stop()
                return
            # Fallback if pystray couldn't start
            try:
                while not server.should_exit:
                    time.sleep(0.5)
            except KeyboardInterrupt:
                server.should_exit = True
                engine.stop()
            return
        tray.start_background()

    print(f"AKP153 Studio running at {url} (browser mode, bound to {bind_host}:{args.port})", flush=True)
    try:
        uvicorn.run(app, host=bind_host, port=args.port, log_level="warning", log_config=log_config)
    finally:
        if tray is not None:
            tray.stop()


if __name__ == "__main__":
    main()
