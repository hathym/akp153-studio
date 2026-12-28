[← OBS & Audio](obs-and-audio.md) · **AI & Python SDK** · [Companion & Security](companion-and-security.md) · [Architecture & API](architecture-and-api.md)

# AI Features, AI Studio & Python Scripting SDK

AKP153 Studio integrates seamlessly with any **OpenAI-compatible `/v1` API** — whether cloud-hosted or running 100% locally on your own GPU — to power 1-tap AI macro keys, Screen Vision analysis, full 18-key profile generation, Python AI Copilot, and custom scripts.

---

## Configuring Your AI / LLM Provider

Open **Settings → AI / LLM** to pick a built-in provider preset or connect a custom endpoint:

![Settings — AI / LLM Configuration](screenshots/studio-settings-ai.png)

### Built-in Provider Presets

| Provider | Type | Default Base URL | Default Model | Default Vision Model |
| :--- | :---: | :--- | :--- | :--- |
| **OpenAI** | Cloud | `https://api.openai.com/v1` | `gpt-4o-mini` | `gpt-4o-mini` |
| **Ollama (Local)** | Local | `http://127.0.0.1:11434/v1` | `llama3.2` | `llava` |
| **LM Studio** | Local | `http://127.0.0.1:1234/v1` | `local-model` | *(same as model)* |
| **OpenRouter** | Router | `https://openrouter.ai/api/v1` | `google/gemini-2.5-flash` | `google/gemini-2.5-flash` |
| **Groq** | Fast Cloud | `https://api.groq.com/openai/v1` | `llama-3.3-70b-versatile` | *(same as model)* |
| **Google Gemini** | OpenAI Compat | `https://generativelanguage.googleapis.com/v1beta/openai` | `gemini-2.5-flash` | `gemini-2.5-flash` |
| **Custom `/v1`** | Any | Your OpenAI-compatible URL | Any model ID | Optional override |

### Configuration Options
- **Automatic Model Discovery:** Once you enter a valid Base URL (and API Key for cloud providers), AKP153 Studio automatically queries `/models` and populates the **Model** and **Vision Model** dropdowns. You can also click **Test & Fetch Models** or switch to custom model ID input anytime.
- **Vision Model (optional):** Specify a dedicated multimodal model used only when an AI key captures the active window or full screen. Leave as *Same as Model* if your primary model supports vision.
- **Temperature (`0.00–1.50`):** Lower values (`0.2–0.3`) produce more deterministic text rewrites and valid JSON/code.
- **Max Tokens (`32–131072`):** Controls response length. Reasoning/thinking models (`<think>...</think>`) automatically have reasoning blocks stripped before pasting/parsing, and Studio grants extra token headroom for code and profile generation.
- **Global System Prompt (optional):** Custom baseline instructions applied to AI actions and `ask_ai()`.

> [!TIP]
> **100% Local & Private AI:** Select **Ollama (Local)** or **LM Studio**, leave **API Key** blank, and run AI keys, Screen Vision (with `llava` / `qwen2.5vl`), and Python Copilot completely offline with zero API costs!

---

## 1-Tap AI Prompt & Screen Vision Keys

Assign the **AI Prompt / Screen Vision** (`ai_prompt`) action to any key to run AI workflows with a single button press. While the request runs, the physical LCD key temporarily shows **`Thinking…`** and then restores its label automatically.

![1-Tap AI Prompt & Screen Vision Key Editor](screenshots/studio-ai-prompt-key.png)

### Input Sources & Output Delivery

| Input Mode | How Context Is Captured |
| :--- | :--- |
| **Selected Text (`selection`)** | Sends `Ctrl+C` to copy highlighted text from the active app and attaches it to your prompt. |
| **Clipboard (`clipboard`)** | Reads current Windows clipboard text and attaches it to your prompt. |
| **Active Window (`screen_window`)** | Captures the foreground window via `ImageGrab`, resizes to max 1280 px JPEG, and sends it to your Vision Model. |
| **Full Screen (`screen_full`)** | Captures all displays as a resized JPEG for multimodal Vision analysis. |
| **Prompt Only (`static`)** | Sends only your configured instruction prompt without reading clipboard or screen. |

| Output Delivery | Where the AI Response Goes |
| :--- | :--- |
| **Paste (`replace_paste`)** | Copies the response to clipboard and immediately sends `Ctrl+V` (ideal for in-place grammar fix, translation, or code refactoring). |
| **Copy (`clipboard`)** | Places the response onto the Windows clipboard and shows a confirmation toast. |
| **Type (`type`)** | Types the response character-by-character as Unicode keystrokes. |
| **Console (`console`)** | Logs the full response (up to 500 chars) to the **Live Activity Console** and shows a toast preview. |

