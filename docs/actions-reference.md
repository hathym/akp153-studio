[← Workspace & Deck](workspace-and-deck.md) · **Actions Reference** · [Widgets](widgets-reference.md) · [OBS & Audio](obs-and-audio.md) · [AI & Python SDK](ai-and-python-sdk.md)

# Actions Reference (29 Action Types)

AKP153 Studio includes **29 action types** spanning desktop automation, audio control, OBS Studio, OpenAI-compatible AI, OpenAction & Elgato plugins, networking, scripting, and deck navigation.

---

## How Key Presses Execute

```mermaid
flowchart TD
    PRESS["Physical Key / Web Trigger"] --> SLEEP{"Deck Asleep?"}
    SLEEP -- "Yes" --> WAKE["Wake Deck & Restore Brightness"]
    SLEEP -- "No" --> PTT{"Hotkey with Hold<br/>(Push-to-Talk)?"}
    PTT -- "Yes" --> HOLD["Send KeyDown on Press<br/>Send KeyUp on Release"]
    PTT -- "No" --> LONG{"Long-Press Enabled<br/>(v3 / Touch Deck)?"}
    LONG -- "Held >= Threshold" --> ALONG["Execute action_long<br/>(or Widget Reset)"]
    LONG -- "Released Early / Short" --> TOG{"2-State Toggle<br/>Enabled?"}
    TOG -- "Yes (Flip ON)" --> AON["Flip State & Run action_on<br/>(or Primary Action)"]
    TOG -- "No / Flip OFF" --> APRI["Execute Primary Action"]
```

---

## Complete Action Directory

| Category | Action ID | Label | Summary |
| :--- | :--- | :--- | :--- |
| **General** | `none` | None (Display Only) | Static decorative or label-only tile. |
| **Code** | `python` | Python Script / Function | Run inline Python with live deck SDK or execute a `.py` file. |
| **Code** | `shell` | Shell / PowerShell | Run PowerShell or `cmd.exe` commands (blocking or detached). |
| **Input** | `hotkey` | Hotkey / Push-to-Talk | Send keyboard shortcuts on tap, or hold keys while pressed. |
| **Input** | `text` | Type Text | Inject arbitrary Unicode text & newlines via `SendInput`. |
| **Input** | `mouse` | Mouse Click / Scroll | Click, double-click, right/middle click, scroll, or move cursor. |
| **System** | `open_app` | Open App / File | Launch executables, folders, or documents with optional args. |
| **System** | `open_url` | Open Website URL | Open a URL in the default browser. |
| **System** | `system` | Windows Quick Control | 10 built-in OS controls (lock, sleep, snip, monitor brightness, etc.). |
| **System** | `window` | Window Manager | 7 Win32 active-window controls (Always-on-Top, snap, move monitor). |
| **Media** | `media` | Media & Volume | Hardware media transport & system volume keys. |
| **Media** | `app_volume` | Per-App Volume Mixer | Mute or adjust volume of a specific Windows `.exe` (`pycaw`). |
| **Media** | `audio_device` | Audio Output & Mic Mute | Switch/cycle Windows playback devices or toggle default mic mute. |
| **Media** | `sound` | Soundboard Audio | Play overlapping or exclusive audio clips, or Stop All SFX. |
| **Streaming** | `obs` | OBS Studio Control | 10 OBS WebSocket v5 commands with real-time Live Tally Sync. |
| **AI** | `ai_prompt` | AI Prompt / Screen Vision | 1-tap LLM text transformation or screenshot Vision analysis. |
| **Network** | `http` | HTTP / Webhook | Send HTTP requests (`GET`, `POST`, `PUT`, `PATCH`, `DELETE`). |
| **Network** | `udp` | UDP Network Packet | Send UTF-8 or raw Hex UDP datagrams to any host/port. |
| **Automation** | `variable` | [Change Variable](workflows.md) | Set text, add a signed integer, toggle a flag or delete a value. |
| **Automation** | `if_else` | [If / Else](workflows.md) | Choose between two actions using a variable or OBS tally. |
| **Automation** | `multi` | Multi-Action (Seq / Cycle) | Chain multiple actions in Sequence (with delays), Cycle, or Random mode. |
| **Deck** | `folder` | Open Sub-Folder | Enter a nested 18-slot sub-deck. |
| **Deck** | `folder_back` | Exit Folder (Back) | Return to the parent folder or page. |
| **Deck** | `page` | Page Navigation | Go to Next Page, Previous Page, or a specific Page index. |
| **Deck** | `profile` | Switch Profile | Activate another profile by ID. |
| **Deck** | `brightness` | Deck Brightness | Increase, decrease, or set physical LCD backlight (`0–100%`). |
| **Deck** | `sleep` | Sleep / Wake Deck | Toggle hardware sleep mode (or screensaver). |
| **Widgets** | `widget` | Live Widget & Telemetry | Render any of 18 live updating widgets. |
| **Plugins** | `elgato_plugin` | Elgato Plugin Action | Run any installed OpenAction or Elgato Stream Deck plugin action with live visuals & Property Inspector. |

