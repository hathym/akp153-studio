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
        from unittest.mock import patch
        from starlette.testclient import TestClient
        import backend.server as srv
        from backend.engine import StudioEngine

        with tempfile.TemporaryDirectory() as tmp:
            iso_engine = StudioEngine(Path(tmp))
            token = str(iso_engine.config.get("companion_token") or "")
            self.assertTrue(token)
            iso_engine.config["llm"]["api_key"] = "sk-unit-test-secret"
            iso_engine.config["obs"]["password"] = "obs-unit-test-secret"
            try:
                with patch.object(srv, "engine", iso_engine):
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
                iso_engine.stop()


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


class TestPackagingAndDesktopOptions(unittest.TestCase):
    def test_frozen_data_dir_prefers_appdata_and_supports_portable_mode(self) -> None:
        from unittest import mock
        import backend.paths as paths

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_exe = root / "app" / "AKP153Studio.exe"
            fake_exe.parent.mkdir(parents=True, exist_ok=True)
            fake_appdata = root / "roaming"

            with (
                mock.patch.object(paths, "is_frozen", return_value=True),
                mock.patch.object(paths, "get_launch_executable", return_value=fake_exe),
                mock.patch.object(paths.sys, "platform", "win32"),
                mock.patch.dict("os.environ", {"APPDATA": str(fake_appdata), "AKP153_DATA_DIR": ""}, clear=False),
            ):
                self.assertEqual(paths.get_data_dir(), fake_appdata / "AKP153Studio")

            fake_xdg = root / "xdg_config"
            with (
                mock.patch.object(paths, "is_frozen", return_value=True),
                mock.patch.object(paths, "get_launch_executable", return_value=fake_exe),
                mock.patch.object(paths.sys, "platform", "linux"),
                mock.patch.dict("os.environ", {"XDG_CONFIG_HOME": str(fake_xdg), "AKP153_DATA_DIR": ""}, clear=False),
            ):
                self.assertEqual(paths.get_data_dir(), fake_xdg / "akp153-studio")

                # Creating an empty writable sibling data/ folder enables portable mode
                portable_data = fake_exe.parent / "data"
                portable_data.mkdir()
                self.assertEqual(paths.get_data_dir(), portable_data)

                # An unrelated non-empty data/ folder (without config.json or portable.flag) is ignored
                (portable_data / "unrelated_entry").write_text("catalog", encoding="utf-8")
                self.assertEqual(paths.get_data_dir(), fake_xdg / "akp153-studio")

                # Presence of config.json inside data/ re-enables portable mode
                (portable_data / "config.json").write_text("{}", encoding="utf-8")
                self.assertEqual(paths.get_data_dir(), portable_data)

    def test_open_in_browser_setting_and_endpoint_security(self) -> None:
        from unittest import mock
        from starlette.testclient import TestClient
        import backend.server as srv
        from backend.engine import StudioEngine

        cfg = create_default_config()
        self.assertFalse(cfg["open_in_browser"])

        with tempfile.TemporaryDirectory() as tmp:
            iso_engine = StudioEngine(Path(tmp))
            token = str(iso_engine.config.get("companion_token") or "")
            try:
                with mock.patch.object(srv, "engine", iso_engine), mock.patch("backend.server.webbrowser.open") as mock_open:
                    with TestClient(srv.app, client=("127.0.0.1", 50010)) as local_client:
                        resp = local_client.post("/api/open-browser")
                        self.assertEqual(resp.status_code, 200)
                        self.assertTrue(resp.json()["ok"])
                        mock_open.assert_called_once()

                    mock_open.reset_mock()
                    with TestClient(srv.app, client=("192.168.1.50", 50011)) as lan_client:
                        resp = lan_client.post("/api/open-browser", headers={"X-Companion-Token": token})
                        self.assertEqual(resp.status_code, 403)
                        mock_open.assert_not_called()
            finally:
                iso_engine.stop()


