import { useEffect, useState, type CSSProperties } from 'react';
import { Button, IconButton, Input, Tooltip } from '@mercuryui/ui';
import { Copy, Ellipsis, Play, Save, Sparkles, Trash2 } from 'lucide-react';
import { initialCanvas, liveRequest, panelTypes, previewTile, titleTiles, type CanvasSpec, type LiveSnapshot } from '../liveDeck';

function formatTimer(seconds: number) {
  return Math.floor(seconds / 60) + ':' + String(seconds % 60).padStart(2, '0');
}

export function CanvasPreview({ spec, panel, onPanel, onPractice, telemetry, visible = true }: {
  spec: CanvasSpec;
  panel: number;
  onPanel: (index: number) => void;
  onPractice?: () => void;
  telemetry?: { cpu: number; ram: number };
  visible?: boolean;
}) {
  const [values, setValues] = useState({ count: 0, elapsed: 0, started: Date.now(), paused: false, exited: false });
  const [clock, setClock] = useState(Date.now);
  useEffect(() => {
    if (!visible || values.exited) return;
    const timer = window.setInterval(() => setClock(Date.now()), 250);
    return () => clearInterval(timer);
  }, [visible, values.exited]);

  const seconds = Math.max(0, Math.floor((values.elapsed + (values.paused ? 0 : clock - values.started)) / 1000));
  const readings = {
    Clock: new Date(clock).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    Timer: formatTimer(seconds),
    Counter: values.count,
    CPU: telemetry ? Math.round(telemetry.cpu) + '%' : '—',
    RAM: telemetry ? Math.round(telemetry.ram) + '%' : '—',
  };
  const labels = ['−1', '+1', values.paused ? 'Resume' : 'Pause', 'Reset', 'Exit'];
  const heading = titleTiles(spec.title, 10, 6);
  const titleStart = Math.floor((6 - heading.length) / 2);
  const css = { '--deck-accent': spec.color, '--deck-background': spec.background } as CSSProperties;
  function click(index: number) {
    const now = Date.now();
    setClock(now);
    setValues(prev => {
      if (index === 0 || index === 1) return { ...prev, count: prev.count + (index === 0 ? -1 : 1) };
      if (index === 2) return { ...prev, paused: !prev.paused, started: now,
        elapsed: prev.elapsed + (prev.paused ? 0 : now - prev.started) };
      if (index === 3) return { ...prev, count: 0, elapsed: 0, started: now };
      return { ...prev, exited: true };
    });
    onPractice?.();
  }
  return <div className="canvas-preview" style={css} data-animation={spec.animation}
    data-paused={values.paused || !visible} aria-label="18-tile Canvas preview">
    {Array.from({ length: 18 }, (_, index) => {
      const tile = previewTile(index, spec.layout);
      if (values.exited) return <div key={index} className="canvas-tile canvas-tile-idle" />;
      if (tile.kind === 'heading') return <div key={index} className="canvas-tile canvas-tile-heading">
        {heading[tile.index - titleStart]}</div>;
      if (tile.kind === 'control') return tile.index === 5 ? <div key={index} className="canvas-tile" />
        : <button key={index} type="button" className="canvas-tile canvas-control"
          aria-label={['Subtract one', 'Add one', labels[2], 'Reset preview', 'Exit preview'][tile.index]}
          onClick={() => click(tile.index)}>{labels[tile.index]}</button>;
      const value = spec.panels[tile.index];
      return <button key={index} type="button" className={'canvas-tile canvas-panel ' + (tile.value ? 'canvas-value' : '')}
        aria-label={'Select panel ' + (tile.index + 1) + ': ' + value + (tile.value ? ' ' + readings[value] : '')}
        aria-pressed={tile.index === panel} onClick={() => { onPanel(tile.index); onPractice?.(); }}>
        {tile.value ? readings[value] : value}
      </button>;
    })}
    {values.exited && <div className="canvas-preview-empty">
      <Button size="sm" variant="neutral" onClick={() => {
        const now = Date.now();
        setClock(now);
        setValues({ count: 0, elapsed: 0, started: now, paused: false, exited: false });
      }}>Restart preview</Button>
    </div>}
  </div>;
}

