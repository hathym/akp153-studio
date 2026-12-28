import { useState } from 'react';
import { Palette, Settings, Sparkles, Wand2 } from 'lucide-react';
import {
  Alert,
  Button,
  Dialog,
  FormField,
  LiquidTabs,
  Surface,
  Text,
  Textarea,
} from '@mercuryui/ui';
import { studioApi } from '../api/studioApi';
import { ButtonWidgetEditor } from './ButtonWidgetEditor';
import type { ButtonWidget, SlotConfig } from '../types/studio';
import { formatSlotTitle } from '../constants/studio';

interface AiStudioDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  selectedKey: number;
  slot?: SlotConfig;
  onAddWidget: (widget: ButtonWidget) => Promise<void>;
  llmConfigured: boolean;
  onBeforeMutate: () => void;
  onOpenSettings: () => void;
  onNotify: (msg: string, tone?: 'accent' | 'danger') => void;
}

const KEY_EXAMPLES = [
  'Toggle mute on spotify.exe with green/red styles',
  'Capture active window screenshot and debug errors',
  'Run git pull in PowerShell and log output',
];

const WIDGET_EXAMPLES = [
  'Show CPU usage as a green ring, amber at 70% and red at 90%',
  'OBS recording time in a red badge at the top left',
  'Bitcoin price in USD every 60 seconds, full tile',
  'Weather in Paris in Celsius with a weather icon',
];

const PROFILE_EXAMPLES = [
  'Blender 3D modeling & viewport navigation',
  'DaVinci Resolve editing & color grading',
  'VS Code + Git developer productivity',
  'Streamer control desk with OBS, audio & timers',
];

