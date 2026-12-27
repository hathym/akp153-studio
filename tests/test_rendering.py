"""Regression tests for bounded image caching and USB scan recovery."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image

from backend.engine import StudioEngine
from backend.renderer import _load_frames, get_gif_frames


class RenderingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(_load_frames.cache_clear)
        self.engine = StudioEngine(Path(temp.name))
        self.engine._broadcast = Mock()

    def test_animation_budget_and_sampling(self):
        path = self.engine.icons_dir / "large.gif"
        images = [Image.new("RGB", (240, 240), (i * 4, 0, 0)) for i in range(63)]
        images[0].save(path, save_all=True, append_images=images[1:], duration=100)
        frames = get_gif_frames(path)
        self.assertEqual(len(frames), 32)
        self.assertEqual(frames[0].size, (190, 190))
        self.assertGreater(frames[-1].getpixel((0, 0))[0], 235)

    def test_static_reuse_invalidation_and_preview_deduplication(self):
        path = self.engine.icons_dir / "icon.png"
        Image.new("RGB", (300, 240), "blue").save(path)
        self.engine.get_active_slots_dict()["0"]["style"]["image"] = path.name
        with patch("PIL.Image.open", wraps=Image.open) as op:
            self.engine.render_slot(0)
            self.engine.render_slot(0)
            self.assertEqual(op.call_count, 1)
            self.engine._broadcast.assert_called_once()
            stamp = path.stat().st_mtime + 2
            Image.new("RGB", (300, 240), "red").save(path)
            os.utime(path, (stamp, stamp))
            self.engine.render_slot(0)
            self.assertEqual(op.call_count, 2)
            self.assertEqual(self.engine._broadcast.call_count, 2)

    def test_forced_hardware_refresh_without_duplicate_preview(self):
        self.engine._device = Mock(is_open=True)
        for _ in range(2):
            self.engine.render_slot(0, force_hw=True)
        self.assertEqual(self.engine._device.set_key_image.call_count, 2)
        self.engine._broadcast.assert_called_once()

    def test_scan_failure_recovers_and_snapshots_reuse_scan(self):
        with patch("backend.engine.find_devices", side_effect=[OSError("USB busy"), []]) as scan:
            self.assertFalse(self.engine._try_connect())
            self.assertEqual(self.engine.device_status()["error"], "USB busy")
            self.assertFalse(self.engine._try_connect())
            self.assertEqual(self.engine.device_status()["error"], "")
            self.assertEqual(scan.call_count, 2)
