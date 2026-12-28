import { useEffect, useState } from 'react';
import { Button, Input, Switch } from '@mercuryui/ui';
import { BookOpen, Check, CircleMinus, Clipboard, FlaskConical, LayoutGrid, RefreshCw, TriangleAlert } from 'lucide-react';
import { clients, clientSnippet, liveRequest, type Diagnostic, type LiveSnapshot, type Scope, type Source } from '../liveDeck';

export function LiveCopy({ value, label = 'Copy' }: { value: string; label?: string }) {
  const [feedback, setFeedback] = useState('');
  useEffect(() => {
    if (!feedback) return;
    const timer = window.setTimeout(() => setFeedback(''), 2400);
    return () => clearTimeout(timer);
  }, [feedback]);
  return <Button size="sm" variant="neutral" leftIcon={feedback === 'Copied' ? <Check size={14} /> : <Clipboard size={14} />} onClick={async () => {
    try {
      await navigator.clipboard.writeText(value);
      setFeedback('Copied');
    } catch {
      setFeedback('Select text to copy');
    }
  }}>
    <span aria-live="polite">{feedback || label}</span>
  </Button>;
}

export function McpDiagnostics({ disabled, token, practice, onPass }: {
  disabled?: boolean;
  token?: string;
  practice?: boolean;
  onPass?: () => void;
}) {
  const [checks, setChecks] = useState<Diagnostic[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function run() {
    setBusy(true);
    setError('');
    setChecks([]);
    try {
      const { results } = await liveRequest<{ results: Diagnostic[] }>({ op: 'diagnose', token, practice });
      setChecks(results);
      if (results.every(check => check.status === 'passed')) onPass?.();
    } catch (e) {
      setError((e as Error).message);
    } finally { setBusy(false); }
  }
  return <div className="live-stack">
    <div className="live-row">
      <Button variant="primary" size="sm" leftIcon={<FlaskConical size={15} />} disabled={busy || disabled} onClick={() => void run()}>
        {busy ? 'Testing connection…' : 'Test MCP connection'}
      </Button>
      <span className="live-muted">{practice ? 'Uses a practice token.' : 'Runs on the local preview deck.'}</span>
    </div>
    {checks.length > 0 && <ul className="live-checks" aria-label="MCP connection test results" aria-live="polite">
      {checks.map(check => <li key={check.name} data-status={check.status}>
        {check.status === 'passed' ? <Check size={17} /> : check.status === 'failed' ? <TriangleAlert size={17} /> : <CircleMinus size={17} />}
        <div><strong>{check.name} <span>· {check.status}</span></strong><div className="live-muted">{check.detail}</div></div>
      </li>)}
    </ul>}
    {error && <p className="live-error" role="alert">{error}</p>}
  </div>;
}

const scopes: { id: Scope; title: string; description: string }[] = [
  { id: 'notifications', title: 'Notifications', description: 'Post and update messages.' },
  { id: 'progress', title: 'Progress', description: 'Display percentage updates.' },
  { id: 'choices', title: 'Choices', description: 'Ask a question and read the selected answer.' },
];

type Confirmation = { source: Source; action: 'regenerate' | 'revoke' };

export function LiveDeckSettings({ onOpenGuide, onOpenLab, onOpenCanvas }: {
  onOpenGuide?: () => void;
  onOpenLab?: (mode: 'notification' | 'webhook') => void;
  onOpenCanvas?: () => void;
}) {
  const [data, setData] = useState<LiveSnapshot>();
  const [source, setSource] = useState<Source>('mcp');
  const [client, setClient] = useState<typeof clients[number]['id']>('codex');
  const [tokens, setTokens] = useState<Partial<Record<Source, string>>>({});
  const [confirm, setConfirm] = useState<Confirmation>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [testToken, setTestToken] = useState('');
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    let current = true;
    liveRequest<LiveSnapshot>().then(
      result => { if (current) setData(result); },
      e => { if (current) setError(e.message); },
    );
    return () => { current = false; };
  }, []);

  async function perform(action?: Record<string, unknown>, message?: string) {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      if (action) {
        const response = await liveRequest<{ token?: string }>(action);
        if (action.op === 'access') {
          setTokens(prev => ({ ...prev, [String(action.source)]: response.token || undefined }));
          if (action.source === 'mcp') setTestToken('');
        }
        setConfirm(undefined);
        setRevision(prev => prev + 1);
      }
      setData(await liveRequest<LiveSnapshot>());
      if (message) setNotice(message);
    } catch (e) {
      setError((e as Error).message);
    } finally { setBusy(false); }
  }

  const enabled = !!data?.enabled.includes(source);
  const permission = data?.permissions[source] ?? [];
  const address = data?.endpoint ? data.endpoint + '/' + source : '';
  const selectedClient = clients.find(option => option.id === client)!;
  const lastSeen = data?.last_seen[source];
  const example = ['POST ' + address, 'Content-Type: application/json',
    'Authorization: Bearer <webhook token>', '', '{ "title": "Build complete", "choices": ["Review", "Later"] }'].join('\n');

  return <div className="live-stack live-settings">
    <header className="live-section-head live-settings-heading">
      <h2>Live Deck</h2>
      <Button variant="ghost" size="sm" leftIcon={<BookOpen size={15} />} onClick={onOpenGuide}>Walkthrough</Button>
    </header>
    <div className="live-tabs live-source-tabs" role="group" aria-label="Live Deck connections">
      {(['mcp', 'webhook'] as const).map(value => <button key={value} type="button" aria-pressed={source === value}
        disabled={busy} onClick={() => { setSource(value); setConfirm(undefined); setNotice(''); }}>
        {value === 'mcp' ? 'MCP' : 'Webhook'}
      </button>)}
    </div>
    {error && <p className="live-error" role="alert">{error}</p>}
    {data?.warning && <p className="live-error" role="alert">{data.warning}</p>}
    {!data && <div className="live-row"><span role="status">{error ? 'Connection status unavailable.' : 'Loading connections.'}</span>
      {error && <Button size="sm" onClick={() => void perform()} disabled={busy}>Retry</Button>}
    </div>}
    {data && <>
      <section className="live-settings-block live-stack">
        <div className="live-section-head">
          <div>
            <div className="live-row">
              <h3>{source === 'mcp' ? 'MCP server' : 'Incoming webhook'}</h3>
              <span className="live-connection-state" data-enabled={enabled}>{enabled ? 'Enabled' : 'Disabled'}</span>
            </div>
            <p className="live-muted">{lastSeen ? 'Last authenticated ' + new Date(lastSeen * 1000).toLocaleString()
              : enabled ? 'No authenticated requests in this session.' : 'Create a token to accept local connections.'}</p>
          </div>
          {enabled ? <Button size="sm" variant="ghost" leftIcon={<RefreshCw size={14} />}
            disabled={busy} onClick={() => void perform()}>Refresh status</Button>
            : <Button size="sm" variant="primary" disabled={busy}
              onClick={() => void perform({ op: 'access', source, enable: true }, 'Token created.')}>Create token</Button>}
        </div>

        <div className="live-address"><code>{address}</code><LiveCopy value={address} label="Copy URL" /></div>

        {enabled && tokens[source] && <div className="live-confirm">
          <p>Copy this token now. Studio shows it only when it is issued.</p>
          <div className="live-row live-grow-input"><Input aria-label="New integration token" value={tokens[source]} readOnly
            onFocus={event => event.currentTarget.select()} />
            <LiveCopy value={tokens[source]!} label="Copy token" />
            <Button size="sm" variant="ghost" onClick={() => setTokens(prev => ({ ...prev, [source]: undefined }))}>Hide</Button>
          </div>
        </div>}

        {enabled && <details className="live-details live-settings-details" key={source}>
          <summary>Token and permissions <span className="live-muted">{permission.length} of {scopes.length} allowed</span></summary>
          <div className="live-stack live-settings-detail-content">
            <div className="live-permissions">{scopes.map(scope => <label key={scope.id} className="live-permission">
              <Switch checked={permission.includes(scope.id)} disabled={busy}
                onCheckedChange={checked => {
                  void perform({ op: 'permissions', source, scopes: checked ? [...permission, scope.id] : permission.filter(id => id !== scope.id) });
                }} />
              <span><strong>{scope.title}</strong><small>{scope.description}</small></span>
            </label>)}</div>
            {confirm?.source === source ? <div className="live-confirm" role="group" aria-label="Confirm token change">
              <p>{confirm.action === 'regenerate' ? 'The old token stops working immediately. Update each client with the new token.'
                : 'Revoking the token disconnects its clients and closes its pending displays.'}</p>
              <div className="live-row">
                <Button size="sm" variant={confirm.action === 'regenerate' ? 'neutral' : 'destructive'} disabled={busy} onClick={() => {
                  void perform({ op: 'access', source, enable: confirm.action === 'regenerate' },
                    confirm.action === 'regenerate' ? 'Token regenerated.' : 'Token revoked.');
                }}>{confirm.action === 'regenerate' ? 'Regenerate now' : 'Revoke now'}</Button>
                <Button size="sm" variant="ghost" disabled={busy} onClick={() => setConfirm(undefined)}>Cancel</Button>
              </div>
            </div> : <div className="live-row">
              <Button size="sm" variant="neutral" disabled={busy} onClick={() => setConfirm({ source, action: 'regenerate' })}>Regenerate token</Button>
              <Button size="sm" variant="ghost" disabled={busy} onClick={() => setConfirm({ source, action: 'revoke' })}>Revoke</Button>
            </div>}
          </div>
        </details>}
        {notice && <span role="status" className="live-muted">{notice}</span>}
      </section>

      {source === 'mcp' ? <>
        {enabled && <section className="live-settings-block live-stack" aria-label="Connection diagnostics">
          <McpDiagnostics key={revision} disabled={busy} token={testToken.trim() || tokens.mcp} />
          <details className="live-details">
            <summary>Test a token from your client</summary>
            <label className="live-stack">
              <span className="live-muted">Paste the token your client is using. Leave this blank to test with a temporary credential.</span>
              <Input type="password" autoComplete="off" aria-label="MCP client token for testing" value={testToken}
                onChange={event => setTestToken(event.target.value)} />
            </label>
          </details>
        </section>}
        <section className="live-settings-block live-stack">
          <h3>Client setup</h3>
          <div className="live-section-head live-client-toolbar">
            <label className="live-field live-inline-field">Client
              <select value={client} onChange={event => setClient(event.target.value as typeof client)}>
                {clients.map(option => <option key={option.id} value={option.id}>{option.name}</option>)}
              </select>
            </label>
            <LiveCopy key={client} value={clientSnippet(client, address)} label="Copy configuration" />
          </div>
          <details className="live-details live-settings-details">
            <summary>Configuration and setup instructions</summary>
            <div className="live-stack live-settings-detail-content">
              <div className="live-code"><pre>{clientSnippet(client, address)}</pre></div>
              <ol className="live-steps">{selectedClient.steps.map(step => <li key={step}>{step}</li>)}</ol>
              {(client === 'codex' || client === 'claude') && <details className="live-details">
                <summary>Set AKP_MCP_TOKEN in your terminal</summary>
                <p className="live-muted">Enter the token at the prompt, then launch the client from the same terminal.</p>
                <div className="live-env">
                  <div><strong>PowerShell</strong><pre>{'$env:AKP_MCP_TOKEN = [System.Net.NetworkCredential]::new("", (Read-Host "Studio MCP token" -AsSecureString)).Password'}</pre></div>
                  <div><strong>Bash or Zsh</strong><pre>{"printf 'Studio MCP token: '; IFS= read -rs AKP_MCP_TOKEN; printf '\\n'; export AKP_MCP_TOKEN"}</pre></div>
                </div>
              </details>}
              <a className="live-doc-link" href={selectedClient.docs} target="_blank" rel="noreferrer">Official {client === 'http' ? 'MCP transport' : selectedClient.name} documentation ↗</a>
            </div>
          </details>
        </section>
      </> : <section className="live-settings-block live-stack">
        <div className="live-section-head live-client-toolbar">
          <div><h3>Send a request</h3><p className="live-muted">Use the webhook token in the Authorization header.</p></div>
          <LiveCopy value={example} label="Copy request" />
        </div>
        <details className="live-details live-settings-details">
          <summary>View example request</summary>
          <div className="live-code"><pre>{example}</pre></div>
        </details>
      </section>}
      <div className="live-row live-settings-tools">
        <Button size="sm" variant="ghost" leftIcon={<LayoutGrid size={15} />} onClick={onOpenCanvas}>Open Canvas editor</Button>
        <Button size="sm" variant="ghost" leftIcon={<FlaskConical size={15} />}
          onClick={() => onOpenLab?.(source === 'webhook' ? 'webhook' : 'notification')}>
          {source === 'webhook' ? 'Webhook tester' : 'Open simulators'}
        </Button>
      </div>
    </>}
  </div>;
}
