"""Pre-built starter Profile Templates inspired by Stream Dock AJAZZ & pro workflows."""

from __future__ import annotations

import sys
from typing import Any

from .models import default_style, make_slot, new_id

IS_WINDOWS = sys.platform == "win32"
IS_MACOS = sys.platform == "darwin"

PROFILE_TEMPLATES = [
    {
        "id": "windows_control",
        "name": "System Control",
        "description": "Quick system controls, audio switcher, mic mute, calculator, screenshot, and telemetry.",
    },
    {
        "id": "media_console",
        "name": "Media & Audio Console",
        "description": "Playback transport, volume, audio output toggle, mic mute, soundboard stop, and visualizer.",
    },
    {
        "id": "obs_studio",
        "name": "OBS Streaming Studio",
        "description": "Record, Stream, Virtual Cam, Scenes, Audio Mute, Studio Mode, Screenshot, and live timers.",
    },
    {
        "id": "info_kanban",
        "name": "Information Kanban",
        "description": "Calendar, Weather, World Clocks, Stopwatch, Countdown Timer, CPU/RAM/GPU/Disk/Network telemetry.",
    },
    {
        "id": "dev_studio",
        "name": "Developer Productivity",
        "description": "Terminal, Git/Python scripts, VS Code hotkeys, Webhook triggers, and Pomodoro timer.",
    },
]


