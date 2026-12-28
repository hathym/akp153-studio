import { useEffect, useState } from 'react';
import { Badge, Button, Input, Textarea } from '@mercuryui/ui';
import { ArrowLeft, ArrowRight, Check, Send } from 'lucide-react';
import { initialCanvas, liveRequest, titleTiles, type LiveItem, type WebhookReply } from '../liveDeck';
import { CanvasPreview } from './LiveCanvas';
import { LiveCopy, McpDiagnostics } from './LiveDeckSettings';

export type LabMode = 'notification' | 'webhook' | 'progress' | 'approval';

const modes = [
  { id: 'notification', label: 'Notification' },
  { id: 'webhook', label: 'Webhook' },
  { id: 'progress', label: 'Progress' },
  { id: 'approval', label: 'Agent approval' },
] as const;

const textKeys = [1, 2, 3, 4, 6, 7, 8, 9];
const samples = {
  Notification: { title: 'Build complete' },
  Choices: { title: 'Deploy preview?', choices: ['Approve', 'Decline'], ttl: 60 },
  Progress: { title: 'Packaging build', progress: 40 },
};

function NotificationPreview({ item, onPress }: { item?: LiveItem; onPress?: (key: number) => void }) {
  const title = titleTiles(item?.title || '', 10, 8);
  const choices = item?.choices ?? [];
  return <div className="canvas-preview notification-preview" aria-label="18-tile notification preview">
    {Array.from({ length: 18 }, (_, key) => {
      if (!item) return <div key={key} className="canvas-tile canvas-tile-idle" />;
      if (key === 16 || (key >= 12 && key < 12 + choices.length)) {
        const label = key === 16 ? 'Dismiss' : choices[key - 12];
        return <button type="button" className="canvas-tile canvas-control" key={key} onClick={() => onPress?.(key)}>{label}</button>;
      }
      const text = key === 0 ? item.source : key === 10 && item.progress !== undefined ? item.progress + '%' : title[textKeys.indexOf(key)];
      return <div key={key} className={'canvas-tile ' + (key === 0 || key === 10 ? 'canvas-tile-heading' : '')}>{text}</div>;
    })}
    {item?.progress !== undefined && <progress className="notification-progress" aria-label="Simulated progress" max={100} value={item.progress} />}
    {!item && <div className="canvas-preview-empty"><span>Preview idle</span></div>}
  </div>;
}

function WebhookTester({ onPractice }: { onPractice?: () => void }) {
  const [payload, setPayload] = useState(JSON.stringify(samples.Choices, null, 2));
  const [reply, setReply] = useState<WebhookReply>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function send() {
    setBusy(true);
    setError('');
    try {
      const result = await liveRequest<WebhookReply>({ op: 'webhook-test', payload });
      setReply(result);
      if (result.status === 200) onPractice?.();
    } catch (e) {
      setError((e as Error).message);
    } finally { setBusy(false); }
  }
  async function press(key: number) {
    if (!reply?.item) return;
    setBusy(true);
    setError('');
    try {
      await liveRequest({ op: 'webhook-answer', id: reply.item.id, key });
      setPayload(JSON.stringify({ id: reply.item.id }, null, 2));
      setReply({ ...reply, item: undefined });
    } catch (e) {
      setError((e as Error).message);
    } finally { setBusy(false); }
  }
  return <div className="live-stack">
    <div className="lab-webhook">
      <form className="lab-request live-stack" onSubmit={event => { event.preventDefault(); void send(); }}>
        <div className="live-section-head"><h3>Request</h3><code className="live-muted">POST /api/live/webhook</code></div>
        <Textarea className="live-json-input" aria-label="Webhook request JSON" value={payload} rows={6} spellCheck={false}
          onChange={event => setPayload(event.target.value)} />
        <div className="lab-request-actions">
          <label className="live-field live-inline-field"><span className="live-sr-only">Load a sample request</span>
            <select value="" onChange={event => {
              const sample = samples[event.target.value as keyof typeof samples];
              if (sample) setPayload(JSON.stringify(sample, null, 2));
            }}>
              <option value="">Load sample</option>
              {Object.keys(samples).map(name => <option key={name}>{name}</option>)}
            </select>
          </label>
          <Button size="sm" type="submit" variant="primary" leftIcon={<Send size={14} />} disabled={busy || !payload.trim()}>Send request</Button>
        </div>
      </form>
      <section className="lab-response live-stack">
        <div className="live-section-head"><h3>Response</h3>{reply && <Badge tone={reply.status < 400 ? 'accent' : 'danger'}>HTTP {reply.status}</Badge>}</div>
        {reply ? <div className="live-code"><pre>{JSON.stringify(reply.body, null, 2)}</pre>
          <LiveCopy value={JSON.stringify(reply.body, null, 2)} label="Copy response" /></div>
          : <p className="live-muted">Send a request to see the status and response body.</p>}
        {reply?.body.id && <div><Button size="sm" variant="neutral"
          onClick={() => setPayload(JSON.stringify({ id: reply.body.id }, null, 2))}>Load status request</Button></div>}
      </section>
    </div>
    {reply?.item && <div className="lab-preview-wrap"><NotificationPreview item={reply.item} onPress={key => { if (!busy) void press(key); }} /></div>}
    {error && <p className="live-error" role="alert">{error}</p>}
  </div>;
}

