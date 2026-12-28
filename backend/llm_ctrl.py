"""OpenAI-compatible LLM client, Screen Vision capture, and AI Deck/Script Generators.

Works with OpenAI, local Ollama (http://localhost:11434/v1), LM Studio (http://localhost:1234/v1),
OpenRouter, Groq, Gemini OpenAI-compatibility endpoint, or any custom /v1/chat/completions server.
"""

from __future__ import annotations

import base64
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import httpx
from PIL import Image, ImageGrab

from .models import ACTION_TYPES, default_style, make_slot, new_id
from .renderer import BUILTIN_ICONS
from .window_ctrl import clipboard_get, clipboard_set

IS_WINDOWS = sys.platform == "win32"
IS_LINUX = sys.platform.startswith("linux")
IS_MACOS = sys.platform == "darwin"

if IS_WINDOWS:
    import ctypes
    import ctypes.wintypes as w

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _user32.GetForegroundWindow.restype = w.HWND
    _user32.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]


def _normalize_base_url(raw: str) -> str:
    url = (raw or "https://api.openai.com/v1").strip().rstrip("/")
    if not url:
        return "https://api.openai.com/v1"
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    return url


def _auth_headers(llm_cfg: dict[str, Any]) -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    api_key = str(llm_cfg.get("api_key") or "").strip()
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    return headers


def test_llm_connection(llm_cfg: dict[str, Any]) -> dict[str, Any]:
    """Test OpenAI-compatible endpoint and fetch available model IDs."""
    base = _normalize_base_url(str(llm_cfg.get("base_url") or ""))
    headers = _auth_headers(llm_cfg)
    try:
        with httpx.Client(timeout=12.0) as client:
            resp = client.get(f"{base}/models", headers=headers)
            if resp.status_code == 200:
                payload = resp.json()
                raw_data = payload.get("data") if isinstance(payload, dict) else payload
                models: list[str] = []
                if isinstance(raw_data, list):
                    for item in raw_data:
                        if isinstance(item, dict) and item.get("id"):
                            models.append(str(item["id"]))
                        elif isinstance(item, str):
                            models.append(item)
                models = sorted(set(models))
                return {"ok": True, "models": models, "count": len(models)}
            # Some OpenAI-compat gateways return 404/405 on /models; test a tiny chat ping
            model = str(llm_cfg.get("model") or "gpt-4o-mini").strip()
            ping = client.post(
                f"{base}/chat/completions",
                headers=headers,
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": "Reply with OK"}],
                    "max_tokens": 8,
                },
            )
            if ping.status_code == 200:
                return {"ok": True, "models": [model], "count": 1}
            err_txt = ping.text[:220] or resp.text[:220]
            return {"ok": False, "models": [], "error": f"HTTP {ping.status_code}: {err_txt}"}
    except Exception as exc:
        return {"ok": False, "models": [], "error": str(exc)}


def _effective_max_tokens(llm_cfg: dict[str, Any], floor: int, cap: int = 16384) -> int:
    """Honor user's configured max_tokens while ensuring reasoning models have enough headroom."""
    try:
        user_max = int(llm_cfg.get("max_tokens") or 1024)
    except (TypeError, ValueError):
        user_max = 1024
    return min(max(user_max, floor), cap)


def _strip_think_tags(text: str) -> str:
    """Remove <think>...</think> reasoning blocks emitted inside content by local thinking models."""
    cleaned = re.sub(r"<think>[\s\S]*?</think>", "", text, flags=re.IGNORECASE).strip()
    if cleaned.lower().startswith("<think>"):
        # Unclosed <think> block (truncated before final answer)
        return ""
    return cleaned


