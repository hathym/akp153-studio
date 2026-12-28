import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Bell,
  Box,
  Cpu,
  Download,
  ExternalLink,
  Eye,
  EyeOff,
  GitFork,
  ImageOff,
  List,
  Palette,
  Plug,
  Puzzle,
  Radio,
  Server,
  Smartphone,
  Sparkles,
  Terminal,
  Zap,
} from 'lucide-react';
import {
  ACCENT_PRESETS,
  Badge,
  Button,
  CopyButton,
  Dialog,
  ExpressionScope,
  FileUpload,
  FormField,
  Input,
  NumberField,
  SegmentedControl,
  Select,
  Slider,
  Surface,
  Switch,
  Text,
  Textarea,
  useTheme,
  type ExpressionLevel,
  type ThemeMode,
} from '@mercuryui/ui';
import { studioApi } from '../api/studioApi';
import { LLM_PROVIDER_PRESETS } from '../constants/studio';
import type {
  CompanionNetworkInfo,
  LlmConfig,
  LlmTestResult,
  ObsConfig,
  ObsInfo,
  ObsTallyState,
  PluginsState,
  StudioConfig,
} from '../types/studio';
import { PluginManagerPanel } from './PluginManagerPanel';
import { LiveDeckSettings } from './LiveDeckSettings';

export type SettingsTab = 'general' | 'ai' | 'integrations' | 'live-deck' | 'plugins' | 'appearance';

const settingsSections = [
  { value: 'general', label: 'General', icon: Cpu },
  { value: 'ai', label: 'AI / LLM', icon: Sparkles },
  { value: 'integrations', label: 'Integrations', icon: Plug },
  { value: 'live-deck', label: 'Live Deck', icon: Bell },
  { value: 'plugins', label: 'Plugins', icon: Puzzle },
  { value: 'appearance', label: 'Appearance', icon: Palette },
] as const;

function isValidHttpUrl(raw: string): boolean {
  const s = raw.trim();
  if (!/^https?:\/\/[^/\s]+/i.test(s)) return false;
  try {
    const u = new URL(s);
    return Boolean(u.hostname);
  } catch {
    return false;
  }
}

function isLocalOrLanUrl(raw: string): boolean {
  try {
    const u = new URL(raw.trim());
    const h = u.hostname.toLowerCase();
    return (
      h === 'localhost' ||
      h === '127.0.0.1' ||
      h === '0.0.0.0' ||
      h.endsWith('.local') ||
      h.endsWith('.lan') ||
      !h.includes('.') ||
      /^10\./.test(h) ||
      /^192\.168\./.test(h) ||
      /^172\.(1[6-9]|2\d|3[01])\./.test(h)
    );
  } catch {
    return false;
  }
}

function LlmProviderIcon({ id, size = 15 }: { id: string; size?: number }) {
  switch (id) {
    case 'openai':
      return (
        <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="#10a37f" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M12 3a4.5 4.5 0 0 1 3.9 2.25l3.1 5.37a4.5 4.5 0 0 1 0 4.5L15.9 20.5A4.5 4.5 0 0 1 12 22.75a4.5 4.5 0 0 1-3.9-2.25L5 15.12a4.5 4.5 0 0 1 0-4.5L8.1 5.25A4.5 4.5 0 0 1 12 3Z" />
          <circle cx="12" cy="12.8" r="2.6" />
        </svg>
      );
    case 'ollama':
      return <Terminal size={size} color="#E5F5BC" aria-hidden="true" />;
    case 'lmstudio':
      return <Box size={size} color="#B8B8FF" aria-hidden="true" />;
    case 'openrouter':
      return <GitFork size={size} color="#AFE4FF" aria-hidden="true" />;
    case 'groq':
      return <Zap size={size} color="#FF784F" aria-hidden="true" />;
    case 'gemini':
      return (
        <svg width={size} height={size} viewBox="0 0 24 24" fill="#8AB4F8" aria-hidden="true">
          <path d="M12 2c.7 5.2 4.8 9.3 10 10-5.2.7-9.3 4.8-10 10-.7-5.2-4.8-9.3-10-10 5.2-.7 9.3-4.8 10-10Z" />
        </svg>
      );
    default:
      return <Server size={size} color="#a1a1aa" aria-hidden="true" />;
  }
}

