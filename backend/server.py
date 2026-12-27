"""Starlette ASGI backend (REST API + real-time WebSocket) for AKP153 Studio."""

from __future__ import annotations

import asyncio
import hmac
import io
import json
import re
import socket
import webbrowser
from contextlib import asynccontextmanager
from pathlib import Path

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
from .engine import StudioEngine
from .llm_ctrl import (
    auto_style_slots,
    generate_profile_from_prompt,
    generate_python_code,
    generate_slot_from_prompt,
    test_llm_connection,
)
from .models import ACTION_TYPES, redact_config_secrets
from .obs_ctrl import get_obs_info
from .paths import get_bundle_dir, get_data_dir
from .renderer import BUILTIN_ICONS
from .templates import PROFILE_TEMPLATES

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
        "action_types": ACTION_TYPES,
        "builtin_icons": BUILTIN_ICONS,
        "profile_templates": PROFILE_TEMPLATES,
    }


@asynccontextmanager
async def lifespan(_app: Starlette):
    engine.attach_loop(asyncio.get_running_loop())
    engine.start()
    yield
    engine.stop()


async def index_page(_request: Request) -> Response:
    return FileResponse(
        STATIC_DIR / "index.html",
        headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
    )


async def api_state(request: Request) -> JSONResponse:
    state = engine.get_full_state()
    state["meta"] = _meta_payload()
    client_host = request.client.host if request.client else None
    if not _is_localhost(client_host) and isinstance(state.get("config"), dict):
        state["config"] = redact_config_secrets(state["config"])
    return JSONResponse(state)


async def api_put_slot(request: Request) -> JSONResponse:
    key = int(request.path_params["key"])
    if not (0 <= key < KEY_COUNT):
        return JSONResponse({"error": "Invalid slot key"}, status_code=400)
    data = await request.json()
    engine.update_slot(key, data)
    return JSONResponse({"ok": True})


async def api_delete_slot(request: Request) -> JSONResponse:
    key = int(request.path_params["key"])
    if not (0 <= key < KEY_COUNT):
        return JSONResponse({"error": "Invalid slot key"}, status_code=400)
    engine.update_slot(key, None)
    return JSONResponse({"ok": True})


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


async def api_create_profile(request: Request) -> JSONResponse:
    body = await request.json()
    prof = engine.create_profile(body.get("name", "New Profile"), body.get("app_match", ""))
    return JSONResponse({"ok": True, "profile": prof})


async def api_create_profile_template(request: Request) -> JSONResponse:
    body = await request.json()
    prof = engine.create_profile_from_template(str(body.get("template_id") or "windows_control"))
    return JSONResponse({"ok": True, "profile": prof})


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


async def api_export_config(request: Request) -> Response:
    include_secrets = request.query_params.get("include_secrets") == "1"
    cfg = engine.config if include_secrets else redact_config_secrets(engine.config)
    payload = json.dumps(cfg, indent=2)
    return Response(
        payload,
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="akp153-studio-config.json"'},
    )


async def api_import_config(request: Request) -> JSONResponse:
    body = await request.json()
    engine.import_config(body)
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
        if not is_local and isinstance(state.get("config"), dict):
            state["config"] = redact_config_secrets(state["config"])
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
    Route("/api/state", api_state, methods=["GET"]),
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
    Route("/api/profiles", api_create_profile, methods=["POST"]),
    Route("/api/profiles/template", api_create_profile_template, methods=["POST"]),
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
    Route("/api/llm/generate-slot", api_llm_generate_slot, methods=["POST"]),
    Route("/api/llm/generate-profile", api_llm_generate_profile, methods=["POST"]),
    Route("/api/llm/auto-style-page", api_llm_auto_style, methods=["POST"]),
    Route("/api/config/export", api_export_config, methods=["GET"]),
    Route("/api/config/import", api_import_config, methods=["POST"]),
    Route("/api/logs/clear", api_clear_logs, methods=["POST"]),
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
