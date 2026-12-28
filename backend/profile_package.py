"""Single-profile JSON packages with embedded raster icons."""

import base64
import copy
import io
import json
from pathlib import Path

from PIL import Image

from .config_store import validated_config
from .models import new_id
from .renderer import resolve_image_path

LIMIT = 32 * 1024 * 1024
FORMAT = "akp153-profile-v1"
EXTENSIONS = {"PNG": ".png", "GIF": ".gif", "JPEG": ".jpg", "WEBP": ".webp", "BMP": ".bmp"}


def _slots(slots):
    for slot in slots.values():
        yield slot
        yield from _slots(slot.get("folder_slots", {}))


def _actions(action):
    if not action:
        return
    yield action
    if action["type"] == "if_else":
        for branch in ("then", "else"):
            yield from _actions(action.get("params", {}).get(branch))
    if action["type"] == "multi":
        for step in action.get("params", {}).get("steps", []):
            yield from _actions(step)


def _prepare(profile, importing=False, plugins=None):
    old_id = profile["id"]
    profile["app_match"] = ""
    profile.pop("schedules", None)
    if importing:
        profile["id"] = new_id("prof")
    for page in profile["pages"]:
        if importing:
            page["id"] = new_id("page")
        for slot in _slots(page["slots"]):
            slot.pop("shortcut", None)
            for field in ("action", "action_on", "action_long"):
                for action in _actions(slot.get(field)):
                    params = action.setdefault("params", {})
                    if action["type"] == "elgato_plugin":
                        if plugins is not None and params.get("plugin_id"):
                            plugins.add(str(params["plugin_id"]))
                        params.pop("context_id", None)
                        if importing:
                            params["context_id"] = new_id("ctx")
                    if action["type"] == "profile" and params.get("profile_id") == old_id:
                        params["profile_id"] = profile["id"]
                    if importing and action["type"] == "widget" and params.get("kind") == "python_widget":
                        params["untrusted"] = True
            if importing and isinstance(slot.get("widgets"), list):
                for layer in slot["widgets"]:
                    if isinstance(layer, dict) and layer.get("kind") == "python_widget":
                        layer["untrusted"] = True
            for field in ("style", "style_on"):
                style = slot.get(field, {})
                if style.get("image"):
                    if not isinstance(style["image"], str):
                        raise ValueError("Invalid image reference.")
                    yield style


def duplicate(profile, names):
    """Reuse the package identity remapping without exporting or copying assets."""
    result = copy.deepcopy(profile)
    list(_prepare(result, importing=True))
    base = profile["name"] + " (copy)"
    name = base
    number = 2
    while name in names:
        name = f"{base} {number}"
        number += 1
    result["name"] = name
    return result


def copy_action(action):
    result = copy.deepcopy(action)
    for child in _actions(result):
        if child["type"] == "elgato_plugin":
            child.setdefault("params", {})["context_id"] = new_id("ctx")
    return result


def _extension(data):
    try:
        with Image.open(io.BytesIO(data), formats=list(EXTENSIONS)) as image:
            if image.width * image.height > 16777216:
                raise ValueError("Profile icon exceeds 16 megapixels.")
            ext = EXTENSIONS[image.format]
            image.verify()
            return ext
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("Unreadable profile icon.") from exc


def export_profile(engine, pid):
    with engine._lock:
        profile = next((copy.deepcopy(p) for p in engine.config["profiles"] if p["id"] == pid), None)
    if not profile:
        raise ValueError("Profile no longer available.")
    assets = {}
    total = 0
    plugins = set()
    for style in _prepare(profile, plugins=plugins):
        ref = style["image"]
        if ref in assets:
            continue
        path = resolve_image_path(ref, engine.icons_dir, engine.icon_packs)
        if not path or path.is_symlink() or path.suffix.lower() not in set(EXTENSIONS.values()) | {".jpeg"}:
            raise ValueError(f"Missing or unsupported icon: {ref}")
        total += path.stat().st_size
        if total > LIMIT:
            raise ValueError("Profile exceeds 32 MiB.")
        data = path.read_bytes()
        _extension(data)
        assets[ref] = base64.b64encode(data).decode("ascii")
    payload = json.dumps({"format": FORMAT, "profile": profile, "icons": assets, "plugins": sorted(plugins)}).encode()
    if len(payload) > LIMIT:
        raise ValueError("Profile exceeds 32 MiB.")
    return payload


def import_profile(engine, data):
    if len(data) > LIMIT:
        raise ValueError("Profile exceeds 32 MiB.")
    doc = json.loads(data)
    if not isinstance(doc, dict) or doc.get("format") != FORMAT or not isinstance(doc.get("icons"), dict):
        raise ValueError("Choose a Studio .akp153profile file.")
    profile = validated_config({"profiles": [doc.get("profile")]})["profiles"][0]
    files: dict[Path, bytes] = {}
    refs = {}
    for style in _prepare(profile, importing=True):
        ref = style["image"]
        if ref not in refs:
            encoded = doc["icons"].get(ref)
            if not isinstance(encoded, str):
                raise ValueError("Profile is missing an embedded icon.")
            raw = base64.b64decode(encoded, validate=True)
            name = new_id("shared") + _extension(raw)
            files[engine.icons_dir / name] = raw
            refs[ref] = name
        style["image"] = refs[ref]
    created = []
    with engine._lock:
        names = {p["name"] for p in engine.config["profiles"]}
        base = profile["name"]
        suffix = 2
        while profile["name"] in names:
            profile["name"] = f"{base} ({suffix})"
            suffix += 1
        candidate = {**engine.config, "profiles": [*engine.config["profiles"], profile]}
        try:
            for path, content in files.items():
                with path.open("xb") as stream:
                    created.append(path)
                    stream.write(content)
            engine._save_config_unlocked(candidate)
        except Exception:
            for path in created:
                path.unlink(missing_ok=True)
            raise
        engine.config = candidate
    engine._broadcast("state", engine.get_full_state())
    return profile["name"]
