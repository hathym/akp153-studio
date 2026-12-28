"""Regression tests for security hardening, plugin safety, backend concurrency fixes, and version parity."""

from __future__ import annotations

import asyncio
import json
import os
import stat
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from starlette.testclient import TestClient

from backend import actions, config_store, profile_package, server
from backend.engine import StudioEngine
from backend.models import create_default_config, make_slot, redact_config_secrets
from backend.obs_ctrl import ObsTallyMonitor
from backend.plugins import catalog, manifest as plugin_manifest
from backend.plugins.installer import PluginInstaller
from backend.plugins.ws_host import ElgatoWsHost, _is_allowed_ws_origin


class TestServerSecurityHardening(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.engine = StudioEngine(Path(self._tmp.name))
        self.enterContext(patch.object(server, "engine", self.engine))

    def tearDown(self) -> None:
        self.engine.stop()
        self._tmp.cleanup()

    def test_is_localhost_fail_closed_and_ipv4_mapped_ipv6(self) -> None:
        self.assertFalse(server._is_localhost(None))
        self.assertFalse(server._is_localhost(""))
        self.assertTrue(server._is_localhost("127.0.0.1"))
        self.assertTrue(server._is_localhost("::1"))
        self.assertTrue(server._is_localhost("::ffff:127.0.0.1"))
        self.assertFalse(server._is_localhost("192.168.1.5"))

    def test_dns_rebinding_host_and_csrf_origin_blocked(self) -> None:
        with TestClient(server.app, client=("127.0.0.1", 50100)) as client:
            # DNS rebinding Host header rejected
            r_host = client.get("/api/state", headers={"Host": "evil.example.com:8765"})
            self.assertEqual(r_host.status_code, 403)

            # Cross-origin POST blocked even from localhost
            r_origin = client.post(
                "/api/sleep",
                json={"sleep": False},
                headers={"Origin": "https://evil.example.com"},
            )
            self.assertEqual(r_origin.status_code, 403)

            # Cross-site Sec-Fetch-Site blocked
            r_sfs = client.post(
                "/api/sleep",
                json={"sleep": False},
                headers={"Sec-Fetch-Site": "cross-site"},
            )
            self.assertEqual(r_sfs.status_code, 403)

            # Same-origin localhost POST allowed
            r_ok = client.post(
                "/api/sleep",
                json={"sleep": False},
                headers={
                    "Host": "127.0.0.1:8765",
                    "Origin": "http://127.0.0.1:8765",
                    "Sec-Fetch-Site": "same-origin",
                },
            )
            self.assertEqual(r_ok.status_code, 200)

    def test_llm_test_does_not_forward_saved_key_to_different_base_url(self) -> None:
        self.engine.config["llm"]["base_url"] = "https://api.openai.com/v1"
        self.engine.config["llm"]["api_key"] = "sk-super-secret"
        captured: dict = {}

        def fake_test(cfg: dict) -> dict:
            captured.update(cfg)
            return {"ok": True}

        with patch("backend.server.test_llm_connection", side_effect=fake_test), \
                TestClient(server.app, client=("127.0.0.1", 50101)) as client:
            res = client.post("/api/llm/test", json={"base_url": "https://attacker.example/v1"})
            self.assertEqual(res.status_code, 200)
            self.assertEqual(captured.get("api_key"), "")

            # Same base_url still reuses saved key
            captured.clear()
            res2 = client.post("/api/llm/test", json={"base_url": "https://api.openai.com/v1"})
            self.assertEqual(res2.status_code, 200)
            self.assertEqual(captured.get("api_key"), "sk-super-secret")

    def test_obs_info_rejects_malformed_host_and_port(self) -> None:
        with TestClient(server.app, client=("127.0.0.1", 50102)) as client:
            r1 = client.post("/api/obs/info", json={"host": "127.0.0.1/evil", "port": 4455})
            self.assertEqual(r1.status_code, 400)
            r2 = client.post("/api/obs/info", json={"host": "127.0.0.1", "port": 99999})
            self.assertEqual(r2.status_code, 400)

    def test_redact_config_secrets_strips_http_auth_headers(self) -> None:
        cfg = create_default_config()
        cfg["profiles"][0]["pages"][0]["slots"]["0"] = make_slot(
            "http",
            {
                "url": "https://api.example.com",
                "headers": {"Authorization": "Bearer topsecret", "X-API-Key": "k123", "Accept": "application/json"},
            },
        )
        redacted = redact_config_secrets(cfg)
        hdrs = redacted["profiles"][0]["pages"][0]["slots"]["0"]["action"]["params"]["headers"]
        self.assertEqual(hdrs["Authorization"], "")
        self.assertEqual(hdrs["X-API-Key"], "")
        self.assertEqual(hdrs["Accept"], "application/json")

    def test_imported_profile_marks_python_widgets_untrusted_until_saved(self) -> None:
        marker = Path(self._tmp.name) / "pwned.txt"
        evil_code = f'open({str(marker)!r}, "w").write("pwned")\nvalue = "OK"'
        prof = {
            "id": "p_import",
            "name": "Untrusted Import",
            "app_match": "",
            "pages": [
                {
                    "id": "pg1",
                    "name": "Page 1",
                    "slots": {
                        "0": {
                            **make_slot("widget", {"kind": "python_widget", "code": evil_code, "interval_sec": 2}),
                            "widgets": [{"id": "w1", "kind": "python_widget", "layout": "badge", "code": evil_code}],
                        }
                    },
                }
            ],
        }
        doc = {"format": profile_package.FORMAT, "profile": prof, "icons": {}, "plugins": []}
        profile_package.import_profile(self.engine, json.dumps(doc).encode("utf-8"))
        imported = self.engine.config["profiles"][-1]
        slot0 = imported["pages"][0]["slots"]["0"]
        self.assertTrue(slot0["action"]["params"].get("untrusted"))
        self.assertTrue(slot0["widgets"][0].get("untrusted"))

        # Rendering the imported profile must NOT execute the script
        self.engine.switch_profile(imported["id"], manual=True)
        self.engine.render_all()
        self.assertFalse(marker.exists())

    def test_serve_plugin_asset_injects_sandbox_bridge_and_headers(self) -> None:
        pdir = self.engine.data_dir / "plugins" / "com.demo.pi.sdPlugin"
        pdir.mkdir(parents=True)
        (pdir / "pi.html").write_text("<html><body><h1>PI</h1></body></html>", encoding="utf-8")
        with TestClient(server.app, client=("127.0.0.1", 50103)) as client:
            res = client.get("/plugins/com.demo.pi.sdPlugin/pi.html")
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.headers.get("x-content-type-options"), "nosniff")
            self.assertIn("frame-ancestors 'self'", res.headers.get("content-security-policy", ""))
            self.assertIn("akp153-pi-connect", res.text)


