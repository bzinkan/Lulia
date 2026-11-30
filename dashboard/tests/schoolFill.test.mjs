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

test('the copied scores say which class they are from, and the bookmark refuses a page of another subject', () => {
  const copied = scoresForBookmark(preview, { name: '5 Mathematics', subject: 'Mathematics' });
  assert.equal(copied.split('\n')[0], `${FILL_MARK}\tRatios Quiz\t10\t5 Mathematics\tmath`);
  const run = (heading, newest = '') => {
    const boxes = { 'Flint, Maya': { value: '', style: {}, dispatchEvent() {} }, 'Reed, Jordan': { value: '', style: {}, dispatchEvent() {} } };
    let said = '';
    const nodes = { '.lf-close': {}, '.lf-go': {}, '.lf-text': { value: newest ? copied.replace('\tmath', '\tmath\t' + newest) : copied }, '.lf-any': {}, '.lf-body': { set innerHTML(v) { said = v; } } };
    const panel = { style: {}, remove() {}, set innerHTML(v) {}, querySelector: (s) => nodes[s] };
    const table = { querySelectorAll: () => Object.entries(boxes).map(([name, box]) => ({ cells: [{ innerText: name }], querySelector: () => box })) };
    const doc = { getElementById: () => null, createElement: () => panel, body: { appendChild() {}, innerText: '' },
      querySelector: (s) => (s === '#tblAssignmentGrades' ? table : { textContent: 'Ratios Quiz' }),
      querySelectorAll: () => [{ textContent: 'Ratios Quiz' }, { textContent: heading }] };
    new Function('document', 'navigator', 'Event', `(${FILL_SOURCE})()`)(doc, {}, class {});
    nodes['.lf-go'].onclick();
    return { said, values: Object.values(boxes).map((b) => b.value), anyway: () => nodes['.lf-any'].onclick(), now: () => Object.values(boxes).map((b) => b.value) };
  };
  const science = run('Grade 5 Science');
  assert.match(science.said, /Nothing was filled\.<\/b> These scores are from <b>5 Mathematics<\/b>, and this page looks like <b>science/);
  assert.deepEqual(science.values, ['', '']);
  science.anyway();
  assert.deepEqual(science.now(), ['7', '9.5'], 'the teacher can say it is the right class');
  assert.deepEqual(run('Mathematics 5').values, ['7', '9.5']);
  assert.deepEqual(run('Homeroom').values, ['7', '9.5'], 'a page that names no subject is filled as before');
  assert.doesNotMatch(run('Homeroom').said, /older one/);
  assert.match(run('Homeroom', 99).said, /This Lulia bookmark is an older one\. The newest is in Lulia, under Settings\./);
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
  assert.ok(href.length < 9500, `the bookmark is ${href.length} characters`);
});
