import { useEffect, useRef } from 'react';
import { CornerUpLeft, Monitor, Moon, Sun } from 'lucide-react';
import {
  Badge,
  Button,
  LiquidTabs,
  Select,
  StatusDot,
  ThemeToggle,
} from '@mercuryui/ui';
import { COLS, ROWS, SIDE_SLOTS, formatSlotTitle } from '../constants/studio';
import type {
  DeckPage,
  DeckProfile,
  DeviceStatus,
  FolderBreadcrumb,
  SlotConfig,
} from '../types/studio';

interface CompanionViewProps {
  device: DeviceStatus;
  profiles: DeckProfile[];
  activeProfile: DeckProfile;
  activePage: DeckPage;
  activePageIndex: number;
  activeSlots: Record<string, SlotConfig>;
  folderBreadcrumbs: FolderBreadcrumb[];
  previews: Record<string, string>;
  pressedKeys: number[];
  onSelectProfile: (pid: string) => void;
  onActivatePage: (idx: number) => void;
  onTriggerKey: (key: number, isLong?: boolean) => void;
  onEnterFolder: (key: number) => void;
  onExitFolder: () => void;
  onToggleSleep: () => void;
  canExitCompanion?: boolean;
  onExitCompanion: () => void;
}

export function CompanionView({
  device,
  profiles,
  activeProfile,
  activePage,
  activePageIndex,
  activeSlots,
  folderBreadcrumbs,
  previews,
  pressedKeys,
  onSelectProfile,
  onActivatePage,
  onTriggerKey,
  onEnterFolder,
  onExitFolder,
  onToggleSleep,
  canExitCompanion = true,
  onExitCompanion,
}: CompanionViewProps) {
  const holdTimerRef = useRef<number | null>(null);
  const longFiredRef = useRef(false);
  const activeKeyRef = useRef<number | null>(null);
  const pressedSet = new Set(pressedKeys);
  const inFolder = folderBreadcrumbs.length > 1;

  const clearHoldTimer = () => {
    if (holdTimerRef.current !== null) {
      window.clearTimeout(holdTimerRef.current);
      holdTimerRef.current = null;
    }
    activeKeyRef.current = null;
  };

  useEffect(() => () => { clearHoldTimer(); }, []);

  const keys = Array.from({ length: ROWS * COLS }, (_, i) => i);

  const handlePointerDown = (key: number) => {
    const slot = activeSlots[String(key)];
    longFiredRef.current = false;
    clearHoldTimer();
    activeKeyRef.current = key;
    const ms = slot?.long_press_ms ?? 500;
    const canLong =
      Boolean(slot?.long_press_enabled) ||
      (slot?.action?.type === 'widget' &&
        ['stopwatch', 'countdown', 'note'].includes(String(slot.action.params?.kind || '')));
    if (canLong) {
      holdTimerRef.current = window.setTimeout(() => {
        holdTimerRef.current = null;
        if (activeKeyRef.current === key) {
          longFiredRef.current = true;
          onTriggerKey(key, true);
        }
      }, ms);
    }
  };

  const handlePointerUp = (key: number) => {
    const wasActive = activeKeyRef.current === key;
    clearHoldTimer();
    if (!wasActive) return;
    if (longFiredRef.current) {
      longFiredRef.current = false;
      return;
    }
    const slot = activeSlots[String(key)];
    if (slot?.action?.type === 'folder') {
      onEnterFolder(key);
    } else {
      onTriggerKey(key, false);
    }
  };

  return (
    <div className="companion-shell">
      <header className="companion-header">
        <div className="companion-header-left">
          <Badge tone={device.connected ? 'success' : 'warning'} size="sm">
            <StatusDot tone={device.connected ? 'success' : 'warning'} />
            <span>AKP153 Touch Deck</span>
          </Badge>

          {inFolder ? (
            <Button size="sm" variant="accent" leftIcon={<CornerUpLeft size={14} />} onClick={onExitFolder}>
              Back · {folderBreadcrumbs[folderBreadcrumbs.length - 1].name}
            </Button>
          ) : (
            <Select.Root
              value={activeProfile.id}
              onValueChange={(v) => {
                if (v) onSelectProfile(v);
              }}
            >
              <Select.Trigger className="companion-profile-select" aria-label="Profile">
                <Select.Value>{activeProfile.name}</Select.Value>
                <Select.Icon />
              </Select.Trigger>
              <Select.Portal>
                <Select.Positioner sideOffset={8}>
                  <Select.Popup>
                    <Select.List>
                      {profiles.map((p) => (
                        <Select.Item key={p.id} value={p.id}>
                          <Select.ItemText>{p.name}</Select.ItemText>
                          <Select.ItemIndicator />
                        </Select.Item>
                      ))}
                    </Select.List>
                  </Select.Popup>
                </Select.Positioner>
              </Select.Portal>
            </Select.Root>
          )}
        </div>

        <div className="companion-header-center">
          {!inFolder && (
            <LiquidTabs
              aria-label="Deck pages"
              value={String(activePageIndex)}
              onValueChange={(v) => onActivatePage(Number(v))}
              options={activeProfile.pages.map((pg, idx) => ({
                value: String(idx),
                label: pg.name,
              }))}
            />
          )}
        </div>

        <div className="companion-header-right">
          <Button
            size="sm"
            variant={device.asleep ? 'accent' : 'neutral'}
            leftIcon={device.asleep ? <Sun size={14} /> : <Moon size={14} />}
            onClick={onToggleSleep}
          >
            {device.asleep ? 'Wake' : 'Sleep'}
          </Button>
          <ThemeToggle />
          {canExitCompanion && (
            <Button size="sm" variant="neutral" leftIcon={<Monitor size={14} />} onClick={onExitCompanion}>
              Studio
            </Button>
          )}
        </div>
      </header>

      <main className="companion-grid-wrap">
        <div className="companion-grid" aria-label={`Touch Deck ${activePage.name}`}>
          {keys.map((k) => {
            const slot = activeSlots[String(k)];
            const info = formatSlotTitle(k);
            const src = previews[String(k)] || '';
            const isSide = SIDE_SLOTS.has(k);
            return (
              <button
                key={k}
                type="button"
                className={[
                  'companion-key',
                  isSide ? 'side' : '',
                  slot ? '' : 'empty',
                  pressedSet.has(k) ? 'pressed' : '',
                ]
                  .filter(Boolean)
                  .join(' ')}
                aria-label={slot?.style?.title || info.title}
                onPointerDown={() => handlePointerDown(k)}
                onPointerUp={() => handlePointerUp(k)}
                onPointerLeave={clearHoldTimer}
                onPointerCancel={clearHoldTimer}
              >
                {src && <img src={src} alt={info.title} draggable={false} />}
              </button>
            );
          })}
        </div>
      </main>
    </div>
  );
}
