"""AI drafts must not change keys or execute generated scripts."""
import json
import unittest
from unittest.mock import patch

from starlette.testclient import TestClient

from backend import server


class WidgetGeneratorTests(unittest.TestCase):
    def generate(self, result, **body):
        with patch("backend.llm_ctrl.chat_completion", return_value=json.dumps(result)), \
                patch.object(server.engine, "update_slot") as save:
            response = TestClient(server.app).post("/api/llm/generate-widget",
                                                   json={"description": "widget", **body})
            save.assert_not_called()
            return response

    def test_native_layer_is_filtered(self):
        widget = self.generate({"kind": "cpu", "id": "existing", "layout": "ring", "critical": 85,
                                "refresh": -3, "color": "#abcd12", "code": "oops", "action": {},
                                "position": "top-left", "opacity": 2}, key=0).json()["widget"]
        self.assertNotEqual(widget.pop("id"), "existing")
        self.assertEqual(widget, dict(kind="cpu", layout="ring", critical=85, refresh=1,
                                      color="#abcd12", position="top-left", opacity=1))

    def test_custom_script_is_only_compiled(self):
        code = 'raise RuntimeError("should never execute")'
        widget = self.generate(dict(kind="python_widget", code=code, interval_sec=1), empty=True).json()["widget"]
        self.assertEqual(widget["layout"], "full")
        self.assertEqual(widget["code"], code)
        self.assertEqual(widget["interval_sec"], 2)
        self.assertEqual(self.generate(dict(kind="clock")).json()["widget"]["layout"], "badge")

    def test_invalid_drafts_and_blank_request(self):
        for result in ([], {"kind": "shell"}, {"kind": "cpu", "layout": "invalid"},
                       {"kind": "python_widget"}, {"kind": "python_widget", "code": "if :"}):
            self.assertEqual(self.generate(result).status_code, 400)
        self.assertEqual(self.generate({"kind": "cpu"}, description=" ").status_code, 400)
