import assert from 'node:assert/strict';
import test from 'node:test';
import {
  addRow, bringBack, caution, countOf, dirty, moveRow, numbersOf, oneFewer, partAt, payload, problem, removeRow, startRows, writeItMyself,
} from '../src/lib/sheetEdit.mjs';

const start = () => startRows([
  { from: 1, question_text: '2/7 + 3/7 =', answer: '5/7', choices: null, drawing: null },
  { from: 2, question_text: 'Which is larger?', answer: '3/4', choices: ['3/4', '1/2'], drawing: 'picture_choice' },
  { from: 3, question_text: 'Use the bars.', answer: '9/8', choices: null, drawing: 'fraction_bar' },
]);
const words = { title: 'Adding Fractions', instructions: 'Show your work.' };

test('the sheet as it opened is not a change', () => {
  const rows = start();
  assert.equal(countOf(rows), 3);
  assert.equal(dirty(rows, rows, words, { ...words, title: ' Adding  Fractions ' }), false);
  assert.deepEqual(payload(rows, words).questions[1], {
    from: 2, question_text: 'Which is larger?', answer: '3/4', choices: ['3/4', '1/2'], drop_drawing: false,
  });
  assert.equal(payload(rows, words).lulia_adds, 0);
});

test('editing only a citation marks the sheet dirty and moves it with its question', () => {
  const refs = [{ source_id: 'doc-a', start: 1, end: 2 }];
  const rows = startRows([{ from: 1, question_text: 'Where?', answer: 'Here', evidence_refs: refs },
    { from: 2, question_text: 'When?', answer: 'Soon', evidence_refs: refs }]);
  const revised = [{ ...rows[0], evidence: [{ ...refs[0], start: 2, quote: 'here' }] }, rows[1]];
  assert.equal(dirty(revised, rows, words, words), true);
  assert.deepEqual(payload(moveRow(revised, 'q1', 1), words).questions.map(q => q.evidence_refs),
    [refs, revised[0].evidence]);
});

test('removing renumbers, can be undone, and never empties the sheet', () => {
  const rows = start();
  const less = removeRow(rows, 'q1');
  assert.equal(countOf(less), 2);
  assert.deepEqual(numbersOf(less), { q2: 1, q3: 2 });
  assert.deepEqual(payload(less, words).questions.map(q => q.from), [2, 3]);
  assert.equal(dirty(less, rows, words, words), true);
  assert.equal(dirty(bringBack(less, 'q1'), rows, words, words), false);
  const one = oneFewer(oneFewer(rows));
  assert.equal(countOf(one), 1);
  assert.equal(countOf(oneFewer(one)), 1);
  assert.equal(removeRow(one, 'q1'), one);
});

test('adding asks Lulia for a question or gives the teacher an empty one', () => {
  const rows = addRow(addRow(start(), 'lulia'), 'mine');
  assert.equal(countOf(rows), 5);
  const [lulia, mine] = rows.slice(3);
  assert.equal(problem(lulia), null);
  assert.match(problem(mine), /Write the question/);
  assert.equal(payload(rows, words).lulia_adds, 1);
  assert.equal(payload(rows, words).questions.length, 4);
  const own = writeItMyself(rows, lulia.key);
  assert.equal(payload(own, words).lulia_adds, 0);
  assert.equal(countOf(oneFewer(rows)), 4);                  // one fewer takes the newest first
  assert.equal(oneFewer(rows).some(r => r.key === mine.key), false);
});

test('a question with no answer stops the save, and a reworded one is worth a look', () => {
  const [first, second] = start();
  assert.match(problem({ ...first, answer: ' ' }), /answer/);
  assert.match(problem({ ...first, text: '' }), /Write the question/);
  assert.match(problem({ ...second, choices: 'only one' }), /two choices/);
  assert.match(caution({ ...first, text: '3/9 + 4/9 =' }), /answer is still right/);
  assert.equal(caution({ ...first, text: '3/9 + 4/9 =', answer: '7/9' }), null);
  assert.equal(caution(first), null);
});

test('moving a question skips the removed ones', () => {
  const rows = moveRow(removeRow(start(), 'q2'), 'q3', -1);
  assert.deepEqual(payload(rows, words).questions.map(q => q.from), [3, 1]);
  assert.equal(moveRow(rows, 'q3', -1), rows);
  assert.equal(dirty(rows, start(), words, words), true);
});

test('a click on the drawn sheet finds its question', () => {
  // The little of the DOM partAt reads: parents, class lookups and a match.
  const node = (tag, cls, text, children = []) => {
    const el = {
      tagName: tag, cls, textContent: text, children, parentElement: null,
      matches: (q) => q.split(',').some((s) => { const t = s.trim(); return t.startsWith('.') ? cls.includes(t.slice(1)) : t.toUpperCase() === tag; }),
      querySelectorAll: (q) => children.flatMap((c) => [...(c.matches(q) ? [c] : []), ...c.querySelectorAll(q)]),
    };
    children.forEach((c) => { c.parentElement = el; });
    return el;
  };
  const text2 = node('SPAN', ['question-text'], 'Why?');
  const num2 = node('SPAN', ['qnum'], '2');
  const q2 = node('DIV', ['question'], '', [node('DIV', [], '', [num2, text2])]);
  const q1 = node('DIV', ['question'], '', [node('SPAN', ['qnum'], '1')]);
  const heading = node('H1', [], 'Title');
  const directions = node('DIV', ['instructions'], 'Show your work.');
  node('BODY', [], '', [node('DIV', ['page'], '', [heading, directions, q1, q2])]);
  assert.equal(partAt(text2), 2);
  assert.equal(partAt(num2), 2);
  assert.equal(partAt(heading), 'title');
  assert.equal(partAt(directions), 'instructions');
  assert.equal(partAt(q1.parentElement), null);               // the page itself is no one question
});
