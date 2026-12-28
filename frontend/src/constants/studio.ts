import type { SlotConfig, SlotStyle } from '../types/studio';

export const ROWS = 3;
export const COLS = 6;
export const SIDE_SLOTS = new Set([5, 11, 17]);

export interface TileThemePreset {
  name: string;
  bg: string;
  bg2: string;
  accent: string;
  fg: string;
}

export const TILE_THEME_PRESETS: TileThemePreset[] = [
  { name: 'Mercury Tangerine', bg: '#231915', bg2: '#15100d', accent: '#FF784F', fg: '#FAF9F6' },
  { name: 'Mercury Butter', bg: '#262214', bg2: '#17150d', accent: '#FFE58F', fg: '#FAF9F6' },
  { name: 'Mercury Pistachio', bg: '#182419', bg2: '#101711', accent: '#E5F5BC', fg: '#FAF9F6' },
  { name: 'Mercury Periwinkle', bg: '#1a1a2e', bg2: '#11111e', accent: '#B8B8FF', fg: '#FAF9F6' },
  { name: 'Mercury Sky', bg: '#13222c', bg2: '#0d161d', accent: '#AFE4FF', fg: '#FAF9F6' },
  { name: 'Mercury Bubblegum', bg: '#2b1620', bg2: '#190d13', accent: '#FFC9D8', fg: '#FAF9F6' },
  { name: 'Midnight Cyan', bg: '#131926', bg2: '#0d111b', accent: '#38bdf8', fg: '#f8fafc' },
  { name: 'Emerald Pulse', bg: '#0e241d', bg2: '#081410', accent: '#22c55e', fg: '#f0fdf4' },
  { name: 'Crimson Spark', bg: '#29121a', bg2: '#15090d', accent: '#f43f5e', fg: '#fff1f2' },
  { name: 'Stealth Ink', bg: '#1c1c1e', bg2: '#121214', accent: '#FAF9F6', fg: '#FAF9F6' },
];

export const MEDIA_OPTS = [
  { id: 'play_pause', label: 'Play / Pause' },
  { id: 'prev', label: 'Previous' },
  { id: 'next', label: 'Next' },
  { id: 'stop', label: 'Stop' },
  { id: 'vol_up', label: 'Vol +' },
  { id: 'vol_down', label: 'Vol −' },
  { id: 'vol_mute', label: 'Mute' },
] as const;

export const SYSTEM_OPTS = [
  { id: 'lock_screen', label: 'Lock PC' },
  { id: 'sleep_pc', label: 'Sleep PC' },
  { id: 'show_desktop', label: 'Show Desktop' },
  { id: 'screenshot', label: 'Screenshot' },
  { id: 'task_manager', label: 'Task Manager' },
  { id: 'close_active_app', label: 'Close Window' },
  { id: 'switch_display', label: 'Switch Display' },
  { id: 'dnd_notifications', label: 'Notifications' },
  { id: 'screen_bright_up', label: 'Monitor +' },
  { id: 'screen_bright_down', label: 'Monitor −' },
] as const;

export const MOUSE_OPTS = [
  { id: 'left_click', label: 'Left Click' },
  { id: 'double_click', label: 'Double Click' },
  { id: 'right_click', label: 'Right Click' },
  { id: 'middle_click', label: 'Middle Click' },
  { id: 'scroll_up', label: 'Scroll Up' },
  { id: 'scroll_down', label: 'Scroll Down' },
  { id: 'move', label: 'Move Cursor' },
] as const;

export const OBS_OPTS = [
  { id: 'toggle_record', label: 'Record' },
  { id: 'toggle_stream', label: 'Stream' },
  { id: 'toggle_vcam', label: 'Virtual Cam' },
  { id: 'set_scene', label: 'Switch Scene' },
  { id: 'toggle_source', label: 'Toggle Source' },
  { id: 'toggle_mute', label: 'Mute Audio' },
  { id: 'create_chapter', label: 'Add Chapter' },
  { id: 'toggle_studio_mode', label: 'Studio Mode' },
  { id: 'trigger_transition', label: 'Transition' },
  { id: 'screenshot', label: 'Screenshot' },
] as const;

