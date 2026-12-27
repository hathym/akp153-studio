[← Getting Started](getting-started.md) · **Workspace & Deck** · [Actions](actions-reference.md) · [Widgets](widgets-reference.md) · [OBS & Audio](obs-and-audio.md)

# Studio Workspace, Tile Designer & Profiles

AKP153 Studio is designed around a live, tactile mirror of your physical macro deck. Every edit you make in the Slot Inspector renders in real time at 2× supersampling and pushes directly to your Ajazz AKP153 hardware over USB HID.

---

## Workspace Anatomy

![AKP153 Studio Main Workspace](screenshots/studio-main.png)

1. **Top Header Bar:**
   - **Hardware Status & Multi-Device Switcher:** Shows WebSocket/USB status, model name, serial number, and a popover to switch between multiple connected decks.
   - **Profile Dropdown & Manager:** Quickly switch profiles or open **Profiles & Templates**.
   - **Action Library & AI Studio:** Open the draggable preset library or launch the AI generators.
   - **Controls:** Undo (`Ctrl+Z`), Redo (`Ctrl+Y`), Live Hardware Brightness popover (`0–100%` slider + `20% / 50% / 80% / 100%` presets), Sleep/Wake toggle, Open in Browser, Wireless Touch Deck mode, Command Palette (`Ctrl+K`), Light/Dark theme toggle, and Settings.
2. **Pages Bar:** Switch between pages in the active profile, add new pages (`+ Page`), rename, or delete pages.
3. **Interactive Hardware Deck:**
   - **15 Tactile LCD Keys (`R0C0`–`R2C4`):** 95×95 px logical keys (slots `0–4`, `6–10`, `12–16`).
   - **3 Side Display Tiles (`S1`–`S3`):** 82×82 px right-hand LCD info tiles (slots `5`, `11`, `17`), ideal for always-visible clocks, gauges, and status widgets.
   - **Live Press Feedback:** Pressing a physical key illuminates the corresponding tile in the web UI immediately.
4. **Live Activity & Python Output Console:** Real-time execution log displaying triggered actions, Python `print()` stdout/stderr, HTTP responses, OBS tally events, and errors (retains the latest 150 entries).
5. **Slot Inspector (Right Panel):** Three tabs — **Action**, **Appearance**, and **Toggle & Hold** — plus a live tile preview, **Test Run**, and **Clear** buttons.

### Direct Deck Interactions

| Interaction | Behavior |
| :--- | :--- |
| **Click a key** | Select the slot in the Slot Inspector. |
| **Double-click a key** | Test-run the key action (or enter the folder if it is a Sub-Folder slot). |
| **Drag key → key** | Swap the two slots. |
| **Hold `Ctrl` or `Alt` + Drag** | Duplicate the dragged key onto the target slot. |
| **Right-click a key** | Open the context menu: *Open Folder*, *Test Run*, *Test Long-Press*, *Copy Slot*, *Paste Slot*, *Duplicate to Empty Slot*, or *Clear Slot*. |

---

## Find keys

Click the magnifying glass in the toolbar, choose **Find keys** from the command palette or press **Ctrl+Shift+F** (**Cmd+Shift+F** on macOS) outside a text field.

- Search for words in any order. For example, `audio mic` matches a key titled Mic inside an Audio folder. Studio also searches subtitles, enabled alternate titles, action names, shortcuts, profiles and page names.
- Choose **Current profile only** to narrow the results. Use the feature menu to show **Shortcuts**, **Long press**, **Two-state** or **Folders**.
- Check the path and key position before selecting a result. Press **Enter** in the search field to open the first match. Press **Escape** to cancel.

Opening a result changes the live deck's profile, page and folder, then selects the key in the inspector. It does not press the key. Choosing a folder key selects the folder itself for editing. Searching stays local and excludes action parameters such as scripts and webhook URLs.

## Bulk edit

Choose **Bulk edit** in the pages bar to update several configured keys on the current page or folder in one save.

- Click keys in the 6×3 grid (or use **Select all** / **Clear selection**) to choose which slots to change.
- Check only the style fields you want to overwrite: **Background**, **Gradient end**, **Text**, **Accent**, or **Border** (`Keep existing`, `Show`, `Hide`). Unchecked fields stay untouched on every key.
- Optionally pick a key under **Primary action** to copy its primary action onto the selected keys. Folders and the source key are automatically excluded, plugin contexts get fresh IDs, and existing long-press actions, alternate toggle states, and global shortcuts remain unchanged.

## Action Library & Light (Milk) Theme

