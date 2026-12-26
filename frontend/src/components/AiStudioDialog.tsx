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
import { formatSlotTitle } from '../constants/studio';

interface AiStudioDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  selectedKey: number;
  llmConfigured: boolean;
  onBeforeMutate: () => void;
  onOpenSettings: () => void;
  onNotify: (msg: string, tone?: 'accent' | 'danger') => void;
}

const KEY_EXAMPLES = [
  'Toggle mute on spotify.exe with green/red styles',
  'Live widget showing Bitcoin price in USD every 60s',
  'Capture active window screenshot and debug errors',
  'Run git pull in PowerShell and log output',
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
  llmConfigured,
  onBeforeMutate,
  onOpenSettings,
  onNotify,
}: AiStudioDialogProps) {
  const [tab, setTab] = useState<'key' | 'profile' | 'style'>('key');
  const [keyPrompt, setKeyPrompt] = useState('');
  const [profilePrompt, setProfilePrompt] = useState('');
  const [palettePrompt, setPalettePrompt] = useState(
    'Mercury matte palette: dark tinted backgrounds grouped by category with Tangerine, Butter, Pistachio, Periwinkle, and Sky accents',
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const slotInfo = formatSlotTitle(selectedKey);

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
            Use your configured OpenAI-compatible LLM (OpenAI, Ollama, LM Studio, OpenRouter, Groq, or Gemini) to generate keys, full 18-key profiles, or harmonize tile styling.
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
                setTab(v as 'key' | 'profile' | 'style');
              }}
              options={[
                { value: 'key', label: `Build ${slotInfo.short}` },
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
