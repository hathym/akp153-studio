[← Companion & Security](companion-and-security.md) · **Architecture & API** · [Documentation Home](README.md)

# Architecture, REST / WebSocket API & Troubleshooting

Technical reference for developers, integrators, and power users customizing or automating AKP153 Studio.

---

## System Architecture

```mermaid
flowchart TB
    subgraph Frontend ["Frontend (React 19 + TypeScript + MercuryUI)"]
        APP["Studio Workspace<br/>(App.tsx, HardwareDeck, SlotInspector)"]
        COMP["Touch Deck Companion<br/>(CompanionView.tsx)"]
    end

    subgraph Server ["Starlette ASGI Server (backend/server.py)"]
        MW["LanSecurityMiddleware"]
        REST["REST Endpoints (/api/*)"]
        WS["WebSocket Hub (/ws)"]
    end

    subgraph Engine ["StudioEngine (backend/engine.py)"]
        STATE["Config, Profiles, Pages,<br/>Nested Folders, Toggles"]
        RENDER["Pillow 2x Renderer<br/>(renderer.py)"]
        WIDGETS["WidgetManager<br/>(widgets.py)"]
        PACKS["IconPackManager<br/>(icon_packs.py)"]
    end

    subgraph Workers ["Background Threads & Native Controllers"]
        HID["HID Thread (_hid_loop)<br/>driver.py (hid.dll ctypes)"]
        TICK["Telemetry, schedules & auto-switch<br/>(_ticker_loop, 1 Hz)"]
        ANIM["GIF & Spectrum Loop<br/>(_anim_loop, 4 FPS on demand)"]
        OBS["ObsTallyMonitor<br/>(obs_ctrl.py, WS v5)"]
        COM["STA COM Audio Worker<br/>(audio_ctrl.py, pycaw)"]
    end

    APP <--> MW
    COMP <--> MW
    MW <--> REST
    MW <--> WS
    REST <--> STATE
    WS <--> STATE
    STATE <--> RENDER
    STATE <--> WIDGETS
    RENDER <--> PACKS
    STATE <--> HID
    TICK --> WIDGETS
    ANIM --> RENDER
    OBS --> STATE
    WIDGETS --> COM
```

### Module Layout

