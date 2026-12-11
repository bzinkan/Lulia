import assert from 'node:assert/strict';
import test from 'node:test';
import {
  forward, lowScore, queueOrder, questionWords, reviewKey, rowReason, sheetDone, sheetsOf, startReviewing,
} from '../src/lib/reviewQueue.mjs';

const paper = (id, extra = {}) => ({
  submission_id: id, assignment_id: 'poem', assignment_title: 'Find the Words', class_id: 'c1', student_id: `s-${id}`,
  review_state: 'needs_you', submission_method: 'classroom_slides', created_at: '2026-12-09T14:00:00Z', ...extra,
});

test('a sheet lists its papers in the order its queue walks them', () => {
  // Brian's list was newest first (#4, #14, #8 ...), while Approve and next went #1, #2, #3.
  const rows = [
    paper('stephen', { class_number: 4 }),
    paper('nyla', { class_number: 14 }),
    paper('kynedi', { class_number: 1 }),
    paper('journee', { class_number: null }),
    paper('ready', { class_number: 2, review_state: 'ready' }),
    paper('done', { class_number: 3, review_state: 'approved' }),
  ];
  assert.deepEqual(queueOrder(rows).map((r) => r.submission_id), ['kynedi', 'stephen', 'nyla', 'journee', 'ready', 'done']);
  const two = queueOrder([paper('b', { class_number: 5, created_at: '2026-12-09T15:00:00Z' }), paper('a', { class_number: 5 })]);
  assert.deepEqual(two.map((r) => r.submission_id), ['a', 'b']);       // the same number: the older paper first
});

test('papers become one card a sheet, with what waits on it and where its queue starts', () => {
  const rows = [
    paper('p1', { class_number: 2, percentage: 60 }),
    paper('p2', { class_number: 1, percentage: 90 }),
    paper('p3', { class_number: 3, review_state: 'ready', percentage: '75.0' }),
    paper('p4', { class_number: 4, review_state: 'approved', percentage: null }),
    paper('q1', { assignment_id: 'fractions', assignment_title: 'Fractions', created_at: '2026-12-08T10:00:00Z' }),
  ];
  const [poem, fractions] = sheetsOf(rows);
  assert.equal(poem.title, 'Find the Words');
  assert.deepEqual([poem.needs, poem.ready, poem.approved, poem.waiting], [2, 1, 1, 3]);
  assert.equal(poem.firstId, 'p2');
  assert.deepEqual(poem.readyIds, ['p3']);
  assert.equal(poem.average, 75);
  assert.deepEqual(poem.methods, ['classroom_slides']);
  assert.equal(fractions.firstId, 'q1');
  const start = startReviewing([poem, fractions]);
  assert.deepEqual(start, { href: '/grades/p2', papers: 4, sheets: 2 });
});

test('legacy rows use the effective class and availability includes approved items outside the list', () => {
  const [sheet] = sheetsOf([
    paper('legacy', { class_id: null, effective_class_id: 'c1', has_approved_item_marks: true }),
    paper('new', { class_id: 'c1', has_approved_item_marks: true }),
  ]);
  assert.equal(sheet.rows.length, 2);
  assert.equal(sheet.approved, 0);
  assert.equal(sheet.hasApprovedItemMarks, true);
});

test('a sheet with papers waiting comes before one that is done, then the newest first', () => {
  const rows = [
    paper('old', { assignment_id: 'old', created_at: '2026-12-01T10:00:00Z' }),
    paper('done', { assignment_id: 'done', review_state: 'approved', created_at: '2026-12-09T10:00:00Z' }),
    paper('new', { assignment_id: 'new', created_at: '2026-12-08T10:00:00Z' }),
  ];
  assert.deepEqual(sheetsOf(rows).map((s) => s.assignment_id), ['new', 'old', 'done']);
  // The same sheet printed for two classes is two queues, so two cards.
  assert.equal(sheetsOf([paper('a'), paper('b', { class_id: 'c2' })]).length, 2);
  assert.equal(startReviewing(sheetsOf([paper('x', { review_state: 'approved' })])), null);
  assert.equal(startReviewing([]), null);
});

