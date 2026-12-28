import { useState, type DragEvent } from 'react';
import {
  ChevronRight,
  ClipboardPaste,
  Clock,
  Copy,
  CornerUpLeft,
  FolderOpen,
  Play,
  Trash2,
} from 'lucide-react';
import { Badge, Button, ContextMenu, Surface, Text } from '@mercuryui/ui';
import { COLS, ROWS, SIDE_SLOTS, formatSlotTitle } from '../constants/studio';
import type {
  DeckPage,
  DeckProfile,
  FolderBreadcrumb,
  SlotConfig,
} from '../types/studio';

interface HardwareDeckProps {
  profile: DeckProfile;
  page: DeckPage;
  activeSlots: Record<string, SlotConfig>;
  folderBreadcrumbs: FolderBreadcrumb[];
  previews: Record<string, string>;
  pressedKeys: number[];
  selectedKey: number;
  asleep: boolean;
  onSelectKey: (key: number) => void;
  onTriggerKey: (key: number, isLong?: boolean) => void;
  onEnterFolder: (key: number) => void;
  onExitFolder: () => void;
  onFolderDepth: (depth: number) => void;
  onSwapKeys: (src: number, dst: number, copy: boolean) => void;
  onDropPreset: (key: number, presetId: string) => void;
  onClearKey: (key: number) => void;
  onDuplicateToEmpty: (src: number) => void;
  hasClipboard: boolean;
  onCopySlot: (key: number) => void;
  onPasteSlot: (key: number) => void;
}

