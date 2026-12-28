export type Source = 'mcp' | 'webhook';
export type Scope = 'notifications' | 'progress' | 'choices';

export interface LiveItem {
  id: string;
  title: string;
  source: string;
  choices?: string[];
  progress?: number;
  paused?: boolean;
  status?: string;
  answer?: string;
  time?: number;
}

export const panelTypes = ['Clock', 'Timer', 'Counter', 'CPU', 'RAM'] as const;
export type PanelType = typeof panelTypes[number];

export interface CanvasSpec {
  title: string;
  color: string;
  background: string;
  panels: PanelType[];
  layout: 'center' | 'top';
  animation: 'wave' | 'pulse' | 'still';
}

export const initialCanvas: CanvasSpec = {
  title: 'Focus',
  color: '#46e5bb',
  background: '#091324',
  panels: ['Clock', 'Counter', 'Timer'],
  layout: 'center',
  animation: 'wave',
};

export interface LiveSnapshot {
  queue: LiveItem[];
  history: LiveItem[];
  enabled: Source[];
  permissions: Partial<Record<Source, Scope[]>>;
  presets: Record<string, CanvasSpec>;
  last_seen: Partial<Record<Source, number>>;
  walkthrough: boolean;
  warning: string;
  endpoint?: string;
  telemetry?: { cpu: number; ram: number };
}

export interface Diagnostic {
  name: string;
  status: 'passed' | 'failed' | 'skipped';
  detail: string;
}

export interface WebhookReply {
  status: number;
  body: { id?: string; title?: string; status?: string; answer?: string; error?: string };
  item?: LiveItem;
}

export async function liveRequest<T>(body?: Record<string, unknown>): Promise<T> {
  const response = await fetch('/api/live', body ? {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    cache: 'no-store',
  } : { cache: 'no-store' });
  const result = await response.json().catch(() => undefined);
  if (!response.ok || !result) {
    throw new Error(result?.error || 'Live Deck is unavailable. Check that Studio is running locally.');
  }
  return result;
}

export const clients = [
  { id: 'codex', name: 'Codex', docs: 'https://learn.chatgpt.com/docs/extend/mcp', steps: [
    'Copy the TOML block into ~/.codex/config.toml. Replace an existing akp153-live entry if present.',
    'Set AKP_MCP_TOKEN in the environment that launches Codex. Use the MCP token from this page.',
    'Start a new Codex session and run /mcp to verify akp153-live appears.',
  ] },
  { id: 'claude', name: 'Claude Code', docs: 'https://code.claude.com/docs/en/mcp', steps: [
    'Save the JSON in .mcp.json at your project root. If the file exists, add akp153-live to its mcpServers object.',
    'Set AKP_MCP_TOKEN in the terminal that launches Claude Code. Use the MCP token from this page.',
    'Restart Claude Code, approve the project MCP server if prompted, then run /mcp.',
  ] },
  { id: 'vscode', name: 'VS Code', docs: 'https://code.visualstudio.com/docs/agents/reference/mcp-configuration', steps: [
    'Save the JSON in .vscode/mcp.json. Merge its server and input entries if the file exists.',
    'Run MCP: List Servers in the Command Palette, select akp153-live and start it.',
    'Paste your MCP token into the masked prompt when VS Code requests it.',
  ] },
  { id: 'http', name: 'Other clients', docs: 'https://modelcontextprotocol.io/specification/2025-11-25/basic/transports', steps: [
    'Add a server and choose Streamable HTTP.',
    'Use the endpoint and Authorization header below. Replace <MCP token> in your client’s credential field.',
    'Connect and refresh the tool list. Enable Choices in Studio to discover agent prompt tools.',
  ] },
] as const;

export function clientSnippet(client: typeof clients[number]['id'], url: string): string {
  const name = 'akp153-live';
  if (client === 'codex') {
    return ['[mcp_servers.' + name + ']', 'url = ' + JSON.stringify(url),
      'bearer_token_env_var = "AKP_MCP_TOKEN"'].join('\n');
  }
  if (client === 'claude') {
    return JSON.stringify({ mcpServers: { [name]: {
      type: 'http', url, headers: { Authorization: 'Bearer ${AKP_MCP_TOKEN}' },
    } } }, null, 2);
  }
  if (client === 'vscode') {
    return JSON.stringify({
      servers: { [name]: {
        type: 'http', url, headers: { Authorization: 'Bearer ${input:akp-mcp-token}' },
      } },
      inputs: [{ type: 'promptString', id: 'akp-mcp-token', description: 'Studio MCP token', password: true }],
    }, null, 2);
  }
  return 'Transport: Streamable HTTP\nURL: ' + url + '\nAuthorization: Bearer <MCP token>';
}

export function previewTile(index: number, layout: CanvasSpec['layout']) {
  if (index >= 12) return { kind: 'control' as const, index: index - 12 };
  const panelRow = layout === 'top' ? 0 : 1;
  if (Math.floor(index / 6) !== panelRow) return { kind: 'heading' as const, index: index % 6 };
  const column = index % 6;
  return { kind: 'panel' as const, index: Math.floor(column / 2), value: column % 2 === 1 };
}

export function titleTiles(title: string, width: number, length: number): string[] {
  const words = title.trim().split(/\s+/).flatMap(word => {
    const letters = Array.from(word);
    const chunks: string[] = [];
    for (let index = 0; index < letters.length; index += width) {
      chunks.push(letters.slice(index, index + width).join(''));
    }
    return chunks;
  });
  const lines: string[] = [];
  for (const word of words) {
    const last = lines.at(-1);
    if (last && Array.from(last + ' ' + word).length <= width) lines[lines.length - 1] = last + ' ' + word;
    else lines.push(word);
  }
  if (lines.length <= length) return lines;
  const letters = Array.from(title);
  return Array.from({ length }, (_, index) => letters.slice(index * width, (index + 1) * width).join(''));
}
