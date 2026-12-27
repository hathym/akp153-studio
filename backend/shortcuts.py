"""Register only configured Windows hotkeys on a dedicated message thread."""

import ctypes
import string
from ctypes import wintypes

MODIFIERS = {"Ctrl+Alt": 3, "Ctrl+Shift": 6, "Alt+Shift": 5, "Ctrl+Alt+Shift": 7}
KEYS = {key: ord(key) for key in string.ascii_uppercase + string.digits}
KEYS.update({f"F{i}": 0x6F + i for i in range(1, 12)})


def parse(shortcut):
    if not isinstance(shortcut, str):
        raise ValueError("Invalid shortcut.")
    mods, _, key = shortcut.rpartition("+")
    if mods not in MODIFIERS or key not in KEYS:
        raise ValueError("Choose a supported shortcut.")
    return MODIFIERS[mods], KEYS[key]


def bindings(slots):
    result = {}
    for key, slot in slots.items():
        shortcut = slot.get("shortcut")
        if shortcut:
            parse(shortcut)
            if shortcut in result:
                raise ValueError(f"{shortcut} is already assigned to key {result[shortcut] + 1}.")
            result[shortcut] = int(key)
    return result


def watch(engine, user32=None):
    if user32 is None:
        user32 = ctypes.windll.user32
    active = {}
    previous = None
    msg = wintypes.MSG()
    hotkey = 0x0312
    try:
        while not engine._stop_event.is_set():
            with engine._lock:
                current = bindings(engine.get_active_slots_dict())
            if current != previous:
                for ident in active:
                    user32.UnregisterHotKey(None, ident)
                active.clear()
                while user32.PeekMessageW(ctypes.byref(msg), None, hotkey, hotkey, 1):
                    pass
                for name, key in current.items():
                    mods, vk = parse(name)
                    ident = key + 1
                    if user32.RegisterHotKey(None, ident, mods | 0x4000, vk):
                        active[ident] = (name, key)
                    else:
                        error = f"Shortcut {name} is unavailable. Choose another combination."
                        engine.add_log("error", error)
                        engine._broadcast("toast", {"title": error, "tone": "danger"})
                previous = current
            while user32.PeekMessageW(ctypes.byref(msg), None, hotkey, hotkey, 1):
                if msg.wParam in active:
                    name, key = active[msg.wParam]
                    engine.trigger_slot(key, source="shortcut", shortcut=name)
            engine._stop_event.wait(0.03 if active else 0.25)
    finally:
        for ident in active:
            user32.UnregisterHotKey(None, ident)
