[← AI & Python SDK](ai-and-python-sdk.md) · **Companion & Security** · [Architecture & API](architecture-and-api.md)

# Wireless Touch Deck Companion & Security Model

Turn any smartphone or tablet on your local Wi-Fi into a responsive, full-screen **AKP153 Touch Deck** — secured by a per-installation pairing token and strict localhost-only administrative boundaries.

---

## Wireless Phone / Tablet Touch Deck

![AKP153 Wireless Touch Deck Companion View](screenshots/studio-companion-touch-deck.png)

### How to Set Up LAN Companion Mode

1. Open **Settings → Integrations** in AKP153 Studio.
2. Enable **"Bind on LAN (`0.0.0.0`) for phones/tablets on same Wi-Fi"**.
3. Restart AKP153 Studio (or launch directly with `python run.py --lan`).
4. Scan the auto-generated **QR Code** with your phone or tablet camera (or copy the pairing URL).

![Settings — Wireless Companion QR Code & LAN Access](screenshots/studio-settings-integrations.png)

> [!TIP]
> **Desktop Touch Deck Preview:** You can also open the clean Touch Deck view directly on your PC anytime by clicking the **smartphone icon** in the top header bar (or visiting `http://127.0.0.1:8765/?companion=1`). Click **Studio** in the top-right to return to the full editor.

### Touch Deck Capabilities
- **Real-Time Live Mirror:** Displays the exact same 6×3 rendered tiles, live widgets, OBS tallies, and pressed states over WebSocket (`/ws`).
- **Tap & Long-Press Support:** Supports short taps, custom Long-Press secondary actions, and hold-to-reset on Stopwatch, Countdown, and Note Counter widgets.
- **Full Navigation:** Switch **Profiles**, tap **Page** tabs, dive into **Nested Sub-Folders** (with a one-tap `Back` button), toggle **Deck Sleep / Wake**, and switch **Light / Dark** themes.

> [!NOTE]
> If your phone cannot reach the pairing URL on your local Wi-Fi, allow incoming TCP traffic on port **`8765`** (or your custom `--port`) in **Windows Defender Firewall** for your **Private** network profile.

---

### Live Deck and the companion

Temporary alerts and Canvas are local to Studio and the USB deck. During a temporary display, the companion may show the previous profile or empty previews. Normal slot triggers are suppressed until the display closes. Answer in the local inbox or on the hardware.