```text
akp153-studio/
├── run.py                  # CLI entrypoint, Uvicorn server, native window & system tray
├── start_studio.bat        # Portable Windows launcher (prefers Python 3.13)
├── stop_studio.bat         # Gracefully stop a running Studio instance on Windows
├── start_studio.sh         # Portable Linux & macOS launcher
├── stop_studio.sh          # Gracefully stop a running Studio instance on Linux & macOS
├── build_exe.py            # Cross-platform Nuitka standalone builder (Windows, Linux, macOS)
├── release.py              # Local release packager & GitHub Releases publisher
├── backend/
│   ├── driver.py           # Pure-Python USB HID driver (Windows hid.dll, Linux hidraw, macOS IOKit)
│   ├── engine.py           # Core state, hardware sync, threads, folder/profile/plugin lifecycle
│   ├── server.py           # Starlette REST + WebSocket API & LanSecurityMiddleware
│   ├── automation.py       # Local variables, If / Else conditions, schedules & workflow dry-run preview
│   ├── config_store.py     # Validation, atomic writes & rotating local configuration backups
│   ├── profile_package.py  # Single-profile .akp153profile export/import & profile duplication
│   ├── support.py          # First-run setup state, safe diagnostics summary & optional update checks
│   ├── plugins/            # OpenAction & Elgato SDK v2/v3 plugin host
│   │   ├── manifest.py     # manifest.json, CodePaths triples, platform patches & asset resolver
│   │   ├── installer.py    # Zip-Slip-safe archive extractor, local scanner & global settings store
│   │   ├── runtime.py      # Node.js detector & supervised subprocess runner
│   │   ├── ws_host.py      # Dual-stack loopback-only (127.0.0.1 / ::1) plugin WS server
│   │   ├── svg_render.py   # resvg-py + Pillow data-URI & SVG rasterizer with LRU cache
│   │   ├── catalog.py      # OpenActionAPI/plugins Marketplace client & GitHub release installer
│   │   └── manager.py      # Context diffing, keyDown/keyUp routing & live visual state cache
│   ├── actions.py          # Native Win32 hotkeys, mouse, shell, Python SDK, soundboard
│   ├── widgets.py          # 18 live telemetry, timers, weather & custom Python widgets
│   ├── renderer.py         # 2x supersampled Pillow tile, GIF, emoji & wallpaper renderer
│   ├── llm_ctrl.py         # OpenAI-compatible client, Screen Vision & AI generators
│   ├── audio_ctrl.py       # Dedicated STA COM Windows audio switcher, mixer & peak meter
│   ├── obs_ctrl.py         # OBS WebSocket v5 client & background ObsTallyMonitor
│   ├── media_smtc.py       # Windows SMTC Now Playing reader with album cover art
│   ├── icon_packs.py       # .sdIconPack discovery & Zip-Slip-safe importer
│   ├── window_ctrl.py      # Win32 window management & Unicode clipboard helpers
│   ├── models.py           # Default config, schema validation & secret redaction
│   ├── templates.py        # 5 pre-built starter profile templates
│   ├── paths.py            # Source & frozen-build data directory resolver
│   └── tray.py             # Windows System Tray & HKCU Run login startup helper
├── frontend/               # React 19 + TypeScript + Vite + @mercuryui/ui source
├── static/                 # Pre-built production bundle served by Starlette
└── tests/                  # Automated unit & security tests
```

---

## Hardware USB HID Protocol Notes

`backend/driver.py` talks directly to the deck using overlapped Win32 `ReadFile` / `WriteFile` on `hid.dll`:
- **Logical-to-Hardware Key Map:** The 6×3 grid (`0..17`, where `5`, `11`, `17` are the 3 side LCDs) maps to device indices via `LOGICAL_TO_DEVICE = (12, 9, 6, 3, 0, 15, 13, 10, 7, 4, 1, 16, 14, 11, 8, 5, 2, 17)`.
- **Image Encoding:** Tiles are rendered at 2× supersampling, downsampled to `95×95` (keys) / `82×82` (side LCDs) on v3 (or `85×85` on v1), rotated `90°` counter-clockwise (`ROTATE_90`), JPEG-encoded (`quality=90`, non-progressive), and streamed in `1024`-byte (v2/v3) or `512`-byte (v1) HID output packets prefixed with `CRT\x00\x00BAT`.
- **Differential Caching:** `AKP153Device._sent_cache` skips USB transmission whenever a tile's encoded JPEG bytes haven't changed, keeping USB bandwidth minimal.

---

## REST API Reference

