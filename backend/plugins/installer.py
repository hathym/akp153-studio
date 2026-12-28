"""Zip-Slip-safe .streamDeckPlugin installer, local plugin scanner, registry & global settings store."""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path
from typing import Any, Optional

from .manifest import PluginManifest, load_plugin_manifest

MAX_PLUGIN_UNCOMPRESSED_BYTES = 250 * 1024 * 1024  # 250 MB zip-bomb guard
MAX_PLUGIN_MEMBER_BYTES = 100 * 1024 * 1024  # 100 MB single-file guard


def _external_plugin_roots() -> list[tuple[Path, str]]:
    roots: list[tuple[Path, str]] = []
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA", "").strip()
        if appdata:
            roots.append((Path(appdata) / "Elgato" / "StreamDeck" / "Plugins", "elgato"))
            roots.append((Path(appdata) / "HotSpot" / "StreamDock" / "plugins", "ajazz"))
            roots.append((Path(appdata) / "opendeck" / "plugins", "opendeck"))
        roots.append((Path(r"C:\Program Files (x86)\Stream Dock AJAZZ Global\plugins"), "ajazz"))
        roots.append((Path(r"C:\Program Files\Stream Dock AJAZZ Global\plugins"), "ajazz"))
    elif sys.platform == "darwin":
        home = Path.home()
        roots.append((home / "Library" / "Application Support" / "com.elgato.StreamDeck" / "Plugins", "elgato"))
        roots.append((home / "Library" / "Application Support" / "opendeck" / "plugins", "opendeck"))
    else:
        xdg = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
        roots.append((xdg / "opendeck" / "plugins", "opendeck"))
        roots.append((Path.home() / ".local" / "share" / "opendeck" / "plugins", "opendeck"))
    return roots


