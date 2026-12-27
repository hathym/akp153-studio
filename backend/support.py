"""Local setup state, stable release checks and shareable diagnostic summaries."""

import json
import re
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from . import __version__, config_store
from .paths import is_frozen

LATEST = "https://api.github.com/repos/hathym/akp153-studio/releases/latest"
RELEASES = "https://github.com/hathym/akp153-studio/releases/tag/v"


def version_tuple(tag):
    if not isinstance(tag, str) or not re.fullmatch(r"v?[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}", tag):
        raise ValueError("Expected a stable version number.")
    return tuple(map(int, tag.removeprefix("v").split(".")))


def latest_version():
    response = httpx.get(LATEST, headers={"User-Agent": f"AKP153-Studio/{__version__}",
                                         "Accept": "application/vnd.github+json"}, timeout=8.0)
    response.raise_for_status()
    release = response.json()
    if not isinstance(release, dict) or release.get("draft") or release.get("prerelease"):
        raise ValueError("Expected a public stable release.")
    tag = release.get("tag_name")
    version_tuple(tag)
    return tag.removeprefix("v")


class StudioSupport:
    def __init__(self, path: Path, fresh: bool):
        self.path = path
        self._lock = threading.RLock()
        self._checking = threading.Lock()
        self._last_attempt = None
        self._prefs = dict(setup_complete=not fresh, automatic=False, latest="", checked_at=0)
        if path.is_file():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(raw, dict):
                    return
                for field in ("setup_complete", "automatic"):
                    if type(raw.get(field)) is bool:
                        self._prefs[field] = raw[field]
                if raw.get("latest"):
                    version_tuple(raw["latest"])
                    if type(raw.get("checked_at")) is int:
                        self._prefs.update(latest=raw["latest"], checked_at=raw["checked_at"])
            except (OSError, ValueError):
                pass
        elif fresh:
            self._save({})

    def _save(self, patch):
        with self._lock:
            candidate = {**self._prefs, **patch}
            config_store._write(self.path, json.dumps(candidate, indent=2).encode())
            self._prefs = candidate
            return self.status()

    def configure(self, patch):
        if not isinstance(patch, dict) or not patch or any(
            key not in ("automatic", "setup_complete") or type(value) is not bool
            for key, value in patch.items()
        ):
            raise ValueError("Invalid setup preferences.")
        return self._save(patch)

    def status(self):
        with self._lock:
            prefs = dict(self._prefs)
        latest = prefs["latest"]
        available = bool(latest and version_tuple(latest) > version_tuple(__version__))
        return {**prefs, "current": __version__, "available": available,
                "url": RELEASES + latest if available else ""}

    def check(self, manual=False):
        with self._checking:
            status = self.status()
            if not manual:
                if not status["automatic"] or 0 <= time.time() - status["checked_at"] < 86400:
                    return status
                if self._last_attempt is not None and time.monotonic() - self._last_attempt < 3600:
                    return status
            self._last_attempt = time.monotonic()
            version = latest_version()
            return self._save({"latest": version, "checked_at": int(time.time())})


def usb_diagnosis(device, platform):
    if device["connected"]:
        return "asleep" if device["asleep"] else "connected"
    error = (device.get("error") or "").lower()
    if any(fragment in error for fragment in ("permission", "denied", "not permitted", "winerror 5", "privilege")):
        return "permissions" if platform in ("linux", "darwin") else "access"
    if any(fragment in error for fragment in ("busy", "in use", "sharing", "winerror 32")):
        return "busy"
    if device.get("available_devices"):
        return "open_failed" if error else "detected"
    return "scan_failed" if error else "missing"


def diagnostics(engine, *, refresh=False):
    """Build from an allowlist. Never serialize settings, log messages or raw device info."""
    device = engine.device_status(refresh=refresh)
    plugins = engine.plugins.list_plugins_state()
    items = plugins["plugins"]
    node = plugins["runtime"]["node"]
    with engine._lock:
        errors = sum(entry.get("level") == "error" for entry in engine.logs)
    info = device.get("info") or {}
    tally = engine.obs_tally.get_state()
    return {
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "version": __version__, "platform": sys.platform, "packaged": is_frozen(),
        "python": ".".join(map(str, sys.version_info[:3])),
        "usb": usb_diagnosis(device, sys.platform),
        "detected": len(device["available_devices"]),
        "protocol": info.get("protocol_version") if info.get("protocol_version") in (1, 3) else None,
        "obs": "connected" if tally["connected"] else
               ("disconnected" if engine.config.get("obs", {}).get("tally_enabled") else "off"),
        "plugins": {"installed": len(items), "running": sum(bool(p["connected"]) for p in items),
                    "errors": sum(bool(p["last_error"]) for p in items)},
        "node_major": int(node.get("major") or 0) if node.get("available") else 0,
        "companion": bool(engine.config.get("lan_access")),
        "recent_errors": errors,
    }
