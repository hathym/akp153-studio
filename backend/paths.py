"""Runtime path resolution for both source checkouts and frozen Nuitka/PyInstaller builds."""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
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
        cand = Path(raw)
        if not cand.is_file() and not cand.is_absolute():
            found = shutil.which(raw)
            if found:
                return Path(found).resolve()
            return Path(sys.executable).resolve()
        return cand.resolve()
    exe = Path(sys.executable).resolve()
    pythonw = exe.with_name("pythonw.exe")
    return pythonw if pythonw.is_file() else exe


def _is_writable_target(path: Path) -> bool:
    """Return True if files can actually be created inside `path` (or its parent if not yet created)."""
    probe_dir = path if path.is_dir() else path.parent
    try:
        if not probe_dir.is_dir():
            return False
        fd, tmp_name = tempfile.mkstemp(prefix=".akp153_probe_", dir=str(probe_dir))
        os.close(fd)
        os.unlink(tmp_name)
        return True
    except OSError:
        return False


def _is_portable_data_dir(exe_dir: Path, portable_dir: Path) -> bool:
    """Enable portable mode only when explicitly opted-in (or an existing/empty writable Studio data dir)."""
    if (exe_dir / "portable.flag").exists():
        return _is_writable_target(portable_dir)
    if not portable_dir.is_dir():
        return False
    if (portable_dir / "config.json").is_file():
        return _is_writable_target(portable_dir)
    try:
        is_empty = not any(portable_dir.iterdir())
    except OSError:
        return False
    return is_empty and _is_writable_target(portable_dir)


def get_data_dir() -> Path:
    """Writable directory for user config, uploaded icons, icon packs, and WebView storage.

    Resolution order:
    1. `AKP153_DATA_DIR` environment variable override.
    2. Source checkout (`not is_frozen()`): `<repo>/data`.
    3. Frozen portable mode: `<exe_dir>/data` if `portable.flag` exists next to the executable,
       or if `<exe_dir>/data` is writable and either empty or already contains `config.json`.
    4. Frozen default: `%APPDATA%\\AKP153Studio` on Windows, `~/Library/Application Support/AKP153Studio` on macOS, `$XDG_CONFIG_HOME/akp153-studio` on Linux (falling back to temp dir if read-only).
    """
    override = os.environ.get("AKP153_DATA_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve()

    if not is_frozen():
        return get_bundle_dir() / "data"

    exe_dir = get_launch_executable().parent
    portable_dir = exe_dir / "data"
    if _is_portable_data_dir(exe_dir, portable_dir):
        return portable_dir

    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA", "").strip()
        default_dir = Path(appdata) / "AKP153Studio" if appdata else (Path.home() / ".akp153-studio")
    elif sys.platform == "darwin":
        default_dir = Path.home() / "Library" / "Application Support" / "AKP153Studio"
    else:
        xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
        default_dir = (
            Path(xdg).expanduser() / "akp153-studio"
            if xdg
            else (Path.home() / ".config" / "akp153-studio")
        )

    try:
        default_dir.mkdir(parents=True, exist_ok=True)
        if _is_writable_target(default_dir):
            return default_dir
    except OSError:
        pass
    return Path(tempfile.gettempdir()) / "akp153-studio"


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
