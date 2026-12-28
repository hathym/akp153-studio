"""Temporary deck surfaces and the isolated Live Deck simulator."""
import math
import re
import secrets
import time
import textwrap
from collections import deque

import psutil
from PIL import Image, ImageDraw

from .renderer import _get_font
from .live_settings import LiveSettings

CANVAS_LAYOUTS = {"center": (6, 8, 10), "top": (0, 2, 4)}


def label(value, limit=80):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"Enter text between 1 and {limit} characters")
    return " ".join(value.split())


def number(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"Expected integer {low}–{high}")
    return value


def canvas_spec(data, *, clamp_title=False):
    if not isinstance(data, dict):
        raise ValueError("Expected canvas settings")
    color = data.get("color", "#46e5bb")
    panels = data.get("panels", ["CPU", "RAM", "Clock"])
    if not isinstance(color, str) or not re.fullmatch("#[0-9a-fA-F]{6}", color):
        raise ValueError("Choose a six-digit hex color")
    if not isinstance(panels, list) or len(panels) != 3 or any(
        p not in ("CPU", "RAM", "Clock", "Counter", "Timer") for p in panels
    ):
        raise ValueError("Choose three dashboard panels")
    raw_title = data.get("title", "Studio")
    if clamp_title and isinstance(raw_title, str):
        raw_title = " ".join(raw_title.split())[:24].strip()
    layout = data.get("layout", "center")
    animation = data.get("animation", "wave")
    background = data.get("background", "#091324")
    if layout not in ("center", "top") or animation not in ("wave", "pulse", "still"):
        raise ValueError("Choose a supported dashboard layout and animation")
    if not isinstance(background, str) or not re.fullmatch("#[0-9a-fA-F]{6}", background):
        raise ValueError("Choose a six-digit background color")
    return dict(title=label(raw_title, 24), color=color, panels=panels, layout=layout,
                animation=animation, background=background)