def chat_completion(
    llm_cfg: dict[str, Any],
    messages: list[dict[str, Any]],
    *,
    model_override: str = "",
    temperature: float | None = None,
    max_tokens: int | None = None,
    timeout: float = 60.0,
) -> str:
    """Call an OpenAI-compatible /chat/completions endpoint and return assistant text."""
    base = _normalize_base_url(str(llm_cfg.get("base_url") or ""))
    model = (model_override or str(llm_cfg.get("model") or "")).strip()
    if not model:
        raise ValueError("No LLM model configured (set Base URL & Model in Studio Settings)")

    temp = float(llm_cfg.get("temperature", 0.3)) if temperature is None else float(temperature)
    max_tok = int(llm_cfg.get("max_tokens", 1024)) if max_tokens is None else int(max_tokens)

    body: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temp,
        "max_tokens": max_tok,
    }
    headers = _auth_headers(llm_cfg)

    with httpx.Client(timeout=timeout) as client:
        resp = client.post(f"{base}/chat/completions", headers=headers, json=body)
        if resp.status_code >= 400:
            try:
                err_obj = resp.json()
                err_msg = (err_obj.get("error") or {}).get("message") or resp.text[:260]
            except Exception:
                err_msg = resp.text[:260]
            raise RuntimeError(f"LLM HTTP {resp.status_code}: {err_msg}")
        try:
            data = resp.json()
        except Exception as exc:
            raise RuntimeError(f"LLM returned non-JSON response: {resp.text[:200]}") from exc

    if isinstance(data, dict) and data.get("error"):
        err_val = data["error"]
        err_msg = err_val.get("message") if isinstance(err_val, dict) else str(err_val)
        raise RuntimeError(f"LLM provider error: {err_msg}")

    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError("LLM returned no choices")
    choice0 = choices[0]
    finish_reason = str(choice0.get("finish_reason") or "").lower()
    msg = choice0.get("message") or {}
    content = msg.get("content")
    if isinstance(content, list):
        parts = [p.get("text", "") for p in content if isinstance(p, dict)]
        content = "".join(parts)
    text = _strip_think_tags(str(content or "").strip())

    if not text:
        has_reasoning = bool(msg.get("reasoning") or msg.get("reasoning_content"))
        if finish_reason == "length" or has_reasoning:
            raise RuntimeError(
                f"Model '{model}' exhausted max_tokens ({max_tok}) while reasoning before producing output. "
                "Increase Max Tokens in Settings or choose a faster non-reasoning model."
            )
        raise RuntimeError(f"Model '{model}' returned an empty response (finish_reason={finish_reason or 'unknown'})")
    return text


def ask_ai_simple(
    llm_cfg: dict[str, Any],
    prompt: str,
    *,
    system: str = "",
    model: str = "",
) -> str:
    """Simple helper exposed to user Python scripts (`ask_ai(prompt)`)."""
    msgs: list[dict[str, Any]] = []
    sys_prompt = system or str(llm_cfg.get("system_prompt") or "").strip()
    if sys_prompt:
        msgs.append({"role": "system", "content": sys_prompt})
    msgs.append({"role": "user", "content": str(prompt)})
    return chat_completion(llm_cfg, msgs, model_override=model)


def _grab_linux_screen(mode: str) -> Image.Image:
    """Capture active window or full screen on Linux (Wayland & X11)."""
    with tempfile.TemporaryDirectory() as tmp:
        out_path = Path(tmp) / "capture.png"
        is_wayland = bool(os.environ.get("WAYLAND_DISPLAY"))

        # Wayland-native tools first
        if is_wayland and shutil.which("grim"):
            proc = subprocess.run(["grim", str(out_path)], capture_output=True, timeout=6.0)
            if proc.returncode == 0 and out_path.is_file():
                return Image.open(out_path).copy()

        # Desktop-native screenshot CLIs (work on both Wayland & X11 in GNOME/KDE)
        if shutil.which("gnome-screenshot"):
            cmd = ["gnome-screenshot", "-w", "-f", str(out_path)] if mode == "screen_window" else ["gnome-screenshot", "-f", str(out_path)]
            proc = subprocess.run(cmd, capture_output=True, timeout=6.0)
            if proc.returncode == 0 and out_path.is_file():
                return Image.open(out_path).copy()

        if shutil.which("spectacle"):
            cmd = ["spectacle", "-b", "-n", "-a", "-o", str(out_path)] if mode == "screen_window" else ["spectacle", "-b", "-n", "-f", "-o", str(out_path)]
            proc = subprocess.run(cmd, capture_output=True, timeout=6.0)
            if proc.returncode == 0 and out_path.is_file():
                return Image.open(out_path).copy()

        # X11 CLIs
        if shutil.which("scrot"):
            cmd = ["scrot", "-u", str(out_path)] if mode == "screen_window" else ["scrot", str(out_path)]
            proc = subprocess.run(cmd, capture_output=True, timeout=6.0)
            if proc.returncode == 0 and out_path.is_file():
                return Image.open(out_path).copy()

        if shutil.which("import"):
            target_win = "root"
            if mode == "screen_window" and shutil.which("xdotool"):
                wid = subprocess.run(["xdotool", "getactivewindow"], capture_output=True, text=True, timeout=2.0)
                if wid.returncode == 0 and wid.stdout.strip():
                    target_win = wid.stdout.strip()
            proc = subprocess.run(["import", "-window", target_win, str(out_path)], capture_output=True, timeout=6.0)
            if proc.returncode == 0 and out_path.is_file():
                return Image.open(out_path).copy()

    # Fallback: Pillow ImageGrab (supports X11/xcb on Linux)
    bbox = None
    if mode == "screen_window":
        from .window_ctrl import _linux_active_window_geometry
        geom = _linux_active_window_geometry()
        if geom and geom[2] > 40 and geom[3] > 40:
            bbox = (geom[0], geom[1], geom[0] + geom[2], geom[1] + geom[3])
    return ImageGrab.grab(bbox=bbox)


