"""Local-only Live Deck routes, mounted behind Studio's LAN middleware."""
import asyncio
import copy
import json
import re
import secrets
import time

import httpx
import psutil
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from . import __version__
from .live import LiveDeck, canvas_spec, number
from .live_settings import SCOPES, digest
from .llm_ctrl import ask_ai_simple, _extract_json_block

FIELDS = {
    "title": {"type": "string", "minLength": 1, "maxLength": 80},
    "choices": {"type": "array", "items": {"type": "string", "maxLength": 10},
                "minItems": 1, "maxItems": 4, "uniqueItems": True},
    "ttl": {"type": "integer", "minimum": 1, "maximum": 3600, "description": "Lifetime in seconds"},
    "priority": {"type": "integer", "minimum": 0, "maximum": 2},
    "progress": {"type": "integer", "minimum": 0, "maximum": 100},
    "id": {"type": "string", "description": "ID returned by the previous call"},
}
TOOLS = {
    "deck.show_notification": ("Display a temporary message.", ["title"], ["ttl", "priority"]),
    "deck.ask_user": ("Wait for a deck choice. A dismissal or timeout is not consent.", ["title", "choices"], ["ttl", "priority"]),
    "deck.show_choices": ("Post choices, then poll deck.result.", ["title", "choices"], ["ttl", "priority"]),
    "deck.result": ("Check an earlier deck response.", ["id"], []),
    "deck.set_progress": ("Show progress. Reuse the returned id to update.", ["title", "progress"], ["id", "ttl", "priority"]),
    "deck.update_widget": ("Update a temporary display.", ["id", "title"], ["progress", "ttl", "priority"]),
    "deck.restore_layout": ("Remove one or all MCP displays.", [], ["id"]),
}
PROMPTS = {"deck.ask_user", "deck.show_choices"}
VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26")
TOOL_PERMISSIONS = {
    "deck.show_notification": ("notifications",),
    "deck.ask_user": ("choices",),
    "deck.show_choices": ("choices",),
    "deck.set_progress": ("progress",),
    "deck.update_widget": ("notifications", "progress"),
}
NO_STORE = {"Cache-Control": "no-store"}


class InvalidToken(PermissionError):
    pass


def authorize(live, source, auth, record=None):
    with live.lock:
        record = live.settings.tokens.get(source) if record is None else record
        scheme, _, token = auth.partition(" ")
        if (not record or scheme.lower() != "bearer" or not token
                or not secrets.compare_digest(digest(token), record["digest"])):
            raise InvalidToken("Missing or invalid Live Deck token")
        return record["scopes"]


def permitted(name, scopes):
    return name not in TOOL_PERMISSIONS or any(scope in scopes for scope in TOOL_PERMISSIONS[name])


def call(live, source, auth, name, args, record=None):
    with live.lock:
        scopes = authorize(live, source, auth, record)
        if name not in TOOLS or not permitted(name, scopes):
            raise PermissionError("Enable this permission in Live Deck settings")
        _, required, optional = TOOLS[name]
        if not isinstance(args, dict) or set(required)-args.keys() or args.keys()-set(required+optional):
            raise ValueError("Invalid tool arguments")
        if "id" in args and not isinstance(args["id"], str):
            raise ValueError("Expected display ID")
        if name == "deck.restore_layout":
            live.restore(source, args.get("id"))
            return {"status": "restored"}
        if name == "deck.result":
            return live.result(args["id"], source)
        if name in PROMPTS and not args["choices"]:
            raise ValueError("Provide choices")
        if "progress" in args:
            number(args["progress"], 0, 100)
        if name == "deck.update_widget" or (name == "deck.set_progress" and "id" in args):
            old = next((q for q in live.queue if q["id"] == args["id"] and q["source"] == source), None)
            if old and ("progress" in old or "progress" in args) and "progress" not in scopes:
                raise PermissionError("Enable the Progress permission in Live Deck settings")
            if name == "deck.update_widget" and "progress" not in args and old and "progress" not in old and "notifications" not in scopes:
                raise PermissionError("Enable the Notifications permission in Live Deck settings")
        if "choices" in args and "progress" in args and "progress" not in scopes:
            raise PermissionError("Enable the Progress permission in Live Deck settings")
        uid = live.post(args["title"], args.get("choices"), source=source, uid=args.get("id"),
                        ttl=args.get("ttl", 60), priority=args.get("priority", 1), progress=args.get("progress"))
        return {"id": uid, "status": "pending"}


