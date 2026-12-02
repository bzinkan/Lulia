import test from 'node:test';
import assert from 'node:assert/strict';
import {
  approvable, classroomScore, filesToChoose, gradable, gradeEach, gradedSummary, rowState, scoresSummary, stopsTheRest, unsent, workSummary,
} from '../src/lib/classroomGrading.mjs';

const paper = (id, review_state, extra = {}) => ({ submission_id: id, review_state, earned: 3, possible: 4, percentage: 75, sent: null, ...extra });
const row = (id, status, extra = {}) => ({ id, name: `Student ${id}`, status, file_ids: [], paper: null, ...extra });
const apiError = (status, code) => Object.assign(new Error('API'), { status, code });
const readError = (error) => ({ code: error.code || '', message: `said ${error.code || 'nothing'}` });

test('only copies Lulia can open and has not graded as they stand are graded', () => {
  const rows = [row('a', 'ready'), row('b', 'needs_file', { file_ids: ['f1', 'f2'] }), row('c', 'graded', { paper: paper('s', 'ready') }),
    row('d', 'changed', { paper: paper('t', 'approved') }), row('e', 'not_turned_in'), row('f', 'no_slides'), row('g', 'needs_file', { file_ids: ['f2'] })];
  assert.deepEqual(gradable(rows).map((r) => r.id), ['a', 'd']);
  assert.deepEqual(filesToChoose(rows), ['f1', 'f2']);
  assert.deepEqual(approvable(rows), ['s']);
  assert.equal(workSummary(rows), '6 of 7 turned in · 2 graded · 1 approved');
  assert.deepEqual(gradable(undefined), []);
});

test('a row says what its student did and what is left to do', () => {
  assert.equal(rowState(row('a', 'ready')).text, 'Turned in');
  assert.equal(rowState(row('a', 'needs_file')).text, 'Choose this copy');
  assert.equal(rowState(row('a', 'not_turned_in')).text, 'Not turned in');
  assert.equal(rowState(row('a', 'graded', { paper: paper('s', 'needs_you') })).text, 'Needs you');
  assert.equal(rowState(row('a', 'changed', { paper: paper('s', 'approved') })).text, 'Turned in again');
  assert.equal(rowState(row('a', 'ready'), { state: 'failed', why: 'No.' }).text, 'No.');
});

test('a score goes out of the points the assignment has in Classroom', () => {
  assert.equal(classroomScore(paper('s', 'approved'), 10), 7.5);
  assert.equal(classroomScore(paper('s', 'approved', { earned: 1, possible: 3 }), 10), 3.33);
  assert.equal(classroomScore(paper('s', 'approved'), null), null);
  const rows = [row('a', 'graded', { paper: paper('a', 'approved') }), row('b', 'graded', { paper: paper('b', 'approved', { sent: 7.5 }) }),
    row('c', 'graded', { paper: paper('c', 'approved', { sent: 5 }) }), row('d', 'graded', { paper: paper('d', 'ready') })];
  assert.deepEqual(unsent(rows, 10).map((r) => r.id), ['a', 'c']);
});

test('papers are graded a few at a time, and one that fails does not stop the rest', async () => {
  let running = 0;
  let most = 0;
  const reports = [];
  const out = await gradeEach(['a', 'b', 'c', 'd', 'e'].map((id) => row(id, 'ready')), {
    grade: async (r) => {
      running += 1; most = Math.max(most, running);
      await new Promise((done) => setTimeout(done, 2));
      running -= 1;
      if (r.id === 'b') throw apiError(422, 'not_the_slides');
      return { status: r.id === 'c' ? 'unchanged' : 'graded', paper: paper(r.id, r.id === 'd' ? 'needs_you' : 'ready') };
    },
    readError, report: (id, result) => reports.push([id, result.state]), limit: 2,
  });
  assert.equal(most, 2);
  assert.equal(out.left, 0);
  assert.deepEqual(Object.keys(out.results).sort(), ['a', 'b', 'c', 'd', 'e']);
  assert.equal(reports.filter(([, state]) => state === 'grading').length, 5);
  assert.equal(gradedSummary(out), '3 papers graded, 1 of them needs you. 1 paper has not changed since it was graded. 1 paper was not graded.');
});

