import test from 'node:test';
import assert from 'node:assert/strict';
import { clientSnippet, previewTile, titleTiles, liveRequest } from '../src/liveDeck.ts';

const endpoint = 'http://127.0.0.1:19081/api/live/mcp';

test('client snippets use the active endpoint and a credential reference', () => {
  const codex = clientSnippet('codex', endpoint);
  assert.match(codex, /^\[mcp_servers\.akp153-live\]/);
  assert.ok(codex.includes('url = "' + endpoint + '"'));
  assert.ok(codex.includes('bearer_token_env_var = "AKP_MCP_TOKEN"'));

  const claude = JSON.parse(clientSnippet('claude', endpoint)).mcpServers['akp153-live'];
  assert.equal(claude.url, endpoint);
  assert.equal(claude.type, 'http');
  assert.equal(claude.headers.Authorization, 'Bearer $' + '{AKP_MCP_TOKEN}');

  const vscode = JSON.parse(clientSnippet('vscode', endpoint));
  const remote = vscode.servers['akp153-live'];
  assert.equal(remote.url, endpoint);
  assert.equal(remote.headers.Authorization, 'Bearer $' + '{input:' + vscode.inputs[0].id + '}');
  assert.equal(vscode.inputs[0].password, true);

  const other = clientSnippet('http', 'http://[::1]:19100/api/live/mcp');
  assert.match(other, /Streamable HTTP/);
  assert.ok(other.includes('http://[::1]:19100/api/live/mcp'));
  assert.ok(other.includes('Bearer <MCP token>'));
});

test('both layouts map to 18 tiles and preserve the physical control row', () => {
  for (const layout of ['center', 'top']) {
    const tiles = Array.from({ length: 18 }, (_, i) => previewTile(i, layout));
    assert.deepEqual(tiles.slice(12).map(tile => tile.index), [0, 1, 2, 3, 4, 5]);
    const panelRow = layout === 'top' ? 0 : 6;
    assert.deepEqual(tiles.slice(panelRow, panelRow + 6).map(tile => [tile.kind, tile.index, tile.value]), [
      ['panel', 0, false], ['panel', 0, true], ['panel', 1, false],
      ['panel', 1, true], ['panel', 2, false], ['panel', 2, true],
    ]);
    assert.equal(tiles.filter(tile => tile.kind === 'heading').length, 6);
  }
  assert.deepEqual(titleTiles('Local build monitor', 6, 6), ['Local', 'build', 'monito', 'r']);
  assert.ok(titleTiles('one two three four five six seven eight nine ten', 5, 6).length <= 6);
});

test('Live Deck requests avoid caches and surface API errors', async t => {
  const request = t.mock.method(globalThis, 'fetch', async () => new Response(
    '{"error":"Enable the Progress permission"}', { status: 403 },
  ));
  await assert.rejects(liveRequest({ op: 'diagnose' }), /Enable the Progress permission/);
  const [url, options] = request.mock.calls[0].arguments;
  assert.equal(url, '/api/live');
  assert.equal(options.cache, 'no-store');
  assert.equal(options.method, 'POST');
  assert.deepEqual(JSON.parse(options.body), { op: 'diagnose' });
});