export const LLM_PROVIDER_PRESETS = [
  { id: 'openai', label: 'OpenAI', tag: 'Cloud', base_url: 'https://api.openai.com/v1', model: 'gpt-4o-mini', vision_model: 'gpt-4o-mini' },
  { id: 'ollama', label: 'Ollama (Local)', tag: 'Local', base_url: 'http://127.0.0.1:11434/v1', model: 'llama3.2', vision_model: 'llava' },
  { id: 'lmstudio', label: 'LM Studio', tag: 'Local', base_url: 'http://127.0.0.1:1234/v1', model: 'local-model', vision_model: '' },
  { id: 'openrouter', label: 'OpenRouter', tag: 'Router', base_url: 'https://openrouter.ai/api/v1', model: 'google/gemini-2.5-flash', vision_model: 'google/gemini-2.5-flash' },
  { id: 'groq', label: 'Groq', tag: 'Fast', base_url: 'https://api.groq.com/openai/v1', model: 'llama-3.3-70b-versatile', vision_model: '' },
  { id: 'gemini', label: 'Google Gemini', tag: 'OpenAI Compat', base_url: 'https://generativelanguage.googleapis.com/v1beta/openai', model: 'gemini-2.5-flash', vision_model: 'gemini-2.5-flash' },
] as const;

export const AI_PROMPT_PRESETS = [
  {
    id: 'grammar',
    label: 'Fix Grammar',
    input_mode: 'selection',
    output_mode: 'replace_paste',
    prompt: 'Fix grammar, spelling, and clarity while preserving the original meaning and tone. Return only the corrected text.',
  },
  {
    id: 'concise',
    label: 'Make Concise',
    input_mode: 'selection',
    output_mode: 'replace_paste',
    prompt: 'Rewrite this text to be crisp, clear, and concise for professional messaging. Return only the rewritten text.',
  },
  {
    id: 'translate_fr_en',
    label: 'Translate EN↔FR',
    input_mode: 'selection',
    output_mode: 'replace_paste',
    prompt: 'If the text is in French, translate it into natural English. Otherwise translate it into natural French. Return only the translation.',
  },
  {
    id: 'summarize',
    label: 'Summarize',
    input_mode: 'selection',
    output_mode: 'clipboard',
    prompt: 'Summarize this text into 3 concise bullet points.',
  },
  {
    id: 'refactor',
    label: 'Refactor Code',
    input_mode: 'selection',
    output_mode: 'replace_paste',
    prompt: 'Refactor this code for clarity and idiomatic style without changing behavior. Return only the refactored code without markdown fences.',
  },
  {
    id: 'debug_screen',
    label: 'Debug Screen',
    input_mode: 'screen_window',
    output_mode: 'console',
    prompt: 'Inspect this active window screenshot. Identify any error, bug, or warning shown and explain the exact root cause and fix concisely.',
  },
  {
    id: 'ocr_screen',
    label: 'OCR Screen',
    input_mode: 'screen_window',
    output_mode: 'clipboard',
    prompt: 'Extract all readable text or tabular data cleanly from this screenshot. Return only the extracted text.',
  },
] as const;

export const WINDOW_OPTS = [
  { id: 'always_on_top', label: 'Always-on-Top' },
  { id: 'next_monitor', label: 'Next Monitor' },
  { id: 'snap_left', label: 'Snap Left' },
  { id: 'snap_right', label: 'Snap Right' },
  { id: 'snap_center', label: 'Center Window' },
  { id: 'maximize', label: 'Maximize / Restore' },
  { id: 'minimize', label: 'Minimize' },
] as const;

export const QUICK_EMOJIS = [
  '🚀', '🔥', '🎵', '🎧', '🎙️', '🎬', '📸', '⚡',
  '💻', '🐍', '🔔', '🌙', '☀️', '🔒', '📌', '💡',
  '🎮', '💬', '📊', '✅', '❌', '⭐', '❤️', '📁',
] as const;

export const WIDGET_OPTS = [
  { id: 'clock', label: 'Clock & Date' },
  { id: 'calendar', label: 'Calendar Card' },
  { id: 'weather', label: 'Live Weather' },
  { id: 'world_clock', label: 'World Clock' },
  { id: 'stopwatch', label: 'Stopwatch' },
  { id: 'countdown', label: 'Countdown' },
  { id: 'now_playing', label: 'Now Playing' },
  { id: 'python_widget', label: 'Python Live' },
  { id: 'page_indicator', label: 'Page Indicator' },
  { id: 'cpu', label: 'CPU Usage' },
  { id: 'ram', label: 'RAM Usage' },
  { id: 'gpu', label: 'GPU & Temp' },
  { id: 'disk', label: 'Disk C:' },
  { id: 'battery', label: 'Battery' },
  { id: 'net_down', label: 'Download /s' },
  { id: 'net_up', label: 'Upload /s' },
  { id: 'note', label: 'Note / Counter' },
  { id: 'audio_meter', label: 'Audio Spectrum' },
] as const;

