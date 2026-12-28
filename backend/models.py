"""Data models & default starter configuration for AKP153 Studio."""

from __future__ import annotations

import copy
import json
import secrets
import sys
import uuid
from typing import Any

IS_WINDOWS = sys.platform == "win32"
IS_MACOS = sys.platform == "darwin"


ACTION_TYPES = [
    {"id": "none", "label": "None (Display Only)", "category": "General"},
    {"id": "python", "label": "Python Script / Function", "category": "Code"},
    {"id": "shell", "label": "Shell / Terminal", "category": "Code"},
    {"id": "hotkey", "label": "Hotkey / Push-to-Talk", "category": "Input"},
    {"id": "text", "label": "Type Text", "category": "Input"},
    {"id": "mouse", "label": "Mouse Click / Scroll", "category": "Input"},
    {"id": "open_app", "label": "Open App / File", "category": "System"},
    {"id": "open_url", "label": "Open Website URL", "category": "System"},
    {"id": "system", "label": "System Quick Control", "category": "System"},
    {"id": "window", "label": "Window Manager", "category": "System"},
    {"id": "media", "label": "Media & Volume", "category": "Media"},
    {"id": "app_volume", "label": "Per-App Volume Mixer", "category": "Media"},
    {"id": "audio_device", "label": "Audio Output & Mic Mute", "category": "Media"},
    {"id": "sound", "label": "Soundboard Audio", "category": "Media"},
    {"id": "obs", "label": "OBS Studio Control", "category": "Streaming"},
    {"id": "ai_prompt", "label": "AI Prompt / Screen Vision", "category": "AI"},
    {"id": "http", "label": "HTTP / Webhook", "category": "Network"},
    {"id": "udp", "label": "UDP Network Packet", "category": "Network"},
    {"id": "variable", "label": "Change Variable", "category": "Automation"},
    {"id": "if_else", "label": "If / Else", "category": "Automation"},
    {"id": "multi", "label": "Multi-Action (Seq / Cycle)", "category": "Automation"},
    {"id": "folder", "label": "Open Sub-Folder", "category": "Deck"},
    {"id": "folder_back", "label": "Exit Folder (Back)", "category": "Deck"},
    {"id": "page", "label": "Page Navigation", "category": "Deck"},
    {"id": "profile", "label": "Switch Profile", "category": "Deck"},
    {"id": "brightness", "label": "Deck Brightness", "category": "Deck"},
    {"id": "sleep", "label": "Sleep / Wake Deck", "category": "Deck"},
    {"id": "widget", "label": "Live Widget & Telemetry", "category": "Widgets"},
    {"id": "elgato_plugin", "label": "Elgato Plugin Action", "category": "Plugins"},
]


def new_id(prefix: str = "id") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


def default_style(
    title: str = "",
    subtitle: str = "",
    icon: str = "none",
    bg: str = "#131926",
    bg2: str = "#0d111b",
    accent: str = "#38bdf8",
    fg: str = "#f8fafc",
    border: bool = True,
    image: str = "",
    font_size: str = "md",
    text_align: str = "bottom",
    show_title: bool = True,
    icon_scale: int = 100,
    emoji: str = "",
) -> dict[str, Any]:
    return {
        "title": title,
        "subtitle": subtitle,
        "icon": icon,
        "emoji": emoji,
        "image": image,
        "bg": bg,
        "bg2": bg2,
        "accent": accent,
        "fg": fg,
        "border": border,
        "font_size": font_size,
        "text_align": text_align,
        "show_title": show_title,
        "icon_scale": icon_scale,
    }


def make_slot(
    action_type: str = "none",
    params: dict[str, Any] | None = None,
    *,
    title: str = "",
    subtitle: str = "",
    icon: str = "none",
    bg: str = "#131926",
    bg2: str = "#0d111b",
    accent: str = "#38bdf8",
    fg: str = "#f8fafc",
    border: bool = True,
    toggle_enabled: bool = False,
    style_on: dict[str, Any] | None = None,
    action_on: dict[str, Any] | None = None,
    long_press_enabled: bool = False,
    long_press_ms: int = 500,
    action_long: dict[str, Any] | None = None,
    folder_slots: dict[str, Any] | None = None,
    folder_name: str = "",
) -> dict[str, Any]:
    return {
        "action": {"type": action_type, "params": params or {}},
        "style": default_style(
            title=title, subtitle=subtitle, icon=icon, bg=bg, bg2=bg2, accent=accent, fg=fg, border=border
        ),
        "toggle_enabled": toggle_enabled,
        "style_on": style_on
        or default_style(
            title=title or "ON",
            subtitle="Active",
            icon=icon,
            bg="#0e2a1f",
            bg2="#081a14",
            accent="#22c55e",
            fg="#f8fafc",
            border=border,
        ),
        "action_on": action_on or {"type": "none", "params": {}},
        "long_press_enabled": long_press_enabled,
        "long_press_ms": long_press_ms,
        "action_long": action_long or {"type": "none", "params": {}},
        "folder_slots": folder_slots or {},
        "folder_name": folder_name,
    }


