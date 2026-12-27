[← AI & Python SDK](ai-and-python-sdk.md) · **OpenAction & Elgato Plugins** · [Companion & Security](companion-and-security.md) · [Architecture & API](architecture-and-api.md)

# OpenAction & Elgato Stream Deck Plugins

AKP153 Studio includes a native **OpenAction API** and **Elgato Stream Deck SDK (v2 & v3)** plugin host. Install open-source plugins in 1 click from the built-in **OpenAction Marketplace**, import unencrypted `.streamDeckPlugin` / `.openActionPlugin` archives, or import plugins already unpacked on your machine.

---

## Supported Standards & Runtimes

| Capability | Support | Notes |
| :--- | :--- | :--- |
| **OpenAction API** | Full | `CodePaths` target triples (`x86_64-pc-windows-msvc`, `aarch64-apple-darwin`, `x86_64-unknown-linux-gnu`, etc.), `manifest.<os>.json` overrides, `connectOpenActionSocket` Property Inspectors, and `didReceiveDeepLink`. |
| **Elgato Stream Deck SDK v2 & v3** | Keypad Actions | `CodePathWin` / `CodePathMac` / `CodePathLin` / `CodePath`, `@elgato/streamdeck` Node.js plugins, native executables, `connectElgatoStreamDeckSocket` Property Inspectors, and `ApplicationsToMonitor`. |
| **Node.js Plugins** | Auto-detected | Uses system Node.js (`v20+` recommended). Click **Re-detect Node.js** in **Settings → Plugins** after installing Node. |
| **Native Binaries** | Cross-platform | Runs compiled Rust, C++, Go, C#, or Python plugins directly with automatic `chmod +x` on Linux/macOS. |
| **Dynamic SVG & Raster `setImage`** | `resvg-py` + Pillow | Crisp 2× supersampled rendering for `data:image/svg+xml`, raw `<svg>`, PNG, JPEG, WebP, `@2x` retina assets, and `showOk` / `showAlert` overlays. |
| **Rotary Encoders (`Encoder`)** | Not applicable | AKP153 is keypad-only; encoder-only actions are filtered automatically. |

---

## Installing Plugins

Open **Settings → Plugins** in AKP153 Studio to manage the plugin runtime and installed plugins.

