"""Starlette ASGI backend (REST API + real-time WebSocket) for AKP153 Studio."""

from __future__ import annotations

import asyncio
import hmac
import io
import json
import mimetypes
import re
import socket
import sys
import webbrowser
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import segno
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route, WebSocketRoute
from starlette.staticfiles import StaticFiles
from starlette.websockets import WebSocket, WebSocketDisconnect

from .audio_ctrl import list_audio_sessions, list_playback_devices
from .driver import KEY_COUNT
from . import automation, config_store, profile_package, support
from .engine import StaleSlotError, StudioEngine
from .llm_ctrl import (
    auto_style_slots,
    generate_profile_from_prompt,
    generate_python_code,
    generate_slot_from_prompt,
    generate_widget_from_prompt,
    test_llm_connection,
)
from .models import ACTION_TYPES, redact_config_secrets
from .obs_ctrl import get_obs_info
from .paths import get_bundle_dir, get_data_dir
from .plugins.updates import check_update
from .plugins.catalog import download_openaction_plugin, search_openaction_catalog
from .renderer import BUILTIN_ICONS
from .templates import PROFILE_TEMPLATES

# Windows file associations can label JS modules as text/plain. Browsers reject those.
for extension, media_type in ((".js", "text/javascript"), (".mjs", "text/javascript"), (".css", "text/css")):
    mimetypes.add_type(media_type, extension)

PROJECT_ROOT = get_bundle_dir()
STATIC_DIR = PROJECT_ROOT / "static"
DATA_DIR = get_data_dir()

engine = StudioEngine(DATA_DIR)
_STUDIO_URL: str = ""


def set_studio_url(url: str) -> None:
    """Register the active localhost Studio URL for the Open-in-Browser endpoint."""
    global _STUDIO_URL
    _STUDIO_URL = url


MAX_ICON_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_PACK_UPLOAD_BYTES = 50 * 1024 * 1024  # 50 MB
MAX_PLUGIN_UPLOAD_BYTES = 100 * 1024 * 1024  # 100 MB

# Companion routes allowed for authenticated non-localhost (LAN) clients.
# All admin, config mutation, LLM, upload, and script-editing routes are strictly localhost-only.
_LAN_COMPANION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("GET", re.compile(r"^/api/state$")),
    ("POST", re.compile(r"^/api/slots/\d+/trigger$")),
    ("POST", re.compile(r"^/api/profiles/[^/]+/activate$")),
    ("POST", re.compile(r"^/api/pages/\d+/activate$")),
    ("POST", re.compile(r"^/api/folder/enter/\d+$")),
    ("POST", re.compile(r"^/api/folder/exit$")),
    ("POST", re.compile(r"^/api/folder/depth/\d+$")),
    ("POST", re.compile(r"^/api/sleep$")),
    ("POST", re.compile(r"^/api/brightness$")),
)


def _is_localhost(host: str | None) -> bool:
    if not host:
        return True
    h = host.strip().lower()
    return h in {"127.0.0.1", "::1", "localhost", "testclient"}


def _valid_companion_token(provided: str | None) -> bool:
    expected = str(engine.config.get("companion_token") or "").strip()
    if not expected or not provided:
        return False
    return hmac.compare_digest(provided.strip(), expected)


class LanSecurityMiddleware(BaseHTTPMiddleware):
    """Enforce localhost-only admin access and pairing-token auth for LAN Companion clients."""

    async def dispatch(self, request: Request, call_next):
        client_host = request.client.host if request.client else None
        if _is_localhost(client_host):
            return await call_next(request)

        path = request.url.path
        method = request.method.upper()

        # Static shell & assets remain accessible so the companion SPA can load
        if method == "GET" and (
            path == "/"
            or path.startswith("/static/")
            or path.startswith("/icons/")
            or path.startswith("/icon-packs/")
        ):
            return await call_next(request)

        # Require pairing token for all LAN API requests
        token = request.headers.get("x-companion-token") or request.query_params.get("token")
        if not _valid_companion_token(token):
            return JSONResponse(
                {"error": "LAN Companion pairing token required (scan the QR code in Studio Settings)"},
                status_code=403,
            )

        # Only allow safe Companion Touch Deck routes over LAN (blocks RCE / config edits / exports)
        if any(m == method and pat.match(path) for m, pat in _LAN_COMPANION_PATTERNS):
            return await call_next(request)

        return JSONResponse(
            {"error": "This action is restricted to localhost for security"},
            status_code=403,
        )


def _meta_payload() -> dict:
    return {
        "local_admin": True,
        "native_shortcuts": sys.platform == "win32",
        "action_types": ACTION_TYPES,
        "builtin_icons": BUILTIN_ICONS,
        "profile_templates": PROFILE_TEMPLATES,
    }


@asynccontextmanager
async def lifespan(_app: Starlette):
    engine.attach_loop(asyncio.get_running_loop())
    await engine.plugins.start_async()
    engine.start()
    yield
    await engine.plugins.stop_async()
    engine.stop()


