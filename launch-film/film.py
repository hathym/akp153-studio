"""AKP153 Studio — 25-second 1080p60 cinematic launch film.

Built with Cinetic Studio 3.1 (Skia + HarfBuzz + NumPy + OpenCV + FFmpeg).
All times are on a 60 fps clock (1,500 frames = 25.0 s), locked to the 150 BPM /
14-beat (336-frame) phrase grid of 'Origami' by Scott Buckley (CC BY 4.0).

Usage:
  python film.py --sheet work/poses.png
  python film.py --still work/frame.png --frame 740
  python film.py --movie work/preview.mp4 --height 540 --samples 1
  python film.py --movie akp153-studio-launch.mp4 --mix
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import threading
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# Cinetic Studio helper modules are vendored in vendor/ (MIT, see vendor/LICENSE.txt).
# Override with CINETIC_STUDIO_SCRIPTS to use a local install instead.
SKILL_SCRIPTS = Path(os.environ.get("CINETIC_STUDIO_SCRIPTS", ROOT / "vendor"))
if str(SKILL_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SKILL_SCRIPTS))

import cv2
import fx
import graphic as g
import kinetic as kt
import lettering as lt
import motion
import numpy as np
import skia as sk
import stage as st

FPS = 60
SECONDS = 25.0
TOTAL_FRAMES = int(FPS * SECONDS)  # 1500
WIDTH, HEIGHT = 1920, 1080

# Exact brand palette from docs/landing.css, docs/deck.svg, and Studio UI
PAPER = 0xFFF8F7F2
PAPER_DOT = 0xFFCBC9BD
PAPER_MUTED = 0xFF585852
PAPER_LINE = 0xFFD5D4CB
PAPER_PILL = 0xFFEAE9E2

INK = 0xFF1B1B19
DARK_BG = 0xFF141416
DARK_SURFACE = 0xFF1E1F23
CHASSIS_TOP = 0xFF343437
CHASSIS_MID = 0xFF1C1C1E
CHASSIS_BOT = 0xFF272729
CHASSIS_MARK = 0xFF20201F
TILE_TOP = 0xFF23242A
TILE_BOT = 0xFF111216
TILE_RIM = 0xFF0A0A0C
CREAM = 0xFFFFFDF5

VERMILION = 0xFFFF572B
VERMILION_MARK = 0xFFFF5626
MINT = 0xFF73EEB2
SKY = 0xFF58B8FF
GOLD = 0xFFFFCE67
LILAC = 0xFFC49AFF
CORAL = 0xFFFF6154
NAVY = 0xFF102034
NAVY_HI = 0xFF162C46
MUTED_DARK = 0xFF9E9D98

FONT_SANS = str(ROOT / "fonts" / "DMSans.ttf")
FONT_MONO = str(ROOT / "fonts" / "CascadiaCode.ttf")

POSES = (
    26, 86, 156, 206,
    274, 336, 404, 502,
    562, 696, 760, 822,
    892, 968, 1068, 1218,
    1292, 1332, 1364, 1450,
)

# Real cut boundaries where motion blur should never straddle
CUTS = (336, 672, 1008)


# ---------------------------------------------------------------------------
# Easing & Skia helpers
# ---------------------------------------------------------------------------

def ease(f: float, a: float, b: float) -> float:
    if b <= a:
        return 1.0 if f >= b else 0.0
    v = max(0.0, min(1.0, (f - a) / (b - a)))
    return v * v * v * (10.0 + v * (6.0 * v - 15.0))


def ease_out(f: float, a: float, b: float) -> float:
    if b <= a:
        return 1.0 if f >= b else 0.0
    v = max(0.0, min(1.0, (f - a) / (b - a)))
    return 1.0 - (1.0 - v) ** 3


def ease_in_out(f: float, a: float, b: float) -> float:
    if b <= a:
        return 1.0 if f >= b else 0.0
    v = max(0.0, min(1.0, (f - a) / (b - a)))
    return v * v * (3.0 - 2.0 * v)


def spring(f: float, a: float, b: float, over: float = 0.06) -> float:
    if f <= a:
        return 0.0
    if f >= b:
        return 1.0
    u = (f - a) / (b - a)
    return 1.0 - math.exp(-6.5 * u) * math.cos(math.pi * 1.35 * u) * (1.0 - u) + over * math.sin(math.pi * u) * (1.0 - u)


def mix_color(a: int, b: int, p: float) -> int:
    p = max(0.0, min(1.0, p))
    out = 0
    for shift in (0, 8, 16, 24):
        va = (a >> shift) & 0xFF
        vb = (b >> shift) & 0xFF
        out |= round(va + (vb - va) * p) << shift
    return out


def with_alpha(col: int, a: float) -> int:
    alpha = max(0, min(255, round(a * 255)))
    return (col & 0x00FFFFFF) | (alpha << 24)


def paint(col: int, stroke: float = 0.0, cap=sk.Paint.kRound_Cap, join=sk.Paint.kRound_Join) -> sk.Paint:
    p = sk.Paint(AntiAlias=True, Color=col)
    if stroke > 0:
        p.setStyle(sk.Paint.kStroke_Style)
        p.setStrokeWidth(stroke)
        p.setStrokeCap(cap)
        p.setStrokeJoin(join)
    return p


def rrect(x: float, y: float, w: float, h: float, r: float) -> sk.RRect:
    return sk.RRect.MakeRectXY(sk.Rect.MakeXYWH(x, y, w, h), r, r)


@contextmanager
def local(canvas: sk.Canvas, x: float = 0.0, y: float = 0.0, scale: float | tuple[float, float] = 1.0, angle: float = 0.0):
    canvas.save()
    try:
        if x or y:
            canvas.translate(x, y)
        if angle:
            canvas.rotate(angle)
        if scale != 1.0:
            sx, sy = scale if isinstance(scale, tuple) else (scale, scale)
            canvas.scale(sx, sy)
        yield
    finally:
        canvas.restore()


# ---------------------------------------------------------------------------
# Vector Icon Library (matching docs/landing.js & Studio UI)
# ---------------------------------------------------------------------------

def draw_icon(canvas: sk.Canvas, name: str, cx: float, cy: float, size: float, col: int, filled: bool = False):
    """Draw crisp 24x24-normalized stroke/fill icons centered at (cx, cy)."""
    s = size / 24.0
    sw = max(1.8, 2.2)
    p_stroke = paint(col, sw)
    p_fill = paint(col)

    with local(canvas, cx - 12 * s, cy - 12 * s, s):
        if name == "rec":
            canvas.drawCircle(12, 12, 6.2, p_fill)
            if filled:
                canvas.drawCircle(12, 12, 9.2, paint(with_alpha(col, 0.35), 1.8))
        elif name == "stream":
            for r in (5.0, 9.0):
                arc1 = sk.Path()
                arc1.addArc(sk.Rect.MakeXYWH(12 - r, 12 - r, 2 * r, 2 * r), -145, 110)
                canvas.drawPath(arc1, p_stroke)
            canvas.drawCircle(12, 17, 1.8, p_fill)
        elif name == "cam":
            canvas.drawRRect(rrect(2.5, 6, 13, 12, 2.2), p_stroke)
            tri = sk.Path().moveTo(15.5, 10.2).lineTo(21.5, 7).lineTo(21.5, 17).lineTo(15.5, 13.8).close()
            canvas.drawPath(tri, p_stroke)
        elif name == "mic":
            canvas.drawRRect(rrect(9, 3, 6, 11, 3), p_stroke)
            arc = sk.Path()
            arc.addArc(sk.Rect.MakeXYWH(5, 4, 14, 14), 0, 180)
            canvas.drawPath(arc, p_stroke)
            canvas.drawLine(12, 18, 12, 21.5, p_stroke)
        elif name == "speaker":
            body = sk.Path().moveTo(11, 5).lineTo(6, 9).lineTo(3, 9).lineTo(3, 15).lineTo(6, 15).lineTo(11, 19).close()
            canvas.drawPath(body, p_stroke)
            for r in (4.5, 8.2):
                arc = sk.Path()
                arc.addArc(sk.Rect.MakeXYWH(12.5 - r, 12 - r, 2 * r, 2 * r), -45, 90)
                canvas.drawPath(arc, p_stroke)
        elif name == "scene":
            canvas.drawRRect(rrect(3, 4, 18, 12, 2), p_stroke)
            canvas.drawLine(8, 20, 16, 20, p_stroke)
            canvas.drawLine(12, 16, 12, 20, p_stroke)
        elif name == "studio":
            canvas.drawRRect(rrect(3, 4, 18, 16, 2), p_stroke)
            canvas.drawLine(12, 4, 12, 20, p_stroke)
        elif name == "moon":
            path = sk.Path()
            path.moveTo(19.5, 14.5)
            path.arcTo(sk.Rect.MakeXYWH(4, 3.5, 16, 16), 30, 250, False)
            path.quadTo(12.5, 12.5, 19.5, 14.5)
            path.close()
            canvas.drawPath(path, p_stroke)
        elif name == "score":
            canvas.drawLine(12, 4.5, 12, 19.5, paint(col, 2.6))
            canvas.drawLine(4.5, 12, 19.5, 12, paint(col, 2.6))
        elif name == "chapter":
            b = sk.Path().moveTo(6, 3.5).lineTo(18, 3.5).lineTo(18, 20.5).lineTo(12, 16.5).lineTo(6, 20.5).close()
            canvas.drawPath(b, p_stroke)
        elif name == "snap":
            canvas.drawRRect(rrect(2.5, 7, 19, 13, 2.2), p_stroke)
            canvas.drawCircle(12, 13.5, 3.2, p_stroke)
        elif name == "term":
            canvas.drawRRect(rrect(3, 4, 18, 16, 2.2), p_stroke)
            ch = sk.Path().moveTo(7, 9.5).lineTo(10.5, 12).lineTo(7, 14.5)
            canvas.drawPath(ch, p_stroke)
            canvas.drawLine(12.5, 14.5, 17, 14.5, p_stroke)
        elif name == "python":
            l = sk.Path().moveTo(8, 7).lineTo(3.5, 12).lineTo(8, 17)
            r = sk.Path().moveTo(16, 7).lineTo(20.5, 12).lineTo(16, 17)
            canvas.drawPath(l, p_stroke)
            canvas.drawPath(r, p_stroke)
            canvas.drawLine(13.8, 4.5, 10.2, 19.5, p_stroke)
        elif name == "folder":
            f = sk.Path().moveTo(3, 7).lineTo(9.5, 7).lineTo(11.5, 9).lineTo(21, 9).lineTo(21, 19).lineTo(3, 19).close()
            canvas.drawPath(f, p_stroke)
        elif name == "cut":
            z = sk.Path().moveTo(13, 2.5).lineTo(4, 13.5).lineTo(12, 13.5).lineTo(11, 21.5).lineTo(20, 10.5).lineTo(12, 10.5).close()
            canvas.drawPath(z, p_stroke)
        elif name == "play":
            tri = sk.Path().moveTo(7, 4.5).lineTo(19.5, 12).lineTo(7, 19.5).close()
            canvas.drawPath(tri, p_fill if filled else p_stroke)
        elif name == "prev":
            tri = sk.Path().moveTo(18.5, 19).lineTo(9.5, 12).lineTo(18.5, 5).close()
            canvas.drawPath(tri, p_stroke)
            canvas.drawLine(5.5, 5.5, 5.5, 18.5, p_stroke)
        elif name == "next":
            tri = sk.Path().moveTo(5.5, 5).lineTo(14.5, 12).lineTo(5.5, 19).close()
            canvas.drawPath(tri, p_stroke)
            canvas.drawLine(18.5, 5.5, 18.5, 18.5, p_stroke)
        elif name == "hook":
            canvas.drawRRect(rrect(4, 9, 9, 6, 3), p_stroke)
            canvas.drawRRect(rrect(11, 9, 9, 6, 3), p_stroke)
        elif name == "globe":
            canvas.drawCircle(12, 12, 8.5, p_stroke)
            canvas.drawLine(3.5, 12, 20.5, 12, p_stroke)
            canvas.drawOval(sk.Rect.MakeXYWH(8, 3.5, 8, 17), p_stroke)
        elif name == "clip":
            canvas.drawRRect(rrect(8, 3, 8, 4, 1.2), p_stroke)
            canvas.drawRRect(rrect(5, 6, 14, 15, 2), p_stroke)
        elif name == "spark":
            sp = (
                sk.Path()
                .moveTo(12, 3)
                .lineTo(14.2, 9.8)
                .lineTo(21, 12)
                .lineTo(14.2, 14.2)
                .lineTo(12, 21)
                .lineTo(9.8, 14.2)
                .lineTo(3, 12)
                .lineTo(9.8, 9.8)
                .close()
            )
            canvas.drawPath(sp, p_stroke)
        elif name == "volDown":
            body = sk.Path().moveTo(11, 5).lineTo(6, 9).lineTo(3, 9).lineTo(3, 15).lineTo(6, 15).lineTo(11, 19).close()
            canvas.drawPath(body, p_stroke)
            canvas.drawLine(15.5, 12, 21, 12, p_stroke)
        elif name == "volUp":
            body = sk.Path().moveTo(11, 5).lineTo(6, 9).lineTo(3, 9).lineTo(3, 15).lineTo(6, 15).lineTo(11, 19).close()
            canvas.drawPath(body, p_stroke)
            canvas.drawLine(15, 12, 21, 12, p_stroke)
            canvas.drawLine(18, 9, 18, 15, p_stroke)
        elif name == "sun":
            canvas.drawCircle(12, 12, 4, p_stroke)
            for k in range(8):
                ang = k * math.pi / 4
                canvas.drawLine(
                    12 + 6.5 * math.cos(ang),
                    12 + 6.5 * math.sin(ang),
                    12 + 9.2 * math.cos(ang),
                    12 + 9.2 * math.sin(ang),
                    p_stroke,
                )
        elif name == "clock":
            canvas.drawCircle(12, 12, 8.5, p_stroke)
            canvas.drawLine(12, 7.5, 12, 12, p_stroke)
            canvas.drawLine(12, 12, 15.5, 14, p_stroke)
        elif name == "cloud":
            canvas.drawRRect(rrect(4, 10, 16, 6.5, 3.2), p_stroke)
            canvas.drawCircle(10, 10, 3.6, p_stroke)
            canvas.drawLine(8, 19, 7, 21, p_stroke)
            canvas.drawLine(12, 19, 11, 21, p_stroke)
            canvas.drawLine(16, 19, 15, 21, p_stroke)
        elif name == "plugin":
            canvas.drawRRect(rrect(5, 5, 14, 14, 3), p_stroke)
            canvas.drawCircle(12, 12, 3, p_fill)
        elif name == "check":
            ch = sk.Path().moveTo(5.5, 12.5).lineTo(10, 17).lineTo(18.5, 7.5)
            canvas.drawPath(ch, paint(col, 2.8))


# ---------------------------------------------------------------------------
# Profile Key Definitions (matching docs/landing.js)
# ---------------------------------------------------------------------------

PROFILES = {
    "Stream": [
        ("Record", "rec", CORAL), ("Go live", "stream", MINT), ("Camera", "cam", SKY),
        ("Mic", "mic", GOLD), ("Audio", "speaker", LILAC),
        ("Main", "scene", MINT), ("Chat", "studio", SKY), ("BRB", "moon", LILAC),
        ("Score", "score", GOLD), ("Marker", "chapter", CORAL),
        ("Snapshot", "snap", SKY), ("Terminal", "term", MINT), ("Script", "python", GOLD),
        ("Vol -", "volDown", LILAC), ("Vol +", "volUp", LILAC),
    ],
    "Dev": [
        ("Terminal", "term", MINT), ("Project", "folder", GOLD), ("Script", "python", SKY),
        ("Build", "cut", LILAC), ("Tests", "play", MINT),
        ("Webhook", "hook", CORAL), ("Localhost", "globe", SKY), ("Paste", "clip", GOLD),
        ("Prompt", "spark", LILAC), ("Snapshot", "snap", SKY),
        ("Back", "prev", SKY), ("Play", "play", MINT), ("Next", "next", SKY),
        ("Vol -", "volDown", GOLD), ("Vol +", "volUp", GOLD),
    ],
    "Media": [
        ("Back", "prev", SKY), ("Play", "play", MINT), ("Next", "next", SKY),
        ("Vol -", "volDown", GOLD), ("Vol +", "volUp", GOLD),
        ("Mic", "mic", GOLD), ("Audio", "speaker", LILAC), ("Camera", "cam", SKY),
        ("Snapshot", "snap", MINT), ("Record", "rec", CORAL),
        ("Browser", "globe", SKY), ("Music", "folder", GOLD), ("Movies", "folder", LILAC),
        ("Dim", "moon", SKY), ("Bright", "sun", GOLD),
    ],
}

PROMPT_LABELS = [
    "MCP", "Which", "tests", "should", "I run?",
    "", "", "", "", "",
    "Fast", "Full", "", "", "Dismiss",
]


# ---------------------------------------------------------------------------
# Film Director Class
# ---------------------------------------------------------------------------

class LaunchFilm:
    def __init__(self):
        lt.check_face(FONT_SANS)
        self.sans = FONT_SANS
        self.mono = FONT_MONO
        self._text_cache: dict[tuple, lt.Placed] = {}

        # Pre-shape all editorial lines with DM Sans (real HarfBuzz kerning & opsz)
        self.h_open = self._shape_sans("18 LCD keys.", 104, 960, 540, wght=540, tracking=-0.03)
        self.p_open = kt.Phrase(self.h_open, ["18", "LCD", "keys."])

        self.h_live = self._shape_sans("All live.", 84, 960, 156, wght=540, tracking=-0.03)
        self.p_live = kt.Phrase(self.h_live, ["All", "live."])

        self.h_widgets = self._shape_sans("Layer live data on any key.", 76, 960, 152, wght=500, tracking=-0.025)
        self.p_widgets = kt.Phrase(self.h_widgets, ["Layer", "live data", "on any key."])

        self.h_breadth = self._shape_sans("OBS, scripts, 220+ plugins.", 76, 960, 152, wght=500, tracking=-0.025)
        self.p_breadth = kt.Phrase(self.h_breadth, ["OBS, scripts,", "220+ plugins."])

        self.h_mcp = self._shape_sans("Your agent asks on the deck.", 76, 960, 152, wght=500, tracking=-0.025)
        self.p_mcp = kt.Phrase(self.h_mcp, ["Your agent", "asks", "on the deck."])

        self.h_passed = self._shape_sans("12 passed. Shortcuts back.", 76, 960, 152, wght=500, tracking=-0.025)
        self.p_passed = kt.Phrase(self.h_passed, ["12 passed.", "Shortcuts back."])

        self.h_profiles = self._shape_sans("One deck. Every workflow.", 78, 960, 152, wght=520, tracking=-0.026)
        self.p_profiles = kt.Phrase(self.h_profiles, ["One deck.", "Every", "workflow."])

        self.h_os = self._shape_sans("Windows. Linux. macOS.", 82, 960, 154, wght=520, tracking=-0.025)
        self.p_os = kt.Phrase(self.h_os, ["Windows.", "Linux.", "macOS."])

        # Final lockup (mark + wordmark optically centered as one unit)
        self.brand_word = self._shape_sans("AKP153 Studio.", 116, 0, 0, align=0.0, wght=560, tracking=-0.035)
        self.brand_dot = self.brand_word.select(".")
        self.brand_spans = motion.row([134.0, self.brand_word], 960.0, gap=40.0)
        self.brand_sub = self._shape_sans("Free and open source  ·  akp153.stream", 38, 960, 636, wght=440, tracking=-0.01)

        # Precompute Halftone fields for Paper <-> Dark crossings
        yy, xx = np.indices((HEIGHT, WIDTH), dtype=np.float32)
        order_fwd = (1.0 - xx / WIDTH) * 0.72 + (yy / HEIGHT) * 0.28 + 0.035 * np.sin(yy * 7.0 / HEIGHT)
        self.halftone_to_dark = fx.Halftone(order_fwd, cell=14, spread=0.14)
        order_rev = (xx / WIDTH) * 0.72 + (1.0 - yy / HEIGHT) * 0.28 + 0.035 * np.sin(yy * 7.0 / HEIGHT)
        self.halftone_to_paper = fx.Halftone(order_rev, cell=14, spread=0.14)
        # Protect the editorial reading strip near y=152 so type edge stays razor-sharp
        self.type_protect = np.clip((118.0 - np.abs(yy - 152.0)) / 42.0, 0.0, 1.0).astype(np.float32)

        # Subtle dot-matrix background image for Paper (from landing.css)
        self.paper_plate = self._build_paper_bg()

        # Thread-local Skia surfaces & text cache so multi-threaded rendering is 100% race-free
        self._tls = threading.local()

    def _surfaces(self) -> tuple[sk.Surface, sk.Surface]:
        surfs = getattr(self._tls, "surfs", None)
        if surfs is None:
            surfs = (sk.Surface(WIDTH, HEIGHT), sk.Surface(WIDTH, HEIGHT))
            self._tls.surfs = surfs
        return surfs

    def _shape_sans(self, text: str, size: float, x: float, y: float, align: float = 0.5, wght: int = 500, tracking: float = -0.02) -> lt.Placed:
        return lt.shape(
            self.sans,
            text,
            tracking=tracking,
            axes={"wght": wght, "opsz": min(40, max(12, int(size * 0.5)))},
            features={"tnum": True},
        ).place(size, x, y, align=align, center_ink=True)

    def _text(self, text: str, size: float, x: float, y: float, align: float = 0.5, mono: bool = False, wght: int = 550, tracking: float = -0.01) -> lt.Placed:
        key = (text, round(size, 1), round(x, 1), round(y, 1), align, mono, wght, tracking)
        hit = self._text_cache.get(key)
        if hit is None:
            font = self.mono if mono else self.sans
            axes = {"wght": wght} if mono else {"wght": wght, "opsz": min(40, max(10, int(size)))}
            hit = lt.shape(font, text, tracking=tracking, axes=axes, features={"tnum": True}).place(
                size, x, y, align=align, center_ink=True
            )
            if len(self._text_cache) > 2500:
                self._text_cache.clear()
            self._text_cache[key] = hit
        return hit

    def _draw_text(self, canvas: sk.Canvas, text: str, size: float, x: float, y: float, col: int, align: float = 0.5, mono: bool = False, wght: int = 550, tracking: float = -0.01):
        if not text:
            return
        placed = self._text(text, size, x, y, align=align, mono=mono, wght=wght, tracking=tracking)
        canvas.drawPath(placed.path, paint(col))

    def _build_paper_bg(self) -> sk.Image:
        surf = sk.Surface(WIDTH, HEIGHT)
        c = surf.getCanvas()
        c.clear(PAPER)
        # Subtle editorial radial dot field centered behind the deck
        dot_paint = paint(with_alpha(PAPER_DOT, 0.52))
        for y in range(210, 990, 26):
            for x in range(260, 1660, 26):
                dx = (x - 960.0) / 680.0
                dy = (y - 610.0) / 380.0
                d = dx * dx + dy * dy
                if d < 1.0:
                    a = max(0.0, 1.0 - d)
                    dot_paint.setColor(with_alpha(PAPER_DOT, 0.45 * a))
                    c.drawCircle(x, y, 1.45, dot_paint)
        return surf.makeImageSnapshot()

    # -----------------------------------------------------------------------
    # Hardware Deck Geometry (canonical 1160 x 590 local coordinates centered at 0,0)
    # -----------------------------------------------------------------------

    DECK_W = 1120.0
    DECK_H = 576.0

    def _deck_tile_rect(self, col: int, row: int) -> tuple[float, float, float, float]:
        """Return (x, y, w, h) in deck-local coords centered at (0, 0) for 5x3 main grid."""
        pad_x, pad_y = 54.0, 56.0
        gap = 18.0
        tile = 144.0
        x0 = -self.DECK_W / 2 + pad_x
        y0 = -self.DECK_H / 2 + pad_y + 10.0
        return (x0 + col * (tile + gap), y0 + row * (tile + gap), tile, tile)

    def _deck_side_rect(self) -> tuple[float, float, float, float]:
        """Return (x, y, w, h) for the right-side 3-panel LCD strip."""
        x0, y0, tw, th = self._deck_tile_rect(4, 0)
        sx = x0 + tw + 26.0
        sw = self.DECK_W / 2 - 54.0 - sx
        sh = 3 * th + 2 * 18.0
        return (sx, y0, sw, sh)

    def _draw_chassis(self, canvas: sk.Canvas, on_dark: bool = False, show_cord: bool = True, header_right: str = "18/18", opacity: float = 1.0):
        w, h = self.DECK_W, self.DECK_H
        rx, ry = -w / 2, -h / 2
        rad = 46.0

        # Clean anodized USB-C port collar on top rear bezel (never crosses the headline plane!)
        if show_cord and opacity > 0.05:
            canvas.drawRRect(rrect(-22, ry - 14, 44, 18, 5), paint(with_alpha(0xFF28282C, opacity)))
            canvas.drawRRect(rrect(-14, ry - 12, 28, 6, 3), paint(with_alpha(0xFF4C4C52, 0.65 * opacity)))

        # Grounded contact shadow
        if not on_dark:
            sh = paint(with_alpha(0xFF201D17, 0.24 * opacity))
            sh.setMaskFilter(sk.MaskFilter.MakeBlur(sk.kNormal_BlurStyle, 28))
            canvas.drawRRect(rrect(rx + 6, ry + 28, w - 12, h, rad), sh)
            sh2 = paint(with_alpha(0xFF101010, 0.34 * opacity))
            sh2.setMaskFilter(sk.MaskFilter.MakeBlur(sk.kNormal_BlurStyle, 8))
            canvas.drawRRect(rrect(rx + 2, ry + 12, w - 4, h, rad), sh2)
        else:
            sh = paint(with_alpha(0xFF000000, 0.55 * opacity))
            sh.setMaskFilter(sk.MaskFilter.MakeBlur(sk.kNormal_BlurStyle, 30))
            canvas.drawRRect(rrect(rx, ry + 18, w, h, rad), sh)

        # Chassis outer rim lip
        canvas.drawRRect(rrect(rx, ry + 7, w, h, rad), paint(with_alpha(0xFF0D0D0F, opacity)))

        # Matte anodized body gradient
        body_paint = sk.Paint(AntiAlias=True)
        body_paint.setShader(
            sk.GradientShader.MakeLinear(
                [(rx, ry), (rx + w, ry + h)],
                [with_alpha(CHASSIS_TOP, opacity), with_alpha(CHASSIS_MID, opacity), with_alpha(CHASSIS_BOT, opacity)],
                [0.0, 0.58, 1.0],
            )
        )
        canvas.drawRRect(rrect(rx, ry, w, h, rad), body_paint)

        # Crisp bevel highlight
        canvas.drawRRect(rrect(rx + 2, ry + 2, w - 4, h - 4, rad - 2), paint(with_alpha(0xFF545458, 0.55 * opacity), 2.0))

        # Micro silkscreen labels on top bezel
        if opacity > 0.35:
            self._draw_text(canvas, "AJAZZ · AKP153", 14.5, rx + 58, ry + 32, with_alpha(0xFF8C8C92, opacity), align=0.0, mono=True, wght=500, tracking=0.08)
            if header_right:
                self._draw_text(canvas, header_right, 14.5, rx + w - 58, ry + 32, with_alpha(0xFF7D7D84, opacity), align=1.0, mono=True, wght=500)

    def _draw_key_tile(
        self,
        canvas: sk.Canvas,
        rect: tuple[float, float, float, float],
        label: str,
        icon: str,
        accent: int,
        pressed: float = 0.0,
        active: bool = False,
        reveal: float = 1.0,
        sublabel: str = "",
    ):
        x, y, w, h = rect
        if reveal <= 0.01:
            return
        cx, cy = x + w / 2, y + h / 2
        sc = (1.0 - 0.055 * pressed) * (0.86 + 0.14 * reveal)
        dy = 4.5 * pressed

        # Recessed key well
        canvas.drawRRect(rrect(x - 3, y - 3, w + 6, h + 6, 20), paint(with_alpha(TILE_RIM, reveal)))

        with local(canvas, cx, cy + dy, sc):
            lx, ly = -w / 2, -h / 2
            rad = 17.0
            # Tile face gradient
            face = sk.Paint(AntiAlias=True)
            c_top = 0xFF2B2C32 if (active or pressed > 0.1) else TILE_TOP
            c_bot = 0xFF18191E if (active or pressed > 0.1) else TILE_BOT
            face.setShader(sk.GradientShader.MakeLinear([(lx, ly), (lx + w, ly + h)], [with_alpha(c_top, reveal), with_alpha(c_bot, reveal)]))
            canvas.drawRRect(rrect(lx, ly, w, h, rad), face)

            # Active glow wash inside tile
            if active or pressed > 0.05:
                wash = max(0.14 if active else 0.0, 0.28 * pressed)
                canvas.drawRRect(rrect(lx + 1, ly + 1, w - 2, h - 2, rad - 1), paint(with_alpha(accent, wash * reveal)))

            # Crisp rim border
            rim_col = with_alpha(accent, (0.95 if (active or pressed > 0.1) else 0.34) * reveal)
            rim_w = 3.2 if (active or pressed > 0.1) else 1.8
            canvas.drawRRect(rrect(lx + 1, ly + 1, w - 2, h - 2, rad - 1), paint(rim_col, rim_w))

            # Subtle icon glow
            if active or pressed > 0.1:
                glow = paint(with_alpha(accent, 0.35 * reveal))
                glow.setMaskFilter(sk.MaskFilter.MakeBlur(sk.kNormal_BlurStyle, 14))
                canvas.drawCircle(0, -14, 20, glow)

            draw_icon(canvas, icon, 0, -14, 46, with_alpha(accent, reveal), filled=(icon == "rec" and active))
            self._draw_text(canvas, label, 18.5, 0, 36 if not sublabel else 28, with_alpha(CREAM, reveal), wght=600)
            if sublabel:
                self._draw_text(canvas, sublabel, 13.5, 0, 50, with_alpha(accent, 0.9 * reveal), mono=True, wght=600)

    def _draw_side_lcd(
        self,
        canvas: sk.Canvas,
        clock_str: str = "21:58",
        date_str: str = "TUE 29",
        mid_label: str = "SCORE",
        mid_val: str = "0",
        mid_level: float = 0.24,
        mid_color: int = MINT,
        bot_label: str = "SESSION",
        bot_val: str = "00:00",
        bot_status: str = "STANDBY",
        bot_color: int = VERMILION,
        reveal: float = 1.0,
        mcp_mode: bool = False,
    ):
        sx, sy, sw, sh = self._deck_side_rect()
        if reveal <= 0.01:
            return
        # Recessed bezel well
        canvas.drawRRect(rrect(sx - 3, sy - 3, sw + 6, sh + 6, 20), paint(with_alpha(TILE_RIM, reveal)))
        bg = NAVY if mcp_mode else 0xFF101114
        canvas.drawRRect(rrect(sx, sy, sw, sh, 17), paint(with_alpha(bg, reveal)))
        rim_col = with_alpha(MINT if mcp_mode else 0xFF3A3B42, (0.75 if mcp_mode else 0.45) * reveal)
        canvas.drawRRect(rrect(sx + 1, sy + 1, sw - 2, sh - 2, 16), paint(rim_col, 2.0))

        # 3 equal cells
        cell_h = sh / 3.0
        cx = sx + sw / 2
        for k in (1, 2):
            div_y = sy + k * cell_h
            canvas.drawLine(sx + 12, div_y, sx + sw - 12, div_y, paint(with_alpha(0xFF32343A, reveal), 1.5))

        # Top cell: Clock or MCP status
        cy0 = sy + cell_h * 0.5
        if mcp_mode:
            self._draw_text(canvas, "LIVE", 15, cx, cy0 - 26, with_alpha(MINT, reveal), mono=True, wght=700)
            self._draw_text(canvas, "DECK", 24, cx, cy0 + 2, with_alpha(CREAM, reveal), mono=True, wght=700)
            self._draw_text(canvas, "MCP 1.8", 13.5, cx, cy0 + 32, with_alpha(0xFF9DB7CF, reveal), mono=True, wght=500)
        else:
            self._draw_text(canvas, clock_str, 30, cx, cy0 - 12, with_alpha(CREAM, reveal), mono=True, wght=700)
            self._draw_text(canvas, date_str, 15, cx, cy0 + 24, with_alpha(0xFFBFBDB8, reveal), mono=True, wght=600)

        # Middle cell: Score / CPU + segmented bar
        cy1 = sy + cell_h * 1.5
        self._draw_text(canvas, mid_label, 14, cx, cy1 - 36, with_alpha(0xFFBFBDB8, reveal), mono=True, wght=600)
        self._draw_text(canvas, mid_val, 30, cx, cy1 - 4, with_alpha(CREAM, reveal), mono=True, wght=700)
        # Segmented bar (8 segments)
        bar_w = sw - 34
        bar_x = sx + 17
        bar_y = cy1 + 26
        seg_n = 8
        seg_gap = 4.0
        seg_w = (bar_w - (seg_n - 1) * seg_gap) / seg_n
        lit = round(mid_level * seg_n)
        for i in range(seg_n):
            col = mid_color if i < lit else 0xFF33353A
            canvas.drawRRect(rrect(bar_x + i * (seg_w + seg_gap), bar_y, seg_w, 16, 3), paint(with_alpha(col, reveal)))

        # Bottom cell: Session timer / REC status
        cy2 = sy + cell_h * 2.5
        self._draw_text(canvas, bot_label, 14, cx, cy2 - 36, with_alpha(0xFFBFBDB8, reveal), mono=True, wght=600)
        self._draw_text(canvas, bot_val, 29, cx, cy2 - 4, with_alpha(CREAM, reveal), mono=True, wght=700)
        self._draw_text(canvas, bot_status, 16, cx, cy2 + 30, with_alpha(bot_color, reveal), mono=True, wght=700)

    # -----------------------------------------------------------------------
    # ACT I (0 .. 336): "18 LCD keys." -> "All live." + Tactile OBS & Score Press
    # -----------------------------------------------------------------------

    def draw_act1(self, canvas: sk.Canvas, f: float):
        canvas.drawImage(self.paper_plate, 0, 0)

        # Phase 1A (0..136): "18 LCD keys." centered, with crisp subtle 18-key schematic pulse behind
        if f < 138:
            # Subtle 5x3 + 3 architectural key grid drafts in around the phrase (leaving center clear!)
            grid_in = ease(f, 18, 56) * (1.0 - ease(f, 112, 136))
            if grid_in > 0.01:
                with local(canvas, 960, 540, 1.0 + 0.04 * (1.0 - grid_in)):
                    for row in range(3):
                        for col in range(5):
                            x, y, w, h = self._deck_tile_rect(col, row)
                            # Keep central reading corridor quiet during title read
                            if row == 1 and 1 <= col <= 3:
                                continue
                            d = (col + row) * 2.2
                            a = ease(f, 18 + d, 42 + d) * (1.0 - ease(f, 110, 134))
                            if a > 0.01:
                                canvas.drawRRect(rrect(x, y, w, h, 18), paint(with_alpha(PAPER_LINE, 0.72 * a), 2.2))
                    sx, sy, sw, sh = self._deck_side_rect()
                    a_s = ease(f, 34, 58) * (1.0 - ease(f, 110, 134))
                    if a_s > 0.01:
                        canvas.drawRRect(rrect(sx, sy, sw, sh, 18), paint(with_alpha(VERMILION, 0.48 * a_s), 2.6))

            # Balanced opening phrase: "18" (vermilion) "LCD" "keys."
            out_up = ease(f, 108, 134)
            with local(canvas, 0, -34 * out_up):
                fade = 1.0 - out_up
                for i, group in enumerate(self.p_open.read(f, [4, 14, 24], half=2.6, offset=(0, 22), balance=True, lead=3, move=14)):
                    col = VERMILION if i == 0 else INK
                    group.draw(canvas, with_alpha(col, fade), blur=3.0 if out_up < 0.05 else 0.0)

        # Phase 1B (118..336): "All live." at editorial top + Physical AKP153 deck rises & responds!
        if f >= 114:
            # Headline: "All live."
            head_out = ease(f, 314, 336)
            for i, group in enumerate(self.p_live.read(f, [126, 140], half=2.6, offset=(0, 20), balance=True, lead=6, move=12)):
                col = VERMILION if i == 1 else INK
                group.draw(canvas, with_alpha(col, 1.0 - head_out))

            # Deck rise with slight landing.css hero tilt (-3.2 deg -> 0 deg)
            deck_p = spring(f, 118, 166, over=0.03)
            deck_y = st.mix(1180.0, 628.0, deck_p)
            deck_angle = st.mix(-3.2, 0.0, ease(f, 128, 184))
            deck_scale = st.mix(0.88, 0.94, ease(f, 118, 170))

            # Tactile presses:
            # 1) Record key (col=0, row=0) pressed at frame 192
            rec_press = ease(f, 188, 194) * (1.0 - ease(f, 196, 208))
            rec_active = f >= 192
            # 2) Score key (col=3, row=1) pressed at frame 258
            score_press = ease(f, 254, 260) * (1.0 - ease(f, 262, 274))
            score_val = 2 if f >= 258 else (1 if f >= 216 else 0)
            rec_secs = int(max(0, (f - 192) // 30)) if rec_active else 0  # brisk live tick visible in shot

            with local(canvas, 960, deck_y, deck_scale, deck_angle):
                self._draw_chassis(canvas, on_dark=False, show_cord=True, header_right="Stream · 18/18")
                keys = PROFILES["Stream"]
                for idx, (name, icon, accent) in enumerate(keys):
                    col_i, row_i = idx % 5, idx // 5
                    rect = self._deck_tile_rect(col_i, row_i)
                    # Diagonal boot ripple
                    k_rev = ease(f, 130 + (col_i + row_i) * 3.0, 148 + (col_i + row_i) * 3.0)
                    pr = rec_press if idx == 0 else (score_press if idx == 8 else 0.0)
                    act = (idx == 0 and rec_active) or (idx == 5) or (idx == 8 and score_val > 0)
                    lbl = "Recording" if (idx == 0 and rec_active) else (f"Score {score_val}" if idx == 8 else name)
                    sub = f"00:0{rec_secs}" if (idx == 0 and rec_active) else ""
                    self._draw_key_tile(canvas, rect, lbl, icon, accent, pressed=pr, active=act, reveal=k_rev, sublabel=sub)

                side_rev = ease(f, 146, 166)
                self._draw_side_lcd(
                    canvas,
                    clock_str="21:58",
                    date_str="TUE 29",
                    mid_label="SCORE",
                    mid_val=str(score_val),
                    mid_level=0.12 + 0.34 * score_val,
                    mid_color=MINT,
                    bot_label="SESSION",
                    bot_val=f"00:0{rec_secs}" if rec_active else "00:00",
                    bot_status="REC ●" if rec_active else "STANDBY",
                    bot_color=CORAL if rec_active else VERMILION,
                    reveal=side_rev,
                )

                # Tactile tap indicator ring on key contacts (subtle, crisp, disappears cleanly)
                for tap_f, tile_idx, tap_col in ((192, 0, CORAL), (258, 8, GOLD)):
                    if tap_f - 4 <= f <= tap_f + 22:
                        u = ease_out(f, tap_f, tap_f + 22)
                        tx, ty, tw, th = self._deck_tile_rect(tile_idx % 5, tile_idx // 5)
                        cx, cy = tx + tw / 2, ty + th / 2
                        a = (1.0 - u) * 0.75
                        canvas.drawCircle(cx, cy, 24 + 58 * u, paint(with_alpha(tap_col, a), 3.2 * (1.0 - 0.5 * u)))

    # -----------------------------------------------------------------------
    # ACT II (336 .. 672): Hero Layered Widget Key -> Full 18-Key Kanban Deck
    # -----------------------------------------------------------------------

    def _draw_hero_obs_tile(self, canvas: sk.Canvas, f: float, rect: tuple[float, float, float, float], detail_scale: float = 1.0):
        """Draw the layered OBS Record key (base action + live timer + audio spectrum + CPU ring)."""
        x, y, w, h = rect
        cx, cy = x + w / 2, y + h / 2
        s = w / 420.0  # canonical hero size 420x420

        with local(canvas, cx, cy, s):
            lx, ly, lw, lh = -210.0, -210.0, 420.0, 420.0
            rad = 48.0

            # Outer subtle key bezel
            canvas.drawRRect(rrect(lx - 8, ly - 8, lw + 16, lh + 16, rad + 6), paint(0xFF0A0A0D))

            # Tile surface
            face = sk.Paint(AntiAlias=True)
            face.setShader(sk.GradientShader.MakeLinear([(lx, ly), (lx + lw, ly + lh)], [0xFF282226, 0xFF141318]))
            canvas.drawRRect(rrect(lx, ly, lw, lh, rad), face)

            # Layer entry animations
            l2 = spring(f, 384, 412, over=0.05)  # Live timer + REC tally pill
            l3 = spring(f, 432, 462, over=0.05)  # Live audio bars + CPU gauge ring
            l4 = spring(f, 480, 506, over=0.04)  # Chapter +1 badge

            # Subtle internal glow once recording timer activates
            if l2 > 0.01:
                g_p = paint(with_alpha(VERMILION, 0.22 * l2))
                g_p.setMaskFilter(sk.MaskFilter.MakeBlur(sk.kNormal_BlurStyle, 44))
                canvas.drawCircle(0, -18, 120, g_p)

            # Active rim border (shifts to vibrant vermilion as layers engage)
            rim_col = mix_color(0xFF544B4A, VERMILION, max(0.35, l2))
            canvas.drawRRect(rrect(lx + 2, ly + 2, lw - 4, lh - 4, rad - 2), paint(rim_col, 6.0))

            # --- LAYER 3B: Radial CPU 38% Gauge Ring (subtle arc around center) ---
            if l3 > 0.01:
                ring_r = 96.0
                ring_rect = sk.Rect.MakeXYWH(-ring_r, -28 - ring_r, 2 * ring_r, 2 * ring_r)
                canvas.drawArc(ring_rect, -220, 260, False, paint(with_alpha(0xFF3A3C44, 0.7 * l3), 9.0))
                cpu_val = 0.38 + 0.06 * math.sin(f * 0.14)
                canvas.drawArc(ring_rect, -220, 260 * cpu_val * l3, False, paint(with_alpha(SKY, 0.95 * l3), 9.0))

            # --- BASE LAYER: Record icon & label ---
            pulse = 1.0 + 0.05 * math.sin(f * 0.24) * l2
            with local(canvas, 0, -28, pulse):
                canvas.drawCircle(0, 0, 44, paint(CORAL))
                canvas.drawCircle(0, 0, 62, paint(with_alpha(CORAL, 0.32), 4.5))

            label_y = st.mix(118.0, 92.0, l3)
            self._draw_text(canvas, "OBS REC", 42, 0, label_y, CREAM, wght=650, tracking=-0.02)

            # --- LAYER 2: Top Live Tally & Running Timer Pill ---
            if l2 > 0.01:
                with local(canvas, 0, -148 + 18 * (1.0 - l2), 0.92 + 0.08 * l2):
                    pill_w, pill_h = 266.0, 56.0
                    canvas.drawRRect(rrect(-pill_w / 2, -pill_h / 2, pill_w, pill_h, 28), paint(with_alpha(0xFF101116, 0.92 * l2)))
                    canvas.drawRRect(rrect(-pill_w / 2, -pill_h / 2, pill_w, pill_h, 28), paint(with_alpha(CORAL, 0.85 * l2), 2.5))
                    # Blinking live dot
                    dot_a = 0.55 + 0.45 * math.sin(f * 0.22)
                    canvas.drawCircle(-94, 0, 8.5, paint(with_alpha(CORAL, dot_a * l2)))
                    sec_val = 14 + int(max(0, (f - 384) // 48))
                    self._draw_text(canvas, f"LIVE  00:{sec_val:02d}", 27, 14, 1, with_alpha(CREAM, l2), mono=True, wght=700)

            # --- LAYER 3A: Bottom Live Audio Spectrum Bars ---
            if l3 > 0.01:
                n_bars = 11
                bw = 18.0
                bgap = 10.0
                total_bw = n_bars * bw + (n_bars - 1) * bgap
                bx0 = -total_bw / 2
                base_y = 178.0
                for i in range(n_bars):
                    # Musical lively bar heights synced to 150 BPM (24f beat)
                    beat_env = 0.5 + 0.5 * abs(math.sin((f / 24.0) * math.pi + i * 0.45))
                    h_bar = (14.0 + 44.0 * beat_env * (0.55 + 0.45 * math.sin(i * 0.9 + f * 0.16))) * l3
                    b_col = MINT if i < 7 else (GOLD if i < 9 else CORAL)
                    canvas.drawRRect(rrect(bx0 + i * (bw + bgap), base_y - h_bar, bw, h_bar, 5), paint(with_alpha(b_col, 0.92 * l3)))

            # --- LAYER 4: Corner Chapter Badge ---
            if l4 > 0.01 and detail_scale > 0.55:
                with local(canvas, 134, -84, 0.8 + 0.2 * l4):
                    canvas.drawRRect(rrect(-48, -20, 96, 40, 12), paint(with_alpha(0xFF1D2430, 0.96 * l4)))
                    canvas.drawRRect(rrect(-48, -20, 96, 40, 12), paint(with_alpha(GOLD, 0.9 * l4), 2.4))
                    self._draw_text(canvas, "CH 04", 20, 0, 1, with_alpha(GOLD, l4), mono=True, wght=700)

    def _draw_kanban_tile(self, canvas: sk.Canvas, idx: int, rect: tuple[float, float, float, float], f: float, reveal: float):
        """Authentic Information Kanban & Studio tiles from docs/screenshots/studio-kanban-widgets.png."""
        x, y, w, h = rect
        if reveal <= 0.01:
            return
        cx, cy = x + w / 2, y + h / 2
        if idx == 0:
            self._draw_hero_obs_tile(canvas, f, rect, detail_scale=0.35)
            return

        canvas.drawRRect(rrect(x - 3, y - 3, w + 6, h + 6, 20), paint(with_alpha(TILE_RIM, reveal)))
        with local(canvas, cx, cy, 0.88 + 0.12 * reveal):
            lx, ly = -w / 2, -h / 2
            rad = 17.0

            if idx == 1:
                # Iconic Tear-Off Calendar Card (from studio-kanban-widgets.png!)
                canvas.drawRRect(rrect(lx, ly, w, h, rad), paint(with_alpha(CREAM, reveal)))
                canvas.save()
                canvas.clipRRect(rrect(lx, ly, w, h, rad), doAntiAlias=True)
                canvas.drawRect(sk.Rect.MakeXYWH(lx, ly, w, 40), paint(with_alpha(VERMILION, reveal)))
                canvas.restore()
                self._draw_text(canvas, "DEC", 18, 0, ly + 21, with_alpha(CREAM, reveal), mono=True, wght=700)
                self._draw_text(canvas, "29", 52, 0, 10, with_alpha(INK, reveal), wght=700)
                self._draw_text(canvas, "TUE", 15, 0, 52, with_alpha(PAPER_MUTED, reveal), mono=True, wght=600)
                return

            # Standard dark widget tile
            canvas.drawRRect(rrect(lx, ly, w, h, rad), paint(with_alpha(0xFF15161B, reveal)))

            if idx == 2:  # Weather
                canvas.drawRRect(rrect(lx + 1, ly + 1, w - 2, h - 2, rad - 1), paint(with_alpha(SKY, 0.5 * reveal), 1.8))
                draw_icon(canvas, "cloud", 0, -28, 38, with_alpha(SKY, reveal))
                self._draw_text(canvas, "12°C", 26, 0, 16, with_alpha(CREAM, reveal), wght=700)
                self._draw_text(canvas, "Paris", 15, 0, 46, with_alpha(MUTED_DARK, reveal), wght=500)
            elif idx in (3, 4):  # World Clocks
                city, t_str, col = ("UTC", "21:58", SKY) if idx == 3 else ("TOKYO", "06:58", LILAC)
                canvas.drawRRect(rrect(lx + 1, ly + 1, w - 2, h - 2, rad - 1), paint(with_alpha(col, 0.45 * reveal), 1.8))
                draw_icon(canvas, "globe", 0, -32, 32, with_alpha(col, reveal))
                self._draw_text(canvas, t_str, 26, 0, 14, with_alpha(CREAM, reveal), mono=True, wght=700)
                self._draw_text(canvas, city, 14.5, 0, 46, with_alpha(col, reveal), mono=True, wght=600)
            elif idx in (5, 6, 7):  # CPU / RAM / GPU telemetry
                specs = {
                    5: ("CPU", f"{38 + int(4 * math.sin(f * 0.12))}%", 0.42, MINT),
                    6: ("RAM", "64%", 0.64, GOLD),
                    7: ("GPU", "42°C", 0.52, LILAC),
                }
                lbl, val, pct, col = specs[idx]
                canvas.drawRRect(rrect(lx + 1, ly + 1, w - 2, h - 2, rad - 1), paint(with_alpha(col, 0.52 * reveal), 1.8))
                self._draw_text(canvas, val, 32, 0, -14, with_alpha(CREAM, reveal), mono=True, wght=700)
                self._draw_text(canvas, lbl, 15, 0, 22, with_alpha(col, reveal), mono=True, wght=600)
                bw = w - 34
                canvas.drawRRect(rrect(-bw / 2, 42, bw, 11, 5.5), paint(with_alpha(0xFF2C2E36, reveal)))
                canvas.drawRRect(rrect(-bw / 2, 42, bw * pct, 11, 5.5), paint(with_alpha(col, reveal)))
            else:
                # Action tiles: Python, Chapter, Mic, Audio, Stopwatch, AI Prompt, Plugins
                meta = {
                    8: ("Python", "python", SKY, "Run"),
                    9: ("Chapter", "chapter", CORAL, "CH 04"),
                    10: ("Mic Live", "mic", GOLD, ""),
                    11: ("Audio", "speaker", LILAC, "Mixer"),
                    12: ("25:00", "clock", VERMILION, "Focus"),
                    13: ("AI Studio", "spark", LILAC, "Prompt"),
                    14: ("220+", "plugin", MINT, "Plugins"),
                }[idx]
                lbl, ico, col, sub = meta
                canvas.drawRRect(rrect(lx + 1, ly + 1, w - 2, h - 2, rad - 1), paint(with_alpha(col, 0.45 * reveal), 1.8))
                draw_icon(canvas, ico, 0, -18, 40, with_alpha(col, reveal))
                self._draw_text(canvas, lbl, 18.5, 0, 26, with_alpha(CREAM, reveal), wght=600)
                if sub:
                    self._draw_text(canvas, sub, 13.5, 0, 48, with_alpha(col, 0.9 * reveal), mono=True, wght=600)

    def draw_act2(self, canvas: sk.Canvas, f: float):
        canvas.clear(DARK_BG)

        # Subtle dark radial ambient vignette (keeps center hero key rich without noise)
        bg_glow = sk.Paint(AntiAlias=True)
        bg_glow.setShader(
            sk.GradientShader.MakeRadial((960, 600), 680, [0xFF212127, DARK_BG])
        )
        canvas.drawPaint(bg_glow)

        # Headlines:
        # 336..528: "Layer live data on any key."
        if f < 540:
            fade = 1.0 - ease(f, 518, 538)
            for i, grp in enumerate(self.p_widgets.read(f, [342, 356, 370], half=2.5, offset=(0, 18), balance=True, lead=6, move=12)):
                col = VERMILION if i == 1 else CREAM
                grp.draw(canvas, with_alpha(col, fade))
        # 534..672: "OBS, scripts, 220+ plugins."
        if f >= 534:
            fade = 1.0 - ease(f, 658, 672)
            for i, grp in enumerate(self.p_breadth.read(f, [540, 556], half=2.5, offset=(0, 18), balance=True, lead=6, move=12)):
                col = SKY if i == 1 else CREAM
                grp.draw(canvas, with_alpha(col, fade))

        # Continuous camera zoom-out via stage.Pose.focus!
        # In full deck coords (centered at 960, 622 with scale 0.94), tile (0,0) has center:
        t0x, t0y, t0w, t0h = self._deck_tile_rect(0, 0)
        tile0_local = (t0x + t0w / 2, t0y + t0h / 2)
        hero_scale = 420.0 / t0w  # ~2.9167x so tile (0,0) is EXACTLY 420x420!
        deck_rest_scale = 0.94

        # Subtle shift left as callouts enter (376..406), then seamless pull-back into slot (0,0)
        hero_cx = st.mix(960.0, 815.0, ease(f, 372, 404))
        pull = ease(f, 524, 572)
        cam_scale = st.zoom(hero_scale, deck_rest_scale, pull)
        target_tile0 = (
            st.mix(hero_cx, 960.0 + tile0_local[0] * deck_rest_scale, pull),
            st.mix(612.0, 622.0 + tile0_local[1] * deck_rest_scale, pull),
        )
        cam = st.Pose.focus(tile0_local, target_tile0, cam_scale)

        # Subtle layer callout pills during hero close-up (384..524), vanish cleanly before pull-back
        callout_fade = 1.0 - ease(f, 514, 530)
        if callout_fade > 0.01:
            callouts = [
                (386, 1140, 480, "OBS Tally & Timer", CORAL),
                (434, 1140, 562, "Audio Spectrum", MINT),
                (434, 1140, 644, "CPU Ring Gauge", SKY),
                (482, 1140, 726, "Chapter Markers", GOLD),
            ]
            for start_f, cx, cy, label, col in callouts:
                u = ease(f, start_f, start_f + 16) * callout_fade
                if u > 0.01:
                    ox = 22 * (1.0 - u)
                    canvas.drawCircle(cx - 22 + ox, cy, 6.5, paint(with_alpha(col, u)))
                    self._draw_text(canvas, label, 30, cx + ox, cy, with_alpha(CREAM, 0.94 * u), align=0.0, wght=500)

        # Draw Deck in pinned camera coordinates
        with local(canvas, cam.x, cam.y, cam.scale):
            chassis_a = ease(f, 530, 562)
            if chassis_a > 0.01:
                self._draw_chassis(canvas, on_dark=True, show_cord=True, header_right="Information Kanban · 18/18", opacity=chassis_a)

            # Draw neighboring Kanban tiles as camera pulls back
            if pull > 0.02:
                for idx in range(1, 15):
                    col_i, row_i = idx % 5, idx // 5
                    dist = col_i + row_i
                    t_rev = ease(f, 534 + dist * 2.5, 558 + dist * 2.5)
                    self._draw_kanban_tile(canvas, idx, self._deck_tile_rect(col_i, row_i), f, t_rev)

                side_rev = ease(f, 548, 574)
                sec_val = 14 + int(max(0, (f - 384) // 48))
                self._draw_side_lcd(
                    canvas,
                    clock_str="21:58",
                    date_str="TUE 29",
                    mid_label="NET",
                    mid_val="48M",
                    mid_level=0.68,
                    mid_color=SKY,
                    bot_label="SESSION",
                    bot_val=f"00:{sec_val:02d}",
                    bot_status="REC ●",
                    bot_color=CORAL,
                    reveal=side_rev,
                )

            # Always draw tile (0,0) on top with exact continuity!
            self._draw_hero_obs_tile(canvas, f, self._deck_tile_rect(0, 0), detail_scale=cam_scale / hero_scale)

    # -----------------------------------------------------------------------
    # ACT III (672 .. 1008): Live Deck 1.8.1 MCP Agent Prompt & Auto-Restore
    # -----------------------------------------------------------------------

    def _draw_mcp_tile(
        self,
        canvas: sk.Canvas,
        rect: tuple[float, float, float, float],
        text: str,
        is_first: bool = False,
        is_button: bool = False,
        is_primary: bool = False,
        is_done: bool = False,
        pressed: float = 0.0,
        flip: float = 1.0,
        muted: bool = False,
    ):
        x, y, w, h = rect
        cx, cy = x + w / 2, y + h / 2
        sc_x = max(0.05, abs(flip))
        sc = 1.0 - 0.06 * pressed
        dy = 5.0 * pressed

        canvas.drawRRect(rrect(x - 3, y - 3, w + 6, h + 6, 20), paint(TILE_RIM))

        with local(canvas, cx, cy + dy, (sc * sc_x, sc)):
            lx, ly = -w / 2, -h / 2
            rad = 17.0
            if is_done:
                bg = MINT
                fg = NAVY
                rim = MINT
                rim_w = 3.0
            elif is_primary and pressed > 0.1:
                bg = MINT
                fg = NAVY
                rim = MINT
                rim_w = 3.5
            else:
                bg = NAVY_HI if (is_primary or is_first) else NAVY
                fg = MINT if (is_first or is_button) else CREAM
                if muted:
                    fg = 0xFF7B94AE
                rim = MINT if is_button else (with_alpha(MINT, 0.35) if is_first else 0xFF1F3854)
                rim_w = 3.8 if is_primary else (2.6 if is_button else 1.6)

            canvas.drawRRect(rrect(lx, ly, w, h, rad), paint(bg))
            canvas.drawRRect(rrect(lx + 1, ly + 1, w - 2, h - 2, rad - 1), paint(rim, rim_w))

            if text:
                sz = 26.0 if len(text) <= 5 else (23.0 if len(text) <= 6 else 20.0)
                self._draw_text(canvas, text, sz, 0, 1, fg, mono=True, wght=700, tracking=-0.02)

    def draw_act3(self, canvas: sk.Canvas, f: float):
        canvas.clear(DARK_BG)
        # Subtle deep navy-mint radial ambience reflecting Live Deck state
        live_env = ease(f, 672, 704) * (1.0 - ease(f, 950, 996))
        bg_glow = sk.Paint(AntiAlias=True)
        bg_glow.setShader(
            sk.GradientShader.MakeRadial(
                (960, 610),
                740,
                [mix_color(0xFF202128, 0xFF122334, live_env), DARK_BG],
            )
        )
        canvas.drawPaint(bg_glow)

        # Headline 1 (672..834): "Your agent asks on the deck."
        if f < 840:
            fade = 1.0 - ease(f, 818, 836)
            for i, grp in enumerate(self.p_mcp.read(f, [676, 692, 708], half=2.3, offset=(0, 18), balance=True, lead=7, move=11)):
                col = MINT if i == 1 else CREAM
                grp.draw(canvas, with_alpha(col, fade))

        # Headline 2 (868..1008): "12 passed. Shortcuts back."
        if f >= 864:
            fade = 1.0 - ease(f, 994, 1008)
            for i, grp in enumerate(self.p_passed.read(f, [872, 890], half=2.3, offset=(0, 18), balance=True, lead=7, move=11)):
                col = MINT if i == 0 else CREAM
                grp.draw(canvas, with_alpha(col, fade))

        # Key press on "Fast" (idx=10) at frame 816
        fast_press = ease(f, 812, 818) * (1.0 - ease(f, 820, 832))
        progress_mode = 824 <= f < 948
        restored_mode = f >= 948

        # Progress steps 1..10 across frames 826..936 (11 frames per 10%!)
        prog_steps = 0
        if progress_mode:
            prog_steps = min(10, max(0, int((f - 826) // 11) + 1))

        with local(canvas, 960, 622, 0.94):
            hdr = "Live Deck · MCP Prompt" if f < 948 else "Dev · Restored · 18/18"
            self._draw_chassis(canvas, on_dark=True, show_cord=True, header_right=hdr)

            dev_keys = PROFILES["Dev"]
            for idx in range(15):
                col_i, row_i = idx % 5, idx // 5
                rect = self._deck_tile_rect(col_i, row_i)
                diag = col_i + row_i

                if not restored_mode:
                    # Wave flip into MCP Prompt at 672..706
                    wave_t = ease(f, 672 + diag * 3.0, 690 + diag * 3.0)
                    if wave_t < 0.5:
                        # Still showing Kanban tile flipping edge-on
                        with local(canvas, rect[0] + rect[2] / 2, rect[1] + rect[3] / 2, (max(0.05, 1.0 - 2.0 * wave_t), 1.0)):
                            self._draw_kanban_tile(canvas, idx, (-rect[2] / 2, -rect[3] / 2, rect[2], rect[3]), f, 1.0)
                    else:
                        flip = (wave_t - 0.5) * 2.0
                        if not progress_mode:
                            lbl = PROMPT_LABELS[idx]
                            is_btn = idx in (10, 11)
                            is_pri = idx == 10
                            is_dis = idx == 14
                            # Subtle hover highlight on Fast before press (768..812)
                            hover_glow = ease(f, 768, 788) if is_pri else 0.0
                            self._draw_mcp_tile(
                                canvas,
                                rect,
                                lbl,
                                is_first=(idx == 0),
                                is_button=is_btn,
                                is_primary=(is_pri and hover_glow > 0.2),
                                pressed=fast_press if is_pri else 0.0,
                                flip=flip,
                                muted=is_dis,
                            )
                            if is_pri and hover_glow > 0.05 and f < 824:
                                # Subtle breathing mint highlight around Fast
                                hx, hy, hw, hh = rect
                                canvas.drawRRect(
                                    rrect(hx - 4, hy - 4, hw + 8, hh + 8, 21),
                                    paint(with_alpha(MINT, 0.35 * hover_glow * (0.7 + 0.3 * math.sin(f * 0.25))), 3.0),
                                )
                        else:
                            # Progress mode: row 0 = ['MCP', 'Fast', 'tests', '', f'{pct}%'], tiles 5..14 fill mint!
                            row0 = ["MCP", "Fast", "tests", "", f"{prog_steps * 10}%"]
                            if idx < 5:
                                self._draw_mcp_tile(canvas, rect, row0[idx], is_first=(idx in (0, 4)), flip=1.0)
                            else:
                                step_num = idx - 4  # 1..10
                                done = step_num <= prog_steps
                                lbl = "✓" if (done and prog_steps == 10 and idx == 14) else ""
                                self._draw_mcp_tile(canvas, rect, lbl, is_done=done, flip=1.0)
                else:
                    # Crisp wave restore back to Dev shortcuts (948..982)
                    wave_r = ease(f, 948 + diag * 2.8, 966 + diag * 2.8)
                    if wave_r < 0.5:
                        step_done = idx >= 5
                        row0 = ["MCP", "Fast", "tests", "", "100%"]
                        self._draw_mcp_tile(
                            canvas,
                            rect,
                            row0[idx] if idx < 5 else "",
                            is_first=(idx in (0, 4)),
                            is_done=step_done,
                            flip=max(0.05, 1.0 - 2.0 * wave_r),
                        )
                    else:
                        name, ico, acc = dev_keys[idx]
                        sc_x = (wave_r - 0.5) * 2.0
                        with local(canvas, rect[0] + rect[2] / 2, rect[1] + rect[3] / 2, (max(0.05, sc_x), 1.0)):
                            self._draw_key_tile(canvas, (-rect[2] / 2, -rect[3] / 2, rect[2], rect[3]), name, ico, acc, active=(idx == 4))

            # Side LCD strip reacts in real time
            if not restored_mode:
                self._draw_side_lcd(
                    canvas,
                    mid_label="TESTS" if progress_mode else "AGENT",
                    mid_val=f"{prog_steps * 10}%" if progress_mode else "ASK",
                    mid_level=(prog_steps / 10.0) if progress_mode else 0.5,
                    mid_color=MINT,
                    bot_label="QUEUE",
                    bot_val="12/12" if prog_steps == 10 else ("RUN" if progress_mode else "1 ITEM"),
                    bot_status="PASSED" if prog_steps == 10 else ("FAST" if progress_mode else "WAITING"),
                    bot_color=MINT,
                    mcp_mode=True,
                )
            else:
                self._draw_side_lcd(
                    canvas,
                    clock_str="21:59",
                    date_str="TUE 29",
                    mid_label="CPU",
                    mid_val="24%",
                    mid_level=0.25,
                    mid_color=MINT,
                    bot_label="DEV",
                    bot_val="12/12",
                    bot_status="READY",
                    bot_color=MINT,
                    mcp_mode=False,
                )

            # Subtle mint contact ripple on Fast key press (816)
            if 814 <= f <= 838:
                u = ease_out(f, 816, 838)
                fx0, fy0, fw0, fh0 = self._deck_tile_rect(0, 2)
                canvas.drawCircle(fx0 + fw0 / 2, fy0 + fh0 / 2, 26 + 76 * u, paint(with_alpha(MINT, (1.0 - u) * 0.8), 3.6))

    # -----------------------------------------------------------------------
    # ACT IV & V (1008 .. 1500): Profiles -> OS -> 18-Key Morph into deck.svg Lockup
    # -----------------------------------------------------------------------

    def _draw_profile_pills(self, canvas: sk.Canvas, active_idx: float, opacity: float):
        if opacity <= 0.01:
            return
        labels = ["Dev", "Stream", "Media"]
        pw, ph = 396.0, 58.0
        px, py = 960.0 - pw / 2, 926.0
        canvas.drawRRect(rrect(px, py, pw, ph, 14), paint(with_alpha(PAPER_PILL, opacity)))
        slot_w = (pw - 12.0) / 3.0
        pill_x = px + 6.0 + active_idx * slot_w
        canvas.drawRRect(rrect(pill_x, py + 6.0, slot_w, ph - 12.0, 10), paint(with_alpha(INK, opacity)))
        for i, lbl in enumerate(labels):
            cx = px + 6.0 + (i + 0.5) * slot_w
            is_on = abs(active_idx - i) < 0.45
            col = CREAM if is_on else INK
            self._draw_text(canvas, lbl, 22, cx, py + ph / 2, with_alpha(col, opacity), mono=True, wght=600)

    def _draw_morph_to_mark(self, canvas: sk.Canvas, f: float):
        """Mathematically exact morph from the 18-key hardware deck to docs/deck.svg."""
        # Stage 1 (1248..1316): 18 keys fold & shrink cleanly at center (960, 516) into the 4+1 mark
        # Stage 2 (1296..1344): Compact mark glides left to its exact lockup position as wordmark opens
        m = ease(f, 1248, 1326)
        slide_x = ease(f, 1296, 1344)
        mark_scale = 134.0 / 36.0
        mark_w = 36.0 * mark_scale
        mark_h = 28.0 * mark_scale
        mark_cx = st.mix(960.0, self.brand_spans[0].center, slide_x)
        mark_cy = 516.0

        # Starting chassis rect in screen coords
        s0 = 0.93
        w0, h0 = self.DECK_W * s0, self.DECK_H * s0
        cx0, cy0 = 960.0, 616.0

        cx = st.mix(cx0, mark_cx, m) if slide_x <= 0.0 else mark_cx
        cy = st.mix(cy0, mark_cy, m)
        cw = st.mix(w0, mark_w, m)
        ch = st.mix(h0, mark_h, m)
        crad = st.mix(46.0 * s0, 6.0 * mark_scale, m)

        sh_a = 0.24 * (1.0 - m)
        if sh_a > 0.005:
            sh = paint(with_alpha(0xFF201D17, sh_a))
            sh.setMaskFilter(sk.MaskFilter.MakeBlur(sk.kNormal_BlurStyle, 24 * (1.0 - 0.5 * m)))
            canvas.drawRRect(rrect(cx - cw / 2 + 4, cy - ch / 2 + 22 * (1.0 - m), cw - 8, ch, crad), sh)

        body_col = mix_color(CHASSIS_MID, CHASSIS_MARK, m)
        canvas.drawRRect(rrect(cx - cw / 2, cy - ch / 2, cw, ch, crad), paint(body_col))
        if m < 0.98:
            canvas.drawRRect(
                rrect(cx - cw / 2 + 2, cy - ch / 2 + 2, cw - 4, ch - 4, max(2.0, crad - 2)),
                paint(with_alpha(0xFF545458, 0.5 * (1.0 - m)), 2.0),
            )

        def svg_rect(sx, sy, sw, sh):
            lx = cx + (sx - 18.0) * mark_scale
            ly = mark_cy + (sy - 16.0) * mark_scale
            return (lx, ly, sw * mark_scale, sh * mark_scale)

        target_4 = [
            svg_rect(5, 7, 7, 7),
            svg_rect(15, 7, 7, 7),
            svg_rect(5, 17, 7, 7),
            svg_rect(15, 17, 7, 7),
        ]
        target_bar = svg_rect(25, 7, 6, 17)

        survivors = {0: 0, 2: 1, 10: 2, 12: 3}
        dev_keys = PROFILES["Dev"]
        fade_other = 1.0 - ease(f, 1248, 1288)
        icon_fade = 1.0 - ease(f, 1252, 1292)

        for idx in range(15):
            col_i, row_i = idx % 5, idx // 5
            tx, ty, tw, th = self._deck_tile_rect(col_i, row_i)
            sx0, sy0, sw0, sh0 = cx0 + tx * s0, cy0 + ty * s0, tw * s0, th * s0
            if idx in survivors:
                dx1, dy1, dw1, dh1 = target_4[survivors[idx]]
                rx = st.mix(sx0, dx1, m)
                ry = st.mix(sy0, dy1, m)
                rw = st.mix(sw0, dw1, m)
                rh = st.mix(sh0, dh1, m)
                rr = st.mix(17.0 * s0, 1.4, m)
                fill_c = mix_color(TILE_TOP, CREAM, ease(f, 1264, 1318))
                canvas.drawRRect(rrect(rx, ry, rw, rh, rr), paint(fill_c))
                if icon_fade > 0.02:
                    name, ico, acc = dev_keys[idx]
                    draw_icon(canvas, ico, rx + rw / 2, ry + rh / 2 - 12 * (rw / sw0), 42 * (rw / sw0), with_alpha(acc, icon_fade))
            elif fade_other > 0.01:
                nearest = target_4[(0 if col_i < 2 else 1) + (0 if row_i < 2 else 2)]
                k = ease(f, 1248, 1290)
                rx = st.mix(sx0, nearest[0], k * 0.45)
                ry = st.mix(sy0, nearest[1], k * 0.45)
                rw = st.mix(sw0, nearest[2], k * 0.45)
                rh = st.mix(sh0, nearest[3], k * 0.45)
                canvas.drawRRect(rrect(rx, ry, rw, rh, 14.0 * fade_other), paint(with_alpha(TILE_TOP, fade_other)))

        sx, sy, sw, sh = self._deck_side_rect()
        ssx0, ssy0, ssw0, ssh0 = cx0 + sx * s0, cy0 + sy * s0, sw * s0, sh * s0
        bx = st.mix(ssx0, target_bar[0], m)
        by = st.mix(ssy0, target_bar[1], m)
        bw = st.mix(ssw0, target_bar[2], m)
        bh = st.mix(ssh0, target_bar[3], m)
        br = st.mix(17.0 * s0, 1.0 * mark_scale, m)
        bar_c = mix_color(0xFF14161A, VERMILION_MARK, ease(f, 1258, 1316))
        canvas.drawRRect(rrect(bx, by, bw, bh, br), paint(bar_c))

    def draw_act4_5(self, canvas: sk.Canvas, f: float):
        canvas.drawImage(self.paper_plate, 0, 0)

        # Act IV-A (1008..1176): "One deck. Every workflow." + Dev -> Stream -> Media profile cycle
        if f < 1180:
            fade = 1.0 - ease(f, 1162, 1178)
            for i, grp in enumerate(self.p_profiles.read(f, [1014, 1028, 1042], half=2.4, offset=(0, 18), balance=True, lead=6, move=11)):
                col = VERMILION if i == 1 else INK
                grp.draw(canvas, with_alpha(col, fade))

        # Act IV-B (1176..1326): "Windows. Linux. macOS."
        if 1174 <= f < 1330:
            fade = 1.0 - ease(f, 1300, 1324)
            for i, grp in enumerate(self.p_os.read(f, [1180, 1198, 1216], half=2.4, offset=(0, 20), balance=True, lead=6, move=11)):
                grp.draw(canvas, with_alpha(INK, fade))

        # Deck phase (1008..1248): live cycling through Dev -> Stream -> Media -> Dev
        if f < 1248:
            if f < 1048:
                prof = "Dev"
                pill_idx = 0.0
                switch_f = 1008.0
            elif f < 1104:
                prof = "Stream"
                pill_idx = ease(f, 1048, 1064)
                switch_f = 1048.0
            elif f < 1160:
                prof = "Media"
                pill_idx = 1.0 + ease(f, 1104, 1120)
                switch_f = 1104.0
            else:
                prof = "Dev"
                pill_idx = 2.0 * (1.0 - ease(f, 1160, 1178))
                switch_f = 1160.0

            with local(canvas, 960, 616, 0.93):
                self._draw_chassis(canvas, on_dark=False, show_cord=True, header_right=f"{prof} · 18/18")
                keys = PROFILES[prof]
                for idx, (name, ico, acc) in enumerate(keys):
                    col_i, row_i = idx % 5, idx // 5
                    rect = self._deck_tile_rect(col_i, row_i)
                    # Crisp 10-frame diagonal wave on profile change
                    k_rev = 1.0 if switch_f == 1008.0 else ease(f, switch_f + (col_i + row_i) * 1.6, switch_f + 10 + (col_i + row_i) * 1.6)
                    self._draw_key_tile(canvas, rect, name, ico, acc, active=(idx in (0, 5)), reveal=max(0.18, k_rev))

                side_meta = {
                    "Dev": ("CPU", "24%", 0.28, MINT, "DEV", "READY", MINT),
                    "Stream": ("SCORE", "2", 0.72, GOLD, "OBS", "LIVE", CORAL),
                    "Media": ("VOL", "65%", 0.65, SKY, "AUDIO", "PLAY", MINT),
                }[prof]
                self._draw_side_lcd(
                    canvas,
                    clock_str="21:59",
                    date_str="TUE 29",
                    mid_label=side_meta[0],
                    mid_val=side_meta[1],
                    mid_level=side_meta[2],
                    mid_color=side_meta[3],
                    bot_label=side_meta[4],
                    bot_val="00:18",
                    bot_status=side_meta[5],
                    bot_color=side_meta[6],
                )

            pill_a = ease(f, 1018, 1036) * (1.0 - ease(f, 1228, 1246))
            self._draw_profile_pills(canvas, pill_idx, pill_a)
        else:
            # 1248..1500: Seamless geometric morph into exact docs/deck.svg + Brand Lockup!
            self._draw_morph_to_mark(canvas, f)

            # Brand wordmark "AKP153 Studio." enters cleanly as mark locks at frame 1344
            if f >= 1326:
                w_in = ease(f, 1326, 1352)
                w_x = self.brand_spans[1].left + 26.0 * (1.0 - w_in)
                with local(canvas, w_x, 516):
                    # Crisp clip reveal from left edge of wordmark
                    canvas.clipRect(sk.Rect.MakeLTRB(-12, -100, self.brand_spans[1].width + 28, 100))
                    canvas.drawPath(self.brand_word.path, paint(with_alpha(INK, w_in)))
                    # Official vermilion period "." from docs/index.html!
                    canvas.drawPath(self.brand_dot.path, paint(with_alpha(VERMILION, w_in)))

            # Sub-line: "Free and open source · akp153.stream"
            if f >= 1368:
                s_in = ease(f, 1368, 1398)
                with local(canvas, 0, 14.0 * (1.0 - s_in)):
                    canvas.drawPath(self.brand_sub.path, paint(with_alpha(PAPER_MUTED, s_in)))

    # -----------------------------------------------------------------------
    # Master Frame Compositor (deterministic function of t in seconds & integer frame)
    # -----------------------------------------------------------------------

    def render_frame(self, t: float, frame: int) -> np.ndarray:
        f = t * FPS
        surf_a, surf_b = self._surfaces()

        # Transition 1 (316..348): Halftone crossing from Act I (Paper) -> Act II (Studio Dark)
        if 316.0 < f < 348.0:
            ca = surf_a.getCanvas()
            cb = surf_b.getCanvas()
            self.draw_act1(ca, f)
            self.draw_act2(cb, f)
            img_a = g.rgb(surf_a.makeImageSnapshot())
            img_b = g.rgb(surf_b.makeImageSnapshot())
            p = ease_in_out(f, 316.0, 348.0)
            cov = self.halftone_to_dark.at(p, protect=self.type_protect)
            return fx.matte(img_a, img_b, cov)

        # Transition 2 (992..1024): Halftone crossing from Act III (Studio Dark) -> Act IV (Paper)
        if 992.0 < f < 1024.0:
            ca = surf_a.getCanvas()
            cb = surf_b.getCanvas()
            self.draw_act3(ca, f)
            self.draw_act4_5(cb, f)
            img_a = g.rgb(surf_a.makeImageSnapshot())
            img_b = g.rgb(surf_b.makeImageSnapshot())
            p = ease_in_out(f, 992.0, 1024.0)
            cov = self.halftone_to_paper.at(p, protect=self.type_protect)
            return fx.matte(img_a, img_b, cov)

        # Standard single-surface draw
        c = surf_a.getCanvas()
        if f <= 316.0:
            self.draw_act1(c, f)
        elif f < 672.0:
            self.draw_act2(c, f)
        elif f <= 992.0:
            self.draw_act3(c, f)
        else:
            self.draw_act4_5(c, f)

        rgb = g.rgb(surf_a.makeImageSnapshot())

        # Local physical light spill (fx.spill) on tactile key presses!
        if 190.0 <= f <= 206.0:
            env = ease(f, 190, 194) * (1.0 - ease(f, 195, 206))
            if env > 0.01:
                mask = np.zeros((HEIGHT, WIDTH), dtype=np.float32)
                cv2.circle(mask, (552, 487), 70, float(env), -1)
                rgb = fx.spill(rgb, mask, (255, 87, 43), radius=64, gain=0.55)
        elif 814.0 <= f <= 832.0:
            env = ease(f, 814, 818) * (1.0 - ease(f, 820, 832))
            if env > 0.01:
                mask = np.zeros((HEIGHT, WIDTH), dtype=np.float32)
                cv2.circle(mask, (552, 786), 74, float(env), -1)
                rgb = fx.spill(rgb, mask, (115, 238, 178), radius=72, gain=0.65)

        return rgb


# ---------------------------------------------------------------------------
# Audio Architecture (Origami CC BY 4.0 + Kenney Interface Sounds CC0 + BigSoundBank CC0)
# ---------------------------------------------------------------------------

def build_audio_mix(picture_path: Path, output_path: Path, cue_log: Path, matches_path: Path):
    audio_dir = ROOT / "audio"
    kenney = audio_dir / "kenney" / "Audio"
    music_file = str(audio_dir / "origami.mp3")

    # 150 BPM / 14-beat (5.600 s = 336-frame) musical phrase edits of Origami:
    # Phrase 1 (0..336):    0.386 s (light playful opening keys)
    # Phrase 2 (336..672): 11.586 s (percussion enters on frame 336)
    # Phrase 3 (672..1008):22.786 s (full groove drop on frame 672)
    # Phrase 4 (1008..1500):173.986 s (final lift -> real ending cadence hit at frame 1344 + natural decay!)
    bed = st.music_cut(
        music_file,
        [
            (0, 0.386),
            (336, 11.586),
            (672, 22.786),
            (1008, 173.986),
        ],
        seconds=SECONDS,
        fps=FPS,
    )
    # Gentle tail fade over the last 0.6 s of natural ring-out so the file ends on clean silence
    sr = 48000
    fade_n = int(0.6 * sr)
    bed[-fade_n:] *= np.linspace(1.0, 0.0, fade_n, dtype=np.float32)[:, None]

    # Synced tactile foley cues (all CC0 recordings, measured with rhythm.py)
    click = str(kenney / "click_002.ogg")
    switch_a = str(kenney / "switch_002.ogg")
    switch_b = str(kenney / "switch_006.ogg")
    tick = str(kenney / "tick_001.ogg")
    confirm = str(kenney / "confirmation_002.ogg")
    open_fx = str(kenney / "open_001.ogg")
    pluck = str(kenney / "pluck_001.ogg")
    whoosh = str(audio_dir / "whoosh_1800.mp3")

    cues = [
        # Act I: Hardware boot & tactile presses
        st.Cue(switch_a, 128, 1.4, 0.0, 0.14, -14.0, "Deck rises into frame"),
        st.Cue(click, 192, 0.1, 0.0, 0.10, -7.5, "Record key pressed", pan=-0.28),
        st.Cue(switch_b, 193, 2.3, 0.0, 0.14, -11.0, "Record tally engages", pan=-0.24),
        st.Cue(click, 258, 0.1, 0.0, 0.10, -8.5, "Score key tapped", pan=0.14),
        # Halftone sweep into Act II
        st.Cue(whoosh, 332, 328.6, 0.08, 0.55, -13.0, "Halftone sweep to Studio Dark"),
        # Act II: Live widget layers stacking onto hero OBS key
        st.Cue(pluck, 384, 1.8, 0.0, 0.16, -11.0, "Live timer layer snaps on", speed=0.98),
        st.Cue(pluck, 432, 1.8, 0.0, 0.16, -10.5, "Audio spectrum & CPU ring engage", speed=1.08),
        st.Cue(tick, 480, 0.6, 0.0, 0.09, -11.5, "Chapter badge pops in", pan=0.15),
        st.Cue(whoosh, 534, 328.6, 0.12, 0.45, -16.5, "Hero key pulls back to 18-key Kanban", speed=1.18),
        # Act III: Live Deck MCP prompt & Fast progress cascade
        st.Cue(open_fx, 672, 147.4, 0.0, 0.28, -9.0, "Live Deck MCP prompt ripples in"),
        st.Cue(switch_b, 816, 2.3, 0.0, 0.16, -6.5, "Fast choice key pressed", pan=-0.28),
        st.Cue(confirm, 938, 0.3, 0.0, 0.35, -9.5, "12 tests passed"),
        st.Cue(switch_a, 950, 1.4, 0.0, 0.14, -12.0, "Dev shortcuts restored"),
        # Halftone return to Paper
        st.Cue(whoosh, 1008, 328.6, 0.08, 0.52, -13.5, "Halftone sweep back to Paper", speed=1.08),
        # Act IV: Profile switching clicks & OS arrivals
        st.Cue(click, 1048, 0.1, 0.0, 0.10, -10.0, "Switch profile to Stream"),
        st.Cue(click, 1104, 0.1, 0.0, 0.10, -10.0, "Switch profile to Media"),
        st.Cue(click, 1160, 0.1, 0.0, 0.10, -10.0, "Switch profile to Dev"),
        # Final cadence mark lock
        st.Cue(confirm, 1344, 0.3, 0.0, 0.42, -10.5, "AKP153 Studio mark locks"),
    ]

    # Subtle rising progress ticks across the 10 filling mint tiles (826..925)
    for step in range(10):
        cues.append(
            st.Cue(
                tick,
                826 + step * 11,
                0.6,
                0.0,
                0.08,
                -15.5,
                f"Test progress {(step + 1) * 10}%",
                pan=-0.35 + 0.075 * step,
                speed=0.92 + 0.035 * step,
            )
        )

    ducks = [
        (192, 0.06, 0.16, 2.5),
        (672, 0.06, 0.18, 3.0),
        (816, 0.05, 0.18, 3.5),
        (1344, 0.06, 0.25, 2.5),
    ]

    # Export isolated effects stem at exact mix gain (48 kHz 16-bit PCM WAV)
    full_pre = st.mix_audio(SECONDS, FPS, bed, cues, ducks, fade=0.6)
    bed_pre = st.mix_audio(SECONDS, FPS, bed, [], ducks, fade=0.6)
    fx_only = full_pre - bed_pre
    from scipy.io import wavfile
    pcm = np.clip(np.rint(fx_only * 32767.0), -32768, 32767).astype(np.int16)
    wavfile.write(str(ROOT / "work" / "effects_stem.wav"), sr, pcm)

    res = st.finish(
        str(picture_path),
        str(output_path),
        SECONDS,
        FPS,
        bed=bed,
        cues=cues,
        ducks=ducks,
        fade=0.6,
        lufs=-14.5,
        max_peak=-1.2,
        log=str(cue_log),
    )
    print("Audio finish:", json.dumps(res, indent=2))

    # Measure cue sync against the encoded master (on primary hero cues)
    hero_cues = [c for c in cues if not c.action.startswith("Test progress")]
    found = st.sync_cues(str(output_path), hero_cues, fps=FPS)
    matches_path.write_text(json.dumps(found, indent=2), encoding="utf8")
    return res


# ---------------------------------------------------------------------------
# CLI Entry Point
# ---------------------------------------------------------------------------

def save_contact_sheet(film: LaunchFilm, path: Path, poses=POSES):
    cols = 4
    rows = math.ceil(len(poses) / cols)
    tw, th = 480, 270
    sheet = np.full((rows * th, cols * tw, 3), 24, dtype=np.uint8)
    for i, frame in enumerate(poses):
        img = film.render_frame(frame / FPS, frame)
        thumb = cv2.resize(img, (tw, th), interpolation=cv2.INTER_AREA)
        # Stamp frame & timecode badge in bottom-left of proof sheet so headlines are never obscured
        cv2.rectangle(thumb, (8, th - 32), (156, th - 6), (16, 16, 18), -1)
        cv2.putText(thumb, f"f{frame:04d}  {frame / FPS:04.1f}s", (14, th - 13), cv2.FONT_HERSHEY_SIMPLEX, 0.50, (245, 245, 240), 1, cv2.LINE_AA)
        r, c = divmod(i, cols)
        sheet[r * th:(r + 1) * th, c * tw:(c + 1) * tw] = thumb
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), cv2.cvtColor(sheet, cv2.COLOR_RGB2BGR))
    print(f"Saved contact sheet: {path} ({len(poses)} poses)")


def main():
    ap = argparse.ArgumentParser(description="AKP153 Studio launch film renderer")
    ap.add_argument("--sheet", type=Path, help="Render a 20-pose contact sheet PNG")
    ap.add_argument("--still", type=Path, help="Render a single full-res PNG")
    ap.add_argument("--frame", type=int, default=0, help="Frame index for --still")
    ap.add_argument("--movie", type=Path, help="Render MP4 movie")
    ap.add_argument("--height", type=int, default=1080, help="Output height (1080 or 540)")
    ap.add_argument("--samples", type=int, default=0, help="Override exposure samples (0 = adaptive 1..3)")
    ap.add_argument("--mix", action="store_true", help="Mix music & tactile FX into final MP4")
    ap.add_argument("--mix-only", action="store_true", help="Mix audio onto existing work/picture_silent.mp4")
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--stop", type=int, default=TOTAL_FRAMES)
    args = ap.parse_args()

    if args.mix_only:
        out = args.movie or (ROOT / "akp153-studio-launch.mp4")
        if out.exists():
            out.unlink()
        build_audio_mix(
            ROOT / "work" / "picture_silent.mp4",
            out,
            ROOT / "work" / "cues.json",
            ROOT / "work" / "matches.json",
        )
        return

    film = LaunchFilm()

    if args.sheet:
        save_contact_sheet(film, args.sheet)

    if args.still:
        img = film.render_frame(args.frame / FPS, args.frame)
        args.still.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(args.still), cv2.cvtColor(img, cv2.COLOR_RGB2BGR))
        print(f"Saved still f{args.frame}: {args.still}")

    if args.movie:
        args.movie.parent.mkdir(parents=True, exist_ok=True)
        scale_h = args.height
        scale_w = round(scale_h * 16 / 9)

        def scene(t: float, frame: int) -> np.ndarray:
            rgb = film.render_frame(t, frame)
            if scale_h != HEIGHT:
                return cv2.resize(rgb, (scale_w, scale_h), interpolation=cv2.INTER_AREA)
            return rgb

        if args.samples > 0:
            samp = args.samples
        else:
            # Adaptive motion blur: 3 samples on fast moves/camera pulls/morph, 1 sample on crisp holds
            def samp(t: float) -> int:
                f = t * FPS
                if (
                    118 <= f <= 176
                    or 522 <= f <= 576
                    or 672 <= f <= 708
                    or 948 <= f <= 984
                    or 1248 <= f <= 1354
                ):
                    return 3
                return 1

        pic_out = ROOT / "work" / "picture_silent.mp4" if args.mix else args.movie
        if pic_out.exists():
            pic_out.unlink()

        print(f"Rendering {scale_w}x{scale_h} @ {FPS}fps [{args.start}..{args.stop}) -> {pic_out}")
        st.render(
            scene,
            str(pic_out),
            SECONDS,
            width=scale_w,
            height=scale_h,
            fps=FPS,
            start=args.start,
            stop=args.stop,
            cuts=CUTS,
            samples=samp,
            shutter=0.38,
            threads=4,
        )

        if args.mix:
            if args.movie.exists():
                args.movie.unlink()
            build_audio_mix(
                pic_out,
                args.movie,
                ROOT / "work" / "cues.json",
                ROOT / "work" / "matches.json",
            )


if __name__ == "__main__":
    main()