function LocalSimulator({ mode, onPractice }: { mode: Exclude<LabMode, 'webhook'>; onPractice?: () => void }) {
  const [title, setTitle] = useState(mode === 'approval' ? 'Allow the agent to deploy?' : mode === 'progress' ? 'Building preview' : 'Build complete');
  const [actions, setActions] = useState(true);
  const [item, setItem] = useState<LiveItem>();
  const [running, setRunning] = useState(false);
  const [outcome, setOutcome] = useState('');
  const currentProgress = item?.progress;
  useEffect(() => {
    if (!running || currentProgress === undefined || currentProgress >= 100) return;
    const timer = window.setTimeout(() => {
      const next = Math.min(100, currentProgress + 4);
      setItem(prev => prev ? { ...prev, progress: next } : prev);
      if (next === 100) {
        setRunning(false);
        setOutcome('Progress reached 100%.');
        onPractice?.();
      }
    }, 140);
    return () => clearTimeout(timer);
  }, [running, currentProgress, onPractice]);

  function send() {
    setItem({ id: 'preview', title: title.trim(), source: mode === 'approval' ? 'MCP' : 'Studio',
      choices: mode === 'approval' ? ['Approve', 'Decline'] : mode === 'notification' && actions ? ['Review', 'Later'] : [],
      progress: mode === 'progress' ? 0 : undefined,
    });
    setOutcome('');
    setRunning(mode === 'progress');
  }
  function press(key: number) {
    setOutcome(key === 16 ? 'Dismissed.' : 'Selected “' + item?.choices?.[key - 12] + '”.');
    setItem(undefined);
    setRunning(false);
    onPractice?.();
  }
  const action = mode === 'progress' ? 'Run progress' : mode === 'approval' ? 'Show approval prompt' : 'Send notification';

  return <div className="lab-simulator">
    <section className="lab-inputs live-stack">
      <label className="live-field">Display title<Input value={title} maxLength={80}
        onChange={event => setTitle(event.target.value)} /></label>
      {mode === 'notification' && <label className="live-check-field"><input type="checkbox" checked={actions}
        onChange={event => setActions(event.target.checked)} /> Include Review and Later choices</label>}
      <div className="live-row">
        <Button size="sm" variant="primary" disabled={!title.trim()} onClick={send}>{action}</Button>
        {mode === 'progress' && item && (currentProgress ?? 0) < 100 && <Button size="sm" variant="neutral"
          onClick={() => setRunning(!running)}>{running ? 'Pause' : 'Resume'}</Button>}
      </div>
      {outcome && <span className="live-outcome" role="status"><Check size={15} />{outcome}</span>}
    </section>
    <NotificationPreview item={item} onPress={press} />
  </div>;
}

