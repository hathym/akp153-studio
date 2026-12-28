import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from backend.config_store import check_slots
from backend.engine import StudioEngine
from backend.media_smtc import _progress
from backend.obs_ctrl import ObsTallyMonitor


class ButtonWidgetTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.engine = StudioEngine(Path(temp.name))
        self.engine._broadcast = Mock()
        self.layers = self.engine.button_widgets
        self.slot = {"action": {"type": "hotkey", "params": {"keys": "ctrl+b"}},
                     "style": {"title": "Build", "icon": "folder"}}
        self.slots = self.engine.get_active_slots_dict()
        self.slots["0"] = self.slot
        self.engine.variables["score"] = "75"

    def test_composite_every_layout_on_both_sizes(self):
        for key, size in ((0, 95), (5, 82)):
            self.slots[str(key)] = self.slot
            self.slot["widgets"] = []
            base = self.engine._render_slot_image(key)[0].tobytes()
            for layout in ("badge", "subtitle", "progress_bar", "ring", "background", "full"):
                with self.subTest(layout=layout, size=size):
                    item = {"kind": "variable", "name": "score", "layout": layout}
                    self.slot["widgets"] = [item]
                    image = self.engine._render_slot_image(key)[0]
                    self.assertEqual(image.size, (size, size))
                    self.assertNotEqual(base, image.tobytes())
                    item["opacity"] = 0
                    self.assertEqual(base, self.engine._render_slot_image(key)[0].tobytes())
                    item["enabled"] = False
                    self.assertEqual(base, self.engine._render_slot_image(key)[0].tobytes())

    def test_refresh_thresholds_and_graph_history(self):
        item = {"kind": "variable", "name": "score", "layout": "background",
                "warning": 60, "critical": 80, "refresh": 3}
        self.slot["widgets"] = [item]
        with patch("backend.button_widgets.time.monotonic") as clock:
            clock.return_value = 1
            self.assertTrue(self.layers.refresh(0, self.slot))
            self.assertEqual(self.layers.frames[0][0]["color"], "#fbbf24")
            self.engine.variables["score"] = "90"
            clock.return_value = 2
            self.assertFalse(self.layers.refresh(0, self.slot))
            clock.return_value = 4
            self.assertTrue(self.layers.refresh(0, self.slot))
            self.assertEqual(self.layers.frames[0][0]["color"], "#ef4444")
            self.assertEqual(self.layers.frames[0][0]["history"], (75, 90))
            for n in range(40):
                clock.return_value += 4
                self.layers.refresh(0, self.slot)
            self.assertEqual(len(self.layers.frames[0][0]["history"]), 32)
            self.assertFalse(self.layers.refresh(0, self.slot))

    def test_shared_samples_and_independent_counters(self):
        self.slot["widgets"] = [{"kind": "cpu"}, {"kind": "note", "id": "a", "follow_press": True},
                                {"kind": "note", "id": "b"}]
        with patch("backend.widgets.psutil.cpu_percent", return_value=33) as cpu:
            self.layers.refresh(0, self.slot)
            self.layers.refresh(1, self.slot)
            cpu.assert_called_once()
        uid = self.engine.slot_uid(0)
        self.layers.press(self.slot, uid, False)
        self.layers.refresh(0, self.slot)
        self.assertEqual([x["text"] for x in self.layers.frames[0]], ["33%", "1", "0"])
        self.assertEqual(self.layers.frames[1][1]["text"], "0")
        self.layers.press(self.slot, uid, True)
        self.layers.refresh(0, self.slot)
        self.assertEqual(self.layers.frames[0][1]["text"], "0")

    def test_round_trip_and_action_dispatch(self):
        self.slot.update(widgets=[{"kind": "clock"}], toggle_enabled=True,
                         action_on={"type": "none"}, long_press_enabled=True,
                         action_long={"type": "hotkey", "params": {"keys": "ctrl+l"}})
        self.engine.update_slot(0, self.slot)
        loaded = StudioEngine(self.engine.data_dir).get_active_slots_dict()["0"]
        self.assertEqual(loaded, self.slot)
        with patch("backend.engine.execute_action") as execute, patch("backend.engine.threading.Thread") as thread:
            thread.side_effect = lambda target, daemon: Mock(start=target)
            self.engine.trigger_slot(0)
            self.assertEqual(execute.call_args.args[0], self.slot["action"])
            self.assertTrue(self.engine.toggle_states[self.engine.slot_uid(0)])
            self.engine.trigger_slot(0, is_long=True)
            self.assertEqual(execute.call_args.args[0], self.slot["action_long"])

    def test_reject_invalid_layers(self):
        for layers in (42, [None], [{"kind": "cpu"}]*9, [{"kind": "cpu", "id": "a"}]*2):
            with self.assertRaises(ValueError):
                check_slots({"0": {**self.slot, "widgets": layers}})

    def test_peak_reads_keep_advancing_and_volume_does_not_wait_a_full_interval(self):
        self.slot["widgets"] = [{"kind": "audio_meter", "layout": "ring"},
                                {"kind": "volume", "refresh": 60}]
        with patch("backend.button_widgets.time.monotonic") as clock, patch("backend.button_widgets.threading.Thread"):
            clock.return_value = 10
            self.layers.refresh(0, self.slot)
            self.layers.audio.update(audio_meter=(10.01, .4), volume=(10.02, 75))
            clock.return_value = 10.25
            self.layers.refresh(0, self.slot)
            self.assertEqual([x["text"] for x in self.layers.frames[0]], ["40%", "75%"])
            self.layers.audio.update(audio_meter=(10.26, .8), volume=(10.26, 22))
            clock.return_value = 10.5
            self.layers.refresh(0, self.slot)
            self.assertEqual([x["text"] for x in self.layers.frames[0]], ["80%", "75%"])

    def test_duration_and_track_progress(self):
        obs = ObsTallyMonitor(lambda: {}, Mock())
        with patch("backend.obs_ctrl.time.monotonic") as clock:
            clock.return_value = 10
            obs.set_recording(True, 45000)
            clock.return_value = 20
            obs.set_recording(True, paused=True)
            clock.return_value = 40
            self.assertEqual(obs.recording_seconds(), 55)
            obs.set_recording(True)
            clock.return_value = 43
            self.assertEqual(obs.recording_seconds(), 58)
            obs.set_recording(False)
            self.assertEqual(obs.recording_seconds(), 0)
        self.assertEqual(_progress("20", "80"), 25)
        self.assertIsNone(_progress(5, 0))
