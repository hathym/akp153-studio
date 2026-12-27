import { useMemo } from 'react';
import {
  FilePlus2,
  Layers,
  Moon,
  Palette,
  Play,
  Search,
  Settings,
  Sun,
  Trash2,
} from 'lucide-react';
import { CommandPalette, useTheme } from '@mercuryui/ui';
import { formatSlotTitle } from '../constants/studio';
import type { DeckPage, DeckProfile, DeviceStatus } from '../types/studio';

interface StudioCommandPaletteProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  profiles: DeckProfile[];
  pages: DeckPage[];
  selectedKey: number;
  device: DeviceStatus;
  onSelectProfile: (pid: string) => void;
  onActivatePage: (idx: number) => void;
  onAddPage: () => void;
  onToggleSleep: () => void;
  onTriggerSelected: () => void;
  onClearLogs: () => void;
  onOpenProfiles: () => void;
  onFindKeys: () => void;
  onOpenSettings: () => void;
}

export function StudioCommandPalette({
  open,
  onOpenChange,
  profiles,
  pages,
  selectedKey,
  device,
  onSelectProfile,
  onActivatePage,
  onAddPage,
  onToggleSleep,
  onTriggerSelected,
  onClearLogs,
  onOpenProfiles,
  onFindKeys,
  onOpenSettings,
}: StudioCommandPaletteProps) {
  const { toggleTheme, resolvedTheme } = useTheme();
  const slotInfo = formatSlotTitle(selectedKey);

  const items = useMemo(() => {
    const actions = [
      {
        id: 'trigger-selected',
        group: 'Deck Actions',
        label: `Test Run ${slotInfo.title}`,
        description: 'Execute the currently selected LCD key action',
        icon: <Play size={15} />,
        onSelect: onTriggerSelected,
      },
      {
        id: 'toggle-sleep',
        group: 'Deck Actions',
        label: device.asleep ? 'Wake AKP153 Deck' : 'Sleep AKP153 Deck',
        description: 'Toggle hardware display backlight sleep',
        icon: device.asleep ? <Sun size={15} /> : <Moon size={15} />,
        onSelect: onToggleSleep,
      },
      {
        id: 'add-page',
        group: 'Deck Actions',
        label: 'Add New Deck Page',
        description: 'Create an additional page in the active profile',
        icon: <FilePlus2 size={15} />,
        onSelect: onAddPage,
      },
      {
        id: 'clear-logs',
        group: 'Deck Actions',
        label: 'Clear Activity Console',
        description: 'Remove all lines from Live Activity & Python Output',
        icon: <Trash2 size={15} />,
        onSelect: onClearLogs,
      },
      {
        id: 'open-profiles',
        group: 'Studio',
        label: 'Manage Profiles & Auto-Switch',
        icon: <Layers size={15} />,
        onSelect: onOpenProfiles,
      },
      {
        id: 'find-keys',
        group: 'Studio',
        label: 'Find keys',
        description: 'Search all profiles, pages and folders (Ctrl+Shift+F)',
        icon: <Search size={15} />,
        onSelect: onFindKeys,
      },
      {
        id: 'open-settings',
        group: 'Studio',
        label: 'Studio Settings & Backup',
        icon: <Settings size={15} />,
        onSelect: onOpenSettings,
      },
      {
        id: 'toggle-theme',
        group: 'Studio',
        label: `Switch to ${resolvedTheme === 'dark' ? 'Light (Milk)' : 'Dark (Ink)'} Theme`,
        icon: <Palette size={15} />,
        onSelect: toggleTheme,
      },
    ];

    const profileItems = profiles.map((p) => ({
      id: `prof-${p.id}`,
      group: 'Switch Profile',
      label: p.name,
      description: p.app_match ? `Auto-switch: ${p.app_match}` : `${p.pages.length} pages`,
      icon: <Layers size={15} />,
      onSelect: () => onSelectProfile(p.id),
    }));

    const pageItems = pages.map((pg, idx) => ({
      id: `page-${pg.id}`,
      group: 'Go to Page',
      label: pg.name,
      description: `Page ${idx + 1}`,
      onSelect: () => onActivatePage(idx),
    }));

    return [...actions, ...pageItems, ...profileItems];
  }, [
    slotInfo.title,
    device.asleep,
    resolvedTheme,
    profiles,
    pages,
    onTriggerSelected,
    onToggleSleep,
    onAddPage,
    onClearLogs,
    onOpenProfiles,
    onFindKeys,
    onOpenSettings,
    toggleTheme,
    onSelectProfile,
    onActivatePage,
  ]);

  return (
    <CommandPalette
      open={open}
      onOpenChange={onOpenChange}
      items={items}
      placeholder="Jump to profile, page, or deck action…"
      title="AKP153 Studio Commands"
    />
  );
}
