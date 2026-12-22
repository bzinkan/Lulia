import assert from 'node:assert/strict';
import test from 'node:test';
import {
  changeZoom, fitPercent, focusPreviewQuestion, maxZoom, previewKey, previewPage, previewPageTop, zoomOptions,
} from '../src/lib/sheetPreview.mjs';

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

test('the reading position follows measured page starts at different scales', () => {
  assert.equal(previewPage([], 0, 0), 0);
  assert.equal(previewPage([10], 60, 1600), 1);
  assert.equal(previewPage([12, 870, 1880], 500, 2320), 1);
  assert.equal(previewPage([12, 870, 1880], 869.5, 2320), 2);
  assert.equal(previewPage([12, 870, 1880], 1600, 2320), 2);
  assert.equal(previewPage([24, 1740, 3760], 3200, 4800), 2);
  assert.equal(previewPage([12, 870, 1880], 2000, 2320), 3);
});

test('short closing pages remain reachable when the end of the preview limits scrolling', () => {
  const pages = [0, 610, 1120, 1290];
  assert.equal(previewPage(pages, 1050, 1050, 1), 4);
  assert.equal(previewPage(pages, 1050, 1050, 3), 3);
  assert.equal(previewPage(pages, 610, 1050, 4), 2);
  assert.equal(previewPage(pages, 0, 0, 3), 3);
  assert.equal(previewPage(pages, 0, 0, 7), 1);
});

test('direct zoom choices include Fit and every larger step without duplicates', () => {
  assert.deepEqual(zoomOptions(36), [36, 50, 75, 100, 125, 150, 175, 200]);
  assert.deepEqual(zoomOptions(75), [75, 100, 125, 150, 175, 200]);
  assert.deepEqual(zoomOptions(100), [100, 125, 150, 175, 200]);
  assert.equal(changeZoom(null, 36, 200), 200);
  assert.equal(changeZoom(200, 36, 100), 100);
  assert.equal(changeZoom(100, 36, 36), null);
  for (const invalid of [25, 66, 225, NaN]) assert.equal(changeZoom(125, 36, invalid), 125);
});

test('a page jump uses measured starts, keeps the first margin and ignores stale destinations', () => {
  assert.equal(previewPageTop([], 1), null);
  const starts = [12, 620.5, 1450, 2160];
  assert.equal(previewPageTop(starts, 4), 2160);
  assert.equal(previewPageTop(starts, 2), 620.5);
  assert.equal(previewPageTop(starts, 1), 0);
  for (const invalid of [0, 5, 1.5, NaN]) assert.equal(previewPageTop(starts, invalid), null);
});

test('only an expanded sheet gets keyboard page turns, leaving inputs and native shortcuts alone', () => {
  const packet = { expanded: true, pageCount: 4 };
  assert.equal(previewKey({ key: 'Escape' }, packet), 'exit');
  assert.equal(previewKey({ key: 'Escape' }, { expanded: true }), 'exit');
  assert.equal(previewKey({ key: 'Escape', defaultPrevented: true }, packet), null);
  for (const [key, action] of [['ArrowLeft', 'previous'], ['ArrowRight', 'next']]) {
    assert.equal(previewKey({ key }, packet), action);
    assert.equal(previewKey({ key }, { expanded: true, pageCount: 1 }), null);
    for (const flag of ['shiftKey', 'altKey', 'ctrlKey', 'metaKey', 'defaultPrevented', 'isComposing']) {
      assert.equal(previewKey({ key, [flag]: true }, packet), null);
    }
    assert.equal(previewKey({ key, target: { isContentEditable: true } }, packet), null);
    assert.equal(previewKey({ key, target: { closest: () => ({}) } }, packet), null);
  }
  for (const key of ['Tab', 'PageUp', 'PageDown', 'ArrowDown', 'ArrowUp']) {
    assert.equal(previewKey({ key }, packet), null);
  }
  assert.equal(previewKey({ key: '+', shiftKey: true }, packet), 'in');
});

test('visual comparison returns both columns to the chosen item at actual size', () => {
  const positions = [];
  const question = { dataset: {}, getBoundingClientRect: () => ({ left: 440, top: 200, width: 250, height: 100 }) };
  const frame = {
    clientHeight: 400,
    contentDocument: {
      documentElement: { clientWidth: 320 },
      querySelector: () => question,
      querySelectorAll: () => [{ textContent: ' 4 ', closest: () => question }],
    },
    contentWindow: { scrollX: 0, scrollY: 0, scrollTo: (...args) => positions.push(args) },
  };
  assert.ok(focusPreviewQuestion(frame, 4));
  assert.deepEqual(positions.pop(), [405, 0]); // Center right column, keep masthead visible.
  assert.equal(question.dataset.luliaQuestionFocus, '');
  const previous = { dataset: { luliaQuestionFocus: '' } };
  frame.contentDocument.querySelector = () => previous;
  assert.ok(focusPreviewQuestion(frame, 4));
  assert.deepEqual(positions.pop(), [405, 176]); // After a jump, show the question above the mobile footer.
  assert.equal(previous.dataset.luliaQuestionFocus, undefined);
  frame.contentDocument.querySelector = () => question;
  Object.assign(frame.contentWindow, { scrollX: 185, scrollY: 620 });
  question.getBoundingClientRect = () => ({ left: 255, top: -420, width: 250, height: 100 });
  assert.ok(focusPreviewQuestion(frame, 4, { align: true }));
  assert.deepEqual(positions.pop(), [405, 176]); // Realign both panes after independent scrolling.
  frame.contentDocument.documentElement.clientWidth = 816;
  assert.ok(focusPreviewQuestion(frame, 4));
  assert.deepEqual(positions.pop(), [0, 0]); // Wide Fit keeps the left edge of the page.
  frame.contentDocument.documentElement.clientWidth = 215;
  assert.ok(focusPreviewQuestion(frame, 4));
  assert.deepEqual(positions.pop(), [428, 0]); // Oversized item starts at its question number.
  question.getBoundingClientRect = () => ({ left: -179, top: 40, width: 185, height: 100 });
  assert.ok(focusPreviewQuestion(frame, 4));
  assert.deepEqual(positions.pop(), [0, 636]);
  assert.equal(focusPreviewQuestion(frame, 14), false);
  assert.equal(question.dataset.luliaQuestionFocus, undefined);
  const legacy = { textContent: '4.', closest: () => question };
  frame.contentDocument.querySelectorAll = selector => selector.includes('.question-number') ? [legacy] : [];
  assert.ok(focusPreviewQuestion(frame, 4));
  assert.deepEqual(positions.pop(), [0, 636]);
  frame.contentDocument.querySelectorAll = () => [legacy, legacy];
  assert.equal(focusPreviewQuestion(frame, 4), false);
  assert.equal(question.dataset.luliaQuestionFocus, undefined);
  assert.equal(focusPreviewQuestion({ contentDocument: null }, 4), false);
  assert.equal(positions.length, 0);
});
