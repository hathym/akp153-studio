import { useEffect, useState } from 'react';
import { Button, Dialog } from '@mercuryui/ui';

interface Item {
  id: string; title: string; source: string; choices?: string[]; progress?: number;
  paused?: boolean; status?: string; answer?: string; time?: number;
}
interface Snapshot { queue: Item[]; history: Item[]; enabled: string[]; prompts: boolean }
const initial = { title: 'Focus', color: '#46e5bb', panels: ['Clock', 'Counter', 'Timer'] };

async function request(body?: object) {
  const res = await fetch('/api/live', body ? {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  } : {});
  if (!res.ok) throw new Error((await res.json().catch(() => null))?.error || 'Live Deck unavailable');
  return res.json();
}

export function pressLiveKey(id: string, key: number) {
  return request({ op: 'press', id, key });
}

export function LiveDeck({ close }: { close: () => void }) {
  const [tab, select] = useState('Inbox');
  const [data, set] = useState<Snapshot>({ queue: [], history: [], enabled: [], prompts: false });
  const [error, fail] = useState('');
  const [busy, wait] = useState(false);
  const [secrets, reveal] = useState<Record<string, string>>({});
  const [copied, setCopied] = useState('');
  const [prompt, describe] = useState('');
  const [spec, design] = useState(initial);
  useEffect(() => {
    let stopped = false;
    async function poll() {
      try {
        const next = await request();
        if (!stopped) { set(next); fail(''); }
      } catch (e) { if (!stopped) fail((e as Error).message); }
    }
    if (!busy) void poll();
    const timer = window.setInterval(() => { if (!busy) void poll(); }, 900);
    return () => { stopped = true; clearInterval(timer); };
  }, [busy]);

  async function run(op: string, args: Record<string, unknown> = {}) {
    wait(true);
    fail('');
    try {
      const result = await request({ op, ...args });
      if (op === 'generate') design(result);
      else if (op === 'access') {
        const src = String(args.source);
        reveal(prev => ({ ...prev, [src]: result.token || '' }));
      } else set(result);
      if (op === 'canvas') select('Inbox');
    } catch (e) { fail((e as Error).message); }
    finally { wait(false); }
  }
  async function copyToken(source: string, token: string) {
    try {
      await navigator.clipboard.writeText(token);
      setCopied(source);
      window.setTimeout(() => setCopied(prev => (prev === source ? '' : prev)), 1500);
    } catch { fail('Copy failed — select and copy the token manually.'); }
  }
  const [active, ...queue] = data.queue;
  const canvas = active?.source === 'canvas';
  const actions = canvas ? ['−1', '+1', active?.paused ? 'Resume' : 'Pause', 'Reset'] : active?.choices || [];
  return <Dialog.Root open onOpenChange={v => { if (!v) close(); }}>
    <Dialog.Portal>
      <Dialog.Backdrop />
      <Dialog.Popup className="studio-dialog-popup key-finder live-deck">
        <Dialog.Title>Live Deck</Dialog.Title>
        <Dialog.Description>Temporary displays take over the keys until dismissed. Your profile stays intact.</Dialog.Description>
        <div className="live-row">{['Inbox', 'Canvas', 'Connections'].map(t =>
          <Button key={t} variant="neutral" aria-pressed={tab === t} onClick={() => { select(t); fail(''); }}>{t}</Button>)}</div>
        {tab === 'Inbox' && <>
          <section>
            {active ? <>
              <small>{active.source.toUpperCase()} · ON DECK</small>
              <strong>{active.title}</strong>
              {active.progress !== undefined && <label>Progress {active.progress}% <progress value={active.progress} max={100}/></label>}
              <div className="live-row">{[...actions, canvas ? 'Exit' : 'Dismiss'].map((name, i) =>
                <Button key={i} disabled={busy} onClick={() => run('press', { id: active.id, key: i === actions.length ? 16 : 12+i })}>{name}</Button>)}</div>
            </> : <strong>No pending notifications</strong>}
            {queue.map(q => <span key={q.id}>Waiting · {q.source} · {q.title}</span>)}
          </section>
          <div className="studio-inline-row-between">
            <Button disabled={busy} onClick={() => run('demo')}>Try a notification</Button>
            <Button variant="neutral" disabled={busy || !data.history.length} onClick={() => run('clear')}>Clear history</Button>
          </div>
          {data.history.map(h => <div key={h.id}><small>{new Date(h.time! * 1000).toLocaleTimeString()} · {h.source} · {h.answer || h.status}</small><div>{h.title}</div></div>)}
        </>}
        {tab === 'Canvas' && <>
          <section>
            <div className="live-row">
              <input aria-label="Canvas title" type="search" maxLength={24} value={spec.title} onChange={e => design({ ...spec, title: e.target.value })}/>
              <input aria-label="Accent" type="color" value={spec.color} onChange={e => design({ ...spec, color: e.target.value })}/>
            </div>
            <div className="live-row">{spec.panels.map((value, i) =>
              <select key={i} value={value} aria-label={'Panel ' + (i+1)} onChange={e => design({ ...spec, panels: spec.panels.map((v,j) => i === j ? e.target.value : v) })}>
                {['Clock', 'Timer', 'Counter', 'CPU', 'RAM'].map(p => <option key={p}>{p}</option>)}
              </select>)}</div>
            <small>Bottom row controls the counter, timer and animation. Reset clears the timer and counter.</small>
            <Button disabled={busy || !spec.title.trim()} onClick={() => run('canvas', { spec })}>Start dashboard</Button>
          </section>
          <label htmlFor="canvas-ai">Design with your configured AI provider</label>
          <div className="live-row">
            <input id="canvas-ai" type="search" value={prompt} placeholder="A purple build monitor" onChange={e => describe(e.target.value)}/>
            <Button disabled={busy || !prompt.trim()} onClick={() => run('generate', { prompt })}>Generate</Button>
          </div>
        </>}
        {tab === 'Connections' && <>
          <small>Local access only. Tokens expire on restart. Copy each token before closing this window.</small>
          {['mcp', 'webhook'].map(source => {
            const enabled = data.enabled.includes(source);
            const url = window.location.origin + '/api/live/' + source;
            return <section key={source}>
              <div className="studio-inline-row-between">
                <strong>{source === 'mcp' ? 'MCP server' : 'Incoming webhook'}</strong>
                <Button disabled={busy} onClick={() => run('access', { source, enable: !enabled })}>{enabled ? 'Revoke' : 'Enable'}</Button>
              </div>
              <code>{url}</code>
              <small>{source === 'mcp' ? 'Agents can display messages and progress.' : 'Send messages, choices or progress and retrieve replies.'} Use a Bearer token.</small>
              {enabled && secrets[source] && <div className="live-row">
                <input aria-label="Session token" readOnly value={secrets[source]} onFocus={e => e.target.select()}/>
                <Button variant="neutral" onClick={() => void copyToken(source, secrets[source])}>
                  {copied === source ? 'Copied' : 'Copy'}
                </Button>
              </div>}
              {enabled && source === 'mcp' && <label><input type="checkbox" checked={data.prompts} disabled={busy}
                onChange={e => run('prompts', { enable: e.target.checked })}/> Allow agents to ask questions and read answers</label>}
            </section>;
          })}
        </>}
        {error && <span role="alert">{error}</span>}
        <Button variant="neutral" onClick={close}>Close</Button>
      </Dialog.Popup>
    </Dialog.Portal>
  </Dialog.Root>;
}