const canvasFields = Object.keys(initialCanvas);

export function LiveCanvas({ presets, onState, onStart, telemetry, visible }: {
  presets: Record<string, CanvasSpec>;
  onState: (data: LiveSnapshot) => void;
  onStart: () => void;
  telemetry?: { cpu: number; ram: number };
  visible: boolean;
}) {
  const [draft, setDraft] = useState<CanvasSpec>(initialCanvas);
  const [selected, setSelected] = useState('');
  const [panel, setPanel] = useState(0);
  const [prompt, setPrompt] = useState('');
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [presetActions, setPresetActions] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [pendingPreset, setPendingPreset] = useState<string | null>(null);
  const [showAi, setShowAi] = useState(false);
  const saved = presets[selected];
  const dirty = JSON.stringify(saved ?? initialCanvas, canvasFields) !== JSON.stringify(draft, canvasFields);
  const titleValid = !!draft.title.trim();

  function edit(patch: Partial<CanvasSpec>) {
    setDraft(current => ({ ...current, ...patch }));
    setNotice('');
  }
  function loadPreset(id: string) {
    setPendingPreset(null);
    if (id && !presets[id]) {
      setError('That preset is no longer available.');
      return;
    }
    setSelected(id);
    setDraft(presets[id] ?? initialCanvas);
    setPresetActions(false);
    setConfirmDelete(false);
    setNotice('');
    setError('');
  }
  async function run(op: string, args: Record<string, unknown> = {}) {
    setBusy(op);
    setError('');
    setNotice('');
    try {
      if (op === 'generate') {
        setDraft(await liveRequest<CanvasSpec>({ op, prompt }));
        setShowAi(false);
        setNotice('Dashboard drafted. Review it before starting.');
      } else {
        const result = await liveRequest<LiveSnapshot & { preset_id?: string }>({ op, ...args });
        onState(result);
        if (op === 'save-preset') {
          const id = result.preset_id!;
          setSelected(id);
          setDraft(result.presets[id]);
          setNotice('Preset saved.');
        }
        if (op === 'delete-preset') {
          setSelected('');
          setConfirmDelete(false);
          setPresetActions(false);
          setNotice('Preset deleted. The draft is still open.');
        }
        if (op === 'canvas') onStart();
      }
    } catch (e) {
      setError((e as Error).message);
    } finally { setBusy(''); }
  }

  return <div className="live-stack">
    <div className="canvas-toolbar">
      <div className="live-row canvas-preset-picker">
        <label className="live-field live-inline-field">Preset
          <select value={selected} disabled={!!busy} onChange={event => {
            if (dirty) setPendingPreset(event.target.value);
            else loadPreset(event.target.value);
          }}>
            <option value="">New dashboard</option>
            {Object.entries(presets).map(([id, preset]) => <option key={id} value={id}>{preset.title}</option>)}
          </select>
        </label>
        <Button size="sm" variant="neutral" leftIcon={<Save size={14} />} disabled={!!busy || !titleValid || (!!saved && !dirty)}
          onClick={() => void run('save-preset', { id: selected || undefined, spec: draft })}>{saved ? 'Save changes' : 'Save preset'}</Button>
        {saved && <Tooltip content="Preset actions"><IconButton size="sm" variant="ghost" aria-label="Preset actions"
          aria-expanded={presetActions} disabled={!!busy} onClick={() => { setPresetActions(!presetActions); setConfirmDelete(false); }}>
          <Ellipsis size={17} />
        </IconButton></Tooltip>}
      </div>
      <div className="live-row">
        <Button size="sm" variant="ghost" leftIcon={<Sparkles size={14} />} aria-expanded={showAi}
          disabled={!!busy} onClick={() => setShowAi(!showAi)}>Draft with AI</Button>
        <Button size="sm" variant="primary" leftIcon={<Play size={15} />} disabled={!!busy || !titleValid}
          onClick={() => void run('canvas', { spec: draft })}>Start on deck</Button>
      </div>
    </div>
    {pendingPreset !== null && <div className="live-confirm" role="group" aria-label="Discard unsaved changes">
      <p>Loading another preset will discard your unsaved edits.</p>
      <div className="live-row">
        <Button size="sm" variant="neutral" onClick={() => loadPreset(pendingPreset)}>Discard and load</Button>
        <Button size="sm" variant="ghost" onClick={() => setPendingPreset(null)}>Keep editing</Button>
      </div>
    </div>}
    {saved && presetActions && <div className="live-confirm">
      {confirmDelete ? <>
        <p>Delete the saved preset “{saved.title}”?</p>
        <div className="live-row">
          <Button size="sm" variant="destructive" disabled={!!busy} onClick={() => void run('delete-preset', { id: selected })}>Delete preset</Button>
          <Button size="sm" variant="ghost" onClick={() => setConfirmDelete(false)}>Cancel</Button>
        </div>
      </> : <div className="live-row">
        <Button size="sm" variant="neutral" leftIcon={<Copy size={14} />} disabled={!!busy || !titleValid} onClick={() => {
          setPresetActions(false);
          void run('save-preset', {
            spec: { ...draft, title: Array.from(draft.title.trim()).slice(0, 17).join('') + ' (copy)' },
          });
        }}>Duplicate preset</Button>
        <Button size="sm" variant="ghost" leftIcon={<Trash2 size={14} />} disabled={!!busy} onClick={() => setConfirmDelete(true)}>Delete preset</Button>
      </div>}
    </div>}
    {showAi && <form className="canvas-ai live-confirm" onSubmit={event => { event.preventDefault(); void run('generate'); }}>
      <Input aria-label="Describe your dashboard" placeholder="A purple build monitor with CPU and RAM" value={prompt}
        onChange={event => setPrompt(event.target.value)} maxLength={1000} />
      <Button size="sm" variant="neutral" type="submit" disabled={!!busy || !prompt.trim()}>
        {busy === 'generate' ? 'Generating dashboard' : 'Generate dashboard'}</Button>
    </form>}
    {notice && <p className="live-muted" role="status">{notice}</p>}
    {error && <p className="live-error" role="alert">{error}</p>}
    <div className="canvas-workspace">
      <div className="live-stack canvas-preview-wrap">
        <CanvasPreview spec={draft} panel={panel} onPanel={setPanel} telemetry={telemetry} visible={visible} />
        <p className="live-muted">Preview only. Select a tile to edit its panel.</p>
      </div>
      <section className="live-stack canvas-inspector" aria-label="Dashboard controls">
        <label className="live-field">Title<Input value={draft.title} maxLength={24} onChange={event => edit({ title: event.target.value })} /></label>
        <label className="live-field">Panel {panel + 1} type
          <select value={draft.panels[panel]} onChange={event => edit({
            panels: draft.panels.map((value, index) => index === panel ? event.target.value as CanvasSpec['panels'][number] : value),
          })}>{panelTypes.map(type => <option key={type}>{type}</option>)}</select>
        </label>
        <div className="canvas-fields">
          <label className="live-field">Layout<select value={draft.layout} onChange={event => edit({ layout: event.target.value as CanvasSpec['layout'] })}>
            <option value="center">Centered</option><option value="top">Top row</option>
          </select></label>
          <label className="live-field">Animation<select value={draft.animation} onChange={event => edit({ animation: event.target.value as CanvasSpec['animation'] })}>
            <option value="wave">Wave</option><option value="pulse">Pulse</option><option value="still">Off</option>
          </select></label>
        </div>
        <div className="canvas-fields">
          <label className="live-field">Accent color<span className="canvas-color"><input type="color" aria-label="Accent color" value={draft.color}
            onChange={event => edit({ color: event.target.value })} /><code>{draft.color}</code></span></label>
          <label className="live-field">Background<span className="canvas-color"><input type="color" aria-label="Background color" value={draft.background}
            onChange={event => edit({ background: event.target.value })} /><code>{draft.background}</code></span></label>
        </div>
      </section>
    </div>
  </div>;
}