---

## Code Actions

### 1. Python Script / Function (`python`)
Execute inline Python 3 directly inside the Studio process (with full access to live deck helper functions and `ask_ai()`) or run an external `.py` file with a 30-second timeout.

| Parameter | Values / Example | Description |
| :--- | :--- | :--- |
| `mode` | `inline` \| `file` | Run embedded snippet or an external Python script file. |
| `code` | `print("Hello!")` | Inline Python source (edited with syntax highlighting + AI Copilot). |
| `file` | `C:\scripts\deploy.py` | Script path when `mode` is `file`. |
| `args` | `--env prod` | Space-separated CLI arguments for `file` mode. |

> [!TIP]
> See **[AI & Python SDK](ai-and-python-sdk.md)** for the full list of injected deck helpers (`set_tile_text`, `set_tile_color`, `toast`, `clipboard_get`, `ask_ai`, etc.).

### 2. Shell / PowerShell (`shell`)
Run native Windows shell commands without spawning a flashing console window (`CREATE_NO_WINDOW`).

| Parameter | Values / Example | Description |
| :--- | :--- | :--- |
| `shell` | `powershell` \| `cmd` | Runs via `powershell.exe -NoProfile -Command` or `cmd.exe /c`. |
| `command` | `git status -sb` | Command string to execute. |
| `detached` | `true` \| `false` | When `false` (default), waits up to 20 s and logs stdout/stderr to the Activity Console. When `true`, launches in the background immediately. |

---

## Input Actions

### 3. Hotkey / Push-to-Talk (`hotkey`)
Injects native Win32 keyboard events via `SendInput`. Combine keys with `+` (e.g., `Ctrl+Shift+S`, `Win+Alt+R`, `F13`).

| Parameter | Values / Example | Description |
| :--- | :--- | :--- |
| `keys` | `Ctrl+Shift+P` | Key combination (supports `Ctrl`, `Shift`, `Alt`, `Win`, `LCtrl`/`RCtrl`, `LShift`/`RShift`, `LAlt`/`RAlt`, `F1`–`F24`, `A`–`Z`, `0`–`9`, `Enter`, `Tab`, `Esc`, `Space`, `Backspace`, `Delete`, `Insert`, `Up`/`Down`/`Left`/`Right`, `Home`/`End`, `PageUp`/`PageDown`, `PrintScreen`, `Pause`, `CapsLock`, punctuation, and media keys). |
| `hold` | `true` \| `false` | **Push-to-Talk mode:** holds the key combo down while your finger stays on the physical key and releases it when lifted (requires protocol v3 deck). |

### 4. Type Text (`text`)
Types any Unicode string directly into the focused Windows application using `KEYEVENTF_UNICODE` (supports emojis, accented characters, code snippets, and multi-line `\n` returns).