export const MULTI_STEP_TYPES = [
  { id: 'variable', label: 'Change Variable' },
  { id: 'if_else', label: 'If / Else' },
  { id: 'python', label: 'Python' },
  { id: 'shell', label: 'Shell' },
  { id: 'hotkey', label: 'Hotkey' },
  { id: 'text', label: 'Type Text' },
  { id: 'mouse', label: 'Mouse' },
  { id: 'system', label: 'System Control' },
  { id: 'open_app', label: 'Open App' },
  { id: 'open_url', label: 'Open URL' },
  { id: 'media', label: 'Media' },
  { id: 'audio_device', label: 'Audio Switch' },
  { id: 'obs', label: 'OBS Studio' },
  { id: 'http', label: 'HTTP' },
  { id: 'udp', label: 'UDP' },
  { id: 'window', label: 'Window Manager' },
  { id: 'app_volume', label: 'App Volume' },
  { id: 'sound', label: 'Soundboard' },
  { id: 'ai_prompt', label: 'AI Prompt' },
  { id: 'brightness', label: 'Brightness' },
  { id: 'page', label: 'Change Page' },
  { id: 'profile', label: 'Switch Profile' },
  { id: 'delay', label: 'Wait' },
] as const;

export interface ActionPresetCard {
  id: string;
  category: string;
  name: string;
  description: string;
  slot: Partial<SlotConfig>;
}