async def index_page(_request: Request) -> Response:
    return FileResponse(
        STATIC_DIR / "index.html",
        headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
    )


def _redact_state_for_lan(state: dict) -> None:
    state.pop("variables", None)
    if "meta" in state:
        state["meta"]["local_admin"] = False
    if isinstance(state.get("config"), dict):
        state["config"] = redact_config_secrets(state["config"])
    if isinstance(state.get("plugins_state"), dict):
        rt = state["plugins_state"].get("runtime")
        if isinstance(rt, dict):
            rt["ws_port"] = 0


async def api_support(request: Request) -> JSONResponse:
    if request.method == "GET":
        return JSONResponse(engine.support.status())
    try:
        return JSONResponse(engine.support.configure(await request.json()))
    except ValueError:
        return JSONResponse({"error": "Invalid setup preferences."}, status_code=400)
    except OSError:
        return JSONResponse({"error": "Could not save preferences. Check data folder permissions."}, status_code=500)


async def api_updates(request: Request) -> JSONResponse:
    try:
        result = await asyncio.to_thread(engine.support.check, manual=request.query_params.get("manual") == "1")
        return JSONResponse(result)
    except OSError:
        return JSONResponse({"error": "Could not save update information."}, status_code=500)
    except (httpx.HTTPError, ValueError):
        return JSONResponse({"error": "Cannot check GitHub releases. Check your connection or try later."},
                            status_code=502)


async def api_diagnostics(request: Request) -> JSONResponse:
    export = request.query_params.get("download") == "1"
    report = await asyncio.to_thread(support.diagnostics, engine, refresh=request.query_params.get("rescan") == "1")
    headers = {"Cache-Control": "no-store"}
    if export:
        headers["Content-Disposition"] = 'attachment; filename="akp153-diagnostics.json"'
    return JSONResponse(report, headers=headers)


async def api_state(request: Request) -> JSONResponse:
    state = engine.get_full_state()
    state["meta"] = _meta_payload()
    client_host = request.client.host if request.client else None
    if not _is_localhost(client_host):
        _redact_state_for_lan(state)
    return JSONResponse(state)


async def api_put_slot(request: Request) -> JSONResponse:
    key = int(request.path_params["key"])
    if not (0 <= key < KEY_COUNT):
        return JSONResponse({"error": "Invalid slot key"}, status_code=400)
    data = await request.json()
    target = None
    if isinstance(data, dict) and "target" in data:
        target = data["target"]
        data = data.get("slot")
        if not isinstance(target, dict) or not isinstance(data, dict):
            return JSONResponse({"error": "Invalid slot edit"}, status_code=400)
    try:
        config_store.check_slots({str(key): data})
        engine.update_slot(key, data, target=target)
    except StaleSlotError as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    except (ValueError, RecursionError) as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    except OSError:
        return JSONResponse({"error": "Cannot save the key. Check disk space and permissions."}, status_code=500)
    return JSONResponse({"ok": True})


async def api_delete_slot(request: Request) -> JSONResponse:
    key = int(request.path_params["key"])
    if not (0 <= key < KEY_COUNT):
        return JSONResponse({"error": "Invalid slot key"}, status_code=400)
    engine.update_slot(key, None)
    return JSONResponse({"ok": True})


async def api_creator(request: Request) -> JSONResponse:
    try:
        if "pid" in request.path_params:
            return JSONResponse(engine.duplicate_profile(request.path_params["pid"]))
        body = await request.json()
        if request.url.path == "/api/workflows/preview":
            if not isinstance(body, dict) or not isinstance(body.get("params"), dict):
                raise ValueError("Invalid workflow.")
            config_store.check_slots({"0": {"action": {"type": "multi", "params": body["params"]}}})
            return JSONResponse(automation.preview_steps(body["params"], engine, body.get("selected", 0)))
        engine.bulk_edit(body)
        return JSONResponse({"ok": True})
    except StaleSlotError as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    except (ValueError, RecursionError) as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    except OSError:
        return JSONResponse({"error": "Could not save changes. Check disk space and permissions."}, status_code=500)


async def api_locate_slot(request: Request) -> JSONResponse:
    try:
        body = await request.json()
        if not isinstance(body, dict):
            raise ValueError
        profile, page = body.get("profile"), body.get("page")
        folders, key = body.get("folders"), body.get("key")
        if not isinstance(profile, str) or not isinstance(page, str) or not isinstance(folders, list):
            raise ValueError
        if any(type(k) is not int or not 0 <= k < KEY_COUNT for k in [*folders, key]):
            raise ValueError
        engine.locate_slot(profile, page, folders, key)
    except StaleSlotError as exc:
        return JSONResponse({"error": str(exc)}, status_code=409)
    except (ValueError, RecursionError):
        return JSONResponse({"error": "Invalid key address."}, status_code=400)
    except OSError:
        return JSONResponse({"error": "Cannot save the active profile. Check disk space and permissions."}, status_code=500)
    return await api_state(request)