interface SettingsDialogProps {
  onDiagnostics?: () => void;
  onLiveGuide?: () => void;
  onLiveLab?: (mode: 'notification' | 'webhook') => void;
  onLiveCanvas?: () => void;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  initialTab?: SettingsTab;
  config: StudioConfig;
  startWithWindows: boolean;
  obsTally?: ObsTallyState;
  pluginsState?: PluginsState;
  onNotify?: (message: string, tone?: 'accent' | 'danger' | 'neutral') => void;
  onOpenCompanion: () => void;
  onUpdateSettings: (patch: {
    auto_switch?: boolean;
    sleep_timeout_min?: number;
    obs?: Partial<ObsConfig>;
    llm?: Partial<LlmConfig>;
    wallpaper?: string;
    screensaver?: string;
    start_with_windows?: boolean;
    lan_access?: boolean;
    open_in_browser?: boolean;
  }) => void;
  onUploadBackdrop: (kind: 'wallpaper' | 'screensaver', file: File) => Promise<void>;
  onImportConfig: (file: File) => Promise<void>;
}

export function SettingsDialog({
  onDiagnostics,
  onLiveGuide,
  onLiveLab,
  onLiveCanvas,
  open,
  onOpenChange,
  initialTab = 'general',
  config,
  startWithWindows,
  obsTally,
  pluginsState,
  onNotify,
  onOpenCompanion,
  onUpdateSettings,
  onUploadBackdrop,
  onImportConfig,
}: SettingsDialogProps) {
  const {
    theme,
    setTheme,
    accent,
    setAccent,
    expression,
    setExpression,
    sound,
    setSound,
    resolvedTheme,
  } = useTheme();

  const [backups, setBackups] = useState<string[]>([]);
  const [activeTab, setActiveTab] = useState<SettingsTab>(initialTab);

  const obs = config.obs || { host: '127.0.0.1', port: 4455, password: '', tally_enabled: false };
  useEffect(() => {
    if (open && activeTab === 'appearance') {
      studioApi.listBackups().then((res) => setBackups(res.backups))
        .catch((err) => onNotify?.(err.message, 'danger'));
    }
  }, [open, activeTab]);

  const restore = async (name: string) => {
    if (!window.confirm('Replace all profiles and settings with this local backup? Studio will back up the current configuration first.')) return;
    try {
      await studioApi.restoreBackup(name);
      onOpenChange(false);
      onNotify?.('Restored local backup', 'accent');
    } catch (err) {
      onNotify?.(err instanceof Error ? err.message : 'Restore failed', 'danger');
    }
  };

  const [obsHost, setObsHost] = useState(obs.host);
  const [obsPort, setObsPort] = useState(obs.port);
  const [obsPass, setObsPass] = useState(obs.password);
  const [obsTesting, setObsTesting] = useState(false);
  const [obsResult, setObsResult] = useState<ObsInfo | null>(null);
  const [companionInfo, setCompanionInfo] = useState<CompanionNetworkInfo | null>(null);

  const llm = config.llm || {
    base_url: 'https://api.openai.com/v1',
    api_key: '',
    model: 'gpt-4o-mini',
    vision_model: '',
    temperature: 0.3,
    max_tokens: 1024,
    system_prompt: '',
  };
  const [llmBaseUrl, setLlmBaseUrl] = useState(llm.base_url);
  const [llmApiKey, setLlmApiKey] = useState(llm.api_key);
  const [showApiKey, setShowApiKey] = useState(false);
  const [llmModel, setLlmModel] = useState(llm.model);
  const [llmVisionModel, setLlmVisionModel] = useState(llm.vision_model);
  const [llmTemp, setLlmTemp] = useState(llm.temperature);
  const [llmMaxTokens, setLlmMaxTokens] = useState(llm.max_tokens);
  const [llmMaxTokensStr, setLlmMaxTokensStr] = useState(String(llm.max_tokens ?? 1024));
  const [llmSysPrompt, setLlmSysPrompt] = useState(llm.system_prompt);
  const [llmTesting, setLlmTesting] = useState(false);
  const [llmResult, setLlmResult] = useState<LlmTestResult | null>(null);
  const [customModelMode, setCustomModelMode] = useState(false);
  const [customVisionMode, setCustomVisionMode] = useState(false);
  const lastFetchedKeyRef = useRef<string>('');
  const fetchSeqRef = useRef<number>(0);

  useEffect(() => {
    if (open) {
      setActiveTab(initialTab);
    } else {
      lastFetchedKeyRef.current = '';
      setCustomModelMode(false);
      setCustomVisionMode(false);
    }
  }, [open, initialTab]);

  useEffect(() => {
    if (open) {
      setObsHost(obs.host);
      setObsPort(obs.port);
      setObsPass(obs.password);
    }
  }, [open, obs.host, obs.port, obs.password]);

  useEffect(() => {
    if (open) {
      setLlmBaseUrl(llm.base_url);
      setLlmApiKey(llm.api_key);
      setLlmModel(llm.model);
      setLlmVisionModel(llm.vision_model);
      setLlmTemp(llm.temperature);
      setLlmMaxTokens(llm.max_tokens);
      setLlmMaxTokensStr(String(llm.max_tokens ?? 1024));
      setLlmSysPrompt(llm.system_prompt);
      studioApi.getCompanionInfo().then(setCompanionInfo).catch(() => {});
    }
  }, [open, llm.base_url, llm.api_key, llm.model, llm.vision_model, llm.temperature, llm.max_tokens, llm.system_prompt]);

  const saveLlmPatch = useCallback(
    (patch: Partial<LlmConfig>) => {
      onUpdateSettings({ llm: patch });
    },
    [onUpdateSettings],
  );

  const runFetchModels = useCallback(
    async (
      baseUrl: string,
      apiKey: string,
      opts?: { saveBefore?: boolean; curModel?: string },
    ) => {
      const seq = ++fetchSeqRef.current;
      const cacheKey = `${baseUrl.trim()}|${apiKey.trim()}`;
      lastFetchedKeyRef.current = cacheKey;
      setLlmTesting(true);
      const snapshot: LlmConfig = {
        base_url: baseUrl,
        api_key: apiKey,
        model: opts?.curModel ?? llmModel,
        vision_model: llmVisionModel,
        temperature: llmTemp,
        max_tokens: llmMaxTokens,
        system_prompt: llmSysPrompt,
      };
      if (opts?.saveBefore) {
        saveLlmPatch(snapshot);
      }
      try {
        const res = await studioApi.testLlm(snapshot);
        if (seq !== fetchSeqRef.current) return;
        setLlmResult(res);
        if (res.ok && res.models.length > 0) {
          const activeModel = (opts?.curModel ?? llmModel).trim();
          if (!activeModel || activeModel === 'local-model') {
            setLlmModel(res.models[0]);
            saveLlmPatch({ model: res.models[0] });
          }
        }
      } finally {
        if (seq === fetchSeqRef.current) {
          setLlmTesting(false);
        }
      }
    },
    [llmModel, llmVisionModel, llmTemp, llmMaxTokens, llmSysPrompt, saveLlmPatch],
  );

  // Auto-fetch models whenever Base URL & API Key (or local/LAN URL) are filled
  useEffect(() => {
    if (!open || activeTab !== 'ai') return;
    const base = llmBaseUrl.trim();
    const key = llmApiKey.trim();
    if (!isValidHttpUrl(base)) return;
    if (!key && !isLocalOrLanUrl(base)) return;
    const cacheKey = `${base}|${key}`;
    if (lastFetchedKeyRef.current === cacheKey) return;

    const timer = window.setTimeout(() => {
      void runFetchModels(base, key, { curModel: llmModel });
    }, 550);
    return () => window.clearTimeout(timer);
  }, [open, activeTab, llmBaseUrl, llmApiKey, llmModel, runFetchModels]);

  const modelOptions = useMemo(() => {
    const set = new Set<string>();
    if (llmResult?.models) {
      for (const m of llmResult.models) {
        if (m) set.add(m);
      }
    }
    if (llmModel.trim()) set.add(llmModel.trim());
    return Array.from(set);
  }, [llmResult, llmModel]);

  const visionModelOptions = useMemo(() => {
    const set = new Set<string>(modelOptions);
    if (llmVisionModel.trim()) set.add(llmVisionModel.trim());
    return Array.from(set);
  }, [modelOptions, llmVisionModel]);

  const testLlm = async () => {
    lastFetchedKeyRef.current = '';
    await runFetchModels(llmBaseUrl, llmApiKey, { saveBefore: true, curModel: llmModel });
  };

  const testObs = async () => {
    setObsTesting(true);
    try {
      onUpdateSettings({ obs: { host: obsHost, port: obsPort, password: obsPass } });
      const info = await studioApi.getObsInfo({ host: obsHost, port: obsPort, password: obsPass });
      setObsResult(info);
    } finally {
      setObsTesting(false);
    }
  };

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Backdrop />
        <Dialog.Popup className="studio-dialog-popup studio-settings-popup">
          <Dialog.Title>Studio Settings</Dialog.Title>
          <Dialog.Description>Manage hardware, Live Deck, integrations and appearance.</Dialog.Description>

          <div className="studio-settings-layout">
            <nav className="studio-settings-tabs live-tabs" aria-label="Settings sections">
              {settingsSections.map(({ value, label, icon: Icon }) => <button key={value} type="button"
                aria-current={activeTab === value ? 'page' : undefined} onClick={() => setActiveTab(value)}>
                <Icon size={16} />{label}
              </button>)}
            </nav>
          <div key={activeTab} className="params-stack studio-settings-body">
            {activeTab === 'live-deck' && open &&
              <LiveDeckSettings onOpenGuide={onLiveGuide} onOpenLab={onLiveLab} onOpenCanvas={onLiveCanvas} />}
            {activeTab === 'general' && (
              <>
                {onDiagnostics && (
                  <Button size="sm" variant="neutral" onClick={onDiagnostics}>
                    Setup, diagnostics and Studio updates
                  </Button>
                )}
                {/* Hardware & Startup */}
                <Surface tone="subtle" radius="md" padding={14} className="params-stack">
                  <Text size="xs" weight="semibold" tone="muted">
                    HARDWARE &amp; SYSTEM
                  </Text>

                  <label className="studio-switch-row">
                    <Switch
                      checked={Boolean(config.auto_switch)}
                      onCheckedChange={(checked) => onUpdateSettings({ auto_switch: checked })}
                    />
                    <span>Auto-switch profiles when matching app is focused</span>
                  </label>

                  <label className="studio-switch-row">
                    <Switch
                      checked={startWithWindows}
                      onCheckedChange={(checked) => onUpdateSettings({ start_with_windows: checked })}
                    />
                    <span>Start AKP153 Studio in system tray on login</span>
                  </label>

                  <label className="studio-switch-row">
                    <Switch
                      checked={Boolean(config.open_in_browser)}
                      onCheckedChange={(checked) => onUpdateSettings({ open_in_browser: checked })}
                    />
                    <span>Launch in default browser instead of native desktop window (next launch)</span>
                  </label>

                  <div className="studio-inline-row-between">
                    <Text size="xs" tone="muted">
                      Open the current Studio session in your system default browser.
                    </Text>
                    <Button
                      size="sm"
                      variant="neutral"
                      leftIcon={<ExternalLink size={13} />}
                      onClick={() => void studioApi.openInBrowser()}
                    >
                      Open in Browser
                    </Button>
                  </div>

                  <FormField label="Idle Auto-Sleep (minutes, 0 = never)">
                    <NumberField
                      aria-label="Idle auto-sleep minutes"
                      min={0}
                      max={240}
                      step={1}
                      value={config.sleep_timeout_min || 0}
                      onValueChange={(val) => onUpdateSettings({ sleep_timeout_min: val ?? 0 })}
                    />
                  </FormField>
                </Surface>

                {/* Full-Deck Wallpaper & Sleep Screensaver */}
                <Surface tone="subtle" radius="md" padding={14} className="params-stack">
                  <Text size="xs" weight="semibold" tone="muted">
                    DECK WALLPAPER &amp; SLEEP SCREENSAVER
                  </Text>

                  <div className="studio-field-row">
                    <FormField label="Deck Wallpaper (empty keys)">
                      <div className="studio-upload-bar">
                        <FileUpload
                          accept="image/*"
                          label={config.wallpaper ? 'Replace' : 'Upload'}
                          onFilesChange={(files) => {
                            if (files[0]) void onUploadBackdrop('wallpaper', files[0]);
                          }}
                        />
                        {config.wallpaper && (
                          <Button
                            size="sm"
                            variant="ghost"
                            leftIcon={<ImageOff size={13} />}
                            onClick={() => onUpdateSettings({ wallpaper: '' })}
                          >
                            Clear
                          </Button>
                        )}
                      </div>
                      {config.wallpaper && (
                        <Text size="xs" tone="muted">
                          Active: {config.wallpaper}
                        </Text>
                      )}
                    </FormField>

                    <FormField label="Sleep Screensaver">
                      <div className="studio-upload-bar">
                        <FileUpload
                          accept="image/*"
                          label={config.screensaver ? 'Replace' : 'Upload'}
                          onFilesChange={(files) => {
                            if (files[0]) void onUploadBackdrop('screensaver', files[0]);
                          }}
                        />
                        {config.screensaver && (
                          <Button
                            size="sm"
                            variant="ghost"
                            leftIcon={<ImageOff size={13} />}
                            onClick={() => onUpdateSettings({ screensaver: '' })}
                          >
                            Clear
                          </Button>
                        )}
                      </div>
                      {config.screensaver && (
                        <Text size="xs" tone="muted">
                          Active: {config.screensaver}
                        </Text>
                      )}
                    </FormField>
                  </div>
                </Surface>
              </>
            )}

            {activeTab === 'ai' && (
              <Surface tone="subtle" radius="md" padding={14} className="params-stack">
                <div className="studio-inline-row-between">
                  <Text size="xs" weight="semibold" tone="muted">
                    AI / OPENAI-COMPATIBLE LLM
                  </Text>
                  {llmTesting ? (
                    <Badge tone="info" size="sm">
                      Fetching models…
                    </Badge>
                  ) : (
                    llmResult && (
                      <Badge tone={llmResult.ok ? 'success' : 'danger'} size="sm">
                        {llmResult.ok
                          ? `Connected · ${llmResult.models.length} model(s)`
                          : llmResult.error?.slice(0, 44) || 'Failed'}
                      </Badge>
                    )
                  )}
                </div>

                {(() => {
                  const matchedPreset = LLM_PROVIDER_PRESETS.find(
                    (p) => llmBaseUrl.trim().replace(/\/$/, '') === p.base_url.replace(/\/$/, ''),
                  );
                  const activeProviderId = matchedPreset?.id ?? 'custom';
                  const activeProviderLabel = matchedPreset?.label ?? 'Custom OpenAI-Compatible';
                  return (
                    <FormField label="Provider">
                      <ExpressionScope level="essential">
                        <Select.Root
                          value={activeProviderId}
                          onValueChange={(val) => {
                            if (!val) return;
                            if (val === 'custom') {
                              setLlmBaseUrl('');
                              return;
                            }
                            const preset = LLM_PROVIDER_PRESETS.find((p) => p.id === val);
                            if (!preset) return;
                            setLlmBaseUrl(preset.base_url);
                            setLlmModel(preset.model);
                            setLlmVisionModel(preset.vision_model);
                            saveLlmPatch({
                              base_url: preset.base_url,
                              model: preset.model,
                              vision_model: preset.vision_model,
                            });
                          }}
                        >
                          <Select.Trigger className="studio-full-select" aria-label="LLM provider">
                            <Select.Value>
                              <span className="studio-select-with-icon">
                                <LlmProviderIcon id={activeProviderId} size={15} />
                                <span>{activeProviderLabel}</span>
                              </span>
                            </Select.Value>
                            <Select.Icon />
                          </Select.Trigger>
                          <Select.Portal>
                            <Select.Positioner sideOffset={8} className="studio-select-over-dialog">
                              <Select.Popup className="studio-select-popup-full">
                                <Select.List>
                                  {LLM_PROVIDER_PRESETS.map((p) => (
                                    <Select.Item key={p.id} value={p.id}>
                                      <Select.ItemText>
                                        <span className="studio-action-opt">
                                          <span className="studio-select-with-icon">
                                            <LlmProviderIcon id={p.id} size={15} />
                                            <span>{p.label}</span>
                                          </span>
                                          <span className="studio-action-cat">{p.tag}</span>
                                        </span>
                                      </Select.ItemText>
                                      <Select.ItemIndicator />
                                    </Select.Item>
                                  ))}
                                  <Select.Item value="custom">
                                    <Select.ItemText>
                                      <span className="studio-action-opt">
                                        <span className="studio-select-with-icon">
                                          <LlmProviderIcon id="custom" size={15} />
                                          <span>Custom OpenAI-Compatible</span>
                                        </span>
                                        <span className="studio-action-cat">Custom /v1</span>
                                      </span>
                                    </Select.ItemText>
                                    <Select.ItemIndicator />
                                  </Select.Item>
                                </Select.List>
                              </Select.Popup>
                            </Select.Positioner>
                          </Select.Portal>
                        </Select.Root>
                      </ExpressionScope>
                    </FormField>
                  );
                })()}

                <div className="studio-field-row">
                  <FormField label="Base URL (OpenAI /v1)">
                    <Input
                      value={llmBaseUrl}
                      placeholder="https://api.openai.com/v1"
                      onChange={(e) => setLlmBaseUrl(e.target.value)}
                      onBlur={() => saveLlmPatch({ base_url: llmBaseUrl })}
                    />
                  </FormField>

                  <FormField label="API Key (blank for local)">
                    <div className="studio-hotkey-row">
                      <Input
                        type={showApiKey ? 'text' : 'password'}
                        value={llmApiKey}
                        placeholder="sk-..."
                        onChange={(e) => setLlmApiKey(e.target.value)}
                        onBlur={() => saveLlmPatch({ api_key: llmApiKey })}
                      />
                      <Button
                        type="button"
                        size="sm"
                        variant="ghost"
                        aria-label={showApiKey ? 'Hide API key' : 'Show API key'}
                        onClick={() => setShowApiKey((s) => !s)}
                      >
                        {showApiKey ? <EyeOff size={14} /> : <Eye size={14} />}
                      </Button>
                    </div>
                  </FormField>
                </div>

                <div className="studio-field-row">
                  <FormField label="Model">
                    {customModelMode ? (
                      <div className="studio-hotkey-row">
                        <Input
                          value={llmModel}
                          placeholder="gpt-4o-mini, llama3.2…"
                          onChange={(e) => setLlmModel(e.target.value)}
                          onBlur={() => saveLlmPatch({ model: llmModel })}
                        />
                        <Button
                          type="button"
                          size="sm"
                          variant="ghost"
                          aria-label="Choose model from dropdown"
                          onClick={() => setCustomModelMode(false)}
                        >
                          <List size={14} />
                        </Button>
                      </div>
                    ) : (
                      <ExpressionScope level="essential">
                        <Select.Root
                          value={llmModel || ''}
                          onValueChange={(val) => {
                            if (!val) return;
                            if (val === '__custom__') {
                              setCustomModelMode(true);
                              return;
                            }
                            setLlmModel(val);
                            saveLlmPatch({ model: val });
                          }}
                        >
                          <Select.Trigger
                            className="studio-full-select studio-model-select-trigger"
                            aria-label="LLM model"
                          >
                            <Select.Value>
                              <span className="studio-select-truncate">
                                {llmModel || (llmTesting ? 'Fetching models…' : 'Select model…')}
                              </span>
                            </Select.Value>
                            <Select.Icon />
                          </Select.Trigger>
                          <Select.Portal>
                            <Select.Positioner sideOffset={8} className="studio-select-over-dialog">
                              <Select.Popup className="studio-select-popup-model">
                                <Select.List>
                                  {modelOptions.map((m) => (
                                    <Select.Item key={m} value={m}>
                                      <Select.ItemText>
                                        <span className="studio-model-opt-text">{m}</span>
                                      </Select.ItemText>
                                      <Select.ItemIndicator />
                                    </Select.Item>
                                  ))}
                                  <Select.Item value="__custom__">
                                    <Select.ItemText>
                                      <span className="studio-action-cat">Enter custom model ID…</span>
                                    </Select.ItemText>
                                    <Select.ItemIndicator />
                                  </Select.Item>
                                </Select.List>
                              </Select.Popup>
                            </Select.Positioner>
                          </Select.Portal>
                        </Select.Root>
                      </ExpressionScope>
                    )}
                  </FormField>

                  <FormField label="Vision Model (optional)">
                    {customVisionMode ? (
                      <div className="studio-hotkey-row">
                        <Input
                          value={llmVisionModel}
                          placeholder="Fallback to Model"
                          onChange={(e) => setLlmVisionModel(e.target.value)}
                          onBlur={() => saveLlmPatch({ vision_model: llmVisionModel })}
                        />
                        <Button
                          type="button"
                          size="sm"
                          variant="ghost"
                          aria-label="Choose vision model from dropdown"
                          onClick={() => setCustomVisionMode(false)}
                        >
                          <List size={14} />
                        </Button>
                      </div>
                    ) : (
                      <ExpressionScope level="essential">
                        <Select.Root
                          value={llmVisionModel || '__same__'}
                          onValueChange={(val) => {
                            if (!val) return;
                            if (val === '__custom__') {
                              setCustomVisionMode(true);
                              return;
                            }
                            const next = val === '__same__' ? '' : val;
                            setLlmVisionModel(next);
                            saveLlmPatch({ vision_model: next });
                          }}
                        >
                          <Select.Trigger
                            className="studio-full-select studio-model-select-trigger"
                            aria-label="LLM vision model"
                          >
                            <Select.Value>
                              <span className="studio-select-truncate">
                                {llmVisionModel || 'Same as Model'}
                              </span>
                            </Select.Value>
                            <Select.Icon />
                          </Select.Trigger>
                          <Select.Portal>
                            <Select.Positioner sideOffset={8} className="studio-select-over-dialog">
                              <Select.Popup className="studio-select-popup-model">
                                <Select.List>
                                  <Select.Item value="__same__">
                                    <Select.ItemText>
                                      <span className="studio-action-cat">Same as Model (fallback)</span>
                                    </Select.ItemText>
                                    <Select.ItemIndicator />
                                  </Select.Item>
                                  {visionModelOptions.map((m) => (
                                    <Select.Item key={m} value={m}>
                                      <Select.ItemText>
                                        <span className="studio-model-opt-text">{m}</span>
                                      </Select.ItemText>
                                      <Select.ItemIndicator />
                                    </Select.Item>
                                  ))}
                                  <Select.Item value="__custom__">
                                    <Select.ItemText>
                                      <span className="studio-action-cat">Enter custom vision model…</span>
                                    </Select.ItemText>
                                    <Select.ItemIndicator />
                                  </Select.Item>
                                </Select.List>
                              </Select.Popup>
                            </Select.Positioner>
                          </Select.Portal>
                        </Select.Root>
                      </ExpressionScope>
                    )}
                  </FormField>
                </div>

                <div className="studio-field-row">
                  <Slider
                    label="Temperature"
                    value={llmTemp}
                    min={0}
                    max={1.5}
                    step={0.05}
                    formatValue={(v) => v.toFixed(2)}
                    onValueChange={(v) => {
                      const next = Array.isArray(v) ? v[0] : v;
                      setLlmTemp(next);
                      saveLlmPatch({ temperature: next });
                    }}
                  />

                  <FormField label="Max Tokens">
                    <Input
                      type="number"
                      aria-label="LLM max tokens"
                      min={32}
                      max={131072}
                      step={1}
                      placeholder="1024"
                      value={llmMaxTokensStr}
                      onChange={(e) => {
                        setLlmMaxTokensStr(e.target.value);
                        const parsed = Number.parseInt(e.target.value, 10);
                        if (!Number.isNaN(parsed) && parsed > 0) {
                          setLlmMaxTokens(parsed);
                        }
                      }}
                      onBlur={() => {
                        const parsed = Number.parseInt(llmMaxTokensStr, 10);
                        const clamped = Number.isNaN(parsed)
                          ? 1024
                          : Math.max(32, Math.min(131072, parsed));
                        setLlmMaxTokens(clamped);
                        setLlmMaxTokensStr(String(clamped));
                        saveLlmPatch({ max_tokens: clamped });
                      }}
                    />
                  </FormField>
                </div>

                <FormField label="Global System Prompt (optional)">
                  <Textarea
                    rows={2}
                    autoGrow={false}
                    value={llmSysPrompt}
                    placeholder="Optional default instructions applied to AI actions…"
                    onChange={(e) => setLlmSysPrompt(e.target.value)}
                    onBlur={() => saveLlmPatch({ system_prompt: llmSysPrompt })}
                  />
                </FormField>

                <div className="studio-inline-row-between">
                  <Text size="xs" tone="muted">
                    Powers AI Keys, Screen Vision, Python Copilot, and Deck Generator.
                  </Text>
                  <Button
                    type="button"
                    size="sm"
                    variant="accent"
                    loading={llmTesting}
                    leftIcon={<Sparkles size={14} />}
                    onClick={() => void testLlm()}
                  >
                    Test &amp; Fetch Models
                  </Button>
                </div>
              </Surface>
            )}

            {activeTab === 'integrations' && (
              <>
                {/* OBS Studio WebSocket */}
                <Surface tone="subtle" radius="md" padding={14} className="params-stack">
                  <div className="studio-inline-row-between">
                    <Text size="xs" weight="semibold" tone="muted">
                      OBS STUDIO WEBSOCKET V5
                    </Text>
                    {obsResult && (
                      <Badge tone={obsResult.connected ? 'success' : 'danger'} size="sm">
                        {obsResult.connected
                          ? `Connected · OBS ${obsResult.obs_version}`
                          : obsResult.error || 'Failed'}
                      </Badge>
                    )}
                  </div>

                  <div className="studio-field-row">
                    <FormField label="Host">
                      <Input
                        value={obsHost}
                        placeholder="127.0.0.1"
                        onChange={(e) => setObsHost(e.target.value)}
                        onBlur={() => onUpdateSettings({ obs: { host: obsHost } })}
                      />
                    </FormField>
                    <FormField label="Port">
                      <NumberField
                        aria-label="OBS WebSocket port"
                        min={1}
                        max={65535}
                        value={obsPort}
                        onValueChange={(v) => {
                          const next = v ?? 4455;
                          setObsPort(next);
                          onUpdateSettings({ obs: { port: next } });
                        }}
                      />
                    </FormField>
                  </div>

                  <div className="studio-hotkey-row">
                    <Input
                      type="password"
                      value={obsPass}
                      placeholder="OBS WebSocket password (optional)"
                      onChange={(e) => setObsPass(e.target.value)}
                      onBlur={() => onUpdateSettings({ obs: { password: obsPass } })}
                    />
                    <Button
                      type="button"
                      size="sm"
                      variant="neutral"
                      loading={obsTesting}
                      leftIcon={<Radio size={14} />}
                      onClick={() => void testObs()}
                    >
                      Test OBS
                    </Button>
                  </div>

                  <label className="studio-switch-row">
                    <Switch
                      checked={Boolean(obs.tally_enabled)}
                      onCheckedChange={(checked) => onUpdateSettings({ obs: { tally_enabled: checked } })}
                    />
                    <span>
                      Live OBS Tally Sync (auto-highlight REC / LIVE / active scene / audio mute / chapters)
                      {obsTally?.connected && ' · Connected'}
                    </span>
                  </label>
                </Surface>

                {/* Wireless Phone / Tablet Companion Mode */}
                <Surface tone="subtle" radius="md" padding={14} className="params-stack">
                  <div className="studio-inline-row-between">
                    <Text size="xs" weight="semibold" tone="muted">
                      WIRELESS PHONE / TABLET COMPANION
                    </Text>
                    <Button
                      type="button"
                      size="sm"
                      variant="neutral"
                      leftIcon={<Smartphone size={14} />}
                      onClick={() => {
                        onOpenChange(false);
                        onOpenCompanion();
                      }}
                    >
                      Touch Deck
                    </Button>
                  </div>

                  <label className="studio-switch-row">
                    <Switch
                      checked={Boolean(config.lan_access)}
                      onCheckedChange={(checked) => onUpdateSettings({ lan_access: checked })}
                    />
                    <span>Bind on LAN (0.0.0.0) for phones/tablets on same Wi-Fi (restart Studio to apply)</span>
                  </label>

                  {companionInfo && (
                    <div className="studio-companion-qr-row">
                      <div className="studio-qr-box" aria-label="Companion QR Code">
                        <img
                          src={`data:image/svg+xml;utf8,${encodeURIComponent(companionInfo.qr_svg)}`}
                          alt="Companion QR Code"
                          style={{ width: '100%', height: '100%', display: 'block' }}
                        />
                      </div>
                      <div className="studio-qr-meta">
                        <Text size="xs" weight="semibold">
                          Scan on Phone or Tablet
                        </Text>
                        <Text size="xs" tone="muted" className="studio-qr-url">
                          {companionInfo.companion_url}
                        </Text>
                        <CopyButton value={companionInfo.companion_url} label="Copy URL" size="sm" />
                      </div>
                    </div>
                  )}
                </Surface>
              </>
            )}

            {activeTab === 'plugins' && (
              <PluginManagerPanel pluginsState={pluginsState} onNotify={onNotify} />
            )}

            {activeTab === 'appearance' && (
              <>
                {/* MercuryUI Appearance */}
                <Surface tone="subtle" radius="md" padding={14} className="params-stack">
                  <Text size="xs" weight="semibold" tone="muted">
                    MERCURYUI APPEARANCE
                  </Text>

                  <FormField label="Theme Polarity">
                    <SegmentedControl
                      size="sm"
                      aria-label="Theme polarity"
                      value={theme}
                      onValueChange={(val) => setTheme(val as ThemeMode)}
                      options={[
                        { value: 'dark', label: 'Dark (Ink)' },
                        { value: 'light', label: 'Light (Milk)' },
                        { value: 'system', label: 'System' },
                      ]}
                    />
                  </FormField>

                  <FormField label="Accent Material">
                    <div className="studio-accent-swatches">
                      {ACCENT_PRESETS.map((preset) => {
                        const swatchColor =
                          resolvedTheme === 'dark' ? preset.swatchDark : preset.swatchLight;
                        return (
                          <button
                            key={preset.id}
                            type="button"
                            title={preset.label}
                            aria-label={`Accent ${preset.label}`}
                            aria-pressed={accent === preset.id}
                            className={`studio-accent-dot${accent === preset.id ? ' active' : ''}`}
                            style={{ backgroundColor: swatchColor }}
                            onClick={() => setAccent(preset.id)}
                          />
                        );
                      })}
                    </div>
                  </FormField>

                  <FormField label="Expression Level">
                    <SegmentedControl
                      size="sm"
                      aria-label="Mercury expression level"
                      value={expression}
                      onValueChange={(val) => setExpression(val as ExpressionLevel)}
                      options={[
                        { value: 'essential', label: 'Essential' },
                        { value: 'expressive', label: 'Expressive' },
                        { value: 'experimental', label: 'Experimental' },
                      ]}
                    />
                  </FormField>

                  <label className="studio-switch-row">
                    <Switch checked={sound} onCheckedChange={setSound} />
                    <span>Tactile Web Audio micro-sounds</span>
                  </label>
                </Surface>

                {/* Backup & Restore */}
                <Surface tone="subtle" radius="md" padding={14} className="params-stack">
                  <Text size="xs" weight="semibold" tone="muted">
                    CONFIGURATION BACKUP (JSON)
                  </Text>
                  <Text size="xs" tone="muted">JSON exports omit the pairing token, OBS password and AI key. Local backups include them.</Text>
                  {backups.map((name) => (
                    <Button key={name} size="sm" variant="neutral" onClick={() => void restore(name)}>
                      Restore {new Date(Number(name.slice(7, -5)) / 1e6).toLocaleString()}
                    </Button>
                  ))}
                  <div className="studio-backup-actions">
                    <Button
                      variant="neutral"
                      size="sm"
                      leftIcon={<Download size={14} />}
                      onClick={() => {
                        void studioApi.exportConfig().catch((err) => {
                          onNotify?.(err instanceof Error ? err.message : 'Export failed', 'danger');
                        });
                      }}
                    >
                      Export JSON
                    </Button>
                    <FileUpload
                      accept=".json,application/json"
                      label="Import JSON"
                      onFilesChange={(files) => {
                        const f = files[0];
                        if (f) void onImportConfig(f);
                      }}
                    />
                  </div>
                </Surface>
              </>
            )}
          </div>

          </div>
          <Dialog.Actions>
            <Dialog.Close render={<Button variant="accent">Done</Button>} />
          </Dialog.Actions>
        </Dialog.Popup>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