class PluginInstaller:
    """Manages installed `.sdPlugin` directories, registry prefs, and isolated global settings."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.plugins_dir = data_dir / "plugins"
        self.plugins_dir.mkdir(parents=True, exist_ok=True)
        self.registry_path = data_dir / "plugins_registry.json"
        self.global_settings_path = data_dir / "plugin_global_settings.json"
        self._lock = threading.RLock()
        self._registry: dict[str, dict[str, Any]] = self._load_json(self.registry_path)
        self._global_settings: dict[str, dict[str, Any]] = self._load_json(self.global_settings_path)

    def _load_json(self, path: Path) -> dict[str, Any]:
        if path.is_file():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    return raw
            except Exception:
                pass
        return {}

    def _save_json(self, path: Path, data: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f".{path.name}.{os.getpid()}.{time.time_ns()}.tmp")
        payload = json.dumps(data, indent=2).encode("utf-8")
        try:
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            try:
                with os.fdopen(fd, "wb") as stream:
                    stream.write(payload)
                    stream.flush()
            except Exception:
                try:
                    os.close(fd)
                except OSError:
                    pass
                raise
            if os.name == "posix":
                try:
                    os.chmod(tmp, 0o600)
                except OSError:
                    pass
            os.replace(tmp, path)
        except Exception:
            tmp.unlink(missing_ok=True)
            raise

    # --- Registry & Global Settings ---
    def get_prefs(self, plugin_id: str) -> dict[str, Any]:
        with self._lock:
            entry = self._registry.get(plugin_id)
            if isinstance(entry, dict):
                return dict(entry)
            return {"enabled": True, "auto_start": False, "source": "studio"}

    def set_prefs(self, plugin_id: str, **kwargs: Any) -> dict[str, Any]:
        with self._lock:
            entry = self._registry.setdefault(plugin_id, {"enabled": True, "auto_start": False, "source": "studio"})
            for k, v in kwargs.items():
                if v is not None:
                    entry[k] = v
            self._save_json(self.registry_path, self._registry)
            return dict(entry)

    def get_global_settings(self, plugin_uuid: str) -> dict[str, Any]:
        with self._lock:
            val = self._global_settings.get(plugin_uuid)
            return dict(val) if isinstance(val, dict) else {}

    def set_global_settings(self, plugin_uuid: str, settings: dict[str, Any]) -> None:
        with self._lock:
            self._global_settings[plugin_uuid] = dict(settings) if isinstance(settings, dict) else {}
            self._save_json(self.global_settings_path, self._global_settings)

    # --- Discovery ---
    def discover_installed(self) -> list[PluginManifest]:
        manifests: list[PluginManifest] = []
        if not self.plugins_dir.is_dir():
            return manifests
        for entry in sorted(self.plugins_dir.iterdir()):
            if not entry.is_dir():
                continue
            if not (entry / "manifest.json").is_file():
                continue
            try:
                manifests.append(load_plugin_manifest(entry))
            except Exception:
                continue
        return manifests

    def resolve_plugin_file(self, plugin_id: str, rel_path: str) -> Optional[Path]:
        """Resolve a static file inside `data/plugins/<plugin_id>/` safely."""
        if not plugin_id or plugin_id in {".", ".."} or "/" in plugin_id or "\\" in plugin_id or ".." in plugin_id:
            return None
        root = self.plugins_dir.resolve()
        pdir = (self.plugins_dir / plugin_id).resolve()
        if pdir == root:
            return None
        try:
            pdir.relative_to(root)
        except ValueError:
            return None
        if not pdir.is_dir():
            return None

        clean_rel = str(rel_path or "").replace("\\", "/").lstrip("/")
        if not clean_rel or ".." in Path(clean_rel).parts:
            return None
        target = (pdir / clean_rel).resolve()
        try:
            target.relative_to(pdir)
        except ValueError:
            return None
        return target if target.is_file() else None

    def scan_external_plugins(self) -> list[dict[str, Any]]:
        """Scan standard Elgato / Stream Dock AJAZZ / OpenDeck plugin folders (read-only)."""
        installed_ids = {p.name for p in self.plugins_dir.iterdir() if p.is_dir()} if self.plugins_dir.is_dir() else set()
        found: list[dict[str, Any]] = []
        seen_paths: set[str] = set()
        for root, source in _external_plugin_roots():
            if not root.is_dir():
                continue
            for entry in sorted(root.iterdir()):
                if not entry.is_dir() or not (entry / "manifest.json").is_file():
                    continue
                key = str(entry.resolve())
                if key in seen_paths:
                    continue
                seen_paths.add(key)
                try:
                    m = load_plugin_manifest(entry)
                    found.append({
                        "id": m.plugin_id,
                        "uuid": m.uuid,
                        "name": m.name,
                        "author": m.author,
                        "version": m.version,
                        "runtime_kind": m.runtime_kind,
                        "source": source,
                        "path": key,
                        "already_installed": m.plugin_id in installed_ids,
                        "actions_count": len(m.actions),
                    })
                except Exception:
                    continue
        return found

    def _ensure_executable_bit(self, manifest: PluginManifest) -> None:
        if sys.platform == "win32" or manifest.runtime_kind != "native" or not manifest.code_path:
            return
        target = manifest.plugin_dir / manifest.code_path
        if target.is_file():
            try:
                mode = target.stat().st_mode
                target.chmod(mode | stat.S_IXUSR)
            except OSError:
                pass

    def _copy_safe_tree(self, src: Path, dest: Path) -> None:
        """Copy directory tree while skipping any symlinks whose target escapes src."""
        src_root = src.resolve()

        def _ignore(dirpath: str, names: list[str]) -> set[str]:
            ignored: set[str] = set()
            base = Path(dirpath)
            for name in names:
                cand = base / name
                if cand.is_symlink():
                    try:
                        cand.resolve().relative_to(src_root)
                    except (ValueError, OSError):
                        ignored.add(name)
            return ignored

        shutil.copytree(src, dest, ignore=_ignore)

    # --- Install / Uninstall ---
    def import_archive(
        self,
        filename: str,
        raw_bytes: bytes,
        *,
        enable: bool = True,
        source: str = "upload",
    ) -> PluginManifest:
        """Extract a `.streamDeckPlugin` or `.zip` archive safely into `data/plugins/`."""
        with tempfile.TemporaryDirectory(prefix="akp153_plugin_") as tmp:
            tmp_root = Path(tmp).resolve()
            with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
                total_uncompressed = 0
                for member in zf.infolist():
                    if member.is_dir():
                        continue
                    if member.file_size > MAX_PLUGIN_MEMBER_BYTES:
                        raise ValueError("Archive contains a file larger than 100 MB")

                    rel = member.filename.replace("\\", "/").lstrip("/")
                    if not rel or ".." in Path(rel).parts:
                        continue
                    # Skip macOS AppleDouble junk directories
                    if rel.startswith("__MACOSX/") or "/__MACOSX/" in rel:
                        continue
                    out_path = (tmp_root / rel).resolve()
                    try:
                        out_path.relative_to(tmp_root)
                    except ValueError:
                        continue
                    out_path.parent.mkdir(parents=True, exist_ok=True)
                    member_bytes = 0
                    with zf.open(member, "r") as src_stream, out_path.open("wb") as dst_stream:
                        while True:
                            chunk = src_stream.read(65536)
                            if not chunk:
                                break
                            member_bytes += len(chunk)
                            total_uncompressed += len(chunk)
                            if member_bytes > MAX_PLUGIN_MEMBER_BYTES:
                                raise ValueError("Archive contains a file larger than 100 MB")
                            if total_uncompressed > MAX_PLUGIN_UNCOMPRESSED_BYTES:
                                raise ValueError("Archive exceeds 250 MB uncompressed size limit")
                            dst_stream.write(chunk)
                    # Preserve owner executable bit from Unix ZIP attributes when present
                    if sys.platform != "win32":
                        unix_mode = (member.external_attr >> 16) & 0o777
                        if unix_mode & stat.S_IXUSR:
                            try:
                                out_path.chmod(out_path.stat().st_mode | stat.S_IXUSR)
                            except OSError:
                                pass

            # Locate manifest.json at root, depth-1, or depth-2 (wrapped release archives)
            extracted_plugin_dir: Optional[Path] = None
            if (tmp_root / "manifest.json").is_file():
                extracted_plugin_dir = tmp_root
                stem = re.sub(r"[^a-zA-Z0-9._-]+", "_", Path(filename).stem).strip("_") or "plugin"
                folder_name = stem if stem.endswith(".sdPlugin") else f"{stem}.sdPlugin"
            else:
                sd_dirs = [p for p in sorted(tmp_root.iterdir()) if p.is_dir() and (p / "manifest.json").is_file()]
                if not sd_dirs:
                    for parent in sorted(tmp_root.iterdir()):
                        if parent.is_dir():
                            sd_dirs.extend(
                                p for p in sorted(parent.iterdir()) if p.is_dir() and (p / "manifest.json").is_file()
                            )
                if not sd_dirs:
                    raise ValueError("No manifest.json found in .streamDeckPlugin archive")
                extracted_plugin_dir = sd_dirs[0]
                clean_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", extracted_plugin_dir.name).strip("_") or "plugin"
                folder_name = clean_name if clean_name.endswith(".sdPlugin") else f"{clean_name}.sdPlugin"

            # Validate manifest before installing
            load_plugin_manifest(extracted_plugin_dir)

            root = self.plugins_dir.resolve()
            dest = (self.plugins_dir / folder_name).resolve()
            if dest == root:
                raise ValueError("Invalid plugin folder name")
            dest.relative_to(root)
            if dest.exists():
                shutil.rmtree(dest)
            self._copy_safe_tree(extracted_plugin_dir, dest)

        manifest = load_plugin_manifest(dest)
        self._ensure_executable_bit(manifest)
        self.set_prefs(manifest.plugin_id, enabled=enable, source=source)
        return manifest

    def import_from_directory(self, src_path: Path, *, enable: bool = True, source: str = "local") -> PluginManifest:
        """Copy an existing `.sdPlugin` folder into `data/plugins/` after validating manifest.json."""
        src = src_path.resolve()
        if not src.is_dir() or not (src / "manifest.json").is_file():
            raise ValueError(f"Not a valid .sdPlugin directory: {src}")
        load_plugin_manifest(src)
        clean_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", src.name).strip("_") or "plugin"
        folder_name = clean_name if clean_name.endswith(".sdPlugin") else f"{clean_name}.sdPlugin"
        root = self.plugins_dir.resolve()
        dest = (self.plugins_dir / folder_name).resolve()
        if dest == root:
            raise ValueError("Invalid plugin folder name")
        dest.relative_to(root)
        if dest == src:
            manifest = load_plugin_manifest(dest)
            self.set_prefs(manifest.plugin_id, enabled=enable, source=source)
            return manifest
        if dest.exists():
            shutil.rmtree(dest)
        self._copy_safe_tree(src, dest)
        manifest = load_plugin_manifest(dest)
        self._ensure_executable_bit(manifest)
        self.set_prefs(manifest.plugin_id, enabled=enable, source=source)
        return manifest

    def uninstall_plugin(self, plugin_id: str) -> bool:
        if not plugin_id or plugin_id in {".", ".."} or "/" in plugin_id or "\\" in plugin_id or ".." in plugin_id:
            return False
        root = self.plugins_dir.resolve()
        dest = (self.plugins_dir / plugin_id).resolve()
        if dest == root:
            return False
        try:
            dest.relative_to(root)
        except ValueError:
            return False
        removed = False
        if dest.is_dir():
            shutil.rmtree(dest, ignore_errors=True)
            removed = True
        with self._lock:
            if plugin_id in self._registry:
                self._registry.pop(plugin_id, None)
                self._save_json(self.registry_path, self._registry)
                removed = True
        return removed