test('a lost connection ends the run and leaves the rest for later', async () => {
  const tried = [];
  const out = await gradeEach(['a', 'b', 'c', 'd'].map((id) => row(id, 'ready')), {
    grade: async (r) => { tried.push(r.id); throw apiError(409, 'reconnect'); }, readError, report: () => {}, limit: 1,
  });
  assert.deepEqual(tried, ['a']);
  assert.equal(out.left, 3);
  assert.match(gradedSummary(out), /Lulia stopped before the other 3: said reconnect/);
  assert.ok(stopsTheRest(new Error('offline'), ''));
  assert.ok(!stopsTheRest(apiError(409, 'needs_file'), 'needs_file'));
});

test('stopping leaves what was not started', async () => {
  let stop = false;
  const out = await gradeEach(['a', 'b', 'c'].map((id) => row(id, 'ready')), {
    grade: async () => { stop = true; return { status: 'graded', paper: paper('x', 'ready') }; },
    readError, report: () => {}, stopped: () => stop, limit: 1,
  });
  assert.equal(out.left, 2);
  assert.equal(gradedSummary(out), '1 paper graded. 2 left to grade.');
});

test('what was sent to Classroom is said plainly', () => {
  assert.equal(scoresSummary({ sent: 2, same: 1, kept: [] }),
    '2 scores sent to Classroom as draft grades. Students see nothing until you return the work there. 1 score was already there.');
  assert.equal(scoresSummary({ sent: 0, same: 0, kept: [] }), 'No scores were sent.');
});

test('the teacher’s own slides say what they wait for, and a changed key can be graded again', async () => {
  const { keyBoxes, keyProblem, keySummary, workLine } = await import('../src/lib/classroomGrading.mjs');
  assert.equal(workLine({ setup: 'needed' }), 'Your own slides · set up grading first');
  assert.equal(workLine({ setup: 'key' }), 'Check the key to start grading');
  assert.equal(workLine({ setup: null, graded: 3, approved: 1 }), '3 graded, 1 approved');
  assert.deepEqual(gradable([row('a', 'key_changed'), row('b', 'graded')]).map((r) => r.id), ['a']);
  assert.equal(rowState(row('a', 'key_changed', { paper: paper('s', 'approved') })).text, 'Key changed');

  const setup = { slides: [
    { slide: 2, boxes: [{ number: 1, label: 'An apple falls', answer: 'gravity', kind: 'exact', points: 1, graded: true, alternatives: ['grav'] },
      { number: 2, label: 'Explain:', answer: '', kind: 'open', points: 2, graded: true, alternatives: [] }] },
    { slide: 3, boxes: [{ number: 3, label: 'GCF:', answer: '6', kind: 'exact', points: 1, graded: true, alternatives: [] }] },
  ] };
  let boxes = keyBoxes(setup);
  assert.deepEqual(boxes.map((b) => [b.number, b.answer, b.points, b.graded]), [[1, 'gravity', 1, true], [2, '', 2, true], [3, '6', 1, true]]);
  assert.deepEqual(boxes[0].alternatives, ['grav']);
  assert.equal(keyProblem(boxes), 'Give box 2 an answer, or untick it.');
  boxes = keyBoxes(setup, { 2: { answer: 'Gravity pulls both the same', points: '3' }, 3: { graded: false, points: '' } });
  assert.equal(keyProblem(boxes), '');
  assert.equal(boxes[1].points, 3);
  assert.equal(boxes[2].points, 1);
  assert.equal(keySummary(boxes), '2 boxes graded, 4 points.');
  assert.equal(keyProblem(keyBoxes(setup, { 1: { graded: false }, 2: { graded: false }, 3: { graded: false } })), 'Grade at least one box.');
});
