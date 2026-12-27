import { useMemo, useState } from 'react';
import { Button, Dialog } from '@mercuryui/ui';
import { formatSlotTitle } from '../constants/studio';
import { filters, indexKeys, findKeys, type Filter, type KeyResult } from '../keyFinder';
import type { SlotTarget } from '../api/studioApi';
import type { ActionTypeMeta, DeckProfile } from '../types/studio';

interface Props {
  profiles: DeckProfile[];
  actions: ActionTypeMeta[];
  active: string;
  locate: (target: SlotTarget, key: number) => Promise<void>;
  close: () => void;
}

export function KeyFinder({ profiles, actions, active, locate, close }: Props) {
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState<Filter>('All keys');
  const [local, setLocal] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [limit, setLimit] = useState(50);
  const index = useMemo(() => indexKeys(profiles, actions), [profiles, actions]);
  const matches = useMemo(() => findKeys(index, query, filter, local ? active : undefined),
    [index, query, filter, local, active]);

  async function open(row: KeyResult) {
    if (busy) return;
    setBusy(true);
    setError('');
    try {
      await locate(row.target, row.key);
      close();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not open this key.');
      setBusy(false);
    }
  }

  return <Dialog.Root open onOpenChange={v => { if (!v && !busy) close(); }}>
    <Dialog.Portal>
      <Dialog.Backdrop />
      <Dialog.Popup className="studio-dialog-popup key-finder">
        <Dialog.Title>Find keys</Dialog.Title>
        <Dialog.Description>Open a key without running it. The deck switches to its profile and page.</Dialog.Description>
        <input autoFocus type="search" aria-label="Search keys" value={query}
          placeholder="Title, action, shortcut or folder"
          onChange={e => { setQuery(e.target.value); setLimit(50); }}
          onKeyDown={e => {
            if (e.key === 'Enter' && !e.nativeEvent.isComposing && matches.length) {
              e.preventDefault();
              void open(matches[0]);
            }
          }} />
        <div className="studio-inline-row-between">
          <select aria-label="Key feature" value={filter}
            onChange={e => { setFilter(e.target.value as Filter); setLimit(50); }}>
            {filters.map(f => <option key={f}>{f}</option>)}
          </select>
          <label><input type="checkbox" checked={local} onChange={e => setLocal(e.target.checked)} /> Current profile only</label>
        </div>
        {error && <div role="alert">{error}</div>}
        <div className="finder-results" key={JSON.stringify([query, filter, local])}>
          {!matches.length && <p>No keys found. Try fewer words or change the filters.</p>}
          {matches.slice(0, limit).map(row => (
            <button type="button" key={JSON.stringify([row.target, row.key])} disabled={busy}
              onClick={() => void open(row)}>
              <strong>{row.title}</strong><span>{formatSlotTitle(row.key).title}</span>
              <small>{row.path}</small>
              <small>{[row.actions, row.shortcut, ...row.features.filter(f => f !== 'Shortcuts')].filter(Boolean).join(' / ')}</small>
            </button>
          ))}
          {matches.length > limit && <Button onClick={() => setLimit(n => n + 50)}>Show more</Button>}
        </div>
        <div className="studio-inline-row-between">
          <span role="status">{busy ? 'Opening...' : matches.length + (matches.length === 1 ? ' key' : ' keys')}</span>
          <Button disabled={busy} onClick={close}>Close</Button>
        </div>
      </Dialog.Popup>
    </Dialog.Portal>
  </Dialog.Root>;
}
