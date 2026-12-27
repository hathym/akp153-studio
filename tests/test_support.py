"""Offline first-run, update, and diagnostic regressions."""

import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import httpx
from starlette.testclient import TestClient

from backend import server, support
from backend.engine import StudioEngine


class SupportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.engine = StudioEngine(self.root)
        self.enterContext(patch.object(server, "engine", self.engine))
        self.client = TestClient(server.app, client=("127.0.0.1", 50000))
        self.addCleanup(self.client.close)

    def test_bundled_assets_have_browser_compatible_types(self):
        html = self.client.get("/").text
        for ext, mime in (("js", "text/javascript"), ("css", "text/css")):
            url = re.search(r'"/static/assets/[^"]+\.' + ext + '"', html)[0].strip('"')
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["content-type"].split(";")[0], mime)

    def test_setup_fresh_and_existing_installations(self):
        prefs = self.client.get("/api/support").json()
        self.assertFalse(prefs["setup_complete"])
        self.assertFalse(prefs["automatic"])
        self.assertFalse(StudioEngine(self.root).support.status()["setup_complete"])
        response = self.client.patch("/api/support", json={"setup_complete": True, "automatic": True})
        self.assertEqual(response.status_code, 200)
        saved = StudioEngine(self.root).support.status()
        self.assertTrue(saved["setup_complete"])
        self.assertTrue(saved["automatic"])
        self.assertEqual(self.client.patch("/api/support", json={"automatic": "false"}).status_code, 400)
        self.assertEqual(self.client.patch("/api/support", json={"latest": "3.0.0"}).status_code, 400)
        self.engine.support.path.unlink()
        self.assertTrue(StudioEngine(self.root).support.status()["setup_complete"])

    @patch("backend.support.latest_version", return_value="1.10.0")
    def test_opt_in_and_daily_cache(self, latest):
        prefs = self.engine.support
        prefs.check()
        latest.assert_not_called()
        prefs.configure({"automatic": True})
        status = prefs.check()
        self.assertTrue(status["available"])
        self.assertEqual(status["url"], support.RELEASES + "1.10.0")
        prefs.check()
        restarted = support.StudioSupport(prefs.path, fresh=False)
        restarted.check()
        latest.assert_called_once()
        with patch("backend.support.time.time", return_value=status["checked_at"] + 86401):
            restarted.check()
        self.assertEqual(latest.call_count, 2)
        latest.return_value = "1.4.0"
        self.assertFalse(restarted.check(manual=True)["available"])

    @patch("backend.support.httpx.get")
    def test_only_stable_versions_from_fixed_source(self, get):
        response = get.return_value
        for data in ({"tag_name": "v2.0.0", "draft": True},
                     {"tag_name": "v2.0.0", "prerelease": True},
                     {"tag_name": "v1.6.0-beta"}, {"tag_name": "https://invalid.example"}):
            response.json.return_value = data
            with self.assertRaises(ValueError):
                support.latest_version()
        response.json.return_value = {"tag_name": "v2.0.0", "html_url": "https://invalid.example"}
        result = self.client.post("/api/support/updates?manual=1").json()
        self.assertEqual(result["url"], support.RELEASES + "2.0.0")
        self.assertEqual(get.call_args.args[0], support.LATEST)

    @patch("backend.support.latest_version", side_effect=httpx.ConnectError("private-network-name"))
    def test_offline_error_is_sanitized_and_throttled(self, latest):
        self.engine.support.configure({"automatic": True})
        result = self.client.post("/api/support/updates")
        self.assertEqual(result.status_code, 502)
        self.assertNotIn("private-network-name", result.text)
        self.client.post("/api/support/updates")
        latest.assert_called_once()
        self.assertFalse(self.engine.support.status()["checked_at"])

    def test_usb_guidance(self):
        device = dict(connected=False, asleep=False, available_devices=[])
        for error, platform, expected in (
            ("", "linux", "missing"), ("permission denied", "linux", "permissions"),
            ("WinError 5", "win32", "access"), ("WinError 32", "win32", "busy"),
            ("Input Monitoring permission", "darwin", "permissions"), ("scan error", "linux", "scan_failed"),
        ):
            self.assertEqual(support.usb_diagnosis({**device, "error": error}, platform), expected)
        self.assertEqual(support.usb_diagnosis({**device, "connected": True}, "linux"), "connected")

    def test_report_contains_only_summary_data(self):
        secret = "PRIVATE-CONTENT"
        self.engine.config["llm"]["api_key"] = secret
        self.engine.config["obs"]["password"] = secret
        self.engine.variables["demo"] = secret
        self.engine.add_log("error", secret)
        self.engine.device_status = Mock(return_value={
            "connected": False, "error": secret, "available_devices": [{"serial": secret}],
            "info": {"name": secret, "serial": secret, "protocol_version": 3},
        })
        self.engine.plugins.list_plugins_state = Mock(return_value={
            "plugins": [{"name": secret, "connected": False, "last_error": secret}],
            "runtime": {"node": {"available": True, "major": 22, "executable": secret}},
        })
        r = self.client.get("/api/diagnostics?download=1&rescan=1")
        self.assertEqual(r.status_code, 200)
        self.assertIn("attachment", r.headers["content-disposition"])
        self.engine.device_status.assert_called_once_with(refresh=True)
        self.assertNotIn(secret, r.text)
        self.assertNotIn(self.engine.config["companion_token"], r.text)
        self.assertEqual(r.json()["recent_errors"], 1)
        self.assertEqual(r.json()["plugins"]["errors"], 1)
        self.assertEqual(r.json()["usb"], "open_failed")

    def test_lan_cannot_manage_setup_or_export(self):
        remote = TestClient(server.app, client=("192.168.0.40", 50001))
        self.addCleanup(remote.close)
        headers = {"X-Companion-Token": self.engine.config["companion_token"]}
        for method, url in (("GET", "/api/support"), ("PATCH", "/api/support"),
                            ("POST", "/api/support/updates?manual=1"), ("GET", "/api/diagnostics?download=1")):
            self.assertEqual(remote.request(method, url, headers=headers).status_code, 403)
        state = json.loads(remote.get("/api/state", headers=headers).content)
        self.assertFalse(state["meta"]["local_admin"])
