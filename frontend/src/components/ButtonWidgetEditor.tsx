import { useState } from 'react';
import { ArrowDown, ArrowUp, Eye, EyeOff, Plus, Trash2 } from 'lucide-react';
import { Button, Text } from '@mercuryui/ui';
import { WIDGET_OPTS } from '../constants/studio';
import type { ButtonWidget } from '../types/studio';
import { PythonCodeEditor } from './PythonCodeEditor';

const sources = [
  ...WIDGET_OPTS,
  { id: 'volume', label: 'Output volume' },
  { id: 'mic_mute', label: 'Microphone mute' },
  { id: 'output_mute', label: 'Output mute' },
  { id: 'obs_record', label: 'OBS recording' },
  { id: 'obs_duration', label: 'OBS recording time' },
  { id: 'obs_stream', label: 'OBS stream' },
  { id: 'obs_scene', label: 'OBS scene' },
  { id: 'obs_mute', label: 'OBS input mute' },
  { id: 'variable', label: 'Studio variable' },
];
const layouts = {
  badge: 'Badge', subtitle: 'Subtitle', progress_bar: 'Progress bar',
  ring: 'Ring', background: 'Background graph', full: 'Full tile',
};
const positions = ['top-left', 'top', 'top-right', 'left', 'center', 'right', 'bottom-left', 'bottom', 'bottom-right'];
const defaultPosition = (layout: ButtonWidget['layout']) =>
  layout === 'badge' ? 'top-right' : ['subtitle', 'progress_bar'].includes(layout) ? 'bottom' : 'center';

type Props = { draft?: boolean; widgets: ButtonWidget[]; onChange: (items: ButtonWidget[], immediate: boolean) => void };