def _grab_macos_screen(mode: str) -> Image.Image:
    """Capture screen on macOS using built-in `screencapture` (with Pillow fallback)."""
    with tempfile.TemporaryDirectory() as tmp:
        out_path = Path(tmp) / "capture.png"
        if shutil.which("screencapture"):
            proc = subprocess.run(["screencapture", "-x", str(out_path)], capture_output=True, timeout=6.0)
            if proc.returncode == 0 and out_path.is_file():
                return Image.open(out_path).copy()
    return ImageGrab.grab()


def capture_screen_data_url(mode: str = "screen_window") -> str:
    """Capture active window or full screen as a resized JPEG data URL for Vision LLMs."""
    if IS_WINDOWS:
        bbox = None
        if mode == "screen_window":
            hwnd = _user32.GetForegroundWindow()
            if hwnd:
                rect = w.RECT()
                if _user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                    if rect.right - rect.left > 40 and rect.bottom - rect.top > 40:
                        bbox = (rect.left, rect.top, rect.right, rect.bottom)
        img = ImageGrab.grab(bbox=bbox, all_screens=(bbox is None))
    elif IS_LINUX:
        img = _grab_linux_screen(mode)
    elif IS_MACOS:
        img = _grab_macos_screen(mode)
    else:
        img = ImageGrab.grab()
    # Cap resolution to 1280px max dimension for fast, token-efficient vision requests
    max_dim = 1280
    if max(img.size) > max_dim:
        img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=82)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def _extract_json_block(text: str) -> Any:
    cleaned = _strip_think_tags(text).strip()
    if not cleaned:
        raise ValueError("LLM returned empty content instead of JSON")
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned, re.IGNORECASE)
    if fence:
        cleaned = fence.group(1).strip()
    start_obj = cleaned.find("{")
    start_arr = cleaned.find("[")
    starts = [s for s in (start_obj, start_arr) if s != -1]
    if starts:
        cleaned = cleaned[min(starts):]
    try:
        obj, _ = json.JSONDecoder().raw_decode(cleaned)
        return obj
    except json.JSONDecodeError as exc:
        preview = cleaned[:140].replace("\n", " ")
        raise ValueError(
            f"LLM returned invalid or truncated JSON ({exc.msg}). Preview: {preview!r}"
        ) from exc


def _strip_code_fences(text: str) -> str:
    cleaned = text.strip()
    fence = re.search(r"```(?:python|py)?\s*([\s\S]*?)```", cleaned, re.IGNORECASE)
    if fence:
        return fence.group(1).strip()
    return cleaned


