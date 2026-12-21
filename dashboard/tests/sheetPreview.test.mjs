import assert from 'node:assert/strict';
import test from 'node:test';
import { changeZoom, fitPercent, maxZoom, previewKey } from '../src/lib/sheetPreview.mjs';

test('Fit never crops the right edge or enlarges a page beyond its original size', () => {
  for (const width of [244, 320, 375, 420, 768, 836, 1024]) {
    const scale = fitPercent(width, 816);
    assert.ok(scale > 0 && scale <= 100 && scale * 816 / 100 <= width);
  }
  assert.equal(fitPercent(950, 816), 100);
  assert.equal(fitPercent(350, 0), 100);
});

test('zoom reaches every available step and returns to responsive Fit, even after resizing', () => {
  for (const fit of [26, 50, 66, 75, 93, 100]) {
    let level = null;
    const levels = [];
    while (level !== maxZoom) {
      const next = changeZoom(level, fit, 'in');
      assert.ok(next > (level ?? fit));
      levels.push(level);
      level = next;
    }
    assert.equal(changeZoom(level, fit, 'in'), maxZoom);
    while (levels.length) {
      level = changeZoom(level, fit, 'out');
      assert.equal(level, levels.pop());
    }
    assert.equal(changeZoom(level, fit, 'out'), null);
    assert.equal(changeZoom(maxZoom, fit, 'fit'), null);
  }
  assert.equal(changeZoom(50, 91, 'in'), 100);
  assert.equal(changeZoom(50, 91, 'out'), null);
});

test('sheet shortcuts leave system zoom, typing and other page controls alone', () => {
  for (const [key, action] of [['+', 'in'], ['=', 'in'], ['-', 'out'], ['0', 'fit']]) {
    assert.equal(previewKey({ key }), action);
    for (const modifier of ['ctrlKey', 'metaKey', 'altKey', 'defaultPrevented', 'isComposing']) {
      assert.equal(previewKey({ key, [modifier]: true }), null);
    }
    assert.equal(previewKey({ key, target: { isContentEditable: true } }), null);
    assert.equal(previewKey({ key, target: { closest: () => ({}) } }), null);
  }
  for (const key of ['ArrowRight', 'Tab', 'Escape', 'Enter', 'g']) assert.equal(previewKey({ key }), null);
});
