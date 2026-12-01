import assert from 'node:assert/strict';
import test from 'node:test';
import { addBox, boxFromDrag, editRows, keptIn, namesForSave, needsLook, nextNumber, pointIn, problem, questionsForSave } from '../src/lib/ownSheets.mjs';

test('a drag makes a box on the page, whichever way it went, and a slip makes none', () => {
  assert.deepEqual(boxFromDrag({ x: 0.6, y: 0.1 }, { x: 0.05, y: 0.02 }), [0.05, 0.02, 0.6, 0.1]);
  assert.deepEqual(boxFromDrag({ x: -0.2, y: 0.02 }, { x: 0.5, y: 1.4 }), [0, 0.02, 0.5, 1]);
  assert.equal(boxFromDrag({ x: 0.3, y: 0.3 }, { x: 0.31, y: 0.5 }), null);
  assert.deepEqual(pointIn({ left: 100, top: 50, width: 200, height: 400 }, 150, 150), { x: 0.25, y: 0.25 });
});

test('the key goes back as numbers, with the teacher told what is wrong', () => {
  const rows = editRows([
    { number: 1, text: '3 + 4', kind: 'short', answer: '7', points: 1 },
    { number: 2, text: 'Explain', kind: 'open', answer: '', points: 2, unsure: 'Needs the book' },
  ]);
  assert.equal(needsLook(rows[0]), false);
  assert.equal(needsLook(rows[1]), true);
  const { questions } = questionsForSave([{ ...rows[0], alternatives: 'seven | 7.0' }, rows[1]]);
  assert.deepEqual(questions[0], { number: 1, text: '3 + 4', kind: 'short', answer: '7', alternatives: ['seven', '7.0'],
    points: 1, uses_picture: false });
  assert.equal(questionsForSave([rows[0], { ...rows[1], number: '1' }]).error, 'Two questions are numbered 1.');
  assert.equal(questionsForSave([{ ...rows[0], points: '0' }]).error, 'Question 1 needs points between 0 and 100.');
  assert.equal(questionsForSave([{ ...rows[0], answer: '' }]).error, 'Give at least one answer, so Lulia has something to grade.');
  assert.equal(questionsForSave([]).error, 'A sheet needs at least one question to grade.');
  assert.equal(nextNumber(rows), 3);
});

test('a refused request says why in the teacher\'s words', () => {
  assert.equal(problem(new Error('Upload 422: {"detail":"A sheet can have up to 10 pages."}'), 'x'), 'A sheet can have up to 10 pages.');
  assert.equal(problem(new Error('API 500: oops'), 'Try again.'), 'Try again.');
});

test('an uploaded sheet says where it is kept', () => {
  const classes = [{ class_id: 'c1', name: '6th Grade Mathematics' }];
  assert.equal(keptIn({ class_id: 'c1' }, classes), 'Kept in 6th Grade Mathematics, under Materials.');
  assert.match(keptIn({ class_id: null }, classes), /in no class yet/);
  assert.match(keptIn({ class_id: 'gone' }, null), /in no class yet/);
});

test('a drawn box takes the place of one it touches on its own page', () => {
  const guess = [{ page: 1, box: [0.1, 0.05, 0.5, 0.1] }, { page: 2, box: [0.1, 0.05, 0.5, 0.1] }];
  const drawn = addBox(guess, 1, [0.08, 0.04, 0.6, 0.12]);
  assert.deepEqual(drawn, [{ page: 1, box: [0.08, 0.04, 0.6, 0.12] }, { page: 2, box: [0.1, 0.05, 0.5, 0.1] }]);
  assert.deepEqual(addBox(drawn, 1, [0.1, 0.5, 0.5, 0.6]).map((b) => [b.page, b.box[1]]), [[1, 0.04], [1, 0.5], [2, 0.05]]);
  assert.equal(addBox(null, 3, [0.1, 0.1, 0.4, 0.2]).length, 1);
});

test('a sheet of several pages is settled only once the teacher has looked at them all', () => {
  const boxes = [{ page: 1, box: [0.1, 0.05, 0.5, 0.1] }];
  assert.deepEqual(namesForSave({ boxes, pages: 4, settled: false, checked: false }), { wait: true });
  assert.deepEqual(namesForSave({ boxes, noName: true, pages: 4, settled: false, checked: false }), { wait: true });
  assert.deepEqual(namesForSave({ boxes, pages: 4, settled: false, checked: true }), { names: boxes });
  assert.deepEqual(namesForSave({ boxes, pages: 4, settled: true, checked: false }), { names: boxes });
  assert.deepEqual(namesForSave({ boxes, pages: 1, settled: false, checked: false }), { names: boxes });
  assert.deepEqual(namesForSave({ boxes: [], noName: true, pages: 4, settled: false, checked: true }), { names: [] });
  assert.match(namesForSave({ boxes: [], pages: 4, settled: false, checked: true }).error, /Draw a box/);
});
