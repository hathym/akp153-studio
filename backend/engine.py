"""Central runtime engine connecting config, Pillow renderer, widgets, audio, OBS, folders, GIFs, HID deck, and WebSockets."""

from __future__ import annotations

import asyncio
import copy
import re
from datetime import datetime
import json
import sys
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Optional

import psutil

from . import automation, config_store, profile_package, shortcuts
from .support import StudioSupport
from .actions import execute_action, get_foreground_process_name, send_hotkey_down, send_hotkey_up
from .audio_ctrl import get_master_audio_peak
from .live import LiveDeck
from .driver import AKP153Device, KEY_COUNT, SIDE_SLOTS, find_devices
from .icon_packs import IconPackManager
from .models import make_slot, new_id, redact_config_secrets
from .obs_ctrl import ObsTallyMonitor
from .paths import get_bundle_dir
from .plugins import PluginManager
from .renderer import (
    get_wallpaper_slice,
    image_to_data_url,
    is_animated_image,
    render_empty_slot,
    draw_button_widgets,
    render_tile,
)
from .templates import build_template_profile
from .tray import get_start_with_windows, set_start_with_windows
from .widgets import WidgetManager
from .button_widgets import ButtonWidgets, enabled as enabled_widgets


class StaleSlotError(ValueError):
    """The editor has moved away from its original slot."""


