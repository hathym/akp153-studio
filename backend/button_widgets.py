"""Visible button layers. Sampling runs under the engine lock except for device I/O."""
import math
import threading
import time
from collections import OrderedDict

from .audio_ctrl import audio_status, get_master_audio_peak


def number(value, default=None):
    try:
        n = float(value)
        return n if math.isfinite(n) else default
    except (TypeError, ValueError, OverflowError):
        return default


def enabled(slot):
    items = slot.get("widgets")
    if isinstance(items, list):
        for index, item in enumerate(items[:8]):
            if isinstance(item, dict) and isinstance(item.get("kind"), str) and item.get("enabled", True):
                yield str(item.get("id") or index), item


def interval(item):
    minimum = 0.24 if item["kind"] == "audio_meter" else 1
    return min(3600, max(minimum, number(item.get("refresh"), minimum)))


def reading(text, label, value=None):
    result = {"mode": "value", "value": str(text), "sub": label}
    if value is not None:
        result.update(mode="gauge", pct=value)
    return result


class ButtonWidgets:
    def __init__(self, engine):
        self.engine = engine
        self.frames = {}
        self.samples = OrderedDict()
        self.shared = {}
        self.audio = {}
        self.pending = set()
        self.lock = threading.Lock()

    def _audio(self, kind):
        # Shell commands and COM calls must never delay a key press.
        def worker():
            try:
                value = get_master_audio_peak() if kind == "audio_meter" else audio_status(kind)
            except Exception:
                value = None
            with self.lock:
                self.audio[kind] = (time.monotonic(), value)
                self.pending.remove(kind)

        with self.lock:
            stamp, last = self.audio.get(kind, (-math.inf, None))
            if time.monotonic() - stamp < (0.18 if kind == "audio_meter" else 0.75):
                return last, False
            if kind not in self.pending:
                self.pending.add(kind)
                threading.Thread(target=worker, daemon=True).start()
            # At animation cadence consume the previous peak while the next read runs.
            return last, kind != "audio_meter" or stamp == -math.inf

    def cached_audio_peak(self):
        """Return latest async-sampled audio peak without blocking the caller."""
        value, _pending = self._audio("audio_meter")
        return value

    def source(self, item, uid, now):
        engine = self.engine
        kind = item["kind"]
        if kind == "python_widget" and item.get("untrusted"):
            return reading("REVIEW", "SCRIPT")
        if kind == "variable":
            name = str(item.get("name") or "")
            return reading(engine.variables.get(name, "--"), name)
        if kind.startswith("obs_"):
            obs = engine.obs_tally.get_state()
            if not obs["connected"]:
                return reading("OFFLINE", "OBS")
            if kind == "obs_scene":
                return reading(obs["current_scene"], "SCENE")
            if kind == "obs_duration":
                seconds = engine.obs_tally.recording_seconds()
                return {**reading(engine.widgets._fmt_duration(seconds), "REC"), "number": seconds}
            if kind == "obs_mute":
                name = item.get("input")
                if name not in obs["known_audio_inputs"]:
                    return reading("--", "INPUT")
                muted = name in obs["muted_inputs"]
                return reading("MUTED" if muted else "OPEN", name, 100 if muted else 0)
            stream = kind == "obs_stream"
            active = obs["streaming" if stream else "recording"]
            return reading(("LIVE" if stream else "REC") if active else "OFF", "OBS", 100 if active else 0)

        shared = kind in {"volume", "mic_mute", "output_mute", "audio_meter", "cpu", "gpu", "ram",
                          "disk", "battery", "net_down", "net_up", "now_playing", "clock", "calendar"}
        if shared and kind in self.shared and now < self.shared[kind][0]:
            return self.shared[kind][1]
        peak = None
        pending = False
        result = None
        if kind in {"volume", "mic_mute", "output_mute", "audio_meter"}:
            value, pending = self._audio(kind)
            if value is None:
                result = reading("N/A", "AUDIO")
            elif kind == "volume":
                result = reading(f"{value:.0f}%", "VOLUME", value)
            elif kind == "audio_meter":
                peak = value
            else:
                result = reading("MUTED" if value else "OPEN", "MIC" if kind == "mic_mute" else "OUTPUT",
                                 100 if value else 0)
        if result is None:
            result = engine.widgets.get_render_data(
                kind, uid, item, page_index=engine.get_active_page_index(),
                page_count=len(engine.get_active_profile()["pages"]), page_name=engine.get_active_page().get("name", ""),
                audio_peak=peak)
            if kind == "audio_meter":
                result.update(value=f"{peak * 100:.0f}%", pct=peak * 100)
        if pending:
            return {**result, "pending": True}
        if shared:
            self.shared[kind] = (now + (0.18 if kind == "audio_meter" else 0.75), result)
        return result

    def press(self, slot, uid, is_long):
        for ident, item in enabled(slot):
            if (item["kind"] in ("countdown", "stopwatch", "note") and item.get("follow_press")
                    and not (item["kind"] == "note" and item.get("counter") is False)):
                key = f"{uid}:widget:{ident}"
                self.engine.widgets.handle_widget_press(item["kind"], key, item, is_long=is_long)
                with self.lock:
                    self.samples.pop(key, None)

    def invalidate(self, uid: str) -> None:
        prefix = f"{uid}:widget:"
        with self.lock:
            for key in [k for k in self.samples if k.startswith(prefix)]:
                self.samples.pop(key, None)

    def invalidate_kind(self, kind: str) -> None:
        with self.lock:
            for key in [k for k, entry in self.samples.items() if entry[0].get("kind") == kind]:
                self.samples.pop(key, None)

    def refresh(self, key, slot):
        """Return True only when a layer changed since the last frame."""
        uid = self.engine.slot_uid(key)
        now = time.monotonic()
        layers = []
        for ident, item in enabled(slot):
            token = f"{uid}:widget:{ident}"
            with self.lock:
                old = self.samples.get(token)
            if old and item == old[0] and now < old[1]:
                layers.append(old[2])
                continue
            try:
                data = self.source(item, token, now)
            except Exception:
                data = reading("N/A", item["kind"][:10])
            delay = interval(item)
            if data.get("pending", False):
                # Poll the in-flight device read without resampling the previous graph point.
                if old and item == old[0]:
                    layers.append(old[2])
                    continue
                delay = 0.2
            elif (data.get("value") in (".", "…") or data.get("temp") == "--°"
                  or (data.get("mode") == "now_playing" and not data.get("active"))):
                delay = min(delay, 1)
            value = data.get("value", data.get("temp", data.get("day", data.get("title", "--"))))
            raw = number(data.get("number", data.get("pct", value)))
            maximum = max(0.001, number(item.get("maximum"), 100))
            percent = None if raw is None else min(100, max(0, raw / maximum * 100))
            color = item.get("color") or data.get("accent_override") or "#38bdf8"
            for level, fallback in (("warning", "#fbbf24"), ("critical", "#ef4444")):
                threshold = number(item.get(level))
                if raw is not None and threshold is not None and raw >= threshold:
                    color = item.get(level + "_color") or fallback
            history = ()
            if item.get("layout") == "background" and percent is not None:
                previous = old[2]["history"] if old and old[0] == item else ()
                history = (*previous[-31:], percent)
            layer = dict(item=item, data=data, text=str(value)[:64], percent=percent, color=str(color), history=history)
            layers.append(layer)
            with self.lock:
                self.samples[token] = (item.copy(), now + delay, layer)
                self.samples.move_to_end(token)
                if len(self.samples) > 512:
                    self.samples.popitem(last=False)
        changed = self.frames.get(key) != layers
        self.frames[key] = layers
        return changed
