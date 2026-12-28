import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Spinner, Surface, Text, useToast } from '@mercuryui/ui';
import { studioApi } from './api/studioApi';
import { ActionLibraryDrawer } from './components/ActionLibraryDrawer';
import { ActivityConsole } from './components/ActivityConsole';
import { AiStudioDialog } from './components/AiStudioDialog';
import { CompanionView } from './components/CompanionView';
import { HardwareDeck } from './components/HardwareDeck';
import { PagesBar } from './components/PagesBar';
import { ProfileManagerDialog } from './components/ProfileManagerDialog';
import { SettingsDialog, type SettingsTab } from './components/SettingsDialog';
import { SlotInspector } from './components/SlotInspector';
import { CodeEditContext } from './components/PythonCodeEditor';
import { ResizableInspector } from './components/ResizableInspector';
import { BulkEdit } from './components/BulkEdit';
import { LiveDeck, pressLiveKey, type LiveDestination } from './components/LiveDeck';
import { KeyFinder } from './components/KeyFinder';
import { StudioCommandPalette } from './components/StudioCommandPalette';
import { SupportCenter, type SupportView } from './components/SupportCenter';
import { StudioHeader } from './components/StudioHeader';
import {
  COLS,
  QUICK_ACTION_PRESETS,
  ROWS,
  normalizeSlot,
  type ActionPresetCard,
} from './constants/studio';
import { useStudioState } from './hooks/useStudioState';
import type { SlotConfig, StudioConfig } from './types/studio';

function isTypingTarget(el: EventTarget | null): boolean {
  if (!(el instanceof HTMLElement)) return false;
  const tag = el.tagName.toLowerCase();
  return tag === 'input' || tag === 'textarea' || tag === 'select' || el.isContentEditable;
}

