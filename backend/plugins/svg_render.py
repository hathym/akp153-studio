"""SVG and Data-URI image decoder for Elgato Stream Deck plugins."""

from __future__ import annotations

import base64
import hashlib
import io
import threading
import urllib.parse
from collections import OrderedDict
from pathlib import Path
from typing import Optional

from PIL import Image

from .manifest import resolve_plugin_asset

try:
    import resvg_py  # type: ignore[import-not-found]
except Exception:
    resvg_py = None

_CACHE_LOCK = threading.Lock()
_IMG_CACHE: OrderedDict[str, Image.Image] = OrderedDict()
_MAX_CACHE_ITEMS = 128
_MAX_IMAGE_PAYLOAD_BYTES = 4 * 1024 * 1024  # 4 MB SVG / data-URI cap


def has_svg_renderer() -> bool:
    return resvg_py is not None


def _cache_get(key: str) -> Optional[Image.Image]:
    with _CACHE_LOCK:
        img = _IMG_CACHE.get(key)
        if img is not None:
            _IMG_CACHE.move_to_end(key)
            return img.copy()
    return None


def _cache_put(key: str, img: Image.Image) -> None:
    with _CACHE_LOCK:
        _IMG_CACHE[key] = img.copy()
        _IMG_CACHE.move_to_end(key)
        while len(_IMG_CACHE) > _MAX_CACHE_ITEMS:
            _IMG_CACHE.popitem(last=False)


def _fit_rgba(img: Image.Image, size: int) -> Image.Image:
    rgba = img.convert("RGBA")
    if rgba.size == (size, size):
        return rgba
    rgba.thumbnail((size, size), Image.Resampling.LANCZOS)
    if rgba.size == (size, size):
        return rgba
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ox = (size - rgba.width) // 2
    oy = (size - rgba.height) // 2
    canvas.paste(rgba, (ox, oy), rgba)
    return canvas


def rasterize_svg_string(
    svg_text: str,
    *,
    size: int = 190,
    resources_dir: Optional[Path] = None,
) -> Optional[Image.Image]:
    """Rasterize an SVG string into an RGBA Pillow image using resvg-py."""
    if not svg_text or not svg_text.strip():
        return None
    if resvg_py is None:
        return None

    key = hashlib.sha256(f"svg:{size}:{resources_dir or ''}:{svg_text}".encode("utf-8", errors="ignore")).hexdigest()
    cached = _cache_get(key)
    if cached is not None:
        return cached

    try:
        kwargs: dict[str, object] = {"svg_string": svg_text, "width": size, "height": size}
        if resources_dir is not None and resources_dir.is_dir():
            kwargs["resources_dir"] = str(resources_dir)
        png_bytes = resvg_py.svg_to_bytes(**kwargs)  # type: ignore[arg-type]
        with Image.open(io.BytesIO(png_bytes)) as im:
            out = _fit_rgba(im, size)
        _cache_put(key, out)
        return out
    except Exception:
        return None


def decode_plugin_image(
    image_ref: str,
    *,
    plugin_dir: Optional[Path] = None,
    size: int = 190,
) -> Optional[Image.Image]:
    """Decode an Elgato `setImage` payload (data URI, raw SVG, or plugin relative file) into RGBA Image."""
    raw = str(image_ref or "").strip()
    if not raw or len(raw) > _MAX_IMAGE_PAYLOAD_BYTES:
        return None

    # 1. Raw SVG markup (including optional <?xml ...?> prolog)
    raw_head = raw.lstrip()
    if raw_head.startswith("<svg") or (raw_head.startswith("<?xml") and "<svg" in raw_head[:512].lower()):
        return rasterize_svg_string(raw, size=size, resources_dir=plugin_dir)

    # 2. Data URI (data:image/png;base64,... or data:image/svg+xml,...)
    if raw.startswith("data:"):
        comma = raw.find(",")
        if comma < 0:
            return None
        header = raw[5:comma].lower()
        body = raw[comma + 1 :]
        is_b64 = ";base64" in header

        if "image/svg+xml" in header:
            try:
                if is_b64:
                    svg_bytes = base64.b64decode(body)
                    svg_str = svg_bytes.decode("utf-8", errors="replace")
                else:
                    svg_str = urllib.parse.unquote(body)
            except Exception:
                return None
            return rasterize_svg_string(svg_str, size=size, resources_dir=plugin_dir)

        # Raster data URI (PNG, JPEG, WEBP, GIF, BMP)
        cache_key = hashlib.sha256(f"data:{size}:{raw}".encode("utf-8", errors="ignore")).hexdigest()
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached
        try:
            img_bytes = base64.b64decode(body) if is_b64 else urllib.parse.unquote_to_bytes(body)
            with Image.open(io.BytesIO(img_bytes)) as im:
                out = _fit_rgba(im, size)
            _cache_put(cache_key, out)
            return out
        except Exception:
            return None

    # 3. Plugin-relative file path (supports .svg, .png, @2x, extensionless refs)
    if plugin_dir is not None:
        fp = resolve_plugin_asset(plugin_dir, raw)
        if fp is None:
            return None
        try:
            mtime = fp.stat().st_mtime
        except OSError:
            return None
        cache_key = f"file:{fp}:{mtime}:{size}"
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached
        if fp.suffix.lower() == ".svg":
            try:
                if fp.stat().st_size > _MAX_IMAGE_PAYLOAD_BYTES:
                    return None
                svg_str = fp.read_text(encoding="utf-8", errors="replace")
            except OSError:
                return None
            # rasterize_svg_string already caches by SVG hash; avoid double-caching
            return rasterize_svg_string(svg_str, size=size, resources_dir=fp.parent)
        try:
            with Image.open(fp) as im:
                out = _fit_rgba(im, size)
            _cache_put(cache_key, out)
            return out
        except Exception:
            return None

    return None