export function ButtonWidgetEditor({ widgets, onChange, draft }: Props) {
  const [selected, select] = useState(0);
  const index = Math.min(selected, widgets.length - 1);
  const w = widgets[index];
  const replace = (next: ButtonWidget, immediate = false) =>
    onChange(widgets.map((item, i) => i === index ? next : item), immediate);
  const patch = (change: Partial<ButtonWidget>, immediate = false) => replace({ ...w, ...change }, immediate);
  const move = (to: number) => {
    const next = [...widgets];
    next.splice(to, 0, ...next.splice(index, 1));
    select(to);
    onChange(next, true);
  };
  const numeric = (key: keyof ButtonWidget, label: string, fallback?: number, min?: number, max?: number, step = 1) =>
    <label>{label}<input type="number" step={step} min={min} max={max} placeholder="Off"
      value={w[key] as number ?? fallback ?? ''}
      onChange={e => {
        if (e.target.value === '') return patch({ [key]: undefined });
        const num = e.target.valueAsNumber;
        if (Number.isFinite(num)) patch({ [key]: num });
      }} /></label>;
  const text = (key: keyof ButtonWidget, label: string, placeholder: string) =>
    <label>{label}<input value={String(w[key] ?? '')} placeholder={placeholder}
      onChange={e => patch({ [key]: e.target.value })} /></label>;
  const color = (key: keyof ButtonWidget, label: string, fallback: string) =>
    <label>{label}<input type="color" value={String(w[key] || fallback)}
      onChange={e => patch({ [key]: e.target.value })} /></label>;
  const meter = w && ['ring', 'progress_bar', 'background'].includes(w.layout);
  return <div className="button-widgets">
    {!draft && <>
    <Text size="xs" tone="muted">Show live data on this key. The button keeps its actions. Later layers draw on top, except background graphs.</Text>
    <div className="widget-list">
      {widgets.map((item, i) =>
        <button type="button" key={item.id ?? i} aria-pressed={i === index} onClick={() => select(i)}>
          <span style={{ background: item.color || '#38bdf8' }} />
          {sources.find(s => s.id === item.kind)?.label ?? item.kind}
          <small>{item.enabled === false ? 'Hidden' : layouts[item.layout] ?? 'Badge'}</small>
        </button>)}
    </div>
    <Button size="sm" variant="outline" leftIcon={<Plus size={14} />} disabled={widgets.length >= 8}
      onClick={() => {
        select(widgets.length);
        onChange([...widgets, { id: Math.random().toString(36).slice(2), kind: 'cpu', layout: 'badge',
          position: ['top-right', 'top-left', 'bottom-right', 'bottom-left'][widgets.length] ?? 'center' }], true);
      }}>Add widget</Button>
    </>}
    {w && <>
      {!draft && <div className="widget-tools">
        <Button size="sm" variant="ghost" leftIcon={w.enabled === false ? <EyeOff size={14}/> : <Eye size={14}/>}
          onClick={() => patch({ enabled: w.enabled === false }, true)}>{w.enabled === false ? 'Show' : 'Hide'}</Button>
        <Button size="sm" variant="ghost" aria-label="Move earlier" disabled={!index} onClick={() => move(index-1)}><ArrowUp size={14}/></Button>
        <Button size="sm" variant="ghost" aria-label="Move later" disabled={index === widgets.length-1} onClick={() => move(index+1)}><ArrowDown size={14}/></Button>
        <Button size="sm" variant="ghost" className="studio-danger-ghost" aria-label="Remove widget"
          onClick={() => onChange(widgets.filter((_, i) => i !== index), true)}><Trash2 size={14}/></Button>
      </div>}
      <div className="widget-grid">
        <label>Source<select value={w.kind} onChange={e => {
          const { code, name, input, city, unit, timezone, label, duration_sec, text, counter, follow_press, interval_sec, refresh, ...appearance } = w;
          replace({ ...appearance, kind: e.target.value, id: Math.random().toString(36).slice(2) }, true);
        }}>{sources.map(s => <option key={s.id} value={s.id}>{s.label}</option>)}</select></label>
        <label>Layout<select value={w.layout ?? 'badge'} onChange={e => patch({ layout: e.target.value as ButtonWidget['layout'], position: undefined }, true)}>
          {Object.entries(layouts).map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></label>
        {w.kind === 'weather' && <>{text('city', 'City', 'Paris')}
          <label>Unit<select value={w.unit ?? 'C'} onChange={e => patch({ unit: e.target.value }, true)}><option>C</option><option>F</option></select></label></>}
        {w.kind === 'world_clock' && <>{text('timezone','Time zone','Europe/Paris')}{text('label','Label','Paris')}</>}
        {w.kind === 'variable' && text('name', 'Variable name', 'score')}
        {w.kind === 'obs_mute' && text('input', 'OBS input', 'Mic/Aux')}
        {w.kind === 'countdown' && numeric('duration_sec', 'Duration (s)', 300, 5)}
        {w.kind === 'python_widget' && numeric('interval_sec', 'Run every (s)', 5, 2, 3600)}
        {w.kind === 'note' && <>{text('text', 'Note', 'Tasks')}
          <label>Counter<input type="checkbox" checked={w.counter !== false} onChange={e => patch({ counter: e.target.checked }, true)}/></label></>}
        {(['stopwatch','countdown'].includes(w.kind) || (w.kind === 'note' && w.counter !== false)) &&
          <label>Follow key presses<input type="checkbox" checked={!!w.follow_press} onChange={e => patch({ follow_press: e.target.checked }, true)} /></label>}
      </div>
      {w.kind.startsWith('obs_') && <Text size="xs" tone="muted">Enable OBS tally in Settings to receive live status.</Text>}
      {w.kind === 'python_widget' && <>
        <Text size="xs" tone="muted">{draft ? 'Review this script before adding it. It runs locally with your permissions whenever the key is visible.' : 'Only use trusted code. Visible scripts run automatically. Set value, subtitle and optional pct.'}</Text>
        <PythonCodeEditor mode="widget" editorKey={w.id ?? String(index)} value={w.code ?? ''} onChange={code => patch({ code })} />
      </>}
      {meter && <Text size="xs" tone="muted">Meters use numeric values. Text falls back to a badge. Network speed uses KiB/s and recording time uses seconds.</Text>}
      <div className="widget-grid">
        {w.layout !== 'full' && <label>Position<select value={w.position ?? defaultPosition(w.layout)}
          onChange={e => patch({ position: e.target.value }, true)}>
          {positions.map(pos => <option key={pos} value={pos}>{pos.replace('-', ' ')}</option>)}</select></label>}
        {numeric('refresh', 'Refresh (s)', w.kind === 'audio_meter' ? 0.24 : 1, w.kind === 'audio_meter' ? 0.24 : 1, 3600, 0.01)}
        {w.layout !== 'full' && <>{numeric('x', 'Offset X (%)', 0, -100, 100)}{numeric('y', 'Offset Y (%)', 0, -100, 100)}</>}
        {!meter && w.layout !== 'full' && numeric('font_size', 'Text size (px)', 13, 8, 24)}
        {meter && numeric('maximum', 'Scale maximum', 100, 0.01, undefined, 0.01)}
        {color('color', 'Color', '#38bdf8')}
        <label>Opacity · {Math.round((w.opacity ?? 1)*100)}%<input type="range" min="0" max="1" step=".01"
          value={w.opacity ?? 1} onChange={e => patch({ opacity: e.target.valueAsNumber })} /></label>
      </div>
      <details>
        <summary>Threshold colors</summary>
        <div className="widget-grid">
          {numeric('warning', 'Warning at', undefined, undefined, undefined, 0.1)}
          {color('warning_color', 'Warning color', '#fbbf24')}
          {numeric('critical', 'Critical at', undefined, undefined, undefined, 0.1)}
          {color('critical_color', 'Critical color', '#ef4444')}
        </div>
      </details>
    </>}
  </div>;
}
