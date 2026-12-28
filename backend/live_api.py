"""Local-only Live Deck routes, mounted behind Studio's LAN middleware."""
import asyncio
import copy
import json
import secrets

from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from . import __version__
from .live import canvas_spec, number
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


def authorize(live, source, auth):
    token = live.tokens.get(source)
    if not token or not secrets.compare_digest(auth.encode(), ("Bearer " + token).encode()):
        raise PermissionError("Missing or invalid Live Deck token")


def call(live, source, auth, name, args):
    with live.lock:
        authorize(live, source, auth)
        if name not in TOOLS or (source == "mcp" and name in PROMPTS and not live.prompts):
            raise ValueError("Tool unavailable")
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
        uid = live.post(args["title"], args.get("choices"), source=source, uid=args.get("id"),
                        ttl=args.get("ttl", 60), priority=args.get("priority", 1), progress=args.get("progress"))
        return {"id": uid, "status": "pending"}


async def rpc(live, auth, body, is_disconnected=None):
    uid = body.get("id")
    method = body.get("method")
    params = body.get("params")
    if params is None:
        params = {}
    base = {"jsonrpc": "2.0", "id": uid}

    def error(code, message):
        return JSONResponse(dict(base, error=dict(code=code, message=message)))

    if body.get("jsonrpc") != "2.0" or not isinstance(method, str):
        return error(-32600, "Invalid Request")
    if "id" not in body:
        return Response(status_code=202)
    if not isinstance(params, dict):
        return error(-32602, "Invalid params")
    if method == "initialize":
        version = params.get("protocolVersion")
        result = dict(protocolVersion=version if version in VERSIONS else VERSIONS[0],
                      capabilities={"tools": {}}, serverInfo={"name": "akp153-studio", "version": __version__})
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": [
            dict(name=name, description=desc, inputSchema=dict(type="object", required=req,
                 properties={k: FIELDS[k] for k in req+opt}, additionalProperties=False))
            for name, (desc, req, opt) in TOOLS.items() if live.prompts or name not in PROMPTS
        ]}
    elif method == "tools/call":
        name = params.get("name")
        if not isinstance(name, str) or name not in TOOLS:
            return error(-32602, "Unknown tool")
        try:
            value = await asyncio.to_thread(call, live, "mcp", auth, name, params.get("arguments", {}))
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
        except ValueError as exc:
            result = {"isError": True, "content": [{"type": "text", "text": str(exc)}]}
    else:
        return error(-32601, "Method not found")
    return JSONResponse(dict(base, result=result))


def manage(live, body):
    op = body.get("op")
    with live.lock:
        if op == "access":
            source = body.get("source")
            if source not in ("webhook", "mcp"):
                raise ValueError("Unknown integration")
            live.tokens.pop(source, None)
            live.restore(source)
            if source == "mcp":
                live.prompts = False
            if body.get("enable") is True:
                live.tokens[source] = secrets.token_urlsafe(32)
                return {"token": live.tokens[source]}
        elif op == "prompts" and "mcp" in live.tokens:
            live.prompts = body.get("enable") is True
            if not live.prompts:
                for q in live.queue[:]:
                    if q["source"] == "mcp" and q["choices"]:
                        live.finish(q, "revoked")
                live.refresh()
        elif op == "press":
            live.press(number(body.get("key"), 0, 17), body.get("id"))
        elif op == "canvas":
            live.start_canvas(body.get("spec"))
        elif op == "demo":
            live.post("Build completed", ["Review", "Later"], source="studio", priority=2)
        elif op == "clear":
            live.history.clear()
        else:
            raise ValueError("Unknown operation")
        return live.snapshot()


def live_routes(engine):
    live = engine.live

    async def endpoint(request):
        source = request.path_params.get("source")
        auth = request.headers.get("authorization", "")
        try:
            if source is not None:
                authorize(live, source, auth)
            if request.method == "GET":
                return JSONResponse(await asyncio.to_thread(live.snapshot), headers={"Cache-Control": "no-store"})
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
                return await rpc(live, auth, body, is_disconnected=request.is_disconnected)
            if source == "webhook":
                name = ("deck.result" if set(body) == {"id"}
                        else "deck.show_choices" if "choices" in body
                        else "deck.set_progress" if "progress" in body
                        else "deck.update_widget" if "id" in body
                        else "deck.show_notification")
                value = await asyncio.to_thread(call, live, source, auth, name, body)
            elif body.get("op") == "generate":
                prompt = str(body.get("prompt") or "").strip()[:1000]
                if not prompt:
                    raise ValueError("Describe the dashboard you want to generate")
                with live.lock:
                    llm_cfg = copy.deepcopy(engine.config.get("llm") or {})
                answer = await asyncio.to_thread(ask_ai_simple, llm_cfg, prompt,
                    system='Design a deck. Return JSON only: {"title":"up to 24 chars","color":"#46e5bb",'
                           '"panels":["CPU","RAM","Clock"]}. Pick exactly three from CPU,RAM,Clock,Counter,Timer.')
                value = canvas_spec(_extract_json_block(answer), clamp_title=True)
            else:
                value = await asyncio.to_thread(manage, live, body)
            return JSONResponse(value, headers={"Cache-Control": "no-store"})
        except PermissionError as exc:
            return JSONResponse({"error": str(exc)}, status_code=401)
        except (ValueError, RuntimeError, RecursionError) as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)

    return [Route("/api/live", endpoint, methods=["GET", "POST"]),
            Route("/api/live/{source}", endpoint, methods=["POST"])]