Click **Library** in the top bar to slide open the searchable **Action Library Drawer**, containing 27 ready-to-use preset cards organized into **AI**, **Widgets**, **Audio & Media**, **OBS Studio**, and **Deck & System**.

- **Drag any card** directly onto any of the 18 deck slots to apply it immediately.
- **Click any card** to apply it to the currently selected slot.
- Switch effortlessly between **Dark (Ink)** and **Light (Milk)** themes using the sun/moon toggle in the header.

![Light (Milk) Theme & Draggable Action Library](screenshots/studio-light-library.png)

---

## Tile Appearance Designer

Select any key and open the **Appearance** tab in the Slot Inspector to customize every pixel of the LCD tile.

![Tile Appearance Designer](screenshots/studio-appearance-designer.png)

### Typography & Layout
- **Title & Subtitle:** Up to 20 characters each, auto-scaled for readability on 95×95 and 82×82 LCD screens.
- **Show Label Toggle:** Hide text entirely for clean icon-only or full-bleed image keys.
- **Font Size:** `SM` (0.84×), `MD` (1.0×), or `LG` (1.18×).
- **Text Position:** Align label to `Top`, `Mid`, or `Bot` (automatically adds a dark readability scrim when overlaid on custom images).
- **Vector Icon Scale:** Adjust icon/emoji size from `60%` to `140%`.

### Theme Presets & Color Wells
Choose from **10 curated 1-click theme presets** or dial in exact hex values for **Top BG**, **Bottom** (vertical gradient), **Accent**, and **Text**, plus toggle the **Accent Frame Border**:

| Preset | Accent | Preset | Accent |
| :--- | :---: | :--- | :---: |
| **Mercury Tangerine** | `#FF784F` | **Mercury Bubblegum** | `#FFC9D8` |
| **Mercury Butter** | `#FFE58F` | **Midnight Cyan** | `#38BDF8` |
| **Mercury Pistachio** | `#E5F5BC` | **Emerald Pulse** | `#22C55E` |
| **Mercury Periwinkle** | `#B8B8FF` | **Crimson Spark** | `#F43F5E` |
| **Mercury Sky** | `#AFE4FF` | **Stealth Ink** | `#FAF9F6` |

### Custom Images, Interactive Cropper & Animated GIFs
- **PNG / JPG / WebP / BMP:** Uploading a static image opens the **Interactive 1:1 Image Crop Dialog** where you can drag to pan and zoom (`1.0×`–`3.0×`), then export a crisp 256×256 PNG to `data/icons/`.
- **Animated GIF Keys:** Upload any `.gif` (up to 10 MB) to animate a key directly on the physical LCD. AKP153 Studio caches up to 32 frames and runs a lightweight 4 FPS animation loop **only** while an animated GIF or Audio Spectrum widget is visible on the active page.

### Color Emojis
Pick from **24 quick emojis** or paste any Unicode emoji to render crisp Windows color emoji (`Segoe UI Emoji`) directly onto the physical LCD.

### Icon Packs (`.sdIconPack` / `.zip`)
AKP153 Studio supports standard Stream Dock / Elgato `.sdIconPack` archives:
- **Auto-Discovery:** Automatically scans `data/icon_packs/` as well as existing *Stream Dock AJAZZ Global* installation folders if present on Windows.
- **1-Click Import:** Click **Import Pack** to upload any `.sdIconPack` or `.zip` (up to 50 MB), with built-in Zip-Slip and zip-bomb protection.

### 33 Built-in Vector Icons
Filterable by name in the inspector, rendered at 2× supersampling in your chosen accent color:

`none`, `python`, `terminal`, `play`, `pause`, `next`, `prev`, `volume`, `mute`, `music`, `globe`, `folder`, `back`, `arrow-left`, `arrow-right`, `bolt`, `keyboard`, `app`, `webhook`, `sun`, `moon`, `power`, `clock`, `cpu`, `ram`, `network`, `disk`, `calc`, `layers`, `star`, `check`, `bell`, `bookmark`.

---

## 2-State Toggle Mode & Long-Press

Open the **Toggle & Hold** tab in the Slot Inspector to give any key stateful visual feedback or dual-trigger capability.

![2-State Toggle Mode & Long-Press Configuration](screenshots/studio-toggle-hold.png)

### 2-State Toggle Mode
When enabled, each tap flips the slot between its **Default (OFF)** state and **Active (ON)** state:
- **Custom ON Appearance:** Configure distinct `ON Title`, `ON Subtitle`, `ON Top / Bottom / Accent / Text` colors, and `ON Icon`. A crisp status dot also appears in the top-right corner of the tile while active.
- **Optional Secondary Action:** Leave Secondary Action as `None` to re-run the primary action on both presses (ideal for toggles like System Mute or Mic Mute), or choose a separate action to run specifically when turning ON.
- **Python Script Awareness:** Inline Python scripts receive the boolean `toggled` global so one script can branch cleanly on ON vs. OFF state.

