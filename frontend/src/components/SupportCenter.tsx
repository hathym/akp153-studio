import { useEffect, useState } from 'react';
import { Button, Dialog, Surface, Switch, Text } from '@mercuryui/ui';
import { AudioLines, Circle, Mic, MicOff, Plus, Usb } from 'lucide-react';
import { studioApi } from '../api/studioApi';
import type { DeviceStatus, DiagnosticReport, ProfileTemplateMeta, SupportStatus } from '../types/studio';
import type { SettingsTab } from './SettingsDialog';

export type SupportView = 'setup' | 'health' | null;
interface Props {
  view: SupportView;
  setView: (view: SupportView) => void;
  device: DeviceStatus;
  templates: ProfileTemplateMeta[];
  onSettings: (tab: SettingsTab) => void;
}

function hardware(report: DiagnosticReport) {
  switch (report.usb) {
    case 'connected': return `Connected / protocol v${report.protocol ?? '?'}`;
    case 'asleep': return 'Connected and asleep. Press a deck key to wake it.';
    case 'busy': return 'Device in use. Quit the vendor app, including its tray process, then reconnect.';
    case 'access': return 'Access denied. Close other deck controllers and reconnect the USB cable.';
    case 'permissions': return report.platform === 'linux'
      ? 'Install the Studio udev rules and reconnect the deck. See the hardware guide below.'
      : 'Allow Input Monitoring for Studio or your terminal, then reopen Studio.';
    case 'scan_failed': return 'USB scan failed. Reconnect the deck directly and rescan.';
    case 'open_failed': return 'Deck detected but could not open. Close other deck apps and reconnect.';
    case 'detected': return 'Deck detected. Studio retries the connection every two seconds.';
    default: return 'No supported deck found. Check the USB data cable and port, or continue without hardware.';
  }
}

function PracticeDeck() {
  const [muted, setMuted] = useState(false);
  const [recording, setRecording] = useState(false);
  const [score, setScore] = useState(0);
  return <>
    <div className="practice-deck">
      <button type="button" aria-pressed={recording} onClick={() => setRecording(!recording)}>
        <Circle size={23} fill={recording ? 'currentColor' : 'none'} />{recording ? 'Stop' : 'Record'}
      </button>
      <button type="button" aria-pressed={muted} onClick={() => setMuted(!muted)}>
        {muted ? <MicOff /> : <Mic />}{muted ? 'Unmute' : 'Mute'}
      </button>
      <button type="button" onClick={() => setScore(n => n + 1)}><Plus />Score {score}</button>
      <div aria-live="polite"><AudioLines /><strong>{recording ? 'REC' : 'IDLE'}</strong>
        <span>{muted ? 'Muted' : 'Mic on'}</span><span>Score {score}</span></div>
    </div>
    <Text size="sm">Try recording, muting the mic and raising the score. These demo keys only change the preview.</Text>
  </>;
}

