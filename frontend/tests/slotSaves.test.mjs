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