### Long-Press Secondary Action
Enable **Long-Press** to assign a second action when a physical key (or Touch Deck tile) is held down:
- **Configurable Hold Threshold:** `250 ms` to `3000 ms` (default `500 ms`).
- **Visual Cue:** A subtle dot renders in the bottom-right corner of any key with Long-Press enabled.
- **Interactive Widget Reset:** Even without configuring a custom Long-Press action, holding down a **Stopwatch**, **Countdown**, or **Note Counter** widget resets it cleanly on protocol v3 decks and Touch Deck.

> [!TIP]
> Right-click any Long-Press key in the Studio UI and click **Test Long-Press** to test the held action from your mouse without touching the physical deck.

---

## Profiles, Auto-Switching & Starter Templates

Click **Profiles** in the top bar to manage multi-app workflows, clone any existing layout with **Duplicate** (creates a fresh independent copy with automatic `(copy)` naming), or import/export `.akp153profile` packages.

| My Profiles & Inline Auto-Switch Editing | 1-Click Starter Templates |
| :---: | :---: |
| ![Profiles Manager](screenshots/studio-profiles.png) | ![Starter Templates](screenshots/studio-templates.png) |

### Foreground App Auto-Switching
1. Click any profile's **Auto-Switch App** cell and type a Windows process name (e.g., `code.exe`, `obs64.exe`, `blender.exe`, `chrome.exe`).
2. Ensure **Auto-switch profiles when matching Windows app is focused** is enabled in **Settings → General**.
3. Whenever you focus that application, AKP153 Studio automatically loads its profile onto your physical deck.
4. **Manual Override Grace Period:** Manually picking a profile in the UI pauses auto-switching for **8 seconds** so it never fights your selection while you edit.

### 5 Built-in Starter Templates
Create a fully populated 18-key profile in one click from the **Starter Templates** tab:

