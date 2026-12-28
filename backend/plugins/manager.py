"""Central Elgato Stream Deck plugin manager bridging manifests, WS host, processes, and StudioEngine."""

from __future__ import annotations

import asyncio
import copy
import json
from functools import wraps
import platform
import re
import sys
import threading
import time
import urllib.parse
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from PIL import Image

from ..driver import COLS, ROWS
from ..models import new_id
from .installer import PluginInstaller
from .manifest import CURRENT_ELGATO_OS, PluginActionDef, PluginManifest
from .runtime import PluginProcess, detect_node_runtime
from .svg_render import decode_plugin_image, has_svg_renderer
from .ws_host import ElgatoWsHost


@dataclass
class _VisibleContext:
    slot_key: int
    plugin_id: str
    plugin_uuid: str
    action_uuid: str
    context_id: str
    state: int
    settings: dict[str, Any]
    title: str


@dataclass
class _RuntimeVisual:
    image_all: Optional[Image.Image] = None
    images_by_state: dict[int, Optional[Image.Image]] = None  # type: ignore[assignment]
    title_all: Optional[str] = None
    titles_by_state: dict[int, Optional[str]] = None  # type: ignore[assignment]
    state_override: Optional[int] = None
    alert_until: float = 0.0
    ok_until: float = 0.0

    def __post_init__(self) -> None:
        if self.images_by_state is None:
            self.images_by_state = {}
        if self.titles_by_state is None:
            self.titles_by_state = {}


def _serialized_install(method):
    @wraps(method)
    def locked(self, *args, **kwargs):
        with self._install_lock:
            return method(self, *args, **kwargs)
    return locked


