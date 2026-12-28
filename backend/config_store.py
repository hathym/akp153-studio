"""Validate deck documents before replacement and retain local recovery copies."""

import json
import os
import time
from pathlib import Path

from . import automation
from .shortcuts import bindings
from .driver import KEY_COUNT
from .models import create_default_config, ensure_valid_config


_KEYS = {str(i) for i in range(KEY_COUNT)}


def _check_action(action, key):
    if (not isinstance(action, dict) or not isinstance(action.get("type"), str)
            or not isinstance(action.get("params", {}), dict)):
        raise ValueError(f"Invalid action on key {key}.")
    params = action.get("params", {})
    if action["type"] == "variable":
        if params.get("operation", "set") not in automation.OPERATIONS:
            raise ValueError("Unknown variable operation.")
        if not all(isinstance(params.get(field, ""), str) for field in ("name", "value")):
            raise ValueError("Variable names and values must be text.")
    if action["type"] == "if_else":
        automation.check_rule(params)
        for branch in ("then", "else"):
            if branch in params:
                _check_action(params[branch], key)
    if action["type"] == "multi":
        steps = action.get("params", {}).get("steps", [])
        if not isinstance(steps, list):
            raise ValueError("Expected a list of steps.")
        for step in steps:
            _check_action(step, key)
            delay = step.get("delay_ms", 0)
            if type(delay) is not int or delay < 0:
                raise ValueError("Step delays must be non-negative milliseconds.")
            automation.check_rule(step)


def check_slots(slots):
    if not isinstance(slots, dict):
        raise ValueError("Expected a mapping of key numbers to slots.")
    for key, slot in slots.items():
        if key not in _KEYS or not isinstance(slot, dict):
            raise ValueError(f"Invalid slot {key}.")
        for field in ("action", "action_on", "action_long"):
            if field != "action" and field not in slot:
                continue
            _check_action(slot.get(field), key)
        for field in ("style", "style_on"):
            if not isinstance(slot.get(field, {}), dict):
                raise ValueError(f"Invalid {field} on key {key}.")
        layers = slot.get("widgets", [])
        if not isinstance(layers, list) or len(layers) > 8:
            raise ValueError(f"Expected up to eight widgets on key {key}.")
        ids = set()
        for index, layer in enumerate(layers):
            if not isinstance(layer, dict) or not isinstance(layer.get("kind"), str):
                raise ValueError(f"Invalid widget on key {key}.")
            ident = layer.get("id", str(index))
            if not isinstance(ident, str) or not ident or ident in ids:
                raise ValueError(f"Invalid or duplicate widget ID on key {key}.")
            ids.add(ident)
            if layer.get("layout", "badge") not in ("badge", "subtitle", "progress_bar", "ring", "background", "full"):
                raise ValueError(f"Unknown widget layout on key {key}.")
            if "duration_sec" in layer and (type(layer["duration_sec"]) is not int or abs(layer["duration_sec"]) > 2**31):
                raise ValueError(f"Invalid widget duration on key {key}.")
        if "folder_slots" in slot:
            check_slots(slot["folder_slots"])
    bindings(slots)


def _records(items, label):
    if not isinstance(items, list) or not items:
        raise ValueError(f"Configuration needs at least one {label}.")
    seen = set()
    for item in items:
        if not isinstance(item, dict):
            raise ValueError(f"Invalid {label}.")
        if not isinstance(item.get("name", ""), str):
            raise ValueError(f"Invalid {label} name.")
        if "id" in item:
            uid = item["id"]
            if not isinstance(uid, str) or not uid.strip() or uid in seen:
                raise ValueError(f"Invalid or duplicate {label} ID.")
            seen.add(uid)
        yield item


def validated_config(raw):
    if not isinstance(raw, dict):
        raise ValueError("Expected a Studio configuration object.")
    for profile in _records(raw.get("profiles"), "profile"):
        if not isinstance(profile.get("app_match", ""), str):
            raise ValueError("Invalid application match.")
        for page in _records(profile.get("pages"), "page"):
            check_slots(page.get("slots", {}))
    automation.check_schedules(raw["profiles"])
    if "active_profile_id" in raw and not isinstance(raw["active_profile_id"], str):
        raise ValueError("Invalid active profile ID.")
    for field in ("obs", "llm"):
        if not isinstance(raw.get(field, {}), dict):
            raise ValueError(f"Invalid {field} settings.")
    obs_cfg = raw.get("obs")
    if isinstance(obs_cfg, dict) and "port" in obs_cfg:
        port = obs_cfg["port"]
        if type(port) is not int or not (1 <= port <= 65535):
            raise ValueError("Invalid obs port.")
    llm_cfg = raw.get("llm")
    if isinstance(llm_cfg, dict):
        if "temperature" in llm_cfg and (
            isinstance(llm_cfg["temperature"], bool)
            or not isinstance(llm_cfg["temperature"], (int, float))
        ):
            raise ValueError("Invalid llm temperature.")
        if "max_tokens" in llm_cfg and (
            type(llm_cfg["max_tokens"]) is not int or llm_cfg["max_tokens"] < 1
        ):
            raise ValueError("Invalid llm max_tokens.")
    for field, limit in (("brightness", 100), ("sleep_timeout_min", None)):
        value = raw.get(field, 0)
        if type(value) is not int or value < 0 or (limit is not None and value > limit):
            raise ValueError(f"Invalid {field}.")
    return ensure_valid_config(raw)


def backups(path: Path):
    return sorted((path.parent / "backups").glob("config-*.json"), reverse=True)


def _write(path: Path, data: bytes) -> None:
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{time.time_ns()}.tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    try:
        fd = os.open(tmp, flags, 0o600)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                try:
                    os.fsync(stream.fileno())
                except OSError:
                    pass
        except Exception:
            try:
                os.close(fd)
            except OSError:
                pass
            raise
        if os.name == "posix":
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
        os.replace(tmp, path)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def save(path: Path, cfg):
    data = json.dumps(cfg, indent=2, allow_nan=False).encode()
    if path.exists():
        previous = path.read_bytes()
        if previous == data:
            return
        try:
            validated_config(json.loads(previous.decode("utf-8")))
        except (ValueError, RecursionError):
            _write(path.with_name(f"config-invalid-{time.time_ns()}.json"), previous)
        else:
            directory = path.parent / "backups"
            directory.mkdir(mode=0o700, exist_ok=True)
            copies = backups(path)
            if not copies or copies[0].read_bytes() != previous:
                _write(directory / f"config-{time.time_ns()}.json", previous)
            for old in backups(path)[5:]:
                old.unlink(missing_ok=True)
    _write(path, data)


def load(path: Path):
    notice = ""
    if path.exists():
        try:
            return validated_config(json.loads(path.read_text(encoding="utf-8"))), notice
        except (ValueError, RecursionError):
            damaged = path.with_name(f"config-invalid-{time.time_ns()}.json")
            path.replace(damaged)
            notice = f"Saved unreadable configuration as {damaged.name}. "
    for backup in backups(path):
        try:
            cfg = validated_config(json.loads(backup.read_text(encoding="utf-8")))
        except (OSError, ValueError, RecursionError):
            continue
        save(path, cfg)
        return cfg, notice + "Restored a local backup. Review backups in Settings."
    cfg = create_default_config()
    save(path, cfg)
    if notice:
        notice += "No valid backup found. Loaded defaults."
    return cfg, notice