async def rpc(live, auth, body, is_disconnected=None, record=None):
    uid = body.get("id")
    method = body.get("method")
    params = body.get("params")
    if params is None:
        params = {}
    base = {"jsonrpc": "2.0", "id": uid}

    def error(code, message):
        return JSONResponse(dict(base, error=dict(code=code, message=message)), headers=NO_STORE)

    if body.get("jsonrpc") != "2.0" or not isinstance(method, str):
        return error(-32600, "Invalid Request")
    if "id" not in body:
        return Response(status_code=202, headers=NO_STORE)
    if not isinstance(params, dict):
        return error(-32602, "Invalid params")
    if method == "initialize":
        version = params.get("protocolVersion")
        result = dict(protocolVersion=version if version in VERSIONS else VERSIONS[0],
                      capabilities={"tools": {}}, serverInfo={"name": "akp153-studio", "version": __version__})
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        scopes = authorize(live, "mcp", auth, record)
        result = {"tools": [
            dict(name=name, description=desc, inputSchema=dict(type="object", required=req,
                 properties={k: FIELDS[k] for k in req+opt}, additionalProperties=False))
            for name, (desc, req, opt) in TOOLS.items() if permitted(name, scopes)
        ]}
    elif method == "tools/call":
        name = params.get("name")
        if not isinstance(name, str) or name not in TOOLS:
            return error(-32602, "Unknown tool")
        try:
            value = await asyncio.to_thread(call, live, "mcp", auth, name, params.get("arguments", {}), record)
            if name == "deck.ask_user":
                prompt_id = value["id"]
                try:
                    while value["status"] == "pending":
                        if is_disconnected and await is_disconnected():
                            await asyncio.to_thread(live.restore, "mcp", prompt_id)
                            return Response(status_code=499)
                        await asyncio.sleep(.2)
                        value = await asyncio.to_thread(live.result, prompt_id, "mcp")
                except asyncio.CancelledError:
                    live.restore("mcp", prompt_id)
                    raise
            result = {"content": [{"type": "text", "text": json.dumps(value)}]}
        except (ValueError, PermissionError) as exc:
            result = {"isError": True, "content": [{"type": "text", "text": str(exc)}]}
    else:
        return error(-32601, "Method not found")
    return JSONResponse(dict(base, result=result), headers=NO_STORE)


def manage(live, body):
    op = body.get("op")
    with live.lock:
        settings = live.settings
        if op == "access":
            source = body.get("source")
            token = settings.access(source, body.get("enable") is True)
            live.last_seen.pop(source, None)
            live.restore(source)
            return {"token": token}
        elif op in ("permissions", "prompts"):
            source = body.get("source") if op == "permissions" else "mcp"
            scopes = body.get("scopes")
            if op == "prompts":
                scopes = [s for s in settings.tokens.get("mcp", {}).get("scopes", ()) if s != "choices"]
                if body.get("enable") is True:
                    scopes.append("choices")
            settings.permissions(source, scopes)
            for item in live.queue[:]:
                required = []
                if item.get("choices"):
                    required.append("choices")
                if "progress" in item:
                    required.append("progress")
                if not required:
                    required.append("notifications")
                if item["source"] == source and any(scope not in scopes for scope in required):
                    live.finish(item, "revoked")
            live.refresh()
        elif op == "press":
            live.press(number(body.get("key"), 0, 17), body.get("id"))
        elif op == "canvas":
            live.start_canvas(body.get("spec"))
        elif op == "demo":
            live.post("Build completed", ["Review", "Later"], source="studio", priority=2)
        elif op == "walkthrough":
            settings.save(walkthrough=True)
        elif op in ("save-preset", "delete-preset"):
            presets = settings.presets.copy()
            uid = body.get("id")
            if uid is not None and (not isinstance(uid, str) or uid not in presets):
                raise ValueError("Dashboard preset no longer exists")
            if op == "delete-preset":
                if uid is None:
                    raise ValueError("Select a preset to delete")
                del presets[uid]
            else:
                if uid is None and len(presets) >= 50:
                    raise ValueError("Delete a dashboard preset before saving another")
                uid = uid or secrets.token_hex(12)
                presets[uid] = canvas_spec(body.get("spec"))
            settings.save(presets=presets)
            return dict(live.snapshot(), preset_id=uid)
        elif op == "clear":
            live.history.clear()
        else:
            raise ValueError("Unknown operation")
        return live.snapshot()