export const QUICK_ACTION_PRESETS: ActionPresetCard[] = [
  {
    id: 'preset_score_counter',
    category: 'Automation',
    name: 'Score counter',
    description: 'Tap to add one to score. Hold to reset to zero.',
    slot: {
      action: { type: 'variable', params: { name: 'score', operation: 'add', value: '1' } },
      long_press_enabled: true,
      long_press_ms: 700,
      action_long: { type: 'variable', params: { name: 'score', operation: 'set', value: '0' } },
      style: createDefaultStyle({ title: 'Score', subtitle: '{{score}}', accent: '#7FD9AC' }),
    },
  },
  {
    id: 'preset_session_status',
    category: 'Automation',
    name: 'Session status',
    description: 'Use If / Else to switch the session label between Focus and Break.',
    slot: {
      action: { type: 'if_else', params: {
        condition: 'variable', variable: 'session', operator: 'equals', compare: 'Focus',
        then: { type: 'variable', params: { name: 'session', operation: 'set', value: 'Break' } },
        else: { type: 'variable', params: { name: 'session', operation: 'set', value: 'Focus' } },
      } },
      style: createDefaultStyle({ title: 'Session', subtitle: '{{session}}', accent: '#97BEFF' }),
    },
  },
  {
    id: 'preset_ai_grammar',
    category: 'AI',
    name: 'AI Fix Grammar',
    description: 'Copy selection, polish grammar via LLM, and paste back',
    slot: {
      action: {
        type: 'ai_prompt',
        params: {
          input_mode: 'selection',
          output_mode: 'replace_paste',
          prompt: 'Fix grammar, spelling, and clarity while preserving meaning. Return only the corrected text.',
        },
      },
      style: createDefaultStyle({ title: 'Fix Text', subtitle: 'AI', emoji: '✨', accent: '#B8B8FF' }),
    },
  },
  {
    id: 'preset_ai_translate',
    category: 'AI',
    name: 'AI Translate EN↔FR',
    description: 'Instant 1-tap translation of highlighted text',
    slot: {
      action: {
        type: 'ai_prompt',
        params: {
          input_mode: 'selection',
          output_mode: 'replace_paste',
          prompt: 'If the text is in French, translate it into natural English. Otherwise translate it into natural French. Return only the translation.',
        },
      },
      style: createDefaultStyle({ title: 'Translate', subtitle: 'EN↔FR', emoji: '🌐', accent: '#AFE4FF' }),
    },
  },
  {
    id: 'preset_ai_debug_screen',
    category: 'AI',
    name: 'AI Debug Active Window',
    description: 'Capture active window screenshot & explain errors with Vision LLM',
    slot: {
      action: {
        type: 'ai_prompt',
        params: {
          input_mode: 'screen_window',
          output_mode: 'console',
          prompt: 'Inspect this window screenshot. Identify any error or warning and explain the exact fix concisely.',
        },
      },
      style: createDefaultStyle({ title: 'Debug UI', subtitle: 'Vision', emoji: '🔍', accent: '#FF784F' }),
    },
  },
  {
    id: 'preset_ai_ocr',
    category: 'AI',
    name: 'AI OCR Screen to Clipboard',
    description: 'Extract text from active window screenshot into clipboard',
    slot: {
      action: {
        type: 'ai_prompt',
        params: {
          input_mode: 'screen_window',
          output_mode: 'clipboard',
          prompt: 'Extract all readable text cleanly from this screenshot. Return only the extracted text.',
        },
      },
      style: createDefaultStyle({ title: 'OCR Copy', subtitle: 'Vision', emoji: '📋', accent: '#E5F5BC' }),
    },
  },
  {
    id: 'preset_calendar',
    category: 'Widgets',
    name: 'Calendar Card',
    description: 'Tear-off date tile (Month / Day / Weekday)',
    slot: { action: { type: 'widget', params: { kind: 'calendar' } }, style: createDefaultStyle({ title: 'DATE', icon: 'clock', accent: '#FF784F' }) },
  },
  {
    id: 'preset_weather',
    category: 'Widgets',
    name: 'Live Weather',
    description: 'Current temperature & condition icon',
    slot: { action: { type: 'widget', params: { kind: 'weather', city: 'Paris', unit: 'C' } }, style: createDefaultStyle({ title: 'WX', icon: 'sun', accent: '#FFE58F' }) },
  },
  {
    id: 'preset_world_clock',
    category: 'Widgets',
    name: 'World Clock (UTC)',
    description: 'Secondary timezone digital clock',
    slot: { action: { type: 'widget', params: { kind: 'world_clock', timezone: 'UTC', label: 'UTC' } }, style: createDefaultStyle({ title: 'UTC', icon: 'globe', accent: '#AFE4FF' }) },
  },
  {
    id: 'preset_stopwatch',
    category: 'Widgets',
    name: 'Stopwatch',
    description: 'Tap to start/pause, hold to reset',
    slot: { action: { type: 'widget', params: { kind: 'stopwatch' } }, style: createDefaultStyle({ title: 'TIMER', icon: 'clock', accent: '#38bdf8' }) },
  },
  {
    id: 'preset_countdown',
    category: 'Widgets',
    name: 'Countdown (5m)',
    description: '5-minute countdown gauge with reset',
    slot: { action: { type: 'widget', params: { kind: 'countdown', duration_sec: 300 } }, style: createDefaultStyle({ title: '5m', icon: 'bell', accent: '#FF784F' }) },
  },
  {
    id: 'preset_gpu',
    category: 'Widgets',
    name: 'GPU Telemetry',
    description: 'Live NVIDIA GPU usage & temperature',
    slot: { action: { type: 'widget', params: { kind: 'gpu' } }, style: createDefaultStyle({ title: 'GPU', icon: 'bolt', accent: '#22c55e' }) },
  },
  {
    id: 'preset_spectrum',
    category: 'Widgets',
    name: 'Audio Spectrum',
    description: 'Live animated output level bars',
    slot: { action: { type: 'widget', params: { kind: 'audio_meter' } }, style: createDefaultStyle({ title: 'AUDIO', icon: 'music', accent: '#FFC9D8' }) },
  },
  {
    id: 'preset_audio_switch',
    category: 'Audio & Media',
    name: 'Switch Audio Output',
    description: 'Cycle Windows playback devices (Headphones ↔ Speakers)',
    slot: { action: { type: 'audio_device', params: { mode: 'cycle' } }, style: createDefaultStyle({ title: 'Audio', subtitle: 'Switch', icon: 'volume', accent: '#AFE4FF' }) },
  },
  {
    id: 'preset_mic_mute',
    category: 'Audio & Media',
    name: 'Mic Mute Toggle',
    description: 'Mute/unmute Windows microphone with ON state',
    slot: {
      action: { type: 'audio_device', params: { mode: 'mic_mute' } },
      style: createDefaultStyle({ title: 'Mic', subtitle: 'Live', icon: 'mute', accent: '#22c55e' }),
      toggle_enabled: true,
      style_on: createDefaultStyle({ title: 'Mic', subtitle: 'MUTED', icon: 'mute', bg: '#2e1118', bg2: '#17080c', accent: '#ef4444' }),
    },
  },
  {
    id: 'preset_stop_sfx',
    category: 'Audio & Media',
    name: 'Stop All Soundboard',
    description: 'Instantly silence all playing audio clips',
    slot: { action: { type: 'sound', params: { mode: 'stop_all' } }, style: createDefaultStyle({ title: 'Stop SFX', icon: 'mute', accent: '#f43f5e' }) },
  },
  {
    id: 'preset_obs_rec',
    category: 'OBS Studio',
    name: 'OBS Record',
    description: 'Start / stop OBS recording with tally state',
    slot: {
      action: { type: 'obs', params: { command: 'toggle_record' } },
      style: createDefaultStyle({ title: 'Record', icon: 'play', accent: '#f43f5e' }),
      toggle_enabled: true,
      style_on: createDefaultStyle({ title: 'REC', subtitle: 'Active', icon: 'pause', bg: '#331118', bg2: '#1a080c', accent: '#ef4444' }),
    },
  },
  {
    id: 'preset_obs_stream',
    category: 'OBS Studio',
    name: 'OBS Stream',
    description: 'Start / stop OBS livestream',
    slot: { action: { type: 'obs', params: { command: 'toggle_stream' } }, style: createDefaultStyle({ title: 'Stream', icon: 'webhook', accent: '#a855f7' }) },
  },
  {
    id: 'preset_obs_mute',
    category: 'OBS Studio',
    name: 'OBS Mute Audio Source',
    description: 'Mute/unmute an OBS audio source with live ON / MUTED feedback on the key',
    slot: {
      action: { type: 'obs', params: { command: 'toggle_mute', input: 'Mic/Aux' } },
      style: createDefaultStyle({ title: 'OBS Mic', subtitle: 'Audio', icon: 'volume', accent: '#22c55e' }),
    },
  },
  {
    id: 'preset_obs_chapter',
    category: 'OBS Studio',
    name: 'OBS Chapter Marker',
    description: 'Drop a Hybrid MP4 recording chapter marker with live counter on the key',
    slot: {
      action: { type: 'obs', params: { command: 'create_chapter', chapter_name: '' } },
      style: createDefaultStyle({ title: 'Chapter', subtitle: 'Marker', icon: 'bookmark', accent: '#f59e0b' }),
    },
  },
  {
    id: 'preset_folder',
    category: 'Deck & System',
    name: 'New Sub-Folder',
    description: 'Nested sub-deck with automatic Back button',
    slot: { action: { type: 'folder', params: {} }, folder_name: 'Tools', style: createDefaultStyle({ title: 'Tools', subtitle: 'Folder', icon: 'folder', accent: '#FFE58F' }) },
  },
  {
    id: 'preset_lock',
    category: 'Deck & System',
    name: 'Lock Windows PC',
    description: 'Immediately lock current Windows session',
    slot: { action: { type: 'system', params: { command: 'lock_screen' } }, style: createDefaultStyle({ title: 'Lock PC', icon: 'power', accent: '#f59e0b' }) },
  },
  {
    id: 'preset_desktop',
    category: 'Deck & System',
    name: 'Show Desktop',
    description: 'Toggle Windows desktop view',
    slot: { action: { type: 'system', params: { command: 'show_desktop' } }, style: createDefaultStyle({ title: 'Desktop', icon: 'app', accent: '#38bdf8' }) },
  },
  {
    id: 'preset_now_playing',
    category: 'Widgets',
    name: 'Now Playing (SMTC)',
    description: 'Live Windows album art, track title & Play/Pause',
    slot: { action: { type: 'widget', params: { kind: 'now_playing' } }, style: createDefaultStyle({ title: 'PLAYING', icon: 'music', accent: '#22c55e' }) },
  },
  {
    id: 'preset_py_widget',
    category: 'Widgets',
    name: 'Python Live Widget',
    description: 'Custom Python snippet updating tile live on a schedule',
    slot: {
      action: {
        type: 'widget',
        params: {
          kind: 'python_widget',
          interval_sec: 5,
          code: "import psutil\nvalue = f'{psutil.cpu_percent():.0f}%'\nsubtitle = 'PY CPU'\npct = psutil.cpu_percent()",
        },
      },
      style: createDefaultStyle({ title: 'PY LIVE', icon: 'python', accent: '#FFE58F' }),
    },
  },
  {
    id: 'preset_app_vol',
    category: 'Audio & Media',
    name: 'Per-App Mute (Spotify)',
    description: 'Mute or control volume for a single Windows app',
    slot: { action: { type: 'app_volume', params: { process: 'spotify.exe', mode: 'mute', step: 10 } }, style: createDefaultStyle({ title: 'Spotify', subtitle: 'Mute', icon: 'music', accent: '#22c55e' }) },
  },
  {
    id: 'preset_aot',
    category: 'Deck & System',
    name: 'Pin Window On Top',
    description: 'Toggle Always-on-Top on the active window',
    slot: { action: { type: 'window', params: { command: 'always_on_top' } }, style: createDefaultStyle({ title: 'Pin Top', emoji: '📌', accent: '#FF784F' }) },
  },
  {
    id: 'preset_next_mon',
    category: 'Deck & System',
    name: 'Move to Next Monitor',
    description: 'Move active window to the next display',
    slot: { action: { type: 'window', params: { command: 'next_monitor' } }, style: createDefaultStyle({ title: 'Next Mon', icon: 'layers', accent: '#AFE4FF' }) },
  },
  {
    id: 'preset_python',
    category: 'Deck & System',
    name: 'Python Script',
    description: 'Run inline Python with live deck helpers',
    slot: { action: { type: 'python', params: { mode: 'inline', code: "print('Hello from AKP153!')" } }, style: createDefaultStyle({ title: 'Python', icon: 'python', accent: '#facc15' }) },
  },
];