| Parameter | Example | Description |
| :--- | :--- | :--- |
| `text` | `Thanks for reaching out!\nBest regards,` | Exact text to inject at the cursor. |

### 5. Mouse Click / Scroll (`mouse`)
Automate mouse actions at the current cursor position or at absolute screen coordinates.

| Parameter | Values / Example | Description |
| :--- | :--- | :--- |
| `event` | `left_click`, `double_click`, `right_click`, `middle_click`, `scroll_up`, `scroll_down`, `move` | Mouse action to perform. |
| `move_first` | `true` \| `false` | Move cursor to `(x, y)` before clicking/scrolling. |
| `x`, `y` | `960`, `540` | Absolute screen pixel coordinates (mapped to `0..65535`). |
| `amount` | `3` | Scroll wheel detents for `scroll_up` / `scroll_down`. |

---

## Windows System Actions

### 6. Open App / File (`open_app`)
Launch any Windows executable, shortcut, folder, or document via `os.startfile` or `subprocess.Popen`.

| Parameter | Example | Description |
| :--- | :--- | :--- |
| `target` | `wt.exe`, `calc.exe`, `C:\Projects` | Executable name, full path, or folder path. |
| `args` | `-d C:\Projects` | Optional command-line arguments. |

### 7. Open Website URL (`open_url`)
Opens a website in your default browser (automatically prefixes `https://` if no scheme is given).

| Parameter | Example | Description |
| :--- | :--- | :--- |
| `url` | `https://github.com` | Destination URL. |

### 8. Windows Quick Control (`system`)
10 built-in Windows OS shortcuts with zero setup:

| `command` Value | Label | What It Does |
| :--- | :--- | :--- |
| `lock_screen` | Lock PC | Calls Win32 `LockWorkStation()`. |
| `sleep_pc` | Sleep PC | Suspends Windows via `PowrProf.SetSuspendState`. |
| `show_desktop` | Show Desktop | Sends `Win+D`. |
| `screenshot` | Screenshot | Opens Windows Snipping Tool (`Win+Shift+S`). |
| `task_manager` | Task Manager | Launches `taskmgr.exe`. |
| `close_active_app` | Close Window | Sends `WM_CLOSE` to the foreground window. |
| `switch_display` | Switch Display | Opens Windows Project menu (`Win+P`). |
| `dnd_notifications` | Notifications | Opens Notification Center (`Win+N`). |
| `screen_bright_up` | Monitor + | Increases laptop/WMI monitor brightness by `+10%`. |
| `screen_bright_down` | Monitor − | Decreases laptop/WMI monitor brightness by `-10%`. |

### 9. Window Manager (`window`)
Native Win32 window manipulation acting on the currently focused window:

| `command` Value | Label | What It Does |
| :--- | :--- | :--- |
| `always_on_top` | Always-on-Top | Toggles `WS_EX_TOPMOST` pin state on the active window. |
| `next_monitor` | Next Monitor | Moves the active window to the next display (preserving relative position & maximized state). |
| `snap_left` | Snap Left | Snaps the window to the left 50% of its current monitor's work area. |
| `snap_right` | Snap Right | Snaps the window to the right 50% of its current monitor's work area. |
| `snap_center` | Center Window | Resizes to 72%×80% and centers the window on its current monitor. |
| `maximize` | Maximize / Restore | Toggles maximized vs. restored state. |
| `minimize` | Minimize | Minimizes the active window. |

---

## Media, Audio & Streaming Actions

### 10. Media & Volume (`media`)
Sends standard Windows multimedia virtual keys: `play_pause`, `prev`, `next`, `stop`, `vol_up`, `vol_down`, `vol_mute`.

### 11. Per-App Volume Mixer (`app_volume`)
Control the audio session of an individual Windows process (e.g., `spotify.exe`, `discord.exe`, `chrome.exe`) via `pycaw`.

