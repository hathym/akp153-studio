import { useEffect, useRef, useState } from 'react';
import { Button, Dialog, IconButton, Tooltip } from '@mercuryui/ui';
import { ArrowRight, Bell, CircleHelp, FlaskConical, LayoutGrid, Settings, X } from 'lucide-react';
import { liveRequest, type LiveItem, type LiveSnapshot } from '../liveDeck';
import { LiveCanvas } from './LiveCanvas';
import { LiveGuide, LiveLab, type LabMode } from './LiveLab';

export type LiveTab = 'inbox' | 'canvas' | 'lab' | 'guide';
export type LiveDestination = { tab: LiveTab; lab?: LabMode };

export function pressLiveKey(id: string, key: number) {
  return liveRequest({ op: 'press', id, key });
}

const tabs = [
  { id: 'inbox', title: 'Inbox', icon: Bell },
  { id: 'canvas', title: 'Canvas', icon: LayoutGrid },
  { id: 'lab', title: 'Simulators', icon: FlaskConical },
] as const;

const sources: Record<string, string> = {
  canvas: 'Canvas',
  mcp: 'MCP',
  python: 'Python',
  studio: 'Studio',
  webhook: 'Webhook',
};

function sourceName(item: LiveItem) {
  return sources[item.source] ?? item.source;
}

