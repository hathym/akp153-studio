[← Documentation Home](README.md) · **Getting Started** · [Workspace & Deck](workspace-and-deck.md) · [Actions](actions-reference.md) · [Widgets](widgets-reference.md)

# Getting Started & Hardware Setup

Close the vendor application so Studio can open the deck. You can also try the editor without a USB device.

## Install a packaged build

[Download the latest release](https://github.com/hathym/akp153-studio/releases/latest). These builds include Python.

- **Windows x64**. Run the `.exe` file.
- **Linux x64**. [Install the udev rules](../README.md#linux-install--run) and reconnect the deck. Make the AppImage executable in file properties, or extract the archive and run `./AKP153Studio`.
- **macOS on Apple Silicon**. Open the disk image and drag Studio to Applications. Allow Input Monitoring for deck input and Accessibility for keyboard actions if prompted. On Intel Macs, [run from source](../README.md#macos-install--run).

## First launch in 1.5.0

1. Connect the deck and click **Rescan**, or continue without one.
2. Try **Record**, **Mute** and **Score**. These keys only change the preview.
3. Keep your layout or choose a starter to create and activate a new profile. Select **Open Studio**.

You can skip setup. Existing installations go straight to the editor. To reopen the wizard, go to **Settings > General > Setup, diagnostics and Studio updates** and select **Run setup**.

The same panel shows USB troubleshooting steps, OBS status, plugin errors, Node.js availability and LAN settings. **Export diagnostic summary** saves a local JSON file with versions, status and counts. It excludes raw logs, serial numbers, paths, profiles and credentials. Review it before sharing.

Choose **Check now** to check GitHub for a stable release. Daily checks are off by default and run while the editor is open if enabled. Studio links to the release so you can download and install it yourself.

## Try a layout

Go to **Profiles > Community**, choose a layout and select **Add to My Profiles**. In **My Profiles**, choose **Use**. The gallery works offline. For a first automation, add [Score counter](workflows.md#try-a-counter) from the Action Library.

## Source prerequisites

- Windows 10 or 11, Linux or macOS
- Python 3.11 or newer and Git
- Node.js 22 or newer for frontend development and tests. The repository includes compiled assets in `static/`. Some JavaScript plugins also require Node.js.

## Supported Hardware

AKP153 Studio communicates directly with the deck over pure-Python USB HID — Windows `hid.dll` / `setupapi.dll`, Linux `/dev/hidraw*`, and macOS `IOKit.framework` (Usage Page `0xFFA0`, Usage `0x0001`) — without requiring Zadig, WinUSB, or third-party C extensions.

| Vendor ID (`VID`) | Product ID (`PID`) | Device Model | Protocol | Tile Resolution | Key Release Support |
| :---: | :---: | :--- | :---: | :--- | :---: |
| `0x0300` | `0x3010` | **Ajazz AKP153E (rev. 2)** | v3 | 95×95 keys · 82×82 side LCDs | Yes |
| `0x0300` | `0x3011` | **Ajazz AKP153R (rev. 2)** | v3 | 95×95 keys · 82×82 side LCDs | Yes |
| `0x0300` | `0x1010` | **Ajazz AKP153E** | v1 | 85×85 all slots | Press only |
| `0x0300` | `0x1020` | **Ajazz AKP153R** | v1 | 85×85 all slots | Press only |
| `0x5548` | `0x6674` | **Ajazz AKP153** | v1 | 85×85 all slots | Press only |
| `0x5548` | `0x6670` | **Mirabox HSV293S** | v1 | 85×85 all slots | Press only |
| `0x6603` | `0x1014` | **Mirabox HSV293SV3** | v3 | 95×95 keys · 82×82 side LCDs | Yes |
| `0x6603` | `0x1005` | **Mirabox HSV293SV3** | v3 | 95×95 keys · 82×82 side LCDs | Yes |

> [!IMPORTANT]
> **Close the official *Stream Dock AJAZZ* application before starting AKP153 Studio.**
> Windows HID handles cannot be shared cleanly with the vendor app; if it is still running in the background or system tray, AKP153 Studio will display a connection warning until the official app is exited.

> [!NOTE]
> **Protocol v3 vs. Protocol v1:** Protocol v3 devices report both *key press* and *key release* hardware events, enabling **Push-to-Talk (Hold Hotkeys)** and hardware **Long-Press** detection (including hold-to-reset on Stopwatch, Countdown, and Note Counter widgets). Protocol v1 devices support full display rendering, brightness, sleep, and single-press actions.

---

## Run from source

```sh
git clone https://github.com/hathym/akp153-studio.git
cd akp153-studio
```

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

### Linux and macOS

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
```

Studio starts a local server at `http://127.0.0.1:8765` and looks for a deck every two seconds. Use `run.py --browser` with the same Python executable to open the browser interface.

![AKP153 Studio — Main Workspace](screenshots/studio-main.png)

---

## Command-Line Flags & Environment Variables

Run `python run.py` with optional flags to customize binding, tray, and browser behavior:

```powershell
python run.py --port 8765 --no-browser --no-tray --lan
```

| Flag | Default | Description |
| :--- | :--- | :--- |
| `--host <ip>` | `127.0.0.1` *(or `0.0.0.0` if LAN enabled)* | Override the network bind address. |
| `--port <num>` | `8765` | HTTP/WebSocket port for Studio and Companion UI. |
| `--lan` | `False` | Bind to `0.0.0.0` so phones/tablets on the same Wi-Fi can connect to Touch Deck Companion mode. |
| `--browser` | `False` | Open Studio in your default web browser instead of the native desktop window. |
| `--no-browser` | `False` | Do not automatically launch a browser tab or window on startup. |
| `--tray` | `True` | Show the system tray / menu bar quick-control icon. |
| `--no-tray` | `False` | Disable the system tray icon (useful for headless/scripted runs). |

### Environment Variables

| Variable | Description |
| :--- | :--- |
| `AKP153_DATA_DIR` | Override the writable data directory (`config.json`, `icons/`, `icon_packs/`). Defaults to `<repo>/data` in source checkouts, or `%APPDATA%\AKP153Studio` (Windows), `~/Library/Application Support/AKP153Studio` (macOS), and `~/.config/akp153-studio` (Linux) in packaged builds. Create a `data/` folder or `portable.flag` beside the executable or `.AppImage` to use portable mode. |

---

## System Tray & Auto-Start

AKP153 Studio places a lightweight tray icon in your system notification area (Windows tray, Linux X11 tray, or macOS menu bar in `--browser` mode) so you can keep the deck engine running cleanly in the background:

- **Open AKP153 Studio** *(default click)* — Opens or focuses the Studio UI.
- **Open in Default Browser** — Opens the active Studio URL in your browser.
- **Toggle Deck Sleep** — Immediately sleeps or wakes the physical deck display.
- **Quit** — Gracefully stops the HID driver, OBS tally monitor, and server.

### Start on Login

Open **Settings → General** and enable **"Start AKP153 Studio on login"**. Studio creates a per-user startup entry automatically — no administrator privileges required:
- **Windows:** `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` (`AKP153Studio`)
- **Linux:** `~/.config/autostart/akp153-studio.desktop` (resolves to the outer `.AppImage` when run as an AppImage)
- **macOS:** `~/Library/LaunchAgents/com.akp153studio.app.plist`

---

## Multi-Device Detection & Switching

If you have more than one Ajazz AKP153 or Mirabox deck connected over USB:

1. Click the **hardware status pill** in the top-left header (e.g., `Ajazz AKP153E (rev. 2) · SN ...`).
2. View all enumerated HID devices along with their serial numbers and protocol versions.
3. Click any device to switch immediately. AKP153 Studio remembers your `preferred_device_serial` in `data/config.json`.

---

## First-Run Starter Layout

On first launch, AKP153 Studio generates a ready-to-use **Main Studio** profile with two pages so your deck works out of the box:

- **Page 1 (`Home`):** Media transport (`Prev`, `Play`, `Next`, 2-state `Mute`, `Vol -`, `Vol +`), sample `Python` script, `Calc`, `Snip` (`Win+Shift+S`), `GitHub`, deck `Dim -` / `Bright +` / `Sleep`, Windows `Terminal`, `Page 2` button, and three live side widgets (`TIME`, `CPU`, `RAM`).
- **Page 2 (`Automation`):** `Back` to Page 1, PowerShell `My IP` script, Unicode `Type` snippet, `GitHub Zen API` webhook, 2-step `Multi` sequence, and side widgets (`DATE` calendar card, `DOWN` network speed, `DISK` usage).

> [!TIP]
> Want to switch themes or back up your configuration right away? Open **Settings → Appearance** to pick between **Dark (Ink)**, **Light (Milk)**, and **System**, choose your MercuryUI accent material, or export/import `akp153-studio-config.json`.

![Settings — Appearance & Backup](screenshots/studio-settings-appearance.png)

---

[← Documentation Home](README.md) · [Next: Workspace, Tile Designer & Profiles →](workspace-and-deck.md)
