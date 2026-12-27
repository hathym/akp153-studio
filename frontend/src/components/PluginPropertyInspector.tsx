import { useCallback, useEffect, useRef, useState } from 'react';
import { Braces, ExternalLink, RefreshCw } from 'lucide-react';
import { Badge, Button, Surface, Text, Textarea } from '@mercuryui/ui';
import { studioApi } from '../api/studioApi';
import type { InstalledPlugin, PluginActionDef, PluginPiBootstrap } from '../types/studio';

interface PluginPropertyInspectorProps {
  plugin: InstalledPlugin;
  actionDef?: PluginActionDef;
  contextId: string;
  slotKey: number;
  settings: Record<string, unknown>;
  onUpdateSettings: (nextSettings: Record<string, unknown>) => void;
  onOpenPluginManager?: () => void;
}

type ConnectSocketFn = (
  inPort: string | number,
  inUUID: string,
  inRegisterEvent: string,
  inInfo: string,
  inActionInfo: string,
) => void;

interface ElgatoPiWindow extends Window {
  connectOpenActionSocket?: ConnectSocketFn;
  connectElgatoStreamDeckSocket?: ConnectSocketFn;
}

export function PluginPropertyInspector({
  plugin,
  actionDef,
  contextId,
  slotKey,
  settings,
  onUpdateSettings,
  onOpenPluginManager,
}: PluginPropertyInspectorProps) {
  const piPath = actionDef?.property_inspector_path || '';
  const [bootstrap, setBootstrap] = useState<PluginPiBootstrap | null>(null);
  const [bootError, setBootError] = useState('');
  const [reloadSeq, setReloadSeq] = useState(0);
  const [showJson, setShowJson] = useState(!piPath);
  const [jsonDraft, setJsonDraft] = useState(() => JSON.stringify(settings || {}, null, 2));
  const [jsonError, setJsonError] = useState('');
  const [frameHeight, setFrameHeight] = useState(260);

  const iframeRef = useRef<HTMLIFrameElement | null>(null);
  const resizeObsRef = useRef<ResizeObserver | null>(null);

  useEffect(() => {
    setJsonDraft(JSON.stringify(settings || {}, null, 2));
  }, [settings, contextId]);

  useEffect(() => {
    if (!piPath) {
      setShowJson(true);
    } else {
      setShowJson(false);
    }
  }, [piPath, actionDef?.uuid, plugin.id]);

  useEffect(() => {
    let cancelled = false;
    if (!plugin.id || !actionDef?.uuid || !contextId) return;
    setBootError('');
    studioApi
      .getPluginPiBootstrap(plugin.id, {
        action_uuid: actionDef.uuid,
        context_id: contextId,
        slot_key: slotKey,
        settings: settings || {},
      })
      .then((res) => {
        if (!cancelled) setBootstrap(res);
      })
      .catch((err) => {
        if (!cancelled) {
          setBootError(err instanceof Error ? err.message : 'Failed to initialize Property Inspector');
        }
      });
    return () => {
      cancelled = true;
    };
    // Re-bootstrap only when context/action/plugin/reload changes (not on every setting keystroke)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [plugin.id, actionDef?.uuid, contextId, reloadSeq]);

  useEffect(() => {
    return () => {
      resizeObsRef.current?.disconnect();
    };
  }, []);

  const connectIframeSocket = useCallback(() => {
    const iframe = iframeRef.current;
    if (!iframe || !bootstrap || !bootstrap.port) return;
    try {
      const win = iframe.contentWindow as ElgatoPiWindow | null;
      if (!win) return;

      const infoStr = JSON.stringify(bootstrap.info);
      const actionInfoStr = JSON.stringify(bootstrap.action_info);

      // OpenAction PIs expose `connectOpenActionSocket`; Elgato PIs expose `connectElgatoStreamDeckSocket`.
      const invoke = (attempt = 0) => {
        const fn =
          typeof win.connectOpenActionSocket === 'function'
            ? win.connectOpenActionSocket
            : typeof win.connectElgatoStreamDeckSocket === 'function'
              ? win.connectElgatoStreamDeckSocket
              : null;
        if (fn) {
          fn(
            String(bootstrap.port),
            bootstrap.uuid,
            bootstrap.register_event,
            infoStr,
            actionInfoStr,
          );
        } else if (attempt < 15) {
          window.setTimeout(() => invoke(attempt + 1), 80);
        }
      };
      invoke(0);

      // Observe document height so PI expands cleanly inside inspector
      resizeObsRef.current?.disconnect();
      const doc = iframe.contentDocument;
      if (doc?.body && typeof ResizeObserver !== 'undefined') {
        const updateHeight = () => {
          const h = Math.max(180, Math.min(720, doc.documentElement.scrollHeight || doc.body.scrollHeight || 260));
          setFrameHeight(h + 12);
        };
        updateHeight();
        const obs = new ResizeObserver(updateHeight);
        obs.observe(doc.body);
        resizeObsRef.current = obs;
      }
    } catch {
      // Ignore cross-frame access errors
    }
  }, [bootstrap]);

  const handleApplyJson = () => {
    try {
      const parsed = JSON.parse(jsonDraft);
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
        setJsonError('Settings must be a JSON object');
        return;
      }
      setJsonError('');
      onUpdateSettings(parsed as Record<string, unknown>);
    } catch (err) {
      setJsonError(err instanceof Error ? err.message : 'Invalid JSON');
    }
  };

  const statusTone =
    plugin.connected || plugin.status === 'running'
      ? 'success'
      : plugin.status === 'crashed' || plugin.status === 'error'
        ? 'danger'
        : 'neutral';

  const piUrl = piPath
    ? `/plugins/${encodeURIComponent(plugin.id)}/${piPath.split('/').map(encodeURIComponent).join('/')}?_r=${reloadSeq}`
    : '';

  return (
    <Surface tone="subtle" radius="md" padding={12} className="params-stack">
      <div className="studio-inline-row-between" style={{ gap: 8, flexWrap: 'wrap' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <Text size="xs" weight="semibold" tone="muted">
            PROPERTY INSPECTOR
          </Text>
          <Badge size="sm" tone={statusTone}>
            {plugin.connected ? 'Connected' : plugin.status}
          </Badge>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          {piPath && (
            <Button
              type="button"
              size="sm"
              variant="ghost"
              leftIcon={<RefreshCw size={12} />}
              onClick={() => setReloadSeq((n) => n + 1)}
            >
              Reload
            </Button>
          )}
          <Button
            type="button"
            size="sm"
            variant={showJson ? 'accent' : 'ghost'}
            leftIcon={<Braces size={12} />}
            onClick={() => setShowJson((v) => !v)}
          >
            JSON
          </Button>
          {onOpenPluginManager && (
            <Button
              type="button"
              size="sm"
              variant="ghost"
              leftIcon={<ExternalLink size={12} />}
              onClick={onOpenPluginManager}
            >
              Manage
            </Button>
          )}
        </div>
      </div>

      {plugin.last_error && (
        <Text size="xs" style={{ color: '#f87171' }}>
          {plugin.last_error}
        </Text>
      )}
      {bootError && (
        <Text size="xs" style={{ color: '#f87171' }}>
          {bootError}
        </Text>
      )}

      {!showJson && piUrl && bootstrap ? (
        <div className="studio-pi-frame-wrap">
          <iframe
            key={`${plugin.id}:${actionDef?.uuid}:${contextId}:${reloadSeq}`}
            ref={iframeRef}
            title={`${plugin.name} Property Inspector`}
            src={piUrl}
            className="studio-pi-iframe"
            style={{ height: frameHeight }}
            onLoad={connectIframeSocket}
          />
        </div>
      ) : (
        <div className="params-stack">
          {!piPath && (
            <Text size="xs" tone="muted">
              This plugin action does not include an HTML Property Inspector. Edit raw action settings JSON below.
            </Text>
          )}
          <Textarea
            rows={6}
            value={jsonDraft}
            onChange={(e) => setJsonDraft(e.target.value)}
            style={{ fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace', fontSize: 12 }}
          />
          {jsonError && (
            <Text size="xs" style={{ color: '#f87171' }}>
              {jsonError}
            </Text>
          )}
          <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
            <Button type="button" size="sm" variant="accent" onClick={handleApplyJson}>
              Apply Settings JSON
            </Button>
          </div>
        </div>
      )}
    </Surface>
  );
}