class TestLinuxSupport(unittest.TestCase):
    def test_hid_report_descriptor_parser_and_linux_enumeration(self) -> None:
        from backend.driver import (
            DEVICE_TO_LOGICAL,
            _find_devices_linux,
            _parse_hid_report_descriptor,
            _parse_input_report,
        )

        # Vendor-defined Mirabox descriptor: UsagePage 0xFFA0, Usage 0x01, Out 1024B, In 512B
        mirabox_desc = bytes([
            0x06, 0xA0, 0xFF,  # Usage Page (0xFFA0)
            0x09, 0x01,        # Usage (0x01)
            0xA1, 0x01,        # Collection (Application)
            0x75, 0x08,        # Report Size (8)
            0x96, 0x00, 0x04,  # Report Count (1024)
            0x91, 0x02,        # Output (Data,Var,Abs)
            0x96, 0x00, 0x02,  # Report Count (512)
            0x81, 0x02,        # Input (Data,Var,Abs)
            0xC0,              # End Collection
        ])
        kbd_desc = bytes([
            0x05, 0x01,        # Usage Page (Generic Desktop)
            0x09, 0x06,        # Usage (Keyboard)
            0xA1, 0x01,        # Collection (Application)
            0xC0,
        ])

        parsed = _parse_hid_report_descriptor(mirabox_desc)
        self.assertEqual(parsed["collections"], [(0xFFA0, 0x0001)])
        self.assertEqual(parsed["out_report_len"], 1025)
        self.assertEqual(parsed["in_report_len"], 513)

        with tempfile.TemporaryDirectory() as tmp:
            sysfs = Path(tmp) / "hidraw"
            dev_root = Path(tmp) / "dev"
            # Matching AKP153E rev. 2 Mirabox interface
            h0 = sysfs / "hidraw0" / "device"
            h0.mkdir(parents=True)
            (h0 / "uevent").write_text("HID_ID=0003:00000300:00003010\nHID_UNIQ=AKP-LINUX-01\n", encoding="utf-8")
            (h0 / "report_descriptor").write_bytes(mirabox_desc)

            # Same VID/PID but secondary keyboard interface -> must be ignored
            h1 = sysfs / "hidraw1" / "device"
            h1.mkdir(parents=True)
            (h1 / "uevent").write_text("HID_ID=0003:00000300:00003010\nHID_UNIQ=AKP-LINUX-01\n", encoding="utf-8")
            (h1 / "report_descriptor").write_bytes(kbd_desc)

            # Unknown VID/PID -> must be ignored
            h2 = sysfs / "hidraw2" / "device"
            h2.mkdir(parents=True)
            (h2 / "uevent").write_text("HID_ID=0003:00001234:00005678\n", encoding="utf-8")
            (h2 / "report_descriptor").write_bytes(mirabox_desc)

            found = _find_devices_linux(sysfs_root=sysfs, dev_root=dev_root)
            self.assertEqual(len(found), 1)
            info = found[0]
            self.assertEqual(info.path, str(dev_root / "hidraw0"))
            self.assertEqual(info.serial, "AKP-LINUX-01")
            self.assertEqual(info.protocol_version, 3)
            self.assertEqual(info.in_report_len, 513)
            self.assertEqual(info.out_report_len, 1025)

        # Verify input report parsing both without (Linux hidraw) and with (Windows) leading 0x00 byte
        payload = bytearray(16)
        payload[0:3] = b"ACK"
        payload[9] = 1  # dev_key_1based = 1 -> dev_key = 0
        payload[10] = 1  # pressed
        self.assertEqual(_parse_input_report(bytes(payload), 3), (DEVICE_TO_LOGICAL[0], True))
        self.assertEqual(_parse_input_report(b"\x00" + bytes(payload), 3), (DEVICE_TO_LOGICAL[0], True))

    def test_linux_pactl_parsers(self) -> None:
        from backend.audio_ctrl import _parse_pactl_sink_inputs_text, _parse_pactl_sinks_text

        sinks_txt = (
            "Sink #42\n"
            "\tName: alsa_output.pci-0000_00_1f.3.analog-stereo\n"
            "\tDescription: Built-in Audio Analog Stereo\n"
            "Sink #55\n"
            "\tName: bluez_output.AA_BB_CC.1\n"
            "\tDescription: Studio Headphones\n"
        )
        sinks = _parse_pactl_sinks_text(sinks_txt, "bluez_output.AA_BB_CC.1")
        self.assertEqual(len(sinks), 2)
        self.assertFalse(sinks[0]["is_default"])
        self.assertTrue(sinks[1]["is_default"])
        self.assertEqual(sinks[1]["name"], "Studio Headphones")

        inputs_txt = (
            "Sink Input #101\n"
            "\tMute: yes\n"
            "\tVolume: front-left: 45875 /  70% / -9.29 dB\n"
            "\tProperties:\n"
            '\t\tapplication.name = "Spotify"\n'
            '\t\tapplication.process.binary = "spotify"\n'
        )
        items = _parse_pactl_sink_inputs_text(inputs_txt)
        self.assertEqual(items, [{"index": 101, "process": "spotify", "volume": 70, "muted": True}])

    def test_linux_hotkey_and_shell_helpers(self) -> None:
        from unittest.mock import patch
        import backend.actions as act

        self.assertEqual(act._parse_linux_keysyms("Ctrl+Shift+P"), ["Control_L", "Shift_L", "p"])
        self.assertEqual(act._parse_linux_evdev_codes("Ctrl+Shift+P"), [29, 42, 25])

        with patch.object(act, "IS_WINDOWS", False), patch("shutil.which", side_effect=lambda x: f"/usr/bin/{x}" if x == "bash" else None):
            self.assertEqual(act._build_shell_command("echo hi", "bash"), ["/usr/bin/bash", "-c", "echo hi"])
            self.assertEqual(act._build_shell_command("echo hi", "sh"), ["/bin/sh", "-c", "echo hi"])
            # Imported Windows powershell config falls back cleanly to bash if pwsh isn't installed
            self.assertEqual(act._build_shell_command("echo hi", "powershell"), ["/usr/bin/bash", "-c", "echo hi"])

    def test_linux_xdg_autostart_toggle(self) -> None:
        import os
        from unittest.mock import patch
        import backend.tray as tray_mod

        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(tray_mod.sys, "platform", "linux"), patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp}):
                self.assertFalse(tray_mod.get_start_with_windows())
                self.assertTrue(tray_mod.set_start_with_windows(True, Path(tmp)))
                desktop = Path(tmp) / "autostart" / "akp153-studio.desktop"
                self.assertTrue(desktop.is_file())
                content = desktop.read_text(encoding="utf-8")
                self.assertIn("[Desktop Entry]", content)
                self.assertIn("--no-window --tray", content)
                self.assertFalse(tray_mod.set_start_with_windows(False, Path(tmp)))
                self.assertFalse(desktop.exists())

    def test_requirements_gate_windows_only_packages(self) -> None:
        req = (Path(__file__).resolve().parent.parent / "requirements.txt").read_text(encoding="utf-8")
        for pkg in ("pycaw", "comtypes", "winrt-Windows.Media.Control", "winrt-Windows.Storage.Streams"):
            matching = [ln for ln in req.splitlines() if ln.strip().startswith(pkg)]
            self.assertTrue(matching, f"{pkg} missing from requirements.txt")
            self.assertIn('sys_platform == "win32"', matching[0])