| Parameter | Values / Example | Description |
| :--- | :--- | :--- |
| `process` | `spotify.exe` | Target executable name (exact or substring match; live sessions can be picked directly in the inspector). |
| `mode` | `mute` \| `up` \| `down` \| `set` | Toggle mute, step volume up/down, or set an exact percentage. |
| `step` | `10` | Percentage step for `up` / `down`. |
| `value` | `50` | Exact target volume (`0–100%`) for `set`. |

### 12. Audio Output & Mic Mute (`audio_device`)
Switch Windows default playback devices across Console, Multimedia, and Communications roles, or mute the default microphone.

| Parameter | Values / Example | Description |
| :--- | :--- | :--- |
| `mode` | `cycle` \| `switch` \| `mic_mute` | Cycle all outputs (or a chosen A/B pair), switch to a specific device, or toggle default microphone mute. |
| `device_id` | `{0.0.0.00000000}...` | Specific playback endpoint ID (for `switch`). |
| `device_a`, `device_b` | Endpoint IDs | Optional 2-device toggle pair (e.g., Headphones ↔ Speakers) for `cycle`. |

### 13. Soundboard Audio (`sound`)
Play local audio files (`.mp3`, `.wav`, etc.) via Windows MCI (`winmm.dll`) with zero extra dependencies.

| Parameter | Values / Example | Description |
| :--- | :--- | :--- |
| `mode` | `play` \| `stop_all` | Play an audio clip or immediately silence all active clips. |
| `file` | `C:\SFX\airhorn.mp3` | Local path to the audio file. |
| `volume` | `0–100` | Playback volume percentage. |
| `overlap` | `true` \| `false` | Allow multiple clips to layer simultaneously (`true`) or cut off previous clips (`false`). |

### 14. OBS Studio Control (`obs`)
Full OBS WebSocket v5 control (`toggle_record`, `toggle_stream`, `toggle_vcam`, `set_scene`, `toggle_source`, `toggle_mute`, `create_chapter`, `toggle_studio_mode`, `trigger_transition`, `screenshot`) with real-time **Live Tally Sync**.

> See **[OBS Studio & Windows Audio](obs-and-audio.md)** for full setup and Live Tally details.

---

## AI & Vision Action

### 15. AI Prompt / Screen Vision (`ai_prompt`)
Turn any physical key into a 1-tap AI assistant powered by your configured OpenAI-compatible provider (cloud or local Ollama/LM Studio).

![1-Tap AI Prompt & Screen Vision Key Editor](screenshots/studio-ai-prompt-key.png)

| Parameter | Options | Description |
| :--- | :--- | :--- |
| `input_mode` | `selection`, `clipboard`, `screen_window`, `screen_full`, `static` | Automatically copies highlighted text (`Ctrl+C`), reads the clipboard, captures the active window or full screen as a resized JPEG (max 1280 px), or sends the prompt alone. |
| `output_mode` | `replace_paste`, `clipboard`, `type`, `console` | Copies result & pastes via `Ctrl+V`, copies to clipboard only, types Unicode characters directly, or prints to Activity Console + toast. |
| `prompt` | Freeform instruction | Task instruction sent to the LLM (or click one of **7 built-in presets**: *Fix Grammar*, *Make Concise*, *Translate EN↔FR*, *Summarize*, *Refactor Code*, *Debug Screen*, *OCR Screen*). |
| `model` | Optional model ID | Override the global LLM / Vision model for this specific key. |

> See **[AI Features, AI Studio & Python SDK](ai-and-python-sdk.md)** for provider setup and Vision tips.

---

## Network & Automation Actions

### 16. HTTP / Webhook (`http`)
Trigger REST APIs, Home Assistant webhooks, Slack/Discord bots, or CI pipelines (`10 s` timeout).

| Parameter | Example | Description |
| :--- | :--- | :--- |
| `method` | `GET`, `POST`, `PUT`, `PATCH`, `DELETE` | HTTP verb. |
| `url` | `https://api.github.com/zen` | Request endpoint URL. |
| `headers` | `{"Authorization": "Bearer ..."}` | Optional JSON object of request headers. |
| `body` | `{"event": "desk_lamp_toggle"}` | Optional request payload (auto-sent as JSON if valid JSON, otherwise raw content). |

