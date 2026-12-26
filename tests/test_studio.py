"""Unit and security tests for AKP153 Studio backend."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from backend.icon_packs import IconPackManager
from backend.llm_ctrl import _effective_max_tokens, _extract_json_block, _strip_think_tags
from backend.models import create_default_config, ensure_valid_config, redact_config_secrets


class TestModelsAndRedaction(unittest.TestCase):
    def test_default_config_has_token_and_profiles(self) -> None:
        cfg = create_default_config()
        self.assertTrue(cfg["companion_token"])
        self.assertGreaterEqual(len(cfg["profiles"]), 1)
        self.assertIn("llm", cfg)
        self.assertIn("obs", cfg)

    def test_ensure_valid_config_backfills_missing_fields(self) -> None:
        cfg = ensure_valid_config({"profiles": [{"name": "Test"}]})
        self.assertTrue(cfg["companion_token"])
        self.assertEqual(cfg["llm"]["base_url"], "https://api.openai.com/v1")
        self.assertEqual(cfg["obs"]["port"], 4455)
        self.assertEqual(cfg["active_profile_id"], cfg["profiles"][0]["id"])

    def test_redact_config_secrets_strips_sensitive_fields(self) -> None:
        cfg = create_default_config()
        cfg["llm"]["api_key"] = "sk-test-secret-123"
        cfg["obs"]["password"] = "obs-secret-456"
        cfg["companion_token"] = "tok-secret-789"

        redacted = redact_config_secrets(cfg)
        self.assertEqual(redacted["llm"]["api_key"], "")
        self.assertEqual(redacted["obs"]["password"], "")
        self.assertEqual(redacted["companion_token"], "")
        # Original dict must not be mutated
        self.assertEqual(cfg["llm"]["api_key"], "sk-test-secret-123")
        self.assertEqual(cfg["obs"]["password"], "obs-secret-456")


class TestLlmHelpers(unittest.TestCase):
    def test_strip_think_tags(self) -> None:
        raw = "<think>internal reasoning</think>\n{\"ok\": true}"
        self.assertEqual(_strip_think_tags(raw), '{"ok": true}')
        self.assertEqual(_strip_think_tags("<think>unclosed reasoning"), "")

    def test_extract_json_block_handles_fences_and_trailing_text(self) -> None:
        raw = "<think>plan</think>\n```json\n{\"name\": \"Deck\", \"slots\": {}}\n```\nHope this helps!"
        parsed = _extract_json_block(raw)
        self.assertEqual(parsed, {"name": "Deck", "slots": {}})

    def test_extract_json_block_rejects_empty(self) -> None:
        with self.assertRaises(ValueError):
            _extract_json_block("")

    def test_effective_max_tokens_respects_floor_and_cap(self) -> None:
        self.assertEqual(_effective_max_tokens({"max_tokens": 1024}, floor=8192), 8192)
        self.assertEqual(_effective_max_tokens({"max_tokens": 60000}, floor=8192, cap=16384), 16384)
        self.assertEqual(_effective_max_tokens({"max_tokens": 12000}, floor=4096, cap=16384), 12000)


class TestIconPackSecurity(unittest.TestCase):
    def test_zip_slip_members_are_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            packs_dir = root / "packs"
            mgr = IconPackManager(packs_dir)

            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                zf.writestr("../escaped.png", b"evil")
                zf.writestr("icons/good.png", b"\x89PNG\r\n\x1a\nfake")

            pack = mgr.import_zip("sample.sdIconPack", buf.getvalue())
            self.assertFalse((root / "escaped.png").exists())
            self.assertEqual(pack["count"], 1)
            self.assertIsNone(mgr.resolve_pack_file(pack["id"], "../../escaped.png"))
            self.assertIsNotNone(mgr.resolve_pack_file(pack["id"], "good.png"))


class TestLanSecurityMiddleware(unittest.TestCase):
    def test_lan_security_blocks_unauthenticated_and_admin_routes(self) -> None:
        from starlette.testclient import TestClient
        import backend.server as srv

        orig_llm = dict(srv.engine.config.get("llm") or {})
        orig_obs = dict(srv.engine.config.get("obs") or {})
        token = str(srv.engine.config.get("companion_token") or "")
        self.assertTrue(token)

        srv.engine.config["llm"]["api_key"] = "sk-unit-test-secret"
        srv.engine.config["obs"]["password"] = "obs-unit-test-secret"
        try:
            # 1. Localhost: export must redact secrets by default
            with TestClient(srv.app, client=("127.0.0.1", 50000)) as local_client:
                exp = local_client.get("/api/config/export")
                self.assertEqual(exp.status_code, 200)
                exp_cfg = exp.json()
                self.assertEqual(exp_cfg["llm"]["api_key"], "")
                self.assertEqual(exp_cfg["obs"]["password"], "")
                self.assertEqual(exp_cfg["companion_token"], "")

            # 2. Remote LAN client without token -> 403
            with TestClient(srv.app, client=("192.168.1.99", 50001)) as lan_client:
                r_no_tok = lan_client.get("/api/state")
                self.assertEqual(r_no_tok.status_code, 403)

                # 3. Remote LAN client with valid token -> allowed on /api/state (redacted!)
                r_state = lan_client.get("/api/state", headers={"X-Companion-Token": token})
                self.assertEqual(r_state.status_code, 200)
                st_cfg = r_state.json()["config"]
                self.assertEqual(st_cfg["llm"]["api_key"], "")
                self.assertEqual(st_cfg["obs"]["password"], "")
                self.assertEqual(st_cfg["companion_token"], "")

                # 4. Remote LAN client with valid token -> BLOCKED on RCE/admin endpoints
                for method, path, body in [
                    ("PUT", "/api/slots/0", {"action": {"type": "shell", "params": {"command": "calc"}}}),
                    ("PATCH", "/api/settings", {"auto_switch": False}),
                    ("POST", "/api/config/import", {}),
                    ("GET", "/api/config/export", None),
                    ("POST", "/api/llm/generate-profile", {"description": "test"}),
                ]:
                    res = lan_client.request(
                        method,
                        path,
                        json=body,
                        headers={"X-Companion-Token": token},
                    )
                    self.assertEqual(res.status_code, 403, f"Expected 403 for LAN {method} {path}")
        finally:
            srv.engine.config["llm"] = orig_llm
            srv.engine.config["obs"] = orig_obs


class TestObsChapterAndMuteTally(unittest.TestCase):
    def test_create_chapter_and_counter_reset_on_record_stop(self) -> None:
        from unittest.mock import patch
        from backend.obs_ctrl import ObsTallyMonitor, execute_obs_action

        calls: list[list[tuple[str, dict]]] = []
        monitor = ObsTallyMonitor(get_obs_cfg=lambda: {}, on_change=lambda: None)

        def fake_run(_cfg, reqs):
            calls.append(reqs)
            rtype = reqs[0][0]
            if rtype == "CreateRecordChapter":
                return [{}]
            if rtype == "ToggleRecord":
                return [{"outputActive": False}]
            return [{}]

        with patch("backend.obs_ctrl.run_obs_requests", side_effect=fake_run):
            msg1 = execute_obs_action({}, {"command": "create_chapter", "chapter_name": ""}, tally_monitor=monitor)
            self.assertEqual(calls[0], [("CreateRecordChapter", {})])
            self.assertIn("#1", msg1)
            self.assertEqual(monitor.get_state()["chapter_count"], 1)

            msg2 = execute_obs_action(
                {}, {"command": "create_chapter", "chapter_name": "Highlight {n}"}, tally_monitor=monitor
            )
            self.assertEqual(calls[1], [("CreateRecordChapter", {"chapterName": "Highlight 2"})])
            self.assertIn("Highlight 2", msg2)
            self.assertEqual(monitor.get_state()["chapter_count"], 2)

            execute_obs_action({}, {"command": "toggle_record"}, tally_monitor=monitor)
            self.assertEqual(monitor.get_state()["chapter_count"], 0)

    def test_toggle_mute_updates_tally_and_renderer(self) -> None:
        from unittest.mock import patch
        from backend.engine import StudioEngine
        from backend.obs_ctrl import execute_obs_action
        from backend.renderer import render_tile

        with tempfile.TemporaryDirectory() as tmp:
            eng = StudioEngine(Path(tmp))
            mute_action = {"type": "obs", "params": {"command": "toggle_mute", "input": "Mic/Aux"}}
            chapter_action = {"type": "obs", "params": {"command": "create_chapter", "chapter_name": ""}}

            self.assertIsNone(eng._obs_tally_for_action(mute_action))
            self.assertIsNone(eng._obs_tally_for_action(chapter_action))

            with patch("backend.obs_ctrl.run_obs_requests", return_value=[{"inputMuted": True}]):
                res_m = execute_obs_action({}, mute_action["params"], tally_monitor=eng.obs_tally)
            self.assertIn("MUTED", res_m)
            self.assertEqual(eng._obs_tally_for_action(mute_action), "MUTED")

            with patch("backend.obs_ctrl.run_obs_requests", return_value=[{"inputMuted": False}]):
                res_u = execute_obs_action({}, mute_action["params"], tally_monitor=eng.obs_tally)
            self.assertIn("UNMUTED", res_u)
            self.assertEqual(eng._obs_tally_for_action(mute_action), "ON")

            eng.obs_tally._update(connected=True, recording=True)
            self.assertEqual(eng._obs_tally_for_action(chapter_action), "CH 0")
            eng.obs_tally.increment_chapter()
            self.assertEqual(eng._obs_tally_for_action(chapter_action), "CH 1")

            # Verify Pillow tile rendering for MUTED, ON, and Chapter badges + bookmark glyph
            img_muted = render_tile({"title": "Mic", "icon": "volume"}, obs_tally_label="MUTED")
            img_on = render_tile({"title": "Mic", "icon": "mute"}, obs_tally_label="ON")
            img_ch = render_tile({"title": "Chapter", "icon": "bookmark"}, obs_tally_label="CH 1")
            self.assertEqual(img_muted.size, (95, 95))
            self.assertEqual(img_on.size, (95, 95))
            self.assertEqual(img_ch.size, (95, 95))
            self.assertNotEqual(img_muted.tobytes(), img_on.tobytes())

    def test_obs_tally_monitor_syncs_initial_mutes_and_events_over_ws(self) -> None:
        import asyncio
        import websockets
        from backend.obs_ctrl import ObsTallyMonitor

        async def scenario() -> dict:
            events_ready = asyncio.Event()

            async def mock_obs_server(ws):
                await ws.send(json.dumps({"op": 0, "d": {"obsWebSocketVersion": "5.5.0", "rpcVersion": 1}}))
                ident = json.loads(await ws.recv())
                assert ident.get("op") == 1
                await ws.send(json.dumps({"op": 2, "d": {"negotiatedRpcVersion": 1}}))

                mute_replies_sent = 0
                while True:
                    raw = await ws.recv()
                    msg = json.loads(raw)
                    if msg.get("op") != 6:
                        continue
                    d = msg["d"]
                    rid = d["requestId"]
                    rtype = d["requestType"]
                    rdata = d.get("requestData") or {}

                    if rtype == "GetRecordStatus":
                        await ws.send(json.dumps({"op": 7, "d": {"requestId": rid, "requestStatus": {"result": True}, "responseData": {"outputActive": True}}}))
                    elif rtype == "GetStreamStatus":
                        await ws.send(json.dumps({"op": 7, "d": {"requestId": rid, "requestStatus": {"result": True}, "responseData": {"outputActive": False}}}))
                    elif rtype == "GetCurrentProgramScene":
                        await ws.send(json.dumps({"op": 7, "d": {"requestId": rid, "requestStatus": {"result": True}, "responseData": {"currentProgramSceneName": "Main"}}}))
                    elif rtype == "GetInputList":
                        await ws.send(json.dumps({"op": 7, "d": {"requestId": rid, "requestStatus": {"result": True}, "responseData": {"inputs": [{"inputName": "Mic/Aux"}, {"inputName": "Desktop Audio"}, {"inputName": "Logo Image"}]}}}))
                    elif rtype == "GetInputMute":
                        iname = rdata.get("inputName")
                        if iname == "Mic/Aux":
                            await ws.send(json.dumps({"op": 7, "d": {"requestId": rid, "requestStatus": {"result": True}, "responseData": {"inputMuted": True}}}))
                        elif iname == "Desktop Audio":
                            await ws.send(json.dumps({"op": 7, "d": {"requestId": rid, "requestStatus": {"result": True}, "responseData": {"inputMuted": False}}}))
                        else:
                            # Non-audio input returns result=False in OBS WebSocket v5
                            await ws.send(json.dumps({"op": 7, "d": {"requestId": rid, "requestStatus": {"result": False, "comment": "Not an audio source"}}}))
                        mute_replies_sent += 1
                        if mute_replies_sent == 3:
                            events_ready.set()
                            # Emit live rename & mute change events
                            await asyncio.sleep(0.05)
                            await ws.send(json.dumps({"op": 5, "d": {"eventType": "InputNameChanged", "eventData": {"oldInputName": "Mic/Aux", "inputName": "Shure SM7B"}}}))
                            await ws.send(json.dumps({"op": 5, "d": {"eventType": "InputMuteStateChanged", "eventData": {"inputName": "Desktop Audio", "inputMuted": True}}}))
                            await asyncio.sleep(0.15)
                            return

            async with websockets.serve(mock_obs_server, "127.0.0.1", 0) as server:
                port = server.sockets[0].getsockname()[1]
                cfg = {"host": "127.0.0.1", "port": port, "password": "", "tally_enabled": True}
                monitor = ObsTallyMonitor(get_obs_cfg=lambda: cfg, on_change=lambda: None)

                async def run_client():
                    try:
                        await monitor._listen_session(cfg)
                    except websockets.exceptions.ConnectionClosed:
                        pass

                client_task = asyncio.create_task(run_client())
                await asyncio.wait_for(events_ready.wait(), timeout=3.0)
                await asyncio.sleep(0.25)
                monitor.stop()
                await asyncio.wait_for(client_task, timeout=3.0)
                return monitor.get_state()

        state = asyncio.run(scenario())
        self.assertTrue(state["recording"])
        self.assertEqual(state["current_scene"], "Main")
        self.assertEqual(state["muted_inputs"], ["Desktop Audio", "Shure SM7B"])
        self.assertEqual(state["known_audio_inputs"], ["Desktop Audio", "Shure SM7B"])


if __name__ == "__main__":
    unittest.main()
