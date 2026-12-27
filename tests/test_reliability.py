"""Recovery and editing tests using isolated decks without USB hardware."""

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from starlette.testclient import TestClient

from backend import config_store, server
from backend.engine import StudioEngine
from backend.models import make_slot


class ReliabilityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.engine = StudioEngine(Path(tmp.name))
        self.path = self.engine.config_path
        self.engine.plugins = Mock()
        self.engine.render_all = Mock()
        self.engine.render_slot = Mock()
        self.engine.get_full_state = Mock(return_value={})
        override = patch.object(server, "engine", self.engine)
        override.start()
        self.addCleanup(override.stop)
        self.client = TestClient(server.app, client=("127.0.0.1", 50000))
        self.addCleanup(self.client.close)

    def test_bad_config_preserved_and_latest_valid_backup_recovered(self):
        for value in (41, 42, 43):
            self.engine.set_brightness(value)
        config_store.backups(self.path)[0].write_bytes(b"{}")
        self.path.write_bytes(b"{broken")
        cfg, notice = config_store.load(self.path)
        self.assertIn("Restored", notice)
        self.assertEqual(cfg["brightness"], 41)
        self.assertEqual(json.loads(self.path.read_bytes()), cfg)
        self.assertEqual(next(self.path.parent.glob("config-invalid-*")).read_bytes(), b"{broken")

    def test_corruption_while_open_does_not_rotate_out_good_backups(self):
        self.engine.set_brightness(44)
        good = config_store.backups(self.path)
        self.path.write_bytes(b"broken")
        self.engine.set_brightness(45)
        self.assertEqual(config_store.backups(self.path), good)
        self.assertEqual(next(self.path.parent.glob("config-invalid-*")).read_bytes(), b"broken")

    def test_no_backup_preserves_original(self):
        self.path.write_bytes(b"{}")
        cfg, notice = config_store.load(self.path)
        self.assertTrue(cfg["profiles"])
        self.assertIn("defaults", notice)
        self.assertEqual(next(self.path.parent.glob("config-invalid-*")).read_bytes(), b"{}")

    def test_rotation_restore_and_import_backup(self):
        for value in range(10, 18):
            self.engine.set_brightness(value)
        url = "/api/config/backups"
        names = self.client.get(url).json()["backups"]
        self.assertEqual(len(names), 5)
        self.assertEqual(self.client.post(url + "/" + names[-1]).status_code, 200)
        self.assertEqual(self.engine.config["brightness"], 12)
        latest = config_store.backups(self.path)[0]
        self.assertEqual(json.loads(latest.read_bytes())["brightness"], 17)
        self.assertEqual(self.client.post(url + "/unknown").status_code, 400)
        candidate = copy.deepcopy(self.engine.config)
        candidate["brightness"] = 60
        self.assertEqual(self.client.post("/api/config/import", json=candidate).status_code, 200)
        self.assertEqual(json.loads(config_store.backups(self.path)[0].read_bytes())["brightness"], 12)

    def test_invalid_import_never_replaces_deck(self):
        before = self.path.read_bytes()
        bad = make_slot("folder", {})
        bad["folder_slots"] = {"3": {"action": []}}
        for doc in (None, {}, [], {"profiles": []}, {"profiles": [{"pages": []}]},
                    {"profiles": [{"pages": [{"slots": {"0": bad}}]}]},
                    {**self.engine.config, "brightness": "bad"},
                    {**self.engine.config, "profiles": self.engine.config["profiles"] * 2}):
            with self.subTest(doc_type=type(doc)):
                self.assertEqual(self.client.post("/api/config/import", json=doc).status_code, 400)
                self.assertEqual(self.path.read_bytes(), before)
                self.assertEqual(self.engine.config, json.loads(before))
        self.assertFalse(config_store.backups(self.path))

    def test_failed_write_leaves_memory_and_disk_unchanged(self):
        before = self.path.read_bytes()
        with patch.object(config_store, "save", side_effect=OSError("disk full")):
            res = self.client.post("/api/config/import", json={**self.engine.config, "brightness": 20})
            self.assertEqual(res.status_code, 500)
            res = self.client.put("/api/slots/0", json=make_slot("none", {}))
            self.assertEqual(res.status_code, 500)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.engine.config, json.loads(before))

    def test_edits_bound_to_profile_page_and_folder(self):
        target = dict(profile=self.engine.get_active_profile()["id"],
                      page=self.engine.get_active_page()["id"], folders=[])
        slot = make_slot("none", {}, title="New")
        before = self.path.read_bytes()
        for change in (dict(profile="other"), dict(page="other"), dict(folders=[1, 2])):
            res = self.client.put("/api/slots/0", json={"slot": slot, "target": {**target, **change}})
            self.assertEqual(res.status_code, 409)
            self.assertEqual(self.path.read_bytes(), before)
        res = self.client.put("/api/slots/0", json={"slot": slot, "target": target})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.engine.get_active_slots_dict()["0"], slot)

    def test_backups_are_local_only(self):
        remote = TestClient(server.app, client=("192.168.1.12", 50001))
        self.addCleanup(remote.close)
        headers = {"X-Companion-Token": self.engine.config["companion_token"]}
        self.assertEqual(remote.get("/api/config/backups", headers=headers).status_code, 403)
        self.assertEqual(remote.post("/api/config/backups/name", headers=headers).status_code, 403)
