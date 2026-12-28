import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { SlotSaves, type Failure } from './slotSaves';
import { type SlotTarget, getCompanionToken, registerEditFlush, studioApi } from '../api/studioApi';
import type {
  DeckPage,
  DeckProfile,
  DeviceStatus,
  LogEntry,
  SlotConfig,
  StudioState,
  WsStatus,
} from '../types/studio';

interface WsMessage {
  type: 'init' | 'live_display' | 'state' | 'previews' | 'device' | 'key_event' | 'log' | 'obs_tally' | 'plugins' | 'toast';
  payload: unknown;
}

export function useStudioState(onRemoteToast?: (title: string, tone?: string) => void) {
  const [state, setState] = useState<StudioState | null>(null);
  const [wsStatus, setWsStatus] = useState<WsStatus>('reconnecting');
  const [selectedKey, setSelectedKey] = useState<number>(0);

  const [failure, setFailure] = useState<Failure>();
  const [saves] = useState(() => new SlotSaves(
    ({ key, slot, target }) => studioApi.putSlot(key, slot, target), setFailure,
  ));
  const brightnessTimerRef = useRef<number | null>(null);

  const toastCbRef = useRef(onRemoteToast);
  toastCbRef.current = onRemoteToast;

  useEffect(() => {
    const unregister = registerEditFlush(() => saves.flush());
    const warn = (event: BeforeUnloadEvent) => {
      if (!saves.dirty) return;
      void saves.flush().catch(() => {});
      event.preventDefault();
      event.returnValue = true;
    };
    window.addEventListener('beforeunload', warn);
    let ws: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let disposed = false;

    const connect = () => {
      if (disposed) return;
      const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const token = getCompanionToken();
      const qs = token ? `?token=${encodeURIComponent(token)}` : '';
      ws = new WebSocket(`${proto}//${window.location.host}/ws${qs}`);

      ws.onopen = () => {
        if (!disposed) setWsStatus('online');
      };

      ws.onmessage = (ev) => {
        if (disposed) return;
        let msg: WsMessage;
        try {
          msg = JSON.parse(ev.data) as WsMessage;
        } catch {
          return;
        }

        if (msg.type === 'init') {
          setState(msg.payload as StudioState);
        } else if (msg.type === 'state') {
          const next = msg.payload as Omit<StudioState, 'meta'>;
          setState((prev) => {
            if (!prev) return prev;
            const merged: StudioState = { ...next, meta: prev.meta };
            const sameTarget =
              prev.active_profile_id === next.active_profile_id &&
              prev.active_page_id === next.active_page_id &&
              String(prev.folder_path) === String(next.folder_path);
            if (sameTarget && prev.active_slots) {
              const target: SlotTarget = {
                profile: next.active_profile_id,
                page: next.active_page_id,
                folders: next.folder_path,
              };
              const nextActive = { ...(next.active_slots ?? {}) };
              let preserved = false;
              for (const kStr of Object.keys(prev.active_slots)) {
                const k = Number(kStr);
                if (Number.isInteger(k) && saves.hasPendingFor(target, k)) {
                  nextActive[kStr] = prev.active_slots[kStr];
                  preserved = true;
                }
              }
              if (preserved) {
                merged.active_slots = nextActive;
              }
            }
            return merged;
          });
        } else if (msg.type === 'live_display') {
          setState(prev => prev ? { ...prev, live_display: msg.payload as string | null } : prev);
        } else if (msg.type === 'previews') {
          const map = msg.payload as Record<string, string>;
          setState((prev) =>
            prev
              ? { ...prev, previews: { ...prev.previews, ...map } }
              : prev,
          );
        } else if (msg.type === 'device') {
          const dev = msg.payload as DeviceStatus;
          setState((prev) => (prev ? { ...prev, device: dev } : prev));
        } else if (msg.type === 'key_event') {
          const { key, pressed } = msg.payload as { key: number; pressed: boolean };
          setState((prev) => {
            if (!prev) return prev;
            const set = new Set(prev.pressed || []);
            if (pressed) set.add(key);
            else set.delete(key);
            return { ...prev, pressed: Array.from(set).sort((a, b) => a - b) };
          });
        } else if (msg.type === 'log') {
          const entry = msg.payload as LogEntry;
          setState((prev) =>
            prev ? { ...prev, logs: [...prev.logs.slice(-149), entry] } : prev,
          );
        } else if (msg.type === 'obs_tally') {
          const tally = msg.payload as StudioState['obs_tally'];
          setState((prev) => (prev ? { ...prev, obs_tally: tally } : prev));
        } else if (msg.type === 'plugins') {
          const ps = msg.payload as StudioState['plugins_state'];
          setState((prev) => (prev ? { ...prev, plugins_state: ps } : prev));
        } else if (msg.type === 'toast') {
          const t = msg.payload as { title: string; tone?: string };
          toastCbRef.current?.(t.title, t.tone);
        }
      };

      ws.onerror = () => {
        if (!disposed) setWsStatus('reconnecting');
      };

      ws.onclose = () => {
        if (disposed) return;
        setWsStatus('reconnecting');
        reconnectTimer = window.setTimeout(connect, 1500);
      };
    };

    connect();

    return () => {
      disposed = true;
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
      unregister();
      window.removeEventListener('beforeunload', warn);
      if (brightnessTimerRef.current !== null) window.clearTimeout(brightnessTimerRef.current);
      ws?.close();
    };
  }, [saves]);

  const activeProfile: DeckProfile | null = useMemo(() => {
    if (!state) return null;
    return (
      state.config.profiles.find((p) => p.id === state.active_profile_id) ||
      state.config.profiles[0] ||
      null
    );
  }, [state]);

  const activePage: DeckPage | null = useMemo(() => {
    if (!state || !activeProfile) return null;
    return activeProfile.pages[state.active_page_index] || activeProfile.pages[0] || null;
  }, [state, activeProfile]);

  const activeSlots: Record<string, SlotConfig> = useMemo(() => {
    if (!state) return {};
    return state.active_slots ?? activePage?.slots ?? {};
  }, [state, activePage]);

  const selectKey = useCallback((key: number) => {
    void saves.flush().catch(() => {});
    setSelectedKey(key);
  }, [saves]);

  const updateSlot = useCallback(
    (key: number, nextSlot: SlotConfig, immediate = false) => {
      if (!state) return Promise.reject(new Error('Studio is still connecting'));
      const target = {
        profile: state.active_profile_id,
        page: state.active_page_id,
        folders: state.folder_path,
      };
      // Optimistically update active_slots so inputs never lag while typing (works inside folders too!)
      setState((prev) => {
        if (!prev || prev.active_profile_id !== target.profile || prev.active_page_id !== target.page
            || String(prev.folder_path) !== String(target.folders)) return prev;
        const nextActive = {
          ...(prev.active_slots ?? {}),
          [String(key)]: nextSlot,
        };
        const inFolder = (prev.folder_breadcrumbs?.length ?? 1) > 1;
        if (inFolder) {
          return { ...prev, active_slots: nextActive };
        }
        const profiles = prev.config.profiles.map((prof) => {
          if (prof.id !== prev.active_profile_id) return prof;
          const pages = prof.pages.map((pg, idx) => {
            if (idx !== prev.active_page_index) return pg;
            return { ...pg, slots: nextActive };
          });
          return { ...prof, pages };
        });
        return {
          ...prev,
          active_slots: nextActive,
          config: { ...prev.config, profiles },
        };
      });

      const snapshot: SlotConfig = typeof structuredClone === 'function'
        ? structuredClone(nextSlot)
        : (JSON.parse(JSON.stringify(nextSlot)) as SlotConfig);
      return saves.schedule({ key, slot: snapshot, target }, immediate).then(() => ({ ok: true }));
    },
    [saves, state],
  );

  const setBrightnessOptimistic = useCallback((value: number) => {
    const clamped = Math.max(0, Math.min(100, Math.round(value)));
    setState((prev) =>
      prev
        ? {
            ...prev,
            device: { ...prev.device, brightness: clamped },
            config: { ...prev.config, brightness: clamped },
          }
        : prev,
    );
    if (brightnessTimerRef.current !== null) {
      window.clearTimeout(brightnessTimerRef.current);
    }
    brightnessTimerRef.current = window.setTimeout(() => {
      brightnessTimerRef.current = null;
      void studioApi.setBrightness(clamped).catch((e) => toastCbRef.current?.(e.message, 'danger'));
    }, 60);
  }, []);

  return {
    state,
    wsStatus,
    failure,
    saves,
    discardFailure: async () => {
      if (!failure) return;
      const snapshot = await studioApi.getState();
      saves.discard(failure.edit);
      if (!saves.dirty) setState(snapshot);
    },
    activeProfile,
    activePage,
    activeSlots,
    selectedKey,
    locateKey: async (target: SlotTarget, key: number) => {
      const next = await studioApi.locateSlot(target, key);
      setState(next);
      if (next.active_profile_id !== target.profile || next.active_page_id !== target.page ||
          next.folder_path.join('/') !== target.folders.join('/') || !next.active_slots?.[String(key)]) {
        throw new Error('Deck changed. Search again.');
      }
      setSelectedKey(key);
    },
    selectKey,
    updateSlot,
    setBrightnessOptimistic,
  };
}
