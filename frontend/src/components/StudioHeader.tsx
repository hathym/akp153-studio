import {
  Check,
  Bell,
  Search,
  Command,
  Cpu,
  ExternalLink,
  Layers,
  LayoutGrid,
  Moon,
  Redo2,
  Settings,
  Smartphone,
  Sparkles,
  Sun,
  SunMedium,
  Undo2,
} from 'lucide-react';
import {
  AnimatedNumber,
  Badge,
  Button,
  IconButton,
  LiquidSlider,
  Popover,
  Select,
  StatusDot,
  Text,
  ThemeToggle,
  Tooltip,
} from '@mercuryui/ui';
import type { DeckProfile, DeviceStatus, WsStatus } from '../types/studio';

interface StudioHeaderProps {
  onDiagnostics?: () => void;
  device: DeviceStatus;
  wsStatus: WsStatus;
  profiles: DeckProfile[];
  activeProfileId: string;
  onSelectProfile: (pid: string) => void;
  onSelectDevice: (serial: string) => void;
  onOpenProfiles: () => void;
  onOpenLibrary: () => void;
  onOpenAiStudio: () => void;
  onBrightnessChange: (value: number) => void;
  onToggleSleep: () => void;
  onOpenSettings: () => void;
  onLiveDeck?: () => void;
  onFindKeys: () => void;
  onOpenCommand: () => void;
  canUndo: boolean;
  canRedo: boolean;
  onUndo: () => void;
  onRedo: () => void;
  onOpenCompanion: () => void;
  onOpenInBrowser: () => void;
}

