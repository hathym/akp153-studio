import { useEffect, useState, type ReactNode } from 'react';
import {
  Activity,
  AppWindow,
  ArrowDownToLine,
  ArrowUpFromLine,
  BatteryCharging,
  Bell,
  Bookmark,
  Calendar,
  Camera,
  Clipboard,
  Clock,
  CloudSun,
  Code2,
  Cpu,
  Disc3,
  Eye,
  FolderOpen,
  Globe,
  HardDrive,
  Headphones,
  Keyboard,
  Layers,
  Lock,
  Maximize2,
  MemoryStick,
  MicOff,
  Minimize2,
  Monitor,
  Moon,
  MousePointerClick,
  PanelLeft,
  PanelRight,
  Pin,
  Play,
  Plus,
  Puzzle,
  Radio,
  RefreshCw,
  Scissors,
  SkipBack,
  SkipForward,
  Sparkles,
  Square,
  StickyNote,
  Sun,
  Timer,
  Trash2,
  Volume1,
  Volume2,
  VolumeX,
  XCircle,
} from 'lucide-react';
import {
  Badge,
  Button,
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
} from '@mercuryui/ui';
import { studioApi } from '../api/studioApi';
import {
  AI_PROMPT_PRESETS,
  MEDIA_OPTS,
  MOUSE_OPTS,
  MULTI_STEP_TYPES,
  OBS_OPTS,
  SYSTEM_OPTS,
  WIDGET_OPTS,
  WINDOW_OPTS,
} from '../constants/studio';
import type {
  AudioDevice,
  AudioSession,
  DeckPage,
  DeckProfile,
  InstalledPlugin,
  MultiStep,
  ObsInfo,
  SlotAction,
} from '../types/studio';
import { ActionTypeIcon } from './ActionTypeIcon';
import { PluginPropertyInspector } from './PluginPropertyInspector';
import { PythonCodeEditor } from './PythonCodeEditor';

type Rule = Pick<MultiStep, 'condition' | 'operator' | 'variable' | 'compare'>;

function ConditionEditor({ rule, patch, optional = false }: {
  rule: Rule;
  patch: (change: Rule, immediate: boolean) => void;
  optional?: boolean;
}) {
  const condition = rule.condition || (optional ? 'always' : '');
  const op = rule.operator || 'equals';
  return <>
    <label className="studio-switch-row">
      <span>{optional ? 'Run when' : 'If'}</span>
      <select className="studio-step-condition" value={condition}
        onChange={(e) => patch({ condition: e.target.value }, true)}>
        {optional ? <option value="always">Always</option> : <option value="" disabled>Choose condition</option>}
        <option value="variable">Variable</option>
        <option value="recording">OBS is recording</option>
        <option value="not_recording">OBS is not recording</option>
        <option value="streaming">OBS is streaming</option>
        <option value="not_streaming">OBS is not streaming</option>
      </select>
    </label>
    {condition === 'variable' ? <>
      <Input aria-label="Variable to compare" placeholder="Variable name, e.g. score" maxLength={48}
        value={rule.variable || ''} onChange={(e) => patch({ variable: e.target.value }, false)} />
      <select aria-label="Comparison" className="studio-step-condition" value={op}
        onChange={(e) => patch({ operator: e.target.value }, true)}>
        <option value="equals">Equals</option>
        <option value="differs">Does not equal</option>
        <option value="above">Greater than</option>
        <option value="below">Less than</option>
        <option value="exists">Is set</option>
        <option value="missing">Is missing</option>
      </select>
      {op !== 'exists' && op !== 'missing' && (
        <Input aria-label="Comparison value" placeholder={['above', 'below'].includes(op) ? 'Whole number' : 'Exact text'}
          value={rule.compare || ''} onChange={(e) => patch({ compare: e.target.value }, false)} />
      )}
    </> : condition && condition !== 'always' && (
      <Text size="xs" tone="muted">Skipped when OBS tally is disconnected.</Text>
    )}
  </>;
}

interface ActionParamsEditorProps {
  action: SlotAction;
  pages: DeckPage[];
  profiles: DeckProfile[];
  selectedKey?: number;
  installedPlugins?: InstalledPlugin[];
  onOpenPluginManager?: () => void;
  folderName?: string;
  onFolderNameChange?: (name: string) => void;
  onEnterFolder?: () => void;
  onTriggerSlot?: (isLong?: boolean) => void;
  onChange: (nextAction: SlotAction, immediate: boolean) => void;
}

const MEDIA_ICONS: Record<string, ReactNode> = {
  play_pause: <Play size={15} />,
  prev: <SkipBack size={15} />,
  next: <SkipForward size={15} />,
  stop: <Square size={14} />,
  vol_up: <Volume2 size={15} />,
  vol_down: <Volume1 size={15} />,
  vol_mute: <VolumeX size={15} />,
};

const SYSTEM_ICONS: Record<string, ReactNode> = {
  lock_screen: <Lock size={15} />,
  sleep_pc: <Moon size={15} />,
  show_desktop: <AppWindow size={15} />,
  screenshot: <Scissors size={15} />,
  task_manager: <Cpu size={15} />,
  close_active_app: <XCircle size={15} />,
  switch_display: <Monitor size={15} />,
  dnd_notifications: <Bell size={15} />,
  screen_bright_up: <Sun size={15} />,
  screen_bright_down: <Sun size={14} />,
};

const WINDOW_ICONS: Record<string, ReactNode> = {
  always_on_top: <Pin size={15} />,
  next_monitor: <Monitor size={15} />,
  snap_left: <PanelLeft size={15} />,
  snap_right: <PanelRight size={15} />,
  snap_center: <AppWindow size={15} />,
  maximize: <Maximize2 size={15} />,
  minimize: <Minimize2 size={15} />,
};

const WIDGET_META: Record<string, { short: string; icon: ReactNode }> = {
  clock: { short: 'Clock & Date', icon: <Clock size={16} /> },
  calendar: { short: 'Calendar Card', icon: <Calendar size={16} /> },
  weather: { short: 'Weather', icon: <CloudSun size={16} /> },
  world_clock: { short: 'World Clock', icon: <Globe size={16} /> },
  stopwatch: { short: 'Stopwatch', icon: <Timer size={16} /> },
  countdown: { short: 'Countdown', icon: <Bell size={16} /> },
  now_playing: { short: 'Now Playing', icon: <Disc3 size={16} /> },
  python_widget: { short: 'Python Live', icon: <Code2 size={16} /> },
  page_indicator: { short: 'Page Counter', icon: <Layers size={16} /> },
  cpu: { short: 'CPU Usage', icon: <Cpu size={16} /> },
  ram: { short: 'RAM Usage', icon: <MemoryStick size={16} /> },
  gpu: { short: 'GPU & Temp', icon: <Activity size={16} /> },
  disk: { short: 'Disk C:', icon: <HardDrive size={16} /> },
  battery: { short: 'Battery', icon: <BatteryCharging size={16} /> },
  net_down: { short: 'Download /s', icon: <ArrowDownToLine size={16} /> },
  net_up: { short: 'Upload /s', icon: <ArrowUpFromLine size={16} /> },
  note: { short: 'Note / Counter', icon: <StickyNote size={16} /> },
  audio_meter: { short: 'Audio Bars', icon: <Volume2 size={16} /> },
};