def loopback_client(app, deck, record):
    async def isolated(scope, receive, send):
        # This context is supplied only by the in-process ASGI transport.
        await app(dict(scope, live_probe=(deck, record)), receive, send)

    return httpx.AsyncClient(transport=httpx.ASGITransport(app=isolated), base_url="http://127.0.0.1")


async def diagnose(request, engine, token, *, practice=False):
    names = ("Authentication", "Initialization", "Tool discovery", "Notification delivery")
    results = [{"name": name, "status": "skipped", "detail": "Complete the previous check first."} for name in names]
    with engine.live.lock:
        record = engine.live.settings.tokens.get("mcp")
    if practice:
        record = {"scopes": SCOPES}
        token = None
    if not record:
        results[0].update(status="failed", detail="Create an MCP token in Live Deck settings, then run the test again.")
        return {"results": results}
    if token and (not isinstance(token, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", token)):
        results[0].update(status="failed", detail="Paste the MCP token by itself, without the Bearer prefix.")
        return {"results": results}
    supplied = bool(token)
    if not supplied:
        token = secrets.token_urlsafe(32)
        record = {**record, "digest": digest(token)}

    sandbox = LiveDeck(engine, simulator=True)
    async with loopback_client(request.app, sandbox, record) as client:
        async def send(method, params=None, *, auth=token, notification=False):
            payload = {"jsonrpc": "2.0", "method": method, "params": params or {}}
            if not notification:
                payload["id"] = 1
            headers = {"Accept": "application/json, text/event-stream", "MCP-Protocol-Version": VERSIONS[0]}
            if auth:
                headers["Authorization"] = "Bearer " + auth
            return await client.post("/api/live/mcp", json=payload, headers=headers)

        rejected = await send("ping", auth="")
        accepted = await send("ping")
        if rejected.status_code != 401 or accepted.status_code != 200:
            results[0].update(status="failed", detail="Check the active MCP token. If it was rotated, copy the new token and update the client.")
            return {"results": results}
        results[0].update(status="passed", detail="Your token was accepted; missing credentials were rejected." if supplied
                          else "A temporary test credential was accepted; missing credentials were rejected.")
        reply = await send("initialize", {"protocolVersion": VERSIONS[0], "capabilities": {},
                                         "clientInfo": {"name": "Studio diagnostics", "version": __version__}})
        version = reply.json().get("result", {}).get("protocolVersion") if reply.status_code == 200 else None
        ready = await send("notifications/initialized", notification=True)
        if version != VERSIONS[0] or ready.status_code != 202:
            results[1].update(status="failed", detail="Restart Studio and use Streamable HTTP in the MCP client.")
            return {"results": results}
        results[1].update(status="passed", detail=f"Negotiated MCP {version} and completed the handshake.")
        reply = await send("tools/list")
        tools = reply.json().get("result", {}).get("tools", []) if reply.status_code == 200 else []
        if not any(t.get("name") == "deck.result" for t in tools):
            results[2].update(status="failed", detail="Tool discovery failed. Restart Studio and run the test again.")
            return {"results": results}
        results[2].update(status="passed", detail=f"Discovered {len(tools)} tools with the current permissions.")
        if "notifications" not in record["scopes"]:
            results[3].update(status="failed", detail="Enable Notifications for MCP to test delivery.")
            return {"results": results}
        reply = await send("tools/call", {"name": "deck.show_notification",
                                        "arguments": {"title": "Live Deck connection test", "ttl": 10}})
        result = reply.json().get("result", {}) if reply.status_code == 200 else {}
        if result.get("isError") or len(sandbox.frames) != 18:
            results[3].update(status="failed", detail="The test notification did not reach the deck renderer. Restart Studio and retry.")
        else:
            results[3].update(status="passed", detail="The notification reached the preview deck and rendered all 18 keys.")
    return {"results": results}


def live_routes(engine):
    live = engine.live
    simulator = LiveDeck(engine, simulator=True)
    simulator_token = secrets.token_urlsafe(32)
    simulator_record = {"digest": digest(simulator_token), "scopes": SCOPES}

    async def endpoint(request):
        source = request.path_params.get("source")
        auth = request.headers.get("authorization", "")
        deck, record = request.scope.get("live_probe", (live, None))
        try:
            if source not in (None, "mcp", "webhook"):
                return JSONResponse({"error": "Unknown integration"}, status_code=404, headers=NO_STORE)
            if source is not None:
                with deck.lock:
                    authorize(deck, source, auth, record)
                    if record is None:
                        deck.last_seen[source] = int(time.time())
            if request.method == "GET":
                if source is not None:
                    return Response(status_code=405, headers={**NO_STORE, "Allow": "POST"})
                value = await asyncio.to_thread(live.snapshot)
                value["endpoint"] = str(request.url.replace(path="/api/live", query="", fragment=""))
                value["telemetry"] = {"cpu": psutil.cpu_percent(), "ram": psutil.virtual_memory().percent}
                return JSONResponse(value, headers=NO_STORE)
            if not source and "application/json" not in request.headers.get("content-type", "").lower():
                return JSONResponse({"error": "Use application/json"}, status_code=415)
            raw = bytearray()
            async for chunk in request.stream():
                raw.extend(chunk)
                if len(raw) > 16384:
                    return Response(status_code=413)
            body = json.loads(raw)
            if not isinstance(body, dict):
                raise ValueError("Expected JSON object")
            if source == "mcp":
                if request.headers.get("mcp-protocol-version", VERSIONS[0]) not in VERSIONS:
                    return Response(status_code=400)
                return await rpc(deck, auth, body, is_disconnected=request.is_disconnected, record=record)
            if source == "webhook":
                name = ("deck.result" if set(body) == {"id"}
                        else "deck.show_choices" if "choices" in body
                        else "deck.set_progress" if "progress" in body
                        else "deck.update_widget" if "id" in body
                        else "deck.show_notification")
                value = await asyncio.to_thread(call, deck, source, auth, name, body, record)
            elif body.get("op") == "diagnose":
                value = await diagnose(request, engine, body.get("token"), practice=body.get("practice") is True)
            elif body.get("op") == "webhook-test":
                payload = body.get("payload")
                if not isinstance(payload, str):
                    raise ValueError("Enter a JSON request body")
                async with loopback_client(request.app, simulator, simulator_record) as client:
                    reply = await client.post("/api/live/webhook", content=payload,
                                              headers={"Authorization": "Bearer " + simulator_token,
                                                       "Content-Type": "application/json"})
                response = reply.json() if reply.content else {"error": "Request is too large"}
                with simulator.lock:
                    item = next((q for q in simulator.queue if q["id"] == response.get("id")), None)
                    item = {k: v for k, v in item.items() if k != "until"} if item else None
                value = {"status": reply.status_code, "body": response, "item": item}
            elif body.get("op") == "webhook-answer":
                uid = body.get("id")
                key = number(body.get("key"), 12, 16)
                with simulator.lock:
                    item = next((q for q in simulator.queue if q["id"] == uid), None)
                    if item and item["until"] <= time.monotonic():
                        simulator.finish(item, "expired")
                    elif item and key == 16:
                        simulator.finish(item, "dismissed")
                    elif item and key - 12 < len(item["choices"]):
                        simulator.finish(item, "answered", item["choices"][key - 12])
                    simulator.refresh()
                    value = simulator.result(uid, "webhook")
            elif body.get("op") == "generate":
                prompt = str(body.get("prompt") or "").strip()[:1000]
                if not prompt:
                    raise ValueError("Describe the dashboard you want to generate")
                with live.lock:
                    llm_cfg = copy.deepcopy(engine.config.get("llm") or {})
                answer = await asyncio.to_thread(ask_ai_simple, llm_cfg, prompt,
                    system='Design a deck. Return JSON only: {"title":"up to 24 chars","color":"#46e5bb",'
                           '"background":"#091324","layout":"center","animation":"wave",'
                           '"panels":["CPU","RAM","Clock"]}. Pick exactly three panels from CPU,RAM,Clock,Counter,Timer. '
                           'Layout: center or top. Animation: wave, pulse or still. Use hexadecimal colors.')
                value = canvas_spec(_extract_json_block(answer), clamp_title=True)
            else:
                value = await asyncio.to_thread(manage, live, body)
            return JSONResponse(value, headers=NO_STORE)
        except InvalidToken as exc:
            return JSONResponse({"error": str(exc)}, status_code=401, headers=NO_STORE)
        except PermissionError as exc:
            return JSONResponse({"error": str(exc)}, status_code=403, headers=NO_STORE)
        except (ValueError, RuntimeError, RecursionError) as exc:
            return JSONResponse({"error": str(exc)}, status_code=400, headers=NO_STORE)

    return [Route("/api/live", endpoint, methods=["GET", "POST"]),
            Route("/api/live/{source}", endpoint, methods=["GET", "POST"])]
