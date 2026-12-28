import asyncio
import json
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.testclient import TestClient

from backend.engine import StudioEngine
from backend.live_api import live_routes
from backend.server import LanSecurityMiddleware, _redact_state_for_lan, api_export_config


class LiveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.engine = StudioEngine(Path(tmp.name))
        self.live = self.engine.live
        self.app = Starlette(routes=live_routes(self.engine))
        self.app.add_middleware(LanSecurityMiddleware)
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)

    def access(self, source):
        res = self.client.post("/api/live", json=dict(op="access", source=source, enable=True))
        return {"Authorization": "Bearer " + res.json()["token"]}

    def test_priority_expiry_and_physical_restore(self):
        slots = self.engine.get_active_slots_dict()
        slots.clear()
        slots["12"] = {"action": {"type": "hotkey", "params": {"hold": True, "keys": "A"}}}
        self.engine.render_all()
        before = self.engine._previews.copy()
        a = self.live.post("Low")
        b = self.live.post("Urgent", ["Yes", "No"], priority=2)
        with self.assertRaises(ValueError):
            self.live.press(16, a)
        with patch("backend.engine.send_hotkey_down") as hotkey:
            self.engine._handle_physical_key(12, True)
            hotkey.assert_not_called()
        self.assertEqual(self.live.result(b)["answer"], "Yes")
        self.live.queue[0]["until"] = 0
        self.live.press(16, a)
        self.assertEqual(self.live.result(a)["status"], "expired")
        self.assertEqual(self.engine._previews, before)

    def test_canvas_interruption(self):
        self.live.start_canvas(dict(panels=["CPU", "Timer", "Counter"]))
        canvas = self.live.queue[0]
        self.assertEqual(self.live.frames[5].size, (82, 82))
        self.assertEqual(self.live.frames[12].size, (95, 95))
        self.live.press(13, canvas["id"])
        self.live.press(14, canvas["id"])
        self.live.press(16, self.live.post("Interrupt"))
        self.assertTrue(self.live.queue[0]["paused"])
        self.assertEqual(self.live.queue[0]["count"], 1)
        self.live.press(16, canvas["id"])
        self.assertFalse(self.live.frames)

    def test_webhook_permissions_and_redaction(self):
        path = "/api/live/webhook"
        headers = self.access("webhook")
        self.assertEqual(self.client.post(path, json={}).status_code, 401)
        self.assertEqual(self.client.post("/api/live/mcp", headers=headers, json={}).status_code, 401)
        lan = TestClient(self.app, client=("192.168.1.4", 1000))
        self.assertEqual(lan.post(path, headers=headers, json={}).status_code, 403)
        self.assertEqual(self.client.post(path, headers=headers, json={"title":"Hi","cmd":"run"}).status_code, 400)
        uid = self.client.post(path, headers=headers, json=dict(title="Done", choices=["OK"])).json()["id"]
        state = self.engine.get_full_state()
        _redact_state_for_lan(state)
        self.assertFalse(state["previews"])
        self.live.press(12, uid)
        self.assertEqual(self.client.post(path, headers=headers, json={"id":uid}).json()["answer"], "OK")
        self.client.post("/api/live", json=dict(op="access", source="webhook", enable=False))
        self.assertEqual(self.client.post(path, headers=headers, json={}).status_code, 401)

    def test_mcp(self):
        headers = self.access("mcp")
        def rpc(method, **params):
            return self.client.post("/api/live/mcp", headers=headers,
                json=dict(jsonrpc="2.0", id=1, method=method, params=params)).json()["result"]
        def tool(name, **args):
            return rpc("tools/call", name="deck."+name, arguments=args)
        self.assertEqual(rpc("initialize", protocolVersion="2025-06-18")["protocolVersion"], "2025-06-18")
        self.assertNotIn("deck.ask_user", [t["name"] for t in rpc("tools/list")["tools"]])
        self.assertTrue(tool("ask_user", title="Pick", choices=["OK"])["isError"])
        tool("set_progress", title="Build", progress=22)
        uid = self.live.queue[0]["id"]
        tool("update_widget", id=uid, title="Build", progress=80)
        self.assertEqual(self.live.queue[0]["progress"], 80)
        self.client.post("/api/live", json=dict(op="prompts", enable=True))
        tool("show_choices", title="Interrupt", choices=["Ready"])
        self.assertEqual(self.live.queue[0]["title"], "Interrupt")
        self.client.post("/api/live", json=dict(op="prompts", enable=False))
        self.assertEqual(self.live.queue[0]["id"], uid)
        tool("restore_layout")
        self.assertFalse(self.live.queue)
        self.client.post("/api/live", json=dict(op="prompts", enable=True))
        with ThreadPoolExecutor(1) as pool:
            answer = pool.submit(tool, "ask_user", title="Pick", choices=["OK"])
            for _ in range(100):
                if self.live.snapshot()["queue"]:
                    break
                time.sleep(.02)
            self.engine._handle_physical_key(12, True)
            self.assertEqual(json.loads(answer.result(timeout=3)["content"][0]["text"])["answer"], "OK")

    def test_generated_canvas_requires_manual_start(self):
        blank = self.client.post("/api/live", json=dict(op="generate", prompt="   "))
        self.assertEqual(blank.status_code, 400)
        long_title = "Build Monitor Extra Long Title"
        with patch("backend.live_api.ask_ai_simple", return_value=json.dumps({"title": long_title, "panels": ["RAM", "CPU", "Timer"]})):
            res = self.client.post("/api/live", json=dict(op="generate", prompt="Monitor"))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["title"], long_title[:24].strip())
        self.assertFalse(self.live.queue)

    def test_webhook_text_update_and_mcp_null_params(self):
        wh = self.access("webhook")
        uid = self.client.post("/api/live/webhook", headers=wh, json=dict(title="Step 1")).json()["id"]
        upd = self.client.post("/api/live/webhook", headers=wh, json=dict(id=uid, title="Step 2"))
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(self.live.queue[0]["title"], "Step 2")

        mcp = self.access("mcp")
        ping = self.client.post("/api/live/mcp", headers=mcp, json={"jsonrpc": "2.0", "id": 1, "method": "ping", "params": None})
        self.assertEqual(ping.status_code, 200)
        self.assertEqual(ping.json()["result"], {})

    def test_persistent_tokens_rotation_permissions_and_export_redaction(self):
        mcp = self.access("mcp")
        webhook = self.access("webhook")
        path = "/api/live/webhook"
        self.client.post("/api/live", json={"op": "permissions", "source": "webhook", "scopes": ["choices"]})
        document = (self.engine.data_dir / "live-deck.json").read_text()
        for headers in (mcp, webhook):
            token = headers["Authorization"].removeprefix("Bearer ")
            self.assertNotIn(token, document)
            self.assertNotIn(token, self.client.get("/api/live").text)
            self.assertNotIn(token, json.dumps(self.engine.get_full_state()))
        with patch("backend.server.engine", self.engine):
            export = asyncio.run(api_export_config(Request({
                "type": "http", "query_string": b"include_secrets=1",
            })))
        self.assertNotIn(b'"tokens"', export.body)
        self.assertNotIn(webhook["Authorization"].removeprefix("Bearer ").encode(), export.body)
        restarted = StudioEngine(self.engine.data_dir)
        with TestClient(Starlette(routes=live_routes(restarted))) as client:
            self.assertEqual(client.post(path, headers=webhook, json={"title": "Plain"}).status_code, 403)
            self.assertEqual(client.post(path, headers=webhook, json={"title": "Pick", "choices": ["OK"]}).status_code, 200)
            self.assertEqual(client.get(path, headers=webhook).status_code, 405)
            newer = client.post("/api/live", json={"op": "access", "source": "webhook", "enable": True}).json()["token"]
            self.assertFalse(restarted.live.queue)
            self.assertEqual(client.post(path, headers=webhook, json={}).status_code, 401)
            new_headers = {"Authorization": f"Bearer {newer}"}
            self.assertEqual(client.post(path, headers=new_headers, json={"title": "Plain"}).status_code, 403)
            self.assertEqual(client.post(path, headers=new_headers, json={"title": "Pick", "choices": ["OK"]}).status_code, 200)
            client.post("/api/live", json={"op": "access", "source": "webhook", "enable": False})
        final = StudioEngine(self.engine.data_dir)
        self.assertEqual(final.live.snapshot()["enabled"], ["mcp"])
        self.assertFalse(final.live.queue)

    def test_diagnostics_and_webhook_simulator_do_not_touch_deck(self):
        manage = "/api/live"
        def send(op, **payload):
            res = self.client.post(manage, json={"op": op, **payload})
            self.assertEqual(res.status_code, 200)
            return res.json()

        self.assertEqual(send("diagnose")["results"][0]["status"], "failed")
        self.assertEqual([r["status"] for r in send("diagnose", practice=True)["results"]], ["passed"] * 4)
        headers = self.access("mcp")
        token = headers["Authorization"].split()[1]
        self.assertEqual([r["status"] for r in send("diagnose", token=token)["results"]], ["passed"] * 4)
        self.assertEqual(send("diagnose", token="wrong")["results"][0]["status"], "failed")
        send("permissions", source="mcp", scopes=["progress"])
        self.assertEqual([r["status"] for r in send("diagnose")["results"]], ["passed"] * 3 + ["failed"])

        current = self.live.post("Real deck")
        before = self.engine.get_full_state()["previews"]
        missing = send("webhook-test", payload="{")
        self.assertEqual(missing["status"], 400)
        posted = send("webhook-test", payload=json.dumps({"title": "Choose", "choices": ["Go", "Wait"]}))
        self.assertEqual(posted["status"], 200)
        uid = posted["item"]["id"]
        self.assertEqual(send("webhook-answer", id=uid, key=12)["answer"], "Go")
        self.assertEqual(send("webhook-test", payload=json.dumps({"id": uid}))["body"]["answer"], "Go")
        self.assertEqual(self.live.queue[0]["id"], current)
        self.assertEqual(self.engine.get_full_state()["previews"], before)
        self.assertNotIn("mcp", self.live.snapshot()["last_seen"])
        with TestClient(self.app, client=("192.168.1.4", 1000)) as lan:
            with patch("backend.server._valid_companion_token", return_value=True):
                self.assertEqual(lan.get(manage).status_code, 403)
                self.assertEqual(lan.post(manage, json={"op": "diagnose", "practice": True}).status_code, 403)

    def test_canvas_preset_crud_walkthrough_and_preview_safety(self):
        spec = {"title": "Operations", "color": "#fedcba", "background": "#012345",
                "panels": ["Clock", "RAM", "CPU"], "layout": "top", "animation": "pulse"}
        path = "/api/live"
        saved = self.client.post(path, json={"op": "save-preset", "spec": spec}).json()
        uid = saved["preset_id"]
        copy = self.client.post(path, json={"op": "save-preset", "spec": dict(spec, title="Copy")}).json()
        self.assertNotEqual(uid, copy["preset_id"])
        self.assertFalse(self.live.frames)
        self.assertEqual(self.client.post(path, json={"op": "save-preset", "spec": dict(spec, layout=[])}).status_code, 400)
        edited = self.client.post(path, json={"op": "save-preset", "id": uid, "spec": dict(spec, animation="still")}).json()
        self.assertEqual(edited["presets"][uid]["animation"], "still")
        self.client.post(path, json={"op": "delete-preset", "id": copy["preset_id"]})
        self.client.post(path, json={"op": "walkthrough"})
        restarted = StudioEngine(self.engine.data_dir).live
        self.assertEqual(restarted.snapshot()["presets"], {uid: dict(spec, animation="still")})
        self.assertTrue(restarted.snapshot()["walkthrough"])
        self.assertFalse(restarted.frames)
        self.assertEqual(self.client.post(path, json={"op": "canvas", "spec": spec}).status_code, 200)
        self.assertEqual(self.live.queue[0]["layout"], "top")
        self.assertEqual(len(self.live.frames), 18)

    def test_tick_rate_and_python_action_source(self):
        from backend.actions import execute_action

        with patch.object(self.live, "refresh", wraps=self.live.refresh) as refresh:
            uid = self.live.post("Notice")
            refresh.reset_mock()
            self.engine._anim_frame = 1
            self.live.tick()
            refresh.assert_not_called()
            self.engine._anim_frame = 4
            self.live.tick()
            refresh.assert_called_once()
            self.live.queue[0]["until"] = 0
            self.engine._anim_frame = 1
            self.live.tick()
            self.assertEqual(self.live.result(uid)["status"], "expired")

            self.live.start_canvas(dict(panels=["CPU", "Timer", "Counter"]))
            refresh.reset_mock()
            self.engine._anim_frame = 1
            self.live.tick()
            refresh.assert_called_once()

        out = execute_action(
            {"type": "python", "params": {"code": 'uid = notify_deck("From py", ["Go"]); print(notification_result(uid)["status"])'}},
            engine=self.engine,
            slot_key=0,
        )
        self.assertEqual(out, "pending")
        self.assertEqual(self.live.queue[0]["source"], "python")

    def test_notification_border_does_not_fill_tiles(self):
        self.live.post("Tests passed", source="mcp")
        center_tile = self.live.frames[7]
        self.assertEqual(center_tile.getpixel((10, 10)), (9, 19, 36))
        self.assertNotEqual(self.live.frames[0].getpixel((0, 0)), (9, 19, 36))