export function createDefaultStyle(overrides?: Partial<SlotStyle>): SlotStyle {
  return {
    title: '',
    subtitle: '',
    icon: 'none',
    emoji: '',
    image: '',
    bg: '#131926',
    bg2: '#0d111b',
    accent: '#FF784F',
    fg: '#FAF9F6',
    border: true,
    font_size: 'md',
    text_align: 'bottom',
    show_title: true,
    icon_scale: 100,
    ...overrides,
  };
}

export function createDefaultSlot(): SlotConfig {
  return {
    action: { type: 'none', params: {} },
    style: createDefaultStyle(),
    toggle_enabled: false,
    style_on: createDefaultStyle({
      title: 'ON',
      subtitle: 'Active',
      icon: 'check',
      bg: '#0e2a1f',
      bg2: '#081a14',
      accent: '#22c55e',
      fg: '#FAF9F6',
    }),
    action_on: { type: 'none', params: {} },
    long_press_enabled: false,
    long_press_ms: 500,
    action_long: { type: 'none', params: {} },
    folder_slots: {},
    folder_name: '',
  };
}

export function normalizeSlot(raw?: Partial<SlotConfig>): SlotConfig {
  const base = createDefaultSlot();
  if (!raw) return base;
  return {
    action: {
      type: raw.action?.type || 'none',
      params: { ...(raw.action?.params || {}) },
    },
    style: {
      ...base.style,
      ...(raw.style || {}),
      border: raw.style?.border !== false,
      show_title: raw.style?.show_title !== false,
      font_size: raw.style?.font_size || 'md',
      text_align: raw.style?.text_align || 'bottom',
      icon_scale: raw.style?.icon_scale ?? 100,
    },
    widgets: raw.widgets?.map(widget => ({ ...widget })),
    shortcut: raw.shortcut,
    toggle_enabled: Boolean(raw.toggle_enabled),
    style_on: {
      ...base.style_on,
      ...(raw.style_on || {}),
      border: raw.style_on?.border !== false,
    },
    action_on: {
      type: raw.action_on?.type || 'none',
      params: { ...(raw.action_on?.params || {}) },
    },
    long_press_enabled: Boolean(raw.long_press_enabled),
    long_press_ms: raw.long_press_ms ?? 500,
    action_long: {
      type: raw.action_long?.type || 'none',
      params: { ...(raw.action_long?.params || {}) },
    },
    folder_slots: raw.folder_slots || {},
    folder_name: raw.folder_name || '',
  };
}

export function formatSlotTitle(key: number): { title: string; subtitle: string; short: string; isSide: boolean } {
  const row = Math.floor(key / COLS);
  const col = key % COLS;
  const isSide = SIDE_SLOTS.has(key);
  return {
    isSide,
    title: isSide ? `Side LCD #${row + 1}` : `Key R${row} · C${col}`,
    subtitle: isSide ? '82×82 Side Display Tile' : '95×95 Tactile LCD Key',
    short: isSide ? `S${row + 1}` : `R${row}C${col}`,
  };
}
