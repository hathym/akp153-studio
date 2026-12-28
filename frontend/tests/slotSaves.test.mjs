import test from 'node:test';
import assert from 'node:assert/strict';
import { SlotSaves } from '../src/hooks/slotSaves.ts';

const edit = (value, page = 'page1') => ({
  key: 0, slot: { value }, target: { profile: 'default', page, folders: [] },
});

test('flush coalesces typing but preserves edits on different pages', async () => {
  const calls = [];
  const saves = new SlotSaves(e => calls.push(e), () => {});
  saves.schedule(edit(1));
  saves.schedule(edit(2));
  saves.schedule(edit(3, 'page2'));
  assert.ok(saves.dirty);
  await saves.flush();
  assert.deepEqual(calls, [edit(2), edit(3, 'page2')]);
  assert.equal(saves.dirty, false);
});

test('slow writes finish before later edits and navigation', async () => {
  const calls = [];
  let release;
  const wait = new Promise(resolve => { release = resolve; });
  const saves = new SlotSaves(async e => {
    if (e.slot.value === 1) await wait;
    calls.push(e.slot.value);
  }, () => {});
  const first = saves.schedule(edit(1), true);
  saves.schedule(edit(2));
  const navigate = saves.flush().then(() => calls.push('navigated'));
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(calls, []);
  release();
  await Promise.all([first, navigate]);
  assert.deepEqual(calls, [1, 2, 'navigated']);
});

test('failed debounce keeps the original edit for retry', async () => {
  let failure;
  const calls = [];
  const saves = new SlotSaves(e => {
    calls.push(e);
    if (calls.length === 1) throw new Error('offline');
  }, f => { failure = f; });
  saves.schedule(edit(7));
  await new Promise(resolve => setTimeout(resolve, 220));
  assert.equal(failure.message, 'offline');
  assert.ok(saves.dirty);
  saves.retry(failure.edit);
  await saves.flush();
  assert.deepEqual(calls, [edit(7), edit(7)]);
  assert.equal(failure, undefined);
  assert.equal(saves.dirty, false);
});

test('Python typing publishes only the final text before navigation', async () => {
  const calls = [];
  const saves = new SlotSaves(e => calls.push(e), () => {});
  const published = [];
  for (const code of ['v', 'va', 'value = 1']) {
    saves.bufferCode(() => {
      published.push(code);
      saves.schedule(edit(code));
    });
  }
  assert.ok(saves.dirty);
  assert.deepEqual(published, []);
  await saves.flush();
  assert.deepEqual(published, ['value = 1']);
  assert.deepEqual(calls, [edit('value = 1')]);
  assert.equal(saves.dirty, false);
});

test('Python autosave retains new typing while an older write finishes', async () => {
  const calls = [];
  let release;
  const wait = new Promise(resolve => { release = resolve; });
  const saves = new SlotSaves(async e => {
    calls.push(e);
    if (calls.length === 1) await wait;
  }, () => {});
  saves.bufferCode(() => saves.schedule(edit('first')));
  await new Promise(resolve => setTimeout(resolve, 400));
  assert.deepEqual(calls, [edit('first')]);
  saves.bufferCode(() => saves.schedule(edit('second')));
  saves.bufferCode(() => saves.schedule(edit('')));
  release();
  await saves.flush();
  assert.deepEqual(calls, [edit('first'), edit('')]);
  assert.equal(saves.dirty, false);
});

test('multiple mounted Python editors preserve independent buffered drafts', async () => {
  const published = [];
  const saves = new SlotSaves(() => Promise.resolve(), () => {});
  saves.bufferCode(() => {
    published.push('editorA');
    saves.schedule(edit('a'));
  }, 'editor-a');
  saves.bufferCode(() => {
    published.push('editorB');
    saves.schedule(edit('b', 'page2'));
  }, 'editor-b');
  await saves.flush();
  assert.deepEqual(published, ['editorA', 'editorB']);
  assert.equal(saves.dirty, false);
});

test('clearCode drops stale buffered draft and hasPendingFor tracks in-flight saves', async () => {
  const published = [];
  let release;
  const wait = new Promise(resolve => { release = resolve; });
  const saves = new SlotSaves(async () => { await wait; }, () => {});
  saves.bufferCode(() => published.push('stale'), 'copilot-editor');
  saves.clearCode('copilot-editor');
  await saves.flush();
  assert.deepEqual(published, []);

  const e = edit('inflight');
  const p = saves.schedule(e, true);
  assert.equal(saves.hasPendingFor(e.target, e.key), true);
  release();
  await p;
  assert.equal(saves.hasPendingFor(e.target, e.key), false);
});