Base URL: `http://127.0.0.1:8765` (localhost-only unless explicitly listed in the [LAN Companion allow-list](companion-and-security.md#3-strict-lan-route-allow-list)).

### Deck State, Slots & Hardware

| Method | Endpoint | Description |
| :---: | :--- | :--- |
| `GET` | `/api/state` | Full Studio state (device, config, active profile/page/slots, previews, toggles, logs, icons, icon packs, OBS tally, metadata). |
| `PUT` | `/api/slots/{key}` | Update a key from 0 to 17. Send `{"target":{"profile":"prof_id","page":"page_id","folders":[]},"slot":{...}}` to reject a stale edit with HTTP 409. |
| `DELETE` | `/api/slots/{key}` | Clear slot `0..17`. |
| `POST` | `/api/slots/swap` | Swap or copy slots (`{"src": 0, "dst": 1, "copy": false}`). |
| `POST` | `/api/slots/{key}/trigger` | Execute slot action (`{"long": false}` for short press or `{"long": true}` for long press). |
| `POST` | `/api/device/select` | Switch active USB deck by serial (`{"serial": "..."}`). |
| `POST` | `/api/brightness` | Set hardware brightness (`{"value": 80}`). |
| `POST` | `/api/sleep` | Toggle or set sleep state (`{"sleep": true \| false}` or empty body to toggle). |

### Live Deck (1.8.1, localhost only)

| Method | Route | Request and response |
| --- | --- | --- |
| GET | `/api/live` | Read the queue, recent history, enabled integrations, permissions, preset definitions, last authenticated requests, endpoint, preview telemetry and walkthrough status. |
| POST | `/api/live` | Studio controls. Send JSON with an `op` from the table below. |
| POST | `/api/live/webhook` | Use the webhook bearer token. Post a message or poll with its ID. [Example](live-deck.md#local-webhook) |
| POST | `/api/live/mcp` | Use the MCP bearer token. Stateless JSON-RPC over HTTP with JSON responses. [Tool arguments](live-deck.md#mcp-agent) |

| Studio operation | Additional JSON fields |
| --- | --- |
| `demo` / `clear` | None. Try a sample alert or clear completed history. |
| `press` | Active display `id` and zero-based `key`. Choices occupy 12–15 and 16 dismisses. Stale IDs are rejected. |
| `canvas` | `spec` with title, hex `color` and `background`, three `panels`, `layout` (`center` or `top`) and `animation` (`wave`, `pulse` or `still`). Existing title/color/panel-only specs use defaults. [Available panels](live-deck.md#canvas) |
| `generate` | `prompt` for the configured AI provider. Returns a proposed Canvas specification for review. |
| `save-preset` / `delete-preset` | Save with `spec` and an optional existing `id`. Omit the ID to create a preset. Delete with `id`. |
| `access` | `source` (`mcp` or `webhook`) and boolean `enable`. Enabling issues a new token with a single response and invalidates the previous one. Disabling revokes it. |
| `permissions` | `source` and `scopes` array drawn from `notifications`, `progress` and `choices`. The legacy `prompts` operation still toggles MCP choices. |
| `diagnose` | Optional MCP `token`. Returns ordered results for authentication, initialization, tool discovery and notification delivery. Uses an isolated renderer. |
| `webhook-test` / `webhook-answer` | Test with a raw JSON `payload` string. Answer a test display with `id` and `key`. |
| `walkthrough` | Records that the walkthrough has been skipped or completed. |

Request bodies are limited to 16 KiB. Integration endpoints return HTTP 401 for a missing or invalid token. A webhook denied by its permissions returns HTTP 403. MCP reports a tool permission error in the JSON-RPC result. Local Live Deck preferences and credential verifiers are stored separately from profile and configuration exports. [Delivery limits and priority](live-deck.md#delivery-and-limits)

### Workflow state (localhost only)

| Method | Endpoint | Request |
| --- | --- | --- |
| `POST` | `/api/variables` | `{"name":"score","operation":"add","value":"1"}`. Operations are `set`, `add`, `toggle` and `clear`. Send values as strings. |
| `POST` | `/api/profiles/{pid}/schedules` | `{"previous":[],"schedules":[{"days":[0,1,2,3,4],"time":"09:00","enabled":true}]}` |

Local `GET /api/state` and WebSocket state messages contain a top-level `variables` map. LAN clients receive rendered tiles but do not receive this map. The local store is separate from configuration backups.

Send the profile's existing `schedules` as `previous` and the complete replacement list as `schedules`. Use Monday = 0 through Sunday = 6 and local 24-hour time. Stale edits and overlapping enabled rules return HTTP 400. [Read the scheduling rules](workflows.md#weekly-profile-switches).

### Profiles, Pages & Folders

| Method | Endpoint | Description |
| :---: | :--- | :--- |
| `POST` | `/api/profiles` | Create blank profile (`{"name": "VS Code", "app_match": "code.exe"}`). |
| `GET` | `/api/profiles/{pid}/export` | Download a single profile with embedded icons. |
| `POST` | `/api/profiles/import` | Send a JSON profile package to add an inactive copy. Maximum 32 MiB. |
| `POST` | `/api/profiles/template` | Create profile from template (`{"template_id": "obs_studio"}`). |
| `PATCH` | `/api/profiles/{pid}` | Rename profile or update `app_match`. |
| `DELETE` | `/api/profiles/{pid}` | Delete profile (at least 1 profile is always retained). |
| `POST` | `/api/profiles/{pid}/activate` | Activate profile manually. |
| `POST` | `/api/pages` | Add new page to active profile (`{"name": "Macros"}`). |
| `PATCH` | `/api/pages/{idx}` | Rename page (`{"name": "..."}`). |
| `DELETE` | `/api/pages/{idx}` | Delete page (at least 1 page is retained). |
| `POST` | `/api/pages/{idx}/activate` | Switch to 0-based page index. |
| `POST` | `/api/folder/enter/{key}` | Enter nested Sub-Folder at slot `{key}`. |
| `POST` | `/api/folder/exit` | Exit current Sub-Folder one level up. |
| `POST` | `/api/folder/depth/{depth}` | Jump to breadcrumb depth (`0` = root page). |

### Audio, OBS, AI & Assets

| Method | Endpoint | Description |
| :---: | :--- | :--- |
| `GET` | `/api/audio/devices` | List active Windows audio playback endpoints. |
| `GET` | `/api/audio/sessions` | List active Windows per-app audio sessions with volume and mute state. |
| `POST` | `/api/obs/info` | Test OBS WebSocket v5 and retrieve version, scenes, inputs, and live status. |
| `POST` | `/api/llm/test` | Test OpenAI-compatible provider and fetch available model IDs. |
| `POST` | `/api/llm/generate-code` | Python AI Copilot (`{"instruction", "existing_code", "mode", "last_error"}`). |
| `POST` | `/api/llm/generate-slot` | Generate single key (`{"description", "key"}`). |
| `POST` | `/api/llm/generate-profile` | Generate complete 18-key profile (`{"description"}`). |
| `POST` | `/api/llm/auto-style-page` | Harmonize styling across active page slots (`{"palette"}`). |
| `POST` | `/api/icons/upload` | Multipart upload custom PNG/JPG/WebP/GIF icon (max 10 MB). |
| `POST` | `/api/icon-packs/import` | Multipart upload `.sdIconPack` / `.zip` archive (max 50 MB). |
| `GET` | `/api/network/companion` | Get LAN IP, companion URL (with token), and inline QR SVG. |
| `PATCH` | `/api/settings` | Update general, OBS, LLM, wallpaper, screensaver, startup, or LAN settings. |
| `GET` | `/api/config/export` | Download JSON config backup (secrets redacted by default; `?include_secrets=1` on localhost). |
| `GET` | `/api/config/backups` | List local backup filenames, newest first. |
| `POST` | `/api/config/backups/{backup}` | Restore a listed backup, saving the current configuration first. |
| `POST` | `/api/config/import` | Replace and validate Studio configuration from JSON. |
| `POST` | `/api/logs/clear` | Clear Activity Console log buffer. |
| `POST` | `/api/open-browser` | Open Studio URL in default system browser. |

### OpenAction & Elgato Plugins (Localhost-Only)

| Method | Endpoint | Description |
| :---: | :--- | :--- |
| `GET` | `/api/plugins` | List installed plugins, actions, live status, and Node.js / SVG / loopback WS runtime info. |
| `POST` | `/api/plugins/import` | Multipart upload `.streamDeckPlugin` / `.openActionPlugin` / `.zip` archive (max 100 MB). |
| `GET` | `/api/plugins/scan-external` | Scan installed Elgato Stream Deck, Stream Dock AJAZZ, and OpenDeck plugin folders. |
| `POST` | `/api/plugins/import-local` | Copy a discovered external plugin folder into `data/plugins/`. |
| `GET` | `/api/plugins/catalog` | Search the official `OpenActionAPI/plugins` Marketplace catalog (`?q=...&refresh=1`). |
| `POST` | `/api/plugins/catalog/install` | 1-click download and install a plugin by ID from the OpenAction Marketplace (`{"id": "..."}`). |
| `POST` | `/api/plugins/updates/check` | Send the installed plugin folder ID as `{"id":"example.sdPlugin"}` to compare versions and obtain the archive digest. |
| `POST` | `/api/plugins/updates/apply` | Send `id` and the reviewed `digest` to install a newer matching archive. |
| `POST` | `/api/plugins/runtime/refresh` | Re-detect local Node.js runtime version and path. |
| `POST` | `/api/plugins/{plugin_id}/enable` | Enable or disable a plugin (`{"enabled": true \| false}`). |
| `POST` | `/api/plugins/{plugin_id}/auto-start` | Toggle launch-on-startup for a plugin (`{"auto_start": true \| false}`). |
| `POST` | `/api/plugins/{plugin_id}/restart` | Restart a plugin subprocess and clear crash-loop history. |
| `DELETE` | `/api/plugins/{plugin_id}` | Stop and uninstall a plugin from `data/plugins/`. |
| `GET` | `/api/plugins/{plugin_id}/logs` | Retrieve captured stdout, stderr, and `logMessage` entries for a plugin. |
| `POST` | `/api/plugins/{plugin_id}/deep-link` | Dispatch an OpenAction / Stream Deck `didReceiveDeepLink` event (`{"url": "..."}`). |
| `POST` | `/api/plugins/{plugin_id}/pi-bootstrap` | Fetch Property Inspector `connectOpenActionSocket` / `connectElgatoStreamDeckSocket` handshake parameters. |
| `GET` | `/plugins/{plugin_id}/{rel_path}` | Serve static plugin icons and Property Inspector HTML/JS/CSS assets (localhost-only). |

---

### Key navigation, bulk edit, workflow preview & profile duplication (1.6.0)

All routes below are localhost-only:

- **`POST /api/slots/locate`** — Navigates to a key across profiles, pages, and nested folders without triggering it. Accepts `{"profile":"work","page":"home","folders":[3,5],"key":7}` (`[]` for page root) and returns the updated Studio state. Invalid addresses return HTTP 400; a missing destination returns HTTP 409 before any profile change.
- **`POST /api/slots/bulk`** — Applies selective style patches (`bg`, `bg2`, `fg`, `accent`, `border`) and/or copies a primary action from a source key across multiple configured keys on the target page/folder. Rejects stale targets with HTTP 409.
- **`POST /api/workflows/preview`** — Dry-runs a Multi-Action `params` payload (`{"params": {...}, "selected": 0}`), returning a simulated `timeline` of branch decisions, variable changes, and cumulative `wait` duration without executing any actions.
- **`POST /api/profiles/{pid}/duplicate`** — Clones an existing profile with fresh IDs and automatic `(copy)` naming.

### Local setup and diagnostics (1.5.0)

The following routes require a local client. Setup and update preferences are saved in `studio_support.json` in the data directory.

- `GET /api/support` returns setup and update status. Use `PATCH /api/support` with boolean fields `setup_complete` or `automatic`.
- `POST /api/support/updates` checks GitHub when enabled and due. Use `?manual=1` for a user-requested check.
- `GET /api/diagnostics` returns a summary of hardware and integration status. Use `?rescan=1` for fresh USB detection or `?download=1` for a JSON attachment.

## WebSocket Protocol (`/ws`)

Connect to `ws://127.0.0.1:8765/ws` (or `ws://<lan-ip>:8765/ws?token=<companion_token>` from LAN) to receive real-time JSON push messages:

| Message `type` | Payload |
| :--- | :--- |
| `init` | Initial full state snapshot (identical to `GET /api/state`). |
| `state` | Updated full state after profile, page, folder, slot, or settings changes. |
| `live_display` | Local clients receive the active temporary display ID or `null` on exit. The same field is present in local state. |
| `previews` | Map of changed slot indices (`"0".."17"`) to PNG data URLs (`data:image/png;base64,...`). |
| `device` | Hardware connection, sleep, brightness, and available devices status. |
| `key_event` | Real-time physical press/release event (`{"key": 4, "pressed": true}`). |
| `log` | New Activity Console entry (`{"ts": "08:40:12", "level": "ok", "message": "..."}`). |
| `toast` | UI notification toast (`{"title": "...", "tone": "accent" \| "danger"}`). |
| `obs_tally` | Updated OBS Live Tally state (`connected`, `recording`, `streaming`, `current_scene`, `muted_inputs`, `chapter_count`). |
| `plugins` | Updated OpenAction & Elgato plugin list, live statuses, and runtime metadata (`ws_port` redacted to `0` over LAN). |

---

## Development & Testing

### Frontend Development (React 19 + TypeScript + Vite)

```powershell
cd frontend
npm install
npm run dev        # Start Vite dev server
npm run typecheck  # Run TypeScript compiler check
npm run build      # Build production assets into ../static/
```

### Automated Tests

```powershell
python -m unittest discover -s tests -v
```

---

## Troubleshooting FAQ

<details>
<summary><strong>1. "Failed to open HID device (WinError 32 / 5)" or "Waiting for AKP153…"</strong></summary>

- **Exit the official *Stream Dock AJAZZ* software completely** (including right-clicking its Windows System Tray icon → Quit).
- Unplug and replug the USB cable directly into a motherboard or powered USB hub port.
- Verify your deck's VID/PID is listed in [Supported Hardware](getting-started.md#supported-hardware).

</details>

<details>
<summary><strong>2. OBS WebSocket fails to connect or says "authentication failed"</strong></summary>

- Confirm OBS Studio is running and **Tools → WebSocket Server Settings → Enable WebSocket server** is checked.
- Verify the **Port** (`4455` by default) and copy the exact **Server Password** into **Settings → Integrations**.
- For **Chapter Markers**, make sure you are running **OBS 30.2+** and recording in **Hybrid MP4** format.

</details>

<details>
<summary><strong>3. Phone / Tablet cannot open the QR Code Companion URL</strong></summary>

- Ensure **"Bind on LAN (`0.0.0.0`)"** is enabled in **Settings → Integrations** AND restart AKP153 Studio (or pass `--lan`).
- Confirm both your PC and phone are on the same Wi-Fi subnet (not guest isolation).
- Allow TCP port `8765` through **Windows Defender Firewall** for your Private network.

</details>

<details>
<summary><strong>4. AI request says "exhausted max_tokens while reasoning"</strong></summary>

- Local or cloud reasoning models spend tokens inside `<think>...</think>` before emitting the final answer.
- Increase **Max Tokens** in **Settings → AI / LLM** (e.g., `4096` or `8192`), or pick a fast non-reasoning model like `gpt-4o-mini`, `gemini-2.5-flash`, or `llama3.2`.

</details>

<details>
<summary><strong>5. GPU widget displays <code>N/A</code></strong></summary>

- The built-in `gpu` widget queries NVIDIA GPUs via `nvidia-smi`. Systems with AMD or Intel GPUs will display `N/A`.
- For AMD/Intel GPUs or custom sensors, create a **Custom Python Live Widget** (`python_widget`) to query your preferred hardware telemetry tool!

</details>

---

[← Wireless Companion & Security](companion-and-security.md) · [Back to Documentation Home ↑](README.md)