def run_ai_prompt_action(
    llm_cfg: dict[str, Any],
    params: dict[str, Any],
    *,
    send_hotkey_fn,
    type_text_fn,
    engine: Any,
    slot_key: int,
) -> str:
    """Execute a 1-tap physical AI key (Selection / Clipboard / Screen Vision -> Paste / Clipboard / Type / Console)."""
    prompt = str(params.get("prompt") or "").strip()
    if not prompt:
        raise ValueError("AI Prompt is empty")

    input_mode = str(params.get("input_mode") or "selection").strip().lower()
    output_mode = str(params.get("output_mode") or "replace_paste").strip().lower()
    model_override = str(params.get("model") or "").strip()

    # 1. Gather input
    user_content: Any = prompt
    copy_key = "Cmd+C" if IS_MACOS else "Ctrl+C"
    paste_key = "Cmd+V" if IS_MACOS else "Ctrl+V"
    if input_mode == "selection":
        send_hotkey_fn(copy_key)
        time.sleep(0.14)
        clip = clipboard_get()
        if not clip.strip():
            raise RuntimeError("No selected text captured (clipboard was empty)")
        user_content = f"{prompt}\n\n---\n{clip}"
    elif input_mode == "clipboard":
        clip = clipboard_get()
        if not clip.strip():
            raise RuntimeError("Clipboard is empty")
        user_content = f"{prompt}\n\n---\n{clip}"
    elif input_mode in ("screen_window", "screen_full"):
        img_url = capture_screen_data_url(input_mode)
        if not model_override:
            model_override = str(llm_cfg.get("vision_model") or "").strip()
        user_content = [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": img_url}},
        ]

    # 2. Show brief live "Thinking..." status on the physical key (bound to exact slot reference)
    orig_sub: str | None = None
    target_slot: dict[str, Any] | None = None
    with engine._lock:
        slot = engine.get_active_slots_dict().get(str(slot_key))
        if slot and isinstance(slot.get("style"), dict) and slot["style"].get("subtitle") != "Thinking…":
            target_slot = slot
            orig_sub = slot["style"].get("subtitle", "")
            slot["style"]["subtitle"] = "Thinking…"
    if target_slot is not None:
        engine.render_slot(slot_key)

    try:
        sys_default = (
            "You are integrated into AKP153 Studio macro deck. "
            "For text transformations (grammar, translation, refactor, summary), return ONLY the transformed output without extra preamble or markdown fences unless requested."
        )
        custom_sys = str(llm_cfg.get("system_prompt") or "").strip()
        messages = [
            {"role": "system", "content": custom_sys or sys_default},
            {"role": "user", "content": user_content},
        ]
        result = chat_completion(llm_cfg, messages, model_override=model_override)
    finally:
        if target_slot is not None and orig_sub is not None:
            with engine._lock:
                style = target_slot.get("style")
                if isinstance(style, dict) and style.get("subtitle") == "Thinking…":
                    style["subtitle"] = orig_sub
            engine.render_slot(slot_key)

    if not result:
        return "LLM returned empty response"

    # 3. Deliver output
    if output_mode == "replace_paste":
        clipboard_set(result)
        time.sleep(0.06)
        send_hotkey_fn(paste_key)
        engine.push_toast("AI pasted transformed text")
        return f"Pasted: {result[:140]}"
    if output_mode == "clipboard":
        clipboard_set(result)
        engine.push_toast("AI result copied to clipboard")
        return f"Copied: {result[:180]}"
    if output_mode == "type":
        type_text_fn(result)
        return f"Typed: {result[:140]}"
    # console mode
    engine.push_toast(result[:90])
    return result[:500]


def generate_python_code(
    llm_cfg: dict[str, Any],
    instruction: str,
    *,
    existing_code: str = "",
    mode: str = "action",
    last_error: str = "",
) -> str:
    """AI Python Copilot for inline scripts and scheduled Python Live Widgets."""
    platform_name = "Windows" if IS_WINDOWS else ("macOS" if IS_MACOS else "Linux")
    if mode == "widget":
        sys_msg = (
            f"You write short, clean Python 3 live widget scripts for AKP153 Studio ({platform_name} LCD macro deck). "
            "Available globals: httpx, psutil, datetime, json, math, clipboard_get. "
            "Set variables: value (short string <=8 chars), subtitle (<=11 chars), optional pct (float 0..100 for gauge bar), optional accent ('#hex'). "
            "Return ONLY raw Python code without markdown fences or explanations."
        )
    else:
        sys_msg = (
            f"You write concise, safe Python 3 scripts for AKP153 Studio ({platform_name} LCD macro deck). "
            "Built-in globals already injected: slot, toggled, httpx, psutil, set_tile_text(title, sub), "
            "set_tile_color(bg, accent=None, bg2=None, fg=None), set_tile_icon(icon), set_tile_emoji(emoji), "
            "set_brightness(0..100), switch_profile(id), goto_page(idx), enter_folder(k), exit_folder(), "
            "clipboard_get(), clipboard_set(text), toast(msg), "
            "notify_deck(title, choices=None, priority=1, ttl=60, progress=None, uid=None), "
            "notification_result(uid), ask_ai(prompt). "
            "Use print() to log output to the Live Activity Console. "
            "Return ONLY raw Python code without markdown fences or explanations."
        )

    parts = [f"Request: {instruction.strip()}"]
    if existing_code.strip():
        parts.append(f"Current code:\n{existing_code}")
    if last_error.strip():
        parts.append(f"Recent error/output to fix:\n{last_error}")

    raw = chat_completion(
        llm_cfg,
        [{"role": "system", "content": sys_msg}, {"role": "user", "content": "\n\n".join(parts)}],
        temperature=0.2,
        max_tokens=_effective_max_tokens(llm_cfg, floor=3072),
        timeout=90.0,
    )
    return _strip_code_fences(raw)


