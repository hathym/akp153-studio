import { useEffect, useMemo, useRef, useState } from 'react';
import { Clock, ImageOff, Package, Play, Search, Trash2 } from 'lucide-react';
import {
  Badge,
  Button,
  Divider,
  ElasticSwitch,
  ExpressionScope,
  FileUpload,
  FormField,
  Input,
  LiquidButton,
  LiquidTabs,
  NumberField,
  Select,
  Slider,
  Surface,
  Switch,
  Text,
  Tooltip,
  type LiquidButtonState,
} from '@mercuryui/ui';
import {
  QUICK_EMOJIS,
  TILE_THEME_PRESETS,
  formatSlotTitle,
  normalizeSlot,
} from '../constants/studio';
import type {
  ActionTypeMeta,
  DeckPage,
  DeckProfile,
  IconPack,
  InstalledPlugin,
  SlotConfig,
  SlotStyle,
} from '../types/studio';
import { ActionParamsEditor } from './ActionParamsEditor';
import { ActionTypeIcon } from './ActionTypeIcon';
import { BuiltinVectorIcon } from './BuiltinVectorIcon';
import { ButtonWidgetEditor } from './ButtonWidgetEditor';
import { ImageCropDialog } from './ImageCropDialog';

interface SlotInspectorProps {
  nativeShortcuts?: boolean;
  selectedKey: number;
  rawSlot?: SlotConfig;
  previewSrc: string;
  actionTypes: ActionTypeMeta[];
  builtinIcons: string[];
  uploadedIcons: string[];
  iconPacks: IconPack[];
  installedPlugins?: InstalledPlugin[];
  pages: DeckPage[];
  profiles: DeckProfile[];
  onOpenPluginManager?: () => void;
  onUpdateSlot: (nextSlot: SlotConfig, immediate: boolean) => void;
  onTriggerSlot: (isLong?: boolean) => Promise<void>;
  onEnterFolder: () => void;
  onClearSlot: () => void;
  onUploadIcon: (file: File) => Promise<void>;
  onImportIconPack: (file: File) => Promise<void>;
}

function ColorWell({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (hex: string) => void;
}) {
  return (
    <label className="studio-color-well">
      <span className="studio-color-well-label">{label}</span>
      <span className="studio-color-well-box" style={{ backgroundColor: value }}>
        <input
          type="color"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          aria-label={label}
        />
      </span>
      <span className="studio-color-hex">{value.toUpperCase()}</span>
    </label>
  );
}