def build_template_profile(template_id: str) -> dict[str, Any]:
    if template_id == "windows_control":
        slots = {
            "0": make_slot("system", {"command": "show_desktop"}, title="Desktop", icon="app", accent="#38bdf8"),
            "1": make_slot("open_app", {"target": "calc.exe" if IS_WINDOWS else ("Calculator" if IS_MACOS else "gnome-calculator")}, title="Calc", icon="calc", accent="#FF784F"),
            "2": make_slot("system", {"command": "task_manager"}, title="Task Mgr", icon="cpu", accent="#22c55e"),
            "3": make_slot("system", {"command": "screenshot"}, title="Snip", icon="keyboard", accent="#a855f7"),
            "4": make_slot("system", {"command": "switch_display"}, title="Display", icon="layers", accent="#FFE58F"),
            "5": make_slot("widget", {"kind": "calendar"}, title="DATE", icon="clock", bg="#141824", bg2="#0b0e16", accent="#FF784F"),
            "6": make_slot("audio_device", {"mode": "cycle"}, title="Audio Out", subtitle="Switch", icon="volume", accent="#AFE4FF"),
            "7": make_slot(
                "audio_device",
                {"mode": "mic_mute"},
                title="Mic",
                subtitle="Live",
                icon="mute",
                accent="#22c55e",
                toggle_enabled=True,
                style_on=default_style(title="Mic", subtitle="MUTED", icon="mute", bg="#2d1218", bg2="#17080c", accent="#ef4444"),
            ),
            "8": make_slot("system", {"command": "lock_screen"}, title="Lock PC", icon="power", accent="#f59e0b"),
            "9": make_slot("system", {"command": "close_active_app"}, title="Close App", icon="back", accent="#f43f5e"),
            "10": make_slot("system", {"command": "dnd_notifications"}, title="Notify", icon="bell", accent="#B8B8FF"),
            "11": make_slot("widget", {"kind": "weather", "city": "Paris", "unit": "C"}, title="WX", icon="sun", bg="#141824", bg2="#0b0e16", accent="#FFE58F"),
            "12": make_slot("media", {"command": "vol_down"}, title="Vol −", icon="volume", accent="#94a3b8"),
            "13": make_slot("media", {"command": "vol_up"}, title="Vol +", icon="volume", accent="#38bdf8"),
            "14": make_slot("media", {"command": "vol_mute"}, title="Mute", icon="mute", accent="#f43f5e"),
            "15": make_slot("open_app", {"target": "explorer.exe" if IS_WINDOWS else "~"}, title="Files", icon="folder", accent="#E5F5BC"),
            "16": make_slot("sleep", {}, title="Sleep", icon="moon", accent="#818cf8"),
            "17": make_slot("widget", {"kind": "clock"}, title="TIME", icon="clock", bg="#141824", bg2="#0b0e16", accent="#38bdf8"),
        }
        return {"id": new_id("prof"), "name": "System Control", "app_match": "", "pages": [{"id": new_id("page"), "name": "Controls", "slots": slots}]}

    if template_id == "media_console":
        slots = {
            "0": make_slot("media", {"command": "prev"}, title="Prev", icon="prev", accent="#38bdf8"),
            "1": make_slot("media", {"command": "play_pause"}, title="Play", icon="play", accent="#22c55e"),
            "2": make_slot("media", {"command": "next"}, title="Next", icon="next", accent="#38bdf8"),
            "3": make_slot("media", {"command": "stop"}, title="Stop", icon="pause", accent="#f43f5e"),
            "4": make_slot("sound", {"mode": "stop_all"}, title="Stop SFX", icon="mute", accent="#FF784F"),
            "5": make_slot("widget", {"kind": "audio_meter"}, title="LEVEL", icon="music", bg="#141824", bg2="#0b0e16", accent="#FF784F"),
            "6": make_slot("media", {"command": "vol_down"}, title="Vol −", icon="volume", accent="#94a3b8"),
            "7": make_slot("media", {"command": "vol_up"}, title="Vol +", icon="volume", accent="#AFE4FF"),
            "8": make_slot("media", {"command": "vol_mute"}, title="Mute", icon="mute", accent="#f43f5e"),
            "9": make_slot("audio_device", {"mode": "cycle"}, title="Speakers", subtitle="Switch", icon="volume", accent="#FFE58F"),
            "10": make_slot("audio_device", {"mode": "mic_mute"}, title="Mic Mute", icon="mute", accent="#E5F5BC"),
            "11": make_slot("widget", {"kind": "clock"}, title="TIME", icon="clock", bg="#141824", bg2="#0b0e16", accent="#38bdf8"),
            "17": make_slot("widget", {"kind": "page_indicator"}, title="PAGE", icon="layers", bg="#141824", bg2="#0b0e16", accent="#B8B8FF"),
        }
        return {"id": new_id("prof"), "name": "Media & Audio", "app_match": "", "pages": [{"id": new_id("page"), "name": "Console", "slots": slots}]}

    if template_id == "obs_studio":
        slots = {
            "0": make_slot(
                "obs", {"command": "toggle_record"}, title="Record", icon="play", accent="#f43f5e",
                toggle_enabled=True,
                style_on=default_style(title="REC", subtitle="Active", icon="pause", bg="#331118", bg2="#1b090d", accent="#ef4444"),
            ),
            "1": make_slot(
                "obs", {"command": "toggle_stream"}, title="Stream", icon="webhook", accent="#a855f7",
                toggle_enabled=True,
                style_on=default_style(title="LIVE", subtitle="On Air", icon="bolt", bg="#261336", bg2="#130a1c", accent="#c084fc"),
            ),
            "2": make_slot("obs", {"command": "toggle_vcam"}, title="Virt Cam", icon="app", accent="#38bdf8"),
            "3": make_slot("obs", {"command": "toggle_studio_mode"}, title="Studio", icon="layers", accent="#FFE58F"),
            "4": make_slot("obs", {"command": "trigger_transition"}, title="Cut", icon="bolt", accent="#FF784F"),
            "5": make_slot("widget", {"kind": "stopwatch"}, title="ON AIR", icon="clock", bg="#141824", bg2="#0b0e16", accent="#ef4444"),
            "6": make_slot("obs", {"command": "set_scene", "scene": "Main"}, title="Scene 1", subtitle="Main", icon="layers", accent="#22c55e"),
            "7": make_slot("obs", {"command": "set_scene", "scene": "Starting Soon"}, title="Scene 2", subtitle="Intro", icon="layers", accent="#38bdf8"),
            "8": make_slot("obs", {"command": "set_scene", "scene": "BRB"}, title="Scene 3", subtitle="BRB", icon="layers", accent="#f59e0b"),
            "9": make_slot("obs", {"command": "toggle_mute", "input": "Mic/Aux"}, title="OBS Mic", subtitle="Audio", icon="volume", accent="#22c55e"),
            "10": make_slot("obs", {"command": "toggle_mute", "input": "Desktop Audio"}, title="Desktop", subtitle="Audio", icon="volume", accent="#38bdf8"),
            "11": make_slot("widget", {"kind": "cpu"}, title="CPU", icon="cpu", bg="#141824", bg2="#0b0e16", accent="#22c55e"),
            "12": make_slot("obs", {"command": "create_chapter", "chapter_name": ""}, title="Chapter", subtitle="Marker", icon="bookmark", accent="#f59e0b"),
            "13": make_slot("obs", {"command": "screenshot"}, title="Snap", icon="star", accent="#AFE4FF"),
            "17": make_slot("widget", {"kind": "gpu"}, title="GPU", icon="bolt", bg="#141824", bg2="#0b0e16", accent="#FF784F"),
        }
        return {"id": new_id("prof"), "name": "OBS Studio", "app_match": "obs64.exe" if IS_WINDOWS else "obs", "pages": [{"id": new_id("page"), "name": "Broadcast", "slots": slots}]}

    if template_id == "info_kanban":
        slots = {
            "0": make_slot("widget", {"kind": "calendar"}, title="DATE", icon="clock", accent="#FF784F"),
            "1": make_slot("widget", {"kind": "weather", "city": "Paris", "unit": "C"}, title="Weather", icon="sun", accent="#FFE58F"),
            "2": make_slot("widget", {"kind": "world_clock", "timezone": "UTC", "label": "UTC"}, title="UTC", icon="globe", accent="#AFE4FF"),
            "3": make_slot("widget", {"kind": "world_clock", "timezone": "America/New_York", "label": "NYC"}, title="NYC", icon="globe", accent="#B8B8FF"),
            "4": make_slot("widget", {"kind": "world_clock", "timezone": "Asia/Tokyo", "label": "TOKYO"}, title="TYO", icon="globe", accent="#FFC9D8"),
            "5": make_slot("widget", {"kind": "clock"}, title="LOCAL", icon="clock", bg="#141824", bg2="#0b0e16", accent="#38bdf8"),
            "6": make_slot("widget", {"kind": "cpu"}, title="CPU", icon="cpu", accent="#22c55e"),
            "7": make_slot("widget", {"kind": "ram"}, title="RAM", icon="ram", accent="#f59e0b"),
            "8": make_slot("widget", {"kind": "gpu"}, title="GPU", icon="bolt", accent="#FF784F"),
            "9": make_slot("widget", {"kind": "disk"}, title="DISK", icon="disk", accent="#a855f7"),
            "10": make_slot("widget", {"kind": "battery"}, title="POWER", icon="power", accent="#E5F5BC"),
            "11": make_slot("widget", {"kind": "net_down"}, title="DOWN", icon="network", bg="#141824", bg2="#0b0e16", accent="#22c55e"),
            "12": make_slot("widget", {"kind": "stopwatch"}, title="STOPW", icon="clock", accent="#38bdf8"),
            "13": make_slot("widget", {"kind": "countdown", "duration_sec": 1500}, title="25m", icon="bell", accent="#FF784F"),
            "14": make_slot("widget", {"kind": "note", "text": "TASKS", "counter": True}, title="TASKS", icon="check", accent="#FFE58F"),
            "15": make_slot("widget", {"kind": "audio_meter"}, title="AUDIO", icon="music", accent="#FFC9D8"),
            "16": make_slot("widget", {"kind": "page_indicator"}, title="PAGE", icon="layers", accent="#B8B8FF"),
            "17": make_slot("widget", {"kind": "net_up"}, title="UP", icon="network", bg="#141824", bg2="#0b0e16", accent="#a855f7"),
        }
        return {"id": new_id("prof"), "name": "Information Kanban", "app_match": "", "pages": [{"id": new_id("page"), "name": "Kanban", "slots": slots}]}

    # Default: dev_studio
    slots = {
        "0": make_slot("open_app", {"target": "wt.exe" if IS_WINDOWS else ("Terminal" if IS_MACOS else "x-terminal-emulator")}, title="Terminal", icon="terminal", accent="#22c55e"),
        "1": make_slot("hotkey", {"keys": "Cmd+Shift+P" if IS_MACOS else "Ctrl+Shift+P"}, title="Palette", subtitle="VS Code", icon="keyboard", accent="#38bdf8"),
        "2": make_slot("hotkey", {"keys": "Ctrl+`"}, title="Toggle", subtitle="Term", icon="terminal", accent="#FFE58F"),
        "3": make_slot("shell", {"shell": "powershell" if IS_WINDOWS else ("zsh" if IS_MACOS else "bash"), "command": "git status -sb"}, title="Git Stat", icon="layers", accent="#FF784F"),
        "4": make_slot("python", {"mode": "inline", "code": "import sys, platform\nprint(f'Python {sys.version.split()[0]} on {platform.node()}')"}, title="Py Info", icon="python", accent="#facc15"),
        "5": make_slot("widget", {"kind": "countdown", "duration_sec": 1500}, title="POMO", icon="clock", bg="#141824", bg2="#0b0e16", accent="#FF784F"),
        "6": make_slot("open_url", {"url": "https://github.com"}, title="GitHub", icon="globe", accent="#FAF9F6"),
        "7": make_slot("http", {"method": "GET", "url": "https://api.github.com/zen"}, title="Zen API", icon="webhook", accent="#a855f7"),
        "8": make_slot("widget", {"kind": "note", "text": "BUGS", "counter": True}, title="BUGS", icon="check", accent="#FFC9D8"),
        "11": make_slot("widget", {"kind": "cpu"}, title="CPU", icon="cpu", bg="#141824", bg2="#0b0e16", accent="#22c55e"),
        "17": make_slot("widget", {"kind": "ram"}, title="RAM", icon="ram", bg="#141824", bg2="#0b0e16", accent="#f59e0b"),
    }
    return {"id": new_id("prof"), "name": "Developer Studio", "app_match": "code.exe" if IS_WINDOWS else "code", "pages": [{"id": new_id("page"), "name": "Dev", "slots": slots}]}
