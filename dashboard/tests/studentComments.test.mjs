import assert from 'node:assert/strict';
import test from 'node:test';
import { commentLabel, commentToSave, draftNote } from '../src/lib/studentComments.mjs';

test('the box says who wrote the comment', () => {
  assert.equal(commentLabel('lulia'), "Lulia's draft");
  assert.equal(commentLabel('teacher'), 'Your comment');
  assert.equal(commentLabel(null), 'Your comment');
});

test('a comment is saved only when its words change', () => {
  assert.equal(commentToSave('Add only the tops.', ''), 'Add only the tops.');
  assert.equal(commentToSave('  Add only   the tops. ', 'Add only the tops.'), null);
  assert.equal(commentToSave('', 'Add only the tops.'), '');            // an emptied box removes it
  assert.equal(commentToSave('', ''), null);
  assert.equal(commentToSave(undefined, null), null);
});

test('what Draft comments did, in one line', () => {
  assert.equal(draftNote({ answers: 0, groups: 0, drafted: 0, papers: 0, left: 0 }),
    'Nothing to draft: no answer on these papers lost points without a comment.');
  assert.equal(draftNote({ answers: 9, groups: 4, drafted: 8, papers: 6, left: 1 }),
    'Lulia drafted 8 comments on 6 papers; 1 answer is left for you to write. Read them before you hand papers back.');
  assert.equal(draftNote({ answers: 1, groups: 1, drafted: 1, papers: 1, left: 0 }),
    'Lulia drafted 1 comment on 1 paper. Read them before you hand papers back.');
  assert.equal(draftNote({ answers: 2, groups: 1, drafted: 0, papers: 0, left: 2 }),
    'Lulia drafted no comments; 2 answers are left for you to write. Read them before you hand papers back.');
});
