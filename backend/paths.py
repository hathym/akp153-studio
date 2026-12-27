"""Runtime path resolution for both source checkouts and frozen Nuitka/PyInstaller builds."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def is_frozen() -> bool:
    """Return True when running inside a Nuitka or PyInstaller frozen executable."""
    return bool(getattr(sys, "frozen", False) or "__compiled__" in globals())


def get_bundle_dir() -> Path:
    """Directory containing bundled read-only resources (e.g. `static/`)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass).resolve()
    return Path(__file__).resolve().parent.parent


def get_launch_executable() -> Path:
    """Path to the user-facing executable for startup registry & subprocesses."""
    if is_frozen():
        # Inside a Linux AppImage, APPIMAGE points to the outer .AppImage file
        # rather than the ephemeral /tmp/.mount_* mountpoint.
        appimage = os.environ.get("APPIMAGE", "").strip()
        if appimage:
            return Path(appimage).resolve()
        # Under Nuitka --onefile, sys.argv[0] points to the outer standalone .exe
        # (whereas sys.executable may point inside the extracted cache directory).
        raw = sys.argv[0] if sys.argv and sys.argv[0] else sys.executable
        return Path(raw).resolve()
    exe = Path(sys.executable).resolve()
    pythonw = exe.with_name("pythonw.exe")
    return pythonw if pythonw.is_file() else exe


def get_data_dir() -> Path:
    """Writable directory for user config, uploaded icons, icon packs, and WebView storage.

    Resolution order:
    1. `AKP153_DATA_DIR` environment variable override.
    2. Source checkout (`not is_frozen()`): `<repo>/data`.
    3. Frozen portable mode: `<exe_dir>/data` if that folder (or `portable.flag`) exists next to the `.exe`.
    4. Frozen default: `%APPDATA%\\AKP153Studio` on Windows, `~/Library/Application Support/AKP153Studio` on macOS, `$XDG_CONFIG_HOME/akp153-studio` on Linux.
    """
    override = os.environ.get("AKP153_DATA_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve()

    if not is_frozen():
        return get_bundle_dir() / "data"

    exe_dir = get_launch_executable().parent
    portable_dir = exe_dir / "data"
    if portable_dir.is_dir() or (exe_dir / "portable.flag").exists():
        return portable_dir

    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA", "").strip()
        if appdata:
            return Path(appdata) / "AKP153Studio"
    elif sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "AKP153Studio"
    else:
        xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
        if xdg:
            return Path(xdg).expanduser() / "akp153-studio"
        return Path.home() / ".config" / "akp153-studio"
    return Path.home() / ".akp153-studio"


def ensure_comtypes_cache_dir() -> None:
    """Direct comtypes generated wrappers to a writable cache when frozen on Windows."""
    if sys.platform != "win32" or not is_frozen():
        return
    try:
        import comtypes.client

        cache_dir = get_data_dir() / "comtypes_cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        comtypes.client.gen_dir = str(cache_dir)
    except Exception:
        pass