async def api_swap_slots(request: Request) -> JSONResponse:
    body = await request.json()
    src = int(body["src"])
    dst = int(body["dst"])
    copy_mode = bool(body.get("copy", False))
    if not (0 <= src < KEY_COUNT and 0 <= dst < KEY_COUNT):
        return JSONResponse({"error": "Invalid slot indices"}, status_code=400)
    engine.swap_slots(src, dst, copy_mode=copy_mode)
    return JSONResponse({"ok": True})


async def api_trigger_slot(request: Request) -> JSONResponse:
    key = int(request.path_params["key"])
    if not (0 <= key < KEY_COUNT):
        return JSONResponse({"error": "Invalid slot key"}, status_code=400)
    body = await request.json() if await request.body() else {}
    is_long = bool(body.get("long", False)) if isinstance(body, dict) else False
    engine.trigger_slot(key, source="web", is_long=is_long)
    return JSONResponse({"ok": True})


async def api_select_device(request: Request) -> JSONResponse:
    body = await request.json()
    engine.select_device(str(body.get("serial") or ""))
    return JSONResponse({"ok": True})


async def api_brightness(request: Request) -> JSONResponse:
    body = await request.json()
    val = engine.set_brightness(int(body.get("value", 80)))
    return JSONResponse({"ok": True, "brightness": val})


async def api_sleep(request: Request) -> JSONResponse:
    body = await request.json() if await request.body() else {}
    target = body.get("sleep") if isinstance(body, dict) else None
    asleep = engine.toggle_sleep(target)
    return JSONResponse({"ok": True, "asleep": asleep})


async def api_enter_folder(request: Request) -> JSONResponse:
    key = int(request.path_params["key"])
    engine.enter_folder(key)
    return JSONResponse({"ok": True})


async def api_exit_folder(_request: Request) -> JSONResponse:
    engine.exit_folder()
    return JSONResponse({"ok": True})


async def api_folder_depth(request: Request) -> JSONResponse:
    depth = int(request.path_params["depth"])
    engine.exit_to_depth(depth)
    return JSONResponse({"ok": True})


async def api_profile_package(request: Request) -> Response:
    try:
        if request.method == "GET":
            payload = await asyncio.to_thread(profile_package.export_profile, engine, request.path_params["pid"])
            return Response(payload, media_type="application/json", headers={
                "Content-Disposition": 'attachment; filename="Studio.akp153profile"',
                "Cache-Control": "no-store",
            })
        data = bytearray()
        async for part in request.stream():
            if len(data) + len(part) > profile_package.LIMIT:
                return JSONResponse({"error": "Profile exceeds 32 MiB."}, status_code=413)
            data.extend(part)
        name = await asyncio.to_thread(profile_package.import_profile, engine, data)
        return JSONResponse({"name": name})
    except (ValueError, RecursionError) as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    except OSError:
        return JSONResponse({"error": "Could not read or write profile files."}, status_code=500)


async def api_create_profile(request: Request) -> JSONResponse:
    body = await request.json()
    prof = engine.create_profile(body.get("name", "New Profile"), body.get("app_match", ""))
    return JSONResponse({"ok": True, "profile": prof})


async def api_create_profile_template(request: Request) -> JSONResponse:
    body = await request.json()
    prof = engine.create_profile_from_template(str(body.get("template_id") or "windows_control"))
    return JSONResponse({"ok": True, "profile": prof})


async def api_automation(request: Request) -> JSONResponse:
    try:
        body = await request.json()
        if not isinstance(body, dict):
            raise ValueError("Expected an object.")
        if "pid" in request.path_params:
            engine.set_schedules(request.path_params["pid"], body.get("schedules"), body.get("previous", []))
        else:
            engine.change_variable(body)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    except OSError:
        return JSONResponse({"error": "Save failed. Check disk space and permissions."}, status_code=500)
    return JSONResponse({"ok": True})


async def api_update_profile(request: Request) -> JSONResponse:
    pid = request.path_params["pid"]
    body = await request.json()
    engine.update_profile(pid, name=body.get("name"), app_match=body.get("app_match"))
    return JSONResponse({"ok": True})


async def api_delete_profile(request: Request) -> JSONResponse:
    pid = request.path_params["pid"]
    engine.delete_profile(pid)
    return JSONResponse({"ok": True})


async def api_activate_profile(request: Request) -> JSONResponse:
    pid = request.path_params["pid"]
    engine.switch_profile(pid, manual=True)
    return JSONResponse({"ok": True})


async def api_add_page(request: Request) -> JSONResponse:
    body = await request.json() if await request.body() else {}
    pg = engine.add_page(body.get("name", "") if isinstance(body, dict) else "")
    return JSONResponse({"ok": True, "page": pg})


async def api_rename_page(request: Request) -> JSONResponse:
    idx = int(request.path_params["idx"])
    body = await request.json()
    engine.rename_page(idx, body.get("name", ""))
    return JSONResponse({"ok": True})


async def api_delete_page(request: Request) -> JSONResponse:
    idx = int(request.path_params["idx"])
    engine.delete_page(idx)
    return JSONResponse({"ok": True})