| Template | Auto-Match | Included Keys & Widgets |
| :--- | :--- | :--- |
| **Windows Control** | *(Manual)* | Show Desktop, Calc, Task Manager, Snip, Switch Display, Audio Output Switcher, 2-State Mic Mute, Lock PC, Close App, Notifications, Volume, Explorer, Sleep + Calendar, Weather, Clock. |
| **Media & Audio Console** | *(Manual)* | Playback transport (`Prev`/`Play`/`Next`/`Stop`), Stop All Soundboard, Volume, Speaker Switcher, Mic Mute + Live Audio Spectrum, Clock, Page Indicator. |
| **OBS Streaming Studio** | `obs64.exe` | 2-State Record & Stream, Virtual Cam, Studio Mode, Transition Cut, 3 Scene Switchers, OBS Mic & Desktop Mute, Chapter Marker, Screenshot + On-Air Stopwatch, CPU, GPU. |
| **Information Kanban** | *(Manual)* | Complete 18-widget dashboard: Calendar, Weather, UTC/NYC/Tokyo World Clocks, Local Clock, CPU, RAM, GPU, Disk, Battery, Down/Up Speed, Stopwatch, 25m Pomodoro Countdown, Task Counter, Audio Spectrum, Page Indicator. |
| **Developer Productivity** | `code.exe` | Windows Terminal, VS Code Palette (`Ctrl+Shift+P`), Toggle Terminal (``Ctrl+` ``), `git status -sb`, Python Info script, GitHub, Zen API webhook, Bug Counter + 25m Pomodoro, CPU, RAM. |

---

## Pages & Nested Sub-Folders

- **Unlimited Pages per Profile:** Use the Pages Bar above the deck to organize tasks into tabs (`Home`, `Automation`, `Editing`, etc.) and jump between them via **Page Navigation** keys.
- **Unlimited Nested Sub-Folders:** Assign the **Open Sub-Folder** (`folder`) action to any key to create a full 18-slot sub-deck inside it.
  - Opening a new folder for the first time automatically seeds an **Exit Folder (Back)** key in slot `0` (`R0·C0`).
  - Use the **interactive breadcrumb bar** above the deck to jump back to any ancestor depth in one click.
  - Folder keys show a subtle folder-tab badge in the top-right corner of the LCD tile.

---

## Deck Wallpaper & Sleep Screensaver

Configure full-deck artwork in **Settings → General**:
- **Deck Wallpaper:** Upload any image and AKP153 Studio automatically center-crops and slices it across the 6×3 grid, showing seamless wallpaper segments on every **empty** key slot.
- **Sleep Screensaver:** Upload a sleep graphic so putting the deck to sleep (manually or via **Idle Auto-Sleep** after `1–240` minutes) displays a dimmed (`25%` brightness) full-deck screensaver instead of turning the screen black. Pressing any key wakes the deck immediately.

---

## Quick Command Palette & Keyboard Shortcuts

Press **`Ctrl+K`** anywhere in AKP153 Studio (or click the **⌘** button in the top bar) to open the **Command Palette** for instant keyboard-first navigation across profiles, pages, theme switching, sleep/wake, settings, and testing the selected key.

![Quick Command Palette](screenshots/studio-command-palette.png)

### Complete Keyboard Shortcuts

| Shortcut | Action |
| :--- | :--- |
| `Ctrl + K` | Open / close Quick Command Palette |
| `↑` `↓` `←` `→` | Move selection around the 6×3 hardware deck grid |
| `Enter` | Test-run the selected key (or enter it if it is a Sub-Folder) |
| `Delete` | Clear the selected slot |
| `Ctrl + C` | Copy the selected slot to the cross-page Studio clipboard |
| `Ctrl + V` | Paste the copied slot onto the selected key (works across pages and profiles!) |
| `Ctrl + Shift + F` | Find keys across profiles, pages and folders |
| `Ctrl + Z` | Undo the last deck / profile / page change (up to 30 snapshots) |
| `Ctrl + Y` or `Ctrl + Shift + Z` | Redo an undone change |
| `Ctrl` / `Alt` + Drag key | Duplicate a key instead of swapping |

---

## MercuryUI Appearance & JSON Backup

Open **Settings → Appearance** to personalize the Studio interface and back up your entire deck setup:

![Settings — Appearance & Backup](screenshots/studio-settings-appearance.png)

- **Theme Polarity:** `Dark (Ink)`, `Light (Milk)`, or `System`.
- **Accent Material:** Choose from MercuryUI's tactile accent color swatches.
- **Expression Level:** `Essential`, `Expressive`, or `Experimental` UI motion & surface feel.
- **Tactile Web Audio Micro-Sounds:** Toggle subtle acoustic UI feedback clicks.
### Local backups

- **Configuration Backup (JSON)** in **Settings > Appearance** exports profiles and settings. The export clears the AI API key, OBS password and companion token. Review scripts, webhook headers and plugin settings for private information before sharing. Import replaces the configuration after validation.
- **Local recovery** keeps the previous five changed configurations in the `backups` folder beside `config.json`. These copies include credentials. Choose a timestamp in **Settings > Appearance** to restore a copy. Studio saves the current configuration first. Uploaded assets and installed plugins are separate from configuration backups.
- **Startup recovery** preserves invalid files as `config-invalid-<timestamp>.json` and restores the newest usable copy. If none is available, Studio loads defaults and displays a recovery notice.
- **Unsaved keys** show a Retry or Discard prompt. If the deck switched automatically, return to the original profile, page and folder before retrying.

---

[← Getting Started](getting-started.md) · [Next: Actions Reference (29 Types) →](actions-reference.md)

## Weekly switches and shared values

Open **Profiles > Automation** to add a switch, pause a schedule or edit a variable. Studio uses the host computer's local clock. A scheduled switch pauses foreground app switching for one minute. [See the workflow examples](workflows.md).

## Global shortcuts

In the key inspector, expand **Global shortcut**. On Windows choose a combination to trigger the key while its page or folder is visible, including when Studio is minimized. Choose **Unassigned** to release it. Duplicate assignments on the same page are rejected. If another application owns the combination, Studio reports it in the activity log. Copying a key clears the copy's binding.

On Linux, assign the displayed command to a custom keyboard shortcut in desktop settings. On macOS, paste it into a Run Shell Script action in Shortcuts and assign a keyboard shortcut. These commands trigger the current occupant of that position. Studio must be running on the same computer.

## Sharing one profile

In **Profiles**, choose **Export** beside a profile to save a `.akp153profile` file. The 32 MiB limit includes encoded icons. Packages include pages, folders, both visual states, embedded raster icons and plugin identifiers. Studio leaves out global settings, automatic application matching, global shortcuts, weekly schedules and the local variable store. A shared key can still read or change a local variable by name. Review the file for private scripts, webhook URLs, headers and plugin settings before sharing.

Choose **Import profile** and check the preview. Only import files from sources you trust. Profiles may contain executable actions and live Python widgets. Import adds an inactive copy with fresh IDs, leaving the active deck in place. Install listed plugins separately and check local paths, external profile links and audio files before use.