_WIDGET_KINDS = (
    "clock calendar weather world_clock stopwatch countdown now_playing python_widget page_indicator "
    "cpu ram gpu disk battery net_down net_up note audio_meter volume mic_mute output_mute "
    "obs_record obs_duration obs_stream obs_scene obs_mute variable"
).split()
_WIDGET_LAYOUTS = ("badge", "subtitle", "progress_bar", "ring", "background", "full")
_WIDGET_POSITIONS = ("top-left", "top", "top-right", "left", "center", "right",
                     "bottom-left", "bottom", "bottom-right")


def generate_widget_from_prompt(llm_cfg: dict[str, Any], description: str, *, empty=False) -> dict[str, Any]:
    """Produce an editable draft only. Never run generated code or alter a slot."""
    default = "full" if empty else "badge"
    system = f"""Design one live widget layer for an AKP153 LCD button on {sys.platform}.
Return only one flat JSON object, no markdown, action, id or nested params.
Required kind from {", ".join(_WIDGET_KINDS)}. Prefer built-in sources.
layout from {", ".join(_WIDGET_LAYOUTS)}, default {default}. Use full for whole-tile artwork.
Optional position from {", ".join(_WIDGET_POSITIONS)}, x and y offsets in percent (-100..100),
opacity 0..1, font_size 8..24, color #RRGGBB, refresh seconds 1..3600 (audio_meter minimum 0.24).
Numeric displays accept maximum, warning and critical thresholds, warning_color and critical_color.
Network speed uses KiB/s. obs_duration uses seconds. Use badge or subtitle for text.
weather takes city and unit C or F, world_clock timezone and label, countdown duration_sec,
note text and counter boolean, variable name, obs_mute input. Timers and counters can use follow_press.
For custom data only, use python_widget with interval_sec (2..3600, default 60) and code as a JSON string.
One read-only Python sample per invocation. Globals include httpx, psutil, datetime, json and math.
Set value (up to 8 chars), subtitle (up to 11), optional pct (0..100). Use short HTTP timeouts,
handle errors, never loop, sleep, access secrets, change files or launch processes."""
    raw = chat_completion(
        llm_cfg, [{"role": "system", "content": system}, {"role": "user", "content": description.strip()}],
        temperature=0.2, max_tokens=_effective_max_tokens(llm_cfg, floor=3072), timeout=90.0,
    )
    obj = _extract_json_block(raw)
    if not isinstance(obj, dict) or obj.get("kind") not in _WIDGET_KINDS:
        raise ValueError("The model returned an unknown widget source. Try a more specific description.")
    kind = obj["kind"]
    layout = obj.get("layout", default)
    if layout not in _WIDGET_LAYOUTS:
        raise ValueError("The model returned an unsupported widget layout.")
    draft = {"id": new_id("widget"), "kind": kind, "layout": layout}
    if obj.get("position") in _WIDGET_POSITIONS:
        draft["position"] = obj["position"]
    for field in ("color", "warning_color", "critical_color"):
        if re.fullmatch(r"#[a-fA-F0-9]{6}", str(obj.get(field))):
            draft[field] = obj[field]
    ranges = {"x": (-100, 100), "y": (-100, 100), "opacity": (0, 1), "font_size": (8, 24),
              "refresh": (0.24 if kind == "audio_meter" else 1, 3600),
              "maximum": (0.01, 1e12), "warning": (-1e12, 1e12), "critical": (-1e12, 1e12)}
    if kind == "countdown":
        ranges["duration_sec"] = (5, 2**31 - 1)
    if kind == "python_widget":
        ranges["interval_sec"] = (2, 3600)
        code = obj.get("code")
        if not isinstance(code, str) or not code.strip():
            raise ValueError("The model omitted the Python widget script.")
        draft["code"] = _strip_code_fences(code)
        compile(draft["code"], "<widget draft>", "exec")
        draft["interval_sec"] = 60
    for field, (low, high) in ranges.items():
        value = obj.get(field)
        if type(value) in (float, int) and math.isfinite(value):
            value = max(low, min(high, value))
            draft[field] = int(value) if field.endswith("_sec") else value
    for field in ("name", "city", "timezone", "label", "text", "input"):
        if isinstance(obj.get(field), str):
            draft[field] = obj[field].strip()[:128]
    if kind == "weather":
        draft["unit"] = "F" if obj.get("unit") == "F" else "C"
    if kind in ("note", "countdown", "stopwatch"):
        draft["follow_press"] = obj.get("follow_press", True) is True
    if kind == "note":
        draft["counter"] = obj.get("counter") is True
    return draft