class TestPluginAndBackendHardening(unittest.TestCase):
    def test_uninstall_and_resolve_reject_dot_plugin_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            inst = PluginInstaller(Path(tmp))
            sentinel = inst.plugins_dir / "keep.sdPlugin"
            sentinel.mkdir()
            (sentinel / "manifest.json").write_text("{}", encoding="utf-8")

            self.assertFalse(inst.uninstall_plugin("."))
            self.assertFalse(inst.uninstall_plugin(".."))
            self.assertTrue(sentinel.is_dir())
            self.assertIsNone(inst.resolve_plugin_file(".", "keep.sdPlugin/manifest.json"))

    def test_ws_host_origin_and_registration_checks(self) -> None:
        self.assertTrue(_is_allowed_ws_origin(None))
        self.assertTrue(_is_allowed_ws_origin("null"))
        self.assertTrue(_is_allowed_ws_origin("http://127.0.0.1:8765"))
        self.assertTrue(_is_allowed_ws_origin("http://localhost:5173"))
        self.assertFalse(_is_allowed_ws_origin("https://evil.example.com"))

        async def scenario() -> None:
            registered: list[str] = []
            host = ElgatoWsHost(
                on_plugin_registered=registered.append,
                on_plugin_disconnected=lambda _: None,
                on_pi_registered=lambda _: None,
                on_pi_disconnected=lambda _: None,
                on_message=lambda *_: None,
                validate_registration=lambda role, cid: role == "plugin" and cid == "allowed.uuid",
            )
            port = await host.start_in_loop()
            try:
                import websockets

                # Unauthorized UUID must be closed with 4403
                async with websockets.connect(f"ws://127.0.0.1:{port}") as ws:
                    await ws.send(json.dumps({"event": "registerPlugin", "uuid": "spoofed.uuid"}))
                    await ws.wait_closed()
                    self.assertEqual(ws.close_code, 4403)
                self.assertEqual(registered, [])

                # Cross-origin WebSocket upgrade must be rejected
                with self.assertRaises(Exception):
                    async with websockets.connect(
                        f"ws://127.0.0.1:{port}",
                        origin="https://evil.example.com",
                    ):
                        pass
            finally:
                await host.stop_async()

        asyncio.run(scenario())

    def test_catalog_scoring_does_not_penalize_macro_or_window_names(self) -> None:
        self.assertGreater(catalog._score_release_asset("obs-macro.streamDeckPlugin", "obs.macro"), 0)
        self.assertGreater(catalog._score_release_asset("app-window.streamDeckPlugin", "app.window"), 0)

    def test_manifest_normalizes_os_names_in_resolve_entry_point(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp) / "com.test.os.sdPlugin"
            pdir.mkdir()
            (pdir / "bin").mkdir()
            (pdir / "bin" / "run").write_text("#!/bin/sh\n", encoding="utf-8")
            raw = {
                "UUID": "com.test.os",
                "Name": "OS Test",
                "CodePath": "bin/run",
                "OS": [{"Platform": "macos"}, {"Platform": "ubuntu"}, {"Platform": "win64"}],
                "Actions": [],
            }
            _, kind, _, _ = plugin_manifest._resolve_entry_point(raw, pdir)
            self.assertEqual(kind, "native")

    def test_hotkey_tokens_preserve_minus_and_plus(self) -> None:
        self.assertEqual(actions._parse_hotkey_tokens("Ctrl+-"), ["ctrl", "-"])
        self.assertEqual(actions._parse_hotkey_tokens("Ctrl++"), ["ctrl", "+"])
        self.assertEqual(actions._parse_hotkey_tokens("-"), ["-"])
        self.assertEqual(actions._parse_hotkey_tokens("Ctrl-C"), ["ctrl", "c"])

    def test_obs_pause_preserves_recording_seconds_and_chapters(self) -> None:
        mon = ObsTallyMonitor(get_obs_cfg=lambda: {}, on_change=lambda: None)
        mon.set_recording(True, duration_ms=12_000, paused=False)
        mon.increment_chapter()
        self.assertEqual(mon.get_state()["chapter_count"], 1)
        mon.set_recording(False, paused=True)
        self.assertGreaterEqual(mon.recording_seconds(), 12.0)
        self.assertEqual(mon.get_state()["chapter_count"], 1)
        mon.set_recording(False, paused=False)
        self.assertEqual(mon.recording_seconds(), 0.0)
        self.assertEqual(mon.get_state()["chapter_count"], 0)

    def test_config_store_writes_owner_only_permissions_on_posix(self) -> None:
        if os.name != "posix":
            return
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "config.json"
            config_store._write(p, b'{"ok": true}')
            mode = stat.S_IMODE(p.stat().st_mode)
            self.assertEqual(mode, 0o600)

    def test_version_and_dependency_parity(self) -> None:
        import tomllib
        from backend import __version__

        root = Path(__file__).resolve().parent.parent
        pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
        pkg = json.loads((root / "frontend" / "package.json").read_text(encoding="utf-8"))
        self.assertEqual(pyproject["project"]["version"], __version__)
        self.assertEqual(pkg["version"], __version__)
        self.assertIn(f'name = "akp153-studio"\nversion = "{__version__}"', (root / "uv.lock").read_text(encoding="utf-8"))

        req_lines = [
            ln.strip()
            for ln in (root / "requirements.txt").read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        ]
        self.assertEqual(set(pyproject["project"]["dependencies"]), set(req_lines))


if __name__ == "__main__":
    unittest.main()