async def api_activate_page(request: Request) -> JSONResponse:
    idx = int(request.path_params["idx"])
    engine.set_page(idx)
    return JSONResponse({"ok": True})


async def api_settings(request: Request) -> JSONResponse:
    body = await request.json()
    engine.update_settings(
        auto_switch=body.get("auto_switch"),
        sleep_timeout_min=body.get("sleep_timeout_min"),
        obs=body.get("obs"),
        llm=body.get("llm"),
        wallpaper=body.get("wallpaper"),
        screensaver=body.get("screensaver"),
        start_with_windows=body.get("start_with_windows"),
        lan_access=body.get("lan_access"),
        open_in_browser=body.get("open_in_browser"),
    )
    return JSONResponse({"ok": True})


async def api_open_browser(request: Request) -> JSONResponse:
    url = _STUDIO_URL
    if not url:
        host = request.headers.get("host") or "127.0.0.1:8765"
        scheme = request.url.scheme or "http"
        url = f"{scheme}://{host}"
    webbrowser.open(url)
    return JSONResponse({"ok": True, "url": url})


async def api_upload_icon(request: Request) -> JSONResponse:
    form = await request.form()
    upload = form.get("file")
    if upload is None or not hasattr(upload, "filename"):
        return JSONResponse({"error": "No file uploaded"}, status_code=400)
    orig = Path(upload.filename or "icon.png")
    ext = orig.suffix.lower()
    if ext not in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}:
        return JSONResponse({"error": "Unsupported image format"}, status_code=400)
    safe_stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", orig.stem).strip("_") or "icon"
    filename = f"{safe_stem}{ext}"
    dest = engine.icons_dir / filename
    counter = 1
    while dest.exists():
        filename = f"{safe_stem}_{counter}{ext}"
        dest = engine.icons_dir / filename
        counter += 1
    content = await upload.read()
    if len(content) > MAX_ICON_UPLOAD_BYTES:
        return JSONResponse({"error": "Icon exceeds 10 MB size limit"}, status_code=413)
    dest.write_bytes(content)
    engine._broadcast("state", engine.get_full_state())
    return JSONResponse({"ok": True, "filename": filename, "url": f"/icons/{filename}"})


async def api_list_audio_devices(_request: Request) -> JSONResponse:
    devices = await asyncio.to_thread(list_playback_devices)
    return JSONResponse({"devices": devices})


async def api_list_audio_sessions(_request: Request) -> JSONResponse:
    sessions = await asyncio.to_thread(list_audio_sessions)
    return JSONResponse({"sessions": sessions})


def _detect_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return str(s.getsockname()[0])
    except Exception:
        return "127.0.0.1"


async def api_network_companion(request: Request) -> JSONResponse:
    lan_ip = _detect_lan_ip()
    port = request.url.port or 8765
    token = str(engine.config.get("companion_token") or "").strip()
    companion_url = f"http://{lan_ip}:{port}/?companion=1&token={token}" if token else f"http://{lan_ip}:{port}/?companion=1"
    buf = io.BytesIO()
    qr = segno.make(companion_url, error="m")
    qr.save(buf, kind="svg", xmldecl=False, omitsize=True, border=3, dark="#171717", light="#FAF9F6")
    return JSONResponse({
        "lan_ip": lan_ip,
        "port": port,
        "lan_enabled": bool(engine.config.get("lan_access")),
        "companion_url": companion_url,
        "qr_svg": buf.getvalue().decode("utf-8"),
    })


async def api_obs_info(request: Request) -> JSONResponse:
    body = await request.json() if await request.body() else {}
    obs_cfg = body if isinstance(body, dict) and body.get("host") else (engine.config.get("obs") or {})
    try:
        info = await asyncio.to_thread(get_obs_info, obs_cfg)
        return JSONResponse(info)
    except Exception as exc:
        return JSONResponse({"connected": False, "error": str(exc)}, status_code=200)


async def api_llm_test(request: Request) -> JSONResponse:
    body = await request.json() if await request.body() else {}
    llm_cfg = {**(engine.config.get("llm") or {}), **(body if isinstance(body, dict) else {})}
    res = await asyncio.to_thread(test_llm_connection, llm_cfg)
    return JSONResponse(res)


async def api_llm_generate_code(request: Request) -> JSONResponse:
    body = await request.json()
    instruction = str(body.get("instruction") or "").strip()
    if not instruction:
        return JSONResponse({"error": "Describe what the script should do"}, status_code=400)
    llm_cfg = engine.config.get("llm") or {}
    try:
        code = await asyncio.to_thread(
            generate_python_code,
            llm_cfg,
            instruction,
            existing_code=str(body.get("existing_code") or ""),
            mode=str(body.get("mode") or "action"),
            last_error=str(body.get("last_error") or ""),
        )
        return JSONResponse({"ok": True, "code": code})
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)