def generate_slot_from_prompt(llm_cfg: dict[str, Any], description: str) -> dict[str, Any]:
    """Generate a single complete AKP153 SlotConfig from a natural language description."""
    action_ids = [a["id"] for a in ACTION_TYPES]
    platform_name = "Windows" if IS_WINDOWS else ("macOS" if IS_MACOS else "Linux")
    shell_hint = "powershell" if IS_WINDOWS else ("zsh" if IS_MACOS else "bash")
    app_hint = "calc.exe" if IS_WINDOWS else ("Calculator" if IS_MACOS else "gnome-calculator")
    proc_hint = "spotify.exe" if IS_WINDOWS else "spotify"
    sys_msg = f"""You design single macro-deck keys for AKP153 Studio ({platform_name} 95x95 LCD keys).
Return ONLY a valid JSON object matching this schema (no markdown, no explanation):
{{
  "action": {{"type": "<one of {action_ids}>", "params": {{...}}}},
  "style": {{
    "title": "<short <=10 chars>",
    "subtitle": "<short <=10 chars or empty>",
    "icon": "<one of {BUILTIN_ICONS}>",
    "emoji": "<optional single emoji or empty string>",
    "bg": "#131926",
    "bg2": "#0d111b",
    "accent": "#FF784F",
    "fg": "#FAF9F6",
    "border": true
  }},
  "toggle_enabled": false
}}
Action param hints:
- python: {{"mode":"inline","code":"..."}}
- shell: {{"shell":"{shell_hint}","command":"...","detached":false}}
- hotkey: {{"keys":"Ctrl+Shift+S","hold":false}}
- text: {{"text":"..."}}
- open_app: {{"target":"{app_hint}","args":""}}
- open_url: {{"url":"https://..."}}
- system: {{"command":"lock_screen|sleep_pc|show_desktop|screenshot|task_manager|close_active_app|switch_display|dnd_notifications|screen_bright_up|screen_bright_down"}}
- window: {{"command":"always_on_top|next_monitor|snap_left|snap_right|snap_center|maximize|minimize"}}
- media: {{"command":"play_pause|prev|next|stop|vol_up|vol_down|vol_mute"}}
- app_volume: {{"process":"{proc_hint}","mode":"mute|up|down|set","step":10,"value":50}}
- audio_device: {{"mode":"cycle|mic_mute"}}
- obs: {{"command":"toggle_record|toggle_stream|toggle_vcam|set_scene|toggle_mute|create_chapter|toggle_studio_mode|trigger_transition|screenshot","scene":"","input":"","chapter_name":""}}
- ai_prompt: {{"prompt":"...","input_mode":"selection|clipboard|screen_window|screen_full|static","output_mode":"replace_paste|clipboard|type|console"}}
- widget: {{"kind":"clock|calendar|weather|world_clock|stopwatch|countdown|now_playing|python_widget|page_indicator|cpu|ram|gpu|disk|battery|net_down|net_up|note|audio_meter", ...}}
"""
    raw = chat_completion(
        llm_cfg,
        [{"role": "system", "content": sys_msg}, {"role": "user", "content": description.strip()}],
        temperature=0.3,
        max_tokens=_effective_max_tokens(llm_cfg, floor=2560),
        timeout=90.0,
    )
    obj = _extract_json_block(raw)
    if not isinstance(obj, dict):
        raise ValueError("LLM did not return a slot JSON object")
    act = obj.get("action") or {"type": "none", "params": {}}
    st = obj.get("style") or {}
    slot = make_slot(
        str(act.get("type") or "none"),
        act.get("params") if isinstance(act.get("params"), dict) else {},
        title=str(st.get("title") or "")[:16],
        subtitle=str(st.get("subtitle") or "")[:16],
        icon=str(st.get("icon") or "none") if str(st.get("icon") or "none") in BUILTIN_ICONS else "none",
        bg=str(st.get("bg") or "#131926"),
        bg2=str(st.get("bg2") or "#0d111b"),
        accent=str(st.get("accent") or "#FF784F"),
        fg=str(st.get("fg") or "#FAF9F6"),
        border=bool(st.get("border", True)),
        toggle_enabled=bool(obj.get("toggle_enabled", False)),
    )
    slot["style"]["emoji"] = str(st.get("emoji") or "")[:4]
    return slot


