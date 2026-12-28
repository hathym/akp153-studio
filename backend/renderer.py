"""High-DPI Pillow tile renderer for Ajazz AKP153 keys & side LCD tiles.

Draws crisp supersampled (2x) tiles with gradients, rounded frames, built-in vector glyphs,
custom uploaded PNG/JPG/animated GIF icons, .sdIconPack icons, full-deck wallpaper slicing,
per-tile typography controls, rich live widgets (calendar, weather, spectrum, gauges), and toggle badges.
"""

from __future__ import annotations

import base64
import io
import math
from functools import lru_cache
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Optional

from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageSequence

IS_WINDOWS = sys.platform == "win32"
IS_MACOS = sys.platform == "darwin"
_SYSTEM_FONT_PATHS: dict[str, Optional[str]] = {}

BUILTIN_ICONS = [
    "none",
    "python",
    "terminal",
    "play",
    "pause",
    "next",
    "prev",
    "volume",
    "mute",
    "music",
    "globe",
    "folder",
    "back",
    "arrow-left",
    "arrow-right",
    "bolt",
    "keyboard",
    "app",
    "webhook",
    "sun",
    "moon",
    "power",
    "clock",
    "cpu",
    "ram",
    "network",
    "disk",
    "calc",
    "layers",
    "star",
    "check",
    "bell",
    "bookmark",
]

_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}
# Cache sliced deck wallpapers: (path_str, mtime) -> dict[int, Image.Image]
_WALLPAPER_CACHE: dict[tuple[str, float], dict[int, Image.Image]] = {}


def _hex_to_rgb(color: str, fallback: tuple[int, int, int] = (24, 30, 44)) -> tuple[int, int, int]:
    if not color or not isinstance(color, str):
        return fallback
    s = color.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6:
        return fallback
    try:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    except ValueError:
        return fallback


def _find_linux_font(pattern: str, fallbacks: list[str]) -> Optional[str]:
    if pattern in _SYSTEM_FONT_PATHS:
        return _SYSTEM_FONT_PATHS[pattern]
    for path_str in fallbacks:
        if Path(path_str).is_file():
            _SYSTEM_FONT_PATHS[pattern] = path_str
            return path_str
    if shutil.which("fc-match"):
        try:
            proc = subprocess.run(
                ["fc-match", "-f", "%{file}", pattern],
                capture_output=True,
                text=True,
                timeout=1.5,
            )
            found = proc.stdout.strip()
            if proc.returncode == 0 and found and Path(found).is_file():
                _SYSTEM_FONT_PATHS[pattern] = found
                return found
        except Exception:
            pass
    _SYSTEM_FONT_PATHS[pattern] = None
    return None


def _get_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    sz = max(8, size)
    key = ("bold" if bold else "regular", sz)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]

    if IS_WINDOWS:
        candidates = (
            ["segoeuib.ttf", "arialbd.ttf", "segoeui.ttf"]
            if bold
            else ["segoeui.ttf", "arial.ttf"]
        )
    elif IS_MACOS:
        candidates = (
            [
                "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                "/System/Library/Fonts/HelveticaNeue.ttc",
                "/System/Library/Fonts/SFNS.ttf",
                "/System/Library/Fonts/Helvetica.ttc",
            ]
            if bold
            else [
                "/System/Library/Fonts/Supplemental/Arial.ttf",
                "/System/Library/Fonts/HelveticaNeue.ttc",
                "/System/Library/Fonts/SFNS.ttf",
                "/System/Library/Fonts/Helvetica.ttc",
            ]
        )
    else:
        linux_fallbacks = (
            [
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
                "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
                "/usr/share/fonts/noto/NotoSans-Bold.ttf",
                "/usr/share/fonts/truetype/ubuntu/Ubuntu-B.ttf",
            ]
            if bold
            else [
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/usr/share/fonts/TTF/DejaVuSans.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
                "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
                "/usr/share/fonts/noto/NotoSans-Regular.ttf",
                "/usr/share/fonts/truetype/ubuntu/Ubuntu-R.ttf",
            ]
        )
        matched = _find_linux_font("sans:bold" if bold else "sans", linux_fallbacks)
        candidates = ([matched] if matched else []) + ["DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"]

    for name in candidates:
        try:
            font = ImageFont.truetype(name, sz)
            _FONT_CACHE[key] = font
            return font
        except OSError:
            continue
    font = ImageFont.load_default()
    _FONT_CACHE[key] = font
    return font


