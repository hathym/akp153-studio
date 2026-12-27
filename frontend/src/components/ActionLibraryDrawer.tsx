import { useMemo, useState } from 'react';
import { GripVertical, Puzzle, Search } from 'lucide-react';
import { Button, Drawer, Surface, Text } from '@mercuryui/ui';
import { QUICK_ACTION_PRESETS, type ActionPresetCard } from '../constants/studio';
import type { InstalledPlugin } from '../types/studio';
import { ActionTypeIcon } from './ActionTypeIcon';

interface ActionLibraryDrawerProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  installedPlugins?: InstalledPlugin[];
  onOpenPluginManager?: () => void;
  onApplyToSelected: (preset: ActionPresetCard) => void;
}

interface LibraryCardItem {
  preset: ActionPresetCard;
  iconUrl?: string;
}

export function ActionLibraryDrawer({
  open,
  onOpenChange,
  installedPlugins = [],
  onOpenPluginManager,
  onApplyToSelected,
}: ActionLibraryDrawerProps) {
  const [query, setQuery] = useState('');

  const allItems = useMemo<LibraryCardItem[]>(() => {
    const base: LibraryCardItem[] = QUICK_ACTION_PRESETS.map((preset) => ({ preset }));
    for (const plugin of installedPlugins) {
      if (!plugin.enabled) continue;
      for (const act of plugin.actions) {
        if (!act.supports_keypad || !act.visible_in_actions_list) continue;
        base.push({
          iconUrl: act.icon_url || plugin.icon_url || '',
          preset: {
            id: `plugin::${plugin.id}::${act.uuid}`,
            category: `Plugin · ${plugin.category || plugin.name}`,
            name: act.name,
            description: act.tooltip || `${plugin.name} (${plugin.version})`,
            slot: {
              action: {
                type: 'elgato_plugin',
                params: {
                  plugin_id: plugin.id,
                  action_uuid: act.uuid,
                  state: 0,
                  settings: {},
                  use_plugin_visuals: true,
                },
              },
              style: {
                title: act.name.slice(0, 16),
                subtitle: '',
                icon: 'none',
                image: '',
                bg: '#131926',
                bg2: '#0d111b',
                accent: '#FF784F',
                fg: '#f8fafc',
                border: true,
              },
            },
          },
        });
      }
    }
    return base;
  }, [installedPlugins]);

  const grouped = useMemo(() => {
    const q = query.trim().toLowerCase();
    const list = q
      ? allItems.filter(
          ({ preset: p }) =>
            p.name.toLowerCase().includes(q) ||
            p.description.toLowerCase().includes(q) ||
            p.category.toLowerCase().includes(q),
        )
      : allItems;

    const map = new Map<string, LibraryCardItem[]>();
    for (const item of list) {
      const arr = map.get(item.preset.category) ?? [];
      arr.push(item);
      map.set(item.preset.category, arr);
    }
    return Array.from(map.entries());
  }, [allItems, query]);

  return (
    <Drawer
      open={open}
      onOpenChange={onOpenChange}
      side="left"
      title="Action Library"
      className="studio-library-drawer"
    >
      <div className="studio-library-body">
        <div className="studio-inline-row-between" style={{ gap: 8 }}>
          <Text size="xs" tone="muted">
            Drag any card onto a deck key, or click to apply.
          </Text>
          {onOpenPluginManager && (
            <Button
              type="button"
              size="sm"
              variant="ghost"
              leftIcon={<Puzzle size={13} />}
              onClick={() => {
                onOpenChange(false);
                onOpenPluginManager();
              }}
            >
              Plugins
            </Button>
          )}
        </div>

        <div className="studio-icon-search" style={{ marginBottom: 4 }}>
          <Search size={15} className="studio-icon-search-glyph" />
          <input
            type="search"
            className="studio-search-native"
            value={query}
            placeholder="Search widgets, OBS, plugins, system…"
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
                {cards.map(({ preset, iconUrl }) => (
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
                      {iconUrl ? (
                        <img
                          src={iconUrl}
                          alt={preset.name}
                          style={{ width: 18, height: 18, borderRadius: 4, objectFit: 'contain' }}
                        />
                      ) : (
                        <ActionTypeIcon type={preset.slot.action?.type || 'none'} size={17} />
                      )}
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
