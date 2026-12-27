import type { SlotAction } from './types/studio';

export type Layout = {
  name: string;
  author: string;
  description: string;
  accent: string;
  keys: (string | null)[];
};

const controls = new Map<string, SlotAction>();

function group(type: string, field: string, entries: Record<string, string>) {
  for (const [label, value] of Object.entries(entries)) {
    controls.set(label, { type, params: { [field]: value } });
  }
}

group('obs', 'command', {
  Record: 'toggle_record', Chapter: 'create_chapter', Camera: 'toggle_vcam',
  Screenshot: 'screenshot', Studio: 'toggle_studio_mode', Transition: 'trigger_transition',
});
group('media', 'command', {
  Quieter: 'vol_down', Louder: 'vol_up', Mute: 'vol_mute', Previous: 'prev',
  Play: 'play_pause', Next: 'next', Stop: 'stop',
});
group('audio_device', 'mode', { Mic: 'mic_mute' });
group('widget', 'kind', { CPU: 'cpu', RAM: 'ram', Clock: 'clock', Stopwatch: 'stopwatch', Battery: 'battery' });
group('hotkey', 'keys', {
  Present: 'f5', Exit: 'esc', Back: 'left', Forward: 'right', Files: 'ctrl+shift+e',
  Search: 'ctrl+shift+f', 'Go to': 'ctrl+p', Palette: 'ctrl+shift+p', Terminal: 'ctrl+j',
  Find: 'ctrl+f', 'Next hit': 'f3', 'Previous hit': 'shift+f3', Comment: 'ctrl+/',
  Save: 'ctrl+s', 'Zoom out': 'ctrl+-', 'Zoom in': 'ctrl+=',
});
for (const minutes of [5, 15, 25]) {
  controls.set(`${minutes} min`, { type: 'widget', params: { kind: 'countdown', duration_sec: minutes * 60 } });
}

export function parseGallery(value: unknown): Layout[] {
  if (!Array.isArray(value) || !value.length || value.length > 200) throw new Error('Invalid gallery');
  const names = new Set<string>();
  return value.map((entry) => {
    const { name, author, description, accent, keys } = entry ?? {};
    if (![name, author, description].every(s => typeof s === 'string' && s.trim() && s.length <= 280)
      || names.has(name) || typeof accent !== 'string' || !/^#[a-f0-9]{6}$/i.test(accent)
      || !Array.isArray(keys) || keys.length !== 18 || !keys.some(Boolean)
      || !keys.every(key => key === null || controls.has(key))) {
      throw new Error('Invalid gallery layout');
    }
    names.add(name);
    return { name, author, description, accent, keys };
  });
}

// Build actions from local definitions. The feed supplies labels only.
export function galleryPackage(layout: Layout) {
  const slots: Record<string, unknown> = {};
  layout.keys.forEach((key, index) => {
    if (!key) return;
    const action = controls.get(key);
    if (!action) throw new Error('Unknown control');
    slots[index] = { action, style: { title: key, accent: layout.accent, icon: 'none' } };
  });
  return { format: 'akp153-profile-v1', icons: {}, plugins: [],
    profile: { name: layout.name, pages: [{ name: layout.name, slots }] } };
}
