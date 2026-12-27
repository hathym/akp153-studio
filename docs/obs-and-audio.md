[← Widgets Reference](widgets-reference.md) · **OBS & Windows Audio** · [AI & Python SDK](ai-and-python-sdk.md) · [Companion & Security](companion-and-security.md) · [Architecture & API](architecture-and-api.md)

# OBS Studio & Windows Audio Control

AKP153 Studio ships with a native **OBS WebSocket v5** client (including a real-time background Live Tally subscriber) and a thread-safe **Windows Core Audio (`pycaw`)** controller for playback switching, mic mute, per-app volume mixing, and soundboard playback.

---

## OBS Studio Integration (WebSocket v5)

### Step 1: Enable WebSocket Server in OBS Studio
1. Open **OBS Studio** (v28+ ships with `obs-websocket` v5 built in).
2. Navigate to **Tools → WebSocket Server Settings**.
3. Check **Enable WebSocket server**.
4. Note the **Server Port** (default `4455`) and **Server Password** (if authentication is enabled).

### Step 2: Connect in AKP153 Studio
1. Open **Settings → Integrations** in AKP153 Studio.
2. Enter your OBS **Host** (`127.0.0.1` for local OBS), **Port** (`4455`), and optional **Password**.
3. Click **Test OBS** — a green badge confirms the connection and OBS version.
4. Enable **Live OBS Tally Sync** so your physical LCD keys automatically light up in real time whenever OBS state changes (even if you click inside OBS directly!).

![Settings — OBS WebSocket v5 & Wireless Companion](screenshots/studio-settings-integrations.png)

---

### Supported OBS Commands

| Command | Parameters | Behavior | Live Tally Feedback |
| :--- | :--- | :--- | :--- |
| **Record** (`toggle_record`) | — | Starts or stops OBS recording. | Red **`REC`** pill + red border while recording. |
| **Stream** (`toggle_stream`) | — | Starts or stops OBS livestreaming. | Purple **`LIVE`** pill + purple border while live. |
| **Virtual Cam** (`toggle_vcam`) | — | Toggles OBS Virtual Camera output. | — |
| **Switch Scene** (`set_scene`) | `scene` | Switches the active program scene. | Green **`ON`** pill + green border on the active scene key. |
| **Toggle Source** (`toggle_source`) | `scene`, `source` | Shows or hides a scene item (e.g., webcam overlay, lower third). | — |
| **Mute Audio** (`toggle_mute`) | `input` | Toggles mute on any OBS audio input (`Mic/Aux`, `Desktop Audio`, `Discord`, etc.). | **`MUTED`** (red pill + crimson wash + mute icon) vs. **`ON`** (green pill + live speaker icon). |
| **Add Chapter** (`create_chapter`) | `chapter_name` *(optional)* | Drops a Hybrid MP4 chapter marker during recording (OBS 30.2+). Supports `{n}` auto-numbering (e.g., `Highlight {n}`). | Amber **`CH 0`**, **`CH 1`**, **`CH 2`**… live chapter counter pill (resets when recording stops). |
| **Studio Mode** (`toggle_studio_mode`) | — | Toggles OBS Studio Mode preview/program split view. | — |
| **Transition** (`trigger_transition`) | — | Triggers the configured Studio Mode transition (`Cut` / `Fade` / `Stinger`). | — |
| **Screenshot** (`screenshot`) | `scene` *(optional)* | Saves a lossless PNG snapshot of the specified (or current) scene to `~/Pictures/obs_YYYYMMDD_HHMMSS.png`. | — |

---

### Live Tally Sync & Hybrid MP4 Chapter Markers

With **Live OBS Tally Sync** enabled, `ObsTallyMonitor` maintains a persistent background WebSocket v5 subscription to OBS Scenes, Inputs, and Outputs events (`eventSubscriptions: 4 | 8 | 64`):

- **Instant Two-Way Sync:** Clicking Mute, Record, Stream, or switching scenes inside OBS immediately updates the physical LCD tiles on your Ajazz AKP153 deck.
- **Dynamic Audio Inputs:** Adding, renaming, or removing audio sources in OBS automatically updates tracked mute states. Click **Sync OBS** inside any OBS action inspector to populate clickable scene and audio input chips straight from your running OBS session.
- **Hybrid MP4 Chapter Counter:** Pressing an **Add Chapter** key during recording calls `CreateRecordChapter` and increments the amber `CH N` counter right on the key face.

| OBS Live Tally & Chapter Markers (`CH 3`, `REC`, `LIVE`, `ON`) | OBS Audio Source Mute & Synced Inputs (`MUTED` / `ON`) |
| :---: | :---: |
| ![OBS Live Tally & Chapter Markers](screenshots/studio-obs-chapters.png) | ![OBS Audio Source Mute & Synced Inputs](screenshots/studio-obs-mute.png) |

> [!NOTE]
> **Chapter Marker Requirement:** OBS `CreateRecordChapter` requires **OBS Studio 30.2+** with recording format set to **Hybrid MP4** (`Settings → Output → Recording → Recording Format`).

> [!TIP]
> **Smart Speaker Icon Swapping:** Set your OBS **Mute Audio** key's built-in icon to `volume` or `mute` in the Appearance tab — AKP153 Studio automatically swaps between a green active speaker (`ON`) and a red crossed-out speaker (`MUTED`) with a subtle crimson background wash!

---

## Windows Audio Mixer & Soundboard

All Windows Core Audio calls run on a dedicated, single-threaded **STA COM worker** (`akp153-com-audio`) so `comtypes` pointers remain rock-solid with zero apartment threading crashes.

### 1. Audio Output Switcher & Mic Mute (`audio_device`)
- **Cycle All Outputs (`cycle`):** Rotate through every active Windows playback endpoint on each tap, updating **Console**, **Multimedia**, and **Communications** default roles simultaneously via `IPolicyConfig`.
- **Two-Device A/B Toggle (`cycle` with `device_a` + `device_b`):** Pick two specific devices (for example, *Headphones* and *Desk Speakers*) in the inspector to alternate exclusively between them.
- **Direct Switch (`switch`):** Always select one specific playback device.
- **System Mic Mute (`mic_mute`):** Toggle mute on your Windows default recording microphone. Pair with **2-State Toggle Mode** for clear green `Live` vs. red `MUTED` visual feedback.

### 2. Per-App Volume Mixer (`app_volume`)
Control individual Windows application audio sessions independently without touching master volume:
- Click **Refresh Apps** in the inspector to pick from currently active Windows audio sessions (`spotify.exe`, `discord.exe`, `chrome.exe`, games, etc.).
- Supported modes:
  - **`mute`** — Toggle mute on that specific app.
  - **`up` / `down`** — Step that app's volume by a custom `step` percentage (default `10%`).
  - **`set`** — Snap that app directly to a target percentage (`0–100%`).

### 3. Multi-Clip Soundboard (`sound`)
Turn any row of keys into an instant zero-latency soundboard powered by Windows MCI (`winmm.dll`):
- Point each key to a local `.mp3` or `.wav` file and set an individual **Volume (`0–100%`)**.
- **Overlap Mode (`overlap: true`):** Layer multiple sound effects simultaneously (up to 24 concurrent aliases) or set `overlap: false` so pressing a new clip cuts off the previous one.
- **Stop All SFX (`mode: "stop_all"`):** Assign a panic key to instantly silence and close every playing soundboard clip.

---

[← Live Widgets Reference](widgets-reference.md) · [Next: AI Features, AI Studio & Python SDK →](ai-and-python-sdk.md)