class TestMacOSSupport(unittest.TestCase):
    def test_macos_hid_report_framing_and_iokit_path(self) -> None:
        from backend.driver import _build_macos_hid_report, _format_iokit_path

        self.assertEqual(_format_iokit_path(0x0300, 0x3010, 0x14200000), "iokit://0300:3010@14200000")
        padded = b"\x00CRT\x00\x00DIS".ljust(1025, b"\x00")
        rid, body = _build_macos_hid_report(padded)
        self.assertEqual(rid, 0)
        self.assertEqual(len(body), 1024)
        self.assertTrue(body.startswith(b"CRT\x00\x00DIS"))

        rid2, body2 = _build_macos_hid_report(b"\x02XYZ")
        self.assertEqual(rid2, 2)
        self.assertEqual(body2, b"\x02XYZ")

    def test_macos_spaudio_parser(self) -> None:
        from backend.audio_ctrl import _parse_macos_spaudio_outputs

        sample = {
            "SPAudioDataType": [
                {
                    "_items": [
                        {"_name": "MacBook Pro Microphone", "coreaudio_device_input": 1},
                        {
                            "_name": "MacBook Pro Speakers",
                            "coreaudio_device_output": 2,
                            "coreaudio_default_audio_output_device": "spaudio_yes",
                        },
                        {"_name": "External DAC", "coreaudio_device_output": 2},
                    ]
                }
            ]
        }
        outs = _parse_macos_spaudio_outputs(sample)
        self.assertEqual(
            outs,
            [
                {"id": "MacBook Pro Speakers", "name": "MacBook Pro Speakers", "is_default": True},
                {"id": "External DAC", "name": "External DAC", "is_default": False},
            ],
        )

    def test_macos_keycodes_and_shell_builder(self) -> None:
        from unittest.mock import patch
        import backend.actions as act

        codes, flags = act._parse_macos_keycodes("Cmd+Shift+P")
        self.assertEqual(codes, [0x37, 0x38, 0x23])
        self.assertEqual(flags, 0x00100000 | 0x00020000)

        with (
            patch.object(act, "IS_WINDOWS", False),
            patch.object(act, "IS_MACOS", True),
            patch("shutil.which", side_effect=lambda x: f"/bin/{x}" if x in ("zsh", "bash") else None),
        ):
            self.assertEqual(act._build_shell_command("echo hi", ""), ["/bin/zsh", "-c", "echo hi"])
            self.assertEqual(act._build_shell_command("echo hi", "zsh"), ["/bin/zsh", "-c", "echo hi"])
            self.assertEqual(act._build_shell_command("echo hi", "bash"), ["/bin/bash", "-c", "echo hi"])

    def test_macos_launch_agent_and_frozen_data_dir(self) -> None:
        import plistlib
        from unittest.mock import patch
        import backend.paths as paths
        import backend.tray as tray_mod

        with tempfile.TemporaryDirectory() as tmp:
            fake_home = Path(tmp)
            fake_exe = fake_home / "AKP153Studio.app" / "Contents" / "MacOS" / "AKP153Studio"
            fake_exe.parent.mkdir(parents=True)

            with (
                patch.object(paths, "is_frozen", return_value=True),
                patch.object(paths, "get_launch_executable", return_value=fake_exe),
                patch.object(paths.sys, "platform", "darwin"),
                patch.object(paths.Path, "home", return_value=fake_home),
                patch.dict("os.environ", {"AKP153_DATA_DIR": ""}, clear=False),
            ):
                self.assertEqual(paths.get_data_dir(), fake_home / "Library" / "Application Support" / "AKP153Studio")

            with (
                patch.object(tray_mod.sys, "platform", "darwin"),
                patch.object(tray_mod.Path, "home", return_value=fake_home),
            ):
                self.assertFalse(tray_mod.get_start_with_windows())
                self.assertTrue(tray_mod.set_start_with_windows(True, fake_home))
                plist_path = fake_home / "Library" / "LaunchAgents" / "com.akp153studio.app.plist"
                self.assertTrue(plist_path.is_file())
                data = plistlib.loads(plist_path.read_bytes())
                self.assertEqual(data["Label"], "com.akp153studio.app")
                self.assertTrue(data["RunAtLoad"])
                self.assertIn("--no-window", data["ProgramArguments"])
                self.assertFalse(tray_mod.set_start_with_windows(False, fake_home))
                self.assertFalse(plist_path.exists())