async def api_llm_generate_widget(request: Request) -> JSONResponse:
    body = await request.json()
    description = body.get("description") if isinstance(body, dict) else None
    if not isinstance(description, str) or not description.strip():
        return JSONResponse({"error": "Describe what the widget should display"}, status_code=400)
    try:
        widget = await asyncio.to_thread(generate_widget_from_prompt, engine.config.get("llm") or {},
                                         description, empty=body.get("empty") is True)
        return JSONResponse({"ok": True, "widget": widget})
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)


async def api_llm_generate_slot(request: Request) -> JSONResponse:
    body = await request.json()
    description = str(body.get("description") or "").strip()
    if not description:
        return JSONResponse({"error": "Describe the key you want to build"}, status_code=400)
    key = body.get("key")
    llm_cfg = engine.config.get("llm") or {}
    try:
        slot = await asyncio.to_thread(generate_slot_from_prompt, llm_cfg, description)
        if key is not None and 0 <= int(key) < KEY_COUNT:
            engine.update_slot(int(key), slot)
        return JSONResponse({"ok": True, "slot": slot})
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)


async def api_llm_generate_profile(request: Request) -> JSONResponse:
    body = await request.json()
    description = str(body.get("description") or "").strip()
    if not description:
        return JSONResponse({"error": "Describe the app or workflow for the profile"}, status_code=400)
    llm_cfg = engine.config.get("llm") or {}
    try:
        prof = await asyncio.to_thread(generate_profile_from_prompt, llm_cfg, description)
        engine.add_generated_profile(prof)
        return JSONResponse({"ok": True, "profile": prof})
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)


async def api_llm_auto_style(request: Request) -> JSONResponse:
    body = await request.json() if await request.body() else {}
    palette = str(body.get("palette") or "") if isinstance(body, dict) else ""
    llm_cfg = engine.config.get("llm") or {}
    slots = engine.get_active_slots_dict()
    if not slots:
        return JSONResponse({"error": "No configured slots on the active page"}, status_code=400)
    try:
        patches = await asyncio.to_thread(
            auto_style_slots,
            llm_cfg,
            slots,
            palette or "Mercury matte palette (dark backgrounds grouped by category with vibrant Tangerine, Butter, Pistachio, Periwinkle, Sky, Bubblegum accents)",
        )
        count = engine.apply_style_patches(patches)
        return JSONResponse({"ok": True, "updated": count})
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)


async def api_import_icon_pack(request: Request) -> JSONResponse:
    form = await request.form()
    upload = form.get("file")
    if upload is None or not hasattr(upload, "filename"):
        return JSONResponse({"error": "No .sdIconPack / .zip file uploaded"}, status_code=400)
    raw = await upload.read()
    if len(raw) > MAX_PACK_UPLOAD_BYTES:
        return JSONResponse({"error": "Icon pack exceeds 50 MB size limit"}, status_code=413)
    try:
        pack = await asyncio.to_thread(engine.icon_packs.import_zip, upload.filename or "pack.sdIconPack", raw)
    except Exception as exc:
        return JSONResponse({"error": f"Invalid icon pack archive: {exc}"}, status_code=400)
    engine._broadcast("state", engine.get_full_state())
    return JSONResponse({"ok": True, "pack": pack})


async def serve_pack_icon(request: Request) -> Response:
    pack_id = request.path_params["pack_id"]
    rel_path = request.path_params["rel_path"]
    fp = engine.icon_packs.resolve_pack_file(pack_id, rel_path)
    if fp is None:
        return Response(status_code=404)
    return FileResponse(fp)


# --- Elgato Stream Deck Plugin Endpoints (strictly localhost-only via LanSecurityMiddleware) ---
async def api_list_plugins(_request: Request) -> JSONResponse:
    return JSONResponse(engine.plugins.list_plugins_state())


async def api_import_plugin(request: Request) -> JSONResponse:
    form = await request.form()
    upload = form.get("file")
    if upload is None or not hasattr(upload, "filename"):
        return JSONResponse({"error": "No .streamDeckPlugin / .zip file uploaded"}, status_code=400)
    raw = await upload.read()
    if len(raw) > MAX_PLUGIN_UPLOAD_BYTES:
        return JSONResponse({"error": "Plugin archive exceeds 100 MB size limit"}, status_code=413)
    try:
        plugin = await asyncio.to_thread(
            engine.plugins.import_archive,
            upload.filename or "plugin.streamDeckPlugin",
            raw,
        )
    except Exception as exc:
        return JSONResponse({"error": f"Invalid plugin archive: {exc}"}, status_code=400)
    engine._broadcast("state", engine.get_full_state())
    return JSONResponse({"ok": True, "plugin": plugin})


async def api_scan_external_plugins(_request: Request) -> JSONResponse:
    items = await asyncio.to_thread(engine.plugins.installer.scan_external_plugins)
    return JSONResponse({"plugins": items})