def tiles(item, frame):
    """Draw one continuous surface, then crop at the physical key boundaries."""
    image = Image.new("RGB", (570, 285), item.get("background", "#091324"))
    draw = ImageDraw.Draw(image)
    accent = item.get("color", "#46e5bb")
    phase = frame / 4
    canvas = item["source"] == "canvas"
    animation = item.get("animation", "still")
    if canvas and animation == "wave" and not item["paused"]:
        for x in range(0, 570, 6):
            y = 142 + 102 * math.sin(x / 54 + phase)
            draw.line((x, y, x, y + 34), "#18485b", 4)
    if canvas and animation == "pulse" and not item["paused"]:
        strength = (math.sin(phase) + 1) / 2
        glow = Image.new("RGB", image.size, accent)
        image = Image.blend(image, glow, strength * .2)
        draw = ImageDraw.Draw(image)

    def text(k, value, color="white", size=18):
        x, y = k % 6 * 95, k // 6 * 95
        font = _get_font(size, True)
        while size > 10 and draw.textlength(value, font=font) > 87:
            size -= 1
            font = _get_font(size, True)
        draw.text((x + 47.5, y + 47), value, font=font, anchor="mm", fill=color)

    def button(k, value):
        x, y = k % 6 * 95, k // 6 * 95
        draw.rounded_rectangle((x+3, y+3, x+91, y+91), 14, "#102a3c", accent, 2)
        text(k, value, accent, 16)

    if canvas:
        heading = textwrap.wrap(item["title"], width=10)
        panel_keys = CANVAS_LAYOUTS[item["layout"]]
        heading_row = 6 if item["layout"] == "top" else 0
        for i, word in enumerate(heading, heading_row+(6-len(heading))//2):
            text(i, word, accent, 32)
        elapsed = item["elapsed"] + (0 if item["paused"] else time.monotonic() - item["started"])
        values = {"CPU": f"{psutil.cpu_percent():g}%", "RAM": f"{psutil.virtual_memory().percent:g}%",
                  "Clock": time.strftime("%H:%M"), "Counter": str(item["count"]), "Timer": f"{int(elapsed)}s"}
        for k, panel in zip(panel_keys, item["panels"]):
            x, y = k % 6 * 95, k // 6 * 95
            draw.rounded_rectangle((x+4, y+7, x+185, y+86), 12, "#102a3c")
            text(k, panel, accent, 19)
            text(k+1, values[panel], "white", 32)
        for k, name in zip((12, 13, 14, 15, 16), ("-1", "+1", "Resume" if item["paused"] else "Pause", "Reset", "Exit")):
            button(k, name)
    else:
        text(0, item["source"].upper(), accent, 14)
        # Keep each line on a single key so bezels never split a prompt.
        title = item["title"]
        words = textwrap.wrap(title, width=10)
        if len(words) > 8:
            words = [title[i:i+10] for i in range(0, len(title), 10)]
        for k, word in zip((1, 2, 3, 4, 6, 7, 8, 9), words):
            text(k, word, size=18)
        text(5, f'{max(0, math.ceil(item["until"]-time.monotonic()))}s', accent)
        if "progress" in item:
            text(10, f'{item["progress"]}%', accent, 26)
            draw.rectangle((0, 180, 569, 187), "#294260")
            if item["progress"]:
                draw.rectangle((0, 180, int(569*item["progress"]/100), 187), accent)
        for i, choice in enumerate(item["choices"]):
            button(12+i, choice)
        button(16, "Dismiss")
        draw.rectangle((0, 0, 569, 284), outline=accent if (frame // 4) % 2 == 0 else "#226069", width=3)
    return {k: image.crop((x, y, x+95, y+95)).resize((82, 82) if k % 6 == 5 else (95, 95))
            for k in range(18) for x, y in [(k % 6 * 95, k // 6 * 95)]}


class LiveDeck:
    def __init__(self, engine, *, simulator=False):
        self.engine = engine
        self.lock = engine._lock
        self.queue = []
        self.history = deque(maxlen=50)
        self.frames = {}
        self.settings = None if simulator else LiveSettings(engine.data_dir / "live-deck.json")
        self.last_seen = {}
        self.down = set()
        self.display_id = None

    def refresh(self):
        for item in self.queue[:]:
            if item["until"] <= time.monotonic():
                self.finish(item, "expired")
        if self.queue or self.frames:
            self.frames = tiles(self.queue[0], self.engine._anim_frame) if self.queue else {}
            previous = self.display_id
            self.display_id = self.queue[0]["id"] if self.queue else None
            if self.settings is not None:
                self.engine.render_all()
                if previous != self.display_id:
                    self.engine._broadcast("live_display", self.display_id)

    def tick(self):
        with self.lock:
            prev_id = self.display_id
            for item in self.queue[:]:
                if item["until"] <= time.monotonic():
                    self.finish(item, "expired")
            active = self.queue[0] if self.queue else None
            changed = (active["id"] if active else None) != prev_id
            if changed or (
                active and (
                    (active["source"] == "canvas" and not active["paused"])
                    or self.engine._anim_frame % 4 == 0
                )
            ):
                self.refresh()

    def finish(self, item, status, answer=None):
        self.queue.remove(item)
        self.history.appendleft(dict(id=item["id"], source=item["source"], title=item["title"],
                                     status=status, answer=answer, time=int(time.time())))

    def restore(self, source, uid=None):
        with self.lock:
            for item in self.queue[:]:
                if item["source"] == source and (uid is None or uid == item["id"]):
                    self.finish(item, "restored")
            self.refresh()

    def post(self, title, choices=None, *, source="python", priority=1, ttl=60, progress=None, uid=None):
        with self.lock:
            choices = [] if choices is None else choices
            if not isinstance(choices, list) or len(choices) > 4:
                raise ValueError("Provide up to four choices")
            options = [label(c, 10) for c in choices]
            if len(set(options)) != len(options):
                raise ValueError("Choices must be distinct")
            item = dict(id=secrets.token_hex(12), source=source, title=label(title), choices=options,
                        priority=number(priority, 0, 2), until=time.monotonic()+number(ttl, 1, 3600))
            if progress is not None:
                item["progress"] = number(progress, 0, 100)
            if uid is not None:
                old = next((q for q in self.queue if q["id"] == uid and q["source"] == source), None)
                if not old or old["choices"]:
                    raise ValueError("No matching active display")
                old.update(item, id=uid)
                item = old
            else:
                if len(self.queue) >= 20:
                    raise ValueError("Deck queue full")
                self.queue.append(item)
            self.queue.sort(key=lambda i: (-i["priority"], not i.get("choices")))
            self.refresh()
            return item["id"]

    def start_canvas(self, spec):
        with self.lock:
            spec = canvas_spec(spec)
            self.restore("canvas")
            if len(self.queue) >= 20:
                raise ValueError("Deck queue full")
            self.queue.append(dict(**spec, source="canvas", priority=-1, id=secrets.token_hex(12),
                                   until=float("inf"), started=time.monotonic(), elapsed=0, paused=False, count=0))
            self.queue.sort(key=lambda i: (-i["priority"], not i.get("choices")))
            self.refresh()

    def press(self, key, uid):
        with self.lock:
            if not self.queue or self.queue[0]["id"] != uid:
                raise ValueError("Display changed")
            item = self.queue[0]
            now = time.monotonic()
            if now >= item["until"]:
                self.refresh()
                return
            if item["source"] == "canvas":
                if key in (12, 13):
                    item["count"] += 1 if key == 13 else -1
                elif key == 14:
                    if not item["paused"]:
                        item["elapsed"] += now - item["started"]
                    item.update(paused=not item["paused"], started=now)
                elif key == 15:
                    item.update(count=0, elapsed=0, started=now)
                elif key == 16:
                    self.finish(item, "closed")
            elif key == 16:
                self.finish(item, "dismissed")
            elif 0 <= key-12 < len(item["choices"]):
                self.finish(item, "answered", item["choices"][key-12])
            self.refresh()

    def result(self, uid, source="python"):
        with self.lock:
            if self.settings is None:
                self.refresh()
            for item in self.history:
                if item["id"] == uid and item["source"] == source:
                    return dict(item)
            if any(q["id"] == uid and q["source"] == source for q in self.queue):
                return {"id": uid, "status": "pending"}
            raise ValueError("Unknown notification")

    def snapshot(self):
        with self.lock:
            settings = self.settings
            return dict(queue=[{k: v for k, v in q.items() if k != "until"} for q in self.queue],
                        history=list(self.history), enabled=list(settings.tokens),
                        prompts="choices" in settings.tokens.get("mcp", {}).get("scopes", ()),
                        permissions={source: record["scopes"] for source, record in settings.tokens.items()},
                        presets=settings.presets, walkthrough=settings.walkthrough, warning=settings.problem,
                        last_seen=self.last_seen.copy())
