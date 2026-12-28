"""Unit, end-to-end WebSocket protocol, SVG rendering, and security tests for the Elgato Plugin System."""

from __future__ import annotations

import asyncio
import base64
import io
import json
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path

from PIL import Image

from backend.engine import StudioEngine
from backend.models import make_slot
from backend.plugins.catalog import _is_allowed_download_url, _score_release_asset
from backend.plugins.installer import PluginInstaller
from backend.plugins.manifest import get_current_target_triples, load_plugin_manifest, resolve_plugin_asset
from backend.plugins.svg_render import decode_plugin_image, has_svg_renderer
from backend.renderer import render_tile


SAMPLE_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="144" height="144" viewBox="0 0 144 144">'
    '<rect width="144" height="144" rx="20" fill="#1e293b"/>'
    '<circle cx="72" cy="72" r="44" fill="#FF784F"/>'
    '<text x="72" y="80" font-size="28" fill="#ffffff" text-anchor="middle">OK</text>'
    "</svg>"
)


def _make_png_bytes(color: tuple[int, int, int] = (255, 120, 79)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGBA", (72, 72), (*color, 255)).save(buf, format="PNG")
    return buf.getvalue()


class TestPluginManifestAndInstaller(unittest.TestCase):
    def test_manifest_localization_and_extensionless_asset_resolution(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp) / "com.demo.counter.sdPlugin"
            (pdir / "imgs").mkdir(parents=True)
            (pdir / "bin").mkdir(parents=True)
            (pdir / "bin" / "plugin.js").write_text("console.log('hi');\n", encoding="utf-8")
            (pdir / "imgs" / "icon@2x.png").write_bytes(_make_png_bytes())
            (pdir / "imgs" / "state0.svg").write_text(SAMPLE_SVG, encoding="utf-8")

            manifest = {
                "UUID": "com.demo.counter",
                "Name": "Fallback Name",
                "Author": "Demo Author",
                "Version": "2.1.0",
                "Category": "Demo",
                "Icon": "imgs/icon",
                "CodePath": "bin/plugin.js",
                "Nodejs": {"Version": "20"},
                "OS": [{"Platform": "windows"}, {"Platform": "mac"}, {"Platform": "linux"}],
                "Actions": [
                    {
                        "UUID": "com.demo.counter.inc",
                        "Name": "Raw Inc",
                        "Controllers": ["Keypad"],
                        "States": [{"Image": "imgs/state0", "Title": "0"}],
                    }
                ],
            }
            (pdir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            (pdir / "en.json").write_text(
                json.dumps({
                    "Name": "Localized Counter",
                    "com.demo.counter.inc": {"Name": "Increment", "Tooltip": "Add 1"},
                }),
                encoding="utf-8",
            )

            parsed = load_plugin_manifest(pdir)
            self.assertEqual(parsed.uuid, "com.demo.counter")
            self.assertEqual(parsed.name, "Localized Counter")
            self.assertEqual(parsed.runtime_kind, "nodejs")
            self.assertEqual(parsed.nodejs_version, "20")
            self.assertEqual(len(parsed.actions), 1)
            self.assertEqual(parsed.actions[0].name, "Increment")
            self.assertEqual(parsed.actions[0].tooltip, "Add 1")

            resolved_icon = resolve_plugin_asset(pdir, "imgs/icon")
            self.assertIsNotNone(resolved_icon)
            self.assertEqual(resolved_icon.name, "icon@2x.png")  # type: ignore[union-attr]

            resolved_svg = resolve_plugin_asset(pdir, "imgs/state0")
            self.assertIsNotNone(resolved_svg)
            self.assertEqual(resolved_svg.name, "state0.svg")  # type: ignore[union-attr]

            # Directory traversal rejected
            self.assertIsNone(resolve_plugin_asset(pdir, "../../secret.txt"))

    def test_installer_zip_slip_rejection_and_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inst = PluginInstaller(root)

            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                zf.writestr("../escaped.txt", b"evil")
                zf.writestr(
                    "com.test.safe.sdPlugin/manifest.json",
                    json.dumps({
                        "UUID": "com.test.safe",
                        "Name": "Safe Plugin",
                        "Version": "1.0.0",
                        "CodePath": "main.py",
                        "Actions": [{"UUID": "com.test.safe.act", "Name": "Act"}],
                    }),
                )
                zf.writestr("com.test.safe.sdPlugin/main.py", "print('ok')\n")

            manifest = inst.import_archive("safe.streamDeckPlugin", buf.getvalue())
            self.assertEqual(manifest.plugin_id, "com.test.safe.sdPlugin")
            self.assertFalse((root / "escaped.txt").exists())
            self.assertIsNone(inst.resolve_plugin_file(manifest.plugin_id, "../../escaped.txt"))
            self.assertIsNotNone(inst.resolve_plugin_file(manifest.plugin_id, "manifest.json"))

            # Global settings persist independently
            inst.set_global_settings("com.test.safe", {"token": "secret-123"})
            self.assertEqual(inst.get_global_settings("com.test.safe")["token"], "secret-123")

            self.assertTrue(inst.uninstall_plugin(manifest.plugin_id))
            self.assertEqual(inst.discover_installed(), [])

    def test_installer_rejects_archive_without_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            inst = PluginInstaller(Path(tmp))
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                zf.writestr("readme.txt", b"not a plugin")
            with self.assertRaises(ValueError):
                inst.import_archive("bad.streamDeckPlugin", buf.getvalue())

    def test_installer_reports_clear_error_for_elgato_marketplace_drm_archive(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            inst = PluginInstaller(Path(tmp))
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                zf.writestr("com.drm.demo.sdPlugin/manifest.json", b"ELGATO\x01\x00\xf0\x13\x00\x00encrypted")
            with self.assertRaises(ValueError) as ctx:
                inst.import_archive("drm.streamDeckPlugin", buf.getvalue())
            self.assertIn("DRM-encrypted", str(ctx.exception))

    def test_openaction_codepaths_target_triple_and_platform_patch_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp) / "me.demo.oa.sdPlugin"
            pdir.mkdir(parents=True)
            triple = get_current_target_triples()[0]
            target_bin = f"plugin-{triple}.exe" if sys.platform == "win32" else f"plugin-{triple}"
            (pdir / target_bin).write_bytes(b"binary")
            (pdir / "fallback.exe").write_bytes(b"fallback")

            (pdir / "manifest.json").write_text(
                json.dumps({
                    "Name": "OA Base",
                    "Version": "1.0.0",
                    "CodePaths": {triple: target_bin},
                    "CodePath": "fallback.exe",
                    "OS": [{"Platform": "windows"}, {"Platform": "mac"}, {"Platform": "linux"}],
                    "Actions": [{"UUID": "me.demo.oa.act", "Name": "Act"}],
                }),
                encoding="utf-8",
            )
            os_name = "windows" if sys.platform == "win32" else ("mac" if sys.platform == "darwin" else "linux")
            (pdir / f"manifest.{os_name}.json").write_text(
                json.dumps({"Name": "OA Patched"}),
                encoding="utf-8",
            )

            parsed = load_plugin_manifest(pdir)
            self.assertEqual(parsed.name, "OA Patched")
            self.assertEqual(parsed.uuid, "me.demo.oa")
            self.assertEqual(parsed.code_path, target_bin)
            self.assertEqual(parsed.runtime_kind, "native")

    def test_openaction_catalog_asset_scoring_and_download_host_security(self) -> None:
        self.assertTrue(_is_allowed_download_url("https://github.com/OpenActionPlugins/counter/releases/download/v1.0.1/me.amankhanna.oacounter.zip"))
        self.assertTrue(_is_allowed_download_url("https://objects.githubusercontent.com/some/asset.zip"))
        self.assertFalse(_is_allowed_download_url("http://github.com/insecure.zip"))
        self.assertFalse(_is_allowed_download_url("https://evil.example.com/plugin.streamDeckPlugin"))

        self.assertGreater(
            _score_release_asset("com.demo.test.streamDeckPlugin", "com.demo.test"),
            _score_release_asset("random.zip", "com.demo.test"),
        )
        self.assertLess(_score_release_asset("checksums.sha256", "com.demo.test"), 0)


class TestPluginSvgAndRenderer(unittest.TestCase):
    def test_decode_svg_and_png_data_uris_and_render_badges(self) -> None:
        png_b64 = base64.b64encode(_make_png_bytes((34, 197, 94))).decode("ascii")
        png_img = decode_plugin_image(f"data:image/png;base64,{png_b64}", size=190)
        self.assertIsNotNone(png_img)
        self.assertEqual(png_img.size, (190, 190))  # type: ignore[union-attr]

        if has_svg_renderer():
            svg_b64 = base64.b64encode(SAMPLE_SVG.encode("utf-8")).decode("ascii")
            svg_img = decode_plugin_image(f"data:image/svg+xml;base64,{svg_b64}", size=190)
            self.assertIsNotNone(svg_img)
            self.assertEqual(svg_img.size, (190, 190))  # type: ignore[union-attr]

            # Raw SVG string also supported
            svg_raw = decode_plugin_image(SAMPLE_SVG, size=190)
            self.assertIsNotNone(svg_raw)

        # Render with plugin_visual + alert & ok badges
        tile_ok = render_tile(
            {"title": "Fallback", "bg": "#111827", "accent": "#38bdf8"},
            size=95,
            plugin_visual={
                "image": png_img,
                "title": "COUNT\n42",
                "show_title": True,
                "title_alignment": "bottom",
                "title_color": "#ffffff",
                "badge": "ok",
            },
        )
        self.assertEqual(tile_ok.size, (95, 95))

        tile_alert = render_tile(
            {"title": "Fallback", "bg": "#111827", "accent": "#38bdf8"},
            size=95,
            plugin_visual={
                "image": png_img,
                "title": "ERR",
                "show_title": True,
                "title_alignment": "top",
                "title_color": "#ffdd00",
                "badge": "alert",
            },
        )
        self.assertEqual(tile_alert.size, (95, 95))
        self.assertNotEqual(tile_ok.tobytes(), tile_alert.tobytes())


class TestElgatoWebSocketProtocolEndToEnd(unittest.TestCase):
    def test_real_plugin_subprocess_ws_lifecycle_and_pi_relay(self) -> None:
        """Spawn a real mock Python Elgato plugin, verify WS registration, keyDown/keyUp, setTitle/setImage/settings & PI relay."""
        import websockets.sync.client as ws_sync

        mock_plugin_code = r'''
import base64, json, sys, websockets.sync.client as ws_client

args = sys.argv[1:]
port = uuid = reg_ev = None
for i in range(0, len(args), 2):
    if args[i] == "-port":
        port = args[i + 1]
    elif args[i] == "-pluginUUID":
        uuid = args[i + 1]
    elif args[i] == "-registerEvent":
        reg_ev = args[i + 1]

svg = '<svg xmlns="http://www.w3.org/2000/svg" width="144" height="144"><rect width="144" height="144" fill="#22c55e"/></svg>'
svg_uri = "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")

with ws_client.connect(f"ws://127.0.0.1:{port}") as ws:
    ws.send(json.dumps({"event": reg_ev, "uuid": uuid}))
    count = 0
    for raw in ws:
        msg = json.loads(raw)
        ev = msg.get("event")
        ctx = msg.get("context")
        act = msg.get("action")
        if ev == "willAppear":
            ws.send(json.dumps({"event": "setTitle", "context": ctx, "payload": {"title": "READY"}}))
        elif ev == "keyDown":
            count += 1
            ws.send(json.dumps({"event": "setTitle", "context": ctx, "payload": {"title": f"HIT {count}"}}))
            ws.send(json.dumps({"event": "setImage", "context": ctx, "payload": {"image": svg_uri}}))
            ws.send(json.dumps({"event": "setSettings", "context": ctx, "payload": {"hits": count}}))
            ws.send(json.dumps({"event": "setGlobalSettings", "context": uuid, "payload": {"total": count}}))
            ws.send(json.dumps({"event": "showOk", "context": ctx}))
        elif ev == "sendToPlugin":
            ws.send(json.dumps({
                "event": "sendToPropertyInspector",
                "action": act,
                "context": ctx,
                "payload": {"echo": msg.get("payload", {}).get("ping")},
            }))
'''

        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "data"
            engine = StudioEngine(data_dir)

            # Build and import mock .streamDeckPlugin archive
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                zf.writestr(
                    "com.mock.live.sdPlugin/manifest.json",
                    json.dumps({
                        "UUID": "com.mock.live",
                        "Name": "Mock Live Plugin",
                        "Version": "1.0.0",
                        "CodePath": "plugin.py",
                        "OS": [{"Platform": "windows"}, {"Platform": "mac"}, {"Platform": "linux"}],
                        "Actions": [
                            {
                                "UUID": "com.mock.live.btn",
                                "Name": "Live Button",
                                "Controllers": ["Keypad"],
                                "States": [{"Image": "", "Title": "INIT"}],
                            }
                        ],
                    }),
                )
                zf.writestr("com.mock.live.sdPlugin/plugin.py", mock_plugin_code)

            plugin_state = engine.plugins.import_archive("mock.streamDeckPlugin", buf.getvalue())
            self.assertEqual(plugin_state["id"], "com.mock.live.sdPlugin")

            # Run a background asyncio loop for the loopback Elgato WS host
            loop = asyncio.new_event_loop()
            loop_thread = threading.Thread(target=loop.run_forever, daemon=True)
            loop_thread.start()
            try:
                engine.attach_loop(loop)
                port = engine.plugins.start(loop)
                self.assertGreater(port, 0)

                # Assign plugin action to slot 0 -> triggers lazy spawn + willAppear
                slot_cfg = make_slot(
                    "elgato_plugin",
                    {
                        "plugin_id": "com.mock.live.sdPlugin",
                        "action_uuid": "com.mock.live.btn",
                        "context_id": "ctx_live_001",
                        "state": 0,
                        "settings": {},
                        "use_plugin_visuals": True,
                    },
                    title="Live",
                )
                engine.update_slot(0, slot_cfg)

                # Wait for plugin subprocess to connect & setTitle("READY")
                deadline = time.monotonic() + 8.0
                while time.monotonic() < deadline:
                    vis = engine.plugins.get_tile_visual(slot_cfg)
                    if vis and vis.get("title") == "READY":
                        break
                    time.sleep(0.05)

                vis = engine.plugins.get_tile_visual(slot_cfg)
                self.assertIsNotNone(vis)
                self.assertEqual(vis["title"], "READY")  # type: ignore[index]

                # Trigger keyDown & keyUp -> expect HIT 1, dynamic SVG image, persisted settings & global settings
                self.assertTrue(engine.plugins.handle_key_event(0, slot_cfg, is_down=True))
                self.assertTrue(engine.plugins.handle_key_event(0, slot_cfg, is_down=False))

                deadline = time.monotonic() + 5.0
                while time.monotonic() < deadline:
                    vis = engine.plugins.get_tile_visual(slot_cfg)
                    if (
                        vis
                        and vis.get("title") == "HIT 1"
                        and vis.get("badge") == "ok"
                        and engine.plugins.installer.get_global_settings("com.mock.live").get("total") == 1
                    ):
                        break
                    time.sleep(0.05)

                vis = engine.plugins.get_tile_visual(slot_cfg)
                self.assertEqual(vis["title"], "HIT 1")  # type: ignore[index]
                self.assertEqual(vis["badge"], "ok")  # type: ignore[index]
                if has_svg_renderer():
                    self.assertIsNotNone(vis["image"])  # type: ignore[index]

                # Persisted action settings & isolated global settings
                saved_slot = engine.get_active_slots_dict()["0"]
                self.assertEqual(saved_slot["action"]["params"]["settings"].get("hits"), 1)
                self.assertEqual(engine.plugins.installer.get_global_settings("com.mock.live").get("total"), 1)

                # Property Inspector WebSocket handshake + sendToPlugin -> sendToPropertyInspector roundtrip
                with ws_sync.connect(f"ws://127.0.0.1:{port}") as pi_ws:
                    pi_ws.send(json.dumps({"event": "registerPropertyInspector", "uuid": "ctx_live_001"}))
                    # Receive initial didReceiveSettings & didReceiveGlobalSettings
                    got_settings = False
                    for _ in range(4):
                        raw = pi_ws.recv(timeout=2.0)
                        ev = json.loads(raw)
                        if ev.get("event") == "didReceiveSettings":
                            self.assertEqual(ev["payload"]["settings"].get("hits"), 1)
                            got_settings = True
                            break
                    self.assertTrue(got_settings)

                    pi_ws.send(
                        json.dumps({
                            "event": "sendToPlugin",
                            "action": "com.mock.live.btn",
                            "context": "ctx_live_001",
                            "payload": {"ping": "pong42"},
                        })
                    )
                    echoed = None
                    for _ in range(5):
                        ev = json.loads(pi_ws.recv(timeout=2.0))
                        if ev.get("event") == "sendToPropertyInspector":
                            echoed = ev["payload"].get("echo")
                            break
                    self.assertEqual(echoed, "pong42")
            finally:
                engine.stop()
                loop.call_soon_threadsafe(loop.stop)
                loop_thread.join(timeout=3.0)
                loop.close()


class TestPluginSecurityOverLan(unittest.TestCase):
    def test_lan_clients_blocked_from_plugin_admin_and_ws_port_redacted(self) -> None:
        from unittest.mock import patch
        from starlette.testclient import TestClient
        import backend.server as srv
        from backend.engine import StudioEngine

        with tempfile.TemporaryDirectory() as tmp:
            iso_engine = StudioEngine(Path(tmp))
            token = str(iso_engine.config.get("companion_token") or "")
            self.assertTrue(token)
            try:
                with patch.object(srv, "engine", iso_engine):
                    with TestClient(srv.app, client=("127.0.0.1", 50010)) as local_client:
                        r_local = local_client.get("/api/plugins")
                        self.assertEqual(r_local.status_code, 200)
                        local_rt = r_local.json()["runtime"]
                        self.assertGreater(local_rt["ws_port"], 0)

                    with TestClient(srv.app, client=("192.168.1.44", 50011)) as lan_client:
                        hdrs = {"X-Companion-Token": token}
                        # LAN state must redact plugin ws_port to 0
                        r_state = lan_client.get("/api/state", headers=hdrs)
                        self.assertEqual(r_state.status_code, 200)
                        self.assertEqual(r_state.json()["plugins_state"]["runtime"]["ws_port"], 0)

                        # All plugin management and static plugin routes must be 403 over LAN
                        self.assertEqual(lan_client.get("/api/plugins", headers=hdrs).status_code, 403)
                        self.assertEqual(lan_client.get("/api/plugins/scan-external", headers=hdrs).status_code, 403)
                        self.assertEqual(lan_client.get("/api/plugins/catalog", headers=hdrs).status_code, 403)
                        self.assertEqual(lan_client.post("/api/plugins/catalog/install", headers=hdrs, json={"id": "x"}).status_code, 403)
                        self.assertEqual(lan_client.get("/plugins/fake.sdPlugin/manifest.json", headers=hdrs).status_code, 403)
            finally:
                iso_engine.stop()


if __name__ == "__main__":
    unittest.main()
