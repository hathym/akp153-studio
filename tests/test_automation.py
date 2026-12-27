"""Automation, shortcut lifecycle and portable profile regression tests."""

import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

from PIL import Image
from starlette.testclient import TestClient

from backend import server, shortcuts
from backend.actions import execute_action
from backend.engine import StudioEngine
from backend.models import make_slot


def step(kind, **params):
    return {"type": kind, "params": params}


class AutomationTests(unittest.TestCase):
    def setUp(self):
        self.engine = Mock()
        self.engine.next_page.return_value = 1
        self.engine._stop_event.is_set.return_value = False
        self.engine._stop_event.wait.return_value = False
        self.engine.obs_tally.get_state.return_value = dict(connected=True, recording=False, streaming=True)

    def run_steps(self, *steps, mode="sequence"):
        return execute_action(step("multi", steps=steps, mode=mode), engine=self.engine,
                              slot_key=1, log_fn=self.engine.add_log)

    def test_wait_and_order(self):
        self.run_steps(step("page"), dict(type="delay", delay_ms=1250), step("profile", profile_id="a"))
        self.engine.assert_has_calls([call.next_page(), call._stop_event.is_set(),
                                      call._stop_event.wait(1.25), call._stop_event.is_set(),
                                      call.switch_profile("a")])

    def test_shutdown_interrupts_wait(self):
        self.engine._stop_event.wait.return_value = True
        self.run_steps(dict(type="delay", delay_ms=1000), step("page"))
        self.engine.next_page.assert_not_called()

    def test_conditional_steps(self):
        self.run_steps(dict(step("page"), condition="recording", delay_ms=500),
                       dict(step("profile", profile_id="stream"), condition="streaming"))
        self.engine.next_page.assert_not_called()
        self.engine._stop_event.wait.assert_not_called()
        self.engine.switch_profile.assert_called_once_with("stream")
        self.engine.obs_tally.get_state.return_value["connected"] = False
        self.run_steps(dict(step("page"), condition="not_recording"))
        self.engine.next_page.assert_not_called()

    def test_error_policy(self):
        with patch("backend.actions.httpx.request", return_value=Mock(status_code=503)):
            with self.assertRaisesRegex(RuntimeError, "HTTP 503"):
                self.run_steps(step("http", url="https://example.invalid"), step("page"))
            self.engine.next_page.assert_not_called()
            self.run_steps(dict(step("http", url="https://example.invalid"), continue_on_error=True), step("page"))
            self.engine.next_page.assert_called_once()
            self.engine.add_log.assert_called_once()

    def test_cycle_and_random_choose_one_step(self):
        self.engine.next_cycle_index.return_value = 1
        self.run_steps(step("page"), step("profile", profile_id="a"), mode="cycle")
        self.engine.switch_profile.assert_called_once_with("a")
        self.engine.next_page.assert_not_called()
        with patch("backend.actions.random.randrange", return_value=0):
            self.run_steps(step("page"), step("profile", profile_id="a"), mode="random")
        self.engine.next_page.assert_called_once()

    def test_shortcut_registration_dispatch_and_cleanup(self):
        self.engine._lock = threading.RLock()
        self.engine.get_active_slots_dict.return_value = {"2": {"shortcut": "Ctrl+Alt+K"}}
        self.engine._stop_event.is_set.side_effect = [False, True]
        user32 = Mock()
        events = iter([False, True, False])

        def peek(pointer, *_):
            pointer._obj.wParam = 3
            return next(events)

        user32.PeekMessageW.side_effect = peek
        shortcuts.watch(self.engine, user32)
        user32.RegisterHotKey.assert_called_once_with(None, 3, 0x4003, ord("K"))
        self.engine.trigger_slot.assert_called_once_with(2, source="shortcut", shortcut="Ctrl+Alt+K")
        user32.UnregisterHotKey.assert_called_once_with(None, 3)


class PackageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.engine = StudioEngine(Path(tmp.name))
        self.engine.plugins = Mock()
        self.engine.get_full_state = Mock(return_value={})
        self.engine.render_slot = Mock()
        override = patch.object(server, "engine", self.engine)
        override.start()
        self.addCleanup(override.stop)
        self.client = TestClient(server.app, client=("127.0.0.1", 50000))
        self.addCleanup(self.client.close)
        self.profile = self.engine.get_active_profile()
        self.url = "/api/profiles/" + self.profile["id"] + "/export"

    def test_import_adds_inactive_copy_with_nested_icons(self):
        original = self.profile["id"]
        icon = self.engine.icons_dir / "test.png"
        Image.new("RGB", (10, 10), "red").save(icon)
        plugin = make_slot("elgato_plugin", {"plugin_id": "sample", "context_id": "old"})
        plugin["style_on"]["image"] = icon.name
        folder = make_slot("folder", {}, folder_slots={"2": plugin})
        folder["shortcut"] = "Ctrl+Alt+P"
        self.engine.get_active_slots_dict()["0"] = folder
        doc = self.client.get(self.url).json()
        self.assertEqual(doc["plugins"], ["sample"])
        self.assertNotIn("companion_token", doc)
        result = self.client.post("/api/profiles/import", json=doc)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(self.engine.get_active_profile()["id"], original)
        added = self.engine.config["profiles"][-1]
        self.assertNotEqual(added["id"], original)
        self.assertNotEqual(added["name"], self.profile["name"])
        copy = added["pages"][0]["slots"]["0"]
        self.assertNotIn("shortcut", copy)
        nested = copy["folder_slots"]["2"]
        self.assertNotEqual(nested["action"]["params"]["context_id"], "old")
        new_icon = self.engine.icons_dir / nested["style_on"]["image"]
        self.assertNotEqual(new_icon, icon)
        self.assertEqual(new_icon.read_bytes(), icon.read_bytes())
        self.assertEqual(json.loads(self.engine.config_path.read_bytes())["profiles"][-1], added)

    def test_bad_image_or_invalid_steps_leave_profile_unchanged(self):
        before = self.engine.config_path.read_bytes()
        doc = self.client.get(self.url).json()
        slot = doc["profile"]["pages"][0]["slots"]["0"]
        slot["style"]["image"] = "../icon.png"
        doc["icons"]["../icon.png"] = "aGVsbG8="
        self.assertEqual(self.client.post("/api/profiles/import", json=doc).status_code, 400)
        slot["action"] = step("multi", steps=[None])
        slot["style"]["image"] = ""
        self.assertEqual(self.client.post("/api/profiles/import", json=doc).status_code, 400)
        self.assertEqual(self.engine.config_path.read_bytes(), before)
        self.assertFalse(list(self.engine.icons_dir.iterdir()))

    def test_shortcut_copy_and_collision(self):
        slot = make_slot("none", {})
        slot["shortcut"] = "Ctrl+Alt+P"
        self.engine.update_slot(0, slot)
        with self.assertRaisesRegex(ValueError, "already assigned"):
            self.engine.update_slot(1, slot)
        self.engine.swap_slots(0, 1, copy_mode=True)
        self.engine.swap_slots(0, 2)
        self.assertNotIn("shortcut", self.engine.get_active_slots_dict()["1"])
        self.assertEqual(self.engine.get_active_slots_dict()["2"]["shortcut"], "Ctrl+Alt+P")

    def test_lan_cannot_share_profiles(self):
        remote = TestClient(server.app, client=("192.168.0.42", 50100))
        self.addCleanup(remote.close)
        headers = {"X-Companion-Token": self.engine.config["companion_token"]}
        self.assertEqual(remote.get(self.url, headers=headers).status_code, 403)
        self.assertEqual(remote.post("/api/profiles/import", headers=headers).status_code, 403)