def create_default_config() -> dict[str, Any]:
    """Rich out-of-the-box starter configuration showcasing parity + Python superpowers."""
    page1_slots = {
        "0": make_slot("media", {"command": "prev"}, title="Prev", icon="prev", accent="#38bdf8"),
        "1": make_slot("media", {"command": "play_pause"}, title="Play", icon="play", accent="#22c55e"),
        "2": make_slot("media", {"command": "next"}, title="Next", icon="next", accent="#38bdf8"),
        "3": make_slot(
            "media",
            {"command": "vol_mute"},
            title="Mute",
            icon="mute",
            accent="#f43f5e",
            toggle_enabled=True,
            style_on=default_style(
                title="Muted", subtitle="Audio", icon="mute", bg="#33111c", bg2="#1e0a11", accent="#ef4444"
            ),
            action_on={"type": "media", "params": {"command": "vol_mute"}},
        ),
        "4": make_slot(
            "python",
            {
                "mode": "inline",
                "code": (
                    "import datetime, platform\n"
                    "now = datetime.datetime.now().strftime('%H:%M:%S')\n"
                    "print(f'Hello from AKP153 at {now} on {platform.node()}!')\n"
                ),
            },
            title="Python",
            subtitle="Run",
            icon="python",
            bg="#152238",
            bg2="#0c1322",
            accent="#facc15",
        ),
        "5": make_slot("widget", {"kind": "clock"}, title="TIME", icon="clock", bg="#0d1526", bg2="#090f1d", accent="#38bdf8"),
        "6": make_slot("media", {"command": "vol_down"}, title="Vol -", icon="volume", accent="#94a3b8"),
        "7": make_slot("media", {"command": "vol_up"}, title="Vol +", icon="volume", accent="#38bdf8"),
        "8": make_slot("open_app", {"target": "calc.exe" if IS_WINDOWS else ("Calculator" if IS_MACOS else "gnome-calculator"), "args": ""}, title="Calc", icon="calc", accent="#a855f7"),
        "9": make_slot("system", {"command": "screenshot"}, title="Snip", subtitle="Screen", icon="keyboard", accent="#fb923c"),
        "10": make_slot("open_url", {"url": "https://github.com"}, title="GitHub", icon="globe", accent="#e2e8f0"),
        "11": make_slot("widget", {"kind": "cpu"}, title="CPU", icon="cpu", bg="#0d1526", bg2="#090f1d", accent="#22c55e"),
        "12": make_slot("brightness", {"mode": "down", "step": 20}, title="Dim -", icon="sun", accent="#94a3b8"),
        "13": make_slot("brightness", {"mode": "up", "step": 20}, title="Bright +", icon="sun", accent="#facc15"),
        "14": make_slot("sleep", {}, title="Sleep", icon="moon", accent="#818cf8"),
        "15": make_slot("open_app", {"target": "wt.exe" if IS_WINDOWS else ("Terminal" if IS_MACOS else "x-terminal-emulator"), "args": ""}, title="Terminal", icon="terminal", accent="#10b981"),
        "16": make_slot("page", {"mode": "next"}, title="Page 2", icon="arrow-right", bg="#172033", bg2="#0e1422", accent="#38bdf8"),
        "17": make_slot("widget", {"kind": "ram"}, title="RAM", icon="ram", bg="#0d1526", bg2="#090f1d", accent="#fb923c"),
    }

    page2_slots = {
        "0": make_slot("page", {"mode": "prev"}, title="Back", icon="back", accent="#38bdf8"),
        "1": make_slot(
            "shell",
            {"shell": "powershell", "command": "ipconfig | Select-String IPv4"}
            if IS_WINDOWS
            else (
                {"shell": "zsh", "command": "ipconfig getifaddr en0 || ifconfig | grep 'inet '"}
                if IS_MACOS
                else {"shell": "bash", "command": "ip -4 -br addr"}
            ),
            title="My IP",
            icon="network",
            accent="#06b6d4",
        ),
        "2": make_slot("text", {"text": "Hello from AKP153 Studio!"}, title="Type", subtitle="Snippet", icon="keyboard", accent="#a855f7"),
        "3": make_slot("http", {"method": "GET", "url": "https://api.github.com/zen", "headers": {}, "body": ""}, title="GitHub", subtitle="Zen API", icon="webhook", accent="#f59e0b"),
        "4": make_slot(
            "multi",
            {
                "mode": "sequence",
                "steps": [
                    {"type": "python", "params": {"mode": "inline", "code": "print('Step 1 started!')"}, "delay_ms": 300},
                    {"type": "python", "params": {"mode": "inline", "code": "print('Step 2 complete!')"}, "delay_ms": 0},
                ],
            },
            title="Multi",
            subtitle="2 Steps",
            icon="bolt",
            accent="#ec4899",
        ),
        "5": make_slot("widget", {"kind": "calendar"}, title="DATE", icon="clock", bg="#0d1526", bg2="#090f1d", accent="#FF784F"),
        "11": make_slot("widget", {"kind": "net_down"}, title="DOWN", icon="network", bg="#0d1526", bg2="#090f1d", accent="#22c55e"),
        "17": make_slot("widget", {"kind": "disk"}, title="DISK", icon="disk", bg="#0d1526", bg2="#090f1d", accent="#a855f7"),
    }

    return {
        "version": 2,
        "brightness": 80,
        "sleep_timeout_min": 0,
        "auto_switch": True,
        "wallpaper": "",
        "screensaver": "",
        "preferred_device_serial": "",
        "lan_access": False,
        "open_in_browser": False,
        "companion_token": secrets.token_urlsafe(18),
        "obs": {"host": "127.0.0.1", "port": 4455, "password": "", "tally_enabled": False},
        "llm": {
            "base_url": "https://api.openai.com/v1",
            "api_key": "",
            "model": "gpt-4o-mini",
            "vision_model": "",
            "temperature": 0.3,
            "max_tokens": 1024,
            "system_prompt": "",
        },
        "active_profile_id": "default",
        "profiles": [
            {
                "id": "default",
                "name": "Main Studio",
                "app_match": "",
                "pages": [
                    {"id": "page_1", "name": "Home", "slots": page1_slots},
                    {"id": "page_2", "name": "Automation", "slots": page2_slots},
                ],
            }
        ],
    }