async def api_import_local_plugin(request: Request) -> JSONResponse:
    body = await request.json()
    target_path = str(body.get("path") or "").strip()
    if not target_path:
        return JSONResponse({"error": "Plugin path is required"}, status_code=400)
    # Only permit importing paths actually discovered in known external plugin directories
    discovered = await asyncio.to_thread(engine.plugins.installer.scan_external_plugins)
    allowed = {str(Path(item["path"]).resolve()) for item in discovered}
    try:
        resolved = str(Path(target_path).resolve())
    except Exception:
        return JSONResponse({"error": "Invalid plugin path"}, status_code=400)
    if resolved not in allowed:
        return JSONResponse({"error": "Plugin directory not found in scanned plugin folders"}, status_code=403)
    try:
        plugin = await asyncio.to_thread(engine.plugins.import_local_directory, resolved)
    except Exception as exc:
        return JSONResponse({"error": f"Failed to import plugin: {exc}"}, status_code=400)
    engine._broadcast("state", engine.get_full_state())
    return JSONResponse({"ok": True, "plugin": plugin})


async def api_toggle_plugin(request: Request) -> JSONResponse:
    plugin_id = request.path_params["plugin_id"]
    body = await request.json() if await request.body() else {}
    enabled = bool(body.get("enabled", True)) if isinstance(body, dict) else True
    plugin = await asyncio.to_thread(engine.plugins.enable_plugin, plugin_id, enabled)
    if not plugin:
        return JSONResponse({"error": "Plugin not found"}, status_code=404)
    return JSONResponse({"ok": True, "plugin": plugin})


async def api_plugin_auto_start(request: Request) -> JSONResponse:
    plugin_id = request.path_params["plugin_id"]
    body = await request.json() if await request.body() else {}
    auto_start = bool(body.get("auto_start", False)) if isinstance(body, dict) else False
    plugin = await asyncio.to_thread(engine.plugins.set_auto_start, plugin_id, auto_start)
    if not plugin:
        return JSONResponse({"error": "Plugin not found"}, status_code=404)
    return JSONResponse({"ok": True, "plugin": plugin})


async def api_restart_plugin(request: Request) -> JSONResponse:
    plugin_id = request.path_params["plugin_id"]
    plugin = await asyncio.to_thread(engine.plugins.restart_plugin, plugin_id)
    if not plugin:
        return JSONResponse({"error": "Plugin not found"}, status_code=404)
    return JSONResponse({"ok": True, "plugin": plugin})


async def api_delete_plugin(request: Request) -> JSONResponse:
    plugin_id = request.path_params["plugin_id"]
    removed = await asyncio.to_thread(engine.plugins.uninstall_plugin, plugin_id)
    if not removed:
        return JSONResponse({"error": "Plugin not found"}, status_code=404)
    engine._broadcast("state", engine.get_full_state())
    return JSONResponse({"ok": True})


async def api_plugin_logs(request: Request) -> JSONResponse:
    plugin_id = request.path_params["plugin_id"]
    return JSONResponse({"logs": engine.plugins.get_plugin_logs(plugin_id)})


async def api_refresh_plugin_runtime(_request: Request) -> JSONResponse:
    node_info = await asyncio.to_thread(engine.plugins.refresh_node_runtime)
    engine.plugins._broadcast_plugins()
    return JSONResponse({"ok": True, "node": node_info})


async def api_openaction_catalog(request: Request) -> JSONResponse:
    q = str(request.query_params.get("q") or "")
    refresh = request.query_params.get("refresh") == "1"
    installed = {m.uuid for m in engine.plugins.manifests.values()} | set(engine.plugins.manifests.keys())
    try:
        items = await asyncio.to_thread(
            search_openaction_catalog,
            q,
            installed_uuids=installed,
            force_refresh=refresh,
        )
        return JSONResponse({"ok": True, "plugins": items, "count": len(items)})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": f"Failed to load OpenAction catalog: {exc}", "plugins": []}, status_code=502)


async def api_openaction_install(request: Request) -> JSONResponse:
    body = await request.json()
    plugin_id = str(body.get("id") or "").strip()
    if not plugin_id:
        return JSONResponse({"error": "Catalog plugin id is required"}, status_code=400)
    try:
        filename, raw = await asyncio.to_thread(
            download_openaction_plugin,
            plugin_id,
            max_bytes=MAX_PLUGIN_UPLOAD_BYTES,
        )
        plugin = await asyncio.to_thread(engine.plugins.import_archive, filename, raw, catalog_id=plugin_id)
    except Exception as exc:
        return JSONResponse({"error": f"Install failed: {exc}"}, status_code=400)
    engine._broadcast("state", engine.get_full_state())
    return JSONResponse({"ok": True, "plugin": plugin})


async def api_plugin_update(request: Request) -> JSONResponse:
    try:
        body = await request.json()
        digest = body.get("digest") if isinstance(body, dict) else None
        if not isinstance(body, dict) or not isinstance(body.get("id"), str):
            raise ValueError("Select an installed plugin.")
        if request.url.path.endswith("/apply"):
            if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
                raise ValueError("Check for updates first.")
        else:
            digest = None
        result = await asyncio.to_thread(check_update, engine.plugins, body["id"], digest=digest)
        return JSONResponse(result)
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)


