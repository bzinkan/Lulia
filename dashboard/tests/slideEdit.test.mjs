import assert from 'node:assert/strict';
import test from 'node:test';
import { changeCount, changedWords, slidePayload, stripMarks, wordsOf } from '../src/lib/slideEdit.mjs';
import { partAt } from '../src/lib/sheetEdit.mjs';

const texts = {
  title: 'Area on the Coordinate Plane',
  instructions: 'Type your answer in each box.',
  word_bank: 'vertex · area · perimeter',
  'q:1': 'Find the area of rectangle ABCD.',
  'q:2': 'Find the perimeter.',
  'lesson:slide:0:title': 'Plotting points',
  'lesson:slide:0:line:2': 'Start at the origin.',
};
const editor = {
  title: 'Area on the Coordinate Plane',
  instructions: 'Type your answer in each box.',
  questions: [
    { from: 1, question_text: 'Find the area of rectangle ABCD.', answer: '24 square units', choices: null },
    { from: 2, question_text: 'Find the perimeter.', answer: '20 units', choices: ['20 units', '24 units'],
      evidence_refs: [{ source_id: 'a', start: 1, end: 1 }] },
  ],
};

test('typed words show over the stored ones, and spacing alone is no change', () => {
  const edits = { 'q:1': ' Find the  area of rectangle ABCD. ', title: 'Area and Perimeter' };
  assert.equal(wordsOf(texts, edits, 'title'), 'Area and Perimeter');
  assert.equal(wordsOf(texts, edits, 'q:2'), 'Find the perimeter.');
  assert.deepEqual(changedWords(texts, edits), { title: 'Area and Perimeter' });
  assert.equal(changeCount(texts, edits), 1);
  assert.equal(changeCount(texts, { 'not:a:key': 'x' }), 0);         // a place the page never showed is not a change
  assert.equal(changeCount(null, { title: 'x' }), 0);
});

test('a save sends the sheet as it is, with only the typed words changed', () => {
  const edits = {
    'q:2': 'Find the perimeter of ABCD.',
    word_bank: 'vertex · area',
    'lesson:slide:0:line:2': 'Begin at (0, 0).',
    'lesson:slide:0:title': 'Plotting points',                       // typed the same: not sent
  };
  const body = slidePayload(editor, texts, edits);
  assert.equal(body.on_slides, true);
  assert.equal(body.lulia_adds, 0);
  assert.equal(body.title, editor.title);
  assert.equal(body.instructions, editor.instructions);
  assert.deepEqual(body.questions, [
    { from: 1, question_text: 'Find the area of rectangle ABCD.', answer: '24 square units', choices: null, drop_drawing: false },
    { from: 2, question_text: 'Find the perimeter of ABCD.', answer: '20 units', choices: ['20 units', '24 units'],
      drop_drawing: false, evidence_refs: [{ source_id: 'a', start: 1, end: 1 }] },
  ]);
  assert.deepEqual(body.slide_text, { word_bank: 'vertex · area', 'lesson:slide:0:line:2': 'Begin at (0, 0).' });
});

test('with nothing typed on the lesson, no slide words are sent', () => {
  const body = slidePayload(editor, texts, { title: 'New title' });
  assert.equal(body.title, 'New title');
  assert.equal('slide_text' in body, false);
});

test('the downloaded page carries no marks and keeps every other span', () => {
  const html = '<section class="ss-slide" data-lulia-part="1"><p data-lulia-edit="q:1">Find the area.</p>'
    + '<p>Word bank: <span data-lulia-edit="word_bank">vertex · area</span></p>'
    + '<span class="ss-answer">Type here</span></section>';
  assert.equal(stripMarks(html),
    '<section class="ss-slide"><p>Find the area.</p><p>Word bank: vertex · area</p><span class="ss-answer">Type here</span></section>');
  assert.equal(stripMarks(null), '');
});

test('a click on a slide opens the edit panel at its question or the title', () => {
  const el = (attrs, parent = null) => ({
    tagName: 'DIV', parentElement: parent, querySelectorAll: () => [],
    getAttribute: (name) => attrs[name] ?? null, matches: () => false,
  });
  const body = { tagName: 'BODY' };
  assert.equal(partAt(el({}, el({ 'data-lulia-part': '3' }, body))), 3);
  assert.equal(partAt(el({ 'data-lulia-part': 'title' }, body)), 'title');
  assert.equal(partAt(el({}, body)), null);
});