### 7 Built-in AI Prompt Presets
Click any preset chip inside the inspector (or drag from **Action Library → AI**):
1. **Fix Grammar** (`selection` → `replace_paste`)
2. **Make Concise** (`selection` → `replace_paste`)
3. **Translate EN↔FR** (`selection` → `replace_paste`)
4. **Summarize** (`selection` → `clipboard`, 3 bullet points)
5. **Refactor Code** (`selection` → `replace_paste`)
6. **Debug Screen** (`screen_window` → `console`, Vision error diagnosis)
7. **OCR Screen** (`screen_window` → `clipboard`, Vision text extraction)

---

## AI Studio (Key, Widget, Profile & Page Generators)

Click **AI Studio** in the top header bar to generate keys, live widgets, full 18-key profiles, or cohesive color themes from natural language. Every AI Studio mutation automatically pushes an Undo snapshot (`Ctrl+Z`).

![AI Studio — 18-Key Profile Generator](screenshots/studio-ai-studio.png)

| Tab | What It Generates | Example Prompt |
| :--- | :--- | :--- |
| **Build Key** | Generates a complete action, parameters, title, icon/emoji, and color theme directly onto the currently selected slot. | *"Mute Discord audio and flash red when toggled"* |
| **Live Widget** | Drafts one [widget layer](widgets-reference.md#button-widgets) for the selected key, preserving existing actions and layers. | *"Show CPU usage as a ring that turns red at 90%"* |
| **Build Profile** | Creates a full **18-key profile** (15 main app shortcuts + 3 right-hand live widgets + optional Windows `.exe` auto-switch rule) and activates it immediately. | *"Blender 3D modeling & viewport navigation"* or *"DaVinci Resolve editing & color grading"* |
| **Auto-Style** | Harmonizes titles, icons/emojis, dark gradients, and Mercury accent groupings across all configured keys on the active page **without changing any actions**. | *"Mercury matte palette grouped by category"* |

---

### Generate a live widget

Select a key and open **AI Studio → Live Widget**. Describe the data, layout and refresh interval, then select **Generate Widget**. Adjust the draft or use **Edit prompt** to try again. Choose **Add Widget** to save it. You can edit it later in **Widgets**.

Built-in sources work without code. For custom feeds, the model can return Python. Generation checks syntax without running the script. Review it carefully before approving it, since it runs with your local permissions when the key is visible. The AI provider generates the draft once. Refreshes use the data source or script.

## Python Script Editor & AI Copilot

Select the **Python Script / Function** action (or **Python Live Widget**) to edit scripts inside a syntax-highlighted Python 3 editor with an integrated **AI Copilot** bar.

![Python 3 Syntax Editor & AI Copilot](screenshots/studio-python-copilot.png)

- **Inline Code Mode:** Runs directly inside the Studio runtime with instant access to all live deck helpers. Standard `print()` output streams directly to the **Live Activity & Python Output** console.
- **`.py` Script File Mode:** Runs any external Python file on disk with optional CLI arguments (`30 s` timeout, no flashing terminal window).
- **AI Copilot Bar:** Describe what you want in plain English (e.g., *"Format clipboard JSON & toast result"* or *"Fix the bug in this script"*) and click **Write** to generate or refactor clean Python code using AKP153 Studio's injected SDK globals.

---

## Python Action SDK Reference

Every inline `python` action automatically receives these built-in globals — no imports needed for them:

| Global / Helper | Signature | Description |
| :--- | :--- | :--- |
| `slot` | `int` (`0..17`) | Logical index of the key that triggered the script. |
| `toggled` | `bool` | Current 2-State Toggle state (`True` if toggled ON, else `False`). |
| `httpx` | module | Pre-imported HTTP client for REST / webhook calls. |
| `psutil` | module | Pre-imported system & process telemetry module. |
| `set_tile_text` | `set_tile_text(title, subtitle="")` | Update this key's label live on the physical LCD and Web UI. |
| `set_tile_color` | `set_tile_color(bg, accent=None, bg2=None, fg=None)` | Update this key's background/accent/text hex colors live. |
| `set_tile_icon` | `set_tile_icon(icon)` | Switch this key to a built-in vector icon name (clears custom image/emoji). |
| `set_tile_emoji` | `set_tile_emoji(emoji)` | Display a color emoji on this key live. |
| `set_brightness` | `set_brightness(percent)` | Set physical hardware brightness (`0..100`). |
| `switch_profile` | `switch_profile(profile_id)` | Switch to another profile by ID. |
| `goto_page` | `goto_page(page_index)` | Jump to a 0-based page index in the active profile. |
| `enter_folder` | `enter_folder(slot_key)` | Open a Sub-Folder slot. |
| `exit_folder` | `exit_folder()` | Exit the current Sub-Folder. |
| `clipboard_get` | `clipboard_get() -> str` | Read current Unicode text from the Windows clipboard. |
| `clipboard_set` | `clipboard_set(text)` | Write Unicode text to the Windows clipboard. |
| `notify_deck` | `notify_deck(title, choices=None, priority=1, ttl=60, progress=None, uid=None)` | Queue a temporary display and return its ID. Pass optional arguments after choices by keyword. |
| `notification_result` | `notification_result(uid)` | Read a Python notification's status and answer. Unknown or cleared IDs raise ValueError. |
| `toast` | `toast(message, tone="accent")` | Show a notification toast in the Studio UI (`"accent"` or `"danger"`). |
| `notify_deck` | `notify_deck(title, choices=None, *, priority=1, ttl=60, progress=None, uid=None)` | Display a temporary notification, progress bar, or choice prompt across the deck and return its ID. |
| `notification_result` | `notification_result(uid) -> dict` | Return the current status or recorded answer for a `notify_deck` ID. |
| `ask_ai` | `ask_ai(prompt, system="", model="") -> str` | Call your configured OpenAI-compatible LLM and return its text response. |

### Ask a question on the deck

```python
import time

uid = notify_deck("Which tests should I run?", ["Fast", "Full"], ttl=15)
while (reply := notification_result(uid))["status"] == "pending":
    time.sleep(0.25)
if reply["status"] == "answered":
    toast("Selected " + reply["answer"])
else:
    toast("No test suite selected")
```

This example waits inside the Python action. For an external build process, use the [local webhook](live-deck.md#local-webhook). For a coding agent, [enable MCP](live-deck.md#mcp-agent). Only [Canvas generation](live-deck.md#canvas) needs an AI provider configured in Studio for these Live Deck features.

### Practical Python Recipes

#### 1. Pretty-Format JSON in Clipboard & Notify
```python
import json

raw = clipboard_get()
pretty = json.dumps(json.loads(raw), indent=2)
clipboard_set(pretty)
toast("Formatted JSON in clipboard!")
print(f"Formatted {len(pretty)} chars")
```

#### 2. Toggle Smart Lamp via Webhook & Update Key Color Live
```python
if toggled:
    httpx.post("http://homeassistant.local:8123/api/webhook/desk_lamp_on", timeout=5)
    set_tile_text("Lamp", "ON")
    set_tile_color("#262214", accent="#FFE58F", bg2="#17150d")
else:
    httpx.post("http://homeassistant.local:8123/api/webhook/desk_lamp_off", timeout=5)
    set_tile_text("Lamp", "OFF")
    set_tile_color("#131926", accent="#94a3b8", bg2="#0d111b")
```

#### 3. Summarize Clipboard with `ask_ai()`
```python
clip = clipboard_get().strip()
if not clip:
    toast("Clipboard is empty", tone="danger")
else:
    summary = ask_ai(f"Summarize this in one punchy sentence:\n\n{clip}")
    clipboard_set(summary)
    toast("AI summary copied!")
    print(summary)
```

---

## Custom Python Live Widget SDK Reference

Scheduled **`python_widget`** tiles execute in a background thread every `interval_sec` (`2–3600 s`) with:

- **Injected globals:** `httpx`, `psutil`, `datetime`, `json`, `math`, `clipboard_get`.
- **Output variables:**
  - `value` *(str, <= 14 chars)* — Big primary display text.
  - `subtitle` *(str, <= 14 chars)* — Secondary caption.
  - `pct` *(float `0..100`, optional)* — Renders a progress gauge bar when set.
  - `accent` *(str `#RRGGBB`, optional)* — Overrides the tile's accent border and bar color dynamically.

#### Example: Live Clipboard Word Counter (Every 2s)
```python
txt = clipboard_get().strip()
words = len(txt.split()) if txt else 0
value = str(words)
subtitle = "CLIP WORDS"
accent = "#38bdf8" if words > 0 else "#64748b"
```

---

[← OBS & Windows Audio](obs-and-audio.md) · [Next: Wireless Companion & Security →](companion-and-security.md)