export function SupportCenter({ view, setView, device, templates, onSettings }: Props) {
  const [status, setStatus] = useState<SupportStatus>();
  const [report, setReport] = useState<DiagnosticReport>();
  const [step, setStep] = useState(0);
  const [template, setTemplate] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [dismissed, setDismissed] = useState('');
  const [automatic, setAutomatic] = useState(false);
  const setup = view === 'setup';

  useEffect(() => {
    let active = true;
    studioApi.support().then(data => {
      if (!active) return;
      setStatus(data);
      setAutomatic(data.automatic);
      if (!data.setup_complete) setView('setup');
    }).catch(() => { if (active) setError('Cannot read Studio preferences. Reopen diagnostics to retry.'); });
    return () => { active = false; };
  }, [setView]);

  useEffect(() => {
    if (!status?.automatic) return;
    let active = true;
    const check = () => studioApi.checkRelease().then(data => {
      if (active) setStatus(data);
    }).catch(() => { /* Keep the last successful check while offline. */ });
    void check();
    const timer = window.setInterval(check, 3600000);
    return () => { active = false; window.clearInterval(timer); };
  }, [status?.automatic]);

  useEffect(() => {
    if (!view) return;
    setError('');
    let active = true;
    if (view === 'health') {
      studioApi.support().then(data => { if (active) setStatus(data); })
        .catch(() => { if (active) setError('Cannot read Studio preferences.'); });
    }
    const refresh = () => studioApi.diagnostics().then(data => {
      if (active) setReport(data);
    }).catch(() => { if (active) setError('Cannot load diagnostics. Check the Studio connection.'); });
    void refresh();
    const timer = window.setInterval(refresh, 5000);
    return () => { active = false; window.clearInterval(timer); };
  }, [view, device.connected, device.error, device.asleep]);

  async function run(task: () => Promise<void>) {
    setBusy(true);
    setError('');
    try { await task(); }
    catch (e) { setError(e instanceof Error ? e.message : 'Please try again.'); }
    finally { setBusy(false); }
  }

  function finish(apply: boolean) {
    void run(async () => {
      const updated = await studioApi.saveSupport({ setup_complete: true,
        automatic: apply ? automatic : Boolean(status?.automatic) });
      setStatus(updated);
      if (apply && template) await studioApi.createProfileTemplate(template);
      setView(null);
      setTemplate('');
      setStep(0);
    });
  }

  const usb = <Surface tone="subtle" radius="md" padding={14} className="params-stack">
    <div className="studio-inline-row-between">
      <strong><Usb size={15} /> USB deck{report ? ` / ${report.detected} detected` : ''}</strong>
      <Button size="sm" variant="neutral" disabled={busy} onClick={() => void run(async () => {
        setReport(await studioApi.diagnostics(true));
      })}>Rescan</Button>
    </div>
    <Text size="sm">{report ? hardware(report) : 'Checking hardware...'}</Text>
    {device.error && !device.connected && <details>
      <summary>Local error details</summary>
      <Text size="xs" tone="muted">{device.error}</Text>
    </details>}
    {report && report.usb !== 'connected' &&
      <a href="https://github.com/hathym/akp153-studio/blob/main/docs/getting-started.md#supported-hardware"
        target="_blank" rel="noreferrer">Supported devices and setup guide</a>}
  </Surface>;

  const updates = <label className="studio-switch-row">
    <Switch disabled={busy} checked={setup ? automatic : Boolean(status?.automatic)}
      onCheckedChange={enabled => {
        if (setup) setAutomatic(enabled);
        else void run(async () => setStatus(await studioApi.saveSupport({ automatic: enabled })));
      }} />
    <span>Check GitHub daily for new Studio releases</span>
  </label>;

  if (!view) return status?.available && status.automatic && dismissed !== status.latest ? (
    <aside role="status" className="studio-update-notice">
      Studio v{status.latest} is available
      <Button size="sm" variant="accent" onClick={() => setView('health')}>Review</Button>
      <Button size="sm" variant="ghost" onClick={() => setDismissed(status.latest)}>Dismiss</Button>
    </aside>
  ) : null;

  const titles = ['Connect your deck', 'Try the keys', 'Choose your starting layout'];
  return <Dialog.Root open onOpenChange={open => {
    if (!open && !busy) {
      if (setup) finish(false);
      else { setView(null); setError(''); }
    }
  }}>
    <Dialog.Portal>
      <Dialog.Backdrop />
      <Dialog.Popup className="studio-dialog-popup studio-support">
        <Dialog.Title>{setup ? titles[step] : 'Studio diagnostics'}</Dialog.Title>
        <Dialog.Description>{setup ? `AKP153 Studio / Step ${step + 1} of 3`
          : `Studio v${status?.current || report?.version || '...'} / Local status`}</Dialog.Description>
        <div className="params-stack">
          {error && <div role="alert">{error}</div>}
          {setup ? <>
            {step === 0 && <>
              {usb}
              <Text size="sm">Close the vendor app before connecting. You can design a layout now and plug in your deck later.</Text>
            </>}
            {step === 1 && <PracticeDeck />}
            {step === 2 && <>
              <select aria-label="Starter layout" className="studio-step-condition" value={template}
                onChange={event => setTemplate(event.target.value)}>
                <option value="">Keep my current layout</option>
                {templates.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
              </select>
              <Text size="sm">{templates.find(t => t.id === template)?.description ||
                'Explore the current profile or choose a starter layout to create and activate a new profile.'}</Text>
              {updates}
              <Text size="xs" tone="muted">Updates are optional. Studio never installs them automatically.</Text>
            </>}
          </> : <>
            {usb}
            {report && <Surface tone="subtle" radius="md" padding={14} className="params-stack">
              <strong>Integrations</strong>
              <div className="studio-inline-row-between">
                <span>OBS tally / {report.obs}</span>
                <Button size="sm" variant="ghost" onClick={() => onSettings('integrations')}>Configure OBS</Button>
              </div>
              {report.obs === 'disconnected' && <Text size="xs">Start OBS and check the WebSocket server, port and password.</Text>}
              <div className="studio-inline-row-between">
                <span>Plugins / {report.plugins.running} running of {report.plugins.installed}, {report.plugins.errors} errors</span>
                <Button size="sm" variant="ghost" onClick={() => onSettings('plugins')}>Manage</Button>
              </div>
              <Text size="sm">Node.js / {report.node_major ? `v${report.node_major}` : 'Not detected. Required for JavaScript plugins.'}</Text>
              <Text size="sm">LAN companion / {report.companion ? 'Enabled in Settings' : 'Off in Settings'}</Text>
              <Text size="sm">{report.recent_errors} errors in recent activity. Check the Activity Console for details.</Text>
              <a href="/api/diagnostics?download=1" download>Export diagnostic summary (.json)</a>
              <Text size="xs" tone="muted">Includes versions, hardware status and counts. Excludes logs, serial numbers, paths, profiles and credentials.</Text>
            </Surface>}
            <Surface tone="subtle" radius="md" padding={14} className="params-stack">
              <div className="studio-inline-row-between">
                <strong>Studio updates</strong>
                <Button size="sm" variant="neutral" disabled={busy} onClick={() => void run(async () => {
                  setStatus(await studioApi.checkRelease(true));
                })}>Check now</Button>
              </div>
              {updates}
              {status?.available && status.url && /^https?:\/\//i.test(status.url) && <a href={status.url} target="_blank" rel="noopener noreferrer">
                View v{status.latest} release notes and downloads</a>}
              {status?.checked_at ? <Text size="xs" tone="muted">
                {status.available ? '' : 'No newer stable release. '}Last checked {new Date(status.checked_at * 1000).toLocaleString()}
              </Text> : <Text size="xs" tone="muted">Checks the latest stable release on GitHub. Downloads are manual.</Text>}
            </Surface>
          </>}
        </div>
        <Dialog.Actions>
          {setup ? <>
            <Button size="sm" variant="ghost" disabled={busy} onClick={() => finish(false)}>Skip setup</Button>
            {step > 0 && <Button size="sm" variant="neutral" disabled={busy} onClick={() => setStep(step - 1)}>Back</Button>}
            <Button size="sm" variant="accent" disabled={busy}
              onClick={() => step === 2 ? finish(true) : setStep(step + 1)}>
              {step === 2 ? 'Open Studio' : 'Next'}
            </Button>
          </> : <>
            <Button variant="neutral" disabled={busy} onClick={() => {
              setStep(0); setAutomatic(Boolean(status?.automatic)); setError(''); setView('setup');
            }}>Run setup</Button>
            <Dialog.Close render={<Button variant="accent">Done</Button>} />
          </>}
        </Dialog.Actions>
      </Dialog.Popup>
    </Dialog.Portal>
  </Dialog.Root>;
}
