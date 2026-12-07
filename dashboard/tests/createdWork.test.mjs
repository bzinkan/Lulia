import assert from 'node:assert/strict';
import test from 'node:test';
import { PAGE_SIZE, moreLabel, workSections } from '../src/lib/createdWork.mjs';

// Newest first, as GET /library/work returns them.
const item = (n, category, more) => ({
  id: `${category}-${n}`, title: `${category} ${n}`, label: category === 'slides' ? 'Student slides' : 'Worksheet',
  category, ...more,
});
const slides = Array.from({ length: 15 }, (_, n) => item(n, 'slides'));
const sheets = Array.from({ length: 3 }, (_, n) => item(n, 'print'));
const plan = item(0, 'plans', { label: 'Weekly plan' });

test('newer slides never push a class\'s worksheets out of the list', () => {
  const { sections } = workSections([...slides, plan, ...sheets]);
  assert.deepEqual(sections.map(s => s.id), ['print', 'slides', 'plans']);
  assert.equal(sections[0].entries.length, 3);
  assert.equal(sections[0].hidden, 0);
  assert.equal(sections[1].entries.length, PAGE_SIZE);
  assert.equal(sections[1].hidden, 3);
  assert.equal(sections[2].entries.length, 1);
});

test('each kind has its own Show more', () => {
  const many = [...slides, ...Array.from({ length: 30 }, (_, n) => item(n, 'print'))];
  const first = workSections(many);
  assert.equal(moreLabel(first.sections[0]), 'Show 12 more');
  assert.equal(moreLabel(first.sections[1]), 'Show 3 more');
  const more = workSections(many, { shown: { print: PAGE_SIZE * 2 } });
  assert.equal(more.sections[0].entries.length, 24);
  assert.equal(moreLabel(more.sections[0]), 'Show 6 more');
  assert.equal(more.sections[1].entries.length, PAGE_SIZE, 'showing more worksheets leaves the slides as they were');
});

test('the type menu and the search narrow the sections', () => {
  const all = [...slides, plan, ...sheets];
  const print = workSections(all, { category: 'print' });
  assert.deepEqual(print.sections.map(s => s.id), ['print']);
  assert.equal(print.matching, 3);
  const found = workSections(all, { search: '  SLIDES 1' });
  assert.deepEqual(found.sections.map(s => s.id), ['slides']);
  assert.deepEqual(found.sections[0].entries.map(e => e.id), ['slides-1', 'slides-10', 'slides-11', 'slides-12', 'slides-13', 'slides-14']);
  assert.equal(workSections(all, { search: 'weekly plan' }).sections[0].id, 'plans');
  assert.deepEqual(workSections(all, { search: 'nothing like this' }), { matching: 0, sections: [] });
});

test('an empty list has no sections', () => {
  assert.deepEqual(workSections([]), { matching: 0, sections: [] });
});
