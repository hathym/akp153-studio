# AKP153 Studio Documentation

These guides cover the **1.8.1 source build** on Windows, Linux and macOS. [Download the latest published build and view checksums](https://github.com/hathym/akp153-studio/releases/latest).

| I want to... | Start here |
| --- | --- |
| Answer an agent or send a build notification | [MCP tools](live-deck.md#mcp-agent), [webhook](live-deck.md#local-webhook) or [Python action](live-deck.md#studio-python-action) |
| Turn the entire deck into a dashboard | [Canvas](live-deck.md#canvas) |
| Connect a deck or try Studio without one | [Installation and USB setup](getting-started.md) |
| Find a key across profiles or bulk-edit a page | [Find keys](workspace-and-deck.md#find-keys) and [Bulk edit](workspace-and-deck.md#bulk-edit) |
| Build and preview a multi-step workflow | [Visual workflow builder](workflows.md#visual-workflow-builder-and-preview) |
| Display a score, branch on OBS status or switch profiles at a set time | [Variables, conditions and schedules](workflows.md) |
| Use an existing layout | [Community gallery](community-gallery.md) or [import a shared profile](workspace-and-deck.md#sharing-one-profile) |
| Recover a layout after an edit | [Local backups](workspace-and-deck.md#local-backups) |
| Install or update an OpenAction plugin | [Plugin guide](plugins.md) |

![AKP153 Studio — Main Workspace & Live Widgets](screenshots/studio-main.png)

---

## Documentation Guides

| Guide | What You Will Learn |
| :--- | :--- |
| **[Getting Started & Hardware Setup](getting-started.md)** | Installation, 8 supported Ajazz/Mirabox VID/PID models, CLI flags, Windows System Tray, and first-run walkthrough. |
| **[Live Deck](live-deck.md)** | Practice without hardware, configure local connections and save animated dashboard presets. |
| **[Studio Workspace, Tile Designer & Profiles](workspace-and-deck.md)** | Interactive 18-key deck, Action Library, Tile Appearance Designer, `.sdIconPack` packs, animated GIFs, 2-State Toggles, Long-Press, Auto-Switch Profiles, Templates, Sub-Folders, Wallpapers, and Keyboard Shortcuts. |
| **[Actions Reference (29 Action Types)](actions-reference.md)** | Detailed parameters, options, and examples for every built-in action across Code, Input, System, Audio/Media, OBS, AI, Network, Multi-Action, Plugins, and Deck control. |
| **[Variables, conditions and schedules](workflows.md)** | Build a counter, choose actions with If / Else and schedule weekly profile changes. |
| **[OpenAction & Elgato Plugins](plugins.md)** | Built-in 220+ OpenAction Marketplace browser, `.streamDeckPlugin` / `.openActionPlugin` import, local scan, Node.js & native `CodePaths` runners, dynamic SVG (`resvg-py`), and embedded Property Inspectors. |
| **[Live Widgets Reference (18 Widgets)](widgets-reference.md)** | Complete guide to Clock, Calendar, Live Weather, World Clock, Timers, Windows Now Playing (SMTC), System Telemetry, Audio Spectrum, Note Counter, and Custom Python Live Widgets. |
| **[OBS Studio & Windows Audio](obs-and-audio.md)** | OBS WebSocket v5 setup, Live Tally Sync (`REC` / `LIVE` / scenes / mute / Hybrid MP4 chapters), Windows playback switching, mic mute, per-app volume mixer (`pycaw`), and multi-clip Soundboard. |
| **[AI Features, AI Studio & Python SDK](ai-and-python-sdk.md)** | OpenAI-compatible providers (OpenAI, Ollama, LM Studio, OpenRouter, Groq, Gemini), 1-Tap AI & Screen Vision keys, AI Studio generators, Python AI Copilot, and full Python Scripting & Widget SDK. |
| **[Wireless Companion & Security Model](companion-and-security.md)** | Phone/tablet Wi-Fi Touch Deck setup with QR pairing, LAN allow-list boundaries, pairing token authentication, secret redaction, and upload safety. |
| **[Architecture, API & Troubleshooting](architecture-and-api.md)** | System architecture, USB HID protocol details, complete REST & WebSocket API reference, configuration schema, frontend development, tests, and troubleshooting FAQ. |

---

## Feature Overview

| Pillar | Highlights |
| :--- | :--- |
| **Pure-Python USB HID Driver** | Uses Windows HID, Linux `hidraw` or macOS IOKit. Supports eight Ajazz and Mirabox variants, multi-device switching, live brightness, sleep/wake, full-deck wallpaper slicing, and sleep screensavers. |
| **Modern Studio Workspace** | Live hardware mirror (15 tactile 95×95 keys + 3 side 82×82 tiles), drag-and-drop rearrangement, searchable Action Library, Dark (Ink) & Light (Milk) themes, Quick Command Palette (`Ctrl+K`), 30-step Undo/Redo, and cross-page Copy/Paste. |
| **29 Action Types** | Python scripts, Shell/PowerShell, Hotkeys & Push-to-Talk, Unicode typing, Mouse macros, Window Manager, Per-App Audio Mixer, Playback Switcher, Soundboard, OBS WebSocket v5, AI Prompt & Vision, HTTP Webhooks, UDP packets, Multi-Actions, Change Variable, If / Else, OpenAction/Elgato Plugins, and Nested Sub-Folders. |
| **OpenAction & Elgato Plugins** | Built-in 220+ OpenAction Marketplace catalog (1-click install), `.streamDeckPlugin`/`.openActionPlugin` import, Node.js + native `CodePaths` runtimes, dynamic SVG `setImage` (`resvg-py`), and embedded HTML Property Inspectors. |
| **18 Live Widgets** | Real-time Clock, Tear-off Calendar, Live Weather, World Clock, Stopwatch, Countdown Timer, Windows SMTC Now Playing with album art, CPU/RAM/NVIDIA GPU/Disk/Battery/Network telemetry, Live Audio Spectrum, Note/Counter, and Custom Python Live Widgets. |
| **OpenAI-Compatible AI** | Works with cloud or 100% local LLMs (Ollama, LM Studio). Includes 1-tap text/vision keys, AI Studio (Single Key, 18-Key Profile, Auto-Style Page), Python AI Copilot, and `ask_ai()` inside custom scripts. |
| **Wireless Touch Deck** | Turn any phone or tablet on your Wi-Fi into a responsive Touch Deck via QR code — protected by a per-install pairing token and strict localhost-only admin middleware. |

---

## Visual Tour

| Live Telemetry & Information Kanban | Tile Appearance Designer |
| :---: | :---: |
| ![Information Kanban Live Widgets](screenshots/studio-kanban-widgets.png) | ![Tile Appearance Designer](screenshots/studio-appearance-designer.png) |

| OBS Live Tally & Chapter Markers | AI Studio (18-Key Profile Generator) |
| :---: | :---: |
| ![OBS Live Tally & Chapter Markers](screenshots/studio-obs-chapters.png) | ![AI Studio Profile Generator](screenshots/studio-ai-studio.png) |

| Python 3 Editor & AI Copilot | Wireless Phone / Tablet Touch Deck |
| :---: | :---: |
| ![Python Script Editor & AI Copilot](screenshots/studio-python-copilot.png) | ![Wireless Touch Deck Companion](screenshots/studio-companion-touch-deck.png) |

---

## System Architecture at a Glance

```mermaid
flowchart LR
    UI["Web Studio & Touch Deck<br/>(React 19 + MercuryUI)"] <-->|"REST + WebSocket (/ws)"| API["Starlette Server<br/>(LanSecurityMiddleware)"]
    API <--> ENG["StudioEngine<br/>(Profiles, Folders, Widgets, Render)"]
    ENG <-->|"Pure-ctypes USB HID"| HW["Ajazz AKP153 / Mirabox<br/>(15 Keys + 3 Side LCDs)"]
    ENG --> ACT["Native Action Executors<br/>(Win32, pycaw, Soundboard, Python)"]
    ENG <-->|"WebSocket v5"| OBS["OBS Studio<br/>(Commands + Live Tally)"]
    ENG <-->|"Loopback WS"| PLG["OpenAction & Elgato Plugins<br/>(Node.js, Native, PI iframe)"]
    ENG <-->|"OpenAI-Compat /v1"| LLM["AI / LLM Provider<br/>(OpenAI, Ollama, Gemini...)"]
```

> [!NOTE]
> **Disclaimer:** AKP153 Studio is an independent open-source project licensed under the [MIT License](../LICENSE) and is not affiliated with, endorsed by, or associated with Ajazz or Mirabox.

---

**Next:** [Getting Started & Hardware Setup →](getting-started.md)
