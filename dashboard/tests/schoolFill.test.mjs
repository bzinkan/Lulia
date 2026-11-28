import assert from 'node:assert/strict';
import test from 'node:test';
import { FILL_MARK, FILL_SOURCE, bookmarkHref, scoresForBookmark } from '../src/lib/schoolFill.mjs';

// Every name below is made up.
const preview = {
  column: { title: 'Ratios Quiz', possible: 10 },
  rows: [
    { name: 'Flint, Maya', value: '7' },
    { name: 'Morita, Hana', value: '' },
    { name: 'Reed, Jordan', value: '9.5' },
  ],
};

test('Lulia copies a header and one line for each student with a score', () => {
  assert.equal(scoresForBookmark(preview), `${FILL_MARK}\tRatios Quiz\t10\nFlint, Maya\t7\nReed, Jordan\t9.5`);
  assert.equal(scoresForBookmark({ column: { title: 'Lab' }, rows: [] }), `${FILL_MARK}\tLab\t`);
});

test('the bookmark is one self-contained piece of code that never presses save', () => {
  const href = bookmarkHref();
  assert.ok(href.startsWith('javascript:'));
  const code = decodeURIComponent(href.slice('javascript:'.length));
  assert.doesNotThrow(() => new Function(code));                 // it parses on its own, with nothing imported
  const source = FILL_SOURCE;
  assert.doesNotMatch(source, /\bimport\b|\bfetch\(|XMLHttpRequest|\.submit\(|\.click\(\)/);
  assert.doesNotMatch(source, /Save Grades['"]?\)/);              // it names Save Grades only to tell the teacher to press it
  assert.match(source, /input\.points/);                         // only OptionC's Points boxes are filled
  assert.ok(href.length < 8000, `the bookmark is ${href.length} characters`);
});
