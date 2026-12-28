import type {
  AudioDevice,
  ButtonWidget,
  AudioSession,
  CompanionNetworkInfo,
  ExternalPluginCandidate,
  InstalledPlugin,
  LlmConfig,
  LlmTestResult,
  ObsConfig,
  ObsInfo,
  OpenActionCatalogItem,
  PluginLogEntry,
  ProfileSchedule,
  PluginNodeRuntime,
  PluginPiBootstrap,
  PluginsState,
  SlotConfig,
  MultiStep,
  SlotStyle,
  StudioConfig,
  StudioState,
  SupportStatus,
  DiagnosticReport,
} from '../types/studio';

export function getCompanionToken(): string {
  if (typeof window === 'undefined') return '';
  const url = new URL(window.location.href);
  const fromUrl = url.searchParams.get('token');
  if (fromUrl) {
    try {
      window.sessionStorage.setItem('akp153_companion_token', fromUrl);
    } catch {
      // Ignore storage failures in private browsing
    }
    try {
      url.searchParams.delete('token');
      window.history.replaceState({}, '', url.toString());
    } catch {
      // Ignore history API restrictions
    }
    return fromUrl;
  }
  try {
    return window.sessionStorage.getItem('akp153_companion_token') || '';
  } catch {
    return '';
  }
}

export type SlotTarget = { profile: string; page: string; folders: number[] };

let flushEdits: (() => Promise<void>) | undefined;

export function registerEditFlush(flush: () => Promise<void>) {
  flushEdits = flush;
  return () => { if (flushEdits === flush) flushEdits = undefined; };
}

async function request<T>(url: string, method = 'GET', body?: unknown): Promise<T> {
  if (method !== 'GET' && method !== 'PUT' && /^\/api\/(profiles|pages|folder|slots|config|ai|llm|variables)(\/|$)/.test(url)) {
    await flushEdits?.();
  }
  const headers: Record<string, string> = {};
  const token = getCompanionToken();
  if (token) {
    headers['X-Companion-Token'] = token;
  }
  const opts: RequestInit = { method, headers };
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }));
    throw new Error(err.error || res.statusText);
  }
  return res.json() as Promise<T>;
}

