import test from 'node:test';
import assert from 'node:assert/strict';
import {
  approvable, classroomScore, filesToChoose, gradable, gradeEach, gradedSummary, newSubmissions, rowState, scoresSummary, stopsTheRest,
  unsent, watchSummary, workSummary,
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

test('new submissions come first and grade separately from older late copies and started work', () => {
  const rows = [
    row('old', 'ready', { late: true, turned_in: true }),
    row('new', 'ready', { new_submission: 'new', turned_in: true, late: false }),
    row('started', 'ready', { turned_in: false }),
    row('again', 'changed', { new_submission: 'resubmitted', turned_in: true, paper: paper('s', 'approved') }),
    row('same', 'graded', { new_submission: 'resubmitted', turned_in: true, paper: paper('t', 'approved') }),
    row('reclaimed', 'ready', { new_submission: 'new', turned_in: false }),
    row('returned', 'key_changed', { new_submission: 'new', turned_in: true, returned: true }),
  ];
  const recent = newSubmissions(rows);
  assert.deepEqual(recent.rows.map((r) => r.id), ['new', 'again', 'same', 'reclaimed', 'returned', 'old', 'started']);
  assert.deepEqual(recent.toGrade.map((r) => r.id), ['new', 'again']);
  assert.equal(recent.resubmitted, 2);
  assert.equal(rows[0].id, 'old');
  assert.deepEqual(newSubmissions([rows[0], rows[2]]).toGrade, []);
});

test('direct Forms alerts grade matched responses without a Classroom turn-in, even after a return', () => {
  const rows = [
    row('first', 'ready', { turned_in: false, new_submission: 'new' }),
    row('again', 'changed', { turned_in: true, returned: true, new_submission: 'resubmitted', paper: paper('s', 'approved') }),
    row('old', 'ready', { turned_in: true }),
    row('no', 'no_response', { turned_in: true, new_submission: 'new' }),
    row('same', 'graded', { turned_in: true, new_submission: 'new' }),
  ];
  const direct = { kind: 'form', watch: { source: 'forms', shared: true }, form: { loose: [{ response_id: 'unknown' }] } };
  assert.deepEqual(newSubmissions(rows, direct).toGrade.map(p => p.id), ['first', 'again']);
  assert.deepEqual(newSubmissions(rows, { ...direct, kind: 'slides' }).toGrade, []);
  assert.deepEqual(newSubmissions(rows, { ...direct, watch: {} }).toGrade, []);
  assert.deepEqual(newSubmissions(rows, { ...direct, watch: null }).toGrade, []);
});

test('verified Slides answers can be graded before a turn-in or after a return, separately from unfinished copies', () => {
  const rows = [
    row('typed', 'ready', { turned_in: false, direct_submission: true, new_submission: 'new' }),
    row('edited', 'changed', { turned_in: false, returned: true, direct_submission: true, new_submission: 'resubmitted' }),
    row('unchanged', 'graded', { turned_in: false, direct_submission: true, new_submission: 'new' }),
    row('partial', 'ready', { turned_in: false }),
    row('reclaimed', 'changed', { turned_in: false, new_submission: 'new' }),
    row('turned-in', 'ready', { turned_in: true, new_submission: 'resubmitted' }),
    row('blocked', 'needs_file', { turned_in: false, file_ids: ['x'], paper: paper('p', 'approved') }),
  ];
  const detail = { kind: 'slides', watch_enabled: false, watch: { source: 'slides', automatic: true } };
  const recent = newSubmissions(rows, detail);
  assert.deepEqual(recent.toGrade.map(r => r.id), ['typed', 'edited', 'turned-in']);
  assert.equal(recent.resubmitted, 1);
  assert.deepEqual(recent.files, []);
  assert.deepEqual(filesToChoose(rows), ['x']);
  assert.equal(rowState(rows.at(-1), null, 'slides').text, 'Choose this copy');
  assert.equal(rowState(rows[1], null, 'slides').text, 'Changed since graded');
  assert.deepEqual(newSubmissions(rows, { ...detail, watch: {} }).toGrade.map(r => r.id), ['turned-in']);
});

test('automatic Slides checks have no end date even when Drive access is needed', () => {
  const watch = { source: 'slides', automatic: true, until: null, needs_access: 1 };
  assert.deepEqual(watchSummary(watch), { active: true, status: 'Checking hourly', checked: '' });
  assert.deepEqual(watchSummary({ ...watch, consent_required: true }), {
    active: false, status: 'Waiting for permission to check answers', checked: '',
  });
});

test('choosing new work asks only for unopened files for the current turn-ins', () => {
  const rows = [
    row('old', 'needs_file', { turned_in: true, file_ids: ['old'] }),
    row('new', 'needs_file', { turned_in: true, new_submission: 'new', file_ids: ['form'] }),
    row('again', 'needs_file', { turned_in: true, new_submission: 'resubmitted', file_ids: ['form'] }),
    row('missing', 'no_response', { turned_in: true, new_submission: 'new' }),
  ];
  assert.deepEqual(newSubmissions(rows).files, ['form']);
  assert.deepEqual(newSubmissions(rows).toGrade, []);
  assert.deepEqual(filesToChoose(rows), ['old', 'form']);
});

test('an active check can be extended, while an expired or stopped check can be restarted', () => {
  const watch = { until: '2026-12-28T12:00:00Z', last_checked: '2026-12-14T10:36:00Z' };
  const now = Date.parse('2026-12-14T10:40:00Z');
  assert.equal(watchSummary(watch, now).active, true);
  assert.match(watchSummary({ ...watch, source: 'forms' }, now).status, /^Checking Forms until /);
  assert.match(watchSummary(watch, now).checked, /^Last checked /);
  assert.equal(watchSummary(watch, Date.parse(watch.until)).active, false);
  assert.equal(watchSummary(watch, Date.parse(watch.until)).status, 'Checks ended');
  assert.deepEqual(watchSummary({ until: null }, now), { active: false, status: 'Checks stopped', checked: '' });
  assert.deepEqual(watchSummary(null, now), { active: false, status: '', checked: '' });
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

test('a copy not turned in is graded too, and the page says which students did not turn it in', async () => {
  const { choosable, notTurnedInCopy, notTurnedInLine } = await import('../src/lib/classroomGrading.mjs');
  const rows = [row('a', 'ready', { turned_in: true }), row('b', 'ready', { turned_in: false }),
    row('c', 'blank', { turned_in: false }), row('d', 'not_turned_in', { turned_in: false }),
    row('e', 'changed', { turned_in: false, paper: paper('s', 'ready') }), row('f', 'needs_file', { turned_in: false, file_ids: ['f6'] })];
  assert.deepEqual(gradable(rows).map((r) => r.id), ['a', 'b', 'e']);
  assert.deepEqual(filesToChoose(rows), ['f6']);
  assert.equal(workSummary(rows), '1 of 6 turned in · 1 graded');
  assert.equal(rowState(rows[1]).text, 'Ready to grade');
  assert.equal(rowState(rows[2]).text, 'Nothing typed yet');
  assert.equal(rowState(rows[3]).text, 'Not turned in');
  assert.equal(rowState(rows[4]).text, 'Changed since graded');
  assert.deepEqual(rows.filter(notTurnedInCopy).map((r) => r.id), ['b', 'c', 'e', 'f']);
  assert.equal(notTurnedInLine(rows), '4 students have copies but have not turned them in. '
    + 'One copy has nothing typed, so it is not graded and that student stays not turned in.');
  assert.equal(notTurnedInLine([rows[1]]), 'One student has a copy but has not turned it in.');
  assert.equal(notTurnedInLine(rows.slice(0, 1)), '');
  assert.deepEqual(choosable([{ coursework_id: 'a', turned_in: 0, started: 2 }, { coursework_id: 'b', turned_in: 0, started: 0 }])
    .map((i) => i.coursework_id), ['a']);
  const out = { results: { a: { state: 'done', status: 'graded', paper: paper('s', 'ready') }, b: { state: 'done', status: 'blank', paper: null } } };
  assert.equal(gradedSummary(out), '1 paper graded. 1 copy not turned in had nothing typed, so it was not graded.');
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

test('grade several: the address names the chosen assignments, and Select all takes what was turned in', async () => {
  const { choosable, readKeys, splitKey, workKey, MAX_SEVERAL } = await import('../src/lib/classroomGrading.mjs');
  assert.equal(workKey({ course_id: 'c1', coursework_id: 'w-2' }), 'c1.w-2');
  assert.deepEqual(readKeys('c1.w1, c1.w2,c1.w1,,bad,c1.w3.x,c 1.w4,c2.w_5'), ['c1.w1', 'c1.w2', 'c2.w_5']);
  assert.deepEqual(splitKey('c2.w_5'), { course_id: 'c2', coursework_id: 'w_5' });
  assert.equal(readKeys(Array.from({ length: 60 }, (_, i) => `c.w${i}`).join(',')).length, MAX_SEVERAL);
  assert.deepEqual(readKeys(null), []);
  assert.deepEqual(choosable([{ coursework_id: 'a', turned_in: 3 }, { coursework_id: 'b', turned_in: 0 }]).map((i) => i.coursework_id), ['a']);
});

test('grade several: setups first, one a slides file, then each key once, then the rest', async () => {
  const { setupFiles, setupOutcome, setupRuns, severalStages } = await import('../src/lib/classroomGrading.mjs');
  const item = (work, setup, extra = {}) => ({ course_id: 'c', coursework_id: work, setup, turned_in: 2, ...extra });
  const items = [item('a', 'needed', { file_id: 'f1' }), item('b', 'needed', { file_id: 'f1' }), item('c', 'needed', { file_id: 'f2' }),
    item('d', 'key', { assignment_id: 'k1' }), item('e', 'key', { assignment_id: 'k1' }), item('f', null), item('g', null)];
  const stages = severalStages(items, { 'c.g': 'Not wanted' });
  assert.deepEqual(stages.setup.map((i) => i.coursework_id), ['a', 'b', 'c']);
  assert.deepEqual(stages.keys.map((i) => i.coursework_id), ['d']);
  assert.deepEqual(stages.ready.map((i) => i.coursework_id), ['f']);
  assert.deepEqual(setupFiles(items), ['f1', 'f2']);
  // Phase 147: a file Lulia can open already is not asked for again, and when Lulia can open them all there is none.
  assert.deepEqual(setupFiles(items, ['f1']), ['f2']);
  assert.deepEqual(setupFiles(items, ['f1', 'f2']), []);
  assert.deepEqual(setupFiles(items, null), ['f1', 'f2']);
  assert.deepEqual(setupRuns(items).map((r) => r.id), ['c.a', 'c.c']);

  const out = setupOutcome({
    'c.a': { state: 'done' }, 'c.c': { state: 'failed', code: 'no_boxes', why: 'No boxes.' },
    'c.x': { state: 'failed', code: 'needs_file', why: 'Choose it.' }, 'c.y': { state: 'failed', code: 'already_grading', why: 'Busy.' },
  });
  assert.deepEqual(out, { leftOut: { 'c.c': 'No boxes.' }, unopened: ['c.x'], made: 1 });
});

test('the chooser tip says how to select several files, and nothing for one', async () => {
  const { chooserTip } = await import('../src/lib/classroomGrading.mjs');
  assert.equal(chooserTip(0), '');
  assert.equal(chooserTip(1), '');
  assert.match(chooserTip(2), /Shift/);
  assert.match(chooserTip(4), /Shift.*Ctrl/);
});

test('grade several: copies and papers are gathered across the assignments', async () => {
  const { inParts, severalApprovable, severalFiles, severalLine, severalRows } = await import('../src/lib/classroomGrading.mjs');
  const details = {
    'c.a': { papers: [row('s1', 'ready'), row('s2', 'needs_file', { file_ids: ['f1'] }), row('s3', 'graded', { paper: paper('p3', 'ready') })] },
    'c.b': { papers: [row('s1', 'key_changed', { paper: paper('p4', 'approved') }), row('s5', 'needs_file', { file_ids: ['f1', 'f9'] })] },
  };
  assert.deepEqual(severalRows(details).map((r) => [r.id, r.key, r.submission]), [['c.a.s1', 'c.a', 's1'], ['c.b.s1', 'c.b', 's1']]);
  assert.deepEqual(severalRows(details, ['c.b', 'c.gone']).map((r) => r.id), ['c.b.s1']);
  assert.deepEqual(severalFiles(details), ['f1', 'f9']);
  assert.deepEqual(severalApprovable(details), ['p3']);
  assert.deepEqual(inParts([1, 2, 3, 4, 5], 2), [[1, 2], [3, 4], [5]]);
  assert.deepEqual(inParts([], 2), []);

  const item = { course_id: 'c', coursework_id: 'a', setup: null };
  assert.deepEqual(severalLine(item, { detail: details['c.a'] }), { text: '3 of 3 turned in · 1 graded · 1 copy to choose · 1 to grade', tone: 'teal' });
  assert.deepEqual(severalLine(item, { detail: { papers: [row('s3', 'graded', { paper: paper('p3', 'approved') })] } }),
    { text: '1 of 1 turned in · 1 graded · 1 approved', tone: 'green' });
  assert.deepEqual(severalLine(item, { detail: { papers: [row('s3', 'graded', { paper: paper('p3', 'needs_you') }),
    row('s4', 'graded', { paper: paper('p4', 'needs_you') })] } }), { text: '2 of 2 turned in · 2 graded · 2 need you', tone: 'amber' });
  assert.equal(severalLine(item).text, 'Reading the copies…');
  assert.equal(severalLine(item, { failed: 'Gone.' }).text, 'Gone.');
  assert.equal(severalLine({ ...item, setup: 'needed' }, { failed: 'Choose it.' }).text, 'Choose it.');
  assert.deepEqual(severalLine(item, { detail: details['c.a'], notGraded: 2 }),
    { text: '3 of 3 turned in · 1 graded · 1 copy to choose · 1 to grade · 2 not graded: open it to see why', tone: 'amber' });
  assert.equal(severalLine(item, { closed: { why: 'No questions.' } }).text, 'Stopped: No questions.');
  assert.equal(severalLine({ ...item, setup: 'needed' }).text, 'Your own slides · set up first');
  assert.equal(severalLine({ ...item, setup: 'key' }, { detail: details['c.a'] }).text, 'Check the key');
  assert.equal(severalLine(item, { leftOut: 'No boxes.' }).text, 'Left out: No boxes.');
  assert.equal(severalLine(item, { leftOut: true }).text, 'Left out');
});

test('grade several says the copies nobody turned in are graded too', async () => {
  const { notTurnedInToGrade, openedNote, severalLine, severalNotTurnedInLine } = await import('../src/lib/classroomGrading.mjs');
  const item = { course_id: 'c', coursework_id: 'a', setup: null };
  // 3 students: one turned it in, one only opened it, one never opened it (no copy, nothing to grade).
  const some = { papers: [row('s1', 'ready', { turned_in: true }), row('s2', 'ready', { turned_in: false }),
    row('s3', 'not_turned_in', { turned_in: false })] };
  assert.equal(notTurnedInToGrade(some.papers), 1);
  assert.equal(severalLine(item, { detail: some }).text, '1 of 3 turned in · 0 graded · 2 to grade, 1 of them not turned in');
  const none = { papers: [row('s1', 'ready', { turned_in: false }), row('s2', 'changed', { turned_in: false, paper: paper('p', 'ready') })] };
  assert.equal(severalLine(item, { detail: none }).text, '0 of 2 turned in · 1 graded · 2 to grade, not turned in');
  // A copy with nothing typed, and one already graded as it stands, are not "to grade".
  const done = { papers: [row('s1', 'blank', { turned_in: false }), row('s2', 'graded', { turned_in: false, paper: paper('p', 'approved') })] };
  assert.equal(severalLine(item, { detail: done }).text, '0 of 2 turned in · 1 graded · 1 approved');

  assert.equal(severalNotTurnedInLine({ 'c.a': some, 'c.b': none }),
    '3 of these 4 were not turned in. Lulia grades a copy as it is now. One with nothing typed in it is not graded.');
  assert.equal(severalNotTurnedInLine({ 'c.a': some }),
    '1 of these 2 was not turned in. Lulia grades a copy as it is now. One with nothing typed in it is not graded.');
  assert.equal(severalNotTurnedInLine({ 'c.b': none }),
    'None of these 2 copies was turned in. Lulia grades a copy as it is now. One with nothing typed in it is not graded.');
  assert.equal(severalNotTurnedInLine({ 'c.a': { papers: [row('s2', 'ready', { turned_in: false })] } }),
    'This copy was not turned in. Lulia grades a copy as it is now. One with nothing typed in it is not graded.');
  assert.equal(severalNotTurnedInLine({ 'c.a': { papers: [row('s1', 'ready', { turned_in: true })] }, 'c.d': done }), '');
  assert.equal(severalNotTurnedInLine({}), '');

  assert.equal(openedNote({ total: 21, turned_in: 13, started: 8 }), ' · 8 more opened it');
  assert.equal(openedNote({ total: 21, turned_in: 21, started: 0 }), '');
  assert.equal(openedNote({ total: 21, turned_in: 13 }), '');      // an older answer has no `started`
});

test('grade several: an assignment that cannot be graded leaves only its own papers', async () => {
  const { stopsAll } = await import('../src/lib/classroomGrading.mjs');
  const rows = ['a.1', 'a.2', 'a.3', 'b.1', 'b.2'].map((id) => ({ ...row(id, 'ready'), key: id.split('.')[0] }));
  const tried = [];
  const out = await gradeEach(rows, {
    grade: async (r) => { tried.push(r.id); if (r.key === 'a') throw apiError(422, 'no_questions'); return { status: 'graded', paper: paper(r.id, 'ready') }; },
    readError, report: () => {}, limit: 1, group: (r) => r.key,
  });
  assert.deepEqual(tried, ['a.1', 'b.1', 'b.2']);
  assert.deepEqual(out.closed, { a: { why: 'said no_questions', code: 'no_questions', left: 2 } });
  assert.equal(out.left, 0);
  assert.equal(gradedSummary(out),
    '2 papers graded. 1 paper was not graded. 2 papers were left where an assignment could not be graded; it says why below.');

  // A lost connection still ends everything.
  const lost = await gradeEach(rows, {
    grade: async () => { throw apiError(409, 'reconnect'); }, readError, report: () => {}, limit: 1, group: (r) => r.key,
  });
  assert.equal(lost.left, 4);
  assert.deepEqual(lost.closed, {});
  assert.ok(stopsAll(apiError(409, 'reconnect'), 'reconnect'));
  assert.ok(!stopsAll(apiError(422, 'no_questions'), 'no_questions'));
  assert.ok(stopsTheRest(apiError(409, 'setup_needed'), 'setup_needed'));
});

// ---------------------------------------------------------------------------
// Google Forms quizzes (Phase 205)
// ---------------------------------------------------------------------------
test('a Forms quiz speaks of responses, and slides still speak of copies', async () => {
  const { openedNote, severalLine, workLine } = await import('../src/lib/classroomGrading.mjs');
  const quiz = { kind: 'form', course_id: 'c', coursework_id: 'q', setup: null, graded: 0, total: 21, turned_in: 19, started: 0, responses: 20 };
  assert.equal(workLine({ ...quiz, setup: 'needed' }), 'Your own Form · set up grading first');
  assert.equal(workLine({ setup: 'needed', kind: 'slides' }), 'Your own slides · set up grading first');
  assert.equal(openedNote(quiz), ' · 20 responses');
  assert.equal(openedNote({ ...quiz, responses: 1 }), ' · 1 response');
  assert.equal(openedNote({ ...quiz, responses: null }), '');                    // Lulia cannot open the Form yet
  assert.equal(rowState(row('a', 'no_response'), undefined, 'form').text, 'No response with this name');
  assert.equal(rowState(row('a', 'not_turned_in'), undefined, 'form').text, 'No response yet');
  assert.equal(rowState(row('a', 'needs_file'), undefined, 'form').text, 'Lulia cannot open the Form');
  assert.equal(rowState(row('a', 'needs_file'), undefined, 'slides').text, 'Choose this copy');
  assert.equal(rowState(row('a', 'ready'), undefined, 'form').text, 'Turned in');
  assert.equal(severalLine({ ...quiz, setup: 'needed' }).text, 'Your own Form · set up first');
  assert.equal(severalLine(quiz).text, 'Reading the responses…');
});

test('in Grade several, a Form that cannot be opened or has responses to place is said on its line', async () => {
  const { severalFiles, severalLine } = await import('../src/lib/classroomGrading.mjs');
  const item = { kind: 'form', course_id: 'c', coursework_id: 'q', setup: null };
  const shut = { kind: 'form', form: { opened: false, loose: [] }, papers: [row('a', 'needs_file', { file_ids: ['form-1'] })] };
  assert.match(severalLine(item, { detail: shut }).text, /Lulia cannot open the Form/);
  assert.deepEqual(severalFiles({ q: shut, s: { kind: 'slides', papers: [row('b', 'needs_file', { file_ids: ['copy-1'] })] } }), ['copy-1']);
  const open = { kind: 'form', form: { opened: true, loose: [{ response_id: 'r' }] }, papers: [row('a', 'ready')] };
  const line = severalLine(item, { detail: open });
  assert.match(line.text, /1 response to place: open it · 1 to grade/);
  assert.equal(line.tone, 'amber');
});

test('a Form’s key is the choices ticked, and its questions are called questions', async () => {
  const { keyBoxes, keyProblem, keySummary, tickChoice } = await import('../src/lib/classroomGrading.mjs');
  const setup = { slides: [{ slide: 1, boxes: [
    { number: 1, type: 'choice', options: ['igneous', 'sedimentary'], answers: ['igneous'], answer: 'igneous', points: 2, graded: true },
    { number: 2, type: 'multi', options: ['quartz', 'mica', 'shale'], answers: [], answer: '', points: 1, graded: true },
    { number: 3, type: 'text', options: [], answer: 'weathering', points: 1, graded: true },
  ] }] };
  const boxes = keyBoxes(setup);
  assert.deepEqual(boxes.map((b) => b.answers), [['igneous'], [], undefined]);
  assert.equal(keyProblem(boxes, 'form'), 'Pick the right answer for question 2, or untick the question.');
  const ticked = keyBoxes(setup, { 2: { answers: ['quartz', 'mica'] }, 3: { answer: '' } });
  assert.equal(keyProblem(ticked, 'form'), 'Give question 3 an answer, or untick it.');
  const done = keyBoxes(setup, { 2: { answers: ['quartz'] } });
  assert.equal(keyProblem(done, 'form'), '');
  assert.equal(keySummary(done, 'form'), '3 questions graded, 4 points.');
  assert.equal(keyProblem(boxes.map((b) => ({ ...b, graded: false })), 'form'), 'Grade at least one question.');
  assert.deepEqual(tickChoice(['a'], 'b', false), ['b']);
  assert.deepEqual(tickChoice(['a'], 'b', true), ['a', 'b']);
  assert.deepEqual(tickChoice(['a', 'b'], 'a', true), ['b']);
});

test('a response Lulia could not place is offered only to students with none of their own', async () => {
  const { elsewhereLine, responseName, withoutResponse } = await import('../src/lib/classroomGrading.mjs');
  const rows = [row('a', 'ready'), row('b', 'not_turned_in'), row('c', 'no_response'), row('d', 'graded', { paper: paper('s', 'approved') })];
  assert.deepEqual(withoutResponse(rows).map((r) => r.id), ['b', 'c']);
  assert.equal(responseName({ name: 'A-Dawg', email: 'a@x.org' }), 'A-Dawg');
  assert.equal(responseName({ name: null, email: 'a@x.org' }), 'a@x.org');
  assert.equal(responseName({}), 'No name typed');
  assert.equal(elsewhereLine({ elsewhere: [{ class_name: '5th Science', count: 1 }, { class_name: '7th', count: 3 }] }),
    '1 response is from students in 5th Science. 3 responses are from students in 7th.');
  assert.equal(elsewhereLine({ elsewhere: [] }), '');
  assert.equal(elsewhereLine(undefined), '');
});

test('the teacher’s own Forms are asked for apart from the slides files', async () => {
  const { choosable, setupFiles, setupForms, setupOutcome } = await import('../src/lib/classroomGrading.mjs');
  const items = [
    { course_id: 'c', coursework_id: 'a', setup: 'needed', kind: 'slides', file_id: 'f1' },
    { course_id: 'c', coursework_id: 'b', setup: 'needed', kind: 'form', file_id: null, title: 'Cells quiz' },
    { course_id: 'c', coursework_id: 'd', setup: 'needed', kind: 'form', file_id: 'form-1', title: 'Rocks quiz' },
    { course_id: 'c', coursework_id: 'e', setup: 'key', kind: 'form', file_id: 'form-2' },
  ];
  assert.deepEqual(setupFiles(items), ['f1']);
  assert.deepEqual(setupForms(items).map((i) => i.title), ['Cells quiz', 'Rocks quiz']);
  assert.deepEqual(setupForms(items, ['form-1']).map((i) => i.title), ['Cells quiz']);
  assert.deepEqual(setupOutcome({ 'c.b': { state: 'failed', code: 'different_form', why: 'x' } }).unopened, ['c.b']);
  // A quiz with responses can be graded even when nobody pressed Mark as done.
  assert.deepEqual(choosable([{ coursework_id: 'q', turned_in: 0, started: 0, responses: 4 }, { coursework_id: 'z', turned_in: 0, responses: null }])
    .map((i) => i.coursework_id), ['q']);
});