export function HardwareDeck({
  profile,
  page,
  activeSlots,
  folderBreadcrumbs,
  previews,
  pressedKeys,
  selectedKey,
  asleep,
  onSelectKey,
  onTriggerKey,
  onEnterFolder,
  onExitFolder,
  onFolderDepth,
  onSwapKeys,
  onDropPreset,
  onClearKey,
  onDuplicateToEmpty,
  hasClipboard,
  onCopySlot,
  onPasteSlot,
}: HardwareDeckProps) {
  const [dragOverKey, setDragOverKey] = useState<number | null>(null);
  const pressedSet = new Set(pressedKeys);
  const inFolder = folderBreadcrumbs.length > 1;

  const mainKeys: number[] = [];
  const sideKeys: number[] = [];
  let configuredCount = 0;
  for (let r = 0; r < ROWS; r++) {
    for (let c = 0; c < COLS; c++) {
      const k = r * COLS + c;
      if (activeSlots[String(k)]) configuredCount += 1;
      if (SIDE_SLOTS.has(k)) sideKeys.push(k);
      else mainKeys.push(k);
    }
  }

  const handleDragStart = (key: number) => (e: DragEvent<HTMLButtonElement>) => {
    e.dataTransfer.setData('application/x-akp153-slot', String(key));
    e.dataTransfer.setData('text/plain', String(key));
    e.dataTransfer.effectAllowed = 'copyMove';
  };

  const handleDragOver = (key: number) => (e: DragEvent<HTMLButtonElement>) => {
    e.preventDefault();
    if (dragOverKey !== key) setDragOverKey(key);
  };

  const handleDragLeave = (key: number) => () => {
    if (dragOverKey === key) setDragOverKey(null);
  };

  const handleDrop = (key: number) => (e: DragEvent<HTMLButtonElement>) => {
    e.preventDefault();
    setDragOverKey(null);
    const presetId = e.dataTransfer.getData('application/x-akp153-preset');
    if (presetId) {
      onDropPreset(key, presetId);
      return;
    }
    const rawSlot = e.dataTransfer.getData('application/x-akp153-slot').trim();
    if (!rawSlot) return;
    const src = Number(rawSlot);
    if (!Number.isInteger(src) || src < 0 || src >= ROWS * COLS || src === key) return;
    const copyMode = e.ctrlKey || e.altKey;
    onSwapKeys(src, key, copyMode);
  };

  const renderSlotKey = (key: number, isSide: boolean) => {
    const slotCfg = activeSlots[String(key)];
    const configured = Boolean(slotCfg);
    const isFolder = slotCfg?.action?.type === 'folder';
    const hasLongPress = Boolean(slotCfg?.long_press_enabled);
    const isSelected = key === selectedKey;
    const isPressed = pressedSet.has(key);
    const isDragOver = dragOverKey === key;
    const info = formatSlotTitle(key);
    const previewSrc = previews[String(key)] || '';

    const keyTooltip = configured
      ? `${info.short} · ${slotCfg.style?.title || slotCfg.action?.type || 'Configured'}${isFolder ? ' (double-click to open folder)' : ''}`
      : `${info.short} · Empty slot (click to configure or drop preset)`;

    return (
      <ContextMenu.Root key={key}>
        <ContextMenu.Trigger>
          <button
            type="button"
            data-key={key}
            draggable
            title={keyTooltip}
            aria-label={`${info.title}${slotCfg?.style?.title ? `: ${slotCfg.style.title}` : ''}`}
            aria-pressed={isSelected}
            className={[
              'deck-key',
              isSide ? 'side-key' : '',
              configured ? '' : 'empty',
              isSelected ? 'selected' : '',
              isPressed ? 'pressed' : '',
              isDragOver ? 'drag-over' : '',
            ]
              .filter(Boolean)
              .join(' ')}
            onClick={() => onSelectKey(key)}
            onDoubleClick={() => {
              if (isFolder) onEnterFolder(key);
              else onTriggerKey(key, false);
            }}
            onDragStart={handleDragStart(key)}
            onDragEnd={() => setDragOverKey(null)}
            onDragOver={handleDragOver(key)}
            onDragLeave={handleDragLeave(key)}
            onDrop={handleDrop(key)}
          >
            {previewSrc ? (
              <img src={previewSrc} alt={info.title} draggable={false} />
            ) : (
              <span className="deck-key-placeholder" />
            )}
            <span className="slot-coord">{info.short}</span>
          </button>
        </ContextMenu.Trigger>

        <ContextMenu.Portal>
          <ContextMenu.Positioner>
            <ContextMenu.Popup>
              {isFolder && (
                <ContextMenu.Item onClick={() => onEnterFolder(key)}>
                  <FolderOpen size={14} style={{ marginRight: 8 }} />
                  Open Folder
                </ContextMenu.Item>
              )}
              <ContextMenu.Item onClick={() => onTriggerKey(key, false)}>
                <Play size={14} style={{ marginRight: 8 }} />
                Test Run {info.short}
              </ContextMenu.Item>
              {hasLongPress && (
                <ContextMenu.Item onClick={() => onTriggerKey(key, true)}>
                  <Clock size={14} style={{ marginRight: 8 }} />
                  Test Long-Press
                </ContextMenu.Item>
              )}
              <ContextMenu.Item
                disabled={!configured}
                onClick={() => onCopySlot(key)}
              >
                <Copy size={14} style={{ marginRight: 8 }} />
                Copy Slot (Ctrl+C)
              </ContextMenu.Item>
              <ContextMenu.Item
                disabled={!hasClipboard}
                onClick={() => onPasteSlot(key)}
              >
                <ClipboardPaste size={14} style={{ marginRight: 8 }} />
                Paste Slot (Ctrl+V)
              </ContextMenu.Item>
              <ContextMenu.Item
                disabled={!configured}
                onClick={() => onDuplicateToEmpty(key)}
              >
                <Copy size={14} style={{ marginRight: 8 }} />
                Duplicate to Empty Slot
              </ContextMenu.Item>
              <ContextMenu.Separator />
              <ContextMenu.Item
                tone="danger"
                disabled={!configured}
                onClick={() => onClearKey(key)}
              >
                <Trash2 size={14} style={{ marginRight: 8 }} />
                Clear Slot
              </ContextMenu.Item>
            </ContextMenu.Popup>
          </ContextMenu.Positioner>
        </ContextMenu.Portal>
      </ContextMenu.Root>
    );
  };

  return (
    <div className="deck-stage">
      {inFolder && (
        <Surface tone="subtle" radius="pill" className="studio-folder-bar">
          <Button
            size="sm"
            variant="neutral"
            leftIcon={<CornerUpLeft size={14} />}
            onClick={onExitFolder}
          >
            Back
          </Button>
          <nav className="studio-folder-crumbs" aria-label="Folder path">
            {folderBreadcrumbs.map((c, idx) => (
              <span key={c.depth} className="studio-crumb-item">
                {idx > 0 && <ChevronRight size={13} className="studio-crumb-sep" />}
                <button
                  type="button"
                  className={`studio-crumb-btn${idx === folderBreadcrumbs.length - 1 ? ' active' : ''}`}
                  onClick={() => onFolderDepth(c.depth)}
                >
                  {c.name}
                </button>
              </span>
            ))}
          </nav>
        </Surface>
      )}

      <div className={`deck-chassis${asleep ? ' deck-asleep' : ''}`}>
        <div className="deck-bezel-header">
          <span className="deck-brand">AJAZZ · AKP153</span>
          <div className="deck-bezel-badges">
            {asleep && (
              <Badge tone="info" size="sm">
                Sleeping
              </Badge>
            )}
            <span className="deck-meta">
              {profile.name} · {inFolder ? folderBreadcrumbs[folderBreadcrumbs.length - 1].name : page.name}
            </span>
            <span className="deck-count-pill">
              {configuredCount}/{ROWS * COLS}
            </span>
          </div>
        </div>

        <div className="deck-surface">
          <div className="main-keys-grid" role="group" aria-label="15 LCD Macro Keys">
            {mainKeys.map((k) => renderSlotKey(k, false))}
          </div>
          <div className="deck-divider" aria-hidden="true" />
          <div className="side-tiles-col" role="group" aria-label="3 Side LCD Display Tiles">
            {sideKeys.map((k) => renderSlotKey(k, true))}
          </div>
        </div>
      </div>

      <Text size="xs" tone="muted" className="deck-hint">
        Click or use <kbd>↑↓←→</kbd> · <kbd>Ctrl+C/V</kbd> copy across pages · <kbd>Ctrl+Z</kbd> undo · Drag to swap or drop from Library
      </Text>
    </div>
  );
}
