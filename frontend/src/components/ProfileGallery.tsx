import { useState } from 'react';
import { Button, Input, Text } from '@mercuryui/ui';
import { studioApi } from '../api/studioApi';
import { normalizeSlot } from '../constants/studio';
import type { SlotConfig } from '../types/studio';
import bundled from '../gallery.json';
import { galleryPackage, parseGallery, type Layout } from '../gallery';

const feed = 'https://raw.githubusercontent.com/hathym/akp153-studio/main/frontend/src/gallery.json';

export function ProfileGallery() {
  const [layouts, setLayouts] = useState(() => parseGallery(bundled));
  const [query, setQuery] = useState('');
  const [busy, setBusy] = useState('');
  const [message, setMessage] = useState('');
  const visible = layouts.filter(item =>
    [item.name, item.author, item.description, ...item.keys].join(' ').toLowerCase().includes(query.trim().toLowerCase()));

  async function refresh() {
    setBusy('refresh');
    try {
      const response = await fetch(feed, { cache: 'no-store', signal: AbortSignal.timeout(12000) });
      if (!response.ok) throw new Error();
      const next = parseGallery(await response.json());
      setLayouts(next);
      setMessage(`Loaded ${next.length} layouts from GitHub.`);
    } catch {
      setMessage('Could not refresh from GitHub. The current gallery is still available.');
    } finally { setBusy(''); }
  }

  async function add(layout: Layout) {
    setBusy(layout.name);
    try {
      const doc = galleryPackage(layout);
      const slots = doc.profile.pages[0].slots;
      for (const [key, slot] of Object.entries(slots)) slots[key] = normalizeSlot(slot as Partial<SlotConfig>);
      const result = await studioApi.importProfile(doc);
      setMessage(`Added ${result.name}. Choose Use in My Profiles to activate it.`);
    } catch (err) {
      setMessage(err instanceof Error ? err.message : 'Import failed');
    } finally { setBusy(''); }
  }

  return <section className="params-stack" aria-label="Community profile gallery">
    <div className="studio-inline-row-between">
      <Input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search layouts, controls or authors" aria-label="Search gallery" />
      <Button size="sm" variant="neutral" disabled={!!busy} onClick={() => void refresh()}>
        {busy === 'refresh' ? 'Refreshing...' : 'Refresh from GitHub'}
      </Button>
    </div>
    {message && <div role="status">{message}</div>}
    <div className="studio-gallery-list">
      {!visible.length && <Text size="sm">No matching layouts. Try a control like Mic.</Text>}
      {visible.map(layout => <article key={layout.name} className="studio-gallery-item">
        <div className="studio-gallery-preview" aria-label={layout.name + ' key layout'}>
          {layout.keys.map((key, index) => <span key={index} style={key ? { color: layout.accent } : undefined}>{key}</span>)}
        </div>
        <div className="params-stack">
          <div><strong>{layout.name}</strong><div className="studio-template-desc">By {layout.author}</div></div>
          <Text size="xs" tone="muted">{layout.description}</Text>
          <Button size="sm" variant="neutral" disabled={!!busy} onClick={() => void add(layout)}>
            {busy === layout.name ? 'Adding...' : 'Add to My Profiles'}
          </Button>
        </div>
      </article>)}
    </div>
  </section>;
}