class TestReleaseManagement(unittest.TestCase):
    def test_version_parsing_and_bumping(self) -> None:
        import release

        self.assertEqual(release.normalize_version("v1.2.3"), "1.2.3")
        self.assertEqual(release.normalize_version("1.2.3-rc.1"), "1.2.3-rc.1")
        with self.assertRaises(ValueError):
            release.normalize_version("not-a-version")

        self.assertEqual(release.bump_version("1.2.3", "patch"), "1.2.4")
        self.assertEqual(release.bump_version("1.2.3", "minor"), "1.3.0")
        self.assertEqual(release.bump_version("1.2.3", "major"), "2.0.0")

    def test_platform_tags_and_checksum_merging(self) -> None:
        import release

        self.assertEqual(release.detect_platform_tag("win32", "AMD64"), ("windows", "x64"))
        self.assertEqual(release.detect_platform_tag("linux", "x86_64"), ("linux", "x64"))
        self.assertEqual(release.detect_platform_tag("darwin", "arm64"), ("macos", "arm64"))
        self.assertEqual(release.detect_platform_tag("darwin", "x86_64"), ("macos", "x64"))

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            win_bin = tmp_dir / "AKP153Studio-v1.0.0-windows-x64.exe"
            win_bin.write_bytes(b"windows-payload")
            existing = f"{'a' * 64}  AKP153Studio-v1.0.0-macos-arm64.dmg\n"

            merged = release.merge_checksums(existing, [win_bin])
            parsed = release.parse_checksums(merged)
            self.assertEqual(set(parsed.keys()), {
                "AKP153Studio-v1.0.0-macos-arm64.dmg",
                "AKP153Studio-v1.0.0-windows-x64.exe",
            })
            self.assertEqual(parsed["AKP153Studio-v1.0.0-macos-arm64.dmg"], "a" * 64)
            self.assertEqual(parsed["AKP153Studio-v1.0.0-windows-x64.exe"], release.sha256_file(win_bin))

    def test_windows_and_linux_packaging(self) -> None:
        import tarfile
        import release

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            out_dir = tmp_dir / "release"

            fake_exe = tmp_dir / "AKP153Studio.exe"
            fake_exe.write_bytes(b"MZ-fake-exe")
            win_assets = release.package_windows(fake_exe, "1.0.0", "x64", out_dir)
            self.assertEqual(len(win_assets), 1)
            self.assertEqual(win_assets[0].name, "AKP153Studio-v1.0.0-windows-x64.exe")
            self.assertEqual(win_assets[0].read_bytes(), b"MZ-fake-exe")

            fake_elf = tmp_dir / "AKP153Studio"
            fake_elf.write_bytes(b"\x7fELF-fake-bin")
            linux_assets = release.package_linux(fake_elf, "1.0.0", "x64", out_dir)
            self.assertEqual(len(linux_assets), 1)
            self.assertEqual(linux_assets[0].name, "AKP153Studio-v1.0.0-linux-x64.tar.gz")
            with tarfile.open(linux_assets[0], "r:gz") as tf:
                names = set(tf.getnames())
                self.assertIn("AKP153Studio-v1.0.0-linux-x64/AKP153Studio", names)
                self.assertIn("AKP153Studio-v1.0.0-linux-x64/70-akp153-studio.rules", names)
                self.assertIn("AKP153Studio-v1.0.0-linux-x64/README-Linux.txt", names)
                bin_member = tf.getmember("AKP153Studio-v1.0.0-linux-x64/AKP153Studio")
                self.assertEqual(bin_member.mode & 0o755, 0o755)

    def test_appimage_env_path_and_appdir_layout(self) -> None:
        import sys
        from unittest.mock import patch
        import backend.paths as paths
        import release

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            fake_appimage = tmp_dir / "AKP153Studio-1.0.0-x86_64.AppImage"
            fake_appimage.write_bytes(b"appimage")
            with (
                patch.object(paths, "is_frozen", return_value=True),
                patch.dict("os.environ", {"APPIMAGE": str(fake_appimage)}, clear=False),
            ):
                self.assertEqual(paths.get_launch_executable(), fake_appimage.resolve())

            if sys.platform != "win32":
                dist_dir = tmp_dir / "run.dist"
                dist_dir.mkdir()
                (dist_dir / "AKP153Studio").write_bytes(b"\x7fELF-bin")
                (dist_dir / "libfoo.so").write_bytes(b"so")
                icon = tmp_dir / "icon.png"
                icon.write_bytes(b"PNG")
                appdir = release.build_linux_appdir(dist_dir / "AKP153Studio", tmp_dir / "AppDir", icon)
                self.assertTrue((appdir / "AppRun").is_file())
                self.assertTrue((appdir / "akp153-studio.desktop").is_file())
                self.assertTrue((appdir / "akp153-studio.png").is_file())
                self.assertTrue((appdir / ".DirIcon").is_file())
                self.assertTrue((appdir / "usr" / "lib" / "akp153-studio" / "AKP153Studio").is_file())
                self.assertTrue((appdir / "usr" / "lib" / "akp153-studio" / "libfoo.so").is_file())
                self.assertTrue((appdir / "usr" / "share" / "akp153-studio" / "70-akp153-studio.rules").is_file())


if __name__ == "__main__":
    unittest.main()