async def api_plugin_deep_link(request: Request) -> JSONResponse:
    plugin_id = request.path_params["plugin_id"]
    body = await request.json() if await request.body() else {}
    url = str(body.get("url") or "").strip() if isinstance(body, dict) else ""
    if not url:
        return JSONResponse({"error": "Deep link url is required"}, status_code=400)
    ok = await asyncio.to_thread(engine.plugins.send_deep_link, plugin_id, url)
    if not ok:
        return JSONResponse({"error": "Plugin not found or not connected"}, status_code=404)
    return JSONResponse({"ok": True})


async def api_plugin_pi_bootstrap(request: Request) -> JSONResponse:
    plugin_id = request.path_params["plugin_id"]
    body = await request.json() if await request.body() else {}
    action_uuid = str(body.get("action_uuid") or "").strip()
    context_id = str(body.get("context_id") or "").strip()
    slot_key = int(body.get("slot_key") or 0)
    settings = body.get("settings") if isinstance(body.get("settings"), dict) else {}

    manifest = engine.plugins.manifests.get(plugin_id)
    if manifest is None:
        return JSONResponse({"error": "Plugin not found"}, status_code=404)
    engine.plugins.ensure_plugin_running(plugin_id)
    info = engine.plugins.build_info_payload(manifest)
    action_info = {
        "action": action_uuid,
        "context": context_id,
        "device": engine.plugins._device_id(),
        "payload": {
            "controller": "Keypad",
            "settings": settings,
            "coordinates": engine.plugins._coords(slot_key),
            "isInMultiAction": False,
        },
    }
    return JSONResponse({
        "ok": True,
        "port": engine.plugins.ws_host.port,
        "uuid": context_id,
        "register_event": "registerPropertyInspector",
        "info": info,
        "action_info": action_info,
    })


async def serve_plugin_asset(request: Request) -> Response:
    plugin_id = request.path_params["plugin_id"]
    rel_path = request.path_params["rel_path"]
    fp = engine.plugins.installer.resolve_plugin_file(plugin_id, rel_path)
    if fp is None:
        return Response(status_code=404)
    return FileResponse(fp, headers={"Cache-Control": "no-cache"})


async def api_export_config(request: Request) -> Response:
    include_secrets = request.query_params.get("include_secrets") == "1"
    cfg = engine.config if include_secrets else redact_config_secrets(engine.config)
    payload = json.dumps(cfg, indent=2)
    return Response(
        payload,
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="akp153-studio-config.json"'},
    )


async def api_backups(request: Request) -> JSONResponse:
    return JSONResponse({"backups": [p.name for p in config_store.backups(engine.config_path)]})


async def api_import_config(request: Request) -> JSONResponse:
    try:
        if "backup" in request.path_params:
            engine.restore_backup(request.path_params["backup"])
        else:
            engine.import_config(await request.json())
    except (ValueError, RecursionError) as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    except OSError:
        return JSONResponse({"error": "Cannot read or save configuration. Check disk space and permissions."}, status_code=500)
    return JSONResponse({"ok": True})


async def api_clear_logs(_request: Request) -> JSONResponse:
    engine.logs.clear()
    engine._broadcast("state", engine.get_full_state())
    return JSONResponse({"ok": True})


async def ws_endpoint(ws: WebSocket) -> None:
    client_host = ws.client.host if ws.client else None
    is_local = _is_localhost(client_host)
    if not is_local:
        token = ws.query_params.get("token") or ws.headers.get("x-companion-token")
        if not _valid_companion_token(token):
            await ws.close(code=4403)
            return
    await ws.accept()
    engine.register_ws(ws, is_local=is_local)
    try:
        state = engine.get_full_state()
        state["meta"] = _meta_payload()
        if not is_local:
            _redact_state_for_lan(state)
        await ws.send_text(json.dumps({"type": "init", "payload": state}))
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        engine.unregister_ws(ws)


