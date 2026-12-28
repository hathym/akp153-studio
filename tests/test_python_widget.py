"""Regression tests for Python Live Widget execution, concurrency, layers, and rendering."""

import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock

from backend.actions import execute_action
from backend.engine import StudioEngine
from backend.models import make_slot
from backend.widgets import WidgetManager


class PythonWidgetTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.engine = StudioEngine(Path(temp.name))
        self.engine._broadcast = Mock()
        self.addCleanup(self.engine.stop)

    def _wait_until(self, predicate, timeout=2.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return True
            time.sleep(0.01)
        return predicate()

    def test_render_function_dict_and_variables_and_print(self):
        wm = WidgetManager()

        res_render = wm._eval_python_widget(
            "def render():\n"
            "    return {'title': 'te', 'subtitle': 's', 'accent': '#FFD166'}\n"
        )
        self.assertIsNone(res_render["error"])
        self.assertEqual(res_render["value"], "te")
        self.assertEqual(res_render["sub"], "s")
        self.assertTrue(res_render["prefer_sub"])
        self.assertEqual(res_render["accent"], "#FFD166")

        res_vars = wm._eval_python_widget("value = '42%'\nsubtitle = 'LOAD'\npct = 42\naccent = '#22c55e'")
        self.assertEqual(res_vars["value"], "42%")
        self.assertEqual(res_vars["sub"], "LOAD")
        self.assertEqual(res_vars["pct"], 42.0)
        self.assertEqual(res_vars["accent"], "#22c55e")

        res_print = wm._eval_python_widget("print('Line1')\nprint('Line2')")
        self.assertEqual(res_print["value"], "Line1")
        self.assertEqual(res_print["sub"], "Line2")
        self.assertTrue(res_print["prefer_sub"])

    def test_concurrent_print_widgets_do_not_corrupt_stdout_or_cross_talk(self):
        wm = WidgetManager()
        orig_stdout = sys.stdout
        results = {}
        barrier = threading.Barrier(4)

        def run_one(idx: int):
            code = (
                f"import time\n"
                f"print('V{idx}')\n"
                f"time.sleep(0.02)\n"
                f"print('S{idx}')\n"
            )
            results[idx] = wm._eval_python_widget(code)

        # Verify barrier-synchronized parallel runs never mix outputs
        def run_synced(idx: int):
            barrier.wait(timeout=2.0)
            run_one(idx)

        threads = [threading.Thread(target=run_synced, args=(i,)) for i in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=3.0)

        self.assertIs(sys.stdout, orig_stdout)
        for i in range(4):
            self.assertEqual(results[i]["value"], f"V{i}")
            self.assertEqual(results[i]["sub"], f"S{i}")

    def test_test_run_renders_immediately_and_logs_errors(self):
        slots = self.engine.get_active_slots_dict()
        slots["0"] = make_slot(
            "widget",
            {
                "kind": "python_widget",
                "interval_sec": 5,
                "code": "def render():\n    return {'title': 'te', 'subtitle': 's', 'accent': '#FFD166'}\n",
            },
            title="TIME",
            subtitle="OLD SUB",
            icon="clock",
        )
        msg = execute_action(slots["0"]["action"], engine=self.engine, slot_key=0)
        self.assertIn("te", msg)
        self.assertIn("s", msg)
        data = self.engine.widgets.get_render_data("python_widget", self.engine.slot_uid(0), slots["0"]["action"]["params"])
        self.assertEqual(data["value"], "te")
        self.assertEqual(data["sub"], "s")
        self.assertTrue(data["prefer_sub"])
        self.assertEqual(data["accent_override"], "#FFD166")

        # Broken script raises for caller (console error) and caches ERR tile state
        slots["0"]["action"]["params"]["code"] = "raise ValueError('bad input')"
        with self.assertRaises(RuntimeError) as ctx:
            execute_action(slots["0"]["action"], engine=self.engine, slot_key=0)
        self.assertIn("ValueError: bad input", str(ctx.exception))
        err_data = self.engine.widgets.get_render_data("python_widget", self.engine.slot_uid(0), slots["0"]["action"]["params"])
        self.assertEqual(err_data["value"], "ERR")
        self.assertEqual(err_data["sub"], "bad input")

    def test_inflight_code_edit_runs_latest_code_and_updates_preview(self):
        slots = self.engine.get_active_slots_dict()
        slow_v1 = "import time\ntime.sleep(0.08)\nvalue = 'OLD'"
        fast_v2 = "value = 'NEW'\nsubtitle = 'OK'"
        slots["0"] = make_slot("widget", {"kind": "python_widget", "interval_sec": 5, "code": slow_v1}, title="PY")

        self.engine.render_slot(0)
        slots["0"]["action"]["params"]["code"] = fast_v2
        self.engine.render_slot(0)

        uid = self.engine.slot_uid(0)
        ok = self._wait_until(lambda: (self.engine.widgets._py_widget_cache.get(uid) or {}).get("value") == "NEW")
        self.assertTrue(ok)
        data = self.engine.widgets.get_render_data("python_widget", uid, slots["0"]["action"]["params"])
        self.assertEqual(data["value"], "NEW")
        self.assertEqual(data["sub"], "OK")

    def test_empty_code_clears_stale_cache(self):
        uid = self.engine.slot_uid(0)
        self.engine.widgets.handle_widget_press("python_widget", uid, {"code": "value = '42'"})
        self.assertEqual(
            self.engine.widgets.get_render_data("python_widget", uid, {"code": "value = '42'"})["value"],
            "42",
        )
        cleared = self.engine.widgets.get_render_data("python_widget", uid, {"code": "   "})
        self.assertEqual(cleared["value"], "--")
        self.assertNotIn(uid, self.engine.widgets._py_widget_cache)

    def test_button_widget_layer_python_widget_refreshes_after_initial_pending(self):
        slots = self.engine.get_active_slots_dict()
        slots["0"] = {
            "action": {"type": "none", "params": {}},
            "style": {"title": "Key"},
            "widgets": [
                {
                    "id": "py1",
                    "kind": "python_widget",
                    "layout": "badge",
                    "refresh": 60,
                    "interval_sec": 5,
                    "code": "value = '99%'\nsubtitle = 'PY'",
                }
            ],
        }
        self.engine.render_slot(0)
        ok = self._wait_until(
            lambda: self.engine.button_widgets.frames.get(0, [{}])[0].get("text") == "99%"
        )
        self.assertTrue(ok)


if __name__ == "__main__":
    unittest.main()
