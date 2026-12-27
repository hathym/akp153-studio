import { useState } from 'react';
import { Button, Dialog } from '@mercuryui/ui';
import { COLS, ROWS, formatSlotTitle } from '../constants/studio';
import type { SlotConfig, SlotStyle } from '../types/studio';

const colors = { bg: 'Background', bg2: 'Gradient end', fg: 'Text', accent: 'Accent' } as const;
type Color = keyof typeof colors;
interface Props {
  slots: Record<string, SlotConfig>;
  title: string;
  close: () => void;
  apply: (keys: number[], style: Partial<SlotStyle>, source?: number) => Promise<void>;
}

export function BulkEdit({ slots, title, close, apply }: Props) {
  const [keys, setKeys] = useState<number[]>([]);
  const [style, setStyle] = useState<Partial<SlotStyle>>({});
  const [source, setSource] = useState<number>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const available = Object.keys(slots).map(Number);
  const eligible = (k: number) => !!slots[k] && (source === undefined ||
    (k !== source && slots[k].action.type !== 'folder'));
  const name = (k: number) => slots[k]?.style?.title || slots[k]?.action.type || 'Empty';
  const reset = (field: keyof SlotStyle) => {
    const next = { ...style };
    delete next[field];
    setStyle(next);
  };
  async function commit() {
    setBusy(true);
    try {
      await apply(keys, style, source);
      close();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not save changes.');
      setBusy(false);
    }
  }
  return <Dialog.Root open onOpenChange={v => { if (!v && !busy) close(); }}>
    <Dialog.Portal>
      <Dialog.Backdrop />
      <Dialog.Popup className="studio-dialog-popup bulk-editor params-stack">
        <Dialog.Title>Bulk edit</Dialog.Title>
        <Dialog.Description>{title} / Select configured keys. Only checked fields change.</Dialog.Description>
        <div className="studio-inline-row-between">
          <strong>{keys.length} selected</strong>
          <Button size="sm" onClick={() => setKeys(available.filter(eligible))}>Select all</Button>
          <Button size="sm" variant="ghost" onClick={() => setKeys([])}>Clear selection</Button>
        </div>
        <div className="bulk-grid" style={{ gridTemplateColumns: `repeat(${COLS}, minmax(0, 1fr))` }}>
          {Array.from({ length: ROWS * COLS }, (_, k) => {
            const selected = keys.includes(k);
            const patch = selected ? style : {};
            const base = slots[k]?.style;
            const label = formatSlotTitle(k).short;
            return <button key={k} type="button" disabled={!eligible(k)} aria-pressed={selected}
              title={label + ' ' + name(k)}
              style={{ background: `linear-gradient(145deg, ${patch.bg || base?.bg || '#303643'}, ${patch.bg2 || base?.bg2 || '#161921'})`,
                color: patch.fg || base?.fg || '#ffffff', borderColor: patch.accent || base?.accent || 'transparent' }}
              onClick={() => setKeys(selected ? keys.filter(n => n !== k) : [...keys, k])}>
              <small>{selected ? '✓ ' : ''}{label}</small><span>{name(k)}</span>
            </button>;
          })}
        </div>
        <div className="bulk-colors">
          {(Object.keys(colors) as Color[]).map(field => {
            const value = style[field] || slots[keys[0]]?.style?.[field] || '#5075ed';
            return <div key={field} className="studio-inline-row-between">
              <label><input type="checkbox" checked={field in style}
                onChange={e => e.target.checked ? setStyle({ ...style, [field]: value }) : reset(field)} /> {colors[field]}</label>
              <input aria-label={colors[field] + ' color'} type="color" value={value}
                onChange={e => setStyle({ ...style, [field]: e.target.value })} />
            </div>;
          })}
        </div>
        <label className="studio-inline-row-between">Border
          <select className="studio-step-condition" value={String(style.border)}
            onChange={e => e.target.value === 'undefined' ? reset('border') : setStyle({ ...style, border: e.target.value === 'true' })}>
            <option value="undefined">Keep existing</option><option value="true">Show</option><option value="false">Hide</option>
          </select>
        </label>
        <label className="studio-inline-row-between">Primary action
          <select className="studio-step-condition" value={source ?? ''} onChange={e => {
            const src = e.target.value === '' ? undefined : Number(e.target.value);
            setSource(src);
            if (src !== undefined) setKeys(keys.filter(k => k !== src && slots[k].action.type !== 'folder'));
          }}>
            <option value="">Keep existing</option>
            {available.filter(k => slots[k].action.type !== 'folder').map(k =>
              <option key={k} value={k}>Copy {formatSlotTitle(k).short} / {name(k)}</option>)}
          </select>
        </label>
        {source !== undefined && <p>Replaces the primary action on {keys.length} keys. Folders and the source are excluded. Long presses, alternate states and shortcuts stay unchanged.</p>}
        {error && <div role="alert">{error}</div>}
        <Dialog.Actions>
          <Button variant="ghost" disabled={busy} onClick={close}>Cancel</Button>
          <Button variant="accent" disabled={busy || !keys.length || (!Object.keys(style).length && source === undefined)}
            onClick={() => void commit()}>Apply to {keys.length} {keys.length === 1 ? 'key' : 'keys'}</Button>
        </Dialog.Actions>
      </Dialog.Popup>
    </Dialog.Portal>
  </Dialog.Root>;
}
