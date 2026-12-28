[← Actions Reference](actions-reference.md) · **Widgets Reference** · [OBS & Audio](obs-and-audio.md) · [AI & Python SDK](ai-and-python-sdk.md) · [Companion & Security](companion-and-security.md)

# Live Widgets Reference (18 Widgets)

AKP153 Studio transforms any of the 15 main keys or 3 right-hand side LCDs into a live, auto-refreshing display widget — complete with progress gauges, album artwork, weather glyphs, animated spectrum bars, and custom Python data feeds.

![Information Kanban — 18 Live Widgets Showcase](screenshots/studio-kanban-widgets.png)

> [!TIP]
> Want to try all widgets at once? Open **Profiles → Starter Templates** and click **Information Kanban** to populate an entire 18-key live dashboard in one click!

---

## Button widgets

In Studio 1.7.0, select a key, open **Widgets** and click **Add widget**. Choose a source and a layout. The selected key, Touch Deck and hardware share the same rendered preview. Use **Hide** to keep a layer without sampling it. The arrows move layers earlier or later in the drawing order. Each key supports up to eight layers.

- **Badge** shows a short value. **Subtitle** places it on a wider strip. Adjust text size, position, horizontal and vertical offsets, opacity and color.
- **Progress bar** and **Ring** show a value relative to the scale maximum. **Background graph** plots the last 32 samples behind the icon. Text-only readings fall back to a badge. Now Playing uses track progress when the player supplies a timeline.
- **Full tile** uses the standalone widget artwork. Put it first if you want badges or bars on top. A fully opaque tile covers the original artwork and background graph.
- **Threshold colors** apply when the value reaches or exceeds a warning or critical level. Critical takes priority. Use percentages for gauges, KiB/s for network speed, seconds for OBS recording time and raw numbers for Studio variables.

For example, select a key that toggles OBS recording. Enable OBS tally in Settings, add **OBS recording time** as a bottom subtitle, then add **OBS recording** as a top-left badge. Set its critical threshold to 100 to turn it red while recording. OBS also provides stream state, current scene and mute state for a named audio input.

Output volume, output mute and microphone mute use the default system devices. Linux needs wpctl or pactl. macOS treats zero microphone input volume as muted. Live audio peaks require Windows. Unavailable audio readings show N/A. A Studio variable uses its exact name without braces.

The refresh interval is a minimum delay between samples, from one second to one hour (0.24 seconds for audio peaks). Source caches and device polling can add latency. **Python Live** runs trusted local code automatically when visible. Its script interval is separate from the display interval.

Tap, toggle and long-press actions stay assigned to the key. For timers and counters, enable **Follow key presses** to start/pause or increment alongside a tap. An existing long-press event also resets these layers. Standalone widget actions keep the behavior in the catalog below.

## Complete Widget Catalog

