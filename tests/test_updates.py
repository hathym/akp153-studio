"""Offline OpenAction update checks with real archives and isolated installations."""

import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

from starlette.testclient import TestClient

from backend import server
from backend.plugins.manager import PluginManager
from backend.plugins.updates import check_update, version_key


def archive(version, uuid="org.example.timer", content="example", entry=True):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("org.example.timer.sdPlugin/manifest.json", json.dumps({
            "UUID": uuid, "Name": "Timer", "Version": version, "CodePath": "main.js",
            "Actions": [{"UUID": "org.example.timer.start", "Name": "Start"}],
        }))
        if entry:
            zf.writestr("org.example.timer.sdPlugin/main.js", content)
    return "timer.streamDeckPlugin", buf.getvalue()


class UpdateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.manager = PluginManager(Mock(), Path(tmp.name))
        self.pid = "org.example.timer.sdPlugin"
        self.manager.import_archive(*archive("1.2.0", content="old"))
        self.file = self.manager.manifests[self.pid].plugin_dir / "main.js"
        self.manager.installer.set_prefs(self.pid, auto_start=True, enabled=False)
        self.manager.installer.set_global_settings("org.example.timer", {"example": 3})
        self.catalog = self.enterContext(patch("backend.plugins.updates.fetch_openaction_catalog",
                                               return_value={"org.example.timer": {}}))
        self.download = self.enterContext(patch("backend.plugins.updates.download_openaction_plugin",
                                                return_value=archive("1.10.0", content="new")))

    def test_numeric_comparison(self):
        self.assertEqual(version_key("v1.2"), version_key("1.2.0.0"))
        self.assertLess(version_key("1.2.9"), version_key("1.2.10+linux"))
        with self.assertRaises(ValueError):
            version_key("1.3.0-beta")

    def test_check_does_not_install_and_apply_preserves_settings(self):
        result = check_update(self.manager, self.pid)
        self.assertTrue(result["available"])
        self.assertEqual(self.file.read_text(), "old")
        before = self.manager.installer.get_prefs(self.pid)
        check_update(self.manager, self.pid, digest=result["digest"])
        self.assertEqual(self.file.read_text(), "new")
        self.assertEqual(self.manager.manifests[self.pid].version, "1.10.0")
        self.assertEqual(before, self.manager.installer.get_prefs(self.pid))
        self.assertEqual(self.manager.installer.get_global_settings("org.example.timer"), {"example": 3})
        self.assertFalse(list(self.manager.data_dir.glob("update-*")))

    def test_download_change_and_identity_mismatch(self):
        result = check_update(self.manager, self.pid)
        self.download.return_value = archive("1.10.0", content="changed")
        with self.assertRaisesRegex(ValueError, "download changed"):
            check_update(self.manager, self.pid, digest=result["digest"])
        self.download.return_value = archive("1.10", uuid="other")
        with self.assertRaisesRegex(ValueError, "differs"):
            check_update(self.manager, self.pid)
        self.download.return_value = archive("2", entry=False)
        with self.assertRaisesRegex(ValueError, "compatible"):
            check_update(self.manager, self.pid)
        self.assertEqual(self.file.read_text(), "old")

    def test_no_downgrade(self):
        self.download.return_value = archive("1.1")
        result = check_update(self.manager, self.pid)
        self.assertFalse(result["available"])
        with self.assertRaisesRegex(ValueError, "newer"):
            check_update(self.manager, self.pid, digest=result["digest"])
        self.assertEqual(self.file.read_text(), "old")

    def test_rollback_restarts_previous_plugin(self):
        digest = check_update(self.manager, self.pid)["digest"]
        self.manager.processes[self.pid].pid = 42
        with patch.object(self.manager, "ensure_plugin_running") as restart, patch(
            "backend.plugins.updates.load_plugin_manifest", side_effect=ValueError("broken manifest")
        ):
            with self.assertRaisesRegex(ValueError, "broken manifest"):
                check_update(self.manager, self.pid, digest=digest)
            restart.assert_called_once_with(self.pid)
        self.assertEqual(self.file.read_text(), "old")
        self.assertEqual(self.manager.manifests[self.pid].version, "1.2.0")
        self.assertNotIn(self.pid, self.manager._updating)

    def test_update_routes_require_local_confirmation(self):
        self.enterContext(patch.object(server.engine, "plugins", self.manager))
        local = TestClient(server.app, client=("127.0.0.1", 50000))
        remote = TestClient(server.app, client=("192.168.1.23", 50001))
        self.addCleanup(local.close)
        self.addCleanup(remote.close)
        url = "/api/plugins/updates/"
        body = {"id": self.pid}
        for action in ("apply", "check"):
            r = remote.post(url + action, json=body, headers={"X-Companion-Token": server.engine.config["companion_token"]})
            self.assertEqual(r.status_code, 403)
        self.assertEqual(local.post(url + "apply", json=body).status_code, 400)
        check = local.post(url + "check", json=body)
        self.assertEqual(check.status_code, 200, check.text)
        body["digest"] = check.json()["digest"]
        self.assertEqual(local.post(url + "apply", json=body).status_code, 200)
        self.assertEqual(self.file.read_text(), "new")