class PluginManager:
    """Owns installed Elgato plugins, their WebSocket host, runtime visuals, and event routing."""

    VIRTUAL_DEVICE_ID = "akp153-studio-device-0"

    def __init__(self, engine: Any, data_dir: Path) -> None:
        self.engine = engine
        self.data_dir = data_dir
        self.installer = PluginInstaller(data_dir)
        self._install_lock = threading.RLock()
        self._updating: set[str] = set()
        self._lock = threading.RLock()

        self.manifests: dict[str, PluginManifest] = {}  # plugin_id -> manifest
        self._uuid_to_id: dict[str, str] = {}  # plugin_uuid -> plugin_id
        self.processes: dict[str, PluginProcess] = {}  # plugin_id -> PluginProcess
        self._node_info: dict[str, Any] = detect_node_runtime(data_dir)

        self._visible_by_context: dict[str, _VisibleContext] = {}
        self._visible_by_slot: dict[int, str] = {}
        self._visuals: dict[str, _RuntimeVisual] = {}
        self._active_pis: dict[str, tuple[str, str]] = {}  # context_id -> (plugin_uuid, action_uuid)
        self._running_apps_snapshot: set[str] = set()
        self._timers: set[threading.Timer] = set()
        self._stopped = False

        self.ws_host = ElgatoWsHost(
            on_plugin_registered=self._on_plugin_registered,
            on_plugin_disconnected=self._on_plugin_disconnected,
            on_pi_registered=self._on_pi_registered,
            on_pi_disconnected=self._on_pi_disconnected,
            on_message=self._on_ws_message,
            validate_registration=self._validate_ws_registration,
        )

        self.reload_manifests()

    def _validate_ws_registration(self, role: str, cid: str) -> bool:
        if role == "plugin":
            with self._lock:
                return cid in self._uuid_to_id
        if role == "pi":
            with self._lock:
                if cid in self._visible_by_context or cid in self._active_pis:
                    return True
            return self._find_slot_by_context(cid) is not None
        return False

    def _schedule_timer(self, delay: float, fn: Any) -> None:
        with self._lock:
            if self._stopped:
                return
            timer_ref: list[threading.Timer] = []

            def _wrapped() -> None:
                with self._lock:
                    if timer_ref:
                        self._timers.discard(timer_ref[0])
                    if self._stopped:
                        return
                try:
                    fn()
                except Exception:
                    pass

            t = threading.Timer(delay, _wrapped)
            t.daemon = True
            timer_ref.append(t)
            self._timers.add(t)
        t.start()

    def _cancel_timers(self) -> None:
        with self._lock:
            timers = list(self._timers)
            self._timers.clear()
        for t in timers:
            try:
                t.cancel()
            except Exception:
                pass

    # --- Startup & Shutdown ---
    def reload_manifests(self) -> None:
        found = self.installer.discover_installed()
        stale_procs: list[PluginProcess] = []
        with self._lock:
            self.manifests.clear()
            self._uuid_to_id.clear()
            for m in found:
                self.manifests[m.plugin_id] = m
                self._uuid_to_id[m.uuid] = m.plugin_id
                self._uuid_to_id[m.plugin_id] = m.plugin_id
                if m.plugin_id not in self.processes:
                    self.processes[m.plugin_id] = PluginProcess(
                        m,
                        on_status_change=self._notify_plugin_status_change,
                        on_exit=self._on_process_exit,
                    )
                else:
                    self.processes[m.plugin_id].manifest = m
            # Collect removed processes and stop them outside self._lock to avoid AB-BA deadlock
            for stale_id in list(self.processes.keys()):
                if stale_id not in self.manifests:
                    stale_procs.append(self.processes.pop(stale_id))
            # Evict stale visuals for uninstalled plugins
            active_pids = set(self.manifests.keys())
            for ctx_id, vc in list(self._visible_by_context.items()):
                if vc.plugin_id not in active_pids:
                    self._visuals.pop(ctx_id, None)
        for proc in stale_procs:
            proc.stop()

    def refresh_node_runtime(self) -> dict[str, Any]:
        info = detect_node_runtime(self.data_dir)
        with self._lock:
            self._node_info = info
        return dict(info)

    async def start_async(self) -> int:
        with self._lock:
            self._stopped = False
        port = await self.ws_host.start_in_loop()
        self.refresh_node_runtime()
        self.reload_manifests()
        # Start auto_start plugins + plugins used by active visible slots
        self._start_auto_plugins()
        self.sync_visible_slots(self.engine.get_active_slots_dict())
        return port

    def start(self, loop: Optional[asyncio.AbstractEventLoop] = None) -> int:
        with self._lock:
            self._stopped = False
        if loop is not None and not self.ws_host.is_running:
            self.ws_host.start(loop)
        self.refresh_node_runtime()
        self.reload_manifests()
        self._start_auto_plugins()
        self.sync_visible_slots(self.engine.get_active_slots_dict())
        return self.ws_host.port

    async def stop_async(self) -> None:
        with self._lock:
            self._stopped = True
            procs = list(self.processes.values())
            self._visible_by_context.clear()
            self._visible_by_slot.clear()
            self._active_pis.clear()
        self._cancel_timers()
        for proc in procs:
            proc.stop()
        await self.ws_host.stop_async()

    def stop(self) -> None:
        with self._lock:
            self._stopped = True
            procs = list(self.processes.values())
            self._visible_by_context.clear()
            self._visible_by_slot.clear()
            self._active_pis.clear()
        self._cancel_timers()
        for proc in procs:
            proc.stop()
        self.ws_host.stop()

    def _start_auto_plugins(self) -> None:
        if not self.ws_host.is_running:
            return
        with self._lock:
            ids = list(self.manifests.keys())
        for pid in ids:
            prefs = self.installer.get_prefs(pid)
            if prefs.get("enabled", True) and prefs.get("auto_start", False):
                self.ensure_plugin_running(pid)

    # --- Info JSON Builder ---
    def build_info_payload(self, manifest: Optional[PluginManifest] = None) -> dict[str, Any]:
        dev_name = "AKP153 Studio Deck"
        dev_id = self.VIRTUAL_DEVICE_ID
        try:
            st = self.engine.device_status()
            if st.get("info") and st["info"].get("name"):
                dev_name = str(st["info"]["name"])
            if st.get("info") and st["info"].get("serial"):
                dev_id = f"akp153-{st['info']['serial']}"
        except Exception:
            pass

        info: dict[str, Any] = {
            "application": {
                "font": "Segoe UI" if sys.platform == "win32" else ("San Francisco" if sys.platform == "darwin" else "Sans"),
                "language": "en",
                "platform": CURRENT_ELGATO_OS,
                "platformVersion": platform.release() or "10.0",
                "version": "6.8.1.21263",
            },
            "plugin": {
                "uuid": manifest.uuid if manifest else "",
                "version": manifest.version if manifest else "1.0.0",
            },
            "devicePixelRatio": 2,
            "colors": {
                "buttonPressedBackgroundColor": "#303030",
                "buttonPressedBorderColor": "#646464",
                "buttonPressedTextColor": "#969696",
                "disabledColor": "#F7821B59",
                "highlightColor": "#FF784F",
                "mouseDownColor": "#E5633B",
            },
            "devices": [
                {
                    "id": dev_id,
                    "name": dev_name,
                    "size": {"columns": COLS, "rows": ROWS},
                    "type": 0,  # Stream Deck Classic keypad controller
                }
            ],
        }
        return info

    def _device_id(self) -> str:
        try:
            st = self.engine.device_status()
            if st.get("info") and st["info"].get("serial"):
                return f"akp153-{st['info']['serial']}"
        except Exception:
            pass
        return self.VIRTUAL_DEVICE_ID

    # --- Plugin Process Management ---
    def ensure_plugin_running(self, plugin_id: str) -> bool:
        if not self.ws_host.is_running:
            return False
        with self._lock:
            if plugin_id in self._updating:
                return False
            manifest = self.manifests.get(plugin_id)
            proc = self.processes.get(plugin_id)
            node_info = dict(self._node_info)
        if manifest is None or proc is None:
            return False
        prefs = self.installer.get_prefs(plugin_id)
        if not prefs.get("enabled", True):
            return False
        if proc.is_alive():
            return True
        if proc.status == "crashed":
            return False

        info_json = json.dumps(self.build_info_payload(manifest))
        return proc.start(port=self.ws_host.port, info_json=info_json, node_info=node_info)

    def enable_plugin(self, plugin_id: str, enabled: bool) -> dict[str, Any]:
        self.installer.set_prefs(plugin_id, enabled=bool(enabled))
        with self._lock:
            proc = self.processes.get(plugin_id)
            visible_uses = any(vc.plugin_id == plugin_id for vc in self._visible_by_context.values())
        if enabled:
            if proc is not None:
                proc.reset_crash_history()
            # Start immediately if any visible slot uses it or auto_start is set
            prefs = self.installer.get_prefs(plugin_id)
            if prefs.get("auto_start") or visible_uses:
                self.ensure_plugin_running(plugin_id)
        else:
            if proc is not None:
                proc.stop()
        self._notify_plugin_status_change(plugin_id)
        return self.get_plugin_state(plugin_id) or {}

    def restart_plugin(self, plugin_id: str) -> dict[str, Any]:
        with self._lock:
            proc = self.processes.get(plugin_id)
        if proc is not None:
            proc.stop()
            proc.reset_crash_history()
        self.installer.set_prefs(plugin_id, enabled=True)
        self.ensure_plugin_running(plugin_id)
        self._notify_plugin_status_change(plugin_id)
        return self.get_plugin_state(plugin_id) or {}

    def set_auto_start(self, plugin_id: str, auto_start: bool) -> dict[str, Any]:
        self.installer.set_prefs(plugin_id, auto_start=bool(auto_start))
        if auto_start:
            self.ensure_plugin_running(plugin_id)
        self._notify_plugin_status_change(plugin_id)
        return self.get_plugin_state(plugin_id) or {}

    def _stop_all_matching_for_overwrite(self, hint_name: str = "") -> list[str]:
        """Stop running plugins that may be overwritten during re-import."""
        stopped: list[str] = []
        with self._lock:
            items = list(self.processes.items())
        clean = re.sub(r"[^a-zA-Z0-9._-]+", "_", Path(hint_name).stem).strip("_") if hint_name else ""
        candidates = {hint_name, clean, f"{clean}.sdPlugin"} if hint_name else set()
        for pid, proc in items:
            if (not candidates or pid in candidates) and proc.is_alive():
                proc.stop()
                stopped.append(pid)
        return stopped

    @_serialized_install
    def import_archive(self, filename: str, raw_bytes: bytes, *, catalog_id: str = "") -> dict[str, Any]:
        source = "openaction" if catalog_id else "upload"
        # Stop matching running plugin before overwriting its directory (avoids Windows file locks)
        self._stop_all_matching_for_overwrite(catalog_id or filename)
        manifest = self.installer.import_archive(filename, raw_bytes, enable=True, source=source)
        self.installer.set_prefs(manifest.plugin_id, catalog_id=catalog_id)
        self.reload_manifests()
        self.engine.add_log("ok", f"Installed Elgato plugin: {manifest.name} v{manifest.version}")
        self._notify_plugin_status_change(manifest.plugin_id)
        return self.get_plugin_state(manifest.plugin_id) or manifest.to_summary_dict()

    @_serialized_install
    def import_local_directory(self, path_str: str) -> dict[str, Any]:
        self._stop_all_matching_for_overwrite(Path(path_str).name)
        manifest = self.installer.import_from_directory(Path(path_str), enable=True, source="local")
        self.reload_manifests()
        self.engine.add_log("ok", f"Imported Elgato plugin: {manifest.name} v{manifest.version}")
        self._notify_plugin_status_change(manifest.plugin_id)
        return self.get_plugin_state(manifest.plugin_id) or manifest.to_summary_dict()

    @_serialized_install
    def uninstall_plugin(self, plugin_id: str) -> bool:
        with self._lock:
            proc = self.processes.get(plugin_id)
            stale_ctxs = [ctx for ctx, vc in self._visible_by_context.items() if vc.plugin_id == plugin_id]
        if proc is not None:
            proc.stop()
        removed = self.installer.uninstall_plugin(plugin_id)
        with self._lock:
            for ctx in stale_ctxs:
                self._visuals.pop(ctx, None)
        self.reload_manifests()
        if removed:
            self.engine.add_log("info", f"Uninstalled plugin: {plugin_id}")
            self._broadcast_plugins()
        return removed

    def get_plugin_logs(self, plugin_id: str) -> list[dict[str, str]]:
        with self._lock:
            proc = self.processes.get(plugin_id)
        return proc.get_logs() if proc is not None else []

    def send_deep_link(self, plugin_id: str, url: str) -> bool:
        """Dispatch an OpenAction / Stream Deck `didReceiveDeepLink` event to a plugin."""
        with self._lock:
            manifest = self.manifests.get(plugin_id)
        if manifest is None:
            return False
        self.ensure_plugin_running(plugin_id)
        return self.ws_host.send_to_plugin(
            manifest.uuid,
            {"event": "didReceiveDeepLink", "payload": {"url": str(url)}},
        )

    def notify_title_changed(self, slot_key: int, slot_cfg: dict[str, Any]) -> None:
        """Emit `titleParametersDidChange` when the user edits a plugin slot's title/style."""
        act = slot_cfg.get("action") or {}
        if (act.get("type") or "") != "elgato_plugin":
            return
        params = act.get("params") or {}
        plugin_id = str(params.get("plugin_id") or "")
        action_uuid = str(params.get("action_uuid") or "")
        ctx_id = str(params.get("context_id") or "")
        if not plugin_id or not action_uuid or not ctx_id:
            return
        with self._lock:
            manifest = self.manifests.get(plugin_id)
        if manifest is None or not self.ws_host.is_plugin_connected(manifest.uuid):
            return
        style = slot_cfg.get("style") or {}
        self.ws_host.send_to_plugin(
            manifest.uuid,
            {
                "action": action_uuid,
                "event": "titleParametersDidChange",
                "context": ctx_id,
                "device": self._device_id(),
                "payload": {
                    "controller": "Keypad",
                    "coordinates": self._coords(slot_key),
                    "settings": params.get("settings") if isinstance(params.get("settings"), dict) else {},
                    "state": int(params.get("state") or 0),
                    "title": str(style.get("title") or ""),
                    "titleParameters": {
                        "fontFamily": "",
                        "fontSize": 12,
                        "fontStyle": "",
                        "fontUnderline": False,
                        "showTitle": style.get("show_title", True) is not False,
                        "titleAlignment": str(style.get("text_align") or "bottom"),
                        "titleColor": str(style.get("fg") or "#ffffff"),
                    },
                },
            },
        )

    # --- State Serialization for UI ---
    def get_plugin_state(self, plugin_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            m = self.manifests.get(plugin_id)
            proc = self.processes.get(plugin_id)
        if m is None:
            return None
        prefs = self.installer.get_prefs(plugin_id)
        data = m.to_summary_dict()
        data["enabled"] = bool(prefs.get("enabled", True))
        data["auto_start"] = bool(prefs.get("auto_start", False))
        data["source"] = str(prefs.get("source") or "studio")
        data["status"] = proc.status if proc is not None else "stopped"
        data["connected"] = self.ws_host.is_plugin_connected(m.uuid)
        data["pid"] = proc.pid if proc is not None else None
        data["last_error"] = proc.last_error if proc is not None else ""
        return data

    def list_plugins_state(self) -> dict[str, Any]:
        with self._lock:
            ids = sorted(self.manifests.keys())
            node_info = dict(self._node_info)
        items = [st for pid in ids if (st := self.get_plugin_state(pid)) is not None]
        return {
            "plugins": items,
            "runtime": {
                "node": node_info,
                "svg_supported": has_svg_renderer(),
                "ws_port": self.ws_host.port,
            },
        }

    def _notify_plugin_status_change(self, _plugin_id: str) -> None:
        self._broadcast_plugins()

    def _broadcast_plugins(self) -> None:
        try:
            self.engine._broadcast("plugins", self.list_plugins_state())
        except Exception:
            pass

    def _on_process_exit(self, plugin_id: str, _code: int) -> None:
        with self._lock:
            if self._stopped:
                return
            proc = self.processes.get(plugin_id)
            visible_uses = any(vc.plugin_id == plugin_id for vc in self._visible_by_context.values())
        if proc is not None and visible_uses and proc.can_auto_restart():
            prefs = self.installer.get_prefs(plugin_id)
            if prefs.get("enabled", True):
                self._schedule_timer(2.0, lambda: self.ensure_plugin_running(plugin_id))

    # --- Visibility & Context Lifecycle ---
    def _coords(self, slot_key: int) -> dict[str, int]:
        return {"column": int(slot_key) % COLS, "row": int(slot_key) // COLS}

    def sync_visible_slots(self, active_slots: dict[str, Any]) -> None:
        """Diff active page/folder slots and emit `willDisappear` / `willAppear` events."""
        next_by_ctx: dict[str, _VisibleContext] = {}
        next_by_slot: dict[int, str] = {}

        with self._lock:
            for key_str, slot_cfg in (active_slots or {}).items():
                if not isinstance(slot_cfg, dict):
                    continue
                act = slot_cfg.get("action") or {}
                if (act.get("type") or "") != "elgato_plugin":
                    continue
                params = act.get("params") or {}
                plugin_id = str(params.get("plugin_id") or "").strip()
                action_uuid = str(params.get("action_uuid") or "").strip()
                if not plugin_id or not action_uuid:
                    continue
                manifest = self.manifests.get(plugin_id)
                if manifest is None:
                    continue
                ctx_id = str(params.get("context_id") or "").strip()
                if not ctx_id:
                    ctx_id = new_id("ctx")
                    params["context_id"] = ctx_id
                try:
                    slot_key = int(key_str)
                except ValueError:
                    continue
                settings = params.get("settings") if isinstance(params.get("settings"), dict) else {}
                try:
                    state_idx = int(params.get("state") or 0)
                except (TypeError, ValueError):
                    state_idx = 0
                title = str((slot_cfg.get("style") or {}).get("title") or "")
                vc = _VisibleContext(
                    slot_key=slot_key,
                    plugin_id=plugin_id,
                    plugin_uuid=manifest.uuid,
                    action_uuid=action_uuid,
                    context_id=ctx_id,
                    state=state_idx,
                    settings=copy.deepcopy(settings),
                    title=title,
                )
                next_by_ctx[ctx_id] = vc
                next_by_slot[slot_key] = ctx_id

            prev_by_ctx = dict(self._visible_by_context)
            self._visible_by_context = next_by_ctx
            self._visible_by_slot = next_by_slot

        # Disappeared contexts
        for ctx_id, old_vc in prev_by_ctx.items():
            if ctx_id not in next_by_ctx:
                self._send_will_disappear(old_vc)

        # Newly appeared or moved contexts
        for ctx_id, new_vc in next_by_ctx.items():
            old_vc = prev_by_ctx.get(ctx_id)
            if old_vc is None or old_vc.slot_key != new_vc.slot_key or old_vc.action_uuid != new_vc.action_uuid:
                self.ensure_plugin_running(new_vc.plugin_id)
                if self.ws_host.is_plugin_connected(new_vc.plugin_uuid):
                    self._send_will_appear(new_vc)

    def _send_will_appear(self, vc: _VisibleContext) -> None:
        self.ws_host.send_to_plugin(
            vc.plugin_uuid,
            {
                "action": vc.action_uuid,
                "event": "willAppear",
                "context": vc.context_id,
                "device": self._device_id(),
                "payload": {
                    "controller": "Keypad",
                    "settings": vc.settings,
                    "coordinates": self._coords(vc.slot_key),
                    "state": vc.state,
                    "isInMultiAction": False,
                },
            },
        )

    def _send_will_disappear(self, vc: _VisibleContext) -> None:
        self.ws_host.send_to_plugin(
            vc.plugin_uuid,
            {
                "action": vc.action_uuid,
                "event": "willDisappear",
                "context": vc.context_id,
                "device": self._device_id(),
                "payload": {
                    "controller": "Keypad",
                    "settings": vc.settings,
                    "coordinates": self._coords(vc.slot_key),
                    "state": vc.state,
                    "isInMultiAction": False,
                },
            },
        )

    # --- Hardware / Web Key Events ---
    def handle_key_event(self, slot_key: int, slot_cfg: dict[str, Any], *, is_down: bool) -> bool:
        act = slot_cfg.get("action") or {}
        if (act.get("type") or "") != "elgato_plugin":
            return False
        params = act.get("params") or {}
        plugin_id = str(params.get("plugin_id") or "").strip()
        action_uuid = str(params.get("action_uuid") or "").strip()
        ctx_id = str(params.get("context_id") or "").strip()
        if not plugin_id or not action_uuid:
            return False

        with self._lock:
            manifest = self.manifests.get(plugin_id)
            if manifest is None:
                return False
            vc = self._visible_by_context.get(ctx_id)
            vis = self._visuals.get(ctx_id)
            cur_state = vis.state_override if (vis and vis.state_override is not None) else int(params.get("state") or 0)
            if vc is not None:
                settings = copy.deepcopy(vc.settings)
            else:
                settings = copy.deepcopy(params.get("settings")) if isinstance(params.get("settings"), dict) else {}

        self.ensure_plugin_running(plugin_id)
        if not self.ws_host.is_plugin_connected(manifest.uuid):
            return False

        action_def = manifest.get_action(action_uuid)
        ev_name = "keyDown" if is_down else "keyUp"
        next_state = cur_state

        # Official SDK behavior: automatically toggle multi-state actions on keyUp unless disabled
        if not is_down and action_def is not None and len(action_def.states) > 1 and not action_def.disable_automatic_states:
            next_state = (cur_state + 1) % len(action_def.states)
            with self._lock:
                self._visuals.setdefault(ctx_id, _RuntimeVisual()).state_override = next_state
                if vc is not None:
                    vc.state = next_state
            self._persist_slot_param(ctx_id, "state", next_state)
            self.engine.render_slot(slot_key)

        self.ws_host.send_to_plugin(
            manifest.uuid,
            {
                "action": action_uuid,
                "event": ev_name,
                "context": ctx_id,
                "device": self._device_id(),
                "payload": {
                    "controller": "Keypad",
                    "settings": settings,
                    "coordinates": self._coords(slot_key),
                    "state": cur_state,
                    "userDesiredState": next_state,
                    "isInMultiAction": False,
                },
            },
        )
        return True

    def trigger_click(self, slot_key: int, slot_cfg: dict[str, Any]) -> str:
        """Synthesize a keyDown + 100ms delayed keyUp for web/companion/v1-HID triggers."""
        ok = self.handle_key_event(slot_key, slot_cfg, is_down=True)
        if not ok:
            act = slot_cfg.get("action") or {}
            pid = (act.get("params") or {}).get("plugin_id") or "plugin"
            return f"Plugin {pid} is not running"
        t = threading.Timer(0.1, lambda: self.handle_key_event(slot_key, slot_cfg, is_down=False))
        t.daemon = True
        t.start()
        return "Sent keyDown/keyUp to Elgato plugin"

    # --- WebSocket Callbacks ---
    def _on_plugin_registered(self, plugin_uuid: str) -> None:
        with self._lock:
            plugin_id = self._uuid_to_id.get(plugin_uuid)
            proc = self.processes.get(plugin_id) if plugin_id else None
            manifest = self.manifests.get(plugin_id) if plugin_id else None
            visible = [vc for vc in self._visible_by_context.values() if vc.plugin_uuid == plugin_uuid]
            active_pis = [
                (ctx_id, auuid) for ctx_id, (puuid, auuid) in self._active_pis.items() if puuid == plugin_uuid
            ]

        if proc is not None:
            proc.mark_registered()
            proc.append_log("system", "Registered WebSocket connection")

        # Send deviceDidConnect + globalSettings + replay visible willAppear
        dev_info = self.build_info_payload(manifest)["devices"][0]
        self.ws_host.send_to_plugin(
            plugin_uuid,
            {"event": "deviceDidConnect", "device": dev_info["id"], "deviceInfo": dev_info},
        )
        self.ws_host.send_to_plugin(
            plugin_uuid,
            {
                "event": "didReceiveGlobalSettings",
                "payload": {"settings": self.installer.get_global_settings(plugin_uuid)},
            },
        )
        for vc in visible:
            self._send_will_appear(vc)
        for ctx_id, auuid in active_pis:
            self.ws_host.send_to_plugin(
                plugin_uuid,
                {
                    "action": auuid,
                    "event": "propertyInspectorDidAppear",
                    "context": ctx_id,
                    "device": self._device_id(),
                },
            )
        self._broadcast_plugins()

    def _on_plugin_disconnected(self, plugin_uuid: str) -> None:
        with self._lock:
            plugin_id = self._uuid_to_id.get(plugin_uuid)
            proc = self.processes.get(plugin_id) if plugin_id else None
        if proc is not None:
            proc.append_log("system", "WebSocket disconnected")
        self._broadcast_plugins()

    def _on_pi_registered(self, context_id: str) -> None:
        loc = self._find_slot_by_context(context_id)
        if loc is None:
            return
        slot_cfg, _slot_key = loc
        params = (slot_cfg.get("action") or {}).get("params") or {}
        plugin_id = str(params.get("plugin_id") or "")
        action_uuid = str(params.get("action_uuid") or "")
        with self._lock:
            manifest = self.manifests.get(plugin_id)
        if manifest is None:
            return

        with self._lock:
            self._active_pis[context_id] = (manifest.uuid, action_uuid)

        self.ensure_plugin_running(plugin_id)

        # Send initial settings + global settings to PI
        settings = params.get("settings") if isinstance(params.get("settings"), dict) else {}
        self.ws_host.send_to_pi(
            context_id,
            {
                "action": action_uuid,
                "event": "didReceiveSettings",
                "context": context_id,
                "device": self._device_id(),
                "payload": {
                    "controller": "Keypad",
                    "settings": settings,
                    "coordinates": self._coords(_slot_key) if _slot_key is not None else {"column": 0, "row": 0},
                    "isInMultiAction": False,
                },
            },
        )
        self.ws_host.send_to_pi(
            context_id,
            {
                "event": "didReceiveGlobalSettings",
                "payload": {"settings": self.installer.get_global_settings(manifest.uuid)},
            },
        )
        self.ws_host.send_to_plugin(
            manifest.uuid,
            {
                "action": action_uuid,
                "event": "propertyInspectorDidAppear",
                "context": context_id,
                "device": self._device_id(),
            },
        )

    def _on_pi_disconnected(self, context_id: str) -> None:
        with self._lock:
            info = self._active_pis.pop(context_id, None)
        if info is not None:
            plugin_uuid, action_uuid = info
            self.ws_host.send_to_plugin(
                plugin_uuid,
                {
                    "action": action_uuid,
                    "event": "propertyInspectorDidDisappear",
                    "context": context_id,
                    "device": self._device_id(),
                },
            )

    def _on_ws_message(self, role: str, client_id: str, msg: dict[str, Any]) -> None:
        event = str(msg.get("event") or "")
        context_id = str(msg.get("context") or "").strip()
        payload = msg.get("payload")
        if not isinstance(payload, dict):
            payload = {}

        if event == "setSettings" and context_id:
            self._handle_set_settings(role, context_id, payload)
        elif event == "getSettings" and context_id:
            self._handle_get_settings(role, context_id)
        elif event == "setGlobalSettings":
            puuid = client_id if role == "plugin" else self._plugin_uuid_for_context(context_id)
            if puuid:
                self.installer.set_global_settings(puuid, payload)
                self._broadcast_global_settings(puuid)
        elif event == "getGlobalSettings":
            puuid = client_id if role == "plugin" else self._plugin_uuid_for_context(context_id)
            if puuid:
                resp = {
                    "event": "didReceiveGlobalSettings",
                    "payload": {"settings": self.installer.get_global_settings(puuid)},
                }
                if role == "plugin":
                    self.ws_host.send_to_plugin(puuid, resp)
                else:
                    self.ws_host.send_to_pi(client_id, resp)
        elif event == "setTitle" and context_id:
            self._handle_set_title(context_id, payload)
        elif event == "setImage" and context_id:
            self._handle_set_image(client_id, context_id, payload)
        elif event == "setState" and context_id:
            self._handle_set_state(context_id, payload)
        elif event == "showAlert" and context_id:
            self._handle_transient_badge(context_id, "alert")
        elif event == "showOk" and context_id:
            self._handle_transient_badge(context_id, "ok")
        elif event == "openUrl":
            url = str(payload.get("url") or "").strip()
            parsed = urllib.parse.urlparse(url)
            if parsed.scheme in ("http", "https") and parsed.netloc:
                webbrowser.open(url)
        elif event == "logMessage":
            text = str(payload.get("message") or "").strip()
            if text:
                with self._lock:
                    pid = self._uuid_to_id.get(client_id) if role == "plugin" else None
                    proc = self.processes.get(pid) if pid else None
                if proc is not None:
                    proc.append_log("plugin", text)
                self.engine.add_log("info", f"[plugin:{client_id}] {text[:300]}")
        elif event == "sendToPlugin" and context_id:
            puuid = self._plugin_uuid_for_context(context_id)
            if puuid:
                self.ws_host.send_to_plugin(
                    puuid,
                    {
                        "action": str(msg.get("action") or self._action_uuid_for_context(context_id)),
                        "event": "sendToPlugin",
                        "context": context_id,
                        "payload": payload,
                    },
                )
        elif event == "sendToPropertyInspector" and context_id:
            self.ws_host.send_to_pi(
                context_id,
                {
                    "action": str(msg.get("action") or self._action_uuid_for_context(context_id)),
                    "event": "sendToPropertyInspector",
                    "context": context_id,
                    "payload": payload,
                },
            )
        elif event == "switchToProfile":
            prof_name = str(payload.get("profile") or "").strip().lower()
            if prof_name:
                for p in self.engine.config.get("profiles") or []:
                    if str(p.get("name") or "").strip().lower() == prof_name or p.get("id") == prof_name:
                        self.engine.switch_profile(p["id"], manual=False)
                        break

    def _broadcast_global_settings(self, plugin_uuid: str) -> None:
        settings = self.installer.get_global_settings(plugin_uuid)
        msg = {"event": "didReceiveGlobalSettings", "payload": {"settings": settings}}
        self.ws_host.send_to_plugin(plugin_uuid, msg)
        with self._lock:
            pis = [ctx for ctx, (puuid, _) in self._active_pis.items() if puuid == plugin_uuid]
        for ctx in pis:
            self.ws_host.send_to_pi(ctx, msg)

    def _handle_set_settings(self, sender_role: str, context_id: str, settings: dict[str, Any]) -> None:
        self._persist_slot_param(context_id, "settings", copy.deepcopy(settings))
        with self._lock:
            vc = self._visible_by_context.get(context_id)
            if vc is not None:
                vc.settings = copy.deepcopy(settings)
        puuid = self._plugin_uuid_for_context(context_id)
        auuid = self._action_uuid_for_context(context_id)
        coords = self._coords(vc.slot_key) if vc is not None else {"column": 0, "row": 0}
        notify = {
            "action": auuid,
            "event": "didReceiveSettings",
            "context": context_id,
            "device": self._device_id(),
            "payload": {
                "controller": "Keypad",
                "settings": settings,
                "coordinates": coords,
                "isInMultiAction": False,
            },
        }
        # Notify the opposite peer (and keep both in sync)
        if sender_role == "pi" and puuid:
            self.ws_host.send_to_plugin(puuid, notify)
        elif sender_role == "plugin":
            self.ws_host.send_to_pi(context_id, notify)
        self.engine._broadcast("state", self.engine.get_full_state())

    def _handle_get_settings(self, requester_role: str, context_id: str) -> None:
        loc = self._find_slot_by_context(context_id)
        settings: dict[str, Any] = {}
        auuid = ""
        coords = {"column": 0, "row": 0}
        if loc is not None:
            slot_cfg, sk = loc
            params = (slot_cfg.get("action") or {}).get("params") or {}
            if isinstance(params.get("settings"), dict):
                settings = copy.deepcopy(params["settings"])
            auuid = str(params.get("action_uuid") or "")
            if sk is not None:
                coords = self._coords(sk)
        resp = {
            "action": auuid,
            "event": "didReceiveSettings",
            "context": context_id,
            "device": self._device_id(),
            "payload": {
                "controller": "Keypad",
                "settings": settings,
                "coordinates": coords,
                "isInMultiAction": False,
            },
        }
        if requester_role == "plugin":
            puuid = self._plugin_uuid_for_context(context_id)
            if puuid:
                self.ws_host.send_to_plugin(puuid, resp)
        else:
            self.ws_host.send_to_pi(context_id, resp)

    def _handle_set_title(self, context_id: str, payload: dict[str, Any]) -> None:
        title = payload.get("title")
        title_str = None if title is None else str(title)
        state = payload.get("state")
        with self._lock:
            vis = self._visuals.setdefault(context_id, _RuntimeVisual())
            if state is None:
                vis.title_all = title_str
                if title_str is None:
                    vis.titles_by_state.clear()
            else:
                try:
                    vis.titles_by_state[int(state)] = title_str
                except (TypeError, ValueError):
                    vis.title_all = title_str
            vc = self._visible_by_context.get(context_id)
        if vc is not None:
            self.engine.render_slot(vc.slot_key)

    def _handle_set_image(self, plugin_uuid: str, context_id: str, payload: dict[str, Any]) -> None:
        raw_img = payload.get("image")
        state = payload.get("state")
        with self._lock:
            pid = self._uuid_to_id.get(plugin_uuid)
            manifest = self.manifests.get(pid) if pid else None
            pdir = manifest.plugin_dir if manifest else None

        decoded: Optional[Image.Image] = None
        if raw_img is not None and str(raw_img).strip():
            decoded = decode_plugin_image(str(raw_img), plugin_dir=pdir, size=190)

        with self._lock:
            vis = self._visuals.setdefault(context_id, _RuntimeVisual())
            if state is None:
                vis.image_all = decoded
                if decoded is None:
                    vis.images_by_state.clear()
            else:
                try:
                    vis.images_by_state[int(state)] = decoded
                except (TypeError, ValueError):
                    vis.image_all = decoded
            vc = self._visible_by_context.get(context_id)

        if vc is not None:
            self.engine.render_slot(vc.slot_key)

    def _handle_set_state(self, context_id: str, payload: dict[str, Any]) -> None:
        try:
            st_idx = max(0, int(payload.get("state", 0)))
        except (TypeError, ValueError):
            st_idx = 0
        with self._lock:
            vis = self._visuals.setdefault(context_id, _RuntimeVisual())
            vis.state_override = st_idx
            vc = self._visible_by_context.get(context_id)
            if vc is not None:
                vc.state = st_idx
        self._persist_slot_param(context_id, "state", st_idx)
        if vc is not None:
            self.engine.render_slot(vc.slot_key)

    def _handle_transient_badge(self, context_id: str, kind: str) -> None:
        until = time.monotonic() + 1.5
        with self._lock:
            vis = self._visuals.setdefault(context_id, _RuntimeVisual())
            if kind == "alert":
                vis.alert_until = until
                vis.ok_until = 0.0
            else:
                vis.ok_until = until
                vis.alert_until = 0.0
            vc = self._visible_by_context.get(context_id)
        if vc is not None:
            slot_key = vc.slot_key
            self.engine.render_slot(slot_key)
            self._schedule_timer(1.55, lambda: self.engine.render_slot(slot_key))

    # --- Visual Resolution for Renderer ---
    def get_tile_visual(self, slot_cfg: dict[str, Any], *, size: int = 190) -> Optional[dict[str, Any]]:
        act = slot_cfg.get("action") or {}
        if (act.get("type") or "") != "elgato_plugin":
            return None
        params = act.get("params") or {}
        if params.get("use_plugin_visuals") is False:
            return None

        plugin_id = str(params.get("plugin_id") or "").strip()
        action_uuid = str(params.get("action_uuid") or "").strip()
        ctx_id = str(params.get("context_id") or "").strip()

        with self._lock:
            manifest = self.manifests.get(plugin_id)
            vis = self._visuals.get(ctx_id)

        if manifest is None:
            return None

        action_def: Optional[PluginActionDef] = manifest.get_action(action_uuid)
        state_idx = (
            vis.state_override
            if (vis is not None and vis.state_override is not None)
            else int(params.get("state") or 0)
        )
        state_def = None
        if action_def is not None and action_def.states:
            state_def = action_def.states[state_idx % len(action_def.states)]

        # 1. Image precedence: runtime state image -> runtime all image -> manifest state image -> action icon -> plugin icon
        img_pil: Optional[Image.Image] = None
        if vis is not None:
            if state_idx in vis.images_by_state and vis.images_by_state[state_idx] is not None:
                img_pil = vis.images_by_state[state_idx]
            elif vis.image_all is not None:
                img_pil = vis.image_all

        if img_pil is None:
            for candidate_ref in (
                state_def.image if state_def else "",
                action_def.icon if action_def else "",
                manifest.icon,
            ):
                if candidate_ref:
                    img_pil = decode_plugin_image(candidate_ref, plugin_dir=manifest.plugin_dir, size=size)
                    if img_pil is not None:
                        break

        # 2. Title precedence: runtime state title -> runtime all title -> user style title -> manifest state title
        style = slot_cfg.get("style") or {}
        title_text: Optional[str] = None
        if vis is not None:
            if state_idx in vis.titles_by_state and vis.titles_by_state[state_idx] is not None:
                title_text = vis.titles_by_state[state_idx]
            elif vis.title_all is not None:
                title_text = vis.title_all
        if title_text is None:
            user_t = str(style.get("title") or "").strip()
            title_text = user_t if user_t else (state_def.title if state_def else "")

        show_title = style.get("show_title", True) and (state_def.show_title if state_def else True)
        title_align = state_def.title_alignment if state_def else str(style.get("text_align") or "bottom")
        title_color = state_def.title_color if state_def else str(style.get("fg") or "#ffffff")

        # 3. Transient alert/ok overlay
        now = time.monotonic()
        badge: Optional[str] = None
        if vis is not None:
            if now < vis.alert_until:
                badge = "alert"
            elif now < vis.ok_until:
                badge = "ok"

        return {
            "image": img_pil,
            "title": title_text or "",
            "show_title": bool(show_title),
            "title_alignment": title_align,
            "title_color": title_color,
            "badge": badge,
        }

    # --- ApplicationsToMonitor Polling ---
    def check_monitored_apps(self, running_names: set[str]) -> None:
        with self._lock:
            prev = self._running_apps_snapshot
            self._running_apps_snapshot = set(running_names)
            if not prev:
                return
            launched = running_names - prev
            terminated = prev - running_names
            if not launched and not terminated:
                return
            manifests = list(self.manifests.values())

        for m in manifests:
            monitored = m.get_monitored_apps_for_current_os()
            if not monitored or not self.ws_host.is_plugin_connected(m.uuid):
                continue
            for app_name in monitored:
                if app_name in launched:
                    self.ws_host.send_to_plugin(
                        m.uuid,
                        {"event": "applicationDidLaunch", "payload": {"application": app_name}},
                    )
                if app_name in terminated:
                    self.ws_host.send_to_plugin(
                        m.uuid,
                        {"event": "applicationDidTerminate", "payload": {"application": app_name}},
                    )

    # --- Config Lookup / Persistence Helpers ---
    def _plugin_uuid_for_context(self, context_id: str) -> str:
        with self._lock:
            vc = self._visible_by_context.get(context_id)
            if vc is not None:
                return vc.plugin_uuid
            pi = self._active_pis.get(context_id)
            if pi is not None:
                return pi[0]
        loc = self._find_slot_by_context(context_id)
        if loc is not None:
            pid = str(((loc[0].get("action") or {}).get("params") or {}).get("plugin_id") or "")
            with self._lock:
                m = self.manifests.get(pid)
            if m is not None:
                return m.uuid
        return ""

    def _action_uuid_for_context(self, context_id: str) -> str:
        with self._lock:
            vc = self._visible_by_context.get(context_id)
            if vc is not None:
                return vc.action_uuid
            pi = self._active_pis.get(context_id)
            if pi is not None:
                return pi[1]
        loc = self._find_slot_by_context(context_id)
        if loc is not None:
            return str(((loc[0].get("action") or {}).get("params") or {}).get("action_uuid") or "")
        return ""

    def _walk_slots(self, slots_dict: dict[str, Any], target_ctx: str) -> Optional[tuple[dict[str, Any], Optional[int]]]:
        for k_str, slot in slots_dict.items():
            if not isinstance(slot, dict):
                continue
            act = slot.get("action") or {}
            if act.get("type") == "elgato_plugin":
                if str((act.get("params") or {}).get("context_id") or "") == target_ctx:
                    try:
                        return (slot, int(k_str))
                    except ValueError:
                        return (slot, None)
            sub = slot.get("folder_slots")
            if isinstance(sub, dict) and sub:
                found = self._walk_slots(sub, target_ctx)
                if found is not None:
                    return found
        return None

    def _find_slot_by_context(self, context_id: str) -> Optional[tuple[dict[str, Any], Optional[int]]]:
        with self.engine._lock:
            # Fast path: active slots first
            active = self.engine.get_active_slots_dict()
            found = self._walk_slots(active, context_id)
            if found is not None:
                return found
            for prof in self.engine.config.get("profiles") or []:
                for page in prof.get("pages") or []:
                    found = self._walk_slots(page.get("slots") or {}, context_id)
                    if found is not None:
                        return found
        return None

    def _persist_slot_param(self, context_id: str, key: str, value: Any) -> None:
        with self.engine._lock:
            loc = self._find_slot_by_context(context_id)
            if loc is None:
                return
            slot_cfg, _ = loc
            act = slot_cfg.setdefault("action", {"type": "elgato_plugin", "params": {}})
            params = act.setdefault("params", {})
            params[key] = value
            self.engine._save_config_unlocked(self.engine.config)
