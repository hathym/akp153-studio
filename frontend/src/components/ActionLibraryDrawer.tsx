import { useMemo, useState } from 'react';
import { GripVertical, Search } from 'lucide-react';
import { Drawer, Surface, Text } from '@mercuryui/ui';
import { QUICK_ACTION_PRESETS, type ActionPresetCard } from '../constants/studio';
import { ActionTypeIcon } from './ActionTypeIcon';

interface ActionLibraryDrawerProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onApplyToSelected: (preset: ActionPresetCard) => void;
}

export function ActionLibraryDrawer({
  open,
  onOpenChange,
  onApplyToSelected,
}: ActionLibraryDrawerProps) {
  const [query, setQuery] = useState('');

  const grouped = useMemo(() => {
    const q = query.trim().toLowerCase();
    const list = q
      ? QUICK_ACTION_PRESETS.filter(
          (p) =>
            p.name.toLowerCase().includes(q) ||
            p.description.toLowerCase().includes(q) ||
            p.category.toLowerCase().includes(q),
        )
      : QUICK_ACTION_PRESETS;

    const map = new Map<string, ActionPresetCard[]>();
    for (const item of list) {
      const arr = map.get(item.category) ?? [];
      arr.push(item);
      map.set(item.category, arr);
    }
    return Array.from(map.entries());
  }, [query]);

  return (
    <Drawer
      open={open}
      onOpenChange={onOpenChange}
      side="left"
      title="Action Library"
      className="studio-library-drawer"
    >
      <div className="studio-library-body">
        <Text size="xs" tone="muted">
          Drag any card onto a deck key, or click a card to apply it to the selected slot.
        </Text>

        <div className="studio-icon-search" style={{ marginBottom: 4 }}>
          <Search size={15} className="studio-icon-search-glyph" />
          <input
            type="search"
            className="studio-search-native"
            value={query}
            placeholder="Search widgets, OBS, audio, system…"
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>

        <div className="studio-library-scroll">
          {grouped.map(([cat, cards]) => (
            <div key={cat} className="studio-library-group">
              <Text size="xs" weight="semibold" tone="muted" className="studio-library-cat">
                {cat.toUpperCase()}
              </Text>
              <div className="studio-library-cards">
                {cards.map((preset) => (
                  <Surface
                    key={preset.id}
                    tone="subtle"
                    radius="md"
                    padding={10}
                    draggable
                    className="studio-preset-card"
                    onDragStart={(e) => {
                      e.dataTransfer.setData('application/x-akp153-preset', preset.id);
                      e.dataTransfer.effectAllowed = 'copy';
                    }}
                    onClick={() => {
                      onApplyToSelected(preset);
                      onOpenChange(false);
                    }}
                  >
                    <span
                      className="studio-preset-card-icon"
                      style={{ color: preset.slot.style?.accent || 'var(--mx-color-accent)' }}
                    >
                      <ActionTypeIcon type={preset.slot.action?.type || 'none'} size={17} />
                    </span>
                    <div className="studio-preset-card-copy">
                      <div className="studio-preset-card-title">{preset.name}</div>
                      <div className="studio-preset-card-desc">{preset.description}</div>
                    </div>
                    <GripVertical size={14} className="studio-preset-grip" />
                  </Surface>
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>
    </Drawer>
  );
}