### 1. Browse OpenAction Marketplace (Recommended)
1. Click **Browse OpenAction Catalog** to load the official [`OpenActionAPI/plugins`](https://github.com/OpenActionAPI/plugins) registry (220+ open-source plugins).
2. Search by name, author, or keyword (e.g., `counter`, `Discord`, `Spotify`, `HWiNFO`, `OBS`).
3. Click **Install** — AKP153 Studio automatically selects the right release asset for your OS, verifies the GitHub HTTPS source, extracts the plugin safely into `data/plugins/`, and registers its actions.

### 2. Import a `.streamDeckPlugin` / `.openActionPlugin` / `.zip` Archive
Drag and drop any unencrypted `.streamDeckPlugin`, `.openActionPlugin`, or `.zip` package onto **Import `.streamDeckPlugin` / `.openActionPlugin` / `.zip`**.

> [!NOTE]
> **Elgato Marketplace DRM Packages:** Packages downloaded directly from the official Elgato Marketplace web portal are wrapped in Elgato's `ELGATO` binary DRM envelope and can only be unpacked by official Elgato Stream Deck software. If you see a DRM warning during upload, either install the plugin from the **OpenAction Catalog**, grab the unencrypted release from the author's GitHub Releases page, or install it in Stream Deck first and use **Scan Local Plugins**.

### 3. Scan Local Plugins
Click **Scan Local Plugins** to discover already-unpacked `.sdPlugin` folders from:
- **Elgato Stream Deck:** `%APPDATA%\Elgato\StreamDeck\Plugins` (Windows) · `~/Library/Application Support/com.elgato.StreamDeck/Plugins` (macOS)
- **Stream Dock AJAZZ:** `%APPDATA%\HotSpot\StreamDock\plugins` & `Program Files\Stream Dock AJAZZ Global\plugins`
- **OpenDeck / OpenAction:** `%APPDATA%\opendeck\plugins` · `~/Library/Application Support/opendeck/plugins` · `~/.config/opendeck/plugins`

Click **Import** next to any discovered plugin to copy it into `data/plugins/`.

---

## Placing & Configuring Plugin Actions

1. Open the **Action Library** drawer on the left — every enabled plugin's actions appear automatically under **`PLUGIN · <Category>`** with their own icons.
2. Drag any action onto a deck key (or select a key and choose **Action Type → Elgato Plugin Action** in the right-hand Slot Inspector).
3. Configure the action using its embedded **Property Inspector** (supports both `connectOpenActionSocket` and `connectElgatoStreamDeckSocket`).
   - Click **Reload** to refresh the Property Inspector iframe.
   - Toggle **JSON** to inspect or edit raw action settings directly (useful for plugins without an HTML Property Inspector).
   - Toggle **Let plugin control key icon & title** off if you want to override the tile's visuals with AKP153 Studio's Tile Designer.

---

## Managing Running Plugins & Logs

- **Lazy Launch by Default:** Plugins stay idle until placed on an active page/folder or opened in the Property Inspector. Enable **Start on launch** per plugin if a plugin needs to run continuously in the background.
- **Process Supervision:** Each plugin runs in an isolated subprocess with crash-loop protection (halts after 3 unexpected exits within 60 seconds and surfaces the error on its card).
- **Live Logs:** Click **Logs** on any plugin card in **Settings → Plugins** to inspect captured `stdout`, `stderr`, system lifecycle messages, and `logMessage` events.

---

## Security & Isolation

- **Loopback-Only WebSocket Host:** The plugin WebSocket server binds strictly to `127.0.0.1` (and `::1` on the same ephemeral port for `ws://localhost:<port>` compatibility) — never `0.0.0.0`, even when LAN Companion Mode is enabled.
- **Localhost-Only Management:** All `/api/plugins/*` and `/plugins/*` routes return `403 Forbidden` over LAN, and `ws_port` is redacted to `0` in LAN state payloads. Your phone/tablet Touch Deck can still view live rendered plugin tiles and trigger placed plugin keys safely.
- **Isolated Global Settings:** Plugin global settings (`setGlobalSettings`) are persisted in `data/plugin_global_settings.json` rather than `data/config.json`, so OAuth tokens or plugin API keys are never included in Studio JSON config exports.
- **Archive & Download Hardening:** Package extraction enforces Zip-Slip path containment, 100 MB per-file limits, and 250 MB total uncompressed zip-bomb guards. OpenAction catalog installs only allow HTTPS downloads from verified GitHub hosts.
- **Trust Notice:** Like official Stream Deck and OpenDeck software, plugins execute local Node.js or native code with your user account's permissions. Only install plugins from authors you trust.

---

[← AI Features, AI Studio & Python SDK](ai-and-python-sdk.md) · [Next: Companion & Security →](companion-and-security.md)

## Checking for updates

Open **Settings > Plugins > Installed Plugins**. Choose **Check for update** on a plugin to download and inspect the OpenAction archive. The check does not run the downloaded plugin. For older installations Studio looks for a matching plugin UUID or folder name in the catalog. If no entry matches, check the original publisher.

Review the version and source before choosing **Install**. Plugins can run code with your account's permissions. Studio downloads the archive again and compares its SHA-256 digest with the preview. This detects a changed download. It does not authenticate the publisher. A different plugin UUID, unsupported entry point, non-numeric version or downgrade prevents the update. Stable versions can have one to four numeric components.

Studio stages the new files, stops a running plugin, swaps the directories and reloads the manifest. A failed file swap or manifest load triggers a rollback. A previously running plugin is restarted. Studio keeps enabled and auto-start preferences, global settings and key mappings. Back up any files you edited inside the plugin directory before updating. Check the plugin log after installation for runtime errors.