export function App() {
  const toastManager = useToast();

  const notify = useCallback(
    (title: string, type: 'accent' | 'danger' | 'neutral' = 'accent') => {
      toastManager.add({
        title,
        type: type === 'neutral' ? undefined : type,
        timeout: 2400,
      });
    },
    [toastManager],
  );

  const {
    state,
    wsStatus,
    failure,
    saves,
    discardFailure,
    activeProfile,
    activePage,
    activeSlots,
    selectedKey,
    locateKey,
    selectKey,
    updateSlot,
    setBrightnessOptimistic,
  } = useStudioState((title, tone) => {
    notify(title, tone === 'danger' ? 'danger' : 'accent');
  });

  const [noticeDismissed, setNoticeDismissed] = useState(false);
  const [supportView, setSupportView] = useState<SupportView>(null);
  const [profilesOpen, setProfilesOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settingsTab, setSettingsTab] = useState<SettingsTab>('general');
  const [bulkTarget, setBulkTarget] = useState<import('./api/studioApi').SlotTarget>();
  useEffect(() => {
    if (bulkTarget && state && (bulkTarget.profile !== state.active_profile_id ||
      bulkTarget.page !== state.active_page_id || String(bulkTarget.folders) !== String(state.folder_path))) {
      setBulkTarget(undefined);
      notify('Deck changed. Reopen Bulk edit on the new page.', 'neutral');
    }
  }, [bulkTarget, state, notify]);

  const [liveOpen, setLiveOpen] = useState<LiveDestination>();
  const openLive = (destination: LiveDestination) => {
    setSettingsOpen(false);
    setLiveOpen(destination);
  };
  const [finderOpen, setFinderOpen] = useState(false);
  const [commandOpen, setCommandOpen] = useState(false);
  const [libraryOpen, setLibraryOpen] = useState(false);
  const [aiStudioOpen, setAiStudioOpen] = useState(false);
  const [companionMode, setCompanionMode] = useState<boolean>(() => {
    if (typeof window === 'undefined') return false;
    return new URLSearchParams(window.location.search).get('companion') === '1';
  });

  // Undo / Redo config history & Cross-Page Slot Clipboard
  const [undoStack, setUndoStack] = useState<StudioConfig[]>([]);
  const [redoStack, setRedoStack] = useState<StudioConfig[]>([]);
  const [clipboardSlot, setClipboardSlot] = useState<SlotConfig | null>(null);
  const undoBusyRef = useRef(false);

  const pushUndoSnapshot = useCallback(() => {
    if (!state?.config) return;
    const snap: StudioConfig = typeof structuredClone === 'function'
      ? structuredClone(state.config)
      : (JSON.parse(JSON.stringify(state.config)) as StudioConfig);
    setUndoStack((prev) => [...prev.slice(-29), snap]);
    setRedoStack([]);
  }, [state]);

  // Read the persisted snapshot after pending folder edits have reached the server.
  const creatorChange = async <T,>(change: () => Promise<T>) => {
    await saves.flush();
    const before = await studioApi.getState();
    const result = await change();
    setUndoStack(prev => [...prev.slice(-29), before.config]);
    setRedoStack([]);
    return result;
  };

  const handleUndo = useCallback(async () => {
    if (!state?.config || undoStack.length === 0 || undoBusyRef.current) return;
    undoBusyRef.current = true;
    const prevSnap = undoStack[undoStack.length - 1];
    const curSnap: StudioConfig = typeof structuredClone === 'function'
      ? structuredClone(state.config)
      : (JSON.parse(JSON.stringify(state.config)) as StudioConfig);
    try {
      await saves.flush();
      await studioApi.importConfig(prevSnap);
      setUndoStack((s) => s.slice(0, -1));
      setRedoStack((s) => [...s.slice(-29), curSnap]);
      notify('Undid change');
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Undo failed', 'danger');
    } finally {
      undoBusyRef.current = false;
    }
  }, [state, undoStack, saves, notify]);

  const handleRedo = useCallback(async () => {
    if (!state?.config || redoStack.length === 0 || undoBusyRef.current) return;
    undoBusyRef.current = true;
    const nextSnap = redoStack[redoStack.length - 1];
    const curSnap: StudioConfig = typeof structuredClone === 'function'
      ? structuredClone(state.config)
      : (JSON.parse(JSON.stringify(state.config)) as StudioConfig);
    try {
      await saves.flush();
      await studioApi.importConfig(nextSnap);
      setRedoStack((s) => s.slice(0, -1));
      setUndoStack((s) => [...s.slice(-29), curSnap]);
      notify('Redid change');
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Redo failed', 'danger');
    } finally {
      undoBusyRef.current = false;
    }
  }, [state, redoStack, saves, notify]);

  const handleCopySlot = useCallback(
    (key: number) => {
      const raw = activeSlots[String(key)];
      if (!raw) {
        notify('Slot is empty', 'neutral');
        return;
      }
      setClipboardSlot(JSON.parse(JSON.stringify(raw)) as SlotConfig);
      notify('Copied slot to clipboard');
    },
    [activeSlots, notify],
  );

  const handlePasteSlot = useCallback(
    async (key: number) => {
      if (!clipboardSlot) return;
      pushUndoSnapshot();
      const copy: SlotConfig = JSON.parse(JSON.stringify(clipboardSlot));
      delete copy.shortcut;
      if (copy.action?.type === 'elgato_plugin') {
        copy.action.params = {
          ...(copy.action.params || {}),
          context_id: `ctx_${Math.random().toString(36).slice(2, 10)}`,
        };
      }
      try {
        await updateSlot(key, copy, true);
        selectKey(key);
        notify('Pasted slot');
      } catch (err) {
        notify(err instanceof Error ? err.message : 'Paste failed', 'danger');
      }
    },
    [clipboardSlot, pushUndoSnapshot, updateSlot, selectKey, notify],
  );

  const handleTriggerKey = useCallback(
    async (key: number, isLong = false) => {
      try {
        await studioApi.triggerSlot(key, isLong);
      } catch (err) {
        notify(err instanceof Error ? err.message : 'Trigger failed', 'danger');
        throw err;
      }
    },
    [notify],
  );

  const handleClearKey = useCallback(
    async (key: number) => {
      pushUndoSnapshot();
      try {
        await studioApi.deleteSlot(key);
        notify('Cleared slot');
      } catch (err) {
        notify(err instanceof Error ? err.message : 'Clear failed', 'danger');
      }
    },
    [pushUndoSnapshot, notify],
  );

  // Global keyboard shortcuts: Ctrl+K, Ctrl+Z/Y, Ctrl+C/V, Arrow deck navigation, Enter, Delete
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (finderOpen || bulkTarget || (e.target instanceof Element && e.target.closest('.workflow-editor'))) return;
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setCommandOpen((o) => !o);
        return;
      }

      if (liveOpen || supportView || companionMode || profilesOpen || settingsOpen || commandOpen || aiStudioOpen || isTypingTarget(e.target)) {
        return;
      }

      if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === 'f') {
        e.preventDefault();
        setFinderOpen(true);
        return;
      }

      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') {
        e.preventDefault();
        if (e.shiftKey) void handleRedo();
        else void handleUndo();
        return;
      }

      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'y') {
        e.preventDefault();
        void handleRedo();
        return;
      }

      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'c') {
        e.preventDefault();
        handleCopySlot(selectedKey);
        return;
      }

      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'v') {
        if (clipboardSlot) {
          e.preventDefault();
          void handlePasteSlot(selectedKey);
        }
        return;
      }

      const row = Math.floor(selectedKey / COLS);
      const col = selectedKey % COLS;

      if (e.key === 'ArrowRight') {
        e.preventDefault();
        selectKey(row * COLS + ((col + 1) % COLS));
      } else if (e.key === 'ArrowLeft') {
        e.preventDefault();
        selectKey(row * COLS + ((col - 1 + COLS) % COLS));
      } else if (e.key === 'ArrowDown') {
        e.preventDefault();
        selectKey(((row + 1) % ROWS) * COLS + col);
      } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        selectKey(((row - 1 + ROWS) % ROWS) * COLS + col);
      } else if (e.key === 'Delete') {
        if (activeSlots[String(selectedKey)]) {
          e.preventDefault();
          void handleClearKey(selectedKey);
        }
      } else if (e.key === 'Enter') {
        e.preventDefault();
        const cur = activeSlots[String(selectedKey)];
        if (cur?.action?.type === 'folder') {
          void studioApi.enterFolder(selectedKey);
        } else {
          void handleTriggerKey(selectedKey, false);
        }
      }
    };

    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [
    liveOpen,
    companionMode,
    supportView,
    profilesOpen,
    settingsOpen,
    bulkTarget,
    finderOpen,
    commandOpen,
    aiStudioOpen,
    selectedKey,
    clipboardSlot,
    activeSlots,
    selectKey,
    handleUndo,
    handleRedo,
    handleCopySlot,
    handlePasteSlot,
    handleClearKey,
    handleTriggerKey,
  ]);

  const codeEditValue = useMemo(
    () => ({
      saves,
      address: JSON.stringify([activeProfile?.id ?? '', activePage?.id ?? '', state?.folder_path ?? [], selectedKey]),
    }),
    [saves, activeProfile?.id, activePage?.id, state?.folder_path, selectedKey],
  );

  if (!state || !activeProfile || !activePage) {
    return (
      <div className="studio-loading-screen">
        <Surface tone="subtle" radius="xl" padding={28} className="studio-loading-card">
          <Spinner size="lg" tone="accent" label="Connecting to AKP153 Studio" />
          <Text size="md" weight="semibold">
            Connecting to AKP153 Studio…
          </Text>
          <Text size="xs" tone="muted">
            Synchronizing hardware state over local WebSocket
          </Text>
        </Surface>
      </div>
    );
  }

  if (companionMode) {
    return (
      <CompanionView
        device={state.device}
        profiles={state.config.profiles}
        activeProfile={activeProfile}
        activePage={activePage}
        activePageIndex={state.active_page_index}
        activeSlots={activeSlots}
        folderBreadcrumbs={state.folder_breadcrumbs || [{ depth: 0, name: activePage.name }]}
        previews={state.previews}
        pressedKeys={state.pressed}
        onSelectProfile={(pid) => void studioApi.activateProfile(pid).catch((e) => notify(e.message, 'danger'))}
        onActivatePage={(idx) => void studioApi.activatePage(idx).catch((e) => notify(e.message, 'danger'))}
        onTriggerKey={(k, isLong) => void handleTriggerKey(k, isLong).catch(() => {})}
        onEnterFolder={(k) => void studioApi.enterFolder(k).catch((e) => notify(e.message, 'danger'))}
        onExitFolder={() => void studioApi.exitFolder().catch((e) => notify(e.message, 'danger'))}
        onToggleSleep={() => void studioApi.toggleSleep().catch((e) => notify(e.message, 'danger'))}
        canExitCompanion={state.meta?.local_admin !== false}
        onExitCompanion={() => {
          setCompanionMode(false);
          const url = new URL(window.location.href);
          url.searchParams.delete('companion');
          url.searchParams.delete('token');
          window.history.replaceState({}, '', url.toString());
        }}
      />
    );
  }

  const handleSwapKeys = async (src: number, dst: number, copy: boolean) => {
    pushUndoSnapshot();
    try {
      await studioApi.swapSlots(src, dst, copy);
      selectKey(dst);
      notify(copy ? 'Duplicated key' : 'Swapped keys');
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Swap failed', 'danger');
    }
  };

  const applyPresetToKey = async (key: number, preset: ActionPresetCard) => {
    pushUndoSnapshot();
    const built = normalizeSlot(preset.slot);
    if (built.action.type === 'elgato_plugin') {
      built.action.params = {
        ...built.action.params,
        context_id: `ctx_${Math.random().toString(36).slice(2, 10)}`,
      };
    }
    try {
      await updateSlot(key, built, true);
      selectKey(key);
      notify(`Applied "${preset.name}"`);
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Apply failed', 'danger');
    }
  };

  const handleDropPreset = (key: number, presetId: string) => {
    if (presetId.startsWith('plugin::')) {
      const parts = presetId.split('::');
      if (parts.length >= 3) {
        const pluginId = parts[1];
        const actionUuid = parts.slice(2).join('::');
        const plugin = (state.plugins_state?.plugins || []).find((p) => p.id === pluginId);
        const act = plugin?.actions.find((a) => a.uuid === actionUuid);
        if (plugin && act) {
          void applyPresetToKey(key, {
            id: presetId,
            category: plugin.category || plugin.name,
            name: act.name,
            description: act.tooltip || plugin.name,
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
          });
          return;
        }
      }
    }
    const preset = QUICK_ACTION_PRESETS.find((p) => p.id === presetId);
    if (preset) void applyPresetToKey(key, preset);
  };

  const handleDuplicateToEmpty = async (src: number) => {
    const total = ROWS * COLS;
    let target = -1;
    for (let k = 0; k < total; k++) {
      if (!activeSlots[String(k)]) {
        target = k;
        break;
      }
    }
    if (target === -1) {
      notify('No empty slot available here', 'danger');
      return;
    }
    await handleSwapKeys(src, target, true);
  };

  const handleUploadIcon = async (file: File) => {
    pushUndoSnapshot();
    try {
      const data = await studioApi.uploadIcon(file);
      const current = normalizeSlot(activeSlots[String(selectedKey)]);
      await updateSlot(
        selectedKey,
        {
          ...current,
          style: { ...current.style, image: data.filename, emoji: '' },
        },
        true,
      );
      notify(`Uploaded ${data.filename}`);
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Upload failed', 'danger');
    }
  };

  const handleImportIconPack = async (file: File) => {
    try {
      const data = await studioApi.importIconPack(file);
      notify(`Imported "${data.pack.name}" (${data.pack.count} icons)`);
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Pack import failed', 'danger');
    }
  };

  const handleUploadBackdrop = async (kind: 'wallpaper' | 'screensaver', file: File) => {
    try {
      const data = await studioApi.uploadIcon(file);
      await studioApi.updateSettings({ [kind]: data.filename });
      notify(kind === 'wallpaper' ? 'Updated deck wallpaper' : 'Updated sleep screensaver');
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Upload failed', 'danger');
    }
  };

  const handleImportConfig = async (file: File) => {
    pushUndoSnapshot();
    try {
      const parsed = JSON.parse(await file.text()) as StudioConfig;
      await studioApi.importConfig(parsed);
      setSettingsOpen(false);
      notify('Imported configuration');
    } catch (err) {
      notify(
        `Import failed: ${err instanceof Error ? err.message : 'Invalid JSON'}`,
        'danger',
      );
    }
  };

  return (
    <div className="studio-shell">
      {(failure || (state.recovery_notice && !noticeDismissed)) && (
        <div role="alert" style={{ position: 'fixed', bottom: 20, left: '50%', transform: 'translateX(-50%)',
          zIndex: 1000, background: '#29222a', color: '#fff', padding: 14, borderRadius: 10,
          display: 'flex', alignItems: 'center', gap: 12, boxShadow: '0 4px 24px #0008' }}>
          {failure ? <>
            Key {failure.edit.key + 1} was not saved. {failure.message}
            <button onClick={() => saves.retry(failure.edit)}>Retry</button>
            <button onClick={() => void discardFailure().catch((e) => notify(e.message, 'danger'))}>Discard</button>
          </> : <>
            {state.recovery_notice}
            <button onClick={() => { setSettingsTab('appearance'); setSettingsOpen(true); setNoticeDismissed(true); }}>Backups</button>
            <button onClick={() => setNoticeDismissed(true)}>Dismiss</button>
          </>}
        </div>
      )}
      {state.meta?.local_admin && (
        <SupportCenter view={supportView} setView={setSupportView} device={state.device}
          templates={state.meta.profile_templates || []} onSettings={tab => {
            setSupportView(null);
            setSettingsTab(tab);
            setSettingsOpen(true);
          }} />
      )}
      <StudioHeader
        onDiagnostics={state.meta?.local_admin ? () => setSupportView('health') : undefined}
        device={state.device}
        wsStatus={wsStatus}
        profiles={state.config.profiles}
        activeProfileId={state.active_profile_id}
        onSelectProfile={(pid) => {
          void studioApi.activateProfile(pid).catch((e) => notify(e.message, 'danger'));
        }}
        onSelectDevice={(serial) => {
          void studioApi
            .selectDevice(serial)
            .then(() => notify(`Selected deck ${serial}`))
            .catch((e) => notify(e.message, 'danger'));
        }}
        onOpenProfiles={() => setProfilesOpen(true)}
        onOpenLibrary={() => setLibraryOpen(true)}
        onOpenAiStudio={() => setAiStudioOpen(true)}
        onBrightnessChange={setBrightnessOptimistic}
        onToggleSleep={() => {
          void studioApi.toggleSleep().catch((e) => notify(e.message, 'danger'));
        }}
        onOpenSettings={() => {
          setSettingsTab('general');
          setSettingsOpen(true);
        }}
        onLiveDeck={state.meta?.local_admin ? () => openLive({ tab: 'inbox' }) : undefined}
        onFindKeys={() => setFinderOpen(true)}
        onOpenCommand={() => setCommandOpen(true)}
        canUndo={undoStack.length > 0}
        canRedo={redoStack.length > 0}
        onUndo={() => void handleUndo()}
        onRedo={() => void handleRedo()}
        onOpenCompanion={() => setCompanionMode(true)}
        onOpenInBrowser={() => {
          void studioApi
            .openInBrowser()
            .then(() => notify('Opened AKP153 Studio in default browser'))
            .catch((e) => notify(e.message, 'danger'));
        }}
      />

      <main className="studio-workspace">
        <section className="studio-stage">
          <PagesBar
            onBulkEdit={() => setBulkTarget({ profile: activeProfile.id, page: activePage.id, folders: state.folder_path })}
            pages={activeProfile.pages}
            activePageIndex={state.active_page_index}
            onActivatePage={(idx) => {
              void studioApi.activatePage(idx).catch((e) => notify(e.message, 'danger'));
            }}
            onAddPage={() => {
              pushUndoSnapshot();
              void studioApi
                .addPage()
                .then(() => notify('Added new page'))
                .catch((e) => notify(e.message, 'danger'));
            }}
            onRenamePage={(idx, name) => {
              pushUndoSnapshot();
              void studioApi
                .renamePage(idx, name)
                .then(() => notify(`Renamed page to "${name}"`))
                .catch((e) => notify(e.message, 'danger'));
            }}
            onDeletePage={(idx) => {
              pushUndoSnapshot();
              void studioApi
                .deletePage(idx)
                .then(() => notify('Deleted page'))
                .catch((e) => notify(e.message, 'danger'));
            }}
          />

          {state.live_display ? <div className="live-stage">
            <button type="button" onClick={() => openLive({ tab: 'inbox' })}>Live Deck · Open inbox</button>
            <div className="live-grid">{Array.from({ length: 18 }, (_, key) =>
              key >= 12 && key <= 16 ? (
                <button key={key} type="button" aria-label={'Live key ' + (key + 1)}
                  onClick={() => pressLiveKey(state.live_display!, key).catch(e => notify(e.message, 'danger'))}>
                  <img alt="" src={state.previews[String(key)] || undefined} />
                </button>
              ) : (
                <div key={key} className="live-tile">
                  <img alt="" src={state.previews[String(key)] || undefined} />
                </div>
              ))}</div>
          </div> : <HardwareDeck
            profile={activeProfile}
            page={activePage}
            activeSlots={activeSlots}
            folderBreadcrumbs={state.folder_breadcrumbs || [{ depth: 0, name: activePage.name }]}
            previews={state.previews}
            pressedKeys={state.pressed}
            selectedKey={selectedKey}
            asleep={state.device.asleep}
            onSelectKey={selectKey}
            onTriggerKey={(k, isLong) => void handleTriggerKey(k, isLong)}
            onEnterFolder={(k) => {
              void studioApi.enterFolder(k).catch((e) => notify(e.message, 'danger'));
            }}
            onExitFolder={() => {
              void studioApi.exitFolder().catch((e) => notify(e.message, 'danger'));
            }}
            onFolderDepth={(d) => {
              void studioApi.setFolderDepth(d).catch((e) => notify(e.message, 'danger'));
            }}
            onSwapKeys={(src, dst, copy) => void handleSwapKeys(src, dst, copy)}
            onDropPreset={handleDropPreset}
            onClearKey={(k) => void handleClearKey(k)}
            onDuplicateToEmpty={(src) => void handleDuplicateToEmpty(src)}
            hasClipboard={clipboardSlot !== null}
            onCopySlot={handleCopySlot}
            onPasteSlot={(k) => void handlePasteSlot(k)}
          />}

          <ActivityConsole
            logs={state.logs}
            onClear={() => {
              void studioApi.clearLogs().catch((e) => notify(e.message, 'danger'));
            }}
          />
        </section>

        <CodeEditContext.Provider value={codeEditValue}>
          <ResizableInspector>
            <SlotInspector
              nativeShortcuts={state.meta?.native_shortcuts}
              selectedKey={selectedKey}
              rawSlot={activeSlots[String(selectedKey)]}
              previewSrc={state.previews[String(selectedKey)] || ''}
              actionTypes={state.meta?.action_types || []}
              builtinIcons={state.meta?.builtin_icons || []}
              uploadedIcons={state.icons || []}
              iconPacks={state.icon_packs || []}
              installedPlugins={state.plugins_state?.plugins || []}
              pages={activeProfile.pages}
              profiles={state.config.profiles}
              onOpenPluginManager={() => {
                setSettingsTab('plugins');
                setSettingsOpen(true);
              }}
              onUpdateSlot={(next, imm) => {
                if (imm) pushUndoSnapshot();
                void updateSlot(selectedKey, next, imm).catch((e) => notify(e.message, 'danger'));
              }}
              onTriggerSlot={(isLong) => handleTriggerKey(selectedKey, isLong)}
              onEnterFolder={() => {
                void studioApi.enterFolder(selectedKey).catch((e) => notify(e.message, 'danger'));
              }}
              onClearSlot={() => void handleClearKey(selectedKey)}
              onUploadIcon={handleUploadIcon}
              onImportIconPack={handleImportIconPack}
            />
          </ResizableInspector>
        </CodeEditContext.Provider>
      </main>

      <ActionLibraryDrawer
        open={libraryOpen}
        onOpenChange={setLibraryOpen}
        installedPlugins={state.plugins_state?.plugins || []}
        onOpenPluginManager={() => {
          setSettingsTab('plugins');
          setSettingsOpen(true);
        }}
        onApplyToSelected={(preset) => void applyPresetToKey(selectedKey, preset)}
      />

      <AiStudioDialog
        key={JSON.stringify([activeProfile.id, activePage.id, state.folder_path, selectedKey])}
        slot={activeSlots[String(selectedKey)]}
        onAddWidget={async widget => {
          const slot = activeSlots[String(selectedKey)] ?? normalizeSlot();
          const widgets = slot.widgets ?? [];
          if (widgets.some(item => item.id === widget.id)) throw new Error('This widget is already on the key.');
          if (widgets.length >= 8) throw new Error('Remove a widget first. Each key supports eight.');
          pushUndoSnapshot();
          await updateSlot(selectedKey, { ...slot, widgets: [...widgets, widget] }, true);
        }}
        open={aiStudioOpen}
        onOpenChange={setAiStudioOpen}
        selectedKey={selectedKey}
        llmConfigured={Boolean(
          state.config.llm?.base_url &&
            state.config.llm?.model &&
            (state.config.llm.api_key ||
              state.config.llm.base_url.includes('localhost') ||
              state.config.llm.base_url.includes('127.0.0.1')),
        )}
        onBeforeMutate={pushUndoSnapshot}
        onOpenSettings={() => {
          setSettingsTab('ai');
          setSettingsOpen(true);
        }}
        onNotify={(msg, tone) => notify(msg, tone)}
      />

      <ProfileManagerDialog
        variables={state.variables || {}}
        open={profilesOpen}
        onOpenChange={setProfilesOpen}
        profiles={state.config.profiles}
        templates={state.meta?.profile_templates || []}
        activeProfileId={state.active_profile_id}
        onCreateProfile={async (name, appMatch) => {
          pushUndoSnapshot();
          await studioApi.createProfile(name, appMatch);
          notify(`Created profile "${name}"`);
        }}
        onCreateFromTemplate={async (templateId) => {
          pushUndoSnapshot();
          await studioApi.createProfileTemplate(templateId);
          setProfilesOpen(false);
          notify('Created profile from template');
        }}
        onUpdateProfile={async (pid, patch) => {
          await studioApi.updateProfile(pid, patch);
          notify('Updated profile');
        }}
        onDuplicateProfile={async pid => {
          const copy = await creatorChange(() => studioApi.duplicateProfile(pid));
          notify(`Created ${copy.name} without auto-switch rules or shortcuts`);
        }}
        onDeleteProfile={async (pid) => {
          pushUndoSnapshot();
          await studioApi.deleteProfile(pid);
          notify('Profile deleted');
        }}
        onActivateProfile={async (pid) => {
          await studioApi.activateProfile(pid);
        }}
      />

      <SettingsDialog
        onLiveGuide={() => openLive({ tab: 'guide' })}
        onLiveLab={lab => openLive({ tab: 'lab', lab })}
        onLiveCanvas={() => openLive({ tab: 'canvas' })}
        onDiagnostics={state.meta?.local_admin ? () => {
          setSettingsOpen(false);
          setSupportView('health');
        } : undefined}
        open={settingsOpen}
        onOpenChange={setSettingsOpen}
        initialTab={settingsTab}
        config={state.config}
        startWithWindows={Boolean(state.start_with_windows)}
        obsTally={state.obs_tally}
        pluginsState={state.plugins_state}
        onNotify={notify}
        onOpenCompanion={() => setCompanionMode(true)}
        onUpdateSettings={(patch) => {
          void studioApi.updateSettings(patch).catch((e) => notify(e.message, 'danger'));
        }}
        onUploadBackdrop={handleUploadBackdrop}
        onImportConfig={handleImportConfig}
      />

      {bulkTarget && <BulkEdit
        slots={activeSlots}
        title={[activeProfile.name, activePage.name, ...(state.folder_breadcrumbs || []).slice(1).map(c => c.name)].join(' / ')}
        close={() => setBulkTarget(undefined)}
        apply={async (keys, style, source) => {
          await creatorChange(() => studioApi.bulkEdit(bulkTarget, keys, style, source));
          notify(`Updated ${keys.length} keys`);
        }} />}
      {liveOpen && <LiveDeck initial={liveOpen} close={() => setLiveOpen(undefined)} openSettings={() => {
        setLiveOpen(undefined);
        setSettingsTab('live-deck');
        setSettingsOpen(true);
      }} />}
      {finderOpen && <KeyFinder profiles={state.config.profiles} active={activeProfile.id}
        actions={state.meta?.action_types || []} locate={locateKey} close={() => setFinderOpen(false)} />}
      <StudioCommandPalette
        onFindKeys={() => { setCommandOpen(false); setFinderOpen(true); }}
        open={commandOpen}
        onOpenChange={setCommandOpen}
        profiles={state.config.profiles}
        pages={activeProfile.pages}
        selectedKey={selectedKey}
        device={state.device}
        onSelectProfile={(pid) => void studioApi.activateProfile(pid)}
        onActivatePage={(idx) => void studioApi.activatePage(idx)}
        onAddPage={() => void studioApi.addPage().then(() => notify('Added new page'))}
        onToggleSleep={() => void studioApi.toggleSleep()}
        onTriggerSelected={() => void handleTriggerKey(selectedKey)}
        onClearLogs={() => void studioApi.clearLogs()}
        onOpenProfiles={() => setProfilesOpen(true)}
        onOpenSettings={() => {
          setSettingsTab('general');
          setSettingsOpen(true);
        }}
      />
    </div>
  );
}
