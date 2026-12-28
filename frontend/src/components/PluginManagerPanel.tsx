import { useMemo, useState } from 'react';
import {
  AlertTriangle,
  Download,
  ExternalLink,
  FolderSearch,
  Puzzle,
  RefreshCw,
  RotateCcw,
  ScrollText,
  Search,
  Store,
  Trash2,
} from 'lucide-react';
import { Badge, Button, FileUpload, Surface, Switch, Text } from '@mercuryui/ui';
import { studioApi } from '../api/studioApi';
import type {
  ExternalPluginCandidate,
  InstalledPlugin,
  OpenActionCatalogItem,
  PluginLogEntry,
  PluginsState,
} from '../types/studio';

interface PluginManagerPanelProps {
  pluginsState?: PluginsState;
  onNotify?: (message: string, tone?: 'accent' | 'danger' | 'neutral') => void;
}

export function PluginManagerPanel({ pluginsState, onNotify }: PluginManagerPanelProps) {
  const plugins = pluginsState?.plugins || [];
  const runtime = pluginsState?.runtime;

  type Update = Awaited<ReturnType<typeof studioApi.checkPluginUpdate>>;
  const [checks, setChecks] = useState<Record<string, Update | string>>({});
  const [updating, setUpdating] = useState('');

  const handleUpdate = async (plugin: InstalledPlugin, digest?: string) => {
    const id = plugin.id;
    setUpdating(id);
    try {
      if (digest) {
        const updated = await studioApi.applyPluginUpdate(id, digest);
        setChecks(prev => ({ ...prev, [id]: `Updated to v${updated.latest}.` }));
        notify(`Updated ${plugin.name} to v${updated.latest}`);
      } else {
        const result = await studioApi.checkPluginUpdate(id);
        setChecks(prev => ({ ...prev, [id]: result }));
      }
    } catch (err) {
      setChecks(prev => ({ ...prev, [id]: err instanceof Error ? err.message : 'Update failed' }));
    } finally { setUpdating(''); }
  };

  const updateControls = (plugin: InstalledPlugin) => {
    const result = checks[plugin.id];
    const current = typeof result === 'object' && result.current === plugin.version ? result : null;
    return <div className="params-stack">
      <div className="studio-inline-row-between">
        <Text size="xs" tone="muted">
          {typeof result === 'string' ? result : current
            ? current.available ? `v${current.current} to v${current.latest} / ${current.author || current.source}`
              : `No newer release. Catalog version ${current.latest}.`
            : 'Check downloads an OpenAction archive to compare versions.'}
        </Text>
        <Button size="sm" variant="neutral" disabled={!!updating || !!busyId}
          onClick={() => void handleUpdate(plugin)}>
          {updating === plugin.id ? 'Working...' : 'Check for update'}
        </Button>
      </div>
      {current?.available && <>
        <Text size="xs" tone="muted">Source: {current.source}. Only update plugins you trust. This replaces plugin files and restarts a running plugin. Studio settings are retained.</Text>
        <div className="studio-field-row">
          <Button size="sm" variant="accent" disabled={!!updating || !!busyId}
            onClick={() => void handleUpdate(plugin, current.digest)}>Install v{current.latest}</Button>
          <Button size="sm" variant="ghost" disabled={!!updating}
            onClick={() => setChecks(prev => ({ ...prev, [plugin.id]: '' }))}>Dismiss</Button>
        </div>
      </>}
    </div>;
  };

  const [importing, setImporting] = useState(false);
  const [scanning, setScanning] = useState(false);
  const [externalCandidates, setExternalCandidates] = useState<ExternalPluginCandidate[] | null>(null);
  const [busyId, setBusyId] = useState<string>('');
  const [logsPluginId, setLogsPluginId] = useState<string>('');
  const [logs, setLogs] = useState<PluginLogEntry[]>([]);
  const [loadingLogs, setLoadingLogs] = useState(false);

  // OpenAction Marketplace catalog browser
  const [catalogOpen, setCatalogOpen] = useState(false);
  const [catalogLoading, setCatalogLoading] = useState(false);
  const [catalogItems, setCatalogItems] = useState<OpenActionCatalogItem[]>([]);
  const [catalogQuery, setCatalogQuery] = useState('');
  const [installingCatalogId, setInstallingCatalogId] = useState('');

  const installedIds = useMemo(() => {
    const s = new Set<string>();
    for (const p of plugins) {
      s.add(p.id);
      s.add(p.uuid);
    }
    return s;
  }, [plugins]);

  const filteredCatalog = useMemo(() => {
    const q = catalogQuery.trim().toLowerCase();
    const list = q
      ? catalogItems.filter(
          (item) =>
            item.name.toLowerCase().includes(q) ||
            item.author.toLowerCase().includes(q) ||
            item.description.toLowerCase().includes(q) ||
            item.id.toLowerCase().includes(q),
        )
      : catalogItems;
    return list.slice(0, 60);
  }, [catalogItems, catalogQuery]);

  const handleLoadCatalog = async (refresh = false) => {
    setCatalogOpen(true);
    if (!refresh && catalogItems.length > 0) return;
    setCatalogLoading(true);
    try {
      const res = await studioApi.getOpenActionCatalog('', refresh);
      setCatalogItems(res.plugins || []);
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to fetch OpenAction catalog', 'danger');
    } finally {
      setCatalogLoading(false);
    }
  };

  const handleInstallCatalogPlugin = async (item: OpenActionCatalogItem) => {
    setInstallingCatalogId(item.id);
    try {
      const res = await studioApi.installOpenActionPlugin(item.id);
      notify(`Installed "${res.plugin.name}" v${res.plugin.version}`);
    } catch (err) {
      notify(err instanceof Error ? err.message : `Failed to install ${item.name}`, 'danger');
    } finally {
      setInstallingCatalogId('');
    }
  };

  const notify = (msg: string, tone: 'accent' | 'danger' | 'neutral' = 'accent') => {
    onNotify?.(msg, tone);
  };

  const handleImportArchive = async (file: File) => {
    setImporting(true);
    try {
      const res = await studioApi.importPlugin(file);
      notify(`Installed "${res.plugin.name}" v${res.plugin.version}`);
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to import plugin', 'danger');
    } finally {
      setImporting(false);
    }
  };

  const handleScanExternal = async () => {
    setScanning(true);
    try {
      const res = await studioApi.scanExternalPlugins();
      setExternalCandidates(res.plugins || []);
      if (!res.plugins?.length) {
        notify('No existing Elgato / Stream Dock / OpenDeck plugins found on this machine', 'neutral');
      }
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Scan failed', 'danger');
    } finally {
      setScanning(false);
    }
  };

  const handleImportLocal = async (cand: ExternalPluginCandidate) => {
    setBusyId(cand.path);
    try {
      const res = await studioApi.importLocalPlugin(cand.path);
      notify(`Imported "${res.plugin.name}"`);
      setExternalCandidates((prev) =>
        prev ? prev.map((c) => (c.path === cand.path ? { ...c, already_installed: true } : c)) : prev,
      );
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Import failed', 'danger');
    } finally {
      setBusyId('');
    }
  };

  const handleToggleEnabled = async (plugin: InstalledPlugin, enabled: boolean) => {
    setBusyId(plugin.id);
    try {
      await studioApi.setPluginEnabled(plugin.id, enabled);
      notify(`${enabled ? 'Enabled' : 'Disabled'} ${plugin.name}`);
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to update plugin', 'danger');
    } finally {
      setBusyId('');
    }
  };

  const handleToggleAutoStart = async (plugin: InstalledPlugin, autoStart: boolean) => {
    setBusyId(plugin.id);
    try {
      await studioApi.setPluginAutoStart(plugin.id, autoStart);
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to update auto-start', 'danger');
    } finally {
      setBusyId('');
    }
  };

  const handleRestart = async (plugin: InstalledPlugin) => {
    setBusyId(plugin.id);
    try {
      await studioApi.restartPlugin(plugin.id);
      notify(`Restarted ${plugin.name}`);
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Restart failed', 'danger');
    } finally {
      setBusyId('');
    }
  };

  const handleUninstall = async (plugin: InstalledPlugin) => {
    setBusyId(plugin.id);
    try {
      await studioApi.deletePlugin(plugin.id);
      if (logsPluginId === plugin.id) {
        setLogsPluginId('');
        setLogs([]);
      }
      notify(`Uninstalled ${plugin.name}`);
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Uninstall failed', 'danger');
    } finally {
      setBusyId('');
    }
  };

  const handleToggleLogs = async (pluginId: string) => {
    if (logsPluginId === pluginId) {
      setLogsPluginId('');
      return;
    }
    setLogsPluginId(pluginId);
    setLoadingLogs(true);
    try {
      const res = await studioApi.getPluginLogs(pluginId);
      setLogs(res.logs || []);
    } catch {
      setLogs([]);
    } finally {
      setLoadingLogs(false);
    }
  };

  const handleRefreshNode = async () => {
    try {
      const res = await studioApi.refreshPluginRuntime();
      notify(
        res.node.available
          ? `Detected Node.js v${res.node.version}`
          : 'Node.js not found on PATH (install Node.js 20+ for JS plugins)',
        res.node.available ? 'accent' : 'neutral',
      );
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Runtime refresh failed', 'danger');
    }
  };

  const statusTone = (p: InstalledPlugin) => {
    if (p.connected || p.status === 'running') return 'success';
    if (p.status === 'crashed' || p.status === 'error') return 'danger';
    if (p.status === 'starting') return 'warning';
    return 'neutral';
  };

  return (
    <div className="params-stack">
      {/* Runtime Environment */}
      <Surface tone="subtle" radius="md" padding={14} className="params-stack">
        <div className="studio-inline-row-between">
          <Text size="xs" weight="semibold" tone="muted">
            OPENACTION &amp; ELGATO PLUGIN HOST RUNTIME
          </Text>
          <Button
            type="button"
            size="sm"
            variant="ghost"
            leftIcon={<RefreshCw size={12} />}
            onClick={() => void handleRefreshNode()}
          >
            Re-detect Node.js
          </Button>
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
          <Badge size="sm" tone={runtime?.ws_port ? 'success' : 'neutral'}>
            Loopback WS: {runtime?.ws_port ? `127.0.0.1:${runtime.ws_port}` : 'Offline'}
          </Badge>
          <Badge size="sm" tone={runtime?.node.available ? 'success' : 'warning'}>
            Node.js: {runtime?.node.available ? `v${runtime.node.version}` : 'Not Found'}
          </Badge>
          <Badge size="sm" tone={runtime?.svg_supported ? 'success' : 'warning'}>
            SVG Renderer: {runtime?.svg_supported ? 'resvg Ready' : 'Unavailable'}
          </Badge>
        </div>

        {!runtime?.node.available && (
          <Text size="xs" tone="muted">
            Install Node.js 20+ to run modern JavaScript/TypeScript Stream Deck plugins (`@elgato/streamdeck`). Native executable plugins run without Node.js.
          </Text>
        )}
      </Surface>

      {/* OpenAction Marketplace Catalog */}
      <Surface tone="subtle" radius="md" padding={14} className="params-stack">
        <div className="studio-inline-row-between" style={{ gap: 8, flexWrap: 'wrap' }}>
          <div>
            <Text size="xs" weight="semibold" tone="muted">
              OPENACTION MARKETPLACE (OPEN-SOURCE PLUGINS)
            </Text>
          </div>
          <div style={{ display: 'flex', gap: 6 }}>
            {catalogOpen && (
              <Button
                type="button"
                size="sm"
                variant="ghost"
                leftIcon={<RefreshCw size={12} />}
                disabled={catalogLoading}
                onClick={() => void handleLoadCatalog(true)}
              >
                Refresh
              </Button>
            )}
            <Button
              type="button"
              size="sm"
              variant={catalogOpen ? 'neutral' : 'accent'}
              leftIcon={<Store size={13} />}
              disabled={catalogLoading}
              onClick={() => {
                if (catalogOpen) setCatalogOpen(false);
                else void handleLoadCatalog(false);
              }}
            >
              {catalogLoading
                ? 'Loading…'
                : catalogOpen
                  ? 'Hide Catalog'
                  : 'Browse OpenAction Catalog'}
            </Button>
          </div>
        </div>

        {!catalogOpen && (
          <Text size="xs" tone="muted">
            Browse and 1-click install 200+ unencrypted open-source OpenAction &amp; Stream Deck plugins directly from GitHub (`OpenActionAPI/plugins`).
          </Text>
        )}

        {catalogOpen && (
          <div className="params-stack">
            <div className="studio-icon-search">
              <Search size={14} className="studio-icon-search-glyph" />
              <input
                type="search"
                className="studio-search-native"
                value={catalogQuery}
                placeholder={`Search ${catalogItems.length || '200+'} OpenAction plugins (counter, OBS, Discord, Spotify, HWiNFO…)`}
                onChange={(e) => setCatalogQuery(e.target.value)}
              />
            </div>

            {catalogLoading ? (
              <Text size="xs" tone="muted">
                Fetching OpenAction plugin catalog…
              </Text>
            ) : filteredCatalog.length === 0 ? (
              <Text size="xs" tone="muted">
                No matching plugins found in the OpenAction catalog.
              </Text>
            ) : (
              <div className="studio-catalog-list">
                {filteredCatalog.map((item) => {
                  const isInstalled = item.installed || installedIds.has(item.id) || installedIds.has(`${item.id}.sdPlugin`);
                  const isInstalling = installingCatalogId === item.id;
                  return (
                    <div key={item.id} className="studio-plugin-row-compact">
                      <div className="studio-plugin-card-ident" style={{ flex: 1 }}>
                        <div className="studio-plugin-icon-box" style={{ width: 28, height: 28 }}>
                          <img
                            src={item.icon_url}
                            alt=""
                            loading="lazy"
                            onError={(e) => {
                              (e.currentTarget as HTMLImageElement).style.display = 'none';
                            }}
                          />
                        </div>
                        <div style={{ minWidth: 0, flex: 1 }}>
                          <div className="studio-plugin-name">
                            {item.name}{' '}
                            {item.author && <span className="studio-plugin-meta">by {item.author}</span>}
                          </div>
                          {item.description && (
                            <div className="studio-plugin-meta" style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                              {item.description}
                            </div>
                          )}
                        </div>
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
                        {item.repository && /^https?:\/\//i.test(item.repository) && (
                          <a
                            href={item.repository}
                            target="_blank"
                            rel="noopener noreferrer"
                            title="Open GitHub repository"
                            className="studio-catalog-repo-link"
                          >
                            <ExternalLink size={12} />
                          </a>
                        )}
                        <Button
                          type="button"
                          size="sm"
                          variant={isInstalled ? 'ghost' : 'accent'}
                          leftIcon={<Download size={12} />}
                          disabled={isInstalled || Boolean(installingCatalogId)}
                          onClick={() => void handleInstallCatalogPlugin(item)}
                        >
                          {isInstalling ? 'Installing…' : isInstalled ? 'Installed' : 'Install'}
                        </Button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}
      </Surface>

      {/* Install & Scan */}
      <Surface tone="subtle" radius="md" padding={14} className="params-stack">
        <div className="studio-inline-row-between">
          <Text size="xs" weight="semibold" tone="muted">
            INSTALL PACKAGE OR SCAN LOCAL PLUGINS
          </Text>
          <Button
            type="button"
            size="sm"
            variant="neutral"
            leftIcon={<FolderSearch size={13} />}
            disabled={scanning}
            onClick={() => void handleScanExternal()}
          >
            {scanning ? 'Scanning…' : 'Scan Local Plugins'}
          </Button>
        </div>

        <FileUpload
          accept=".streamDeckPlugin,.openActionPlugin,.zip"
          label={importing ? 'Installing plugin…' : 'Import .streamDeckPlugin / .openActionPlugin / .zip'}
          onFilesChange={(files) => {
            if (files[0]) void handleImportArchive(files[0]);
          }}
        />
        <Text size="xs" tone="muted">
          Supports unencrypted OpenAction &amp; Elgato SDK v2/v3 plugins (max 100 MB). Elgato Marketplace DRM-encrypted downloads require official Stream Deck software.
        </Text>

        {externalCandidates && externalCandidates.length > 0 && (
          <div className="params-stack" style={{ marginTop: 4 }}>
            <Text size="xs" weight="semibold" tone="muted">
              DISCOVERED LOCAL PLUGINS ({externalCandidates.length})
            </Text>
            <div className="studio-plugin-list">
              {externalCandidates.map((cand) => (
                <div key={cand.path} className="studio-plugin-row-compact">
                  <div style={{ minWidth: 0 }}>
                    <div className="studio-plugin-name">
                      {cand.name}{' '}
                      <span className="studio-plugin-meta">
                        v{cand.version} · {cand.source} · {cand.actions_count} actions
                      </span>
                    </div>
                  </div>
                  <Button
                    type="button"
                    size="sm"
                    variant={cand.already_installed ? 'ghost' : 'accent'}
                    leftIcon={<Download size={12} />}
                    disabled={busyId === cand.path}
                    onClick={() => void handleImportLocal(cand)}
                  >
                    {cand.already_installed ? 'Re-import' : 'Import'}
                  </Button>
                </div>
              ))}
            </div>
          </div>
        )}
      </Surface>

      {/* Installed Plugins */}
      <Surface tone="subtle" radius="md" padding={14} className="params-stack">
        <div className="studio-inline-row-between">
          <Text size="xs" weight="semibold" tone="muted">
            INSTALLED PLUGINS ({plugins.length})
          </Text>
          <Text size="xs" tone="muted">
            Drag plugin actions from the Action Library onto any key
          </Text>
        </div>

        {plugins.length === 0 ? (
          <div style={{ padding: '14px 4px', textAlign: 'center' }}>
            <Text size="xs" tone="muted">
              No Elgato plugins installed yet. Drop a `.streamDeckPlugin` archive above or scan your existing Stream Deck / Stream Dock folders.
            </Text>
          </div>
        ) : (
          <div className="studio-plugin-list">
            {plugins.map((p) => (
              <div key={p.id} className="studio-plugin-card">
                <div className="studio-plugin-card-head">
                  <div className="studio-plugin-card-ident">
                    <div className="studio-plugin-icon-box">
                      {p.icon_url ? (
                        <img src={p.icon_url} alt={p.name} />
                      ) : (
                        <Puzzle size={16} />
                      )}
                    </div>
                    <div style={{ minWidth: 0 }}>
                      <div className="studio-plugin-name">
                        {p.name}{' '}
                        <span className="studio-plugin-meta">v{p.version}</span>
                      </div>
                      <div className="studio-plugin-meta">
                        {p.author ? `${p.author} · ` : ''}
                        {p.actions.length} action{p.actions.length === 1 ? '' : 's'} · {p.runtime_kind}
                        {p.nodejs_version ? ` (Node ${p.nodejs_version})` : ''}
                      </div>
                    </div>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <Badge size="sm" tone={statusTone(p)}>
                      {p.connected ? 'Running' : p.status}
                    </Badge>
                    <Switch
                      checked={p.enabled}
                      disabled={busyId === p.id}
                      onCheckedChange={(checked) => void handleToggleEnabled(p, checked)}
                    />
                  </div>
                </div>

                {updateControls(p)}

                {p.last_error && (
                  <div className="studio-plugin-warn" style={{ color: '#f87171' }}>
                    <AlertTriangle size={12} />
                    <span>{p.last_error}</span>
                  </div>
                )}
                {p.warnings.length > 0 && p.warnings[0] !== p.last_error && (
                  <div className="studio-plugin-warn">
                    <AlertTriangle size={12} />
                    <span>{p.warnings[0]}</span>
                  </div>
                )}

                <div className="studio-plugin-card-actions">
                  <label className="studio-switch-row" style={{ gap: 6, fontSize: 11 }}>
                    <Switch
                      checked={p.auto_start}
                      disabled={busyId === p.id || !p.enabled}
                      onCheckedChange={(checked) => void handleToggleAutoStart(p, checked)}
                    />
                    <span>Start on launch</span>
                  </label>
                  <div style={{ display: 'flex', gap: 6 }}>
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      leftIcon={<RotateCcw size={12} />}
                      disabled={busyId === p.id || !p.enabled}
                      onClick={() => void handleRestart(p)}
                    >
                      Restart
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant={logsPluginId === p.id ? 'accent' : 'ghost'}
                      leftIcon={<ScrollText size={12} />}
                      onClick={() => void handleToggleLogs(p.id)}
                    >
                      Logs
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      className="studio-danger-ghost"
                      leftIcon={<Trash2 size={12} />}
                      disabled={busyId === p.id}
                      onClick={() => void handleUninstall(p)}
                    >
                      Remove
                    </Button>
                  </div>
                </div>

                {logsPluginId === p.id && (
                  <div className="studio-plugin-logs">
                    {loadingLogs ? (
                      <Text size="xs" tone="muted">Loading logs…</Text>
                    ) : logs.length === 0 ? (
                      <Text size="xs" tone="muted">No logs recorded for this plugin yet.</Text>
                    ) : (
                      logs.slice(-60).map((entry, idx) => (
                        <div key={idx} className={`studio-plugin-log-line stream-${entry.stream}`}>
                          <span className="log-ts">{entry.ts}</span>
                          <span className="log-stream">[{entry.stream}]</span>
                          <span>{entry.message}</span>
                        </div>
                      ))
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </Surface>
    </div>
  );
}
