import json
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from starlette.applications import Starlette
from starlette.testclient import TestClient

from backend.engine import StudioEngine
from backend.live_api import live_routes
from backend.server import LanSecurityMiddleware, _redact_state_for_lan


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
