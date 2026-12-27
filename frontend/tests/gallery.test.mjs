import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { galleryPackage, parseGallery } from '../src/gallery.ts';

const source = JSON.parse(readFileSync(new URL('../src/gallery.json', import.meta.url), 'utf8'));

test('all bundled layouts create independent Studio packages', () => {
  const layouts = parseGallery(source);
  assert.ok(layouts.length >= 4);
  for (const layout of layouts) {
    const doc = galleryPackage(layout);
    assert.equal(doc.format, 'akp153-profile-v1');
    assert.equal(doc.profile.name, layout.name);
    const slots = doc.profile.pages[0].slots;
    assert.equal(Object.keys(slots).length, layout.keys.filter(Boolean).length);
    assert.ok(Object.values(slots).every(s => s.action.type && s.style.title));
  }
});

test('feed entries cannot inject action parameters or arbitrary commands', () => {
  const fake = { ...source[0], action: { type: 'shell' } };
  assert.ok(!JSON.stringify(galleryPackage(parseGallery([fake])[0])).includes('shell'));
  for (const keys of [[], Array(18).fill('python'), Array(18).fill('toString'), Array(18).fill(null)]) {
    assert.throws(() => parseGallery([{ ...fake, keys }]));
  }
  assert.throws(() => parseGallery([fake, fake]));
});