function DisplayList({ items, history = false }: { items: LiveItem[]; history?: boolean }) {
  return <ul className="live-display-list" aria-label={history ? 'Notification history' : 'Pending displays'}>
    {items.map(item => <li key={item.id}>
      <div><strong>{item.title}</strong><small>{sourceName(item)}</small></div>
      {history && <div className="live-display-result">
        <span>{item.answer || item.status}</span>
        {item.time !== undefined && <time dateTime={new Date(item.time * 1000).toISOString()}>
          {new Date(item.time * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
        </time>}
      </div>}
    </li>)}
  </ul>;
}

export function LiveDeck({ close, initial, openSettings }: {
  close: () => void;
  initial: LiveDestination;
  openSettings: () => void;
}) {
  const [tab, select] = useState<LiveTab>(initial.tab);
  const [canvasOpened, setCanvasOpened] = useState(initial.tab === 'canvas');
  const [mode, setMode] = useState<LabMode>(initial.lab ?? 'notification');
  const [data, setData] = useState<LiveSnapshot>();
  const [error, fail] = useState('');
  const [connectionError, setConnectionError] = useState('');
  const [busy, wait] = useState(false);
  const [allHistory, showAllHistory] = useState(false);
  const guideReturn = useRef<LiveTab>('inbox');
  const viewBody = useRef<HTMLDivElement>(null);
  const snapshotRevision = useRef(0);

  useEffect(() => {
    viewBody.current?.scrollTo(0, 0);
  }, [tab]);

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      const revision = snapshotRevision.current;
      try {
        const next = await liveRequest<LiveSnapshot>();
        if (stopped) return;
        if (revision === snapshotRevision.current) setData(next);
        setConnectionError('');
      } catch (e) {
        if (!stopped) setConnectionError((e as Error).message);
      } finally {
        if (!stopped) timer = setTimeout(poll, 1200);
      }
    }
    void poll();
    return () => { stopped = true; clearTimeout(timer); };
  }, []);

  function update(snapshot: LiveSnapshot) {
    snapshotRevision.current += 1;
    setData(previous => ({ ...previous, ...snapshot }));
  }
  async function run(op: string, args: Record<string, unknown> = {}) {
    wait(true);
    fail('');
    try {
      update(await liveRequest<LiveSnapshot>({ op, ...args }));
      if (op === 'walkthrough') select(guideReturn.current);
      if (op === 'clear') showAllHistory(false);
    } catch (e) {
      fail((e as Error).message);
    } finally { wait(false); }
  }
  function changeTab(next: LiveTab) {
    if (next === 'guide' && tab !== 'guide') guideReturn.current = tab;
    if (next === 'canvas') setCanvasOpened(true);
    select(next);
    fail('');
  }

  const [active, ...queue] = data?.queue || [];
  const history = data?.history ?? [];
  const isCanvas = active?.source === 'canvas';
  const actions = isCanvas ? ['-1', '+1', active.paused ? 'Resume' : 'Pause', 'Reset'] : active?.choices || [];
  const guiding = tab === 'guide';

  function trySimulator() {
    setMode('notification');
    changeTab('lab');
  }

  return <Dialog.Root open onOpenChange={open => { if (!open) close(); }}>
    <Dialog.Portal>
      <Dialog.Backdrop />
      <Dialog.Popup className="studio-dialog-popup live-deck" data-view={tab}>
        <header className="live-deck-heading">
          <Dialog.Title>{guiding ? 'Live Deck walkthrough' : 'Live Deck'}</Dialog.Title>
          <Dialog.Description className="live-sr-only">
            {guiding ? 'Practice using Live Deck in five steps.' : 'View incoming displays, design a Canvas or practice with a simulator.'}
          </Dialog.Description>
          {!guiding && <nav className="live-tabs live-main-tabs" aria-label="Live Deck views">{tabs.map(({ id, title, icon: Icon }) =>
            <button type="button" key={id} aria-pressed={tab === id} onClick={() => changeTab(id)}>
              <Icon size={15} />{title}
            </button>)}</nav>}
          <div className="live-header-actions">
            {!guiding && <>
              <Tooltip content="Walkthrough"><IconButton size="sm" variant="ghost" aria-label="Walkthrough"
                onClick={() => changeTab('guide')}><CircleHelp size={17} /></IconButton></Tooltip>
              <Tooltip content="Live Deck settings"><IconButton size="sm" variant="ghost" aria-label="Live Deck settings"
                onClick={openSettings}><Settings size={17} /></IconButton></Tooltip>
            </>}
            <IconButton size="sm" variant="ghost" aria-label={guiding ? 'Back to Live Deck' : 'Close Live Deck'}
              onClick={guiding ? () => changeTab(guideReturn.current) : close}><X size={17} /></IconButton>
          </div>
        </header>
        <div className="live-view-body" ref={viewBody}>
          {connectionError && <p className="live-error" role="alert">{connectionError}</p>}
          {tab === 'inbox' && <div className="live-inbox">
            {active ? <section className="live-current" aria-label="Current display">
              <div className="live-current-label"><span />On deck <small>{sourceName(active)}</small></div>
              <h2>{active.title}</h2>
              {active.progress !== undefined && <label className="live-field">
                {'Progress ' + active.progress + '%'}<progress value={active.progress} max={100} />
              </label>}
              <div className="live-row">
                {actions.map((name, index) => <Button key={index} size="sm" variant="neutral" disabled={busy}
                  onClick={() => void run('press', { id: active.id, key: 12 + index })}>{name}</Button>)}
                <Button size="sm" variant="ghost" disabled={busy}
                  onClick={() => void run('press', { id: active.id, key: 16 })}>{isCanvas ? 'Exit dashboard' : 'Dismiss'}</Button>
              </div>
            </section> : <section className="live-inbox-empty">
              <Bell size={24} strokeWidth={1.6} aria-hidden="true" />
              <h2>{data ? 'Nothing on deck' : 'Loading inbox'}</h2>
              {data && <p className="live-muted">New notifications, progress and agent prompts will appear here.</p>}
              {data && <div className="live-row live-empty-actions">
                {data.walkthrough ? <Button size="sm" variant="neutral" onClick={trySimulator}>Try in simulator</Button>
                  : <Button size="sm" variant="primary" rightIcon={<ArrowRight size={14} />}
                    onClick={() => changeTab('guide')}>Take the walkthrough</Button>}
                <Button size="sm" variant="ghost" disabled={busy} onClick={() => void run('demo')}>Send sample to deck</Button>
              </div>}
            </section>}
            {queue.length > 0 && <section className="live-inbox-section">
              <h3>Up next <span>{queue.length}</span></h3>
              <DisplayList items={queue} />
            </section>}
            {history.length > 0 && <section className="live-inbox-section">
              <div className="live-section-head">
                <h3>Recent activity</h3>
                <Button size="sm" variant="ghost" disabled={busy} onClick={() => void run('clear')}>Clear history</Button>
              </div>
              <DisplayList items={allHistory ? history : history.slice(0, 5)} history />
              {history.length > 5 && <div><Button size="sm" variant="ghost" onClick={() => showAllHistory(!allHistory)}>
                {allHistory ? 'Show less' : 'Show all ' + history.length}</Button></div>}
            </section>}
            {active && <div className="live-inbox-footer">
              <Button size="sm" variant="ghost" disabled={busy} onClick={() => void run('demo')}>Send sample to deck</Button>
            </div>}
          </div>}
          {canvasOpened && <div hidden={tab !== 'canvas'}>
            <LiveCanvas presets={data?.presets || {}} onState={update} onStart={() => select('inbox')} telemetry={data?.telemetry} visible={tab === 'canvas'} />
          </div>}
          {tab === 'lab' && <LiveLab mode={mode} onMode={setMode} />}
          {guiding && <LiveGuide onStepChange={() => viewBody.current?.scrollTo(0, 0)}
            busy={busy} onFinish={() => void run('walkthrough')} />}
          {error && <p className="live-error" role="alert">{error}</p>}
        </div>
      </Dialog.Popup>
    </Dialog.Portal>
  </Dialog.Root>;
}
