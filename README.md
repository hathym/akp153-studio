# AKP153 Studio

An open-source, lightweight Windows controller and modern web studio for **Ajazz AKP153 / AKP153E / AKP153R** and **Mirabox HSV293**-family LCD macro decks.

Built with a zero-DLL pure-Python USB HID driver (`ctypes` over Windows `hid.dll`), a Starlette/Uvicorn real-time WebSocket backend, and a React 19 + TypeScript + [MercuryUI](https://github.com/hathym/MercuryUI) frontend.

> **Disclaimer:** AKP153 Studio is an independent open-source project and is not affiliated with, endorsed by, or associated with Ajazz or Mirabox.

![AKP153 Studio — Main Workspace & Live Widgets](docs/screenshots/studio-main.png)

---

## Screenshots

| OBS Live Tally & Chapter Markers | OBS Audio Source Mute & Synced Inputs |
| :---: | :---: |
| ![OBS Live Tally & Chapter Markers](docs/screenshots/studio-obs-chapters.png) | ![OBS Audio Source Mute & Synced Inputs](docs/screenshots/studio-obs-mute.png) |

| Python Script Editor & AI Copilot | AI Studio (18-Key Profile Generator) |
| :---: | :---: |
| ![Python 3 Syntax Editor & AI Copilot](docs/screenshots/studio-python-copilot.png) | ![AI Studio Profile & Key Generator](docs/screenshots/studio-ai-studio.png) |

| Light (Milk) Theme & Draggable Action Library |
| :---: |
| ![Light Mode & Action Library Drawer](docs/screenshots/studio-light-library.png) |

---

## Features

- **Pure-Python Windows USB HID Driver:** Supports 8 Ajazz / Mirabox VID/PID variants with multi-device detection, hardware sleep/wake, brightness control, animated GIF keys, full-deck wallpaper slicing, and sleep screensavers.
- **Profiles, Pages, & Nested Sub-Folders:** Auto-switch profiles based on the focused Windows `.exe`, 1-click starter templates, undo/redo (`Ctrl+Z` / `Ctrl+Y`), cross-page copy/paste, and drag-and-drop key rearrangement.
- **26 Action Types & 18 Live Widgets:**
  - **Widgets:** Clock, Tear-off Calendar, Live Weather, World Clock, Stopwatch, Countdown Timer, Windows Now Playing (SMTC album art), CPU / RAM / NVIDIA GPU / Disk / Battery / Network Speed, Live Audio Spectrum Bars, Note/Counter, and **Custom Python Live Widgets**.
  - **Audio & OBS Studio:** Windows playback device switcher, mic mute toggle, per-app volume mixer (`pycaw`), multi-clip soundboard, and OBS WebSocket v5 control (recording, streaming, scenes, source visibility, audio mute, Hybrid MP4 chapter markers) with live REC / LIVE / active-scene / audio-mute / chapter-counter tally sync.
  - **Windows Automation:** Hotkeys (tap or hold), Push-to-Talk, Unicode typing, shell commands, Win32 window manager (Always-on-Top, monitor cycling, snap), mouse macros, webhooks, and inline/file Python scripts with a syntax-highlighted editor.
- **OpenAI-Compatible AI Integration:**
  - Works with OpenAI, local **Ollama**, **LM Studio**, **OpenRouter**, **Groq**, **Google Gemini (OpenAI-compat)**, or any custom `/v1` endpoint.
  - **1-Tap AI Prompt & Screen Vision Keys** (selected text, clipboard, active window screenshot, or full screen -> paste, clipboard, type, or console).
  - **AI Studio:** Generate single keys, complete 18-key profiles, or harmonize page styling from natural language.
  - **Python AI Copilot** inside script & widget editors, plus `ask_ai()` available in custom Python scripts.
- **Wireless Phone / Tablet Touch Deck:** Scan the QR code in Settings to mirror and trigger your deck over Wi-Fi, protected by a per-install pairing token and localhost-only admin restrictions.
- **Icon Packs & Custom Tile Designer:** Import `.sdIconPack` / `.zip` icon packs, crop custom PNG/GIF icons, pick color emojis or 33 built-in vector icons, and configure 2-state toggle & long-press behaviors.

---

## Supported Hardware

| VID | PID | Model |
| --- | --- | --- |
| `0x0300` | `0x3010` | Ajazz AKP153E (rev. 2) |
| `0x0300` | `0x3011` | Ajazz AKP153R (rev. 2) |
| `0x0300` | `0x1010` | Ajazz AKP153E |
| `0x0300` | `0x1020` | Ajazz AKP153R |
| `0x5548` | `0x6674` | Ajazz AKP153 |
| `0x5548` | `0x6670` | Mirabox HSV293S |
| `0x6603` | `0x1014` | Mirabox HSV293SV3 |
| `0x6603` | `0x1005` | Mirabox HSV293SV3 |

> **Tip:** Close the official *Stream Dock AJAZZ* software before launching AKP153 Studio so the USB HID handle is free.

---

## Quick Start (Windows)

### Prerequisites
- **Windows 10 / 11**
- **Python 3.11+** (tested on Python 3.13)
- *(Optional, only for frontend development)* **Node.js 20+**

### Install & Run

```powershell
git clone https://github.com/hathym/akp153-studio.git
cd akp153-studio

python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

python run.py
```

Or double-click **`start_studio.bat`**. AKP153 Studio opens at `http://127.0.0.1:8765` and places a quick-control icon in the Windows System Tray.

### CLI Flags

```powershell
python run.py --port 8765 --no-browser --no-tray --lan
```

---

## Frontend Development

The pre-built production UI lives in `static/`. To modify the React + MercuryUI frontend:

```powershell
cd frontend
npm install
npm run dev        # Vite dev server
npm run typecheck  # TypeScript check
npm run build      # Builds production bundle into ../static/
```

---

## Security Model

- By default, AKP153 Studio binds strictly to `127.0.0.1` (localhost only).
- When **LAN Companion Mode** (`0.0.0.0`) is enabled:
  - Non-localhost devices must present the per-installation pairing token (embedded automatically in the Settings QR code).
  - LAN clients are restricted to **Touch Deck operations only** (viewing deck state/previews, triggering existing keys, switching profiles/pages/folders, sleep, and brightness). All administrative, script/slot editing, LLM, upload, and config import/export routes are blocked from non-localhost IPs.
  - Saved `llm.api_key`, `obs.password`, and `companion_token` values are redacted from LAN responses and omitted from JSON config exports by default.
- Runtime configuration (`data/config.json`) and uploaded icons (`data/icons/`, `data/icon_packs/`) are gitignored so personal settings and API keys are never committed.

---

## Running Tests

```powershell
python -m unittest discover -s tests -v
```

---

## Architecture

```text
akp153-studio/
├── run.py                  # CLI entrypoint, Uvicorn server, Windows system tray
├── start_studio.bat        # Portable Windows launcher
├── backend/
│   ├── driver.py           # Pure-ctypes Windows USB HID driver (Ajazz / Mirabox)
│   ├── engine.py           # Core state, hardware sync, folder/profile lifecycle
│   ├── server.py           # Starlette REST + WebSocket API & LAN security middleware
│   ├── actions.py          # Hotkeys, shell, Python SDK, soundboard, system actions
│   ├── widgets.py          # 18 live telemetry & custom Python widgets
│   ├── renderer.py         # Pillow 95x95 / 82x82 tile, GIF, emoji & wallpaper renderer
│   ├── llm_ctrl.py         # OpenAI-compatible client, Screen Vision & AI generators
│   ├── audio_ctrl.py       # Thread-safe STA COM Windows audio mixer & peak meter
│   ├── obs_ctrl.py         # OBS WebSocket v5 controller & live tally monitor
│   ├── media_smtc.py       # Windows SMTC Now Playing reader
│   ├── icon_packs.py       # .sdIconPack discovery & Zip-Slip-safe importer
│   ├── window_ctrl.py      # Win32 window & clipboard helpers
│   ├── models.py           # Schema defaults, validation & secret redaction
│   ├── templates.py        # 1-click starter deck templates
│   └── tray.py             # Windows System Tray & login startup registry helper
├── frontend/               # React 19 + TypeScript + Vite + @mercuryui/ui source
├── static/                 # Compiled frontend bundle served by Starlette
└── tests/                  # Automated unit & security tests
```

---

## License

Released under the [MIT License](LICENSE).
