import test from 'node:test';
import assert from 'node:assert/strict';
import {
  answerQuestion, freeNumbers, mergeClassroom, movedNumbers, putBack, renumber, saveHolds, savePayload, toRow,
} from '../src/lib/classList.mjs';
import { nameParts, nearlySame, nearPairs } from '../src/lib/nameMatch.mjs';

const saved = (list) => list.map(([n, name, id]) => toRow({ class_number: n, display_name: name, student_id: id ?? `id-${n}` }));

test('two spellings of one name are nearly the same, and different children are not', () => {
  assert.ok(nearlySame("Kay'den Parks", "Kae'den Parks"));
  assert.ok(nearlySame('Nichole Wills', 'Nicole Wills'));
  assert.ok(nearlySame('Alex Moreno', 'Alexander Moreno'));
  assert.ok(nearlySame('Cameron Roscoe-Powell', 'Cameron Roscoe'));
  assert.ok(nearlySame('Mi-Kalah Lewes', "Mi'Kalah Lewes"));
  assert.ok(nearlySame('Keith Jonson III', 'Keith Johnson'));
  assert.ok(nearlySame('Parks, Kaeden', "Kay'den Parks"));
  assert.ok(!nearlySame('Ava Gray', 'Ayden Gray'), 'brothers and sisters share a last name');
  assert.ok(!nearlySame('Ava Gray', 'Ava Grant'));
  assert.ok(!nearlySame('Jo Smith', 'Bo Smith'), 'a short first name must be the same');
  assert.ok(!nearlySame('Madison', 'Madisen'), 'one word says too little');
  assert.deepEqual(nameParts('Keith Johnson III'), { first: 'keith', last: 'johnson', lastParts: ['johnson'], single: false });
});

test('a pair is suggested only when each name has one candidate', () => {
  const left = ['Jaden Cole', 'Nichole Wills'];
  const right = ['Jayden Cole', 'Jaiden Cole', 'Nicole Wills'];
  assert.deepEqual(nearPairs(left, right, (x) => x, (x) => x), [['Nichole Wills', 'Nicole Wills']]);
  assert.deepEqual(nearPairs(left, right, (x) => x, (x) => x, (l, r) => r === 'Nicole Wills'), []);
});

test('renumbering closes the gap or goes A to Z by last name, and keeps every id', () => {
  const rows = saved([[2, 'Ben Cole'], [3, 'Ana Diaz'], [5, 'Cara Ames'], [6, '']]);
  const closed = renumber(rows, 'order');
  assert.deepEqual(closed.map((r) => [r.class_number, r.student_id]), [[1, 'id-2'], [2, 'id-3'], [3, 'id-5'], [4, 'id-6']]);
  const az = renumber(rows, 'last');
  assert.deepEqual(az.map((r) => [r.class_number, r.display_name]), [[1, 'Cara Ames'], [2, 'Ben Cole'], [3, 'Ana Diaz'], [4, '']]);
  assert.deepEqual(movedNumbers(closed).map((r) => r.student_id), ['id-2', 'id-3', 'id-5', 'id-6']);
  assert.deepEqual(movedNumbers(rows), []);
});

test('what is saved names each student kept, and a number given to a different child is new', () => {
  const rows = saved([[1, 'Ana Diaz'], [2, 'Ben Cole']]);
  rows[1] = { ...rows[1], display_name: 'Dev Bose', who: 'new' };
  rows.push({ ...toRow({ class_number: 3, display_name: 'Eli Fox' }), student_id: null });
  assert.deepEqual(savePayload(rows), { keeps_ids: true, students: [
    { class_number: 1, display_name: 'Ana Diaz', student_id: 'id-1' },
    { class_number: 2, display_name: 'Dev Bose' },
    { class_number: 3, display_name: 'Eli Fox' },
  ] });
});

test('updating from Classroom keeps who is in both, adds the rest, takes off the others, and asks about a near name', () => {
  const rows = saved([[1, 'Ana Diaz'], [2, 'Nichole Wills'], [4, 'Ben Cole'], [5, '']]);
  const people = ['Ben Cole', 'ana diaz', 'Nicole Wills', 'Dev Bose'].map((name) => ({ name }));
  const merged = mergeClassroom(rows, people);
  assert.deepEqual(merged.rows.map((r) => [r.class_number, r.display_name, r.student_id]),
    [[1, 'Ana Diaz', 'id-1'], [2, 'Nichole Wills', 'id-2'], [4, 'Ben Cole', 'id-4'], [6, 'Dev Bose', null]]);
  assert.deepEqual(merged.removed.map((r) => r.class_number), [5]);
  assert.deepEqual(merged.added, ['Dev Bose']);
  assert.deepEqual(merged.questions, [{ key: 'id-2', name: 'Nichole Wills', classroom: 'Nicole Wills' }]);
  const same = answerQuestion(merged.rows, merged.removed, merged.questions[0], true);
  assert.equal(same.rows, merged.rows);
  const two = answerQuestion(merged.rows, merged.removed, merged.questions[0], false);
  assert.deepEqual(two.rows.map((r) => [r.class_number, r.display_name]),
    [[1, 'Ana Diaz'], [4, 'Ben Cole'], [6, 'Dev Bose'], [7, 'Nicole Wills']]);
  assert.deepEqual(two.removed.map((r) => r.student_id), ['id-5', 'id-2']);
});