export function ActionParamsEditor({
  action,
  pages,
  profiles,
  selectedKey = 0,
  installedPlugins = [],
  onOpenPluginManager,
  folderName,
  onFolderNameChange,
  onEnterFolder,
  onTriggerSlot,
  onChange,
}: ActionParamsEditorProps) {
  const [recordingHotkey, setRecordingHotkey] = useState(false);
  const [audioDevices, setAudioDevices] = useState<AudioDevice[]>([]);
  const [loadingAudio, setLoadingAudio] = useState(false);
  const [audioSessions, setAudioSessions] = useState<AudioSession[]>([]);
  const [loadingSessions, setLoadingSessions] = useState(false);
  const [obsInfo, setObsInfo] = useState<ObsInfo | null>(null);
  const [loadingObs, setLoadingObs] = useState(false);

  const type = action.type || 'none';
  const params = action.params || {};

  const setParam = (key: string, val: unknown, immediate = false) => {
    onChange({ ...action, params: { ...params, [key]: val } }, immediate);
  };

  useEffect(() => {
    if (type === 'audio_device' && audioDevices.length === 0) {
      setLoadingAudio(true);
      studioApi
        .getAudioDevices()
        .then((res) => setAudioDevices(res.devices || []))
        .catch(() => {})
        .finally(() => setLoadingAudio(false));
    }
    if (type === 'app_volume' && audioSessions.length === 0) {
      setLoadingSessions(true);
      studioApi
        .getAudioSessions()
        .then((res) => setAudioSessions(res.sessions || []))
        .catch(() => {})
        .finally(() => setLoadingSessions(false));
    }
  }, [type, audioDevices.length, audioSessions.length]);

  useEffect(() => {
    if (!recordingHotkey) return;
    const onKeyDown = (ev: KeyboardEvent) => {
      ev.preventDefault();
      ev.stopPropagation();
      if (['Control', 'Shift', 'Alt', 'Meta'].includes(ev.key)) return;
      const parts: string[] = [];
      if (ev.ctrlKey) parts.push('Ctrl');
      if (ev.shiftKey) parts.push('Shift');
      if (ev.altKey) parts.push('Alt');
      if (ev.metaKey) parts.push('Win');
      const k =
        ev.key === ' '
          ? 'Space'
          : ev.key.length === 1
            ? ev.key.toUpperCase()
            : ev.key;
      parts.push(k);
      setRecordingHotkey(false);
      onChange({ ...action, params: { ...params, keys: parts.join('+') } }, true);
    };
    window.addEventListener('keydown', onKeyDown, true);
    return () => window.removeEventListener('keydown', onKeyDown, true);
  }, [recordingHotkey, action, params, onChange]);

  const fetchObsLive = () => {
    setLoadingObs(true);
    studioApi
      .getObsInfo()
      .then((info) => setObsInfo(info))
      .catch(() => {})
      .finally(() => setLoadingObs(false));
  };

  if (type === 'variable') {
    const operation = String(params.operation || 'set');
    return <div className="params-stack">
      <FormField label="Variable name">
        <Input value={String(params.name || '')} maxLength={48} placeholder="score"
          onChange={(e) => setParam('name', e.target.value)} />
      </FormField>
      <select aria-label="Variable operation" className="studio-step-condition" value={operation}
        onChange={(e) => onChange({ ...action, params: { ...params, operation: e.target.value,
          value: e.target.value === 'add' ? '1' : '' } }, true)}>
        <option value="set">Set text</option>
        <option value="add">Add or subtract</option>
        <option value="toggle">Toggle true / false</option>
        <option value="clear">Delete</option>
      </select>
      {(operation === 'set' || operation === 'add') && (
        <FormField label={operation === 'add' ? 'Whole number (use -1 to subtract)' : 'Value'}>
          <Input maxLength={1024} value={String(params.value ?? (operation === 'add' ? '1' : ''))}
            onChange={(e) => setParam('value', e.target.value)} />
        </FormField>
      )}
      <Text size="xs" tone="muted">Use {'{{score}}'} in a tile title or Type Text action. Values are local and shared across profiles.</Text>
    </div>;
  }

  if (type === 'if_else') {
    return <div className="params-stack">
      <ConditionEditor rule={params as Rule}
        patch={(change, immediate) => onChange({ ...action, params: { ...params, ...change } }, immediate)} />
      {['then', 'else'].map(branch => {
        const child = params[branch] as SlotAction | undefined;
        return <Surface key={branch} tone="subtle" radius="md" padding={12} className="params-stack">
          <label className="studio-switch-row">
            <span>{branch === 'then' ? 'Then' : 'Else'}</span>
            <select className="studio-step-condition" value={child?.type || 'none'}
              onChange={(e) => setParam(branch, { type: e.target.value,
                params: e.target.value === 'profile' ? { profile_id: profiles[0]?.id } : {} }, true)}>
              <option value="none">Do nothing</option>
              {MULTI_STEP_TYPES.filter(t => !['delay', 'if_else'].includes(t.id)).map(t =>
                <option key={t.id} value={t.id}>{t.label}</option>)}
            </select>
          </label>
          {child && !['none', 'if_else', 'multi'].includes(child.type) &&
            <ActionParamsEditor key={child.type} action={child} pages={pages} profiles={profiles}
              selectedKey={selectedKey} onChange={(next, immediate) => setParam(branch, next, immediate)} />}
        </Surface>;
      })}
    </div>;
  }

  if (type === 'none') {
    return (
      <Surface tone="subtle" radius="md" padding={14}>
        <Text size="xs" tone="muted">
          Display-only tile. Pick an action above or drag a preset from the Library drawer.
        </Text>
      </Surface>
    );
  }

  if (type === 'python') {
    const mode = String(params.mode || 'inline');
    return (
      <div className="params-stack">
        <FormField label="Execution Mode">
          <SegmentedControl
            size="sm"
            aria-label="Python execution mode"
            value={mode}
            onValueChange={(v) => setParam('mode', v, true)}
            options={[
              { value: 'inline', label: 'Inline Code' },
              { value: 'file', label: '.py Script File' },
            ]}
          />
        </FormField>

        {mode === 'file' ? (
          <>
            <FormField label="Python File Path">
              <Input
                value={String(params.file || '')}
                placeholder="C:\Users\you\scripts\my_script.py"
                onChange={(e) => setParam('file', e.target.value, false)}
              />
            </FormField>
            <FormField label="Arguments">
              <Input
                value={String(params.args || '')}
                placeholder="Optional CLI arguments"
                onChange={(e) => setParam('args', e.target.value, false)}
              />
            </FormField>
          </>
        ) : (
          <FormField
            label="Python Code"
            helperText="SDK: slot, toggled, set_tile_text(t, s), set_tile_color(bg, accent), set_tile_icon(ic), set_tile_emoji(e), clipboard_get/set, toast(msg), set_brightness, switch_profile, goto_page."
          >
            <PythonCodeEditor
              mode="action"
              placeholder={"print('Hello from AKP153!')\n# Helpers: set_tile_text('Done', 'OK')"}
              value={String(params.code || '')}
              onChange={(code) => setParam('code', code, false)}
            />
          </FormField>
        )}
      </div>
    );
  }

  if (type === 'shell') {
    const shell = String(params.shell || 'powershell');
    return (
      <div className="params-stack">
        <FormField label="Shell">
          <SegmentedControl
            size="sm"
            aria-label="Shell type"
            value={shell}
            onValueChange={(v) => setParam('shell', v, true)}
            options={[
              { value: 'powershell', label: 'PowerShell' },
              { value: 'cmd', label: 'CMD' },
              { value: 'bash', label: 'Bash' },
              { value: 'zsh', label: 'zsh' },
              { value: 'sh', label: 'sh' },
            ]}
          />
        </FormField>
        <FormField label="Command">
          <Textarea
            className="studio-code-editor"
            rows={4}
            autoGrow={false}
            placeholder={shell === 'bash' || shell === 'zsh' || shell === 'sh' ? 'date' : 'Get-Date'}
            value={String(params.command || '')}
            onChange={(e) => setParam('command', e.target.value, false)}
          />
        </FormField>
        <label className="studio-switch-row">
          <Switch
            checked={Boolean(params.detached)}
            onCheckedChange={(checked) => setParam('detached', checked, true)}
          />
          <span>Run detached (don&apos;t wait for output)</span>
        </label>
      </div>
    );
  }

  if (type === 'hotkey') {
    return (
      <div className="params-stack">
        <FormField
          label="Key Combination"
          helperText="Click Record and press your shortcut, or type e.g. Win+Shift+S, Ctrl+Alt+T, F13."
        >
          <div className="studio-hotkey-row">
            <Input
              value={String(params.keys || '')}
              placeholder="Ctrl+Shift+S"
              onChange={(e) => setParam('keys', e.target.value, false)}
            />
            <Button
              type="button"
              size="sm"
              variant={recordingHotkey ? 'accent' : 'neutral'}
              material={recordingHotkey ? 'tangerine' : undefined}
              leftIcon={<Keyboard size={14} />}
              onClick={() => setRecordingHotkey((r) => !r)}
            >
              {recordingHotkey ? 'Press keys…' : 'Record'}
            </Button>
          </div>
        </FormField>

        <label className="studio-switch-row">
          <Switch
            checked={Boolean(params.hold)}
            onCheckedChange={(checked) => setParam('hold', checked, true)}
          />
          <span>Push-to-Talk (hold keys down while physical key is held)</span>
        </label>
      </div>
    );
  }

  if (type === 'text') {
    return (
      <FormField label="Text to Type">
        <Textarea
          rows={4}
          autoGrow={false}
          placeholder="Example: Current score is {{score}}"
          value={String(params.text || '')}
          onChange={(e) => setParam('text', e.target.value, false)}
        />
      </FormField>
    );
  }

  if (type === 'mouse') {
    const ev = String(params.event || 'left_click');
    const isScroll = ev === 'scroll_up' || ev === 'scroll_down';
    return (
      <div className="params-stack">
        <FormField label="Mouse Event">
          <div className="studio-media-grid" role="radiogroup" aria-label="Mouse event">
            {MOUSE_OPTS.map((m) => (
              <button
                key={m.id}
                type="button"
                role="radio"
                aria-checked={m.id === ev}
                className={`studio-choice-tile${m.id === ev ? ' active' : ''}`}
                onClick={() => setParam('event', m.id, true)}
              >
                <span className="studio-choice-icon">
                  <MousePointerClick size={14} />
                </span>
                <span>{m.label}</span>
              </button>
            ))}
          </div>
        </FormField>

        {isScroll && (
          <FormField label="Scroll Notches">
            <NumberField
              aria-label="Scroll notches"
              min={1}
              max={30}
              value={Number(params.amount ?? 3)}
              onValueChange={(v) => setParam('amount', v ?? 3, false)}
            />
          </FormField>
        )}

        {(ev === 'move' || Boolean(params.move_first)) && (
          <div className="studio-field-row">
            <FormField label="Screen X (px)">
              <NumberField
                aria-label="Screen X"
                min={0}
                max={7680}
                value={Number(params.x ?? 960)}
                onValueChange={(v) => setParam('x', v ?? 0, false)}
              />
            </FormField>
            <FormField label="Screen Y (px)">
              <NumberField
                aria-label="Screen Y"
                min={0}
                max={4320}
                value={Number(params.y ?? 540)}
                onValueChange={(v) => setParam('y', v ?? 0, false)}
              />
            </FormField>
          </div>
        )}

        {ev !== 'move' && (
          <label className="studio-switch-row">
            <Switch
              checked={Boolean(params.move_first)}
              onCheckedChange={(checked) => setParam('move_first', checked, true)}
            />
            <span>Move cursor to (X, Y) before clicking</span>
          </label>
        )}
      </div>
    );
  }

  if (type === 'system') {
    const cmd = String(params.command || 'lock_screen');
    return (
      <FormField label="System Quick Control">
        <div className="studio-media-grid" role="radiogroup" aria-label="System control">
          {SYSTEM_OPTS.map((s) => (
            <button
              key={s.id}
              type="button"
              role="radio"
              aria-checked={s.id === cmd}
              className={`studio-choice-tile${s.id === cmd ? ' active' : ''}`}
              onClick={() => setParam('command', s.id, true)}
            >
              <span className="studio-choice-icon">{SYSTEM_ICONS[s.id]}</span>
              <span>{s.label}</span>
            </button>
          ))}
        </div>
      </FormField>
    );
  }

  if (type === 'window') {
    const cmd = String(params.command || 'always_on_top');
    return (
      <FormField label="Window Manager Command">
        <div className="studio-media-grid" role="radiogroup" aria-label="Window command">
          {WINDOW_OPTS.map((w) => (
            <button
              key={w.id}
              type="button"
              role="radio"
              aria-checked={w.id === cmd}
              className={`studio-choice-tile${w.id === cmd ? ' active' : ''}`}
              onClick={() => setParam('command', w.id, true)}
            >
              <span className="studio-choice-icon">{WINDOW_ICONS[w.id]}</span>
              <span>{w.label}</span>
            </button>
          ))}
        </div>
      </FormField>
    );
  }

  if (type === 'app_volume') {
    const mode = String(params.mode || 'mute');
    const procName = String(params.process || '');
    return (
      <div className="params-stack">
        <div className="studio-inline-row-between">
          <Text size="xs" tone="muted">
            {audioSessions.length} active audio app(s)
          </Text>
          <Button
            type="button"
            size="sm"
            variant="ghost"
            loading={loadingSessions}
            leftIcon={<RefreshCw size={13} />}
            onClick={() => {
              setLoadingSessions(true);
              studioApi
                .getAudioSessions()
                .then((r) => setAudioSessions(r.sessions || []))
                .finally(() => setLoadingSessions(false));
            }}
          >
            Refresh Apps
          </Button>
        </div>

        <FormField label="Application Process Name" helperText="Pick a running app or type e.g. spotify, firefox, discord (or .exe on Windows).">
          <Input
            value={procName}
            placeholder="spotify"
            list="studio-audio-sessions-list"
            onChange={(e) => setParam('process', e.target.value, false)}
          />
          {audioSessions.length > 0 && (
            <datalist id="studio-audio-sessions-list">
              {audioSessions.map((s) => (
                <option key={s.process} value={s.process}>
                  {`${s.process} (${s.muted ? 'Muted' : `${s.volume}%`})`}
                </option>
              ))}
            </datalist>
          )}
        </FormField>

        {audioSessions.length > 0 && (
          <div className="studio-chip-grid">
            {audioSessions.map((s) => (
              <button
                key={s.process}
                type="button"
                className={`studio-session-pill${procName.toLowerCase() === s.process.toLowerCase() ? ' active' : ''}`}
                onClick={() => setParam('process', s.process, true)}
              >
                <span>{s.process.replace(/\.exe$/i, '')}</span>
                <span className="studio-session-vol">{s.muted ? 'MUTE' : `${s.volume}%`}</span>
              </button>
            ))}
          </div>
        )}

        <FormField label="Volume Action">
          <SegmentedControl
            size="sm"
            aria-label="Per-app volume action"
            value={mode}
            onValueChange={(v) => setParam('mode', v, true)}
            options={[
              { value: 'mute', label: 'Mute' },
              { value: 'up', label: 'Vol +' },
              { value: 'down', label: 'Vol −' },
              { value: 'set', label: 'Set %' },
            ]}
          />
        </FormField>

        {mode !== 'mute' && (
          <FormField label={mode === 'set' ? 'Target Volume (%)' : 'Step (%)'}>
            <NumberField
              aria-label="App volume percentage"
              min={mode === 'set' ? 0 : 1}
              max={100}
              step={5}
              value={Number(mode === 'set' ? (params.value ?? 50) : (params.step ?? 10))}
              onValueChange={(v) =>
                setParam(mode === 'set' ? 'value' : 'step', v ?? (mode === 'set' ? 50 : 10), false)
              }
            />
          </FormField>
        )}
      </div>
    );
  }

  if (type === 'open_app') {
    return (
      <div className="params-stack">
        <FormField label="Application / File / Folder">
          <Input
            value={String(params.target || '')}
            placeholder="calc.exe, Calculator, gnome-calculator, or full path"
            onChange={(e) => setParam('target', e.target.value, false)}
          />
        </FormField>
        <FormField label="Arguments">
          <Input
            value={String(params.args || '')}
            placeholder="Optional arguments"
            onChange={(e) => setParam('args', e.target.value, false)}
          />
        </FormField>
      </div>
    );
  }

  if (type === 'open_url') {
    return (
      <FormField label="Website URL">
        <Input
          type="url"
          value={String(params.url || '')}
          placeholder="https://github.com"
          onChange={(e) => setParam('url', e.target.value, false)}
        />
      </FormField>
    );
  }

  if (type === 'media') {
    const current = String(params.command || 'play_pause');
    return (
      <FormField label="Media Command">
        <div className="studio-media-grid" role="radiogroup" aria-label="Media command">
          {MEDIA_OPTS.map((m) => (
            <button
              key={m.id}
              type="button"
              role="radio"
              aria-checked={m.id === current}
              className={`studio-choice-tile${m.id === current ? ' active' : ''}`}
              onClick={() => setParam('command', m.id, true)}
            >
              <span className="studio-choice-icon">{MEDIA_ICONS[m.id]}</span>
              <span>{m.label}</span>
            </button>
          ))}
        </div>
      </FormField>
    );
  }

  if (type === 'audio_device') {
    const mode = String(params.mode || 'cycle');
    const devById = (id: string) => audioDevices.find((d) => d.id === id)?.name || 'Auto (all devices)';

    return (
      <div className="params-stack">
        <FormField label="Audio Control Mode">
          <SegmentedControl
            size="sm"
            aria-label="Audio device mode"
            value={mode}
            onValueChange={(v) => setParam('mode', v, true)}
            options={[
              { value: 'cycle', label: 'Cycle Outputs' },
              { value: 'switch', label: 'Set Output' },
              { value: 'mic_mute', label: 'Mic Mute' },
            ]}
          />
        </FormField>

        {mode === 'mic_mute' ? (
          <Surface tone="subtle" radius="md" padding={12}>
            <div className="studio-select-with-icon">
              <MicOff size={15} />
              <Text size="xs" tone="muted">
                Toggles mute on your default Windows microphone. Pair with 2-State Toggle for a red MUTED key indicator.
              </Text>
            </div>
          </Surface>
        ) : (
          <>
            <div className="studio-inline-row-between">
              <Text size="xs" tone="muted">
                {audioDevices.length} active playback device(s)
              </Text>
              <Button
                type="button"
                size="sm"
                variant="ghost"
                loading={loadingAudio}
                leftIcon={<RefreshCw size={13} />}
                onClick={() => {
                  setLoadingAudio(true);
                  studioApi
                    .getAudioDevices()
                    .then((r) => setAudioDevices(r.devices || []))
                    .finally(() => setLoadingAudio(false));
                }}
              >
                Refresh
              </Button>
            </div>

            {mode === 'switch' ? (
              <FormField label="Target Output Device">
                <Select.Root
                  value={String(params.device_id || '')}
                  onValueChange={(val) => {
                    if (val) setParam('device_id', val, true);
                  }}
                >
                  <Select.Trigger className="studio-full-select" aria-label="Target playback device">
                    <Select.Value>
                      <span className="studio-select-with-icon">
                        <Headphones size={14} />
                        <span>{params.device_id ? devById(String(params.device_id)) : 'Select device…'}</span>
                      </span>
                    </Select.Value>
                    <Select.Icon />
                  </Select.Trigger>
                  <Select.Portal>
                    <Select.Positioner sideOffset={8}>
                      <Select.Popup>
                        <Select.List>
                          {audioDevices.map((d) => (
                            <Select.Item key={d.id} value={d.id}>
                              <Select.ItemText>
                                {d.is_default ? `${d.name} (Default)` : d.name}
                              </Select.ItemText>
                              <Select.ItemIndicator />
                            </Select.Item>
                          ))}
                        </Select.List>
                      </Select.Popup>
                    </Select.Positioner>
                  </Select.Portal>
                </Select.Root>
              </FormField>
            ) : (
              <>
                <FormField label="Device A (optional — leave blank to cycle all)">
                  <Select.Root
                    value={String(params.device_a || '')}
                    onValueChange={(val) => setParam('device_a', val || '', true)}
                  >
                    <Select.Trigger className="studio-full-select" aria-label="Cycle device A">
                      <Select.Value>{devById(String(params.device_a || ''))}</Select.Value>
                      <Select.Icon />
                    </Select.Trigger>
                    <Select.Portal>
                      <Select.Positioner sideOffset={8}>
                        <Select.Popup>
                          <Select.List>
                            <Select.Item value="">
                              <Select.ItemText>All active devices</Select.ItemText>
                              <Select.ItemIndicator />
                            </Select.Item>
                            {audioDevices.map((d) => (
                              <Select.Item key={d.id} value={d.id}>
                                <Select.ItemText>{d.name}</Select.ItemText>
                                <Select.ItemIndicator />
                              </Select.Item>
                            ))}
                          </Select.List>
                        </Select.Popup>
                      </Select.Positioner>
                    </Select.Portal>
                  </Select.Root>
                </FormField>

                <FormField label="Device B (optional pair)">
                  <Select.Root
                    value={String(params.device_b || '')}
                    onValueChange={(val) => setParam('device_b', val || '', true)}
                  >
                    <Select.Trigger className="studio-full-select" aria-label="Cycle device B">
                      <Select.Value>{devById(String(params.device_b || ''))}</Select.Value>
                      <Select.Icon />
                    </Select.Trigger>
                    <Select.Portal>
                      <Select.Positioner sideOffset={8}>
                        <Select.Popup>
                          <Select.List>
                            <Select.Item value="">
                              <Select.ItemText>All active devices</Select.ItemText>
                              <Select.ItemIndicator />
                            </Select.Item>
                            {audioDevices.map((d) => (
                              <Select.Item key={d.id} value={d.id}>
                                <Select.ItemText>{d.name}</Select.ItemText>
                                <Select.ItemIndicator />
                              </Select.Item>
                            ))}
                          </Select.List>
                        </Select.Popup>
                      </Select.Positioner>
                    </Select.Portal>
                  </Select.Root>
                </FormField>
              </>
            )}
          </>
        )}
      </div>
    );
  }

  if (type === 'sound') {
    const mode = String(params.mode || 'play');
    const vol = Number(params.volume ?? 100);
    return (
      <div className="params-stack">
        <FormField label="Soundboard Mode">
          <SegmentedControl
            size="sm"
            aria-label="Soundboard mode"
            value={mode}
            onValueChange={(v) => setParam('mode', v, true)}
            options={[
              { value: 'play', label: 'Play Clip' },
              { value: 'stop_all', label: 'Stop All Clips' },
            ]}
          />
        </FormField>

        {mode === 'play' ? (
          <>
            <FormField label="Audio File (.wav / .mp3)">
              <Input
                value={String(params.file || '')}
                placeholder="C:\Users\you\Music\airhorn.mp3"
                onChange={(e) => setParam('file', e.target.value, false)}
              />
            </FormField>

            <Slider
              label="Clip Volume"
              value={vol}
              min={0}
              max={100}
              step={5}
              formatValue={(v) => `${Math.round(v)}%`}
              onValueChange={(v) => setParam('volume', Array.isArray(v) ? v[0] : v, false)}
            />

            <label className="studio-switch-row">
              <Switch
                checked={params.overlap !== false}
                onCheckedChange={(checked) => setParam('overlap', checked, true)}
              />
              <span>Allow overlapping sounds (off = cut previous clip)</span>
            </label>
          </>
        ) : (
          <Surface tone="subtle" radius="md" padding={12}>
            <Text size="xs" tone="muted">
              Immediately stops and closes every soundboard clip currently playing.
            </Text>
          </Surface>
        )}
      </div>
    );
  }

  if (type === 'obs') {
    const cmd = String(params.command || 'toggle_record');
    const needsScene = cmd === 'set_scene' || cmd === 'toggle_source' || cmd === 'screenshot';
    const needsSource = cmd === 'toggle_source';
    const needsInput = cmd === 'toggle_mute';
    const needsChapter = cmd === 'create_chapter';
    const currentInput = String(params.input || '');

    return (
      <div className="params-stack">
        <div className="studio-inline-row-between">
          <Text size="xs" tone="muted">
            {obsInfo?.connected
              ? `OBS ${obsInfo.obs_version} · ${obsInfo.scenes?.length || 0} scenes · ${obsInfo.inputs?.length || 0} inputs`
              : obsInfo?.error
                ? obsInfo.error
                : 'Configure OBS WebSocket in Studio Settings'}
          </Text>
          <Button
            type="button"
            size="sm"
            variant="ghost"
            loading={loadingObs}
            leftIcon={<RefreshCw size={13} />}
            onClick={fetchObsLive}
          >
            Sync OBS
          </Button>
        </div>

        <FormField label="OBS Command">
          <div className="studio-media-grid" role="radiogroup" aria-label="OBS command">
            {OBS_OPTS.map((o) => (
              <button
                key={o.id}
                type="button"
                role="radio"
                aria-checked={o.id === cmd}
                className={`studio-choice-tile${o.id === cmd ? ' active' : ''}`}
                onClick={() => setParam('command', o.id, true)}
              >
                <span className="studio-choice-icon">
                  {o.id === 'create_chapter' ? (
                    <Bookmark size={14} />
                  ) : o.id === 'toggle_mute' ? (
                    <VolumeX size={14} />
                  ) : (
                    <Radio size={14} />
                  )}
                </span>
                <span>{o.label}</span>
              </button>
            ))}
          </div>
        </FormField>

        {needsScene && (
          <FormField label={cmd === 'screenshot' ? 'Scene Name (blank = current)' : 'Scene Name'}>
            <Input
              value={String(params.scene || '')}
              placeholder="e.g. Main Camera"
              list="obs-scenes-list"
              onChange={(e) => setParam('scene', e.target.value, false)}
            />
            {obsInfo?.scenes && obsInfo.scenes.length > 0 && (
              <datalist id="obs-scenes-list">
                {obsInfo.scenes.map((sc) => (
                  <option key={sc} value={sc} />
                ))}
              </datalist>
            )}
          </FormField>
        )}

        {needsSource && (
          <FormField label="Source Name">
            <Input
              value={String(params.source || '')}
              placeholder="e.g. Webcam Overlay"
              onChange={(e) => setParam('source', e.target.value, false)}
            />
          </FormField>
        )}

        {needsInput && (
          <>
            <FormField
              label="Audio Input Name"
              helperText="Shows live ON / MUTED feedback on the key (use volume or mute icon to auto-swap speaker state). Click Sync OBS to list your inputs."
            >
              <Input
                value={currentInput}
                placeholder="e.g. Mic/Aux or Desktop Audio"
                list="obs-inputs-list"
                onChange={(e) => setParam('input', e.target.value, false)}
              />
              {obsInfo?.inputs && obsInfo.inputs.length > 0 && (
                <datalist id="obs-inputs-list">
                  {obsInfo.inputs.map((inp) => (
                    <option key={inp} value={inp} />
                  ))}
                </datalist>
              )}
            </FormField>

            {obsInfo?.inputs && obsInfo.inputs.length > 0 && (
              <div className="studio-chip-grid">
                {obsInfo.inputs.map((inp) => (
                  <button
                    key={inp}
                    type="button"
                    className={`studio-session-pill${currentInput === inp ? ' active' : ''}`}
                    onClick={() => setParam('input', inp, true)}
                  >
                    <span>{inp}</span>
                  </button>
                ))}
              </div>
            )}
          </>
        )}

        {needsChapter && (
          <FormField
            label="Chapter Name (optional)"
            helperText="Leave blank for OBS auto-naming, or use {n} for numbering (e.g. Highlight {n}). Requires OBS 30.2+ Hybrid MP4 recording; displays a live chapter counter on the key."
          >
            <Input
              value={String(params.chapter_name || '')}
              placeholder="e.g. Highlight {n} (optional)"
              onChange={(e) => setParam('chapter_name', e.target.value, false)}
            />
          </FormField>
        )}
      </div>
    );
  }

  if (type === 'ai_prompt') {
    const inputMode = String(params.input_mode || 'selection');
    const outputMode = String(params.output_mode || 'replace_paste');

    const inputChoices = [
      { id: 'selection', label: 'Selected Text', icon: <Clipboard size={14} /> },
      { id: 'clipboard', label: 'Clipboard', icon: <Clipboard size={14} /> },
      { id: 'screen_window', label: 'Active Window', icon: <Camera size={14} /> },
      { id: 'screen_full', label: 'Full Screen', icon: <Eye size={14} /> },
      { id: 'static', label: 'Prompt Only', icon: <Sparkles size={14} /> },
    ] as const;

    return (
      <div className="params-stack">
        <FormField label="Quick AI Presets">
          <div className="studio-chip-grid">
            {AI_PROMPT_PRESETS.map((p) => (
              <button
                key={p.id}
                type="button"
                className="studio-session-pill"
                onClick={() =>
                  onChange(
                    {
                      ...action,
                      params: {
                        ...params,
                        input_mode: p.input_mode,
                        output_mode: p.output_mode,
                        prompt: p.prompt,
                      },
                    },
                    true,
                  )
                }
              >
                {p.label}
              </button>
            ))}
          </div>
        </FormField>

        <FormField label="Input Source">
          <div className="studio-media-grid" role="radiogroup" aria-label="AI input source">
            {inputChoices.map((c) => (
              <button
                key={c.id}
                type="button"
                role="radio"
                aria-checked={c.id === inputMode}
                className={`studio-choice-tile${c.id === inputMode ? ' active' : ''}`}
                onClick={() => setParam('input_mode', c.id, true)}
              >
                <span className="studio-choice-icon">{c.icon}</span>
                <span>{c.label}</span>
              </button>
            ))}
          </div>
        </FormField>

        <FormField label="Output Delivery">
          <SegmentedControl
            size="sm"
            aria-label="AI output delivery"
            value={outputMode}
            onValueChange={(v) => setParam('output_mode', v, true)}
            options={[
              { value: 'replace_paste', label: 'Paste' },
              { value: 'clipboard', label: 'Copy' },
              { value: 'type', label: 'Type' },
              { value: 'console', label: 'Console' },
            ]}
          />
        </FormField>

        <FormField
          label="AI Instruction Prompt"
          helperText="Uses the OpenAI-compatible LLM configured in Studio Settings."
        >
          <Textarea
            rows={4}
            autoGrow={false}
            placeholder="Fix grammar and clarity. Return only the corrected text."
            value={String(params.prompt || '')}
            onChange={(e) => setParam('prompt', e.target.value, false)}
          />
        </FormField>

        <FormField label="Model Override (optional)">
          <Input
            value={String(params.model || '')}
            placeholder="Leave blank to use default model from Settings"
            onChange={(e) => setParam('model', e.target.value, false)}
          />
        </FormField>
      </div>
    );
  }

  if (type === 'http') {
    const method = String(params.method || 'GET');
    const headersVal =
      typeof params.headers === 'string'
        ? params.headers
        : JSON.stringify(params.headers || {}, null, 2);

    return (
      <div className="params-stack">
        <FormField label="HTTP Method">
          <SegmentedControl
            size="sm"
            aria-label="HTTP method"
            value={method}
            onValueChange={(v) => setParam('method', v, true)}
            options={['GET', 'POST', 'PUT', 'PATCH', 'DELETE'].map((m) => ({
              value: m,
              label: m,
            }))}
          />
        </FormField>
        <FormField label="Endpoint URL">
          <Input
            type="url"
            value={String(params.url || '')}
            placeholder="https://api.example.com/webhook"
            onChange={(e) => setParam('url', e.target.value, false)}
          />
        </FormField>
        <FormField label="Headers (JSON)">
          <Textarea
            className="studio-code-editor"
            rows={3}
            autoGrow={false}
            placeholder='{"Authorization": "Bearer ..."}'
            value={headersVal}
            onChange={(e) => setParam('headers', e.target.value, false)}
          />
        </FormField>
        <FormField label="Body (POST / PUT / PATCH)">
          <Textarea
            className="studio-code-editor"
            rows={3}
            autoGrow={false}
            placeholder='{"state": "on"}'
            value={String(params.body || '')}
            onChange={(e) => setParam('body', e.target.value, false)}
          />
        </FormField>
      </div>
    );
  }

  if (type === 'udp') {
    const enc = String(params.encoding || 'utf8');
    return (
      <div className="params-stack">
        <div className="studio-field-row">
          <FormField label="Target Host / IP">
            <Input
              value={String(params.host || '127.0.0.1')}
              placeholder="127.0.0.1"
              onChange={(e) => setParam('host', e.target.value, false)}
            />
          </FormField>
          <FormField label="UDP Port">
            <NumberField
              aria-label="UDP port"
              min={1}
              max={65535}
              value={Number(params.port ?? 9000)}
              onValueChange={(v) => setParam('port', v ?? 9000, false)}
            />
          </FormField>
        </div>

        <FormField label="Payload Encoding">
          <SegmentedControl
            size="sm"
            aria-label="UDP encoding"
            value={enc}
            onValueChange={(v) => setParam('encoding', v, true)}
            options={[
              { value: 'utf8', label: 'UTF-8 Text' },
              { value: 'hex', label: 'Hex Bytes' },
            ]}
          />
        </FormField>

        <FormField label="Payload">
          <Textarea
            className="studio-code-editor"
            rows={3}
            autoGrow={false}
            placeholder={enc === 'hex' ? 'FF 00 A5 01' : 'LIGHTS:TOGGLE'}
            value={String(params.payload || '')}
            onChange={(e) => setParam('payload', e.target.value, false)}
          />
        </FormField>
      </div>
    );
  }

  if (type === 'multi') {
    const mode = String(params.mode || 'sequence');
    const steps: MultiStep[] = Array.isArray(params.steps) ? (params.steps as MultiStep[]) : [];

    const move = (from: number, to: number) => {
      if (!Number.isInteger(from) || from < 0 || from >= steps.length || from === to || to < 0 || to >= steps.length) return;
      const next = [...steps];
      next.splice(to, 0, ...next.splice(from, 1));
      updateSteps(next, true);
    };

    const updateSteps = (nextSteps: MultiStep[], immediate: boolean) => {
      setParam('steps', nextSteps, immediate);
    };

    return (
      <div className="params-stack">
        <FormField label="Execution Mode">
          <SegmentedControl
            size="sm"
            aria-label="Multi-action mode"
            value={mode}
            onValueChange={(v) => setParam('mode', v, true)}
            options={[
              { value: 'sequence', label: 'Sequence' },
              { value: 'cycle', label: 'Cycle (1/press)' },
              { value: 'random', label: 'Random' },
            ]}
          />
        </FormField>

        {steps.map((step, idx) => {
          const meta = MULTI_STEP_TYPES.find((t) => t.id === step.type);
          const patch = (change: Partial<MultiStep>, immediate = true) =>
            updateSteps(steps.map((s, i) => i === idx ? { ...s, ...change } : s), immediate);
          return (
            <Surface key={idx} tone="subtle" radius="md" padding={12} className="studio-step-card">
              <div className="studio-step-header"
                onDragOver={(e) => { if (e.dataTransfer.types.includes('application/x-studio-step')) e.preventDefault(); }}
                onDrop={(e) => {
                  const value = e.dataTransfer.getData('application/x-studio-step');
                  if (value) { e.preventDefault(); move(Number(value), idx); }
                }}>
                <span draggable title="Drag onto another step heading" style={{ cursor: 'grab' }}
                  onDragStart={(e) => e.dataTransfer.setData('application/x-studio-step', String(idx))}>
                  <Badge tone="neutral" size="sm">Step {idx + 1}</Badge>
                </span>
                <Button size="sm" variant="ghost" disabled={!idx} aria-label={`Move step ${idx + 1} up`}
                  onClick={() => move(idx, idx - 1)}>Up</Button>
                <Button size="sm" variant="ghost" disabled={idx === steps.length - 1} aria-label={`Move step ${idx + 1} down`}
                  onClick={() => move(idx, idx + 1)}>Down</Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  leftIcon={<Trash2 size={13} />}
                  className="studio-danger-ghost"
                  onClick={() => updateSteps(steps.filter((_, i) => i !== idx), true)}
                >
                  Remove
                </Button>
              </div>

              <Select.Root
                value={step.type}
                onValueChange={(val) => {
                  if (!val) return;
                  updateSteps(
                    steps.map((s, i) => (i === idx ? { ...s, type: val, params: val === 'profile' ? { profile_id: profiles[0]?.id } : {} } : s)),
                    true,
                  );
                }}
              >
                <Select.Trigger className="studio-full-select" aria-label={`Step ${idx + 1} action`}>
                  <Select.Value>
                    <span className="studio-select-with-icon">
                      <ActionTypeIcon type={step.type} size={14} />
                      <span>{meta?.label || step.type}</span>
                    </span>
                  </Select.Value>
                  <Select.Icon />
                </Select.Trigger>
                <Select.Portal>
                  <Select.Positioner sideOffset={8}>
                    <Select.Popup>
                      <Select.List>
                        {MULTI_STEP_TYPES.map((t) => (
                          <Select.Item key={t.id} value={t.id}>
                            <Select.ItemText>
                              <span className="studio-select-with-icon">
                                <ActionTypeIcon type={t.id} size={14} />
                                <span>{t.label}</span>
                              </span>
                            </Select.ItemText>
                            <Select.ItemIndicator />
                          </Select.Item>
                        ))}
                      </Select.List>
                    </Select.Popup>
                  </Select.Positioner>
                </Select.Portal>
              </Select.Root>

              {meta && step.type !== 'delay' && (
                <ActionParamsEditor key={step.type} action={{ type: step.type, params: step.params || {} }}
                  pages={pages} profiles={profiles} selectedKey={selectedKey}
                  onChange={(next, immediate) => patch({ params: next.params }, immediate)} />
              )}
              <ConditionEditor rule={step} patch={patch} optional />
              {mode === 'sequence' && step.type !== 'delay' && (
                <label className="studio-switch-row">
                  <Switch checked={Boolean(step.continue_on_error)}
                    onCheckedChange={(checked) => patch({ continue_on_error: checked })} />
                  <span>Continue after an error</span>
                </label>
              )}
              {(mode === 'sequence' || step.type === 'delay') && (
                <div className="studio-step-delay">
                  <Text size="xs" tone="muted">
                    {step.type === 'delay' ? 'Wait (ms)' : 'Delay after step (ms)'}
                  </Text>
                  <NumberField
                    aria-label={`Step ${idx + 1} delay milliseconds`}
                    min={0}
                    max={60000}
                    step={50}
                    value={step.delay_ms ?? 0}
                    onValueChange={(val) => {
                      updateSteps(
                        steps.map((s, i) => (i === idx ? { ...s, delay_ms: val ?? 0 } : s)),
                        false,
                      );
                    }}
                  />
                </div>
              )}
            </Surface>
          );
        })}

        <Button
          type="button"
          variant="neutral"
          size="sm"
          leftIcon={<Plus size={14} />}
          onClick={() =>
            updateSteps([...steps, { type: 'hotkey', params: { keys: '' }, delay_ms: 200 }], true)
          }
        >
          Add Step
        </Button>
        {mode === 'sequence' && (
          <Button size="sm" variant="ghost" onClick={() =>
            updateSteps([...steps, { type: 'delay', params: {}, delay_ms: 1000 }], true)}>
            Add Wait
          </Button>
        )}
      </div>
    );
  }

  if (type === 'folder') {
    return (
      <div className="params-stack">
        {onFolderNameChange && (
          <FormField label="Folder Name">
            <Input
              value={folderName || ''}
              placeholder="e.g. Media Tools"
              onChange={(e) => onFolderNameChange(e.target.value)}
            />
          </FormField>
        )}
        <Surface tone="subtle" radius="md" padding={14} className="params-stack">
          <Text size="xs" tone="muted">
            Pressing this key opens a nested 18-key sub-deck with an automatic Back key in slot R0·C0.
          </Text>
          {onEnterFolder && (
            <Button
              type="button"
              variant="accent"
              size="sm"
              leftIcon={<FolderOpen size={15} />}
              onClick={onEnterFolder}
            >
              Open Folder to Configure Keys
            </Button>
          )}
        </Surface>
      </div>
    );
  }

  if (type === 'folder_back') {
    return (
      <Surface tone="subtle" radius="md" padding={14}>
        <Text size="xs" tone="muted">
          Returns up one level to the parent folder or page.
        </Text>
      </Surface>
    );
  }

  if (type === 'page') {
    const mode = String(params.mode || 'next');
    const pageIdx = Number(params.page_index ?? 0);
    const targetPage = pages[pageIdx] || pages[0];
    return (
      <div className="params-stack">
        <FormField label="Navigation">
          <SegmentedControl
            size="sm"
            aria-label="Page navigation mode"
            value={mode}
            onValueChange={(v) => setParam('mode', v, true)}
            options={[
              { value: 'next', label: 'Next' },
              { value: 'prev', label: 'Previous' },
              { value: 'goto', label: 'Go to…' },
            ]}
          />
        </FormField>

        {mode === 'goto' && (
          <FormField label="Target Page">
            <Select.Root
              value={String(pageIdx)}
              onValueChange={(val) => {
                if (val !== null) setParam('page_index', Number(val), true);
              }}
            >
              <Select.Trigger className="studio-full-select" aria-label="Target page">
                <Select.Value>
                  {targetPage ? `${pageIdx + 1}. ${targetPage.name}` : 'Select page'}
                </Select.Value>
                <Select.Icon />
              </Select.Trigger>
              <Select.Portal>
                <Select.Positioner sideOffset={8}>
                  <Select.Popup>
                    <Select.List>
                      {pages.map((pg, idx) => (
                        <Select.Item key={pg.id} value={String(idx)}>
                          <Select.ItemText>{`${idx + 1}. ${pg.name}`}</Select.ItemText>
                          <Select.ItemIndicator />
                        </Select.Item>
                      ))}
                    </Select.List>
                  </Select.Popup>
                </Select.Positioner>
              </Select.Portal>
            </Select.Root>
          </FormField>
        )}
      </div>
    );
  }

  if (type === 'profile') {
    const pid = String(params.profile_id || profiles[0]?.id || '');
    const selected = profiles.find((p) => p.id === pid) || profiles[0];
    return (
      <FormField label="Target Profile">
        <Select.Root
          value={pid}
          onValueChange={(val) => {
            if (val) setParam('profile_id', val, true);
          }}
        >
          <Select.Trigger className="studio-full-select" aria-label="Target profile">
            <Select.Value>{selected?.name || 'Select profile'}</Select.Value>
            <Select.Icon />
          </Select.Trigger>
          <Select.Portal>
            <Select.Positioner sideOffset={8}>
              <Select.Popup>
                <Select.List>
                  {profiles.map((p) => (
                    <Select.Item key={p.id} value={p.id}>
                      <Select.ItemText>{p.name}</Select.ItemText>
                      <Select.ItemIndicator />
                    </Select.Item>
                  ))}
                </Select.List>
              </Select.Popup>
            </Select.Positioner>
          </Select.Portal>
        </Select.Root>
      </FormField>
    );
  }

  if (type === 'brightness') {
    const mode = String(params.mode || 'up');
    const keyName = mode === 'set' ? 'value' : 'step';
    const numVal = Number(params[keyName] ?? (mode === 'set' ? 80 : 20));
    return (
      <div className="params-stack">
        <FormField label="Brightness Mode">
          <SegmentedControl
            size="sm"
            aria-label="Brightness mode"
            value={mode}
            onValueChange={(v) => setParam('mode', v, true)}
            options={[
              { value: 'up', label: 'Increase +' },
              { value: 'down', label: 'Decrease −' },
              { value: 'set', label: 'Exact %' },
            ]}
          />
        </FormField>

        <FormField label={mode === 'set' ? 'Brightness (%)' : 'Step (%)'}>
          <NumberField
            aria-label={mode === 'set' ? 'Brightness percentage' : 'Brightness step percentage'}
            min={5}
            max={100}
            step={5}
            value={numVal}
            onValueChange={(val) => setParam(keyName, val ?? 20, false)}
          />
        </FormField>
      </div>
    );
  }

  if (type === 'sleep') {
    return (
      <Surface tone="subtle" radius="md" padding={14}>
        <Text size="xs" tone="muted">
          Puts the AKP153 display to sleep (or activates your Sleep Screensaver if configured in Settings).
        </Text>
      </Surface>
    );
  }

  if (type === 'widget') {
    const kind = String(params.kind || 'clock');
    return (
      <div className="params-stack">
        <FormField label="Live Widget Type">
          <div className="studio-widget-grid" role="radiogroup" aria-label="Live widget type">
            {WIDGET_OPTS.map((w) => {
              const active = w.id === kind;
              const meta = WIDGET_META[w.id];
              return (
                <button
                  key={w.id}
                  type="button"
                  role="radio"
                  aria-checked={active}
                  className={`studio-choice-tile${active ? ' active' : ''}`}
                  onClick={() => setParam('kind', w.id, true)}
                >
                  <span className="studio-choice-icon">{meta?.icon}</span>
                  <span>{meta?.short || w.label}</span>
                </button>
              );
            })}
          </div>
        </FormField>

        {kind === 'weather' && (
          <div className="studio-field-row">
            <FormField label="City">
              <Input
                value={String(params.city || 'Paris')}
                placeholder="Paris, Tokyo, New York…"
                onChange={(e) => setParam('city', e.target.value, false)}
              />
            </FormField>
            <FormField label="Unit">
              <SegmentedControl
                size="sm"
                aria-label="Temperature unit"
                value={String(params.unit || 'C')}
                onValueChange={(v) => setParam('unit', v, true)}
                options={[
                  { value: 'C', label: '°C' },
                  { value: 'F', label: '°F' },
                ]}
              />
            </FormField>
          </div>
        )}

        {kind === 'world_clock' && (
          <div className="studio-field-row">
            <FormField label="Timezone / Offset">
              <Input
                value={String(params.timezone || 'UTC')}
                placeholder="UTC, UTC-5, Asia/Tokyo"
                onChange={(e) => setParam('timezone', e.target.value, false)}
              />
            </FormField>
            <FormField label="City Label">
              <Input
                value={String(params.label || 'UTC')}
                placeholder="NYC"
                maxLength={10}
                onChange={(e) => setParam('label', e.target.value, false)}
              />
            </FormField>
          </div>
        )}

        {kind === 'countdown' && (
          <div className="params-stack">
            <FormField label="Duration (seconds)" helperText="Tap key to start/pause; hold key to reset.">
              <NumberField
                aria-label="Countdown duration seconds"
                min={5}
                max={86400}
                step={30}
                value={Number(params.duration_sec ?? 300)}
                onValueChange={(v) => setParam('duration_sec', v ?? 300, true)}
              />
              <div className="studio-brightness-presets" style={{ marginTop: 8 }}>
                {[
                  { label: '1m', sec: 60 },
                  { label: '5m', sec: 300 },
                  { label: '15m', sec: 900 },
                  { label: '25m', sec: 1500 },
                ].map((p) => (
                  <Button
                    key={p.sec}
                    type="button"
                    size="sm"
                    variant={Number(params.duration_sec ?? 300) === p.sec ? 'accent' : 'ghost'}
                    onClick={() => setParam('duration_sec', p.sec, true)}
                  >
                    {p.label}
                  </Button>
                ))}
              </div>
            </FormField>

            {onTriggerSlot && (
              <div className="studio-field-row">
                <Button
                  type="button"
                  size="sm"
                  variant="accent"
                  leftIcon={<Play size={14} />}
                  onClick={() => onTriggerSlot(false)}
                >
                  Start / Pause
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="neutral"
                  leftIcon={<RefreshCw size={14} />}
                  onClick={() => onTriggerSlot(true)}
                >
                  Reset
                </Button>
              </div>
            )}
          </div>
        )}

        {kind === 'stopwatch' && (
          <Surface tone="subtle" radius="md" padding={12} className="params-stack">
            <Text size="xs" tone="muted">
              Tap the key to start or pause the stopwatch. Hold the key for 500ms to reset to 00:00.
            </Text>
            {onTriggerSlot && (
              <div className="studio-field-row">
                <Button
                  type="button"
                  size="sm"
                  variant="accent"
                  leftIcon={<Play size={14} />}
                  onClick={() => onTriggerSlot(false)}
                >
                  Start / Pause
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="neutral"
                  leftIcon={<RefreshCw size={14} />}
                  onClick={() => onTriggerSlot(true)}
                >
                  Reset
                </Button>
              </div>
            )}
          </Surface>
        )}

        {kind === 'now_playing' && (
          <Surface tone="subtle" radius="md" padding={12}>
            <Text size="xs" tone="muted">
              Displays live Windows album art, track title, and artist (Spotify, YouTube Music, Chrome, etc.). Tap the key to toggle Play/Pause.
            </Text>
          </Surface>
        )}

        {kind === 'python_widget' && (
          <div className="params-stack">
            <FormField label="Refresh Interval (seconds)">
              <NumberField
                aria-label="Python widget refresh interval seconds"
                min={2}
                max={3600}
                step={1}
                value={Number(params.interval_sec ?? 5)}
                onValueChange={(v) => setParam('interval_sec', v ?? 5, true)}
              />
            </FormField>
            <FormField
              label="Python Live Widget Script"
              helperText="Set value, subtitle, optional pct (0–100 gauge), and optional accent ('#22c55e') — or print() lines. Tap key to refresh now."
            >
              <PythonCodeEditor
                mode="widget"
                placeholder={"import psutil\nvalue = f'{psutil.cpu_percent():.0f}%'\nsubtitle = 'CUSTOM'\npct = psutil.cpu_percent()"}
                value={String(params.code || '')}
                onChange={(code) => setParam('code', code, false)}
              />
            </FormField>
          </div>
        )}

        {kind === 'note' && (
          <>
            <FormField label="Sticky Note Label">
              <Input
                value={String(params.text || 'TASKS')}
                placeholder="Short reminder or counter label"
                maxLength={18}
                onChange={(e) => setParam('text', e.target.value, false)}
              />
            </FormField>
            <label className="studio-switch-row">
              <Switch
                checked={params.counter !== false}
                onCheckedChange={(checked) => setParam('counter', checked, true)}
              />
              <span>Press-to-increment counter (hold to reset)</span>
            </label>
          </>
        )}
      </div>
    );
  }

  if (type === 'elgato_plugin') {
    const pluginId = String(params.plugin_id || '');
    const actionUuid = String(params.action_uuid || '');
    const contextId = String(params.context_id || '');
    const settings =
      params.settings && typeof params.settings === 'object' && !Array.isArray(params.settings)
        ? (params.settings as Record<string, unknown>)
        : {};
    const selectedPlugin = installedPlugins.find((p) => p.id === pluginId);
    const keypadActions = (selectedPlugin?.actions || []).filter((a) => a.supports_keypad);
    const selectedAction = keypadActions.find((a) => a.uuid === actionUuid);

    if (installedPlugins.length === 0) {
      return (
        <Surface tone="subtle" radius="md" padding={14} className="params-stack">
          <Text size="xs" tone="muted">
            No Elgato Stream Deck plugins are installed yet. Install a `.streamDeckPlugin` archive or scan local Elgato / Stream Dock plugins in Settings.
          </Text>
          {onOpenPluginManager && (
            <div>
              <Button
                type="button"
                size="sm"
                variant="accent"
                leftIcon={<Puzzle size={14} />}
                onClick={onOpenPluginManager}
              >
                Open Plugin Manager
              </Button>
            </div>
          )}
        </Surface>
      );
    }

    const renderPluginThumb = (iconUrl?: string) =>
      iconUrl ? (
        <img
          src={iconUrl}
          alt=""
          style={{ width: 18, height: 18, borderRadius: 4, objectFit: 'contain', flexShrink: 0 }}
        />
      ) : (
        <Puzzle size={15} style={{ flexShrink: 0, opacity: 0.8 }} />
      );

    return (
      <div className="params-stack">
        <FormField label="Installed Plugin">
          <Select.Root
            value={pluginId}
            onValueChange={(nextPid) => {
              if (!nextPid) return;
              const p = installedPlugins.find((item) => item.id === nextPid);
              const firstAct = p?.actions.find((a) => a.supports_keypad);
              onChange(
                {
                  ...action,
                  params: {
                    ...params,
                    plugin_id: nextPid,
                    action_uuid: firstAct?.uuid || '',
                    context_id: contextId || `ctx_${Math.random().toString(36).slice(2, 10)}`,
                    state: 0,
                    settings: {},
                    use_plugin_visuals: params.use_plugin_visuals !== false,
                  },
                },
                true,
              );
            }}
          >
            <Select.Trigger className="studio-full-select" aria-label="Select Elgato plugin">
              <Select.Value>
                {selectedPlugin ? (
                  <span className="studio-select-with-icon">
                    {renderPluginThumb(selectedPlugin.icon_url)}
                    <span>{selectedPlugin.name}</span>
                    {selectedPlugin.version && (
                      <span className="studio-action-cat" style={{ marginLeft: 4 }}>
                        v{selectedPlugin.version}
                      </span>
                    )}
                  </span>
                ) : (
                  'Choose a plugin…'
                )}
              </Select.Value>
              <Select.Icon />
            </Select.Trigger>
            <Select.Portal>
              <Select.Positioner sideOffset={8}>
                <Select.Popup className="studio-select-popup-tall">
                  <Select.List>
                    {installedPlugins.map((p) => (
                      <Select.Item key={p.id} value={p.id}>
                        <Select.ItemText>
                          <span className="studio-action-opt">
                            <span className="studio-select-with-icon">
                              {renderPluginThumb(p.icon_url)}
                              <span>{p.name}</span>
                            </span>
                            {p.version && <span className="studio-action-cat">v{p.version}</span>}
                          </span>
                        </Select.ItemText>
                        <Select.ItemIndicator />
                      </Select.Item>
                    ))}
                  </Select.List>
                </Select.Popup>
              </Select.Positioner>
            </Select.Portal>
          </Select.Root>
        </FormField>

        {selectedPlugin && (
          <FormField label="Plugin Action">
            <Select.Root
              value={actionUuid}
              onValueChange={(nextUuid) => {
                if (!nextUuid) return;
                onChange(
                  {
                    ...action,
                    params: {
                      ...params,
                      action_uuid: nextUuid,
                      context_id: contextId || `ctx_${Math.random().toString(36).slice(2, 10)}`,
                      state: 0,
                      settings: {},
                    },
                  },
                  true,
                );
              }}
            >
              <Select.Trigger className="studio-full-select" aria-label="Select plugin action">
                <Select.Value>
                  {selectedAction ? (
                    <span className="studio-select-with-icon">
                      {renderPluginThumb(selectedAction.icon_url || selectedPlugin.icon_url)}
                      <span>{selectedAction.name}</span>
                    </span>
                  ) : (
                    'Choose an action…'
                  )}
                </Select.Value>
                <Select.Icon />
              </Select.Trigger>
              <Select.Portal>
                <Select.Positioner sideOffset={8}>
                  <Select.Popup className="studio-select-popup-tall">
                    <Select.List>
                      {keypadActions.map((a) => (
                        <Select.Item key={a.uuid} value={a.uuid}>
                          <Select.ItemText>
                            <span className="studio-select-with-icon">
                              {renderPluginThumb(a.icon_url || selectedPlugin.icon_url)}
                              <span>{a.name}</span>
                            </span>
                          </Select.ItemText>
                          <Select.ItemIndicator />
                        </Select.Item>
                      ))}
                    </Select.List>
                  </Select.Popup>
                </Select.Positioner>
              </Select.Portal>
            </Select.Root>
          </FormField>
        )}

        <label className="studio-switch-row">
          <Switch
            checked={params.use_plugin_visuals !== false}
            onCheckedChange={(checked) => setParam('use_plugin_visuals', checked, true)}
          />
          <span>Let plugin control key icon &amp; title</span>
        </label>

        {selectedPlugin && selectedAction && contextId && (
          <PluginPropertyInspector
            plugin={selectedPlugin}
            actionDef={selectedAction}
            contextId={contextId}
            slotKey={selectedKey}
            settings={settings}
            onUpdateSettings={(nextSettings) => setParam('settings', nextSettings, true)}
            onOpenPluginManager={onOpenPluginManager}
          />
        )}
      </div>
    );
  }

  return null;
}
