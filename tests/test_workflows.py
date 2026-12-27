"""Tests for 1.4 workflow state, branching and schedules without USB hardware."""

import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

from starlette.testclient import TestClient

from backend import automation, config_store, profile_package, server
from backend.actions import execute_action
from backend.engine import StudioEngine
from backend.models import make_slot


def variable(name, value, operation="set"):
    return {"type": "variable", "params": {"name": name, "value": value, "operation": operation}}


def schedule(at="09:30", days=(0, 2), enabled=True):
    return {"time": at, "days": list(days), "enabled": enabled}


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.engine = StudioEngine(Path(tmp.name))
        self.engine.plugins = Mock()
        self.engine.plugins.list_plugins_state.return_value = {}
        self.engine.render_all = Mock()
        self.engine.render_slot = Mock()
        self.engine._broadcast = Mock()
        self.engine.device_status = Mock(return_value={})
        self.pid = self.engine.get_active_profile()["id"]
        self.enterContext(patch.object(server, "engine", self.engine))

    def execute(self, action):
        return execute_action(action, engine=self.engine, slot_key=0)

    def test_persistent_values_and_atomic_updates(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda _: self.execute(variable("score", "1", "add")), range(12)))
        self.execute(variable("score", "-2", "add"))
        self.assertEqual(self.engine.variables["score"], "10")
        self.assertEqual(automation.load_values(self.engine.variables_path), ({"score": "10"}, ""))
        self.assertFalse(config_store.backups(self.engine.config_path))
        with patch.object(config_store, "_write", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.execute(variable("score", "0"))
        self.assertEqual(self.engine.variables["score"], "10")

    def test_missing_toggle_and_invalid_values(self):
        self.execute(variable("flag", "", "toggle"))
        self.assertEqual(self.engine.variables["flag"], "true")
        self.execute(variable("flag", "", "toggle"))
        self.assertEqual(self.engine.variables["flag"], "false")
        with self.assertRaises(ValueError):
            self.execute(variable("flag", "1", "add"))
        with self.assertRaises(ValueError):
            self.execute(variable("bad name", "x"))
        self.execute(variable("flag", "", "clear"))
        self.assertFalse(self.engine.variables)

    def test_dynamic_label_and_text(self):
        slot = make_slot("none", {}, title="Score {{score}}", subtitle="{{missing}}")
        self.engine.get_active_slots_dict()["0"] = slot
        self.execute(variable("score", "42"))
        self.engine.render_slot.assert_any_call(0, force_hw=True)
        with patch("backend.engine.render_tile") as render:
            self.engine._render_slot_image(0)
            self.assertEqual(render.call_args.args[0]["title"], "Score 42")
            self.assertEqual(render.call_args.args[0]["subtitle"], "")
        self.assertEqual(slot["style"]["title"], "Score {{score}}")
        with patch("backend.actions.type_unicode_text") as send:
            self.execute({"type": "text", "params": {"text": "Result {{score}}"}})
            send.assert_called_once_with("Result 42")

    def test_branch_and_step_read_latest_value(self):
        rule = {"condition": "variable", "variable": "score", "operator": "above", "compare": "9"}
        branch = {"type": "if_else", "params": {**rule, "then": variable("result", "win"),
                                                 "else": variable("result", "retry")}}
        self.execute(branch)
        self.assertEqual(self.engine.variables["result"], "retry")
        steps = [variable("score", "10"), branch, {**variable("label", "{{score}} points"), **rule}]
        self.execute({"type": "multi", "params": {"steps": steps}})
        self.assertEqual(self.engine.variables["result"], "win")
        self.assertEqual(self.engine.variables["label"], "10 points")
        for op, expected in (("equals", False), ("differs", True), ("below", False),
                             ("above", True), ("exists", True), ("missing", False)):
            self.assertEqual(automation.matches({**rule, "operator": op}, self.engine), expected)

    def test_disconnected_obs_runs_neither_branch(self):
        self.execute({"type": "if_else", "params": {"condition": "not_streaming",
                      "then": variable("result", "yes"), "else": variable("result", "no")}})
        self.assertNotIn("result", self.engine.variables)

    def test_weekday_switch_only_once_and_manual_override(self):
        other = self.engine.create_profile("Other")["id"]
        self.engine.set_schedules(self.pid, [schedule()], [])
        self.engine._run_schedule(datetime(2026, 12, 27, 9, 30))
        self.assertEqual(self.engine.get_active_profile()["id"], other)
        self.engine._run_schedule(datetime(2026, 12, 28, 9, 30))
        self.assertEqual(self.engine.get_active_profile()["id"], self.pid)
        self.engine.switch_profile(other)
        self.engine._run_schedule(datetime(2026, 12, 28, 9, 30, 30))
        self.assertEqual(self.engine.get_active_profile()["id"], other)
        self.engine._run_schedule(datetime(2026, 12, 30, 9, 30))
        self.assertEqual(self.engine.get_active_profile()["id"], self.pid)

    def test_schedule_conflicts_and_invalid_import(self):
        other = self.engine.create_profile("Other")["id"]
        self.engine.set_schedules(self.pid, [schedule()], [])
        before = self.engine.config_path.read_bytes()
        for bad in (schedule(), schedule("25:10"), schedule(days=()), schedule(days=(8,))):
            with self.assertRaises(ValueError):
                self.engine.set_schedules(other, [bad], [])
        with self.assertRaises(ValueError):
            self.engine.set_schedules(self.pid, [], [])
        self.assertEqual(self.engine.config_path.read_bytes(), before)
        self.engine.set_schedules(other, [schedule(enabled=False)], [])
        config_store.validated_config(self.engine.config)
        self.assertIsNone(automation.due_profile(self.engine.config["profiles"], datetime(2026, 12, 28, 9, 31)))

    def test_profile_sharing_omits_schedules_and_runtime_values(self):
        self.engine.set_schedules(self.pid, [schedule()], [])
        self.execute(variable("score", "private-value"))
        data = profile_package.export_profile(self.engine, self.pid)
        self.assertNotIn(b"private-value", data)
        doc = json.loads(data)
        self.assertNotIn("schedules", doc["profile"])
        doc["profile"]["schedules"] = [schedule()]
        profile_package.import_profile(self.engine, json.dumps(doc).encode())
        self.assertNotIn("schedules", self.engine.config["profiles"][-1])

    def test_automation_api_and_companion(self):
        local = TestClient(server.app, client=("127.0.0.1", 50000))
        remote = TestClient(server.app, client=("192.168.1.23", 50001))
        self.addCleanup(local.close)
        self.addCleanup(remote.close)
        headers = {"X-Companion-Token": self.engine.config["companion_token"]}
        for url, body in (("/api/variables", {"name": "score", "value": "3"}),
                          (f"/api/profiles/{self.pid}/schedules", {"schedules": [schedule()]})):
            self.assertEqual(remote.post(url, json=body, headers=headers).status_code, 403)
            self.assertEqual(local.post(url, json=body).status_code, 200)
        self.assertNotIn("variables", remote.get("/api/state", headers=headers).json())
        self.assertEqual(local.get("/api/state").json()["variables"], {"score": "3"})