def generate_profile_from_prompt(llm_cfg: dict[str, Any], description: str) -> dict[str, Any]:
    """Generate a full 18-slot AKP153 profile (15 main keys + 3 side widgets at slots 5, 11, 17)."""
    platform_name = "Windows" if IS_WINDOWS else ("macOS" if IS_MACOS else "Linux")
    shell_hint = "powershell" if IS_WINDOWS else ("zsh" if IS_MACOS else "bash")
    app_hint = "code.exe" if IS_WINDOWS else ("Visual Studio Code" if IS_MACOS else "code")
    match_hint = "blender.exe" if IS_WINDOWS else "blender"
    sys_msg = f"""You build complete 18-key macro deck profiles for Ajazz AKP153 (slots "0".."17", where "5","11","17" are the 3 right-hand side LCD info tiles).
Return ONLY valid JSON:
{{
  "name": "<Profile Name>",
  "app_match": "<optional {platform_name} process name like {match_hint} or empty>",
  "page_name": "<short page name>",
  "slots": {{
    "0": {{"action": {{"type": "...", "params": {{}}}}, "style": {{"title": "...", "subtitle": "", "icon": "...", "emoji": "", "bg": "#131926", "bg2": "#0d111b", "accent": "#FF784F"}}}},
    ...
  }}
}}
Use realistic {platform_name} hotkeys/actions for the requested app/workflow, concise <=9-char titles, harmonious dark backgrounds with vibrant Mercury palette accents (#FF784F, #FFE58F, #E5F5BC, #B8B8FF, #AFE4FF, #FFC9D8, #38bdf8, #22c55e), and useful live widgets in slots "5", "11", "17".
Action param keys: hotkey={{"keys":"Ctrl+Shift+P"}}, shell={{"shell":"{shell_hint}","command":"..."}}, open_app={{"target":"{app_hint}","args":""}}, open_url={{"url":"https://..."}}, media={{"command":"play_pause|prev|next|vol_up|vol_down|vol_mute"}}, system={{"command":"lock_screen|show_desktop|screenshot|task_manager"}}, window={{"command":"always_on_top|snap_left|snap_right|maximize"}}, widget={{"kind":"clock|calendar|cpu|ram|gpu|stopwatch|countdown|now_playing|audio_meter"}}.
Valid built-in icons: {BUILTIN_ICONS}.
Valid action types: {[a['id'] for a in ACTION_TYPES]}.
"""
    raw = chat_completion(
        llm_cfg,
        [{"role": "system", "content": sys_msg}, {"role": "user", "content": description.strip()}],
        temperature=0.35,
        max_tokens=_effective_max_tokens(llm_cfg, floor=8192),
        timeout=120.0,
    )
    obj = _extract_json_block(raw)
    if not isinstance(obj, dict) or not isinstance(obj.get("slots"), dict):
        raise ValueError("LLM did not return a valid profile JSON")

    built_slots: dict[str, Any] = {}
    for k_str, raw_slot in obj["slots"].items():
        try:
            k_int = int(k_str)
        except ValueError:
            continue
        if not (0 <= k_int < 18) or not isinstance(raw_slot, dict):
            continue
        act = raw_slot.get("action") or {"type": "none", "params": {}}
        st = raw_slot.get("style") or {}
        ic = str(st.get("icon") or "none")
        slot = make_slot(
            str(act.get("type") or "none"),
            act.get("params") if isinstance(act.get("params"), dict) else {},
            title=str(st.get("title") or "")[:14],
            subtitle=str(st.get("subtitle") or "")[:14],
            icon=ic if ic in BUILTIN_ICONS else "none",
            bg=str(st.get("bg") or "#131926"),
            bg2=str(st.get("bg2") or "#0d111b"),
            accent=str(st.get("accent") or "#FF784F"),
            fg=str(st.get("fg") or "#FAF9F6"),
            border=True,
        )
        slot["style"]["emoji"] = str(st.get("emoji") or "")[:4]
        built_slots[str(k_int)] = slot

    return {
        "id": new_id("prof"),
        "name": str(obj.get("name") or description[:24]).strip() or "AI Profile",
        "app_match": str(obj.get("app_match") or "").strip().lower(),
        "pages": [
            {
                "id": new_id("page"),
                "name": str(obj.get("page_name") or "Home")[:18],
                "slots": built_slots,
            }
        ],
    }