test('each row says what is left on it, and whether that stops approval', () => {
  assert.deepEqual(rowReason(paper('a', { open_questions: [3] })), { text: 'Question 3 needs your mark', blocks: true });
  assert.deepEqual(rowReason(paper('a', { open_questions: [3, 7] })), { text: 'Questions 3 and 7 need your mark', blocks: true });
  assert.deepEqual(rowReason(paper('a', { student_id: null, open_questions: [3] })), { text: 'Say whose paper this is', blocks: true });
  assert.deepEqual(rowReason(paper('a', { check_questions: [2, 5] })), { text: 'Check questions 2 and 5', blocks: false });
  assert.deepEqual(rowReason(paper('a', { check_questions: [4] })), { text: 'Check question 4', blocks: false });
  assert.deepEqual(rowReason(paper('a')), { text: 'Nothing left to check', blocks: false });
  assert.deepEqual(rowReason(paper('a', { review_state: 'ready' })), { text: 'Nothing to question', blocks: false });
  assert.equal(rowReason(paper('a', { review_state: 'approved', check_questions: [1] })), null);
  assert.equal(questionWords([1, 2, 3, 4, 5, 6]), 'Questions 1, 2, 3 and 3 more');
  assert.equal(questionWords([1, 2, 3, 4]), 'Questions 1, 2, 3 and 4');
  assert.equal(questionWords([]), '');
});

test('only a score under 70% is coloured', () => {
  assert.equal(lowScore(20), true);
  assert.equal(lowScore('69.5'), true);
  assert.equal(lowScore(70), false);
  assert.equal(lowScore(90), false);
  assert.equal(lowScore(null), false);
});

test('Skip goes to the next paper waiting, then to the next sheet', () => {
  const sheet = { assignment_id: 'fractions', title: 'Fractions', waiting: 4, first_id: 'q1' };
  assert.deepEqual(forward({ next_id: 'p2', next_sheet: sheet }), { href: '/grades/p2', sheet: null });
  assert.deepEqual(forward({ next_id: null, next_sheet: sheet }), { href: '/grades/q1', sheet });
  assert.equal(forward({ next_id: null, next_sheet: null }), null);
  assert.equal(forward(), null);
});

test('a sheet is done when its last paper is approved', () => {
  assert.equal(sheetDone({ review_state: 'approved', next_id: null, waiting: 0 }), true);
  assert.equal(sheetDone({ review_state: 'approved', next_id: 'p2', waiting: 1 }), false);
  assert.equal(sheetDone({ review_state: 'needs_you', next_id: null, waiting: 1 }), false);
});

test('A approves and the right arrow skips, never while typing', () => {
  const key = (k, target = { tagName: 'BODY' }, extra = {}) => reviewKey({ key: k, target, ...extra });
  assert.equal(key('a'), 'approve');
  assert.equal(key('A'), 'approve');
  assert.equal(key('ArrowRight'), 'skip');
  assert.equal(key('ArrowRight', { tagName: 'BUTTON' }), 'skip');
  assert.equal(key('a', { tagName: 'INPUT' }), null);           // a mark or a reading being typed
  assert.equal(key('a', { tagName: 'TEXTAREA' }), null);        // a comment
  assert.equal(key('ArrowRight', { tagName: 'SELECT' }), null); // whose paper it is
  assert.equal(key('a', { tagName: 'DIV', isContentEditable: true }), null);
  assert.equal(key('a', undefined, { ctrlKey: true }), null);   // select all
  assert.equal(key('a', undefined, { metaKey: true }), null);
  assert.equal(key('a', undefined, { defaultPrevented: true }), null);
  assert.equal(key('x'), null);
});