def _get_emoji_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    sz = max(12, size)
    key = ("emoji", sz)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]

    if IS_WINDOWS:
        candidates = ["seguiemj.ttf", "segoeui.ttf"]
    elif IS_MACOS:
        candidates = [
            "/System/Library/Fonts/Apple Color Emoji.ttc",
            "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        ]
    else:
        matched = _find_linux_font(
            "emoji",
            [
                "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf",
                "/usr/share/fonts/noto/NotoColorEmoji.ttf",
                "/usr/share/fonts/truetype/ancient-scripts/Symbola_hint.ttf",
                "/usr/share/fonts/TTF/Symbola.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            ],
        )
        candidates = [matched] if matched else []

    for name in candidates:
        try:
            font = ImageFont.truetype(name, sz)
            _FONT_CACHE[key] = font
            return font
        except OSError:
            continue
    return _get_font(size, bold=True)


def _make_gradient(size: int, c1: tuple[int, int, int], c2: tuple[int, int, int]) -> Image.Image:
    img = Image.new("RGB", (size, size), c1)
    if c1 == c2:
        return img
    draw = ImageDraw.Draw(img)
    for y in range(size):
        t = y / max(1, size - 1)
        r = int(c1[0] + (c2[0] - c1[0]) * t)
        g = int(c1[1] + (c2[1] - c1[1]) * t)
        b = int(c1[2] + (c2[2] - c1[2]) * t)
        draw.line([(0, y), (size, y)], fill=(r, g, b))
    return img


def resolve_image_path(
    image_ref: str,
    icons_dir: Optional[Path] = None,
    icon_packs: Any = None,
) -> Optional[Path]:
    if not image_ref:
        return None
    if image_ref.startswith("pack:") and icon_packs is not None:
        return icon_packs.resolve_icon_ref(image_ref)
    if icons_dir is not None:
        p = icons_dir / Path(image_ref).name
        if p.is_file():
            return p
    return None


@lru_cache(maxsize=24)
def _load_frames(path: Path, mtime_ns: int, file_size: int) -> tuple[Image.Image, ...]:
    """Cache at most 32 display-sized frames per file, including static icons."""
    with Image.open(path) as image:
        count = getattr(image, "n_frames", 1)
        # Sample across the entire animation, even when count is not a multiple of 32.
        keep = {i * count // min(count, 32) for i in range(min(count, 32))}
        frames = []
        for index, frame in enumerate(ImageSequence.Iterator(image)):
            if index in keep:
                rgba = frame.convert("RGBA")
                if max(rgba.size) > 190:
                    rgba = ImageOps.fit(rgba, (190, 190), method=Image.Resampling.LANCZOS)
                frames.append(rgba)
        return tuple(frames)


def get_gif_frames(path: Path) -> tuple[Image.Image, ...]:
    """Return read-only cached icon frames. A static image has one frame."""
    try:
        info = path.stat()
        return _load_frames(path, info.st_mtime_ns, info.st_size)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return ()


def is_animated_image(image_ref: str, icons_dir: Optional[Path] = None, icon_packs: Any = None) -> bool:
    p = resolve_image_path(image_ref, icons_dir, icon_packs)
    if p is None or p.suffix.lower() not in {".gif", ".webp"}:
        return False
    return len(get_gif_frames(p)) > 1


def get_wallpaper_slice(wallpaper_path: Optional[Path], slot_key: int, size: int = 95) -> Optional[Image.Image]:
    """Slice a full-deck wallpaper image into 6x3 slot crops cleanly."""
    if wallpaper_path is None or not wallpaper_path.is_file():
        return None
    try:
        mtime = wallpaper_path.stat().st_mtime
    except OSError:
        return None
    cache_key = (str(wallpaper_path), mtime)
    slices = _WALLPAPER_CACHE.get(cache_key)
    if slices is None:
        try:
            with Image.open(wallpaper_path) as raw_img:
                src = raw_img.convert("RGB")
            canvas_w, canvas_h = 6 * 100, 3 * 100
            iw, ih = src.size
            ratio = max(canvas_w / max(1, iw), canvas_h / max(1, ih))
            nw, nh = max(1, int(iw * ratio)), max(1, int(ih * ratio))
            src = src.resize((nw, nh), Image.Resampling.LANCZOS)
            left = (nw - canvas_w) // 2
            top = (nh - canvas_h) // 2
            src = src.crop((left, top, left + canvas_w, top + canvas_h))
            slices = {}
            for r in range(3):
                for c in range(6):
                    k = r * 6 + c
                    slices[k] = src.crop((c * 100, r * 100, (c + 1) * 100, (r + 1) * 100))
            if len(_WALLPAPER_CACHE) > 6:
                _WALLPAPER_CACHE.clear()
            _WALLPAPER_CACHE[cache_key] = slices
        except Exception:
            return None
    tile = slices.get(slot_key)
    if tile is None:
        return None
    return tile.resize((size, size), Image.Resampling.LANCZOS)


def _draw_weather_glyph(draw: ImageDraw.ImageDraw, cond: str, cx: int, cy: int, r: int, accent: tuple[int, int, int]) -> None:
    w = max(3, r // 6)
    if cond == "sun":
        _draw_vector_icon(draw, "sun", cx, cy, r, (255, 212, 59))
    elif cond in ("cloud", "rain", "snow", "storm"):
        # Soft cloud silhouette
        draw.ellipse([cx - r * 0.72, cy - r * 0.25, cx - r * 0.05, cy + r * 0.35], fill=(226, 232, 240))
        draw.ellipse([cx - r * 0.32, cy - r * 0.58, cx + r * 0.42, cy + r * 0.25], fill=(241, 245, 249))
        draw.ellipse([cx + r * 0.10, cy - r * 0.25, cx + r * 0.72, cy + r * 0.35], fill=(226, 232, 240))
        draw.rectangle([cx - r * 0.45, cy, cx + r * 0.45, cy + r * 0.35], fill=(226, 232, 240))
        if cond == "rain":
            for dx in (-0.36, 0.0, 0.36):
                draw.line([(cx + r * dx, cy + r * 0.46), (cx + r * (dx - 0.14), cy + r * 0.78)], fill=(56, 189, 248), width=w)
        elif cond == "snow":
            for dx in (-0.34, 0.0, 0.34):
                draw.ellipse([cx + r * dx - 4, cy + r * 0.54, cx + r * dx + 4, cy + r * 0.54 + 8], fill=(248, 250, 252))
        elif cond == "storm":
            pts = [(cx + 4, cy + r * 0.32), (cx - 10, cy + r * 0.62), (cx + 2, cy + r * 0.62), (cx - 4, cy + r * 0.88), (cx + 14, cy + r * 0.52), (cx + 2, cy + r * 0.52)]
            draw.polygon(pts, fill=(250, 204, 21))
    else:
        _draw_vector_icon(draw, "sun", cx, cy, r, accent)


def _draw_vector_icon(
    draw: ImageDraw.ImageDraw,
    name: str,
    cx: int,
    cy: int,
    r: int,
    color: tuple[int, int, int],
) -> None:
    """Draw a clean geometric icon centered at (cx, cy) with radius r."""
    w = max(3, r // 6)
    if name == "play":
        pts = [(cx - r * 0.55, cy - r * 0.72), (cx + r * 0.75, cy), (cx - r * 0.55, cy + r * 0.72)]
        draw.polygon(pts, fill=color)
    elif name == "pause":
        bw = r * 0.34
        draw.rounded_rectangle([cx - r * 0.58, cy - r * 0.68, cx - r * 0.58 + bw, cy + r * 0.68], radius=4, fill=color)
        draw.rounded_rectangle([cx + r * 0.58 - bw, cy - r * 0.68, cx + r * 0.58, cy + r * 0.68], radius=4, fill=color)
    elif name == "next":
        pts = [(cx - r * 0.68, cy - r * 0.65), (cx + r * 0.30, cy), (cx - r * 0.68, cy + r * 0.65)]
        draw.polygon(pts, fill=color)
        draw.rounded_rectangle([cx + r * 0.42, cy - r * 0.65, cx + r * 0.68, cy + r * 0.65], radius=3, fill=color)
    elif name == "prev":
        pts = [(cx + r * 0.68, cy - r * 0.65), (cx - r * 0.30, cy), (cx + r * 0.68, cy + r * 0.65)]
        draw.polygon(pts, fill=color)
        draw.rounded_rectangle([cx - r * 0.68, cy - r * 0.65, cx - r * 0.42, cy + r * 0.65], radius=3, fill=color)
    elif name in ("volume", "mute"):
        pts = [
            (cx - r * 0.75, cy - r * 0.28),
            (cx - r * 0.35, cy - r * 0.28),
            (cx + r * 0.12, cy - r * 0.72),
            (cx + r * 0.12, cy + r * 0.72),
            (cx - r * 0.35, cy + r * 0.28),
            (cx - r * 0.75, cy + r * 0.28),
        ]
        draw.polygon(pts, fill=color)
        if name == "volume":
            draw.arc([cx - r * 0.15, cy - r * 0.45, cx + r * 0.52, cy + r * 0.45], -50, 50, fill=color, width=w)
            draw.arc([cx - r * 0.05, cy - r * 0.72, cx + r * 0.80, cy + r * 0.72], -50, 50, fill=color, width=w)
        else:
            draw.line([(cx + r * 0.32, cy - r * 0.35), (cx + r * 0.82, cy + r * 0.35)], fill=(239, 68, 68), width=w + 1)
            draw.line([(cx + r * 0.82, cy - r * 0.35), (cx + r * 0.32, cy + r * 0.35)], fill=(239, 68, 68), width=w + 1)
    elif name == "terminal":
        draw.rounded_rectangle([cx - r * 0.82, cy - r * 0.65, cx + r * 0.82, cy + r * 0.65], radius=8, outline=color, width=w)
        draw.line([(cx - r * 0.46, cy - r * 0.22), (cx - r * 0.15, cy + r * 0.02), (cx - r * 0.46, cy + r * 0.26)], fill=color, width=w, joint="curve")
        draw.line([(cx + r * 0.02, cy + r * 0.26), (cx + r * 0.48, cy + r * 0.26)], fill=color, width=w)
    elif name == "python":
        draw.rounded_rectangle([cx - r * 0.62, cy - r * 0.74, cx + r * 0.42, cy + r * 0.08], radius=12, fill=(55, 118, 171))
        draw.rounded_rectangle([cx - r * 0.42, cy - r * 0.08, cx + r * 0.62, cy + r * 0.74], radius=12, fill=(255, 212, 59))
        draw.ellipse([cx - r * 0.38, cy - r * 0.56, cx - r * 0.18, cy - r * 0.36], fill=(255, 255, 255))
        draw.ellipse([cx + r * 0.18, cy + r * 0.36, cx + r * 0.38, cy + r * 0.56], fill=(30, 35, 45))
    elif name == "globe":
        draw.ellipse([cx - r * 0.75, cy - r * 0.75, cx + r * 0.75, cy + r * 0.75], outline=color, width=w)
        draw.ellipse([cx - r * 0.36, cy - r * 0.75, cx + r * 0.36, cy + r * 0.75], outline=color, width=max(2, w - 1))
        draw.line([(cx - r * 0.75, cy), (cx + r * 0.75, cy)], fill=color, width=max(2, w - 1))
    elif name == "folder":
        draw.rounded_rectangle([cx - r * 0.80, cy - r * 0.38, cx + r * 0.80, cy + r * 0.65], radius=8, outline=color, width=w)
        draw.rounded_rectangle([cx - r * 0.80, cy - r * 0.64, cx - r * 0.05, cy - r * 0.24], radius=6, fill=color)
    elif name in ("back", "arrow-left"):
        draw.line([(cx + r * 0.65, cy), (cx - r * 0.55, cy)], fill=color, width=w + 1)
        draw.line([(cx - r * 0.08, cy - r * 0.50), (cx - r * 0.58, cy), (cx - r * 0.08, cy + r * 0.50)], fill=color, width=w + 1)
    elif name == "arrow-right":
        draw.line([(cx - r * 0.65, cy), (cx + r * 0.55, cy)], fill=color, width=w + 1)
        draw.line([(cx + r * 0.08, cy - r * 0.50), (cx + r * 0.58, cy), (cx + r * 0.08, cy + r * 0.50)], fill=color, width=w + 1)
    elif name == "bolt":
        pts = [
            (cx + r * 0.12, cy - r * 0.80),
            (cx - r * 0.52, cy + r * 0.06),
            (cx - r * 0.02, cy + r * 0.06),
            (cx - r * 0.18, cy + r * 0.80),
            (cx + r * 0.52, cy - r * 0.08),
            (cx + r * 0.02, cy - r * 0.08),
        ]
        draw.polygon(pts, fill=color)
    elif name == "keyboard":
        draw.rounded_rectangle([cx - r * 0.84, cy - r * 0.50, cx + r * 0.84, cy + r * 0.50], radius=8, outline=color, width=w)
        for kx in (-0.48, -0.16, 0.16, 0.48):
            draw.rectangle([cx + r * (kx - 0.09), cy - r * 0.24, cx + r * (kx + 0.09), cy - r * 0.04], fill=color)
        draw.rectangle([cx - r * 0.42, cy + r * 0.12, cx + r * 0.42, cy + r * 0.28], fill=color)
    elif name == "app":
        gap = r * 0.12
        sq = r * 0.66
        for sx in (-1, 1):
            for sy in (-1, 1):
                x0 = cx + (gap if sx > 0 else -sq)
                x1 = cx + (sq if sx > 0 else -gap)
                y0 = cy + (gap if sy > 0 else -sq)
                y1 = cy + (sq if sy > 0 else -gap)
                draw.rounded_rectangle([x0, y0, x1, y1], radius=6, fill=color)
    elif name == "webhook":
        draw.ellipse([cx - r * 0.24, cy - r * 0.72, cx + r * 0.24, cy - r * 0.24], outline=color, width=w)
        draw.ellipse([cx - r * 0.72, cy + r * 0.22, cx - r * 0.24, cy + r * 0.70], outline=color, width=w)
        draw.ellipse([cx + r * 0.24, cy + r * 0.22, cx + r * 0.72, cy + r * 0.70], outline=color, width=w)
        draw.line([(cx, cy - r * 0.24), (cx - r * 0.36, cy + r * 0.26)], fill=color, width=w)
        draw.line([(cx, cy - r * 0.24), (cx + r * 0.36, cy + r * 0.26)], fill=color, width=w)
    elif name == "sun":
        draw.ellipse([cx - r * 0.38, cy - r * 0.38, cx + r * 0.38, cy + r * 0.38], fill=color)
        for deg in range(0, 360, 45):
            rad = math.radians(deg)
            draw.line(
                [
                    (cx + math.cos(rad) * r * 0.56, cy + math.sin(rad) * r * 0.56),
                    (cx + math.cos(rad) * r * 0.82, cy + math.sin(rad) * r * 0.82),
                ],
                fill=color,
                width=w,
            )
    elif name == "moon":
        draw.ellipse([cx - r * 0.65, cy - r * 0.65, cx + r * 0.65, cy + r * 0.65], fill=color)
        draw.ellipse([cx - r * 0.25, cy - r * 0.75, cx + r * 0.85, cy + r * 0.35], fill=(18, 24, 38))
    elif name == "power":
        draw.arc([cx - r * 0.65, cy - r * 0.65, cx + r * 0.65, cy + r * 0.65], -55, 235, fill=color, width=w + 1)
        draw.line([(cx, cy - r * 0.82), (cx, cy - r * 0.12)], fill=color, width=w + 1)
    elif name == "clock":
        draw.ellipse([cx - r * 0.72, cy - r * 0.72, cx + r * 0.72, cy + r * 0.72], outline=color, width=w)
        draw.line([(cx, cy), (cx, cy - r * 0.44)], fill=color, width=w)
        draw.line([(cx, cy), (cx + r * 0.34, cy + r * 0.16)], fill=color, width=w)
    elif name == "cpu":
        draw.rounded_rectangle([cx - r * 0.52, cy - r * 0.52, cx + r * 0.52, cy + r * 0.52], radius=6, outline=color, width=w)
        draw.rounded_rectangle([cx - r * 0.22, cy - r * 0.22, cx + r * 0.22, cy + r * 0.22], radius=3, fill=color)
        for off in (-0.28, 0.0, 0.28):
            draw.line([(cx + r * off, cy - r * 0.78), (cx + r * off, cy - r * 0.52)], fill=color, width=w)
            draw.line([(cx + r * off, cy + r * 0.52), (cx + r * off, cy + r * 0.78)], fill=color, width=w)
            draw.line([(cx - r * 0.78, cy + r * off), (cx - r * 0.52, cy + r * off)], fill=color, width=w)
            draw.line([(cx + r * 0.52, cy + r * off), (cx + r * 0.78, cy + r * off)], fill=color, width=w)
    elif name == "ram":
        draw.rounded_rectangle([cx - r * 0.80, cy - r * 0.40, cx + r * 0.80, cy + r * 0.32], radius=6, outline=color, width=w)
        for off in (-0.45, 0.0, 0.45):
            draw.rectangle([cx + r * (off - 0.12), cy - r * 0.18, cx + r * (off + 0.12), cy + r * 0.10], fill=color)
            draw.line([(cx + r * off, cy + r * 0.32), (cx + r * off, cy + r * 0.62)], fill=color, width=w)
    elif name == "network":
        draw.line([(cx - r * 0.30, cy + r * 0.58), (cx - r * 0.30, cy - r * 0.58)], fill=color, width=w)
        draw.line([(cx - r * 0.58, cy - r * 0.26), (cx - r * 0.30, cy - r * 0.58), (cx - r * 0.02, cy - r * 0.26)], fill=color, width=w)
        draw.line([(cx + r * 0.30, cy - r * 0.58), (cx + r * 0.30, cy + r * 0.58)], fill=color, width=w)
        draw.line([(cx + r * 0.02, cy + r * 0.26), (cx + r * 0.30, cy + r * 0.58), (cx + r * 0.58, cy + r * 0.26)], fill=color, width=w)
    elif name == "disk":
        draw.rounded_rectangle([cx - r * 0.68, cy - r * 0.68, cx + r * 0.68, cy + r * 0.68], radius=10, outline=color, width=w)
        draw.ellipse([cx - r * 0.34, cy - r * 0.42, cx + r * 0.34, cy + r * 0.26], outline=color, width=w)
        draw.ellipse([cx - r * 0.08, cy - r * 0.16, cx + r * 0.08, cy], fill=color)
    elif name == "music":
        draw.ellipse([cx - r * 0.66, cy + r * 0.22, cx - r * 0.18, cy + r * 0.66], fill=color)
        draw.ellipse([cx + r * 0.18, cy + r * 0.08, cx + r * 0.66, cy + r * 0.52], fill=color)
        draw.line([(cx - r * 0.22, cy + r * 0.40), (cx - r * 0.22, cy - r * 0.56), (cx + r * 0.62, cy - r * 0.72), (cx + r * 0.62, cy + r * 0.28)], fill=color, width=w + 1)
    elif name == "calc":
        draw.rounded_rectangle([cx - r * 0.62, cy - r * 0.76, cx + r * 0.62, cy + r * 0.76], radius=8, outline=color, width=w)
        draw.rectangle([cx - r * 0.38, cy - r * 0.54, cx + r * 0.38, cy - r * 0.24], fill=color)
        for gx in (-0.24, 0.24):
            for gy in (0.04, 0.42):
                draw.ellipse([cx + r * (gx - 0.11), cy + r * (gy - 0.11), cx + r * (gx + 0.11), cy + r * (gy + 0.11)], fill=color)
    elif name == "layers":
        for dy in (-0.36, 0.0, 0.36):
            pts = [(cx, cy + r * (dy - 0.24)), (cx + r * 0.72, cy + r * dy), (cx, cy + r * (dy + 0.24)), (cx - r * 0.72, cy + r * dy)]
            draw.polygon(pts, outline=color, width=max(2, w - 1))
    elif name == "star":
        pts = []
        for i in range(10):
            ang = math.radians(i * 36 - 90)
            rad = r * (0.78 if i % 2 == 0 else 0.34)
            pts.append((cx + math.cos(ang) * rad, cy + math.sin(ang) * rad))
        draw.polygon(pts, fill=color)
    elif name == "check":
        draw.line([(cx - r * 0.60, cy + r * 0.02), (cx - r * 0.12, cy + r * 0.52), (cx + r * 0.68, cy - r * 0.52)], fill=color, width=w + 2)
    elif name == "bell":
        draw.arc([cx - r * 0.56, cy - r * 0.66, cx + r * 0.56, cy + r * 0.42], 180, 360, fill=color, width=w + 1)
        draw.line([(cx - r * 0.56, cy - r * 0.12), (cx - r * 0.70, cy + r * 0.42), (cx + r * 0.70, cy + r * 0.42), (cx + r * 0.56, cy - r * 0.12)], fill=color, width=w)
        draw.ellipse([cx - r * 0.18, cy + r * 0.46, cx + r * 0.18, cy + r * 0.76], fill=color)
    elif name == "bookmark":
        pts = [
            (cx - r * 0.52, cy - r * 0.74),
            (cx + r * 0.52, cy - r * 0.74),
            (cx + r * 0.52, cy + r * 0.76),
            (cx, cy + r * 0.34),
            (cx - r * 0.52, cy + r * 0.76),
        ]
        draw.polygon(pts, fill=color)


def render_tile(
    style: dict,
    *,
    size: int = 95,
    icons_dir: Optional[Path] = None,
    icon_packs: Any = None,
    toggled: bool = False,
    widget_data: Optional[dict[str, Any]] = None,
    pressed: bool = False,
    anim_frame: int = 0,
    is_folder: bool = False,
    has_long_press: bool = False,
    obs_tally_label: Optional[str] = None,
    plugin_visual: Optional[dict[str, Any]] = None,
    layers=(),
) -> Image.Image:
    """Render a button or side-strip tile at 2x supersampling, downsampled to `size`x`size`."""
    scale = 2
    S = size * scale

    bg1 = _hex_to_rgb(style.get("bg", "#141926"), (20, 25, 38))
    bg2 = _hex_to_rgb(style.get("bg2") or style.get("bg", "#141926"), bg1)
    accent = _hex_to_rgb(style.get("accent", "#38bdf8"), (56, 189, 248))
    fg = _hex_to_rgb(style.get("fg", "#f8fafc"), (248, 250, 252))

    if pressed:
        bg1 = tuple(min(255, int(c * 0.65 + accent[i] * 0.35)) for i, c in enumerate(bg1))
        bg2 = tuple(min(255, int(c * 0.65 + accent[i] * 0.35)) for i, c in enumerate(bg2))

    img = _make_gradient(S, bg1, bg2)
    draw = ImageDraw.Draw(img, "RGBA")

    # Optional custom uploaded image or .sdIconPack image (supports animated GIFs!)
    image_ref = style.get("image") or ""
    has_custom_image = False
    img_path = resolve_image_path(image_ref, icons_dir, icon_packs)
    if img_path is not None:
        try:
            frames = get_gif_frames(img_path)
            if frames:
                loaded = frames[anim_frame % len(frames)]
                if loaded.size != (S, S):
                    loaded = ImageOps.fit(loaded, (S, S), method=Image.Resampling.LANCZOS)
                img.paste(loaded, (0, 0), loaded)
                has_custom_image = True
        except Exception:
            pass

    show_title = style.get("show_title", True) is not False
    font_size_mode = str(style.get("font_size") or "md").lower()
    font_mult = 0.84 if font_size_mode == "sm" else (1.18 if font_size_mode == "lg" else 1.0)
    text_align = str(style.get("text_align") or "bottom").lower()
    icon_scale_pct = max(55, min(145, int(style.get("icon_scale") or 100))) / 100.0

    title = (style.get("title") or "") if show_title else ""
    subtitle = (style.get("subtitle") or "") if show_title else ""
    icon_name = (style.get("icon") or "none").strip().lower()
    show_border = style.get("border", True)
    cx = S // 2

    # --- Elgato Stream Deck Plugin Tile Mode ---
    if plugin_visual is not None:
        pimg = plugin_visual.get("image")
        if pimg is not None:
            try:
                loaded = pimg.convert("RGBA")
                iw, ih = loaded.size
                ratio = max(S / max(1, iw), S / max(1, ih))
                nw, nh = max(1, int(iw * ratio)), max(1, int(ih * ratio))
                loaded = loaded.resize((nw, nh), Image.Resampling.LANCZOS)
                left = (nw - S) // 2
                top = (nh - S) // 2
                loaded = loaded.crop((left, top, left + S, top + S))
                img.paste(loaded, (0, 0), loaded)
            except Exception:
                pass

        draw_button_widgets(img, layers, style, background=True)
        ptitle = str(plugin_visual.get("title") or "") if plugin_visual.get("show_title", True) else ""
        if ptitle:
            palign = str(plugin_visual.get("title_alignment") or "bottom").lower()
            pcolor = _hex_to_rgb(str(plugin_visual.get("title_color") or "#ffffff"), fg)
            lines = [ln for ln in ptitle.splitlines() if ln.strip()] or [ptitle]
            lines = lines[:3]
            max_len = max(len(ln) for ln in lines)
            f_sz = int(S * (0.165 if max_len <= 7 else (0.135 if max_len <= 11 else 0.11)) * font_mult)
            if len(lines) > 1:
                f_sz = max(14, int(f_sz * 0.86))
            f_p = _get_font(f_sz, bold=True)
            line_h = int(f_sz * 1.18)
            total_h = line_h * len(lines)
            if palign == "top":
                y_start = int(S * 0.16)
            elif palign == "middle":
                y_start = (S - total_h) // 2 + line_h // 2
            else:
                y_start = S - int(S * 0.14) - (len(lines) - 1) * line_h

            # Subtle dark backdrop behind text for legibility over bright plugin artwork
            band_top = max(0, y_start - line_h // 2 - 6)
            band_bot = min(S, y_start + (len(lines) - 1) * line_h + line_h // 2 + 6)
            draw.rectangle([0, band_top, S, band_bot], fill=(8, 10, 16, 145))
            for idx, ln in enumerate(lines):
                yy = y_start + idx * line_h
                draw.text((cx + 1, yy + 1), ln, fill=(0, 0, 0, 220), font=f_p, anchor="mm")
                draw.text((cx, yy), ln, fill=pcolor, font=f_p, anchor="mm")

        if show_border and pressed:
            draw.rounded_rectangle([5, 5, S - 6, S - 6], radius=22, outline=(*accent, 255), width=6)

        badge = plugin_visual.get("badge")
        if badge == "alert":
            # Elgato-style yellow warning triangle with exclamation mark
            draw.rectangle([0, 0, S, S], fill=(15, 10, 4, 120))
            tri = [(cx, int(S * 0.18)), (int(S * 0.84), int(S * 0.80)), (int(S * 0.16), int(S * 0.80))]
            draw.polygon(tri, fill=(245, 158, 11, 245), outline=(254, 243, 199, 255))
            draw.text((cx, int(S * 0.58)), "!", fill=(20, 16, 8), font=_get_font(int(S * 0.34), bold=True), anchor="mm")
        elif badge == "ok":
            # Elgato-style green checkmark circle
            draw.rectangle([0, 0, S, S], fill=(4, 18, 10, 115))
            r_ok = int(S * 0.30)
            draw.ellipse([cx - r_ok, cx - r_ok, cx + r_ok, cx + r_ok], fill=(34, 197, 94, 245))
            draw.line(
                [(cx - int(r_ok * 0.45), cx + int(r_ok * 0.02)), (cx - int(r_ok * 0.10), cx + int(r_ok * 0.38)), (cx + int(r_ok * 0.48), cx - int(r_ok * 0.34))],
                fill=(255, 255, 255, 255),
                width=max(6, S // 20),
                joint="curve",
            )
        return img.resize((size, size), Image.Resampling.LANCZOS)

    draw_button_widgets(img, layers, style, background=True)
    # --- Specialized Widget Modes ---
    if widget_data is not None:
        if widget_data.get("accent_override"):
            accent = _hex_to_rgb(str(widget_data["accent_override"]), accent)
        wmode = widget_data.get("mode", "value")
        w_highlight = bool(widget_data.get("highlight"))

        if wmode == "now_playing":
            art_bytes = widget_data.get("art_bytes")
            if art_bytes:
                try:
                    art = Image.open(io.BytesIO(art_bytes)).convert("RGBA")
                    iw, ih = art.size
                    ratio = max(S / max(1, iw), S / max(1, ih))
                    nw, nh = max(1, int(iw * ratio)), max(1, int(ih * ratio))
                    art = art.resize((nw, nh), Image.Resampling.LANCZOS)
                    left = (nw - S) // 2
                    top = (nh - S) // 2
                    art = art.crop((left, top, left + S, top + S))
                    img.paste(art, (0, 0), art)
                except Exception:
                    pass
            # Bottom scrim for legibility
            draw.rectangle([0, int(S * 0.52), S, S], fill=(10, 12, 18, 200))
            if show_border:
                bcol = (34, 197, 94, 240) if widget_data.get("is_playing") else (*accent, 190)
                draw.rounded_rectangle([5, 5, S - 6, S - 6], radius=22, outline=bcol, width=5)
            # Play/pause indicator pill top-right
            badge_col = (34, 197, 94, 235) if widget_data.get("is_playing") else (148, 163, 184, 210)
            draw.rounded_rectangle([S - 38, 12, S - 12, 34], radius=8, fill=(10, 12, 18, 195))
            if widget_data.get("is_playing"):
                draw.polygon([(S - 30, 17), (S - 18, 23), (S - 30, 29)], fill=badge_col)
            else:
                draw.rectangle([S - 30, 17, S - 26, 29], fill=badge_col)
                draw.rectangle([S - 23, 17, S - 19, 29], fill=badge_col)
            if not art_bytes:
                _draw_vector_icon(draw, "music", cx, int(S * 0.30), int(S * 0.19), accent)
            t_txt = str(widget_data.get("title") or "No Media")[:13]
            a_txt = str(widget_data.get("artist") or "")[:14]
            draw.text((cx, int(S * 0.69)), t_txt, fill=fg, font=_get_font(int(S * 0.13), bold=True), anchor="mm")
            if a_txt:
                draw.text((cx, int(S * 0.86)), a_txt, fill=(203, 213, 225), font=_get_font(int(S * 0.105)), anchor="mm")
            return img.resize((size, size), Image.Resampling.LANCZOS)

        if wmode == "calendar":
            # Crisp tear-off calendar card
            hdr_h = int(S * 0.34)
            draw.rounded_rectangle([10, 10, S - 10, S - 10], radius=22, fill=(248, 250, 252, 255))
            draw.rounded_rectangle([10, 10, S - 10, 10 + hdr_h], radius=22, fill=(*accent, 255))
            draw.rectangle([10, 10 + hdr_h - 14, S - 10, 10 + hdr_h], fill=(*accent, 255))
            f_mon = _get_font(int(S * 0.16), bold=True)
            f_day = _get_font(int(S * 0.36), bold=True)
            f_wk = _get_font(int(S * 0.115), bold=True)
            draw.text((cx, 10 + hdr_h // 2), str(widget_data.get("month", "DEC")), fill=(20, 20, 22), font=f_mon, anchor="mm")
            draw.text((cx, int(S * 0.62)), str(widget_data.get("day", "26")), fill=(20, 20, 22), font=f_day, anchor="mm")
            draw.text((cx, int(S * 0.85)), str(widget_data.get("weekday", "SAT")), fill=(95, 105, 120), font=f_wk, anchor="mm")
            return img.resize((size, size), Image.Resampling.LANCZOS)

        if show_border:
            bw = 6 if (toggled or pressed or w_highlight) else 4
            border_col = (*accent, 255 if (toggled or pressed or w_highlight) else 205)
            draw.rounded_rectangle([5, 5, S - 6, S - 6], radius=22, outline=border_col, width=bw)

        if wmode == "weather":
            _draw_weather_glyph(draw, str(widget_data.get("condition", "cloud")), cx, int(S * 0.31), int(S * 0.21), accent)
            f_temp = _get_font(int(S * 0.21), bold=True)
            f_city = _get_font(int(S * 0.115), bold=True)
            draw.text((cx, int(S * 0.65)), str(widget_data.get("temp", "--°")), fill=fg, font=f_temp, anchor="mm")
            draw.text((cx, int(S * 0.84)), str(widget_data.get("city", "")), fill=accent, font=f_city, anchor="mm")
            return img.resize((size, size), Image.Resampling.LANCZOS)

        if wmode == "spectrum":
            bars = widget_data.get("bars") or [0.2, 0.4, 0.6, 0.5, 0.3, 0.2]
            pad_x = int(S * 0.14)
            bar_bottom = int(S * 0.74)
            bar_max_h = int(S * 0.52)
            n_bars = len(bars)
            gap = 6
            bw = max(8, (S - 2 * pad_x - (n_bars - 1) * gap) // max(1, n_bars))
            for i, lvl in enumerate(bars):
                bh = max(10, int(bar_max_h * float(lvl)))
                x0 = pad_x + i * (bw + gap)
                y0 = bar_bottom - bh
                draw.rounded_rectangle([x0, y0, x0 + bw, bar_bottom], radius=4, fill=(*accent, 240))
            f_sub = _get_font(int(S * 0.12), bold=True)
            draw.text((cx, int(S * 0.86)), str(widget_data.get("sub", "AUDIO")), fill=fg, font=f_sub, anchor="mm")
            return img.resize((size, size), Image.Resampling.LANCZOS)

        if wmode == "gauge":
            pct = max(0.0, min(100.0, float(widget_data.get("pct", 0.0))))
            val_str = str(widget_data.get("value", ""))
            sub_str = (
                str(widget_data.get("sub") or style.get("subtitle") or "")
                if widget_data.get("prefer_sub")
                else str(style.get("subtitle") or widget_data.get("sub", ""))
            )
            v_scale = 0.24 if len(val_str) <= 4 else (0.19 if len(val_str) <= 6 else 0.15)
            f_val = _get_font(int(S * v_scale), bold=True)
            f_sub = _get_font(int(S * 0.125), bold=True)
            draw.text((cx, int(S * 0.34)), val_str, fill=fg, font=f_val, anchor="mm")
            if sub_str:
                draw.text((cx, int(S * 0.60)), sub_str, fill=accent, font=f_sub, anchor="mm")
            pad = int(S * 0.14)
            bar_y0, bar_y1 = int(S * 0.75), int(S * 0.84)
            draw.rounded_rectangle([pad, bar_y0, S - pad, bar_y1], radius=6, fill=(255, 255, 255, 35))
            fill_w = int((S - 2 * pad) * (pct / 100.0))
            if fill_w > 4:
                draw.rounded_rectangle([pad, bar_y0, pad + fill_w, bar_y1], radius=6, fill=(*accent, 255))
            return img.resize((size, size), Image.Resampling.LANCZOS)

        # Default "value" widget mode (clock, world clock, stopwatch, net speed, page indicator, note)
        val_str = str(widget_data.get("value", ""))
        sub_str = (
            str(widget_data.get("sub") or style.get("subtitle") or "")
            if widget_data.get("prefer_sub")
            else str(style.get("subtitle") or widget_data.get("sub", ""))
        )
        if icon_name and icon_name != "none" and icon_name in BUILTIN_ICONS and len(val_str) <= 6:
            _draw_vector_icon(draw, icon_name, cx, int(S * 0.28), int(S * 0.16), accent)
            v_scale = 0.18 if len(val_str) <= 5 else 0.145
            f_val = _get_font(int(S * v_scale), bold=True)
            f_sub = _get_font(int(S * 0.115), bold=True)
            draw.text((cx, int(S * 0.64)), val_str, fill=fg, font=f_val, anchor="mm")
            if sub_str:
                draw.text((cx, int(S * 0.83)), sub_str, fill=(203, 213, 225), font=f_sub, anchor="mm")
        else:
            v_scale = 0.25 if len(val_str) <= 5 else (0.19 if len(val_str) <= 8 else 0.14)
            f_val = _get_font(int(S * v_scale), bold=True)
            f_sub = _get_font(int(S * 0.13), bold=True)
            draw.text((cx, int(S * 0.42)), val_str, fill=fg, font=f_val, anchor="mm")
            if sub_str:
                draw.text((cx, int(S * 0.72)), sub_str, fill=accent, font=f_sub, anchor="mm")
        return img.resize((size, size), Image.Resampling.LANCZOS)

    # --- Standard / Custom Image / Vector / Typographic Tile ---
    if obs_tally_label == "MUTED":
        # Subtle crimson wash so muted audio keys stand out immediately in peripheral vision
        draw.rectangle([0, 0, S, S], fill=(220, 38, 38, 48))

    if has_custom_image and (title or subtitle):
        if text_align == "top":
            draw.rectangle([0, 0, S, int(S * 0.44)], fill=(10, 12, 18, 175))
        elif text_align == "middle":
            draw.rectangle([0, int(S * 0.28), S, int(S * 0.72)], fill=(10, 12, 18, 170))
        else:
            draw.rectangle([0, int(S * 0.56), S, S], fill=(10, 12, 18, 175))

    is_chapter_tally = bool(obs_tally_label and (obs_tally_label.startswith("CH ") or obs_tally_label.startswith("#")))

    if show_border:
        bw = 6 if (toggled or pressed or obs_tally_label) else 4
        if obs_tally_label in ("REC", "MUTED"):
            tally_col = (239, 68, 68)
        elif obs_tally_label == "LIVE":
            tally_col = (192, 132, 252)
        elif is_chapter_tally:
            tally_col = (245, 158, 11)
        else:
            tally_col = (34, 197, 94)
        base_col = tally_col if obs_tally_label else accent
        border_col = (*base_col, 255 if (toggled or pressed or obs_tally_label) else 205)
        draw.rounded_rectangle([5, 5, S - 6, S - 6], radius=22, outline=border_col, width=bw)

    if obs_tally_label:
        if obs_tally_label in ("REC", "MUTED"):
            pill_col = (239, 68, 68, 240)
        elif obs_tally_label == "LIVE":
            pill_col = (168, 85, 247, 240)
        elif is_chapter_tally:
            pill_col = (217, 119, 6, 245)
        else:
            pill_col = (34, 197, 94, 240)
        draw.rounded_rectangle([S - 66, 12, S - 12, 34], radius=10, fill=pill_col)
        draw.text((S - 39, 23), obs_tally_label[:5], fill=(255, 255, 255), font=_get_font(15, bold=True), anchor="mm")
    elif toggled:
        draw.ellipse([S - 28, 14, S - 14, 28], fill=(*accent, 255))
    elif is_folder:
        draw.rounded_rectangle([S - 36, 14, S - 14, 24], radius=4, fill=(*accent, 210))

    if has_long_press:
        draw.ellipse([S - 22, S - 22, S - 13, S - 13], fill=(*accent, 190))

    # Reflect live OBS audio mute/unmute state directly in speaker icons
    effective_icon = icon_name
    icon_color = accent
    if icon_name in ("volume", "mute"):
        if obs_tally_label == "MUTED":
            effective_icon = "mute"
            icon_color = (248, 113, 113)
        elif obs_tally_label == "ON":
            effective_icon = "volume"
            icon_color = (34, 197, 94)

    emoji_char = str(style.get("emoji") or "").strip()

    if has_custom_image:
        ty = 0.22 if text_align == "top" else (0.46 if text_align == "middle" else (0.74 if subtitle else 0.80))
        sy = 0.36 if text_align == "top" else (0.62 if text_align == "middle" else 0.89)
        if title:
            f_t = _get_font(int(S * (0.16 if len(title) <= 8 else 0.13) * font_mult), bold=True)
            draw.text((cx, int(S * ty)), title, fill=fg, font=f_t, anchor="mm")
        if subtitle:
            f_s = _get_font(int(S * 0.115 * font_mult), bold=False)
            draw.text((cx, int(S * sy)), subtitle, fill=accent, font=f_s, anchor="mm")
    elif emoji_char:
        em_y = int(S * (0.66 if text_align == "top" and (title or subtitle) else (0.36 if (title or subtitle) else 0.50)))
        em_size = int(S * (0.32 if (title or subtitle) else 0.44) * icon_scale_pct)
        f_em = _get_emoji_font(em_size)
        try:
            draw.text((cx, em_y), emoji_char, font=f_em, anchor="mm", embedded_color=True)
        except TypeError:
            draw.text((cx, em_y), emoji_char, fill=fg, font=f_em, anchor="mm")
        if title:
            ty_e = 0.20 if text_align == "top" else (0.71 if subtitle else 0.77)
            t_scale = (0.155 if len(title) <= 6 else 0.125) * font_mult
            draw.text((cx, int(S * ty_e)), title, fill=fg, font=_get_font(int(S * t_scale), bold=True), anchor="mm")
        if subtitle:
            sy_e = 0.34 if text_align == "top" else 0.87
            draw.text((cx, int(S * sy_e)), subtitle, fill=(203, 213, 225), font=_get_font(int(S * 0.11 * font_mult)), anchor="mm")
    elif effective_icon and effective_icon != "none" and effective_icon in BUILTIN_ICONS:
        if title or subtitle:
            if text_align == "top":
                _draw_vector_icon(draw, effective_icon, cx, int(S * 0.66), int(S * 0.20 * icon_scale_pct), icon_color)
                if title:
                    t_scale = (0.16 if len(title) <= 6 else 0.13) * font_mult
                    draw.text((cx, int(S * 0.22)), title, fill=fg, font=_get_font(int(S * t_scale), bold=True), anchor="mm")
                if subtitle:
                    draw.text((cx, int(S * 0.36)), subtitle, fill=(203, 213, 225), font=_get_font(int(S * 0.11 * font_mult)), anchor="mm")
            else:
                _draw_vector_icon(draw, effective_icon, cx, int(S * 0.34), int(S * 0.21 * icon_scale_pct), icon_color)
                if title:
                    t_scale = (0.165 if len(title) <= 6 else (0.138 if len(title) <= 10 else 0.115)) * font_mult
                    f_t = _get_font(int(S * t_scale), bold=True)
                    draw.text((cx, int(S * (0.68 if subtitle else 0.74))), title, fill=fg, font=f_t, anchor="mm")
                if subtitle:
                    f_s = _get_font(int(S * 0.115 * font_mult), bold=False)
                    draw.text((cx, int(S * 0.85)), subtitle, fill=(203, 213, 225), font=f_s, anchor="mm")
        else:
            _draw_vector_icon(draw, effective_icon, cx, cx, int(S * 0.30 * icon_scale_pct), icon_color)
    else:
        ty_single = 0.26 if text_align == "top" else (0.74 if text_align == "bottom" else 0.50)
        if title and subtitle:
            t_scale = (0.24 if len(title) <= 5 else (0.18 if len(title) <= 8 else 0.14)) * font_mult
            f_t = _get_font(int(S * t_scale), bold=True)
            f_s = _get_font(int(S * 0.13 * font_mult), bold=True)
            draw.text((cx, int(S * 0.40)), title, fill=fg, font=f_t, anchor="mm")
            draw.text((cx, int(S * 0.70)), subtitle, fill=accent, font=f_s, anchor="mm")
        elif title:
            t_scale = (0.26 if len(title) <= 4 else (0.20 if len(title) <= 7 else 0.15)) * font_mult
            f_t = _get_font(int(S * t_scale), bold=True)
            draw.text((cx, int(S * ty_single)), title, fill=fg, font=f_t, anchor="mm")

    return img.resize((size, size), Image.Resampling.LANCZOS)


def render_empty_slot(size: int = 95, wallpaper_slice: Optional[Image.Image] = None) -> Image.Image:
    """Empty key (shows wallpaper slice if configured, otherwise subtle pure black)."""
    if wallpaper_slice is not None:
        return wallpaper_slice.resize((size, size), Image.Resampling.LANCZOS)
    return Image.new("RGB", (size, size), (0, 0, 0))


def image_to_data_url(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def draw_button_widgets(img, layers, style, *, background=False, pressed=False, toggled=False):
    """Composite graphs before the icon and the other layers in editor order."""
    from .button_widgets import number

    s = img.width
    for layer in layers:
        item = layer["item"]
        layout = item.get("layout", "badge")
        graph = layout == "background" and layer["history"]
        if bool(graph) != background:
            continue
        opacity = max(0, min(1, number(item.get("opacity"), 1)))
        if not opacity:
            continue
        color = _hex_to_rgb(layer["color"], (56, 189, 248))
        pct = layer["percent"]
        if pct is None and layout in ("progress_bar", "ring", "background"):
            layout = "badge"
        overlay = Image.new("RGBA", img.size)
        draw = ImageDraw.Draw(overlay)
        pos = str(item.get("position") or {"badge": "top-right", "subtitle": "bottom",
                  "progress_bar": "bottom"}.get(layout, "center"))
        def offset(axis):
            return round(max(-100, min(100, number(item.get(axis), 0))) * s / 100)

        def bounds(w, h):
            pad = round(s * .045)
            x = pad if "left" in pos else s-w-pad if "right" in pos else (s-w)//2
            y = pad if "top" in pos else s-h-pad if "bottom" in pos else (s-h)//2
            x = max(0, min(s-w, x + offset("x")))
            y = max(0, min(s-h, y + offset("y")))
            return x, y, x+w-1, y+h-1

        if layout == "full":
            full_style = {**style, "subtitle": "", "accent": layer["color"], "fg": layer["color"]}
            data = {**layer["data"], "accent_override": layer["color"]}
            full = render_tile(full_style, size=s, widget_data=data, pressed=pressed, toggled=toggled)
            overlay.paste(full, (0, 0))
        elif graph:
            points = layer["history"]
            x, y, right, bottom = bounds(round(s*.92), round(s*.64))
            line = [(round(right - i*(right-x)/31), round(bottom - v*(bottom-y)/100))
                    for i, v in enumerate(reversed(points))]
            if len(line) == 1:
                line.append((right - s//16, line[0][1]))
            draw.polygon([*line, (line[-1][0], bottom), (right, bottom)], fill=(*color, 65))
            draw.line(line, fill=color, width=max(2, s//45))
        elif layout == "ring":
            box = bounds(round(s*.89), round(s*.89))
            width = max(3, s//19)
            draw.ellipse(box, outline=(0, 0, 0, 175), width=width)
            if pct:
                draw.arc(box, -90, -90 + pct*3.6, fill=color, width=width)
        elif layout == "progress_bar":
            x, y, right, bottom = bounds(round(s*.9), round(s*.08))
            draw.rounded_rectangle((x, y, right, bottom), s//25, fill=(0, 0, 0, 205))
            if pct:
                draw.rounded_rectangle((x, y, x+round((right-x)*pct/100), bottom), s//25, fill=color)
        else:
            font = _get_font(round(max(8, min(24, number(item.get("font_size"), 13))) * s/95), bold=True)
            text = " ".join(layer["text"].split()) or "--"
            while len(text) > 1 and draw.textlength(text, font=font) > s*.82:
                text = text[:-1]
            width = round(s*.92) if layout == "subtitle" else round(draw.textlength(text, font=font)+s*.1)
            x, y, right, bottom = bounds(width, round(getattr(font, "size", 11)+s*.065))
            draw.rounded_rectangle((x, y, right, bottom), s//16, fill=(5, 9, 17, 222))
            draw.text(((x+right)//2, (y+bottom)//2), text, font=font, anchor="mm", fill=color)
        if opacity < 1:
            overlay.putalpha(overlay.getchannel("A").point(lambda a: round(a*opacity)))
        img.paste(overlay, (0, 0), overlay)