def auto_style_slots(
    llm_cfg: dict[str, Any],
    slots: dict[str, Any],
    palette_hint: str = "Mercury matte palette (cohesive dark backgrounds grouped by category with Tangerine, Butter, Pistachio, Periwinkle, Sky, Bubblegum accents)",
) -> dict[str, dict[str, Any]]:
    """Harmonize titles, icons/emojis, and colors across existing configured slots without changing actions."""
    summary = {}
    for k, v in slots.items():
        act = v.get("action") or {}
        st = v.get("style") or {}
        summary[k] = {
            "action_type": act.get("type", "none"),
            "params": act.get("params", {}),
            "current_title": st.get("title", ""),
            "current_subtitle": st.get("subtitle", ""),
            "has_custom_image": bool(st.get("image")),
        }

    if not summary:
        return {}

    sys_msg = f"""You are a visual designer for an Ajazz AKP153 6x3 LCD macro deck.
Harmonize the visual styling of the provided slots using: {palette_hint}.
Return ONLY a JSON object mapping slot key string -> style patch:
{{"0": {{"title": "...", "subtitle": "", "icon": "...", "emoji": "", "bg": "#...", "bg2": "#...", "accent": "#...", "fg": "#FAF9F6"}}, ...}}
Rules:
- Keep titles crisp (<=9 chars).
- Group related keys with matching accents and dark tinted backgrounds.
- Pick a matching icon from {BUILTIN_ICONS} OR a clean single emoji (if using icon, set emoji to "").
- Do NOT alter actions; only return style patches for the provided slot keys.
"""
    raw = chat_completion(
        llm_cfg,
        [{"role": "system", "content": sys_msg}, {"role": "user", "content": json.dumps(summary)}],
        temperature=0.35,
        max_tokens=_effective_max_tokens(llm_cfg, floor=4096),
        timeout=90.0,
    )
    patches = _extract_json_block(raw)
    if not isinstance(patches, dict):
        raise ValueError("LLM did not return style patches JSON")
    out: dict[str, dict[str, Any]] = {}
    for k, st in patches.items():
        if k in slots and isinstance(st, dict):
            ic = str(st.get("icon") or "none")
            out[k] = {
                "title": str(st.get("title") or slots[k].get("style", {}).get("title", ""))[:14],
                "subtitle": str(st.get("subtitle") or "")[:14],
                "icon": ic if ic in BUILTIN_ICONS else "none",
                "emoji": str(st.get("emoji") or "")[:4],
                "bg": str(st.get("bg") or "#131926"),
                "bg2": str(st.get("bg2") or "#0d111b"),
                "accent": str(st.get("accent") or "#FF784F"),
                "fg": str(st.get("fg") or "#FAF9F6"),
            }
    return out