### 17. UDP Network Packet (`udp`)
Send lightweight fire-and-forget UDP datagrams to lighting controllers, OSC endpoints, IoT devices, or local tools.

| Parameter | Example | Description |
| :--- | :--- | :--- |
| `host` | `127.0.0.1` or `192.168.1.50` | Target IPv4 address or hostname. |
| `port` | `9000` | Target UDP port. |
| `encoding` | `utf8` \| `hex` | Encode `payload` as UTF-8 text or raw hexadecimal bytes (e.g. `DE AD BE EF`). |
| `payload` | `/scene/1` | Payload string or hex bytes. |

### 18. Multi-Action (`multi`)
Combine multiple actions onto a single key with three execution modes:

| `mode` | Behavior |
| :--- | :--- |
| `sequence` | Runs every step in order, honoring each step's `delay_ms` pause in between. |
| `cycle` | Advances one step per key press, looping back to step #1 after the last step. |
| `random` | Picks and executes one random step on each press. |

Drag a step heading onto another heading or use **Up** and **Down**. Each step uses the same parameter editor as its standalone action. **Add Wait** inserts a delay in milliseconds. In sequence mode you can also set a delay after any action.

**Run when** can compare a [local variable](workflows.md) or check the live OBS tally before each step. A standalone **If / Else** action also works inside a sequence. Enable tally in Settings to use these conditions. A disconnected tally skips conditional steps, including negative conditions. Skipped steps have no delay. Cycle and Random choose one step per press, even if its condition skips it.

A sequence stops when an action raises an error, a foreground shell exits unsuccessfully or HTTP returns 400 or above. Enable **Continue after an error** on that step to log the error and proceed. Detached commands only report launch errors.

For example, add **Open App** for OBS, **Wait** for 2,000 ms, **OBS Studio** to select a scene, then **Switch Profile**. Adjust the wait for your OBS startup time. A wait does not check whether OBS is ready.

Step types include Python, shell, hotkeys, text, mouse, system and window controls, apps, websites, media, app volume, audio devices, soundboard, AI prompts, OBS, HTTP, UDP, brightness, page and profile changes, and waits.

---

## Deck Control & Navigation Actions

| # | Action ID | Parameters | Description |
| :---: | :--- | :--- | :--- |
| 19 | `folder` | `folder_name` | Enters a nested 18-slot sub-deck (auto-creates a Back key at slot `0` on first open). |
| 20 | `folder_back` | *(none)* | Exits one level up in the folder stack. |
| 21 | `page` | `mode`: `next` \| `prev` \| `goto`, `page_index` | Cycles pages or jumps to a specific page in the active profile. |
| 22 | `profile` | `profile_id` | Switches the active profile immediately. |
| 23 | `brightness` | `mode`: `up` \| `down` \| `set`, `step`, `value` | Adjusts hardware LCD brightness (`0–100%`, waking the deck if asleep). |
| 24 | `sleep` | *(none)* | Toggles hardware sleep (or displays the configured Sleep Screensaver). |
| 25 | `widget` | `kind` + widget params | Displays one of the 18 live widgets — see **[Live Widgets Reference](widgets-reference.md)**. |
| 26 | `elgato_plugin` | `plugin_id`, `action_uuid`, `context_id`, `settings`, `use_plugin_visuals` | Executes an installed OpenAction or Elgato Stream Deck plugin action with dynamic titles/SVG icons and embedded Property Inspector — see **[OpenAction & Elgato Plugins](plugins.md)**. |
| 27 | `none` | *(none)* | Display-only tile with no triggered action (great for section dividers, status labels, or artwork). |

---

[← Workspace & Deck](workspace-and-deck.md) · [Next: Live Widgets Reference (18 Widgets) →](widgets-reference.md)