| # | Widget `kind` | Display Mode | Refresh Cadence | Tap Action | Long-Press Action |
| :---: | :--- | :--- | :--- | :--- | :--- |
| 1 | `clock` | Icon + Value (`HH:MM` / `Day DD`) | 1 s | — | — |
| 2 | `calendar` | Tear-off Calendar Card (`MON` / `DD` / `DAY`) | 1 s | — | — |
| 3 | `weather` | Weather Icon + Temp + City | 15 min (cached) | Force refresh | — |
| 4 | `world_clock` | Value (`HH:MM` + label) | 1 s | — | — |
| 5 | `stopwatch` | Value (`MM:SS` / `H:MM:SS`) + highlight | 1 s | Start / Pause | Reset to `00:00` |
| 6 | `countdown` | Gauge Bar + Time / `DONE!` + chime | 1 s | Start / Pause (or reset when done) | Reset to configured duration |
| 7 | `now_playing` | Full-Bleed Album Art + Track/Artist + Play badge | ~2 s (SMTC) | Toggle Play / Pause | — |
| 8 | `audio_meter` | 6-Bar Live Spectrum Visualizer | 4 FPS (`0.24 s`) | — | — |
| 9 | `cpu` | Gauge Bar + `%` | 1 s | Open Task Manager | — |
| 10 | `ram` | Gauge Bar + `%` | 1 s | Open Task Manager | — |
| 11 | `gpu` | Gauge Bar + `%` + `°C` (NVIDIA) | 2.5 s | Open Task Manager | — |
| 12 | `disk` | Gauge Bar + `C:\` `%` | 1 s | Open Task Manager | — |
| 13 | `battery` | Gauge Bar + `%` (`CHARGING` / `BATTERY` / `AC`) | 1 s | — | — |
| 14 | `net_down` | Value (`K` / `M` per sec) | 1 s | Open Task Manager | — |
| 15 | `net_up` | Value (`K` / `M` per sec) | 1 s | Open Task Manager | — |
| 16 | `page_indicator` | Value (`1/3` + Page Name) | Live | — | — |
| 17 | `note` | Counter or 2-line Sticky Note | Live | Increment counter (`+1`) | Reset counter to `0` |
| 18 | `python_widget` | Custom Value or Gauge Bar + dynamic accent | `2–3600 s` | Force immediate re-run | — |

---

## Time, Calendar & Timer Widgets

### Clock & Date (`clock`)
Displays your local system time (`HH:MM`) and short date (`Sun 27`). Pair it with a built-in `clock` icon in the Appearance tab for a balanced dashboard look on Side LCD #1 (`S1`).

### Tear-Off Calendar Card (`calendar`)
Renders a high-contrast light tear-off desk calendar card with your chosen tile **Accent** color as the top month header banner, large bold day number, and weekday footer.

### World Clock (`world_clock`)
Tracks any secondary time zone alongside your local clock.
- **Parameters:**
  - `timezone`: Standard IANA time zone (e.g. `UTC`, `America/New_York`, `Europe/Paris`, `Asia/Tokyo`) or fixed UTC offset (`UTC+2`, `UTC-5`, `UTC+5.5`).
  - `label`: Short display label (up to 10 characters, e.g. `NYC`, `TYO`).

### Stopwatch (`stopwatch`)
Interactive per-slot elapsed timer with visual border highlight while running.
- **Tap** to start or pause.
- **Hold** (on protocol v3 decks or Touch Deck) to reset back to `00:00`.

### Countdown Timer (`countdown`)
Interactive Pomodoro / break / stream countdown gauge with a draining progress bar and a Windows notification chime (`winsound.MessageBeep`) upon completion.
- **Parameters:** `duration_sec` (minimum `5` seconds; default `300` = 5 min; Pomodoro preset = `1500` = 25 min).
- **States:** `TAP START` → `RUNNING` → `PAUSED` → `DONE!` / `TAP RESET`.
- **Editing duration** while stopped automatically updates the tile's remaining time immediately.

---

## Environment & Media Widgets

### Live Weather (`weather`)
Fetches real-time temperature and weather conditions via the free, keyless [Open-Meteo](https://open-meteo.com/) geocoding & forecast API and draws vector weather glyphs (`sun`, `cloud`, `rain`, `snow`, `storm`).
- **Parameters:**
  - `city`: Any city name (e.g. `Paris`, `Tokyo`, `San Francisco`).
  - `unit`: `C` (Celsius) or `F` (Fahrenheit).
- **Caching:** Automatically refreshes every 15 minutes in a background thread; **tap the key** anytime to force an immediate update.

### Now Playing (`now_playing`)
Reads Windows **System Media Transport Controls (SMTC)** — working with Spotify, YouTube Music, Chrome, Edge, Apple Music, VLC, and more — to render:
- Full-bleed **album cover art** directly on the LCD key (with a bottom legibility scrim).
- Live **track title** and **artist name**.
- Top-right **Play (green)** / **Pause (gray)** status indicator badge.
- **Tap the key** to toggle Play / Pause immediately.

### Live Audio Spectrum (`audio_meter`)
Renders 6 animated vertical equalizer bars driven by Windows master audio output peak levels via `pycaw` (`IAudioMeterInformation`) at 4 FPS.

---

## System Telemetry Widgets

All hardware gauges update every second (NVIDIA GPU polls every `2.5 s` via `nvidia-smi`) with color-coded accent borders and progress bars. **Tapping** `cpu`, `ram`, `gpu`, `disk`, `net_down`, or `net_up` launches Windows **Task Manager** (`taskmgr.exe`).

| Widget | Metric Source | Notes |
| :--- | :--- | :--- |
| **CPU Usage (`cpu`)** | `psutil.cpu_percent()` | Displays total CPU percentage + gauge bar. |
| **RAM Usage (`ram`)** | `psutil.virtual_memory().percent` | Displays memory utilization + gauge bar. |
| **GPU & Temp (`gpu`)** | `nvidia-smi` | Displays GPU utilization gauge + temperature (`GPU 58°C`). Shows `N/A` if no NVIDIA GPU / `nvidia-smi` is present. |
| **Disk C: (`disk`)** | `psutil.disk_usage("C:\\").percent` | Displays `C:` drive capacity percentage + gauge bar. |
| **Battery (`battery`)** | `psutil.sensors_battery()` | Displays charge gauge (`CHARGING` / `BATTERY`), or `AC / DESKTOP` on desktop PCs. |
| **Download /s (`net_down`)** | `psutil.net_io_counters()` | Live bytes received formatted as `K` (KB/s) or `M` (MB/s). |
| **Upload /s (`net_up`)** | `psutil.net_io_counters()` | Live bytes sent formatted as `K` (KB/s) or `M` (MB/s). |

---

## Productivity & Custom Python Live Widgets

### Page Indicator (`page_indicator`)
Shows the active page position (`1/2`, `2/3`, etc.) and page name — great for multi-page decks when placed on a side LCD tile.

### Note / Counter (`note`)
A quick sticky note or tap counter (ideal for tracking stream deaths, Pomodoro sessions, coffee cups, or bugs fixed).
- **Parameters:** `text` (short label), `counter` (`true` = tap to increment, hold to reset to `0`; `false` = static 2-line sticky note).

### Custom Python Live Widget (`python_widget`)
Write any Python 3 snippet and run it on a background schedule (`2` to `3600` seconds) to render live custom metrics, gauges, or API data right on your deck!

- **Available globals:** `httpx`, `psutil`, `datetime`, `json`, `math`, `clipboard_get`.
- **Output variables:**
  - `value`: Primary display string (up to 14 chars).
  - `subtitle`: Secondary label (up to 14 chars).
  - `pct` *(optional)*: Float `0.0–100.0` — setting this switches the tile to **Gauge Bar** mode!
  - `accent` *(optional)*: Hex color string (e.g. `"#22c55e"` or `"#ef4444"`) to dynamically recolor the tile border and gauge based on thresholds!
- Alternatively, simply `print()` 1 or 2 lines if you prefer stdout over assigning variables.
- **Tap the key** to force an immediate background refresh.

#### Example: Dynamic Threshold Disk & Memory Monitor

```python
free_gb = psutil.disk_usage("C:\\").free / (1024 ** 3)
used_pct = psutil.disk_usage("C:\\").percent

value = f"{free_gb:.0f} GB"
subtitle = "FREE C:"
pct = used_pct
accent = "#ef4444" if used_pct > 90 else ("#f59e0b" if used_pct > 75 else "#22c55e")
```

#### Example: Live GitHub Stars Counter (Every 60s)

```python
r = httpx.get("https://api.github.com/repos/hathym/akp153-studio", timeout=5)
stars = r.json().get("stargazers_count", 0)
value = f"★ {stars}"
subtitle = "STARS"
accent = "#FFE58F"
```

> [!TIP]
> Not sure how to write a Python widget? Click **AI Copilot** right inside the Python Live Widget editor and describe what you want in plain English!

---

[← Actions Reference](actions-reference.md) · [Next: OBS Studio & Windows Audio →](obs-and-audio.md)
