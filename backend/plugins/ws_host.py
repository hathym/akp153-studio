"""Dedicated localhost-only WebSocket host implementing the Elgato Stream Deck SDK protocol."""

from __future__ import annotations

import asyncio
import http
import ipaddress
import json
import threading
from typing import Any, Callable, Optional
from urllib.parse import urlparse

import websockets


def _is_allowed_ws_origin(origin: Optional[str]) -> bool:
    """Allow native plugins (no Origin), sandboxed PI iframes (Origin: null), and localhost."""
    if not origin:
        return True
    cleaned = origin.strip().lower()
    if cleaned == "null":
        return True
    try:
        parsed = urlparse(cleaned)
    except ValueError:
        return False
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if host == "localhost":
        return True
    try:
        addr = ipaddress.ip_address(host)
        if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
            addr = addr.ipv4_mapped
        return addr.is_loopback
    except ValueError:
        return False


def _extract_origin_from_request(request: Any) -> Optional[str]:
    headers = getattr(request, "headers", None)
    if headers is None:
        return None
    try:
        return headers.get("Origin") or headers.get("origin")
    except Exception:
        return None


class ElgatoWsHost:
    """Runs an isolated `ws://127.0.0.1:<ephemeral>` server for plugins & Property Inspectors."""

    def __init__(
        self,
        *,
        on_plugin_registered: Callable[[str], None],
        on_plugin_disconnected: Callable[[str], None],
        on_pi_registered: Callable[[str], None],
        on_pi_disconnected: Callable[[str], None],
        on_message: Callable[[str, str, dict[str, Any]], None],
        validate_registration: Optional[Callable[[str, str], bool]] = None,
    ) -> None:
        self._on_plugin_registered = on_plugin_registered
        self._on_plugin_disconnected = on_plugin_disconnected
        self._on_pi_registered = on_pi_registered
        self._on_pi_disconnected = on_pi_disconnected
        self._on_message = on_message
        self._validate_registration = validate_registration

        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._server: Any = None
        self._server_v6: Any = None
        self._port: int = 0
        self._lock = threading.RLock()
        self._plugin_sockets: dict[str, Any] = {}  # plugin_uuid -> ws
        self._pi_sockets: dict[str, Any] = {}  # context_id -> ws
        self._allowed_pi_contexts: set[str] = set()

    def allow_pi_context(self, context_id: str) -> None:
        if context_id:
            with self._lock:
                self._allowed_pi_contexts.add(context_id)

    def _is_registration_allowed(self, role: str, cid: str) -> bool:
        if role == "pi":
            with self._lock:
                if cid in self._allowed_pi_contexts:
                    return True
        if self._validate_registration is not None:
            try:
                return bool(self._validate_registration(role, cid))
            except Exception:
                return False
        return True

    @property
    def port(self) -> int:
        return self._port

    @property
    def is_running(self) -> bool:
        return self._server is not None and self._port > 0

    def is_plugin_connected(self, plugin_uuid: str) -> bool:
        with self._lock:
            return plugin_uuid in self._plugin_sockets

    def start(self, loop: asyncio.AbstractEventLoop) -> int:
        """Start the loopback WS server on the given running asyncio loop and return its port."""
        self._loop = loop
        if self._server is not None:
            return self._port

        fut = asyncio.run_coroutine_threadsafe(self._start_async(), loop)
        self._port = int(fut.result(timeout=5.0))
        return self._port

    async def start_in_loop(self) -> int:
        """Start directly inside an already-running asyncio loop (e.g., Starlette lifespan)."""
        self._loop = asyncio.get_running_loop()
        if self._server is not None:
            return self._port
        self._port = await self._start_async()
        return self._port

    def _process_request(self, connection: Any, request: Any) -> Any:
        origin = _extract_origin_from_request(request)
        if not _is_allowed_ws_origin(origin):
            respond = getattr(connection, "respond", None)
            if callable(respond):
                return respond(http.HTTPStatus.FORBIDDEN, "Cross-origin WebSocket rejected\n")
            return (http.HTTPStatus.FORBIDDEN, [], b"Cross-origin WebSocket rejected\n")
        return None

    async def _start_async(self) -> int:
        # Strictly bind to loopback 127.0.0.1 with ephemeral port 0
        self._server = await websockets.serve(
            self._handle_client,
            host="127.0.0.1",
            port=0,
            max_size=16 * 1024 * 1024,
            ping_interval=30,
            ping_timeout=30,
            process_request=self._process_request,
        )
        sockets = getattr(self._server, "sockets", None) or []
        if not sockets:
            raise RuntimeError("Failed to bind Elgato/OpenAction plugin WebSocket server on 127.0.0.1")
        port = int(sockets[0].getsockname()[1])
        # Best-effort IPv6 loopback (::1) on the same port so `ws://localhost:<port>` works regardless of IPv4/IPv6 resolution
        try:
            self._server_v6 = await websockets.serve(
                self._handle_client,
                host="::1",
                port=port,
                max_size=16 * 1024 * 1024,
                ping_interval=30,
                ping_timeout=30,
                process_request=self._process_request,
            )
        except Exception:
            self._server_v6 = None
        return port

    async def stop_async(self) -> None:
        srv = self._server
        srv_v6 = self._server_v6
        self._server = None
        self._server_v6 = None
        self._port = 0
        with self._lock:
            plugin_ws = list(self._plugin_sockets.values())
            pi_ws = list(self._pi_sockets.values())
            self._plugin_sockets.clear()
            self._pi_sockets.clear()

        for ws in plugin_ws + pi_ws:
            try:
                await ws.close()
            except Exception:
                pass
        for s in (srv, srv_v6):
            if s is not None:
                s.close()
                try:
                    await s.wait_closed()
                except Exception:
                    pass

    def stop(self) -> None:
        loop = self._loop
        if self._server is None and not self._plugin_sockets and not self._pi_sockets:
            return
        if loop is None or loop.is_closed():
            self._server = None
            self._port = 0
            return
        try:
            if asyncio.get_running_loop() is loop:
                loop.create_task(self.stop_async())
            else:
                asyncio.run_coroutine_threadsafe(self.stop_async(), loop).result(timeout=3.0)
        except RuntimeError:
            # No running loop in this thread -> schedule on target loop and wait
            try:
                asyncio.run_coroutine_threadsafe(self.stop_async(), loop).result(timeout=3.0)
            except Exception:
                pass
        except Exception:
            pass

    async def _handle_client(self, ws: Any) -> None:
        role = ""
        client_id = ""
        try:
            async for raw in ws:
                if not isinstance(raw, str):
                    continue
                try:
                    msg = json.loads(raw)
                except Exception:
                    continue
                if not isinstance(msg, dict):
                    continue

                ev = str(msg.get("event") or "")
                if not role:
                    if ev == "registerPlugin":
                        cid = str(msg.get("uuid") or "").strip()
                        if not cid or not self._is_registration_allowed("plugin", cid):
                            await ws.close(code=4403, reason="Unauthorized plugin registration")
                            return
                        role = "plugin"
                        client_id = cid
                        with self._lock:
                            prev_ws = self._plugin_sockets.get(cid)
                            self._plugin_sockets[cid] = ws
                        if prev_ws is not None and prev_ws is not ws:
                            try:
                                await prev_ws.close(code=4000, reason="Replaced by new plugin connection")
                            except Exception:
                                pass
                        await asyncio.to_thread(self._on_plugin_registered, cid)
                        continue
                    if ev == "registerPropertyInspector":
                        cid = str(msg.get("uuid") or "").strip()
                        if not cid or not self._is_registration_allowed("pi", cid):
                            await ws.close(code=4403, reason="Unauthorized Property Inspector registration")
                            return
                        role = "pi"
                        client_id = cid
                        with self._lock:
                            prev_ws = self._pi_sockets.get(cid)
                            self._pi_sockets[cid] = ws
                        if prev_ws is not None and prev_ws is not ws:
                            try:
                                await prev_ws.close(code=4000, reason="Replaced by new Property Inspector connection")
                            except Exception:
                                pass
                        await asyncio.to_thread(self._on_pi_registered, cid)
                        continue
                    continue

                try:
                    await asyncio.to_thread(self._on_message, role, client_id, msg)
                except Exception:
                    pass
        except Exception:
            pass
        finally:
            if role == "plugin" and client_id:
                removed = False
                with self._lock:
                    if self._plugin_sockets.get(client_id) is ws:
                        self._plugin_sockets.pop(client_id, None)
                        removed = True
                if removed:
                    await asyncio.to_thread(self._on_plugin_disconnected, client_id)
            elif role == "pi" and client_id:
                removed = False
                with self._lock:
                    if self._pi_sockets.get(client_id) is ws:
                        self._pi_sockets.pop(client_id, None)
                        removed = True
                if removed:
                    await asyncio.to_thread(self._on_pi_disconnected, client_id)

    def send_to_plugin(self, plugin_uuid: str, payload: dict[str, Any]) -> bool:
        with self._lock:
            ws = self._plugin_sockets.get(plugin_uuid)
        return self._send_ws(ws, payload)

    def send_to_pi(self, context_id: str, payload: dict[str, Any]) -> bool:
        with self._lock:
            ws = self._pi_sockets.get(context_id)
        return self._send_ws(ws, payload)

    def _send_ws(self, ws: Any, payload: dict[str, Any]) -> bool:
        loop = self._loop
        if ws is None or loop is None or loop.is_closed():
            return False
        text = json.dumps(payload)
        try:
            fut = asyncio.run_coroutine_threadsafe(ws.send(text), loop)
            fut.add_done_callback(lambda f: f.exception() if not f.cancelled() else None)
            return True
        except Exception:
            return False