test('remove everyone, then update from Classroom: each student comes back with their own record', () => {
  const offList = saved([[2, 'Ben Cole'], [3, 'Ana Diaz']]);
  const merged = mergeClassroom([], [{ name: 'Ana Diaz' }, { name: 'Ben Cole' }, { name: 'Cara Ames' }], offList);
  assert.deepEqual(merged.restored.map((r) => r.student_id), ['id-2', 'id-3']);
  assert.deepEqual(merged.rows.map((r) => [r.class_number, r.display_name, r.student_id]),
    [[2, 'Ben Cole', 'id-2'], [3, 'Ana Diaz', 'id-3'], [4, 'Cara Ames', null]]);
});

test('after remove everyone, a near spelling is still asked about, never added as someone new', () => {
  const offList = saved([[1, 'Ana Diaz'], [2, 'Nichole Wills']]);
  const merged = mergeClassroom([], [{ name: 'Ana Diaz' }, { name: 'Nicole Wills' }], offList);
  assert.deepEqual(merged.added, []);
  assert.deepEqual(merged.questions, [{ key: 'id-2', name: 'Nichole Wills', classroom: 'Nicole Wills' }]);
  assert.deepEqual(merged.rows.map((r) => [r.class_number, r.student_id]), [[1, 'id-1'], [2, 'id-2']]);
  assert.deepEqual(merged.restored.map((r) => r.student_id), ['id-1', 'id-2']);
});

test('a student put back keeps their number unless the draft gave it away', () => {
  const rows = saved([[1, 'Ana Diaz']]);
  assert.equal(putBack(rows, saved([[2, 'Ben Cole']])[0]).at(-1).class_number, 2);
  assert.equal(putBack(rows, saved([[1, 'Ben Cole', 'id-b']])[0]).at(-1).class_number, 2);
  assert.deepEqual(freeNumbers([1, 2, 5], 3), [6, 7, 8]);
  assert.deepEqual(freeNumbers(Array.from({ length: 98 }, (_, i) => i + 2), 2), [1]);
});

test('a grey Save list always says why, in page order, and names the student', () => {
  const rows = saved([[1, 'Ana Diaz'], [2, 'Nichole Wills'], [3, 'Ben Cole'], [4, '']]);
  assert.deepEqual(saveHolds(rows), []);
  rows[1] = { ...rows[1], display_name: 'Nicole Wills' };
  rows[2] = { ...rows[2], class_number: '' };
  rows[3] = { ...rows[3], class_number: '' };
  rows.push({ ...toRow({ class_number: 1, display_name: 'Eli Fox' }), student_id: null });
  rows.push({ ...toRow({ class_number: 150, display_name: '' }), student_id: null });
  const questions = [{ key: 'id-9', name: 'Kay Parks', classroom: "Kae'den Parks" }];
  assert.deepEqual(saveHolds(rows, questions).map((h) => [h.row, h.focus, h.text]), [
    [-1, 'question', "Answer the question about Kae'den Parks at the top of the list"],
    [1, 'who', 'Under Nicole Wills, choose Same student, new spelling or New student'],
    [2, 'number', 'Give Ben Cole a class number'],
    [3, 'number', 'Give the student who was #4 a class number'],
    [4, 'number', '#1 is on two students, Ana Diaz and Eli Fox: give one of them another number'],
    [5, 'number', 'Class numbers go from 0 to 99, so change 150'],
  ]);
  rows[1] = { ...rows[1], who: 'same' };
  assert.equal(saveHolds(rows).some((h) => h.focus === 'who'), false, 'an answered name no longer holds the list');
});

test('a new row with no name and no number is left off, as Save list leaves it off', () => {
  const rows = [...saved([[1, 'Ana Diaz']]), { ...toRow({ class_number: '', display_name: '' }), student_id: null }];
  assert.deepEqual(saveHolds(rows), []);
  assert.equal(savePayload(rows).students.length, 1);
  assert.equal(saveHolds([{ ...rows[0], class_number: '2.5' }])[0].text, 'Class numbers go from 0 to 99, so change 2.5 for Ana Diaz');
});
