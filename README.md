# AKP153 Studio

Turn an **Ajazz AKP153, AKP153E, AKP153R or Mirabox HSV293** into a control panel for streaming, coding and everyday shortcuts. Switch OBS scenes, mute your mic or run a Python script from a key. Studio runs on Windows, Linux and macOS.

**[Download the latest release](https://github.com/hathym/akp153-studio/releases/latest)** / **[Try the interactive deck](https://akp153.stream)** / **[Run from source](#quick-start)** / **[Documentation](docs/README.md)**

![Studio workspace showing the deck, key editor and live widgets](docs/screenshots/studio-main.png)

## Live Deck in the 1.8.1 source build

A build finishes while you're working. Your shortcuts briefly turn into a question on the deck. Press **Review** or **Later** to send your answer back to the integration. The previous layout returns automatically.

**Try it without hardware.** [Run Studio from source](#quick-start) and open the bell beside **Find keys**. Follow the walkthrough or open **Simulators** to try an alert, a webhook request, animated progress or an agent approval.

| What you want to do | Where to start |
| --- | --- |
| Connect Codex, Claude Code or VS Code | [Copy the client configuration and run the connection test](docs/live-deck.md#mcp-agent) |
| Send a build alert and read the reply | [Local webhook](docs/live-deck.md#local-webhook) or [Python action](docs/live-deck.md#studio-python-action) |
| Put a clock, timer and counter across the keys | [Design a Canvas](docs/live-deck.md#canvas), preview all 18 keys and save a preset |
| Keep a shortcut visible with a timer or gauge on top | [Layer widgets on a button](docs/widgets-reference.md#button-widgets) |

**Settings → Live Deck** shows connection status, diagnostics, permissions and client setup. MCP and webhook access start disabled. Their separate tokens survive restarts and can be regenerated or revoked. MCP choices require permission. The [latest published downloads](https://github.com/hathym/akp153-studio/releases/latest) may trail the source build.

<details>
<summary>Earlier releases</summary>

## What's new in 1.7.0

Open **Widgets** on any key to [layer live data over an action](docs/widgets-reference.md#button-widgets). Put a recording timer on an OBS button, a volume ring around a speaker icon, or a CPU graph behind a shortcut. Combine up to eight layers, set warning colors and preview the result on the deck.

## What's new in 1.6.0

- **Find keys (`Ctrl+Shift+F`):** Search across profiles, pages and nested folders by title, subtitle, action, shortcut or folder path, filter by shortcut, long press, two-state or folder, and jump straight to the key in the editor without triggering it ([docs](docs/workspace-and-deck.md#find-keys)).
- **Bulk edit:** Open **Bulk edit** from the pages bar to update background, gradient, text, accent colors, borders or copy a primary action across multiple configured keys at once while leaving folders, long presses, alternate states and shortcuts untouched ([docs](docs/workspace-and-deck.md#bulk-edit)).
- **Visual workflow builder & preview:** Open **Visual builder** on any Multi-Action key to reorder steps by drag-and-drop, add **If / Else** branches or waits, duplicate steps, and run a dry-run **Preview** that simulates variables, OBS status and wait timing without executing actions ([docs](docs/workflows.md#visual-workflow-builder-and-preview)).
- **Duplicate profile:** Clone any existing profile in one click from **Profiles** with fresh IDs and automatic copy naming.

## What's new in 1.5.0

Try three practice keys without a deck, choose a starter profile and check USB or integration issues in **Settings > General > Setup, diagnostics and Studio updates**. [Learn how setup and optional update checks work](docs/getting-started.md#first-launch-in-150) or [read the 1.5.0 release notes](https://github.com/hathym/akp153-studio/releases/tag/v1.5.0).

The 1.4.1 fixes carry forward. Studio reuses decoded images, limits cached animation frames, retries USB scans after errors and serves JavaScript correctly on Windows systems with conflicting file associations.

## What's new in 1.4.0

Try **Score counter** in the Action Library. Tap the key to add one, hold it to reset on protocol v3 decks, then put `{{score}}` in another key's subtitle. Both keys show the same count, even after restarting Studio.

- **Change Variable** stores text, increments counters and toggles flags across profiles.
- **If / Else** chooses an action using a variable or OBS status. Multi-action steps can check the same conditions.
- **Profiles > Automation** manages values and switches profiles on selected weekdays. Set Work for 09:00 and Stream for 18:30.

[Build your first workflow](docs/workflows.md) or [start with a community profile](docs/community-gallery.md). [Read the 1.4.0 release notes](https://github.com/hathym/akp153-studio/releases/tag/v1.4.0).

</details>

## Documentation

Browse the complete, illustrated documentation suite in [`docs/`](docs/README.md):

| Guide | Topics Covered |
| :--- | :--- |
| **[Documentation Home](docs/README.md)** | Full feature matrix, visual tour, and architecture overview |
| **[Getting Started & Hardware Setup](docs/getting-started.md)** | Install, supported VID/PID decks, CLI flags, system tray & auto-start |
| **[Live Deck](docs/live-deck.md)** | Answer notifications, build an animated dashboard and connect Python, local webhooks or MCP clients. |
| **[Studio Workspace, Tile Designer & Profiles](docs/workspace-and-deck.md)** | Deck layout, Action Library, Tile Designer, `.sdIconPack`, GIFs, 2-State & Long-Press, Profiles, Templates, Sub-Folders, Wallpapers & Shortcuts |
| **[Variables, conditions and schedules](docs/workflows.md)** | Build a counter, choose between two actions and schedule profile changes |
| **[Community gallery](docs/community-gallery.md)** | Preview a layout, import an inactive copy or contribute a profile |
| **[Actions Reference (29 Types)](docs/actions-reference.md)** | All 29 action types with parameters, modes, and examples |
| **[OpenAction & Elgato Plugins](docs/plugins.md)** | Built-in 220+ OpenAction Marketplace catalog, `.streamDeckPlugin` / `.openActionPlugin` import, Property Inspectors, SVG `setImage` & Node.js/native runtimes |
| **[Live Widgets Reference (18 Widgets)](docs/widgets-reference.md)** | Clock, Calendar, Weather, World Clock, Timers, SMTC Now Playing, Telemetry, Spectrum & Python Live Widgets |
| **[OBS Studio & Windows Audio](docs/obs-and-audio.md)** | OBS WebSocket v5, Live Tally Sync, Hybrid MP4 Chapters, Playback Switcher, Per-App Mixer & Soundboard |
| **[AI Features, AI Studio & Python SDK](docs/ai-and-python-sdk.md)** | OpenAI/Ollama/LM Studio/Gemini setup, 1-Tap AI & Vision keys, AI Studio, Python Copilot & Scripting SDK |
| **[Wireless Companion & Security Model](docs/companion-and-security.md)** | Phone/Tablet QR Touch Deck, LAN allow-list, pairing token & secret redaction |
| **[Architecture, API & Troubleshooting](docs/architecture-and-api.md)** | HID protocol, REST & WebSocket `/ws` API reference, dev workflow & FAQ |

---

## Screenshots

| Information Kanban (18 Live Widgets) | Tile Appearance Designer |
| :---: | :---: |
| ![Information Kanban Live Widgets](docs/screenshots/studio-kanban-widgets.png) | ![Tile Appearance Designer](docs/screenshots/studio-appearance-designer.png) |

| OBS Live Tally & Chapter Markers | OBS Audio Source Mute & Synced Inputs |
| :---: | :---: |
| ![OBS Live Tally & Chapter Markers](docs/screenshots/studio-obs-chapters.png) | ![OBS Audio Source Mute & Synced Inputs](docs/screenshots/studio-obs-mute.png) |

| Python Script Editor & AI Copilot | AI Studio (18-Key Profile Generator) |
| :---: | :---: |
| ![Python 3 Syntax Editor & AI Copilot](docs/screenshots/studio-python-copilot.png) | ![AI Studio Profile & Key Generator](docs/screenshots/studio-ai-studio.png) |

| Light (Milk) Theme & Draggable Action Library | Wireless Phone / Tablet Touch Deck |
| :---: | :---: |
| ![Light Mode & Action Library Drawer](docs/screenshots/studio-light-library.png) | ![Wireless Touch Deck Companion](docs/screenshots/studio-companion-touch-deck.png) |

---

## Features

- **Pure-Python Cross-Platform USB HID Driver (Windows, Linux & macOS):** Supports 8 Ajazz / Mirabox VID/PID variants with multi-device detection, hardware sleep/wake, brightness control, animated GIF keys, full-deck wallpaper slicing, and sleep screensavers.
- **[Variables, visual workflows and scheduling](docs/workflows.md):** Display counters on keys, branch on variable or OBS state, build and dry-run multi-action flows in the **Visual builder**, and switch profiles on a weekly schedule.
- **Fast deck editing:** [Find keys (`Ctrl+Shift+F`)](docs/workspace-and-deck.md#find-keys) across all profiles and nested folders, recolor or copy actions across multiple keys with **[Bulk edit](docs/workspace-and-deck.md#bulk-edit)**, duplicate profiles in one click, and troubleshoot hardware with the built-in setup wizard & diagnostics panel.
- **Multi-action automation:** Reorder steps, add waits, branch on OBS recording or streaming state, and configure error handling. Trigger visible keys with native Windows global shortcuts or desktop shortcut commands on Linux and macOS.
- **[Community gallery](docs/community-gallery.md)** includes four offline layouts for recording, focus intervals, slide presentations and code review. Preview each key, import a copy or contribute a layout.
- **[Plugin updates](docs/plugins.md#checking-for-updates)** let you check installed plugins against OpenAction and choose when to install a newer version.
- **[Shareable profiles](docs/workspace-and-deck.md#sharing-one-profile):** Export a single profile with its custom icons and plugin list. Import a copy without replacing your existing deck.
- **Profiles, Pages, & Nested Sub-Folders:** Auto-switch profiles based on the focused application, 1-click starter templates, undo/redo (`Ctrl+Z` / `Ctrl+Y`), cross-page copy/paste, and drag-and-drop key rearrangement.
- **29 Action Types & 18 Live Widgets:**
  - **OpenAction & Elgato Stream Deck Plugins:** Native OpenAction API & Elgato SDK v2/v3 host with a built-in **OpenAction Marketplace** browser (220+ open-source plugins with 1-click install), `.streamDeckPlugin` / `.openActionPlugin` / local folder import, target-triple `CodePaths` + Node.js/native runners, dynamic SVG (`resvg-py`) & PNG `setImage`, multi-state tiles, and embedded HTML Property Inspectors (`connectOpenActionSocket` & `connectElgatoStreamDeckSocket`).
  - **Widgets:** Clock, Tear-off Calendar, Live Weather, World Clock, Stopwatch, Countdown Timer, Now Playing album art (Windows SMTC, Linux MPRIS via `playerctl`, macOS Spotify/Music & `nowplaying-cli`), CPU / RAM / NVIDIA GPU / Disk / Battery / Network Speed, Live Audio Spectrum Bars, Note/Counter, and **Custom Python Live Widgets**.
  - **Audio & OBS Studio:** Playback device switcher, mic mute toggle, per-app volume mixer (`pycaw` on Windows, `pactl`/`wpctl` on Linux; `osascript` + optional `SwitchAudioSource` on macOS), multi-clip soundboard (`winmm` / `ffplay` / `afplay`), and OBS WebSocket v5 control (recording, streaming, scenes, source visibility, audio mute, Hybrid MP4 chapter markers) with live REC / LIVE / active-scene / audio-mute / chapter-counter tally sync.
  - **Desktop Automation:** Hotkeys (tap or hold), Push-to-Talk, Unicode typing, shell commands (PowerShell/CMD/Bash/zsh/sh), window manager, mouse macros, webhooks, and inline/file Python scripts with a syntax-highlighted editor.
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

## Quick Start

### Pre-built Binaries

Open the [latest release](https://github.com/hathym/akp153-studio/releases/latest) and choose the file for your computer. Python is bundled. Close the vendor app first so Studio can connect to the deck.

| Platform | File | First launch |
| --- | --- | --- |
| Windows x64 | `.exe` | Run the executable. |
| Linux x64 | `.AppImage` or `.tar.gz` | [Install the USB rules](#linux-install--run), reconnect the deck and launch the app. |
| macOS Apple Silicon | `.dmg` | Drag Studio to Applications. Grant Input Monitoring if prompted. |
| macOS Intel | [Source](#macos-install--run) | Follow the Python setup below. |

You can explore the editor without hardware. Open **Profiles > Community** and add a layout to try it.

### Prerequisites (Running from Source)
- **Windows 10 / 11**, **Linux** (X11 or Wayland), or **macOS** (Apple Silicon & Intel)
- **Python 3.12+** (managed via [uv](https://docs.astral.sh/uv/); tested on Python 3.12 & 3.13)
- *(Optional, only for frontend development)* **Node.js 22+**

### Windows Install & Run

```powershell
git clone https://github.com/hathym/akp153-studio.git
cd akp153-studio

uv sync
uv run python run.py
```

Or double-click **`start_studio.bat`** (and run **`stop_studio.bat`** to cleanly stop a running instance). AKP153 Studio opens at `http://127.0.0.1:8765` and places a quick-control icon in the system tray.

### Linux Install & Run

1. **Install udev rules** so your user can access `/dev/hidraw*` without `sudo`:

```bash
git clone https://github.com/hathym/akp153-studio.git
cd akp153-studio

sudo cp contrib/70-akp153-studio.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules && sudo udevadm trigger
```

*(Replug the deck if it was already connected.)*

2. **Sync dependencies with `uv` and launch:**

```bash
uv sync

./start_studio.sh
# Or explicitly open in browser:
uv run python run.py --browser
```

3. **Optional Linux desktop utilities** (install only what you use):
   - **Audio output switcher, mic mute & per-app mixer:** `pulseaudio-utils` / `pipewire-pulse` (`pactl`) or `wireplumber` (`wpctl`)
   - **Now Playing widget & media transport:** `playerctl`
   - **Hotkeys, typing & mouse macros:** `xdotool` (X11) or `ydotool` / `wtype` (Wayland)
   - **Window manager (snap, Always-on-Top, monitor cycle):** `wmctrl`, `xdotool`, `xrandr` (X11)
   - **Clipboard (AI Prompt & Python SDK):** `wl-clipboard` (Wayland) or `xclip` / `xsel` (X11)
   - **Soundboard:** `ffmpeg` (`ffplay`), `mpv`, `pipewire-utils` (`pw-play`), or `pulseaudio-utils` (`paplay`)
   - **Screen Vision capture:** `grim` (Wayland), `gnome-screenshot`, `spectacle`, or `scrot`
   - **Screen brightness:** `brightnessctl`
   - **Native desktop window (instead of browser fallback):** GTK/WebKitGTK (`python3-gi`, `gir1.2-webkit2-4.1`) or PyQt/PySide

### macOS Install & Run

```bash
git clone https://github.com/hathym/akp153-studio.git
cd akp153-studio

uv sync

./start_studio.sh
# Or run in browser + menu bar icon mode:
./start_studio.sh --browser
```

- **macOS Permissions (System Settings -> Privacy & Security):**
  - **Input Monitoring:** Grant to Terminal / Python if macOS blocks reading key presses from the USB HID deck.
  - **Accessibility:** Required for global hotkeys, Unicode typing, mouse macros, and window snapping.
  - **Screen Recording:** Required only if you use AI Screen Vision keys.
- **Optional Homebrew utilities:**
  - **Audio output switcher:** `brew install switchaudio-osx` (`SwitchAudioSource`)
  - **System-wide Now Playing (browsers/Podcasts in addition to Spotify & Apple Music):** `brew install nowplaying-cli`
  - **Display brightness:** `brew install brightness`

### CLI Flags

```bash
python run.py --port 8765 --browser --no-browser --no-tray --lan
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

## Standalone Builds, Releases & Landing Page

### Build Standalone Binaries (Nuitka)

```powershell
python build_exe.py                  # Build frontend + standalone binary for current OS
python build_exe.py --skip-frontend  # Skip npm build if static/ is already up to date
```

To package and publish platform binaries (with unified `SHA256SUMS.txt`) to GitHub Releases via the `gh` CLI:

```powershell
python release.py --version 1.8.1                   # Windows .exe / macOS .dmg / Linux .tar.gz
python3 release.py --version 1.8.1 --linux-appimage # Linux self-contained .AppImage
```

### Landing Page ([akp153.stream](https://akp153.stream))

The static landing page lives in `docs/` (`index.html`, `landing.css`, `landing.js`, `deck.svg`, and `screenshots/`) and is deployed to Cloudflare Workers static assets via `cloudflare.config.ts` (`docs/.assetsignore` excludes Markdown docs):

```powershell
./deploy_landing.bat
```

---

## Security Model

- By default, AKP153 Studio binds strictly to `127.0.0.1` (localhost only).
- The **OpenAction / Elgato Plugin WebSocket host** always binds strictly to loopback (`127.0.0.1` / `::1`) on an ephemeral port, plugin management & catalog routes (`/api/plugins/*`, `/plugins/*`) are blocked over LAN (`403`), and plugin global settings are isolated in `data/plugin_global_settings.json` (excluded from default config exports).
- When **LAN Companion Mode** (`0.0.0.0`) is enabled:
  - Non-localhost devices must present the per-installation pairing token (embedded automatically in the Settings QR code).
  - LAN clients are restricted to **Touch Deck operations only** (viewing deck state/previews, triggering existing keys, switching profiles/pages/folders, sleep, and brightness). All administrative, script/slot editing, LLM, upload, and config import/export routes are blocked from non-localhost IPs.
  - Saved `llm.api_key`, `obs.password`, and `companion_token` values are redacted from LAN responses and omitted from JSON config exports by default.
- Runtime configuration (`data/config.json`) and uploaded icons (`data/icons/`, `data/icon_packs/`) are gitignored so personal settings and API keys are never committed.

---

## Running Tests

```powershell
python -m unittest discover -s tests -v
npm --prefix frontend ci
npm --prefix frontend test
npm --prefix frontend run build
```

---

## Architecture

```text
akp153-studio/
├── run.py                  # CLI entrypoint, Uvicorn server, native window & system tray
├── start_studio.bat        # Portable Windows launcher
├── stop_studio.bat         # Cleanly stop a running Studio instance (Windows)
├── start_studio.sh         # Portable Linux & macOS launcher
├── stop_studio.sh          # Cleanly stop a running Studio instance (Linux & macOS)
├── build_exe.py            # Nuitka standalone executable builder (Windows, Linux, macOS)
├── release.py              # Local release packager & GitHub Releases publisher
├── cloudflare.config.ts    # Cloudflare Workers static assets config for akp153.stream
├── contrib/
│   └── 70-akp153-studio.rules  # Linux udev rules for non-root /dev/hidraw access
├── docs/                   # Illustrated documentation guides & akp153.stream landing page
├── backend/
│   ├── driver.py           # Pure-Python USB HID driver (Windows ctypes, Linux hidraw, macOS IOKit)
│   ├── engine.py           # Core state, hardware sync, folder/profile lifecycle
│   ├── server.py           # Starlette REST + WebSocket API & LAN security middleware
│   ├── actions.py          # Hotkeys, shell, Python SDK, soundboard, system actions
│   ├── widgets.py          # 18 live telemetry & custom Python widgets
│   ├── renderer.py         # Pillow 95x95 / 82x82 tile, GIF, emoji & wallpaper renderer
│   ├── llm_ctrl.py         # OpenAI-compatible client, Screen Vision & AI generators
│   ├── audio_ctrl.py       # Audio mixer & switcher (Windows pycaw, Linux pactl/wpctl, macOS CoreAudio)
│   ├── obs_ctrl.py         # OBS WebSocket v5 controller & live tally monitor
│   ├── plugins/            # OpenAction & Elgato SDK v2/v3 plugin host, catalog, SVG & runtime
│   ├── media_smtc.py       # Now Playing reader (Windows SMTC, Linux MPRIS, macOS AppleScript/nowplaying-cli)
│   ├── icon_packs.py       # .sdIconPack discovery & Zip-Slip-safe importer
│   ├── window_ctrl.py      # Window & clipboard helpers (Win32, Linux X11/Wayland, macOS)
│   ├── models.py           # Schema defaults, validation & secret redaction
│   ├── paths.py            # Portable & frozen-binary path resolution
│   ├── templates.py        # 1-click starter deck templates
│   └── tray.py             # System Tray & login autostart (Registry, XDG Autostart, macOS LaunchAgent)
├── frontend/               # React 19 + TypeScript + Vite + @mercuryui/ui source
├── static/                 # Compiled frontend bundle served by Starlette
└── tests/                  # Automated unit & security tests
```

---

## License

AKP153 Studio is an independent open-source project unaffiliated with Ajazz and Mirabox.

Released under the [MIT License](LICENSE).
