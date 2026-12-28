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
    setBootstrap(null);
    setBootError('');
    if (!plugin.id || !actionDef?.uuid || !contextId) return;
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
    // Re-bootstrap only when context/action/plugin/slot/reload changes (not on every setting keystroke)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [plugin.id, actionDef?.uuid, contextId, slotKey, reloadSeq]);

  useEffect(() => {
    const onMessage = (ev: MessageEvent) => {
      if (ev.source !== iframeRef.current?.contentWindow) return;
      const msg = ev.data as { type?: string; height?: number } | null;
      if (msg?.type === 'akp153-pi-height' && typeof msg.height === 'number' && Number.isFinite(msg.height)) {
        setFrameHeight(Math.max(180, Math.min(720, Math.round(msg.height) + 12)));
      }
    };
    window.addEventListener('message', onMessage);
    return () => window.removeEventListener('message', onMessage);
  }, []);

  const connectIframeSocket = useCallback(() => {
    const iframe = iframeRef.current;
    if (!iframe?.contentWindow || !bootstrap || !bootstrap.port) return;
    const args = [
      String(bootstrap.port),
      bootstrap.uuid,
      bootstrap.register_event,
      JSON.stringify(bootstrap.info),
      JSON.stringify(bootstrap.action_info),
    ];
    // Sandboxed iframe has an opaque origin; use the server-injected postMessage bridge.
    iframe.contentWindow.postMessage({ type: 'akp153-pi-connect', args }, '*');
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
            sandbox="allow-scripts allow-forms"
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