export function AiStudioDialog({
  open,
  onOpenChange,
  selectedKey,
  slot,
  onAddWidget,
  llmConfigured,
  onBeforeMutate,
  onOpenSettings,
  onNotify,
}: AiStudioDialogProps) {
  const [tab, setTab] = useState<'key' | 'widget' | 'profile' | 'style'>('key');
  const [widgetPrompt, setWidgetPrompt] = useState('');
  const [draft, setDraft] = useState<ButtonWidget>();
  const [reviewed, setReviewed] = useState(false);
  const full = (slot?.widgets?.length ?? 0) >= 8;
  const [keyPrompt, setKeyPrompt] = useState('');
  const [profilePrompt, setProfilePrompt] = useState('');
  const [palettePrompt, setPalettePrompt] = useState(
    'Mercury matte palette: dark tinted backgrounds grouped by category with Tangerine, Butter, Pistachio, Periwinkle, and Sky accents',
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const slotInfo = formatSlotTitle(selectedKey);

  const runWidget = async () => {
    if (busy || full || !widgetPrompt.trim()) return;
    setBusy(true);
    setError('');
    try {
      if (!draft) {
        const result = await studioApi.generateWidget(widgetPrompt.trim(), !slot);
        setReviewed(false);
        setDraft(result.widget);
        return;
      }
      if (draft.kind === 'python_widget' && (!reviewed || !draft.code?.trim())) return;
      await onAddWidget(draft);
      onNotify(`Added live widget to ${slotInfo.title}`);
      setDraft(undefined);
      setWidgetPrompt('');
      onOpenChange(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Widget generation failed');
    } finally {
      setBusy(false);
    }
  };

  const runBuildKey = async () => {
    if (!keyPrompt.trim()) return;
    setBusy(true);
    setError('');
    onBeforeMutate();
    try {
      await studioApi.generateSlot(keyPrompt.trim(), selectedKey);
      onNotify(`Generated key for ${slotInfo.title}`);
      setKeyPrompt('');
      onOpenChange(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Generation failed');
    } finally {
      setBusy(false);
    }
  };

  const runBuildProfile = async () => {
    if (!profilePrompt.trim()) return;
    setBusy(true);
    setError('');
    onBeforeMutate();
    try {
      await studioApi.generateProfile(profilePrompt.trim());
      onNotify('Generated AI profile!');
      setProfilePrompt('');
      onOpenChange(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Generation failed');
    } finally {
      setBusy(false);
    }
  };

  const runAutoStyle = async () => {
    setBusy(true);
    setError('');
    onBeforeMutate();
    try {
      const res = await studioApi.autoStylePage(palettePrompt.trim());
      onNotify(`Auto-styled ${res.updated} key(s) on active page`);
      onOpenChange(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Auto-style failed');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Backdrop />
        <Dialog.Popup className="studio-dialog-popup">
          <Dialog.Title>AI Studio</Dialog.Title>
          <Dialog.Description>
            Use your configured AI provider to create keys, live widgets and profiles, or style a page.
          </Dialog.Description>

          {!llmConfigured && (
            <Alert
              tone="warning"
              title="Configure an LLM provider first"
              description="Set a Base URL and Model (plus API key if using a cloud provider) in Studio Settings."
              action={
                <Button
                  size="sm"
                  variant="neutral"
                  leftIcon={<Settings size={14} />}
                  onClick={() => {
                    onOpenChange(false);
                    onOpenSettings();
                  }}
                >
                  Open Settings
                </Button>
              }
              style={{ marginTop: 12 }}
            />
          )}

          {error && (
            <Alert tone="danger" title="LLM Error" description={error} style={{ marginTop: 12 }} />
          )}

          <div style={{ marginTop: 14 }}>
            <LiquidTabs
              aria-label="AI Studio mode"
              className="studio-inspector-tabs"
              value={tab}
              onValueChange={(v) => {
                setError('');
                setTab(v as 'key' | 'widget' | 'profile' | 'style');
              }}
              options={[
                { value: 'key', label: `Build ${slotInfo.short}` },
                { value: 'widget', label: 'Live Widget' },
                { value: 'profile', label: 'Build Profile' },
                { value: 'style', label: 'Auto-Style' },
              ]}
            />
          </div>

          <div className="params-stack" style={{ marginTop: 14 }}>
            {tab === 'key' && (
              <>
                <FormField label={`Describe what ${slotInfo.title} should do`}>
                  <Textarea
                    rows={3}
                    autoGrow={false}
                    value={keyPrompt}
                    placeholder="e.g. Create a key that formats JSON in my clipboard and pastes it back"
                    onChange={(e) => setKeyPrompt(e.target.value)}
                  />
                </FormField>

                <div className="studio-chip-grid">
                  {KEY_EXAMPLES.map((ex) => (
                    <button
                      key={ex}
                      type="button"
                      className="studio-session-pill"
                      onClick={() => setKeyPrompt(ex)}
                    >
                      {ex}
                    </button>
                  ))}
                </div>

                <Dialog.Actions>
                  <Dialog.Close render={<Button variant="ghost">Cancel</Button>} />
                  <Button
                    variant="accent"
                    loading={busy}
                    disabled={!keyPrompt.trim()}
                    leftIcon={<Sparkles size={15} />}
                    onClick={() => void runBuildKey()}
                  >
                    Generate Key
                  </Button>
                </Dialog.Actions>
              </>
            )}

            {tab === 'widget' && (
              <>
                {full && <Alert tone="warning" title="This key has eight widgets" description="Remove a layer in Widgets before adding another." />}
                {draft ? (
                  <>
                    <Text size="sm">Review widget for {slotInfo.title}</Text>
                    <Text size="xs" tone="muted">{widgetPrompt}</Text>
                    <ButtonWidgetEditor draft widgets={[draft]} onChange={([next]) => {
                      if (next.code !== draft.code) setReviewed(false);
                      setDraft(next);
                    }} />
                    {draft.kind === 'python_widget' && (
                      <label style={{ fontSize: 13 }}>
                        <input type="checkbox" checked={reviewed} onChange={e => setReviewed(e.target.checked)} />
                        {' '}I reviewed this Python script and trust it to run automatically.
                      </label>
                    )}
                  </>
                ) : (
                  <>
                    <FormField label={`What should ${slotInfo.title} display?`}>
                      <Textarea rows={3} autoGrow={false} value={widgetPrompt} disabled={busy}
                        placeholder="Show my microphone mute state in a top-right badge"
                        onChange={e => setWidgetPrompt(e.target.value)} />
                    </FormField>
                    <div className="studio-chip-grid">
                      {WIDGET_EXAMPLES.map(example => (
                        <button key={example} type="button" className="studio-session-pill" disabled={busy}
                          onClick={() => setWidgetPrompt(example)}>{example}</button>
                      ))}
                    </div>
                    <Text size="xs" tone="muted">Review the draft before adding it. Existing actions and widgets stay in place.</Text>
                  </>
                )}
                <Dialog.Actions>
                  {draft ? <Button variant="ghost" disabled={busy} onClick={() => {
                    setDraft(undefined);
                    setError('');
                  }}>Edit prompt</Button> : <Dialog.Close render={<Button variant="ghost">Cancel</Button>} />}
                  <Button variant="accent" loading={busy} leftIcon={<Sparkles size={15} />}
                    disabled={busy || full || !widgetPrompt.trim() || (draft?.kind === 'python_widget' && (!reviewed || !draft.code?.trim()))}
                    onClick={() => void runWidget()}>
                    {draft ? 'Add Widget' : 'Generate Widget'}
                  </Button>
                </Dialog.Actions>
              </>
            )}

            {tab === 'profile' && (
              <>
                <FormField label="Describe the app or workflow for a full 18-key profile">
                  <Textarea
                    rows={3}
                    autoGrow={false}
                    value={profilePrompt}
                    placeholder="e.g. Figma UI design shortcuts + window controls + live clock/CPU/RAM"
                    onChange={(e) => setProfilePrompt(e.target.value)}
                  />
                </FormField>

                <div className="studio-chip-grid">
                  {PROFILE_EXAMPLES.map((ex) => (
                    <button
                      key={ex}
                      type="button"
                      className="studio-session-pill"
                      onClick={() => setProfilePrompt(ex)}
                    >
                      {ex}
                    </button>
                  ))}
                </div>

                <Dialog.Actions>
                  <Dialog.Close render={<Button variant="ghost">Cancel</Button>} />
                  <Button
                    variant="accent"
                    loading={busy}
                    disabled={!profilePrompt.trim()}
                    leftIcon={<Wand2 size={15} />}
                    onClick={() => void runBuildProfile()}
                  >
                    Generate 18-Key Profile
                  </Button>
                </Dialog.Actions>
              </>
            )}

            {tab === 'style' && (
              <>
                <Surface tone="subtle" radius="md" padding={12}>
                  <Text size="xs" tone="muted">
                    Analyzes every configured key on the current page, shortens verbose titles, picks matching icons/emojis, and harmonizes colors without changing any actions. Supports Undo (Ctrl+Z).
                  </Text>
                </Surface>

                <FormField label="Palette / Style Direction">
                  <Textarea
                    rows={2}
                    autoGrow={false}
                    value={palettePrompt}
                    onChange={(e) => setPalettePrompt(e.target.value)}
                  />
                </FormField>

                <Dialog.Actions>
                  <Dialog.Close render={<Button variant="ghost">Cancel</Button>} />
                  <Button
                    variant="accent"
                    loading={busy}
                    leftIcon={<Palette size={15} />}
                    onClick={() => void runAutoStyle()}
                  >
                    Auto-Style Active Page
                  </Button>
                </Dialog.Actions>
              </>
            )}
          </div>
        </Dialog.Popup>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