export function SlotInspector({
  nativeShortcuts,
  selectedKey,
  rawSlot,
  previewSrc,
  actionTypes,
  builtinIcons,
  uploadedIcons,
  iconPacks,
  installedPlugins = [],
  pages,
  profiles,
  onOpenPluginManager,
  onUpdateSlot,
  onTriggerSlot,
  onEnterFolder,
  onClearSlot,
  onUploadIcon,
  onImportIconPack,
}: SlotInspectorProps) {
  const [activeTab, setActiveTab] = useState<'action' | 'style' | 'widgets' | 'behavior'>('action');
  const [testState, setTestState] = useState<LiquidButtonState>('idle');
  const [iconSearch, setIconSearch] = useState('');
  const [selectedPackId, setSelectedPackId] = useState<string>('');
  const [cropFile, setCropFile] = useState<File | null>(null);

  const slot = useMemo(() => normalizeSlot(rawSlot), [rawSlot]);
  const slotInfo = formatSlotTitle(selectedKey);
  const actionMeta = actionTypes.find((a) => a.id === slot.action.type);
  const secondaryActionMeta = actionTypes.find((a) => a.id === slot.action_on.type);
  const longActionMeta = actionTypes.find((a) => a.id === (slot.action_long?.type || 'none'));

  const activePack = useMemo(() => {
    if (!iconPacks.length) return null;
    return iconPacks.find((p) => p.id === selectedPackId) || iconPacks[0];
  }, [iconPacks, selectedPackId]);

  const filteredIcons = useMemo(() => {
    const q = iconSearch.trim().toLowerCase();
    if (!q) return builtinIcons;
    return builtinIcons.filter((ic) => ic.toLowerCase().includes(q));
  }, [builtinIcons, iconSearch]);

  const testTimerRef = useRef<number | null>(null);
  useEffect(() => {
    setTestState('idle');
    return () => {
      if (testTimerRef.current !== null) {
        window.clearTimeout(testTimerRef.current);
        testTimerRef.current = null;
      }
    };
  }, [selectedKey]);

  const handleTestRun = async () => {
    if (testTimerRef.current !== null) {
      window.clearTimeout(testTimerRef.current);
      testTimerRef.current = null;
    }
    setTestState('loading');
    try {
      await onTriggerSlot(false);
      setTestState('success');
      testTimerRef.current = window.setTimeout(() => {
        testTimerRef.current = null;
        setTestState('idle');
      }, 1100);
    } catch {
      setTestState('error');
      testTimerRef.current = window.setTimeout(() => {
        testTimerRef.current = null;
        setTestState('idle');
      }, 1500);
    }
  };

  const patchStyle = (patch: Partial<SlotStyle>, immediate = false) => {
    onUpdateSlot({ ...slot, style: { ...slot.style, ...patch } }, immediate);
  };

  const patchStyleOn = (patch: Partial<SlotStyle>, immediate = false) => {
    onUpdateSlot({ ...slot, style_on: { ...slot.style_on, ...patch } }, immediate);
  };

  const handleActionTypeChange = (nextType: string) => {
    const nextSlot: SlotConfig = {
      ...slot,
      action: { type: nextType, params: {} },
    };
    if (nextType === 'widget' && !nextSlot.style.title) {
      nextSlot.style = { ...nextSlot.style, title: 'TIME', icon: 'clock' };
    } else if (nextType === 'folder' && !nextSlot.style.title) {
      nextSlot.style = { ...nextSlot.style, title: 'Folder', icon: 'folder', accent: '#FFE58F' };
      nextSlot.folder_name = 'Folder';
    } else if (nextType === 'elgato_plugin') {
      const firstPlugin = installedPlugins[0];
      const firstAction = firstPlugin?.actions.find((a) => a.supports_keypad);
      nextSlot.action = {
        type: 'elgato_plugin',
        params: {
          plugin_id: firstPlugin?.id || '',
          action_uuid: firstAction?.uuid || '',
          context_id: `ctx_${Math.random().toString(36).slice(2, 10)}`,
          state: 0,
          settings: {},
          use_plugin_visuals: true,
        },
      };
      if (firstAction && !nextSlot.style.title) {
        nextSlot.style = { ...nextSlot.style, title: firstAction.name.slice(0, 16) };
      }
    }
    onUpdateSlot(nextSlot, true);
  };

  const formatIconLabel = (ic: string) =>
    ic === 'arrow-left' ? 'left' : ic === 'arrow-right' ? 'right' : ic;

  return (
    <ExpressionScope level="essential">
      <aside className="studio-inspector" aria-label="Slot Inspector">
        {/* Inspector Header */}
        <div className="inspector-header">
          <div className="inspector-heading">
            <h2 className="inspector-title">{slotInfo.title}</h2>
            <Text size="xs" tone="muted">
              {slotInfo.subtitle}
            </Text>
          </div>
          <div className="inspector-header-actions">
            <LiquidButton
              size="sm"
              variant="accent"
              status={testState}
              loadingLabel="Running"
              successLabel="Ran"
              leftIcon={<Play size={13} />}
              onClick={handleTestRun}
            >
              Test Run
            </LiquidButton>
            <Button
              size="sm"
              variant="ghost"
              className="studio-danger-ghost"
              leftIcon={<Trash2 size={13} />}
              onClick={onClearSlot}
              disabled={!rawSlot}
            >
              Clear
            </Button>
          </div>
        </div>

        {/* Live Tile Preview Strip */}
        <div className="inspector-preview-strip">
          <div className="inspector-preview-bezel">
            <div className="inspector-preview-frame">
              {previewSrc ? (
                <img src={previewSrc} alt="Selected tile live preview" />
              ) : (
                <div className="inspector-preview-empty" />
              )}
            </div>
          </div>
          <div className="inspector-preview-meta">
            <div className="inspector-preview-badges">
              <Badge tone={rawSlot ? 'accent' : 'neutral'} size="sm" className="studio-action-badge">
                <ActionTypeIcon type={slot.action.type} size={12} />
                <span>{rawSlot ? actionMeta?.label || 'Configured' : 'Empty Slot'}</span>
              </Badge>
              {slot.toggle_enabled && (
                <Badge tone="success" size="sm">
                  2-State
                </Badge>
              )}
              {slot.long_press_enabled && (
                <Badge tone="info" size="sm">
                  Long-Press
                </Badge>
              )}
            </div>
            <Text size="xs" tone="muted">
              Edits render live to your physical AKP153 deck.
            </Text>
          </div>
        </div>

        {/* Liquid Tabs */}
        <div className="inspector-tabs-bar">
          <LiquidTabs
            aria-label="Inspector sections"
            className="studio-inspector-tabs"
            value={activeTab}
            onValueChange={(v) => setActiveTab(v as 'action' | 'style' | 'widgets' | 'behavior')}
            options={[
              { value: 'action', label: 'Action' },
              { value: 'style', label: 'Style' },
              { value: 'widgets', label: 'Widgets' },
              { value: 'behavior', label: 'Toggle & Hold' },
            ]}
          />
        </div>

        {/* Scrollable Body */}
        <div className="inspector-body">
          {activeTab === 'widgets' && (
            <ButtonWidgetEditor widgets={slot.widgets ?? []}
              onChange={(widgets, immediate) => onUpdateSlot({ ...slot, widgets }, immediate)} />
          )}
          {activeTab === 'action' && (
            <div className="params-stack">
              <FormField label="Action Type">
                <Select.Root
                  value={slot.action.type}
                  onValueChange={(val) => {
                    if (val) handleActionTypeChange(val);
                  }}
                >
                  <Select.Trigger className="studio-full-select" aria-label="Action type">
                    <Select.Value>
                      <span className="studio-select-with-icon">
                        <ActionTypeIcon type={slot.action.type} size={15} />
                        <span>{actionMeta ? actionMeta.label : 'Select action'}</span>
                      </span>
                    </Select.Value>
                    <Select.Icon />
                  </Select.Trigger>
                  <Select.Portal>
                    <Select.Positioner sideOffset={8}>
                      <Select.Popup className="studio-select-popup-tall">
                        <Select.List>
                          {actionTypes.map((a) => (
                            <Select.Item key={a.id} value={a.id}>
                              <Select.ItemText>
                                <span className="studio-action-opt">
                                  <span className="studio-select-with-icon">
                                    <ActionTypeIcon type={a.id} size={15} />
                                    <span>{a.label}</span>
                                  </span>
                                  <span className="studio-action-cat">{a.category}</span>
                                </span>
                              </Select.ItemText>
                              <Select.ItemIndicator />
                            </Select.Item>
                          ))}
                        </Select.List>
                      </Select.Popup>
                    </Select.Positioner>
                  </Select.Portal>
                </Select.Root>
              </FormField>

              <details className="studio-shortcut">
                <summary>Global shortcut{slot.shortcut ? ` / ${slot.shortcut}` : ''}</summary>
                {nativeShortcuts ? <>
                  <Text size="xs" tone="muted">Triggers this key while its page or folder is visible, even with Studio minimized.</Text>
                  <select aria-label="Global shortcut" className="studio-step-condition"
                    value={slot.shortcut || ''}
                    onChange={(e) => onUpdateSlot({ ...slot, shortcut: e.target.value }, true)}>
                    <option value="">Unassigned</option>
                    {['Ctrl+Alt', 'Ctrl+Shift', 'Alt+Shift', 'Ctrl+Alt+Shift'].map((mods) => (
                      <optgroup key={mods} label={mods}>
                        {[...'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789', ...Array.from({ length: 11 }, (_, i) => `F${i + 1}`)].map((key) =>
                          <option key={key} value={`${mods}+${key}`}>{mods}+{key}</option>)}
                      </optgroup>
                    ))}
                  </select>
                </> : <>
                  <Text size="xs" tone="muted">Bind this command in your desktop shortcut settings to trigger this position on the active page.</Text>
                  <Input readOnly aria-label="Desktop shortcut command" onFocus={(e) => e.target.select()}
                    value={`curl -fsS -X POST http://127.0.0.1${window.location.port ? `:${window.location.port === '5173' ? '8765' : window.location.port}` : ''}/api/slots/${selectedKey}/trigger`} />
                </>}
              </details>

              <ActionParamsEditor
                action={slot.action}
                pages={pages}
                profiles={profiles}
                selectedKey={selectedKey}
                installedPlugins={installedPlugins}
                onOpenPluginManager={onOpenPluginManager}
                folderName={slot.folder_name}
                onFolderNameChange={(name) =>
                  onUpdateSlot({ ...slot, folder_name: name }, false)
                }
                onEnterFolder={onEnterFolder}
                onTriggerSlot={(isLong) => void onTriggerSlot(isLong)}
                onChange={(nextAction, immediate) =>
                  onUpdateSlot({ ...slot, action: nextAction }, immediate)
                }
              />
            </div>
          )}

          {activeTab === 'style' && (
            <div className="params-stack">
              <Text size="xs" tone="muted">Use {'{{score}}'} to display a variable in a title or subtitle.</Text>
              <div className="studio-field-row">
                <FormField label="Title">
                  <Input
                    value={slot.style.title}
                    placeholder="Button label"
                    maxLength={96}
                    onChange={(e) => patchStyle({ title: e.target.value }, false)}
                  />
                </FormField>
                <FormField label="Subtitle">
                  <Input
                    value={slot.style.subtitle}
                    placeholder="Optional"
                    maxLength={96}
                    onChange={(e) => patchStyle({ subtitle: e.target.value }, false)}
                  />
                </FormField>
              </div>

              {/* Typography & Layout Controls */}
              <Surface tone="subtle" radius="md" padding={12} className="params-stack">
                <div className="studio-inline-row-between">
                  <Text size="xs" weight="semibold" tone="muted">
                    TYPOGRAPHY &amp; LAYOUT
                  </Text>
                  <label className="studio-switch-row" style={{ gap: 8 }}>
                    <span style={{ fontSize: 12 }}>Show Label</span>
                    <Switch
                      checked={slot.style.show_title !== false}
                      onCheckedChange={(checked) => patchStyle({ show_title: checked }, true)}
                    />
                  </label>
                </div>

                <div className="studio-field-row">
                  <FormField label="Font Size">
                    <div className="studio-mini-seg" role="radiogroup" aria-label="Font size">
                      {(['sm', 'md', 'lg'] as const).map((sz) => {
                        const active = (slot.style.font_size || 'md') === sz;
                        return (
                          <button
                            key={sz}
                            type="button"
                            role="radio"
                            aria-checked={active}
                            className={`studio-mini-seg-btn${active ? ' active' : ''}`}
                            onClick={() => patchStyle({ font_size: sz }, true)}
                          >
                            {sz.toUpperCase()}
                          </button>
                        );
                      })}
                    </div>
                  </FormField>
                  <FormField label="Text Position">
                    <div className="studio-mini-seg" role="radiogroup" aria-label="Text position">
                      {(
                        [
                          { id: 'top', label: 'Top' },
                          { id: 'middle', label: 'Mid' },
                          { id: 'bottom', label: 'Bot' },
                        ] as const
                      ).map((pos) => {
                        const active = (slot.style.text_align || 'bottom') === pos.id;
                        return (
                          <button
                            key={pos.id}
                            type="button"
                            role="radio"
                            aria-checked={active}
                            className={`studio-mini-seg-btn${active ? ' active' : ''}`}
                            onClick={() => patchStyle({ text_align: pos.id }, true)}
                          >
                            {pos.label}
                          </button>
                        );
                      })}
                    </div>
                  </FormField>
                </div>

                <Slider
                  label="Vector Icon Scale"
                  value={slot.style.icon_scale ?? 100}
                  min={60}
                  max={140}
                  step={5}
                  formatValue={(v) => `${Math.round(v)}%`}
                  onValueChange={(v) =>
                    patchStyle({ icon_scale: Array.isArray(v) ? v[0] : v }, false)
                  }
                />
              </Surface>

              <FormField label="Quick Theme Presets">
                <div className="studio-swatch-row">
                  {TILE_THEME_PRESETS.map((p) => {
                    const isMatch =
                      slot.style.bg.toLowerCase() === p.bg.toLowerCase() &&
                      slot.style.accent.toLowerCase() === p.accent.toLowerCase();
                    return (
                      <Tooltip key={p.name} content={p.name} side="top">
                        <button
                          type="button"
                          className={`studio-preset-swatch${isMatch ? ' active' : ''}`}
                          aria-label={`Apply ${p.name} preset`}
                          aria-pressed={isMatch}
                          style={{
                            background: `linear-gradient(160deg, ${p.bg} 0%, ${p.bg2} 100%)`,
                            borderColor: p.accent,
                          }}
                          onClick={() =>
                            patchStyle(
                              { bg: p.bg, bg2: p.bg2, accent: p.accent, fg: p.fg },
                              true,
                            )
                          }
                        >
                          <span
                            className="studio-preset-dot"
                            style={{ backgroundColor: p.accent }}
                          />
                        </button>
                      </Tooltip>
                    );
                  })}
                </div>
              </FormField>

              <div className="studio-color-grid">
                <ColorWell
                  label="Top BG"
                  value={slot.style.bg}
                  onChange={(v) => patchStyle({ bg: v }, false)}
                />
                <ColorWell
                  label="Bottom"
                  value={slot.style.bg2}
                  onChange={(v) => patchStyle({ bg2: v }, false)}
                />
                <ColorWell
                  label="Accent"
                  value={slot.style.accent}
                  onChange={(v) => patchStyle({ accent: v }, false)}
                />
                <ColorWell
                  label="Text"
                  value={slot.style.fg}
                  onChange={(v) => patchStyle({ fg: v }, false)}
                />
              </div>

              <label className="studio-switch-row">
                <Switch
                  checked={slot.style.border}
                  onCheckedChange={(checked) => patchStyle({ border: checked }, true)}
                />
                <span>Show accent frame border</span>
              </label>

              <FormField label="Custom Image & Animated GIF">
                <div className="studio-upload-bar">
                  <FileUpload
                    accept="image/*"
                    label="Upload PNG / GIF"
                    onFilesChange={(files) => {
                      const f = files[0];
                      if (!f) return;
                      if (f.type === 'image/gif' || f.name.toLowerCase().endsWith('.gif')) {
                        void onUploadIcon(f);
                      } else {
                        setCropFile(f);
                      }
                    }}
                  />
                  {slot.style.image && (
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      leftIcon={<ImageOff size={14} />}
                      onClick={() => patchStyle({ image: '' }, true)}
                    >
                      Remove
                    </Button>
                  )}
                </div>

                {uploadedIcons.length > 0 && (
                  <div className="studio-uploaded-gallery">
                    {uploadedIcons.map((fname) => (
                      <button
                        key={fname}
                        type="button"
                        className={`studio-thumb-btn${slot.style.image === fname ? ' active' : ''}`}
                        title={fname}
                        onClick={() => patchStyle({ image: fname }, true)}
                      >
                        <img src={`/icons/${encodeURIComponent(fname)}`} alt={fname} />
                      </button>
                    ))}
                  </div>
                )}
              </FormField>

              {/* Color Emoji Glyph */}
              <FormField
                label="Color Emoji Icon"
                helperText="Renders crisp Windows color emoji directly on your physical LCD."
              >
                <div className="studio-hotkey-row">
                  <Input
                    value={slot.style.emoji || ''}
                    placeholder="Paste any emoji (e.g. 🚀)"
                    maxLength={8}
                    onChange={(e) =>
                      patchStyle({ emoji: e.target.value, image: '' }, false)
                    }
                  />
                  {slot.style.emoji && (
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      onClick={() => patchStyle({ emoji: '' }, true)}
                    >
                      Clear
                    </Button>
                  )}
                </div>
                <div className="studio-emoji-grid">
                  {QUICK_EMOJIS.map((em) => (
                    <button
                      key={em}
                      type="button"
                      className={`studio-emoji-btn${slot.style.emoji === em && !slot.style.image ? ' active' : ''}`}
                      onClick={() => patchStyle({ emoji: em, image: '', icon: 'none' }, true)}
                    >
                      {em}
                    </button>
                  ))}
                </div>
              </FormField>

              {/* Icon Packs (.sdIconPack) */}
              <FormField
                label={
                  <span className="studio-field-label-split">
                    <Package size={13} />
                    <span>Icon Packs (.sdIconPack)</span>
                    <span className="studio-field-count">{iconPacks.length}</span>
                  </span>
                }
              >
                <div className="studio-pack-controls">
                  {iconPacks.length > 0 && activePack && (
                    <Select.Root
                      value={activePack.id}
                      onValueChange={(val) => {
                        if (val) setSelectedPackId(val);
                      }}
                    >
                      <Select.Trigger className="studio-full-select" aria-label="Select icon pack">
                        <Select.Value>
                          {`${activePack.name} (${activePack.count})`}
                        </Select.Value>
                        <Select.Icon />
                      </Select.Trigger>
                      <Select.Portal>
                        <Select.Positioner sideOffset={8}>
                          <Select.Popup>
                            <Select.List>
                              {iconPacks.map((pk) => (
                                <Select.Item key={pk.id} value={pk.id}>
                                  <Select.ItemText>
                                    {`${pk.name} (${pk.count})`}
                                  </Select.ItemText>
                                  <Select.ItemIndicator />
                                </Select.Item>
                              ))}
                            </Select.List>
                          </Select.Popup>
                        </Select.Positioner>
                      </Select.Portal>
                    </Select.Root>
                  )}

                  <FileUpload
                    accept=".sdIconPack,.zip"
                    label="Import Pack"
                    onFilesChange={(files) => {
                      const f = files[0];
                      if (f) void onImportIconPack(f);
                    }}
                  />
                </div>

                {activePack && (
                  <div className="studio-pack-gallery">
                    {activePack.icons.map((item) => (
                      <button
                        key={item.ref}
                        type="button"
                        className={`studio-thumb-btn${slot.style.image === item.ref ? ' active' : ''}`}
                        title={item.name}
                        onClick={() => patchStyle({ image: item.ref }, true)}
                      >
                        <img src={item.url} alt={item.name} loading="lazy" />
                      </button>
                    ))}
                  </div>
                )}
              </FormField>

              {/* Built-in Vector Icons */}
              <FormField
                label={
                  <span className="studio-field-label-split">
                    <span>Built-in Vector Icons</span>
                    <span className="studio-field-count">{filteredIcons.length}</span>
                  </span>
                }
              >
                <div className="studio-icon-search">
                  <Search size={15} className="studio-icon-search-glyph" />
                  <input
                    type="search"
                    className="studio-search-native"
                    value={iconSearch}
                    placeholder="Filter vector icons…"
                    aria-label="Filter built-in vector icons"
                    onChange={(e) => setIconSearch(e.target.value)}
                  />
                </div>
                <div className="studio-icon-grid" role="radiogroup" aria-label="Built-in vector icons">
                  {filteredIcons.map((ic) => {
                    const isSelected = slot.style.icon === ic && !slot.style.image;
                    return (
                      <button
                        key={ic}
                        type="button"
                        role="radio"
                        aria-checked={isSelected}
                        title={ic}
                        className={`studio-icon-tile${isSelected ? ' active' : ''}`}
                        onClick={() => patchStyle({ icon: ic, image: '', emoji: '' }, true)}
                      >
                        <span
                          className="studio-icon-tile-glyph"
                          style={
                            !isSelected && ic !== 'none' && ic !== 'python'
                              ? { color: slot.style.accent }
                              : undefined
                          }
                        >
                          <BuiltinVectorIcon name={ic} size={20} />
                        </span>
                        <span className="studio-icon-tile-label">
                          {formatIconLabel(ic)}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </FormField>
            </div>
          )}

          {activeTab === 'behavior' && (
            <div className="params-stack">
              {/* 2-State Toggle Section */}
              <Surface tone="subtle" radius="md" padding={14} className="studio-toggle-banner">
                <div className="studio-toggle-banner-row">
                  <div>
                    <Text size="sm" weight="semibold">
                      2-State Toggle Mode
                    </Text>
                    <Text size="xs" tone="muted">
                      Switches tile style &amp; optional secondary action on each press.
                    </Text>
                  </div>
                  <ElasticSwitch
                    aria-label="Enable 2-state toggle"
                    checked={slot.toggle_enabled}
                    onCheckedChange={(checked) =>
                      onUpdateSlot({ ...slot, toggle_enabled: checked }, true)
                    }
                  />
                </div>
              </Surface>

              {slot.toggle_enabled && (
                <div className="params-stack">
                  <div className="studio-field-row">
                    <FormField label="ON Title">
                      <Input
                        value={slot.style_on.title}
                        placeholder="ON"
                        maxLength={96}
                        onChange={(e) => patchStyleOn({ title: e.target.value }, false)}
                      />
                    </FormField>
                    <FormField label="ON Subtitle">
                      <Input
                        value={slot.style_on.subtitle}
                        placeholder="Active"
                        maxLength={96}
                        onChange={(e) => patchStyleOn({ subtitle: e.target.value }, false)}
                      />
                    </FormField>
                  </div>

                  <div className="studio-color-grid">
                    <ColorWell
                      label="ON Top"
                      value={slot.style_on.bg}
                      onChange={(v) => patchStyleOn({ bg: v }, false)}
                    />
                    <ColorWell
                      label="ON Bottom"
                      value={slot.style_on.bg2}
                      onChange={(v) => patchStyleOn({ bg2: v }, false)}
                    />
                    <ColorWell
                      label="ON Accent"
                      value={slot.style_on.accent}
                      onChange={(v) => patchStyleOn({ accent: v }, false)}
                    />
                    <ColorWell
                      label="ON Text"
                      value={slot.style_on.fg}
                      onChange={(v) => patchStyleOn({ fg: v }, false)}
                    />
                  </div>

                  <FormField label="ON Icon">
                    <Select.Root
                      value={slot.style_on.icon || 'none'}
                      onValueChange={(val) => {
                        if (val) patchStyleOn({ icon: val }, true);
                      }}
                    >
                      <Select.Trigger className="studio-full-select" aria-label="ON state icon">
                        <Select.Value>
                          <span className="studio-select-with-icon">
                            <BuiltinVectorIcon name={slot.style_on.icon || 'none'} size={16} />
                            <span>{slot.style_on.icon || 'none'}</span>
                          </span>
                        </Select.Value>
                        <Select.Icon />
                      </Select.Trigger>
                      <Select.Portal>
                        <Select.Positioner sideOffset={8}>
                          <Select.Popup className="studio-select-popup-tall">
                            <Select.List>
                              {builtinIcons.map((ic) => (
                                <Select.Item key={ic} value={ic}>
                                  <Select.ItemText>
                                    <span className="studio-select-with-icon">
                                      <BuiltinVectorIcon name={ic} size={16} />
                                      <span>{ic}</span>
                                    </span>
                                  </Select.ItemText>
                                  <Select.ItemIndicator />
                                </Select.Item>
                              ))}
                            </Select.List>
                          </Select.Popup>
                        </Select.Positioner>
                      </Select.Portal>
                    </Select.Root>
                  </FormField>

                  <FormField
                    label="Secondary Action (when toggling ON)"
                    helperText='Leave as "None" to re-run the primary action on both toggles.'
                  >
                    <Select.Root
                      value={slot.action_on.type}
                      onValueChange={(val) => {
                        if (val) {
                          onUpdateSlot({ ...slot, action_on: { type: val, params: {} } }, true);
                        }
                      }}
                    >
                      <Select.Trigger className="studio-full-select" aria-label="Secondary action type">
                        <Select.Value>
                          <span className="studio-select-with-icon">
                            <ActionTypeIcon type={slot.action_on.type} size={15} />
                            <span>
                              {secondaryActionMeta ? secondaryActionMeta.label : 'None (Display Only)'}
                            </span>
                          </span>
                        </Select.Value>
                        <Select.Icon />
                      </Select.Trigger>
                      <Select.Portal>
                        <Select.Positioner sideOffset={8}>
                          <Select.Popup className="studio-select-popup-tall">
                            <Select.List>
                              {actionTypes.map((a) => (
                                <Select.Item key={a.id} value={a.id}>
                                  <Select.ItemText>
                                    <span className="studio-action-opt">
                                      <span className="studio-select-with-icon">
                                        <ActionTypeIcon type={a.id} size={15} />
                                        <span>{a.label}</span>
                                      </span>
                                      <span className="studio-action-cat">{a.category}</span>
                                    </span>
                                  </Select.ItemText>
                                  <Select.ItemIndicator />
                                </Select.Item>
                              ))}
                            </Select.List>
                          </Select.Popup>
                        </Select.Positioner>
                      </Select.Portal>
                    </Select.Root>
                  </FormField>

                  <ActionParamsEditor
                    action={slot.action_on}
                    pages={pages}
                    profiles={profiles}
                    onChange={(nextActionOn, immediate) =>
                      onUpdateSlot({ ...slot, action_on: nextActionOn }, immediate)
                    }
                  />
                </div>
              )}

              <Divider />

              {/* Long-Press Section */}
              <Surface tone="subtle" radius="md" padding={14} className="studio-toggle-banner">
                <div className="studio-toggle-banner-row">
                  <div>
                    <Text size="sm" weight="semibold">
                      Long-Press Action
                    </Text>
                    <Text size="xs" tone="muted">
                      Hold the physical key to trigger a distinct secondary action.
                    </Text>
                  </div>
                  <ElasticSwitch
                    aria-label="Enable long-press action"
                    checked={Boolean(slot.long_press_enabled)}
                    onCheckedChange={(checked) =>
                      onUpdateSlot({ ...slot, long_press_enabled: checked }, true)
                    }
                  />
                </div>
              </Surface>

              {slot.long_press_enabled && (
                <div className="params-stack">
                  <div className="studio-inline-row-between">
                    <FormField label="Hold Threshold (ms)">
                      <NumberField
                        aria-label="Long press threshold milliseconds"
                        min={250}
                        max={2500}
                        step={50}
                        value={slot.long_press_ms ?? 500}
                        onValueChange={(v) =>
                          onUpdateSlot({ ...slot, long_press_ms: v ?? 500 }, false)
                        }
                      />
                    </FormField>
                    <Button
                      type="button"
                      variant="neutral"
                      size="sm"
                      leftIcon={<Clock size={14} />}
                      style={{ marginTop: 18 }}
                      onClick={() => void onTriggerSlot(true)}
                    >
                      Test Hold
                    </Button>
                  </div>

                  <FormField label="Long-Press Action Type">
                    <Select.Root
                      value={slot.action_long?.type || 'none'}
                      onValueChange={(val) => {
                        if (val) {
                          onUpdateSlot({ ...slot, action_long: { type: val, params: {} } }, true);
                        }
                      }}
                    >
                      <Select.Trigger className="studio-full-select" aria-label="Long-press action type">
                        <Select.Value>
                          <span className="studio-select-with-icon">
                            <ActionTypeIcon type={slot.action_long?.type || 'none'} size={15} />
                            <span>
                              {longActionMeta ? longActionMeta.label : 'None (Display Only)'}
                            </span>
                          </span>
                        </Select.Value>
                        <Select.Icon />
                      </Select.Trigger>
                      <Select.Portal>
                        <Select.Positioner sideOffset={8}>
                          <Select.Popup className="studio-select-popup-tall">
                            <Select.List>
                              {actionTypes.map((a) => (
                                <Select.Item key={a.id} value={a.id}>
                                  <Select.ItemText>
                                    <span className="studio-action-opt">
                                      <span className="studio-select-with-icon">
                                        <ActionTypeIcon type={a.id} size={15} />
                                        <span>{a.label}</span>
                                      </span>
                                      <span className="studio-action-cat">{a.category}</span>
                                    </span>
                                  </Select.ItemText>
                                  <Select.ItemIndicator />
                                </Select.Item>
                              ))}
                            </Select.List>
                          </Select.Popup>
                        </Select.Positioner>
                      </Select.Portal>
                    </Select.Root>
                  </FormField>

                  <ActionParamsEditor
                    action={slot.action_long || { type: 'none', params: {} }}
                    pages={pages}
                    profiles={profiles}
                    onChange={(nextLong, immediate) =>
                      onUpdateSlot({ ...slot, action_long: nextLong }, immediate)
                    }
                  />
                </div>
              )}
            </div>
          )}
        </div>
      </aside>

      <ImageCropDialog
        file={cropFile}
        onCancel={() => setCropFile(null)}
        onConfirm={(finalFile) => {
          setCropFile(null);
          void onUploadIcon(finalFile);
        }}
      />
    </ExpressionScope>
  );
}