class StudioEngine:
    """Thread-safe controller bridging physical AKP153 deck(s) and the Web UI."""

    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.project_root = get_bundle_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.icons_dir = self.data_dir / "icons"
        self.icons_dir.mkdir(parents=True, exist_ok=True)
        self.packs_dir = self.data_dir / "icon_packs"
        self.packs_dir.mkdir(parents=True, exist_ok=True)
        self.config_path = self.data_dir / "config.json"

        self._lock = threading.RLock()
        self.live = LiveDeck(self)
        fresh = not self.config_path.exists() and not config_store.backups(self.config_path)
        self.config: dict[str, Any] = self._load_config()
        self.support = StudioSupport(self.data_dir / "studio_support.json", fresh)
        self.variables_path = self.data_dir / "variables.json"
        self.variables, warning = automation.load_values(self.variables_path)
        if warning:
            self.recovery_notice = f"{self.recovery_notice} {warning}".strip()
        self._schedule_date = None
        self._schedule_fired: set[str] = set()
        self.widgets = WidgetManager(on_python_update=self._on_python_widget_update, log_fn=self.add_log)
        self.button_widgets = ButtonWidgets(self)
        self.icon_packs = IconPackManager(self.packs_dir)
        self.obs_tally = ObsTallyMonitor(
            get_obs_cfg=lambda: self.config.get("obs") or {},
            on_change=self._on_obs_tally_change,
        )
        self.plugins = PluginManager(self, self.data_dir)

        self.page_indices: dict[str, int] = {}
        self.folder_stack: list[int] = []  # sequence of slot keys entered from active page
        self.toggle_states: dict[str, bool] = {}  # slot_uid -> bool
        self.cycle_indices: dict[str, int] = {}  # slot_uid -> int
        self.pressed_keys: set[int] = set()
        self.logs: deque[dict[str, Any]] = deque(maxlen=150)

        # Long-press & push-to-talk runtime state
        self._input_lock = threading.Lock()
        self._long_timers: dict[int, threading.Timer] = {}
        self._long_fired: set[int] = set()
        self._held_vks: dict[int, list[Any]] = {}

        self._device: Optional[AKP153Device] = None
        self._connect_lock = threading.Lock()
        self._last_error: str = ""
        self._scan_lock = threading.Lock()
        self._scan_until = 0.0
        self._devices = []
        self._scan_error = ""
        self._asleep: bool = False
        self._last_activity = time.monotonic()
        self._manual_profile_until = 0.0
        self._previews: dict[int, str] = {}
        self._anim_frame: int = 0

        self._stop_event = threading.Event()
        self._threads: list[threading.Thread] = []
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._ws_lock = threading.Lock()
        self._ws_clients: set[Any] = set()
        self._ws_is_local: dict[Any, bool] = {}

    # --- Persistence ---
    def _load_config(self) -> dict[str, Any]:
        cfg, self.recovery_notice = config_store.load(self.config_path)
        return cfg

    def _save_config_unlocked(self, cfg: dict[str, Any]) -> None:
        config_store.save(self.config_path, cfg)

    def restore_backup(self, name: str) -> None:
        with self._lock:
            for path in config_store.backups(self.config_path):
                if path.name == name:
                    raw = json.loads(path.read_text(encoding="utf-8"))
                    break
            else:
                raise ValueError("Backup no longer available. Refresh the list.")
        self.import_config(raw)

    def save_config(self) -> None:
        with self._lock:
            self._save_config_unlocked(self.config)

    # --- WebSocket Broadcast ---
    def attach_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def register_ws(self, ws: Any, *, is_local: bool = True) -> None:
        with self._ws_lock:
            self._ws_clients.add(ws)
            self._ws_is_local[ws] = is_local

    def unregister_ws(self, ws: Any) -> None:
        with self._ws_lock:
            self._ws_clients.discard(ws)
            self._ws_is_local.pop(ws, None)

    def _broadcast(self, msg_type: str, payload: Any) -> None:
        loop = self._loop
        with self._ws_lock:
            clients = [(ws, self._ws_is_local.get(ws, True)) for ws in self._ws_clients]
        if loop is None or loop.is_closed() or not clients:
            return
        local_text = json.dumps({"type": msg_type, "payload": payload})
        remote_text: Optional[str] = None
        # Do not leak admin logs or toast outputs (script stdout / AI text) to LAN Companion clients
        skip_remote = msg_type in {"log", "toast", "live_previews", "live_display"}
        if msg_type == "live_previews":
            local_text = json.dumps({"type": "previews", "payload": payload})
        if msg_type == "state" and isinstance(payload, dict) and isinstance(payload.get("config"), dict):
            redacted = dict(payload)
            redacted.pop("variables", None)
            if redacted.pop("live_display", False):
                redacted["previews"] = {}
            redacted["logs"] = []
            redacted["config"] = redact_config_secrets(payload["config"])
            if isinstance(redacted.get("plugins_state"), dict):
                ps = copy.deepcopy(redacted["plugins_state"])
                if isinstance(ps.get("runtime"), dict):
                    ps["runtime"]["ws_port"] = 0
                redacted["plugins_state"] = ps
            remote_text = json.dumps({"type": msg_type, "payload": redacted})
        elif msg_type == "plugins" and isinstance(payload, dict):
            ps = copy.deepcopy(payload)
            if isinstance(ps.get("runtime"), dict):
                ps["runtime"]["ws_port"] = 0
            remote_text = json.dumps({"type": msg_type, "payload": ps})
        for ws, is_local in clients:
            if not is_local and skip_remote:
                continue
            try:
                text = local_text if (is_local or remote_text is None) else remote_text
                fut = asyncio.run_coroutine_threadsafe(ws.send_text(text), loop)
                fut.add_done_callback(lambda f: f.exception() if not f.cancelled() else None)
            except Exception:
                pass

    def add_log(self, level: str, message: str) -> None:
        entry = {"ts": time.strftime("%H:%M:%S"), "level": level, "message": message}
        with self._lock:
            self.logs.append(entry)
        self._broadcast("log", entry)

    # --- Profile, Page & Folder Helpers ---
    def get_active_profile(self) -> dict[str, Any]:
        with self._lock:
            pid = self.config["active_profile_id"]
            for p in self.config["profiles"]:
                if p["id"] == pid:
                    return p
            return self.config["profiles"][0]

    def get_active_page_index(self) -> int:
        with self._lock:
            prof = self.get_active_profile()
            idx = self.page_indices.get(prof["id"], 0)
            if idx < 0 or idx >= len(prof["pages"]):
                idx = 0
                self.page_indices[prof["id"]] = 0
            return idx

    def get_active_page(self) -> dict[str, Any]:
        with self._lock:
            prof = self.get_active_profile()
            return prof["pages"][self.get_active_page_index()]

    def get_active_slots_dict(self) -> dict[str, Any]:
        """Return the mutable slots dict for the active page OR current nested folder."""
        with self._lock:
            page = self.get_active_page()
            slots = page.setdefault("slots", {})
            valid_stack: list[int] = []
            for fk in self.folder_stack:
                parent_slot = slots.get(str(fk))
                if not parent_slot or (parent_slot.get("action") or {}).get("type") != "folder":
                    break
                valid_stack.append(fk)
                slots = parent_slot.setdefault("folder_slots", {})
            self.folder_stack = valid_stack
            return slots

    def get_folder_breadcrumbs(self) -> list[dict[str, Any]]:
        with self._lock:
            page = self.get_active_page()
            crumbs = [{"depth": 0, "name": page.get("name", "Page")}]
            slots = page.get("slots", {})
            for idx, fk in enumerate(self.folder_stack, start=1):
                parent_slot = slots.get(str(fk))
                if not parent_slot or (parent_slot.get("action") or {}).get("type") != "folder":
                    break
                fname = (
                    parent_slot.get("folder_name")
                    or (parent_slot.get("style") or {}).get("title")
                    or f"Folder {fk}"
                )
                crumbs.append({"depth": idx, "name": fname})
                slots = parent_slot.get("folder_slots") or {}
            return crumbs

    def slot_uid(self, slot_key: int) -> str:
        with self._lock:
            prof = self.get_active_profile()
            page = self.get_active_page()
            path = "/".join(str(k) for k in self.folder_stack)
            return f"{prof['id']}:{page['id']}:{path}:{slot_key}"

    def next_cycle_index(self, slot_key: int, count: int) -> int:
        if count <= 0:
            return 0
        uid = self.slot_uid(slot_key)
        with self._lock:
            idx = self.cycle_indices.get(uid, 0) % count
            self.cycle_indices[uid] = (idx + 1) % count
            return idx

    def enter_folder(self, slot_key: int) -> None:
        with self._lock:
            slots = self.get_active_slots_dict()
            slot = slots.get(str(slot_key))
            if not slot or (slot.get("action") or {}).get("type") != "folder":
                return
            slot.setdefault("folder_slots", {})
            self.folder_stack.append(int(slot_key))
            # Auto-seed a Back button at slot 0 on first open if slot 0 is empty
            sub_slots = self.get_active_slots_dict()
            if "0" not in sub_slots:
                sub_slots["0"] = make_slot(
                    "folder_back", {}, title="Back", icon="back", accent="#FFE58F"
                )
                self._save_config_unlocked(self.config)
        self.plugins.sync_visible_slots(self.get_active_slots_dict())
        self.render_all(force_hw=True)
        self._broadcast("state", self.get_full_state())

    def exit_folder(self) -> None:
        with self._lock:
            if not self.folder_stack:
                return
            self.folder_stack.pop()
        self.plugins.sync_visible_slots(self.get_active_slots_dict())
        self.render_all(force_hw=True)
        self._broadcast("state", self.get_full_state())

    def exit_to_depth(self, depth: int) -> None:
        with self._lock:
            d = max(0, int(depth))
            self.folder_stack = self.folder_stack[:d]
        self.plugins.sync_visible_slots(self.get_active_slots_dict())
        self.render_all(force_hw=True)
        self._broadcast("state", self.get_full_state())

    # --- Device Status & Multi-Device ---
    def _scan_devices(self, refresh: bool = False):
        # State snapshots and plugin events can arrive many times per second.
        with self._scan_lock:
            if refresh or time.monotonic() >= self._scan_until:
                try:
                    self._devices = find_devices()
                    self._scan_error = ""
                except Exception as exc:
                    self._devices = []
                    self._scan_error = str(exc) or type(exc).__name__
                self._scan_until = time.monotonic() + 1.0
            return self._devices

    def device_status(self, *, refresh: bool = False) -> dict[str, Any]:
        dev = self._device
        avail = [d.to_dict() for d in self._scan_devices(refresh)]
        return {
            "connected": dev is not None and dev.is_open,
            "asleep": self._asleep,
            "info": dev.info.to_dict() if dev else None,
            "error": self._scan_error or self._last_error,
            "brightness": self.config.get("brightness", 80),
            "available_devices": avail,
        }

    def select_device(self, serial: str) -> None:
        with self._lock:
            self.config["preferred_device_serial"] = serial.strip()
            self._save_config_unlocked(self.config)
            old = self._device
            self._device = None
        if old is not None:
            try:
                old.close()
            except Exception:
                pass
        self._try_connect()
        self._broadcast("device", self.device_status())

    def get_full_state(self) -> dict[str, Any]:
        with self._lock:
            prof = self.get_active_profile()
            page_idx = self.get_active_page_index()
            page = prof["pages"][page_idx]
            active_slots = self.get_active_slots_dict()
            toggles = {
                str(k): self.toggle_states.get(self.slot_uid(k), False)
                for k in range(KEY_COUNT)
            }
            return {
                "device": self.device_status(),
                "config": copy.deepcopy(self.config),
                "variables": dict(self.variables),
                "active_profile_id": prof["id"],
                "active_page_index": page_idx,
                "active_page_id": page["id"],
                "folder_path": list(self.folder_stack),
                "recovery_notice": self.recovery_notice,
                "active_slots": copy.deepcopy(active_slots),
                "folder_breadcrumbs": self.get_folder_breadcrumbs(),
                "previews": dict(self._previews),
                "live_display": self.live.display_id,
                "toggles": toggles,
                "pressed": sorted(self.pressed_keys),
                "logs": list(self.logs),
                "icons": self.list_uploaded_icons(),
                "icon_packs": self.icon_packs.list_packs(),
                "start_with_windows": get_start_with_windows(),
                "obs_tally": self.obs_tally.get_state(),
                "plugins_state": self.plugins.list_plugins_state(),
            }

    def _on_obs_tally_change(self) -> None:
        self.render_all(force_hw=False)
        self._broadcast("obs_tally", self.obs_tally.get_state())

    def _on_python_widget_update(self, slot_uid: str) -> None:
        if self._stop_event.is_set():
            return
        keys_to_render: list[int] = []
        with self._lock:
            slots = self.get_active_slots_dict()
            for k_str, slot_cfg in slots.items():
                try:
                    k = int(k_str)
                except (TypeError, ValueError):
                    continue
                uid = self.slot_uid(k)
                if uid == slot_uid or slot_uid.startswith(f"{uid}:widget:"):
                    if slot_cfg.get("widgets"):
                        self.button_widgets.invalidate(uid)
                    keys_to_render.append(k)
        for k in keys_to_render:
            self.render_slot(k)

    def _obs_tally_for_action(self, action: dict[str, Any]) -> Optional[str]:
        if (action.get("type") or "") != "obs":
            return None
        tally = self.obs_tally.get_state()
        params = action.get("params") or {}
        cmd = str(params.get("command") or "").lower()
        connected = bool(tally.get("connected"))

        if cmd == "create_chapter":
            count = int(tally.get("chapter_count") or 0)
            if count > 0:
                return f"CH {count}" if count < 100 else f"#{count}"
            if connected and tally.get("recording"):
                return "CH 0"
            return None

        if cmd == "toggle_mute":
            inp = str(params.get("input") or "").strip()
            if not inp:
                return None
            if inp in (tally.get("muted_inputs") or []):
                return "MUTED"
            if inp in (tally.get("known_audio_inputs") or []):
                return "ON"
            return None

        if not connected:
            return None
        if cmd == "toggle_record" and tally.get("recording"):
            return "REC"
        if cmd == "toggle_stream" and tally.get("streaming"):
            return "LIVE"
        if cmd == "set_scene":
            sc = str(params.get("scene") or "").strip()
            if sc and sc == tally.get("current_scene"):
                return "ON"
        return None

    def list_uploaded_icons(self) -> list[str]:
        exts = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
        if not self.icons_dir.is_dir():
            return []
        return sorted(p.name for p in self.icons_dir.iterdir() if p.is_file() and p.suffix.lower() in exts)

    # --- Rendering & Hardware Sync ---
    def _wallpaper_path(self, key: str = "wallpaper") -> Optional[Path]:
        fname = str(self.config.get(key) or "").strip()
        if not fname:
            return None
        p = self.icons_dir / Path(fname).name
        return p if p.is_file() else None

    def _render_slot_image(self, slot_key: int) -> tuple[Any, bool]:
        if self.live.frames:
            return self.live.frames[slot_key], True
        slots = self.get_active_slots_dict()
        slot_str = str(slot_key)
        slot_cfg = slots.get(slot_str)
        size = 82 if slot_key in SIDE_SLOTS else 95

        if not slot_cfg:
            wp_slice = get_wallpaper_slice(self._wallpaper_path("wallpaper"), slot_key, size)
            return (render_empty_slot(size, wp_slice), False)

        uid = self.slot_uid(slot_key)
        toggled = bool(slot_cfg.get("toggle_enabled")) and self.toggle_states.get(uid, False)
        style = (slot_cfg.get("style_on") if toggled else slot_cfg.get("style")) or {}
        style = dict(style)
        for field in ("title", "subtitle"):
            value = style.get(field)
            if isinstance(value, str) and "{{" in value:
                style[field] = automation.expand(value, self.variables)[:96]
        action = slot_cfg.get("action") or {}
        atype = action.get("type") or "none"
        pressed = slot_key in self.pressed_keys

        if atype == "widget":
            params = action.get("params") or {}
            kind = str(params.get("kind") or "clock")
            prof = self.get_active_profile()
            page_idx = self.get_active_page_index()
            page = prof["pages"][page_idx]
            peak = self.button_widgets.cached_audio_peak() if kind == "audio_meter" else None
            wdata = self.widgets.get_render_data(
                kind,
                uid,
                params,
                page_index=page_idx,
                page_count=len(prof["pages"]),
                page_name=page.get("name", ""),
                audio_peak=peak,
            )
        else:
            wdata = None

        self.button_widgets.refresh(slot_key, slot_cfg)
        layers = self.button_widgets.frames[slot_key]
        plugin = self.plugins.get_tile_visual(slot_cfg, size=size * 2) if atype == "elgato_plugin" else None
        img = render_tile(
            style, size=size, icons_dir=self.icons_dir, icon_packs=self.icon_packs,
            toggled=toggled, pressed=pressed, anim_frame=self._anim_frame,
            is_folder=(atype == "folder"), has_long_press=bool(slot_cfg.get("long_press_enabled")),
            obs_tally_label=self._obs_tally_for_action(action), widget_data=wdata, plugin_visual=plugin,
            layers=layers,
        )
        draw_button_widgets(img, layers, style, pressed=pressed, toggled=toggled)
        return (img, True)

    def render_all(self, force_hw: bool = False) -> None:
        with self._lock:
            dev = self._device
            private = bool(self.live.frames)
            hw_dirty = False
            preview_updates: dict[str, str] = {}

            for k in range(KEY_COUNT):
                img, _configured = self._render_slot_image(k)
                data_url = image_to_data_url(img)
                if self._previews.get(k) != data_url:
                    self._previews[k] = data_url
                    preview_updates[str(k)] = data_url

                if dev is not None and dev.is_open and not self._asleep:
                    try:
                        if dev.set_key_image(k, img, flush=False, force=force_hw):
                            hw_dirty = True
                    except Exception as exc:
                        self._handle_device_error(exc)
                        dev = None

            if hw_dirty and dev is not None and dev.is_open and not self._asleep:
                try:
                    dev.flush()
                except Exception as exc:
                    self._handle_device_error(exc)

        if preview_updates:
            self._broadcast("live_previews" if private else "previews", preview_updates)

    def render_slot(self, slot_key: int, force_hw: bool = False) -> None:
        with self._lock:
            private = bool(self.live.frames)
            img, _ = self._render_slot_image(slot_key)
            data_url = image_to_data_url(img)
            changed = self._previews.get(slot_key) != data_url
            self._previews[slot_key] = data_url

            dev = self._device
            if dev is not None and dev.is_open and not self._asleep:
                try:
                    dev.set_key_image(slot_key, img, flush=True, force=force_hw)
                except Exception as exc:
                    self._handle_device_error(exc)

        if changed:
            self._broadcast("live_previews" if private else "previews", {str(slot_key): data_url})

    def _render_screensaver_to_hw(self) -> bool:
        ss_path = self._wallpaper_path("screensaver")
        dev = self._device
        if ss_path is None or dev is None or not dev.is_open:
            return False
        try:
            for k in range(KEY_COUNT):
                size = 82 if k in SIDE_SLOTS else 95
                tile = get_wallpaper_slice(ss_path, k, size)
                if tile is not None:
                    dev.set_key_image(k, tile, flush=False, force=True)
            dev.flush()
            dev.set_brightness(25)
            return True
        except Exception as exc:
            self._handle_device_error(exc)
            return False

    def update_slot_text_live(self, slot_key: int, title: str, subtitle: str = "") -> None:
        with self._lock:
            slots = self.get_active_slots_dict()
            slot = slots.get(str(slot_key))
            if slot:
                style_key = "style_on" if (
                    slot.get("toggle_enabled")
                    and self.toggle_states.get(self.slot_uid(slot_key), False)
                    and isinstance(slot.get("style_on"), dict)
                ) else "style"
                style = slot.setdefault(style_key, {})
                style["title"] = str(title)
                if subtitle is not None:
                    style["subtitle"] = str(subtitle)
        self.render_slot(slot_key, force_hw=True)
        self._broadcast("state", self.get_full_state())

    def update_slot_style_live(self, slot_key: int, **kwargs: Any) -> None:
        with self._lock:
            slots = self.get_active_slots_dict()
            slot = slots.get(str(slot_key))
            if slot:
                style_key = "style_on" if (
                    slot.get("toggle_enabled")
                    and self.toggle_states.get(self.slot_uid(slot_key), False)
                    and isinstance(slot.get("style_on"), dict)
                ) else "style"
                style = slot.setdefault(style_key, {})
                for k, v in kwargs.items():
                    if v is not None:
                        style[k] = v
        self.render_slot(slot_key, force_hw=True)
        self._broadcast("state", self.get_full_state())

    def push_toast(self, message: str, tone: str = "accent") -> None:
        self._broadcast("toast", {"title": str(message), "tone": tone})

    # --- Deck Controls ---
    def set_brightness(self, percent: int, *, persist: bool = True) -> int:
        val = max(0, min(100, int(percent)))
        with self._lock:
            if persist:
                previous = self.config["brightness"]
                self.config["brightness"] = val
                try:
                    self._save_config_unlocked(self.config)
                except (OSError, ValueError):
                    self.config["brightness"] = previous
                    raise
            dev = self._device
            if dev is not None and dev.is_open:
                try:
                    if self._asleep:
                        dev.wake()
                        self._asleep = False
                    dev.set_brightness(val)
                except Exception as exc:
                    self._handle_device_error(exc)
        self._broadcast("device", self.device_status())
        return val

    def toggle_sleep(self, sleep_state: Optional[bool] = None) -> bool:
        with self._lock:
            target = (not self._asleep) if sleep_state is None else bool(sleep_state)
            self._asleep = target
            dev = self._device
            if dev is not None and dev.is_open:
                try:
                    if target:
                        if not self._render_screensaver_to_hw():
                            dev.sleep()
                    else:
                        dev.wake()
                        dev.set_brightness(self.config.get("brightness", 80))
                except Exception as exc:
                    self._handle_device_error(exc)
        if not target:
            self.render_all(force_hw=True)
        self._broadcast("device", self.device_status())
        return self._asleep

    def change_variable(self, params: dict[str, Any]) -> None:
        with self._lock:
            next_values = automation.changed(self.variables, params)
            if next_values == self.variables:
                return
            config_store._write(self.variables_path, json.dumps(next_values).encode())
            self.variables = next_values
            self.button_widgets.invalidate_kind("variable")
            affected = [int(key) for key, slot in self.get_active_slots_dict().items()
                        if any("{{" in str((slot.get(style) or {}).get(field, ""))
                               for style in ("style", "style_on") for field in ("title", "subtitle"))
                        or any(w.get("kind") == "variable" for _, w in enabled_widgets(slot))]
        for key in affected:
            self.render_slot(key, force_hw=True)
        self._broadcast("state", self.get_full_state())

    def set_schedules(self, profile_id: str, schedules: list, previous: list) -> None:
        with self._lock:
            profile = next((p for p in self.config["profiles"] if p["id"] == profile_id), None)
            if not profile:
                raise ValueError("Profile no longer exists.")
            if profile.get("schedules", []) != previous:
                raise ValueError("Schedules changed. Reopen this tab before saving.")
            profiles = [{**p, "schedules": schedules} if p is profile else p for p in self.config["profiles"]]
            automation.check_schedules(profiles)
            candidate = {**self.config, "profiles": profiles}
            self._save_config_unlocked(candidate)
            self.config = candidate
        self._broadcast("state", self.get_full_state())

    def _run_schedule(self, now: datetime) -> None:
        with self._lock:
            if self._schedule_date != now.date():
                self._schedule_fired.clear()
                self._schedule_date = now.date()
            minute = now.strftime("%H:%M")
            if minute in self._schedule_fired:
                return
            pid = automation.due_profile(self.config["profiles"], now)
            if pid is None:
                return
            self._schedule_fired.add(minute)
            self._manual_profile_until = time.monotonic() + 60
        self.switch_profile(pid, manual=False)
        self.add_log("info", f"Scheduled profile at {minute}: {pid}")

    def switch_profile(self, profile_id: str, manual: bool = True) -> None:
        with self._lock:
            if not any(p["id"] == profile_id for p in self.config["profiles"]):
                return
            if self.config["active_profile_id"] == profile_id:
                return
            candidate = {**self.config, "active_profile_id": profile_id}
            self._save_config_unlocked(candidate)
            self.config = candidate
            self.folder_stack.clear()
            if manual:
                self._manual_profile_until = time.monotonic() + 8.0
        self.plugins.sync_visible_slots(self.get_active_slots_dict())
        self.render_all(force_hw=True)
        self._broadcast("state", self.get_full_state())

    def locate_slot(self, profile_id: str, page_id: str, folders: list[int], key: int) -> None:
        """Validate the entire address before switching the visible deck once."""
        with self._lock:
            profile = next((p for p in self.config["profiles"] if p["id"] == profile_id), None)
            pages = profile["pages"] if profile else []
            index = next((i for i, p in enumerate(pages) if p["id"] == page_id), None)
            stale = "That key is no longer available. Refresh Studio and search again."
            if index is None:
                raise StaleSlotError(stale)
            slots = pages[index].get("slots", {})
            for parent in folders:
                slot = slots.get(str(parent)) or {}
                if (slot.get("action") or {}).get("type") != "folder":
                    raise StaleSlotError(stale)
                slots = slot.get("folder_slots") or {}
            if not slots.get(str(key)):
                raise StaleSlotError(stale)
            if self.config["active_profile_id"] != profile_id:
                candidate = {**self.config, "active_profile_id": profile_id}
                self._save_config_unlocked(candidate)
                self.config = candidate
            self.page_indices[profile_id] = index
            self.folder_stack = list(folders)
            self._manual_profile_until = time.monotonic() + 8.0
        self.plugins.sync_visible_slots(self.get_active_slots_dict())
        self.render_all(force_hw=True)
        self._broadcast("state", self.get_full_state())

    def set_page(self, page_index: int) -> int:
        with self._lock:
            prof = self.get_active_profile()
            n = len(prof["pages"])
            idx = max(0, min(n - 1, int(page_index)))
            self.page_indices[prof["id"]] = idx
            self.folder_stack.clear()
        self.plugins.sync_visible_slots(self.get_active_slots_dict())
        self.render_all(force_hw=True)
        self._broadcast("state", self.get_full_state())
        return idx

    def next_page(self) -> int:
        with self._lock:
            prof = self.get_active_profile()
            idx = (self.get_active_page_index() + 1) % len(prof["pages"])
            self.page_indices[prof["id"]] = idx
            self.folder_stack.clear()
        self.plugins.sync_visible_slots(self.get_active_slots_dict())
        self.render_all(force_hw=True)
        self._broadcast("state", self.get_full_state())
        return idx

    def prev_page(self) -> int:
        with self._lock:
            prof = self.get_active_profile()
            idx = (self.get_active_page_index() - 1) % len(prof["pages"])
            self.page_indices[prof["id"]] = idx
            self.folder_stack.clear()
        self.plugins.sync_visible_slots(self.get_active_slots_dict())
        self.render_all(force_hw=True)
        self._broadcast("state", self.get_full_state())
        return idx

    # --- CRUD Operations ---
    def update_slot(self, slot_key: int, slot_data: Optional[dict[str, Any]], *, target=None) -> None:
        with self._lock:
            slots = self.get_active_slots_dict()
            if target is not None and target != {
                "profile": self.get_active_profile()["id"],
                "page": self.get_active_page()["id"],
                "folders": self.folder_stack,
            }:
                raise StaleSlotError("Deck changed. Return to the original page or folder to retry.")
            original = slots.get(str(slot_key))
            if slot_data and slot_data.get("shortcut"):
                shortcuts.bindings({**slots, str(slot_key): slot_data})
            if slot_data is None:
                slots.pop(str(slot_key), None)
            else:
                # Preserve existing nested folder_slots if not sent explicitly
                prev = slots.get(str(slot_key))
                if prev and "folder_slots" in prev and not slot_data.get("folder_slots"):
                    slot_data["folder_slots"] = prev["folder_slots"]
                slots[str(slot_key)] = slot_data
                act = slot_data.get("action") or {}
                if act.get("type") == "elgato_plugin":
                    ep = act.setdefault("params", {})
                    if not str(ep.get("context_id") or "").strip():
                        ep["context_id"] = new_id("ctx")
                    if not isinstance(ep.get("settings"), dict):
                        ep["settings"] = {}
                    ep.setdefault("state", 0)
                    ep.setdefault("use_plugin_visuals", True)
                if act.get("type") == "widget" and (act.get("params") or {}).get("kind") == "countdown":
                    self.widgets.sync_countdown_duration(
                        self.slot_uid(slot_key),
                        int((act.get("params") or {}).get("duration_sec") or 300),
                    )
            try:
                self._save_config_unlocked(self.config)
            except (OSError, ValueError):
                if original is None:
                    slots.pop(str(slot_key), None)
                else:
                    slots[str(slot_key)] = original
                raise
        self.plugins.sync_visible_slots(self.get_active_slots_dict())
        if slot_data is not None:
            self.plugins.notify_title_changed(slot_key, slot_data)
        self.render_slot(slot_key, force_hw=True)
        self._broadcast("state", self.get_full_state())

    def swap_slots(self, src_key: int, dst_key: int, copy_mode: bool = False) -> None:
        if src_key == dst_key:
            return
        with self._lock:
            slots = self.get_active_slots_dict()
            src_val = copy.deepcopy(slots.get(str(src_key)))
            dst_val = copy.deepcopy(slots.get(str(dst_key)))
            if copy_mode:
                if src_val is not None:
                    src_val.pop("shortcut", None)
                    if (src_val.get("action") or {}).get("type") == "elgato_plugin":
                        src_val["action"].setdefault("params", {})["context_id"] = new_id("ctx")
                    slots[str(dst_key)] = src_val
                else:
                    slots.pop(str(dst_key), None)
            else:
                if src_val is not None:
                    slots[str(dst_key)] = src_val
                else:
                    slots.pop(str(dst_key), None)
                if dst_val is not None:
                    slots[str(src_key)] = dst_val
                else:
                    slots.pop(str(src_key), None)
            self._save_config_unlocked(self.config)
        self.plugins.sync_visible_slots(self.get_active_slots_dict())
        self.render_slot(src_key, force_hw=True)
        self.render_slot(dst_key, force_hw=True)
        self._broadcast("state", self.get_full_state())

    def duplicate_profile(self, pid):
        with self._lock:
            profiles = self.config["profiles"]
            original = next((p for p in profiles if p["id"] == pid), None)
            if original is None:
                raise ValueError("Profile no longer exists.")
            clone = profile_package.duplicate(original, {p["name"] for p in profiles})
            candidate = {**self.config, "profiles": [*profiles, clone]}
            self._save_config_unlocked(candidate)
            self.config = candidate
        self._broadcast("state", self.get_full_state())
        return {"id": clone["id"], "name": clone["name"]}

    def bulk_edit(self, body):
        """Apply one patch to configured keys on the visible surface, or none."""
        if not isinstance(body, dict):
            raise ValueError("Invalid edit.")
        keys, style, source = body.get("keys"), body.get("style", {}), body.get("source")
        if (not isinstance(keys, list) or not keys or len(keys) > KEY_COUNT
                or any(type(k) is not int or not 0 <= k < KEY_COUNT for k in keys)
                or len(set(keys)) != len(keys)):
            raise ValueError("Select distinct keys on this page.")
        if not isinstance(style, dict) or (not style and source is None):
            raise ValueError("Choose at least one change.")
        for field, value in style.items():
            if field == "border" and type(value) is bool:
                continue
            if field in ("bg", "bg2", "accent", "fg") and isinstance(value, str) and re.fullmatch(r"#[a-fA-F0-9]{6}", value):
                continue
            raise ValueError("Invalid style setting.")
        with self._lock:
            slots = self.get_active_slots_dict()
            target = {"profile": self.get_active_profile()["id"], "page": self.get_active_page()["id"],
                      "folders": self.folder_stack}
            if body.get("target") != target or any(str(k) not in slots for k in keys):
                raise StaleSlotError("Deck changed. Reopen Bulk edit.")
            if source is not None:
                if type(source) is not int or str(source) not in slots or source in keys:
                    raise ValueError("Choose a separate source key.")
                if any(slots[str(k)]["action"]["type"] == "folder" for k in [source, *keys]):
                    raise ValueError("Folder actions cannot be copied or replaced.")
            updated = copy.deepcopy(slots)
            for k in keys:
                slot = updated[str(k)]
                slot.setdefault("style", {}).update(style)
                if source is not None:
                    slot["action"] = profile_package.copy_action(slots[str(source)]["action"])
            config_store.check_slots(updated)
            if updated == slots:
                raise ValueError("The selected keys already match these settings.")
            original = slots.copy()
            slots.update(updated)
            try:
                self._save_config_unlocked(self.config)
            except Exception:
                slots.update(original)
                raise
        self.plugins.sync_visible_slots(self.get_active_slots_dict())
        self.render_all(force_hw=True)
        self._broadcast("state", self.get_full_state())

    def create_profile(self, name: str, app_match: str = "") -> dict[str, Any]:
        with self._lock:
            prof = {
                "id": new_id("prof"),
                "name": name.strip() or "New Profile",
                "app_match": app_match.strip().lower(),
                "pages": [{"id": new_id("page"), "name": "Page 1", "slots": {}}],
            }
            self.config["profiles"].append(prof)
            self.config["active_profile_id"] = prof["id"]
            self.page_indices[prof["id"]] = 0
            self.folder_stack.clear()
            self._save_config_unlocked(self.config)
        self.plugins.sync_visible_slots(self.get_active_slots_dict())
        self.render_all(force_hw=True)
        self._broadcast("state", self.get_full_state())
        return prof

    def create_profile_from_template(self, template_id: str) -> dict[str, Any]:
        with self._lock:
            prof = build_template_profile(template_id)
            self.config["profiles"].append(prof)
            self.config["active_profile_id"] = prof["id"]
            self.page_indices[prof["id"]] = 0
            self.folder_stack.clear()
            self._save_config_unlocked(self.config)
        self.plugins.sync_visible_slots(self.get_active_slots_dict())
        self.render_all(force_hw=True)
        self._broadcast("state", self.get_full_state())
        return prof

    def add_generated_profile(self, prof: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            self.config["profiles"].append(prof)
            self.config["active_profile_id"] = prof["id"]
            self.page_indices[prof["id"]] = 0
            self.folder_stack.clear()
            self._save_config_unlocked(self.config)
        self.plugins.sync_visible_slots(self.get_active_slots_dict())
        self.render_all(force_hw=True)
        self._broadcast("state", self.get_full_state())
        return prof

    def apply_style_patches(self, patches: dict[str, dict[str, Any]]) -> int:
        updated = 0
        with self._lock:
            slots = self.get_active_slots_dict()
            for k, st_patch in patches.items():
                if k in slots and isinstance(slots[k].get("style"), dict):
                    slots[k]["style"].update(st_patch)
                    updated += 1
            self._save_config_unlocked(self.config)
        self.render_all(force_hw=True)
        self._broadcast("state", self.get_full_state())
        return updated

    def update_profile(self, profile_id: str, name: Optional[str] = None, app_match: Optional[str] = None) -> None:
        with self._lock:
            for p in self.config["profiles"]:
                if p["id"] == profile_id:
                    if name is not None:
                        p["name"] = name.strip() or p["name"]
                    if app_match is not None:
                        p["app_match"] = app_match.strip().lower()
                    break
            self._save_config_unlocked(self.config)
        self._broadcast("state", self.get_full_state())

    def delete_profile(self, profile_id: str) -> None:
        with self._lock:
            if len(self.config["profiles"]) <= 1:
                return
            self.config["profiles"] = [p for p in self.config["profiles"] if p["id"] != profile_id]
            if self.config["active_profile_id"] == profile_id:
                self.config["active_profile_id"] = self.config["profiles"][0]["id"]
                self.folder_stack.clear()
            self._save_config_unlocked(self.config)
        self.plugins.sync_visible_slots(self.get_active_slots_dict())
        self.render_all(force_hw=True)
        self._broadcast("state", self.get_full_state())

    def add_page(self, name: str = "") -> dict[str, Any]:
        with self._lock:
            prof = self.get_active_profile()
            pg = {"id": new_id("page"), "name": name.strip() or f"Page {len(prof['pages']) + 1}", "slots": {}}
            prof["pages"].append(pg)
            self.page_indices[prof["id"]] = len(prof["pages"]) - 1
            self.folder_stack.clear()
            self._save_config_unlocked(self.config)
        self.plugins.sync_visible_slots(self.get_active_slots_dict())
        self.render_all(force_hw=True)
        self._broadcast("state", self.get_full_state())
        return pg

    def rename_page(self, page_index: int, name: str) -> None:
        with self._lock:
            prof = self.get_active_profile()
            if 0 <= page_index < len(prof["pages"]):
                prof["pages"][page_index]["name"] = name.strip() or f"Page {page_index + 1}"
                self._save_config_unlocked(self.config)
        self._broadcast("state", self.get_full_state())

    def delete_page(self, page_index: int) -> None:
        with self._lock:
            prof = self.get_active_profile()
            if len(prof["pages"]) <= 1 or not (0 <= page_index < len(prof["pages"])):
                return
            prof["pages"].pop(page_index)
            self.page_indices[prof["id"]] = min(self.get_active_page_index(), len(prof["pages"]) - 1)
            self.folder_stack.clear()
            self._save_config_unlocked(self.config)
        self.plugins.sync_visible_slots(self.get_active_slots_dict())
        self.render_all(force_hw=True)
        self._broadcast("state", self.get_full_state())

    def update_settings(
        self,
        auto_switch: Optional[bool] = None,
        sleep_timeout_min: Optional[int] = None,
        obs: Optional[dict[str, Any]] = None,
        llm: Optional[dict[str, Any]] = None,
        wallpaper: Optional[str] = None,
        screensaver: Optional[str] = None,
        start_with_windows: Optional[bool] = None,
        lan_access: Optional[bool] = None,
        open_in_browser: Optional[bool] = None,
    ) -> None:
        wallpaper_changed = False
        with self._lock:
            if auto_switch is not None:
                self.config["auto_switch"] = bool(auto_switch)
            if sleep_timeout_min is not None:
                self.config["sleep_timeout_min"] = max(0, int(sleep_timeout_min))
            if lan_access is not None:
                self.config["lan_access"] = bool(lan_access)
            if open_in_browser is not None:
                self.config["open_in_browser"] = bool(open_in_browser)
            if isinstance(obs, dict):
                cur_obs = self.config.setdefault("obs", {"host": "127.0.0.1", "port": 4455, "password": "", "tally_enabled": False})
                if "host" in obs:
                    cur_obs["host"] = str(obs["host"] or "127.0.0.1").strip()
                if "port" in obs:
                    cur_obs["port"] = max(1, min(65535, int(obs["port"] or 4455)))
                if "password" in obs:
                    cur_obs["password"] = str(obs["password"] or "")
                if "tally_enabled" in obs:
                    cur_obs["tally_enabled"] = bool(obs["tally_enabled"])
            if isinstance(llm, dict):
                cur_llm = self.config.setdefault(
                    "llm",
                    {
                        "base_url": "https://api.openai.com/v1",
                        "api_key": "",
                        "model": "gpt-4o-mini",
                        "vision_model": "",
                        "temperature": 0.3,
                        "max_tokens": 1024,
                        "system_prompt": "",
                    },
                )
                for field in ("base_url", "api_key", "model", "vision_model", "system_prompt"):
                    if field in llm:
                        cur_llm[field] = str(llm[field] or "").strip() if field != "system_prompt" else str(llm[field] or "")
                if "temperature" in llm:
                    cur_llm["temperature"] = max(0.0, min(2.0, float(llm["temperature"])))
                if "max_tokens" in llm:
                    cur_llm["max_tokens"] = max(32, min(131072, int(llm["max_tokens"] or 1024)))
            if wallpaper is not None:
                self.config["wallpaper"] = str(wallpaper)
                wallpaper_changed = True
            if screensaver is not None:
                self.config["screensaver"] = str(screensaver)
            if start_with_windows is not None:
                set_start_with_windows(bool(start_with_windows), self.project_root)
            self._save_config_unlocked(self.config)
        if wallpaper_changed:
            self.render_all(force_hw=True)
        self._broadcast("state", self.get_full_state())

    def import_config(self, raw: dict[str, Any]) -> None:
        with self._lock:
            candidate = config_store.validated_config(raw)
            self._save_config_unlocked(candidate)
            self.config = candidate
            self.page_indices.clear()
            self.folder_stack.clear()
        self.set_brightness(candidate["brightness"], persist=False)
        self.plugins.sync_visible_slots(self.get_active_slots_dict())
        self.render_all(force_hw=True)
        self._broadcast("state", self.get_full_state())

    # --- Triggering Actions ---
    def trigger_slot(self, slot_key: int, source: str = "deck", is_long: bool = False,
                     shortcut: str | None = None) -> None:
        self._last_activity = time.monotonic()
        if self._asleep:
            self.toggle_sleep(False)
            self.add_log("info", "Woke deck from sleep")
            return

        with self._lock:
            if self.live.frames:
                return
            slots = self.get_active_slots_dict()
            slot_str = str(slot_key)
            slot_cfg = copy.deepcopy(slots.get(slot_str))
            if not slot_cfg or (shortcut and slot_cfg.get("shortcut") != shortcut):
                return

            self.button_widgets.press(slot_cfg, self.slot_uid(slot_key), is_long)
            toggled = False
            if is_long and slot_cfg.get("long_press_enabled") and (slot_cfg.get("action_long") or {}).get("type", "none") != "none":
                action_to_run = slot_cfg["action_long"]
            else:
                action_to_run = slot_cfg.get("action") or {}
                if not is_long and slot_cfg.get("toggle_enabled"):
                    uid = self.slot_uid(slot_key)
                    toggled = not self.toggle_states.get(uid, False)
                    self.toggle_states[uid] = toggled
                    alt = slot_cfg.get("action_on") or {}
                    if toggled and alt.get("type") and alt.get("type") != "none":
                        action_to_run = alt

        self.render_slot(slot_key)

        def worker() -> None:
            try:
                res = execute_action(
                    action_to_run,
                    engine=self,
                    slot_key=slot_key,
                    toggled=toggled,
                    is_long=is_long,
                    log_fn=self.add_log,
                )
                label = (slot_cfg.get("style") or {}).get("title") or f"Slot {slot_key}"
                tag = f"{source}:long" if is_long else source
                self.add_log("ok", f"[{tag}] {label}: {res}")
            except Exception as exc:
                self.add_log("error", f"[{source}] Slot {slot_key} error: {exc}")

        threading.Thread(target=worker, daemon=True).start()

    # --- Hardware Background Loops ---
    def _handle_device_error(self, exc: Exception) -> None:
        self._last_error = str(exc)
        self._release_all_held_keys()
        dev = self._device
        self._device = None
        if dev is not None:
            try:
                dev.close()
            except Exception:
                pass
        self.add_log("warn", f"Hardware disconnected: {exc}")
        self._broadcast("device", self.device_status())

    def _try_connect(self) -> bool:
        with self._connect_lock:
            if self._device is not None and self._device.is_open:
                return True
            prior_error = self._scan_error or self._last_error
            devices = self._scan_devices(refresh=True)
            if not devices:
                self._last_error = ""
                if prior_error != self._scan_error:
                    self._broadcast("device", self.device_status())
                return False
            pref = str(self.config.get("preferred_device_serial") or "").strip()
            chosen = next((d for d in devices if d.serial == pref), devices[0]) if pref else devices[0]
            dev = AKP153Device(chosen)
            try:
                dev.open()
                dev.clear_all()
                dev.set_brightness(self.config.get("brightness", 80))
                self._device = dev
                self._last_error = ""
                self._asleep = False
                self.add_log("ok", f"Connected to {dev.info.name} (SN: {dev.info.serial})")
                self.render_all(force_hw=True)
                self._broadcast("device", self.device_status())
                return True
            except Exception as exc:
                self._last_error = str(exc)
                if self._device is dev:
                    self._device = None
                if prior_error != self._last_error:
                    self._broadcast("device", self.device_status())
                try:
                    dev.close()
                except Exception:
                    pass
                return False

    def _release_all_held_keys(self) -> None:
        with self._input_lock:
            held = list(self._held_vks.values())
            self._held_vks.clear()
            timers = list(self._long_timers.values())
            self._long_timers.clear()
            self._long_fired.clear()
            self.live.down.clear()
            self.pressed_keys.clear()
        for t in timers:
            try:
                t.cancel()
            except Exception:
                pass
        for vks in held:
            try:
                send_hotkey_up(vks)
            except Exception:
                pass

    def _handle_physical_key(self, key: int, is_pressed: bool) -> None:
        with self._lock:
            if not is_pressed and key in self.live.down:
                self.live.down.discard(key)
                return
            if is_pressed and self.live.frames:
                if self._device and self._device.info.protocol_version > 2:
                    self.live.down.add(key)
                self._last_activity = time.monotonic()
                if self._asleep:
                    self.toggle_sleep(False)
                else:
                    self.live.press(key, self.live.queue[0]["id"])
                return
        if is_pressed:
            with self._input_lock:
                self.pressed_keys.add(key)
            self._broadcast("key_event", {"key": key, "pressed": True})
            self.render_slot(key)

            with self._lock:
                slot_cfg = self.get_active_slots_dict().get(str(key))

            if not slot_cfg:
                if self._asleep:
                    self.trigger_slot(key, source="deck")
                return

            act = slot_cfg.get("action") or {}
            # Elgato Stream Deck plugins receive raw keyDown/keyUp directly (unless explicit long-press override)
            if act.get("type") == "elgato_plugin" and not (
                slot_cfg.get("long_press_enabled")
                and (slot_cfg.get("action_long") or {}).get("type", "none") != "none"
            ):
                if self._asleep:
                    self.toggle_sleep(False)
                    return
                self.button_widgets.press(slot_cfg, self.slot_uid(key), False)
                self._last_activity = time.monotonic()
                supports_release = self._device is not None and self._device.info.protocol_version > 2
                if supports_release:
                    self.plugins.handle_key_event(key, slot_cfg, is_down=True)
                else:
                    self.plugins.trigger_click(key, slot_cfg)
                return

            # Push-to-Talk / Hold Hotkey
            if act.get("type") == "hotkey" and (act.get("params") or {}).get("hold"):
                try:
                    self.button_widgets.press(slot_cfg, self.slot_uid(key), False)
                    vks = send_hotkey_down(str((act.get("params") or {}).get("keys") or ""))
                    with self._input_lock:
                        self._held_vks[key] = vks
                    self.add_log("info", f"[hold] Held {act['params'].get('keys')}")
                except Exception as exc:
                    self.add_log("error", f"[hold] {exc}")
                return

            # Long-Press detection (explicit or interactive timer/counter widgets on v3 release-capable devices)
            wkind = (act.get("params") or {}).get("kind") if act.get("type") == "widget" else None
            supports_release = self._device is not None and self._device.info.protocol_version > 2
            needs_long = supports_release and (
                bool(slot_cfg.get("long_press_enabled")) or wkind in ("stopwatch", "countdown", "note")
            )
            if needs_long and not self._asleep:
                ms = max(250, min(3000, int(slot_cfg.get("long_press_ms") or 500)))
                def _on_long(k: int = key) -> None:
                    should_fire = False
                    with self._input_lock:
                        self._long_timers.pop(k, None)
                        if k in self.pressed_keys:
                            self._long_fired.add(k)
                            should_fire = True
                    if should_fire:
                        self.trigger_slot(k, source="deck", is_long=True)

                t = threading.Timer(ms / 1000.0, _on_long)
                t.daemon = True
                with self._input_lock:
                    self._long_fired.discard(key)
                    old_t = self._long_timers.pop(key, None)
                    self._long_timers[key] = t
                if old_t:
                    old_t.cancel()
                t.start()
            else:
                self.trigger_slot(key, source="deck", is_long=False)
        else:
            with self._input_lock:
                self.pressed_keys.discard(key)
            self._broadcast("key_event", {"key": key, "pressed": False})
            self.render_slot(key)

            # Release Elgato plugin keyUp if applicable
            with self._lock:
                rel_slot = self.get_active_slots_dict().get(str(key))
            if rel_slot and (rel_slot.get("action") or {}).get("type") == "elgato_plugin" and not (
                rel_slot.get("long_press_enabled")
                and (rel_slot.get("action_long") or {}).get("type", "none") != "none"
            ):
                self.plugins.handle_key_event(key, rel_slot, is_down=False)
                return

            # Release Push-to-Talk held hotkey if active
            with self._input_lock:
                vks = self._held_vks.pop(key, None)
            if vks:
                try:
                    send_hotkey_up(vks)
                except Exception:
                    pass
                return

            # If a long-press timer was still pending, cancel it and fire short press atomically
            fire_short = False
            with self._input_lock:
                pending = self._long_timers.pop(key, None)
                already_fired = key in self._long_fired
                self._long_fired.discard(key)
                if pending is not None and not already_fired:
                    fire_short = True
            if pending is not None:
                pending.cancel()
            if fire_short:
                self.trigger_slot(key, source="deck", is_long=False)

    def _hid_loop(self) -> None:
        while not self._stop_event.is_set():
            dev = self._device
            if dev is None or not dev.is_open:
                if not self._try_connect():
                    self._stop_event.wait(2.0)
                continue
            try:
                ev = dev.read_event(timeout_ms=100)
                if ev is None:
                    continue
                key, is_pressed = ev
                self._handle_physical_key(key, is_pressed)
            except Exception as exc:
                self._handle_device_error(exc)
                self._stop_event.wait(1.0)

    def _ticker_loop(self) -> None:
        psutil.cpu_percent(interval=None)
        tick_n = 0
        while not self._stop_event.is_set():
            self._stop_event.wait(1.0)
            if self._stop_event.is_set():
                break
            tick_n += 1

            try:
                with self._lock:
                    kinds = set()
                    for slot in self.get_active_slots_dict().values():
                        action = slot.get("action") or {}
                        if action.get("type") == "widget":
                            kinds.add((action.get("params") or {}).get("kind"))
                        kinds.update(w["kind"] for _, w in enabled_widgets(slot))
                if kinds.intersection({"net_up", "net_down", "gpu"}):
                    self.widgets.sample_telemetry(gpu="gpu" in kinds)
            except Exception:
                pass

            # Poll ApplicationsToMonitor for active Elgato plugins every 2 seconds
            if tick_n % 2 == 0:
                with self.plugins._lock:
                    has_monitored = any(m.get_monitored_apps_for_current_os() for m in self.plugins.manifests.values())
                if has_monitored:
                    try:
                        names = {
                            str(p.info["name"]).lower()
                            for p in psutil.process_iter(["name"])
                            if p.info and p.info.get("name")
                        }
                        self.plugins.check_monitored_apps(names)
                    except Exception:
                        pass

            with self._lock:
                slots = self.get_active_slots_dict()
                widget_keys = [
                    int(k)
                    for k, v in slots.items()
                    if (v.get("action") or {}).get("type") == "widget"
                ]
            for wk in widget_keys:
                self.render_slot(wk)

            try:
                self._run_schedule(datetime.now())
            except Exception as exc:
                self.add_log("error", f"Scheduled profile switch failed: {exc}")

            if self.config.get("auto_switch") and time.monotonic() >= self._manual_profile_until:
                fg = get_foreground_process_name()
                if fg:
                    matched_id = None
                    with self._lock:
                        for p in self.config["profiles"]:
                            rule = (p.get("app_match") or "").strip().lower()
                            rule_base = rule[:-4] if (sys.platform != "win32" and rule.endswith(".exe")) else rule
                            if rule and (fg == rule or rule in fg or (rule_base and (fg == rule_base or rule_base in fg))):
                                matched_id = p["id"]
                                break
                        cur_id = self.config["active_profile_id"]
                    if matched_id and matched_id != cur_id:
                        self.add_log("info", f"Auto-switched profile for {fg}")
                        self.switch_profile(matched_id, manual=False)

            timeout_min = int(self.config.get("sleep_timeout_min") or 0)
            if timeout_min > 0 and not self._asleep:
                if time.monotonic() - self._last_activity >= timeout_min * 60:
                    self.toggle_sleep(True)
                    self.add_log("info", f"Auto-slept deck after {timeout_min} min idle")

    def _anim_loop(self) -> None:
        """Check visible layer deadlines, GIF frames and audio meters at 4 FPS."""
        while not self._stop_event.is_set():
            self._stop_event.wait(0.24)
            if self._stop_event.is_set() or (self._asleep and not self.live.frames):
                continue
            self._anim_frame += 1
            with self._lock:
                if self.live.frames:
                    self.live.tick()
                    continue
            anim_keys: list[int] = []
            with self._lock:
                slots = self.get_active_slots_dict()
                for k_str, v in slots.items():
                    if v.get("widgets") and self.button_widgets.refresh(int(k_str), v):
                        anim_keys.append(int(k_str))
                        continue
                    act = v.get("action") or {}
                    if act.get("type") == "widget" and (act.get("params") or {}).get("kind") == "audio_meter":
                        anim_keys.append(int(k_str))
                        continue
                    uid = self.slot_uid(int(k_str))
                    toggled = bool(v.get("toggle_enabled")) and self.toggle_states.get(uid, False)
                    st = (v.get("style_on") if toggled else v.get("style")) or {}
                    img_ref = st.get("image") or ""
                    if img_ref and is_animated_image(img_ref, self.icons_dir, self.icon_packs):
                        anim_keys.append(int(k_str))
            for ak in anim_keys:
                self.render_slot(ak)

    def start(self) -> None:
        self._stop_event.clear()
        self.render_all(force_hw=False)
        t_hid = threading.Thread(target=self._hid_loop, name="akp153-hid", daemon=True)
        t_tick = threading.Thread(target=self._ticker_loop, name="akp153-tick", daemon=True)
        t_anim = threading.Thread(target=self._anim_loop, name="akp153-anim", daemon=True)
        t_hid.start()
        t_tick.start()
        t_anim.start()
        self.obs_tally.start()
        self._threads = [t_hid, t_tick, t_anim]
        if sys.platform == "win32":
            listener = threading.Thread(target=shortcuts.watch, args=(self,), name="akp153-shortcuts", daemon=True)
            listener.start()
            self._threads.append(listener)

    def stop(self) -> None:
        self._stop_event.set()
        self._release_all_held_keys()
        self.obs_tally.stop()
        try:
            self.plugins.stop()
        except Exception:
            pass
        cur = threading.current_thread()
        for t in list(self._threads):
            if t is not cur and t.is_alive():
                t.join(timeout=1.0)
        self._threads.clear()
        dev = self._device
        self._device = None
        if dev is not None:
            try:
                dev.close()
            except Exception:
                pass
