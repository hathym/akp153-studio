"""Atomic deck navigation from Find keys."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from starlette.testclient import TestClient

from backend import server
from backend.engine import StudioEngine


class LocatorTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.engine = StudioEngine(Path(directory.name))
        self.enterContext(patch.object(server, "engine", self.engine))
        self.client = TestClient(server.app, client=("127.0.0.1", 50000))
        self.addCleanup(self.client.close)
        self.before = self.engine.config["active_profile_id"]
        self.target = dict(profile="other", page="second", folders=[3, 5], key=7)
        leaf = {"action": {"type": "none", "params": {}}, "style": {"title": "Mic"}}

        def folder(key, child):
            return {"action": {"type": "folder", "params": {}}, "folder_slots": {str(key): child}}

        self.engine.config["profiles"].append({
            "id": "other", "name": "Other", "pages": [
                {"id": "first", "name": "First", "slots": {}},
                {"id": "second", "name": "Second", "slots": {"3": folder(5, folder(7, leaf))}},
            ],
        })
        self.render = self.enterContext(patch.object(self.engine, "render_all"))
        self.sync = self.enterContext(patch.object(self.engine.plugins, "sync_visible_slots"))

    def test_nested_location_and_return_to_root(self):
        result = self.client.post("/api/slots/locate", json=self.target)
        self.assertEqual(result.status_code, 200, result.text[:150])
        state = result.json()
        self.assertEqual(state["active_profile_id"], "other")
        self.assertEqual(state["active_page_index"], 1)
        self.assertEqual(state["folder_path"], [3, 5])
        self.assertEqual(state["active_slots"]["7"]["style"]["title"], "Mic")
        self.render.assert_called_once_with(force_hw=True)
        self.sync.assert_called_once()
        result = self.client.post("/api/slots/locate", json=dict(self.target, folders=[], key=3))
        self.assertEqual(result.json()["folder_path"], [])

    def test_missing_destinations_do_not_switch_deck(self):
        for delta in [dict(profile="missing"), dict(page="first"), dict(folders=[3, 6]), dict(key=2)]:
            self.assertEqual(self.client.post("/api/slots/locate", json={**self.target, **delta}).status_code, 409)
        self.assertEqual(self.engine.config["active_profile_id"], self.before)
        self.assertEqual(self.engine.folder_stack, [])
        self.render.assert_not_called()
        self.sync.assert_not_called()

    def test_bad_addresses(self):
        for delta in [dict(folders=None), dict(folders=[False]), dict(key=-1), dict(key=18), dict(page=[])]:
            self.assertEqual(self.client.post("/api/slots/locate", json={**self.target, **delta}).status_code, 400)

    def test_failed_save_keeps_original_profile(self):
        with patch.object(self.engine, "_save_config_unlocked", side_effect=OSError):
            self.assertEqual(self.client.post("/api/slots/locate", json=self.target).status_code, 500)
        self.assertEqual(self.engine.config["active_profile_id"], self.before)
        self.render.assert_not_called()
