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


if __name__ == "__main__":
    unittest.main()