Live Deck’s inbox, controls and configuration are local-only. A local MCP client and a local webhook sender use separate bearer tokens. They survive a Studio restart and can be rotated or revoked in **Settings → Live Deck**. Studio keeps only token verifiers in its private Live Deck settings file. Config exports and LAN companion responses omit Live Deck credentials. [Review permissions and retention](live-deck.md#connections).

## Security Architecture & Threat Model

Because AKP153 Studio can execute shell commands, Python scripts, keyboard input, and LLM requests on your Windows PC, it enforces a strict **defense-in-depth** boundary between `localhost` administration and `LAN` Touch Deck operation.

```mermaid
flowchart LR
    LOCAL["Local PC Browser<br/>(127.0.0.1 / ::1)"] -->|"Full Admin Access"| MW["LanSecurityMiddleware"]
    PHONE["Phone / Tablet on Wi-Fi<br/>(LAN IP)"] -->|"Requires x-companion-token<br/>or ?token=..."| MW
    MW -->|"Allowed: 9 Touch Deck<br/>Routes + /ws + Assets"| TOUCH["Read State & Previews<br/>Trigger Existing Keys<br/>Switch Profile / Page / Folder<br/>Sleep & Brightness"]
    MW -. "403 Forbidden<br/>(Localhost Only)" .-> ADMIN["Slot & Script Editing<br/>AI / LLM Endpoints<br/>File & Pack Uploads<br/>Settings & Config Import/Export"]
```

### 1. Localhost-Only by Default
- Out of the box, `run.py` binds exclusively to **`127.0.0.1`** (`lan_access: false`), making AKP153 Studio unreachable from the network until you explicitly opt in.

### 2. Per-Installation Pairing Token
- On first run, `models.py` generates a cryptographically random 18-byte URL-safe `companion_token` (`secrets.token_urlsafe(18)`).
- Every non-localhost HTTP API call and WebSocket connection must present this token via the `x-companion-token` header or `?token=` query parameter (automatically embedded in the Settings QR code), verified with constant-time `hmac.compare_digest()`.
- Missing or invalid tokens are rejected immediately with **HTTP `403`** or **WebSocket close code `4403`**.

### 3. Strict LAN Route Allow-List
Even with a valid pairing token, LAN clients are **only** permitted to call these 9 safe Touch Deck endpoints (plus static frontend/icon assets and `/ws`):

| Method | Allowed LAN Route | Purpose |
| :---: | :--- | :--- |
| `GET` | `/api/state` | Read current deck layout, previews, and status (with secrets redacted) |
| `POST` | `/api/slots/{key}/trigger` | Trigger an already-configured key (short or long press) |
| `POST` | `/api/profiles/{pid}/activate` | Switch active profile |
| `POST` | `/api/pages/{idx}/activate` | Switch active page |
| `POST` | `/api/folder/enter/{key}` | Enter a Sub-Folder |
| `POST` | `/api/folder/exit` | Exit current Sub-Folder |
| `POST` | `/api/folder/depth/{depth}` | Jump to breadcrumb folder depth |
| `POST` | `/api/sleep` | Toggle hardware sleep / wake |
| `POST` | `/api/brightness` | Adjust hardware backlight brightness |

> [!IMPORTANT]
> **All administrative routes return `403 Forbidden` from non-localhost IPs**, including:
> - Editing, swapping, or deleting slots (`PUT/DELETE /api/slots/*`, `POST /api/slots/swap`) — prevents remote script or shell injection.
> - Modifying profiles, pages, or Studio settings (`POST/PATCH/DELETE /api/profiles/*`, `/api/pages/*`, `/api/settings`).
> - Calling AI/LLM generation endpoints (`/api/llm/*`).
> - Managing, installing, or accessing OpenAction / Elgato plugins (`/api/plugins/*`, `/plugins/*`).
> - Uploading icons or icon packs (`/api/icons/upload`, `/api/icon-packs/import`).
> - Exporting or importing configuration JSON (`/api/config/export`, `/api/config/import`).

### 4. Automatic Secret Redaction
`redact_config_secrets()` automatically strips sensitive credentials (`llm.api_key`, `obs.password`, and `companion_token`):
- From every `/api/state` HTTP response and `/ws` WebSocket broadcast sent to non-localhost clients.
- From **Export JSON** downloads (`/api/config/export`) by default so you can share your deck profiles safely. *(From localhost only, pass `?include_secrets=1` if you explicitly want an unredacted private backup.)*
- `data/config.json`, `data/icons/`, and `data/icon_packs/` are all `.gitignore`d so personal credentials never enter Git history.

### 5. Upload, Icon Pack & Plugin Hardening
- **Custom Icons:** Strict image extension allow-list (`.png`, `.jpg`, `.jpeg`, `.webp`, `.gif`, `.bmp`), sanitized filenames, and a **10 MB** upload cap.
- **`.sdIconPack` / `.zip` Archives:** **50 MB** upload limit, **20 MB** per-file limit, **100 MB** total uncompressed zip-bomb guard, and canonical `Path.resolve().relative_to()` **Zip-Slip** path traversal protection on both extraction and serving.
- **OpenAction & Elgato Plugins:**
  - The plugin WebSocket server binds strictly to loopback (`127.0.0.1` / `::1`) on an ephemeral port, and `plugins_state.runtime.ws_port` is redacted to `0` for non-localhost LAN clients.
  - `.streamDeckPlugin` / `.openActionPlugin` / `.zip` extraction enforces **100 MB** per-file limits, **250 MB** uncompressed zip-bomb guards, and Zip-Slip path containment.
  - Built-in OpenAction Marketplace installs only allow HTTPS downloads from verified GitHub hosts for IDs present in the official `OpenActionAPI/plugins` catalog.
  - Plugin global settings are persisted separately in `data/plugin_global_settings.json` so plugin tokens/credentials are never leaked in `config.json` exports.

---

[← AI Features, AI Studio & Python SDK](ai-and-python-sdk.md) · [Next: Architecture, API & Troubleshooting →](architecture-and-api.md)