def ensure_valid_config(raw: dict[str, Any]) -> dict[str, Any]:
    cfg = copy.deepcopy(raw) if isinstance(raw, dict) else create_default_config()
    cfg.setdefault("version", 2)
    cfg.setdefault("brightness", 80)
    cfg.setdefault("sleep_timeout_min", 0)
    cfg.setdefault("auto_switch", True)
    cfg.setdefault("wallpaper", "")
    cfg.setdefault("screensaver", "")
    cfg.setdefault("preferred_device_serial", "")
    cfg.setdefault("lan_access", False)
    cfg.setdefault("open_in_browser", False)
    if not str(cfg.get("companion_token") or "").strip():
        cfg["companion_token"] = secrets.token_urlsafe(18)
    obs = cfg.get("obs")
    if not isinstance(obs, dict):
        cfg["obs"] = {"host": "127.0.0.1", "port": 4455, "password": "", "tally_enabled": False}
    else:
        obs.setdefault("host", "127.0.0.1")
        obs.setdefault("port", 4455)
        obs.setdefault("password", "")
        obs.setdefault("tally_enabled", False)
    llm = cfg.get("llm")
    if not isinstance(llm, dict):
        cfg["llm"] = {
            "base_url": "https://api.openai.com/v1",
            "api_key": "",
            "model": "gpt-4o-mini",
            "vision_model": "",
            "temperature": 0.3,
            "max_tokens": 1024,
            "system_prompt": "",
        }
    else:
        llm.setdefault("base_url", "https://api.openai.com/v1")
        llm.setdefault("api_key", "")
        llm.setdefault("model", "gpt-4o-mini")
        llm.setdefault("vision_model", "")
        llm.setdefault("temperature", 0.3)
        llm.setdefault("max_tokens", 1024)
        llm.setdefault("system_prompt", "")
    profiles = cfg.get("profiles")
    if not isinstance(profiles, list) or not profiles:
        return create_default_config()
    def _ensure_slot_contexts(slots_map: Any) -> None:
        if not isinstance(slots_map, dict):
            return
        for slot in slots_map.values():
            if not isinstance(slot, dict):
                continue
            act = slot.get("action")
            if isinstance(act, dict) and act.get("type") == "elgato_plugin":
                params = act.setdefault("params", {})
                if isinstance(params, dict):
                    if not str(params.get("context_id") or "").strip():
                        params["context_id"] = new_id("ctx")
                    if not isinstance(params.get("settings"), dict):
                        params["settings"] = {}
                    params.setdefault("state", 0)
                    params.setdefault("use_plugin_visuals", True)
            _ensure_slot_contexts(slot.get("folder_slots"))

    for p in profiles:
        p.setdefault("id", new_id("prof"))
        p.setdefault("name", "Profile")
        p.setdefault("app_match", "")
        if not p.get("pages"):
            p["pages"] = [{"id": new_id("page"), "name": "Page 1", "slots": {}}]
        for pg in p["pages"]:
            pg.setdefault("id", new_id("page"))
            pg.setdefault("name", "Page")
            pg.setdefault("slots", {})
            _ensure_slot_contexts(pg["slots"])
    ids = [p["id"] for p in profiles]
    if cfg.get("active_profile_id") not in ids:
        cfg["active_profile_id"] = ids[0]
    return cfg