export const studioApi = {
  support: () => request<SupportStatus>('/api/support'),
  saveSupport: (patch: Partial<Pick<SupportStatus, 'automatic' | 'setup_complete'>>) =>
    request<SupportStatus>('/api/support', 'PATCH', patch),
  checkRelease: (manual = false) =>
    request<SupportStatus>(`/api/support/updates?manual=${manual ? 1 : 0}`, 'POST'),
  diagnostics: (rescan = false) =>
    request<DiagnosticReport>(`/api/diagnostics?rescan=${rescan ? 1 : 0}`),

  getState: () => request<StudioState>('/api/state'),

  listBackups: () => request<{ backups: string[] }>('/api/config/backups'),
  restoreBackup: (name: string) =>
    request<{ ok: boolean }>(`/api/config/backups/${encodeURIComponent(name)}`, 'POST'),

  putSlot: (key: number, slot: SlotConfig, target: SlotTarget) =>
    request<{ ok: boolean }>(`/api/slots/${key}`, 'PUT', { slot, target }),

  duplicateProfile: (pid: string) =>
    request<{ id: string; name: string }>(`/api/profiles/${encodeURIComponent(pid)}/duplicate`, 'POST'),
  bulkEdit: (target: SlotTarget, keys: number[], style: Partial<SlotStyle>, source?: number) =>
    request<{ ok: boolean }>('/api/slots/bulk', 'POST', { target, keys, style, source }),
  previewSteps: (mode: string, steps: MultiStep[], selected: number) =>
    request<{ timeline: { step: number; at: number; action: string; status: string }[]; wait: number }>(
      '/api/workflows/preview', 'POST', { params: { mode, steps }, selected }),

  locateSlot: (target: SlotTarget, key: number) =>
    request<StudioState>('/api/slots/locate', 'POST', { ...target, key }),

  deleteSlot: (key: number) =>
    request<{ ok: boolean }>(`/api/slots/${key}`, 'DELETE'),

  swapSlots: (src: number, dst: number, copy = false) =>
    request<{ ok: boolean }>('/api/slots/swap', 'POST', { src, dst, copy }),

  triggerSlot: (key: number, long = false) =>
    request<{ ok: boolean }>(`/api/slots/${key}/trigger`, 'POST', { long }),

  selectDevice: (serial: string) =>
    request<{ ok: boolean }>('/api/device/select', 'POST', { serial }),

  setBrightness: (value: number) =>
    request<{ ok: boolean; brightness: number }>('/api/brightness', 'POST', { value }),

  toggleSleep: (sleep?: boolean) =>
    request<{ ok: boolean; asleep: boolean }>('/api/sleep', 'POST', sleep === undefined ? {} : { sleep }),

  enterFolder: (key: number) =>
    request<{ ok: boolean }>(`/api/folder/enter/${key}`, 'POST'),

  exitFolder: () =>
    request<{ ok: boolean }>('/api/folder/exit', 'POST'),

  setFolderDepth: (depth: number) =>
    request<{ ok: boolean }>(`/api/folder/depth/${depth}`, 'POST'),

  exportProfile: async (id: string, name: string) => {
    await flushEdits?.();
    const res = await fetch(`/api/profiles/${encodeURIComponent(id)}/export`);
    if (!res.ok) {
      const err = await res.json().catch(() => ({ error: res.statusText }));
      throw new Error(err.error || 'Export failed');
    }
    const href = URL.createObjectURL(await res.blob());
    const link = document.createElement('a');
    link.href = href;
    link.download = `${name.replace(/[^a-zA-Z0-9 _-]/g, '_')}.akp153profile`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(href), 30000);
  },

  exportConfig: async () => {
    await flushEdits?.();
    const res = await fetch('/api/config/export');
    if (!res.ok) {
      const err = await res.json().catch(() => ({ error: res.statusText }));
      throw new Error(err.error || 'Export failed');
    }
    const href = URL.createObjectURL(await res.blob());
    const link = document.createElement('a');
    link.href = href;
    link.download = 'akp153-studio-config.json';
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(href), 30000);
  },

  importProfile: (doc: unknown) =>
    request<{ name: string }>('/api/profiles/import', 'POST', doc),

  createProfile: (name: string, app_match: string) =>
    request<{ ok: boolean }>('/api/profiles', 'POST', { name, app_match }),

  createProfileTemplate: (template_id: string) =>
    request<{ ok: boolean }>('/api/profiles/template', 'POST', { template_id }),

  setSchedules: (pid: string, schedules: ProfileSchedule[], previous: ProfileSchedule[]) =>
    request<{ ok: boolean }>(`/api/profiles/${encodeURIComponent(pid)}/schedules`, 'POST', { schedules, previous }),

  changeVariable: (name: string, operation: 'set' | 'clear', value = '') =>
    request<{ ok: boolean }>('/api/variables', 'POST', { name, operation, value }),

  updateProfile: (pid: string, patch: { name?: string; app_match?: string }) =>
    request<{ ok: boolean }>(`/api/profiles/${encodeURIComponent(pid)}`, 'PATCH', patch),

  deleteProfile: (pid: string) =>
    request<{ ok: boolean }>(`/api/profiles/${encodeURIComponent(pid)}`, 'DELETE'),

  activateProfile: (pid: string) =>
    request<{ ok: boolean }>(`/api/profiles/${encodeURIComponent(pid)}/activate`, 'POST'),

  addPage: (name = '') =>
    request<{ ok: boolean }>('/api/pages', 'POST', { name }),

  renamePage: (idx: number, name: string) =>
    request<{ ok: boolean }>(`/api/pages/${idx}`, 'PATCH', { name }),

  deletePage: (idx: number) =>
    request<{ ok: boolean }>(`/api/pages/${idx}`, 'DELETE'),

  activatePage: (idx: number) =>
    request<{ ok: boolean }>(`/api/pages/${idx}/activate`, 'POST'),

  updateSettings: (patch: {
    auto_switch?: boolean;
    sleep_timeout_min?: number;
    obs?: Partial<ObsConfig>;
    llm?: Partial<LlmConfig>;
    wallpaper?: string;
    screensaver?: string;
    start_with_windows?: boolean;
    lan_access?: boolean;
    open_in_browser?: boolean;
  }) => request<{ ok: boolean }>('/api/settings', 'PATCH', patch),

  openInBrowser: () => request<{ ok: boolean; url: string }>('/api/open-browser', 'POST'),

  uploadIcon: async (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    const res = await fetch('/api/icons/upload', { method: 'POST', body: fd });
    const data = await res.json().catch(() => ({ error: res.statusText }));
    if (!res.ok) throw new Error(data.error || 'Upload failed');
    return data as { ok: boolean; filename: string; url: string };
  },

  importIconPack: async (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    const res = await fetch('/api/icon-packs/import', { method: 'POST', body: fd });
    const data = await res.json().catch(() => ({ error: res.statusText }));
    if (!res.ok) throw new Error(data.error || 'Import failed');
    return data as { ok: boolean; pack: { id: string; name: string; count: number } };
  },

  getAudioDevices: () => request<{ devices: AudioDevice[] }>('/api/audio/devices'),

  getAudioSessions: () => request<{ sessions: AudioSession[] }>('/api/audio/sessions'),

  getCompanionInfo: () => request<CompanionNetworkInfo>('/api/network/companion'),

  getObsInfo: (obs?: Partial<ObsConfig>) =>
    request<ObsInfo>('/api/obs/info', 'POST', obs || {}),

  testLlm: (llm?: Partial<LlmConfig>) =>
    request<LlmTestResult>('/api/llm/test', 'POST', llm || {}),

  generatePythonCode: (payload: {
    instruction: string;
    existing_code?: string;
    mode?: 'action' | 'widget';
    last_error?: string;
  }) => request<{ ok: boolean; code: string }>('/api/llm/generate-code', 'POST', payload),

  generateWidget: (description: string, empty: boolean) =>
    request<{ ok: boolean; widget: ButtonWidget }>('/api/llm/generate-widget', 'POST', { description, empty }),

  generateSlot: (description: string, key?: number) =>
    request<{ ok: boolean; slot: SlotConfig }>('/api/llm/generate-slot', 'POST', { description, key }),

  generateProfile: (description: string) =>
    request<{ ok: boolean }>('/api/llm/generate-profile', 'POST', { description }),

  autoStylePage: (palette?: string) =>
    request<{ ok: boolean; updated: number }>('/api/llm/auto-style-page', 'POST', { palette: palette || '' }),

  importConfig: (config: StudioConfig) =>
    request<{ ok: boolean }>('/api/config/import', 'POST', config),

  clearLogs: () =>
    request<{ ok: boolean }>('/api/logs/clear', 'POST'),

  // Elgato Stream Deck Plugin System
  listPlugins: () => request<PluginsState>('/api/plugins'),

  importPlugin: async (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    const res = await fetch('/api/plugins/import', { method: 'POST', body: fd });
    const data = await res.json().catch(() => ({ error: res.statusText }));
    if (!res.ok) throw new Error(data.error || 'Plugin import failed');
    return data as { ok: boolean; plugin: InstalledPlugin };
  },

  scanExternalPlugins: () =>
    request<{ plugins: ExternalPluginCandidate[] }>('/api/plugins/scan-external'),

  importLocalPlugin: (path: string) =>
    request<{ ok: boolean; plugin: InstalledPlugin }>('/api/plugins/import-local', 'POST', { path }),

  setPluginEnabled: (pluginId: string, enabled: boolean) =>
    request<{ ok: boolean; plugin: InstalledPlugin }>(
      `/api/plugins/${encodeURIComponent(pluginId)}/enable`,
      'POST',
      { enabled },
    ),

  setPluginAutoStart: (pluginId: string, auto_start: boolean) =>
    request<{ ok: boolean; plugin: InstalledPlugin }>(
      `/api/plugins/${encodeURIComponent(pluginId)}/auto-start`,
      'POST',
      { auto_start },
    ),

  restartPlugin: (pluginId: string) =>
    request<{ ok: boolean; plugin: InstalledPlugin }>(
      `/api/plugins/${encodeURIComponent(pluginId)}/restart`,
      'POST',
    ),

  deletePlugin: (pluginId: string) =>
    request<{ ok: boolean }>(`/api/plugins/${encodeURIComponent(pluginId)}`, 'DELETE'),

  getPluginLogs: (pluginId: string) =>
    request<{ logs: PluginLogEntry[] }>(`/api/plugins/${encodeURIComponent(pluginId)}/logs`),

  refreshPluginRuntime: () =>
    request<{ ok: boolean; node: PluginNodeRuntime }>('/api/plugins/runtime/refresh', 'POST'),

  getOpenActionCatalog: (query = '', refresh = false) => {
    const qs = new URLSearchParams();
    if (query.trim()) qs.set('q', query.trim());
    if (refresh) qs.set('refresh', '1');
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return request<{ ok: boolean; plugins: OpenActionCatalogItem[]; count: number }>(
      `/api/plugins/catalog${suffix}`,
    );
  },

  checkPluginUpdate: (id: string) =>
    request<{ current: string; latest: string; available: boolean; digest: string; source: string; author: string }>(
      '/api/plugins/updates/check', 'POST', { id }),

  applyPluginUpdate: (id: string, digest: string) =>
    request<{ latest: string }>('/api/plugins/updates/apply', 'POST', { id, digest }),

  installOpenActionPlugin: (id: string) =>
    request<{ ok: boolean; plugin: InstalledPlugin }>('/api/plugins/catalog/install', 'POST', { id }),

  getPluginPiBootstrap: (
    pluginId: string,
    payload: {
      action_uuid: string;
      context_id: string;
      slot_key: number;
      settings: Record<string, unknown>;
    },
  ) =>
    request<PluginPiBootstrap>(
      `/api/plugins/${encodeURIComponent(pluginId)}/pi-bootstrap`,
      'POST',
      payload,
    ),
};
