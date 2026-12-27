import test from 'node:test';
import assert from 'node:assert/strict';
import { indexKeys, findKeys } from '../src/keyFinder.ts';

const key = {
  style: { title: 'Mic', subtitle: 'Live' }, shortcut: 'Ctrl+M',
  action: { type: 'obs', params: { password: 'never-index-me' } },
  long_press_enabled: true, action_long: { type: 'media_stop' },
  toggle_enabled: true, style_on: { title: 'Silenced' }, action_on: { type: 'audio' },
};
const folder = (name, slots) => ({ folder_name: name, action: { type: 'folder' }, folder_slots: slots });
const index = indexKeys(['a','b'].map(id => ({
  id, name: 'Desk', pages: [{ id: 'one', name: 'Home', slots: {
    0: folder('Show', { 3: folder('Sound', { 7: key }) }),
    1: { style: { title: 'Plain' }, action: { type: 'none' }, folder_slots: { 8: key } },
  } }],
})), [{ id: 'obs', label: 'OBS Studio' }]);

test('same names in nested folders preserve distinct stable addresses', () => {
  const rows = findKeys(index, 'studio  SHOW mic home', 'All keys');
  assert.deepEqual(rows.map(r => r.target), ['a','b'].map(profile => ({ profile, page: 'one', folders: [0,3] })));
  assert.equal(rows[0].key, 7);
  assert.equal(rows[0].path, 'Desk / Home / Show / Sound');
  assert.equal(findKeys(index, '', 'Folders').length, 4);
});

test('filter state, shortcuts and action labels within a profile', () => {
  for (const filter of ['Shortcuts', 'Long press', 'Two-state']) {
    assert.equal(findKeys(index, 'Ctrl+M silenced media stop audio live', filter, 'b').length, 1);
  }
  assert.equal(findKeys(index, 'Plain', 'Long press').length, 0);
});

test('exclude hidden folder remnants and private action parameters', () => {
  assert.equal(index.length, 8);
  assert.equal(JSON.stringify(index).includes('never-index-me'), false);
  assert.deepEqual(findKeys(index, 'unmatched', 'All keys'), []);
});