routes = [
    Route("/", index_page),
    Route("/api/support", api_support, methods=["GET", "PATCH"]),
    Route("/api/support/updates", api_updates, methods=["POST"]),
    Route("/api/diagnostics", api_diagnostics, methods=["GET"]),
    Route("/api/state", api_state, methods=["GET"]),
    Route("/api/profiles/{pid}/duplicate", api_creator, methods=["POST"]),
    Route("/api/slots/bulk", api_creator, methods=["POST"]),
    Route("/api/workflows/preview", api_creator, methods=["POST"]),
    Route("/api/slots/locate", api_locate_slot, methods=["POST"]),
    Route("/api/slots/swap", api_swap_slots, methods=["POST"]),
    Route("/api/slots/{key:int}", api_put_slot, methods=["PUT"]),
    Route("/api/slots/{key:int}", api_delete_slot, methods=["DELETE"]),
    Route("/api/slots/{key:int}/trigger", api_trigger_slot, methods=["POST"]),
    Route("/api/device/select", api_select_device, methods=["POST"]),
    Route("/api/brightness", api_brightness, methods=["POST"]),
    Route("/api/sleep", api_sleep, methods=["POST"]),
    Route("/api/folder/enter/{key:int}", api_enter_folder, methods=["POST"]),
    Route("/api/folder/exit", api_exit_folder, methods=["POST"]),
    Route("/api/folder/depth/{depth:int}", api_folder_depth, methods=["POST"]),
    Route("/api/profiles/import", api_profile_package, methods=["POST"]),
    Route("/api/profiles/{pid}/export", api_profile_package, methods=["GET"]),
    Route("/api/profiles", api_create_profile, methods=["POST"]),
    Route("/api/profiles/template", api_create_profile_template, methods=["POST"]),
    Route("/api/variables", api_automation, methods=["POST"]),
    Route("/api/profiles/{pid}/schedules", api_automation, methods=["POST"]),
    Route("/api/profiles/{pid}", api_update_profile, methods=["PATCH"]),
    Route("/api/profiles/{pid}", api_delete_profile, methods=["DELETE"]),
    Route("/api/profiles/{pid}/activate", api_activate_profile, methods=["POST"]),
    Route("/api/pages", api_add_page, methods=["POST"]),
    Route("/api/pages/{idx:int}", api_rename_page, methods=["PATCH"]),
    Route("/api/pages/{idx:int}", api_delete_page, methods=["DELETE"]),
    Route("/api/pages/{idx:int}/activate", api_activate_page, methods=["POST"]),
    Route("/api/settings", api_settings, methods=["PATCH"]),
    Route("/api/open-browser", api_open_browser, methods=["POST"]),
    Route("/api/icons/upload", api_upload_icon, methods=["POST"]),
    Route("/api/icon-packs/import", api_import_icon_pack, methods=["POST"]),
    Route("/api/audio/devices", api_list_audio_devices, methods=["GET"]),
    Route("/api/audio/sessions", api_list_audio_sessions, methods=["GET"]),
    Route("/api/network/companion", api_network_companion, methods=["GET"]),
    Route("/api/obs/info", api_obs_info, methods=["POST"]),
    Route("/api/llm/test", api_llm_test, methods=["POST"]),
    Route("/api/llm/generate-code", api_llm_generate_code, methods=["POST"]),
    Route("/api/llm/generate-widget", api_llm_generate_widget, methods=["POST"]),
    Route("/api/llm/generate-slot", api_llm_generate_slot, methods=["POST"]),
    Route("/api/llm/generate-profile", api_llm_generate_profile, methods=["POST"]),
    Route("/api/llm/auto-style-page", api_llm_auto_style, methods=["POST"]),
    Route("/api/config/export", api_export_config, methods=["GET"]),
    Route("/api/config/backups", api_backups, methods=["GET"]),
    Route("/api/config/backups/{backup}", api_import_config, methods=["POST"]),
    Route("/api/config/import", api_import_config, methods=["POST"]),
    Route("/api/logs/clear", api_clear_logs, methods=["POST"]),
    Route("/api/plugins", api_list_plugins, methods=["GET"]),
    Route("/api/plugins/import", api_import_plugin, methods=["POST"]),
    Route("/api/plugins/scan-external", api_scan_external_plugins, methods=["GET"]),
    Route("/api/plugins/import-local", api_import_local_plugin, methods=["POST"]),
    Route("/api/plugins/updates/check", api_plugin_update, methods=["POST"]),
    Route("/api/plugins/updates/apply", api_plugin_update, methods=["POST"]),
    Route("/api/plugins/catalog", api_openaction_catalog, methods=["GET"]),
    Route("/api/plugins/catalog/install", api_openaction_install, methods=["POST"]),
    Route("/api/plugins/runtime/refresh", api_refresh_plugin_runtime, methods=["POST"]),
    Route("/api/plugins/{plugin_id}/enable", api_toggle_plugin, methods=["POST"]),
    Route("/api/plugins/{plugin_id}/auto-start", api_plugin_auto_start, methods=["POST"]),
    Route("/api/plugins/{plugin_id}/restart", api_restart_plugin, methods=["POST"]),
    Route("/api/plugins/{plugin_id}/logs", api_plugin_logs, methods=["GET"]),
    Route("/api/plugins/{plugin_id}/deep-link", api_plugin_deep_link, methods=["POST"]),
    Route("/api/plugins/{plugin_id}/pi-bootstrap", api_plugin_pi_bootstrap, methods=["POST"]),
    Route("/api/plugins/{plugin_id}", api_delete_plugin, methods=["DELETE"]),
    Route("/plugins/{plugin_id}/{rel_path:path}", serve_plugin_asset, methods=["GET"]),
    Route("/icon-packs/{pack_id}/{rel_path:path}", serve_pack_icon, methods=["GET"]),
    WebSocketRoute("/ws", ws_endpoint),
    Mount("/icons", app=StaticFiles(directory=str(DATA_DIR / "icons")), name="icons"),
    Mount("/static", app=StaticFiles(directory=str(STATIC_DIR)), name="static"),
]

app = Starlette(
    routes=routes,
    lifespan=lifespan,
    middleware=[Middleware(LanSecurityMiddleware)],
)