_SENSITIVE_HEADER_KEYS = {
    "authorization",
    "proxy-authorization",
    "x-api-key",
    "api-key",
    "apikey",
    "x-auth-token",
    "cookie",
    "set-cookie",
    "x-companion-token",
}


def _redact_action_secrets(action: Any) -> None:
    if not isinstance(action, dict):
        return
    params = action.get("params")
    if not isinstance(params, dict):
        return
    if action.get("type") == "http":
        headers = params.get("headers")
        if isinstance(headers, dict):
            for k in list(headers.keys()):
                if str(k).strip().lower() in _SENSITIVE_HEADER_KEYS:
                    headers[k] = ""
        elif isinstance(headers, str) and headers.strip():
            # Redact raw JSON/line headers containing sensitive keys
            try:
                parsed = json.loads(headers)
                if isinstance(parsed, dict):
                    changed = False
                    for k in list(parsed.keys()):
                        if str(k).strip().lower() in _SENSITIVE_HEADER_KEYS:
                            parsed[k] = ""
                            changed = True
                    if changed:
                        params["headers"] = json.dumps(parsed)
            except Exception:
                redacted_lines = []
                for line in headers.splitlines():
                    if ":" in line and line.split(":", 1)[0].strip().lower() in _SENSITIVE_HEADER_KEYS:
                        redacted_lines.append(f"{line.split(':', 1)[0]}: ")
                    else:
                        redacted_lines.append(line)
                params["headers"] = "\n".join(redacted_lines)
    if action.get("type") == "if_else":
        _redact_action_secrets(params.get("then"))
        _redact_action_secrets(params.get("else"))
    if action.get("type") == "multi" and isinstance(params.get("steps"), list):
        for step in params["steps"]:
            _redact_action_secrets(step)


def _redact_slots_secrets(slots: Any) -> None:
    if not isinstance(slots, dict):
        return
    for slot in slots.values():
        if not isinstance(slot, dict):
            continue
        for field in ("action", "action_on", "action_long"):
            _redact_action_secrets(slot.get(field))
        _redact_slots_secrets(slot.get("folder_slots"))


def redact_config_secrets(cfg: dict[str, Any]) -> dict[str, Any]:
    """Return a deep copy of studio config with API keys, passwords, and tokens stripped."""
    clean = copy.deepcopy(cfg)
    clean["companion_token"] = ""
    if isinstance(clean.get("llm"), dict):
        clean["llm"]["api_key"] = ""
    if isinstance(clean.get("obs"), dict):
        clean["obs"]["password"] = ""
    for prof in clean.get("profiles") or []:
        if not isinstance(prof, dict):
            continue
        for page in prof.get("pages") or []:
            if isinstance(page, dict):
                _redact_slots_secrets(page.get("slots"))
    return clean
