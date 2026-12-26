"""Launch AKP153 Studio Web UI, System Tray & Hardware Controller."""

from __future__ import annotations

import argparse
import os
import threading
import time
import webbrowser

import uvicorn

from backend.server import engine
from backend.tray import StudioTray


def main() -> None:
    parser = argparse.ArgumentParser(description="AKP153 Studio — Web UI & Python Controller for Ajazz AKP153")
    parser.add_argument("--host", default="", help="Bind host (default: 0.0.0.0 when LAN Companion is enabled, else 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765)")
    parser.add_argument("--lan", action="store_true", help="Bind to 0.0.0.0 for phone/tablet LAN Companion access")
    parser.add_argument("--no-browser", action="store_true", help="Do not automatically open the browser")
    parser.add_argument("--tray", action="store_true", default=True, help="Show Windows system tray icon")
    parser.add_argument("--no-tray", action="store_true", help="Disable Windows system tray icon")
    args = parser.parse_args()

    lan_enabled = args.lan or bool(engine.config.get("lan_access"))
    bind_host = args.host or ("0.0.0.0" if lan_enabled else "127.0.0.1")
    browser_host = "127.0.0.1" if bind_host == "0.0.0.0" else bind_host
    url = f"http://{browser_host}:{args.port}"
    if not args.no_browser:
        def _open() -> None:
            time.sleep(0.9)
            webbrowser.open(url)
        threading.Thread(target=_open, daemon=True).start()

    tray: StudioTray | None = None
    if args.tray and not args.no_tray:
        tray = StudioTray(
            url=url,
            on_toggle_sleep=lambda: engine.toggle_sleep(),
            on_quit=lambda: (engine.stop(), os._exit(0)),
        )
        tray.start_background()

    print(f"AKP153 Studio running at {url} (bound to {bind_host}:{args.port})", flush=True)
    try:
        uvicorn.run("backend.server:app", host=bind_host, port=args.port, log_level="warning")
    finally:
        if tray is not None:
            tray.stop()


if __name__ == "__main__":
    main()
