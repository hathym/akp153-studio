"""User-initiated OpenAction archive checks and staged plugin replacements."""

import hashlib
import re
import tempfile
from pathlib import Path

from .catalog import download_openaction_plugin, fetch_openaction_catalog
from .installer import PluginInstaller
from .manifest import load_plugin_manifest


def version_key(value):
    match = re.fullmatch(r"[vV]?(\d+(?:\.\d+){0,3})(?:\+[a-zA-Z0-9.-]+)?", value.strip())
    if not match:
        raise ValueError(f"Cannot compare version {value!r}. Check the publisher's release notes.")
    parts = tuple(map(int, match[1].split(".")))
    return parts + (0,) * (4 - len(parts))


def _replace(manager, current, staged, root):
    pid = current.plugin_id
    dest = current.plugin_dir
    # Keep the recovery copy outside temporary storage if rollback itself fails.
    backup = manager.data_dir / (root.name + "-previous")
    with manager._lock:
        if manager.manifests.get(pid) is not current:
            raise ValueError("Installation changed. Check for updates again.")
        proc = manager.processes[pid]
        restart = proc.is_alive() or proc.pid is not None
        manager._updating.add(pid)
    try:
        proc.stop()
        dest.rename(backup)
        try:
            staged.plugin_dir.rename(dest)
            installed = load_plugin_manifest(dest)
            if installed.uuid != current.uuid or installed.version != staged.version:
                raise ValueError("Installed manifest did not match the preview.")
            manager.reload_manifests()
            if pid not in manager.manifests:
                raise ValueError("Could not reload the updated plugin.")
            with manager._lock:
                updated_proc = manager.processes.get(pid)
            if updated_proc is not None:
                updated_proc.reset_crash_history()
        except Exception:
            if dest.exists():
                try:
                    dest.rename(root / "failed")
                except OSError as exc:
                    raise RuntimeError(f"Restore the previous plugin from {backup}") from exc
            try:
                backup.rename(dest)
            except OSError as exc:
                raise RuntimeError(f"Restore the previous plugin from {backup}") from exc
            manager.reload_manifests()
            raise
    finally:
        with manager._lock:
            manager._updating.discard(pid)
        if restart:
            manager.ensure_plugin_running(pid)
        manager._broadcast_plugins()
    try:
        backup.rename(root / "previous")
    except OSError:
        pass
    manager.engine.add_log("ok", f"Updated {current.name} from {current.version} to {staged.version}")


def check_update(manager, pid, *, digest=None):
    """Apply only on a second request for the exact archive shown to the user."""
    with manager._lock:
        current = manager.manifests.get(pid)
    if current is None:
        raise ValueError("Plugin is no longer installed.")
    catalog = fetch_openaction_catalog(force_refresh=digest is None)
    source = manager.installer.get_prefs(pid).get("catalog_id")
    if not source:
        source = next((key for key in (current.uuid, pid.removesuffix(".sdPlugin"), pid)
                       if key in catalog), None)
    if not source or source not in catalog:
        raise ValueError("No matching OpenAction listing. Check with the original publisher.")
    filename, raw = download_openaction_plugin(source)
    fingerprint = hashlib.sha256(raw).hexdigest()
    if digest is not None and digest != fingerprint:
        raise ValueError("The download changed. Check for updates again.")
    # Keep staging on the installation volume for directory renames.
    with tempfile.TemporaryDirectory(dir=manager.data_dir, prefix="update-") as tmp:
        root = Path(tmp)
        staged = PluginInstaller(root).import_archive(filename, raw, enable=False)
        if staged.uuid != current.uuid:
            raise ValueError("The downloaded plugin ID differs from the installed plugin.")
        available = version_key(staged.version) > version_key(current.version)
        if available and staged.runtime_kind == "unsupported":
            raise ValueError("The new release has no compatible entry point on this system.")
        result = dict(current=current.version, latest=staged.version, available=available,
                      digest=fingerprint, source=source, author=staged.author)
        if digest is not None:
            if not available:
                raise ValueError("Only newer versions can be installed.")
            with manager._install_lock:
                _replace(manager, current, staged, root)
        return result