export function Simulator({ mode, onPractice }: { mode: LabMode; onPractice?: () => void }) {
  return mode === 'webhook' ? <WebhookTester onPractice={onPractice} />
    : <LocalSimulator key={mode} mode={mode} onPractice={onPractice} />;
}

export function LiveLab({ mode, onMode }: { mode: LabMode; onMode: (mode: LabMode) => void }) {
  return <div className="live-stack">
    <div className="lab-toolbar">
      <label className="live-field live-inline-field">Simulator
        <select value={mode} onChange={event => onMode(event.target.value as LabMode)}>
          {modes.map(({ id, label }) => <option key={id} value={id}>{label}</option>)}
        </select>
      </label>
      <span className="live-muted">Preview only</span>
    </div>
    <Simulator mode={mode} />
  </div>;
}

const lessons = [
  { title: 'Put live information on your keys', text: 'Live Deck can show a build alert, a question from your coding agent, or a dashboard. Your shortcuts return when the display closes. These exercises run on the preview deck.' },
  { title: 'Answer a notification', text: 'Send the sample, then choose Review, Later or Dismiss on the preview.' },
  { title: 'Connect an MCP client', text: 'Run the connection test with a practice token. Copy the configuration for your client from Settings when you are ready to connect.' },
  { title: 'Send a webhook', text: 'Send the sample and answer it on the preview. Send the follow-up request to see how a caller retrieves your answer.' },
  { title: 'Try a Canvas dashboard', text: 'Select a panel or try the counter and timer. Open Canvas to change panels, colors and animation, and save presets.' },
];

export function LiveGuide({ onFinish, onStepChange, busy }: {
  onFinish: () => void;
  onStepChange: () => void;
  busy: boolean;
}) {
  const [step, setStep] = useState(0);
  const [done, setDone] = useState<number[]>([]);
  const [panel, setPanel] = useState(0);
  const lesson = lessons[step];
  const mark = () => setDone(current => current.includes(step) ? current : [...current, step]);
  function go(next: number) {
    setStep(next);
    onStepChange();
  }
  return <div className="live-guide">
    <div className="guide-position">
      <span className="live-muted" aria-live="polite">Step {step + 1} of {lessons.length}</span>
      <div className="guide-progress" role="group" aria-label="Walkthrough steps">{lessons.map(({ title }, index) =>
        <button key={title} type="button" data-visited={index < step} aria-current={index === step ? 'step' : undefined}
          disabled={busy} onClick={() => go(index)} title={title} aria-label={'Step ' + (index + 1) + ': ' + title} />)}</div>
    </div>
    <div className="guide-lesson">
      <h2>{lesson.title}</h2><p className="live-muted">{lesson.text}</p>
    </div>
    {step === 1 && <Simulator mode="notification" onPractice={mark} />}
    {step === 2 && <McpDiagnostics practice onPass={mark} />}
    {step === 3 && <Simulator mode="webhook" onPractice={mark} />}
    {step === 4 && <div className="lab-preview-wrap"><CanvasPreview spec={initialCanvas} panel={panel} onPanel={setPanel} onPractice={mark} /></div>}
    <div className="guide-actions">
      <Button size="sm" variant="ghost" disabled={busy} onClick={onFinish}>Skip walkthrough</Button>
      {done.includes(step) && <span className="guide-practiced live-muted" role="status"><Check size={14} />Practiced</span>}
      <div className="live-row">
        {step > 0 && <Button size="sm" variant="ghost" leftIcon={<ArrowLeft size={14} />} disabled={busy}
          onClick={() => go(step - 1)}>Back</Button>}
        <Button size="sm" variant="primary" rightIcon={<ArrowRight size={15} />} disabled={busy}
          onClick={() => step === lessons.length - 1 ? onFinish() : go(step + 1)}>
          {step === 0 ? 'Start practice' : step === lessons.length - 1 ? 'Finish walkthrough' : 'Next'}
        </Button>
      </div>
    </div>
  </div>;
}