export function StudioHeader({
  onDiagnostics,
  device,
  wsStatus,
  profiles,
  activeProfileId,
  onSelectProfile,
  onSelectDevice,
  onOpenProfiles,
  onOpenLibrary,
  onOpenAiStudio,
  onBrightnessChange,
  onToggleSleep,
  onOpenSettings,
  onLiveDeck,
  onFindKeys,
  onOpenCommand,
  canUndo,
  canRedo,
  onUndo,
  onRedo,
  onOpenCompanion,
  onOpenInBrowser,
}: StudioHeaderProps) {
  const statusTone =
    wsStatus !== 'online'
      ? 'warning'
      : !device.connected
        ? 'warning'
        : device.asleep
          ? 'info'
          : 'success';

  const statusText =
    wsStatus !== 'online'
      ? 'Reconnecting…'
      : device.connected
        ? device.asleep
          ? `${device.info?.name || 'AKP153'} · Asleep`
          : `${device.info?.name || 'AKP153'} · SN ${device.info?.serial || '—'}`
        : device.error
          ? 'USB needs attention'
          : 'Waiting for AKP153…';

  const activeProfile = profiles.find((p) => p.id === activeProfileId) || profiles[0];
  const brightness = device.brightness ?? 80;
  const availDevices = device.available_devices || [];

  return (
    <header className="studio-topbar">
      {/* Brand + Multi-Device Status Pill */}
      <div className="studio-brand">
        <div className="studio-brand-mark" aria-hidden="true">
          <span />
          <span />
          <span />
          <span />
          <span />
          <span />
        </div>
        <div className="studio-brand-copy">
          <div className="studio-brand-row">
            <h1 className="studio-brand-title">AKP153 Studio</h1>
            <Popover.Root>
              <Popover.Trigger
                render={
                  <button type="button" className="studio-status-btn" aria-label="Hardware device details and switcher">
                    <Badge tone={statusTone} variant="soft" size="sm" className="studio-status-badge">
                      <StatusDot tone={statusTone} />
                      <span>{statusText}</span>
                    </Badge>
                  </button>
                }
              />
              <Popover.Portal>
                <Popover.Positioner side="bottom" align="start" sideOffset={10}>
                  <Popover.Popup className="studio-device-popover">
                    <Popover.Title>Connected Hardware</Popover.Title>
                    <Text size="xs" tone="muted" style={{ marginBottom: 10 }}>
                      {availDevices.length > 0
                        ? `${availDevices.length} AKP153-family deck(s) detected on USB HID.`
                        : 'No AKP153 deck detected. Plug in USB or close the official Stream Dock app.'}
                    </Text>
                    {onDiagnostics && (
                      <Button size="sm" variant="neutral" onClick={onDiagnostics}>USB diagnostics</Button>
                    )}
                    <div className="studio-device-list">
                      {availDevices.map((d) => {
                        const isCur = device.info?.serial === d.serial;
                        return (
                          <button
                            key={d.serial}
                            type="button"
                            className={`studio-device-item${isCur ? ' active' : ''}`}
                            onClick={() => onSelectDevice(d.serial)}
                          >
                            <Cpu size={15} />
                            <div className="studio-device-item-copy">
                              <span>{d.name}</span>
                              <span className="studio-device-serial">
                                SN {d.serial} · Proto v{d.protocol_version ?? '?'}
                              </span>
                            </div>
                            {isCur && <Check size={14} />}
                          </button>
                        );
                      })}
                    </div>
                  </Popover.Popup>
                </Popover.Positioner>
              </Popover.Portal>
            </Popover.Root>
          </div>
        </div>
      </div>

      {/* Profile Selector + Action Library */}
      <div className="studio-topbar-center">
        <Select.Root
          value={activeProfileId}
          onValueChange={(val) => {
            if (val) onSelectProfile(val);
          }}
        >
          <Select.Trigger className="studio-profile-trigger" aria-label="Active profile">
            <Select.Value>
              {activeProfile
                ? activeProfile.app_match
                  ? `${activeProfile.name} (${activeProfile.app_match})`
                  : activeProfile.name
                : 'Select profile'}
            </Select.Value>
            <Select.Icon />
          </Select.Trigger>
          <Select.Portal>
            <Select.Positioner sideOffset={10}>
              <Select.Popup>
                <Select.List>
                  {profiles.map((p) => (
                    <Select.Item key={p.id} value={p.id}>
                      <Select.ItemText>
                        {p.app_match ? `${p.name} (${p.app_match})` : p.name}
                      </Select.ItemText>
                      <Select.ItemIndicator />
                    </Select.Item>
                  ))}
                </Select.List>
              </Select.Popup>
            </Select.Positioner>
          </Select.Portal>
        </Select.Root>

        <Button
          variant="neutral"
          size="sm"
          leftIcon={<Layers size={15} />}
          onClick={onOpenProfiles}
        >
          Profiles
        </Button>

        <Button
          variant="neutral"
          size="sm"
          leftIcon={<LayoutGrid size={15} />}
          onClick={onOpenLibrary}
        >
          Library
        </Button>

        <Button
          variant="accent"
          size="sm"
          material="periwinkle"
          leftIcon={<Sparkles size={15} />}
          onClick={onOpenAiStudio}
        >
          AI Studio
        </Button>
      </div>

      {/* Hardware & Studio Controls */}
      <div className="studio-topbar-right">
        <Tooltip content="Undo (Ctrl+Z)" side="bottom">
          <IconButton
            variant="ghost"
            size="sm"
            aria-label="Undo"
            disabled={!canUndo}
            onClick={onUndo}
          >
            <Undo2 size={15} />
          </IconButton>
        </Tooltip>

        <Tooltip content="Redo (Ctrl+Y)" side="bottom">
          <IconButton
            variant="ghost"
            size="sm"
            aria-label="Redo"
            disabled={!canRedo}
            onClick={onRedo}
          >
            <Redo2 size={15} />
          </IconButton>
        </Tooltip>

        <Popover.Root>
          <Popover.Trigger
            render={
              <Button
                variant="neutral"
                size="sm"
                leftIcon={<SunMedium size={15} />}
                aria-label={`Hardware brightness ${brightness}%`}
                className="studio-brightness-trigger"
              >
                <AnimatedNumber value={brightness} suffix="%" />
              </Button>
            }
          />
          <Popover.Portal>
            <Popover.Positioner side="bottom" align="end" sideOffset={10}>
              <Popover.Popup className="studio-brightness-popover">
                <div className="studio-brightness-pop-head">
                  <Popover.Title>Deck Brightness</Popover.Title>
                  <Badge tone="accent" size="sm">
                    <AnimatedNumber value={brightness} suffix="%" />
                  </Badge>
                </div>
                <Text size="xs" tone="muted" style={{ marginBottom: 12 }}>
                  Adjust physical LCD backlight intensity in real time.
                </Text>
                <LiquidSlider
                  value={brightness}
                  min={0}
                  max={100}
                  step={1}
                  formatValue={(v) => `${Math.round(v)}%`}
                  aria-label="Hardware brightness"
                  onValueChange={onBrightnessChange}
                />
                <div className="studio-brightness-presets">
                  {[20, 50, 80, 100].map((lvl) => (
                    <Button
                      key={lvl}
                      size="sm"
                      variant={brightness === lvl ? 'accent' : 'ghost'}
                      onClick={() => onBrightnessChange(lvl)}
                    >
                      {lvl}%
                    </Button>
                  ))}
                </div>
              </Popover.Popup>
            </Popover.Positioner>
          </Popover.Portal>
        </Popover.Root>

        <Button
          variant={device.asleep ? 'accent' : 'neutral'}
          size="sm"
          leftIcon={device.asleep ? <Sun size={15} /> : <Moon size={15} />}
          onClick={onToggleSleep}
        >
          {device.asleep ? 'Wake' : 'Sleep'}
        </Button>

        <Tooltip content="Open in Default Browser" side="bottom">
          <IconButton
            variant="neutral"
            size="sm"
            aria-label="Open in default browser"
            onClick={onOpenInBrowser}
          >
            <ExternalLink size={15} />
          </IconButton>
        </Tooltip>

        <Tooltip content="Wireless Touch Deck Mode" side="bottom">
          <IconButton
            variant="neutral"
            size="sm"
            aria-label="Open Touch Deck companion mode"
            onClick={onOpenCompanion}
          >
            <Smartphone size={15} />
          </IconButton>
        </Tooltip>

        {onLiveDeck && <Tooltip content="Live Deck" side="bottom">
          <IconButton variant="neutral" size="sm" aria-label="Live Deck" onClick={onLiveDeck}>
            <Bell size={15} />
          </IconButton>
        </Tooltip>}
        <Tooltip content="Find keys (Ctrl+Shift+F)" side="bottom">
          <IconButton variant="neutral" size="sm" aria-label="Find keys" onClick={onFindKeys}>
            <Search size={15} />
          </IconButton>
        </Tooltip>

        <Tooltip content="Quick Command (Ctrl+K)" side="bottom">
          <IconButton
            variant="neutral"
            size="sm"
            aria-label="Open command palette"
            onClick={onOpenCommand}
          >
            <Command size={15} />
          </IconButton>
        </Tooltip>

        <ThemeToggle />

        <Tooltip content="Studio Settings & Backup" side="bottom">
          <IconButton
            variant="neutral"
            size="sm"
            aria-label="Open settings"
            onClick={onOpenSettings}
          >
            <Settings size={15} />
          </IconButton>
        </Tooltip>
      </div>
    </header>
  );
}
