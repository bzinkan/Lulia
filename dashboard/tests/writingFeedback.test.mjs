// What the page works out for feedback on writing. Every student and piece of writing is made up.
import assert from 'node:assert/strict';
import test from 'node:test';
import { choosable, gradeEach, workLine } from '../src/lib/classroomGrading.mjs';
import {
  asSaved, choicesLine, choicesProblem, docsToChoose, draftLabel, draftedLine, newId, nextToRead, numbered, paperState, pieces, sendProblem,
  sentLine, sentenceAt, startChoices, toDraft, toSend, withKind, writingSummary,
} from '../src/lib/writingFeedback.mjs';

const OPTIONS = [
  { id: 'opinion', label: 'Opinion', looks: [{ id: 'opinion', label: 'A clear opinion' }, { id: 'reasons', label: 'Reasons' }] },
  { id: 'story', label: 'Story', looks: [{ id: 'event', label: 'One event, in order' }] },
];
const fb = (state, more = {}) => ({ state, opened: true, waiting: 2, unplaced: 0, sent: 0, ...more });

test('the choices start from this assignment, the last one, or everything ticked', () => {
  assert.deepEqual(startChoices({ options: OPTIONS }).looks, ['opinion', 'reasons']);
  const saved = { kind: 'opinion', looks: ['reasons'], own: 'x', rubric: '', spelling: true };
  assert.deepEqual(startChoices({ options: OPTIONS, settings: saved }), saved);
  assert.equal(startChoices({ options: OPTIONS, settings: { kind: 'literary', looks: [] } }).kind, 'opinion');
  assert.deepEqual(withKind(OPTIONS, saved, 'story'), { ...saved, kind: 'story', looks: ['event'] });
  assert.equal(choicesProblem(saved), '');
  assert.match(choicesProblem({ kind: 'opinion', looks: [], own: '  ' }), /Tick at least one/);
  assert.equal(choicesLine({ options: OPTIONS, settings: saved }), 'Opinion · looking for reasons, “x”, spelling');
});

test('a Doc is never ticked for grading with the others', () => {
  const work = [{ kind: 'doc', turned_in: 5 }, { kind: 'slides', turned_in: 5 }];
  assert.deepEqual(choosable(work).map((w) => w.kind), ['slides']);
  assert.equal(workLine(work[0]), 'Writing · draft feedback');
});

test('one chooser takes the class Doc and every copy Google has not opened', () => {
  const page = { doc: { id: 'mine', opened: false }, papers: [{ status: 'needs_file', file_ids: ['a', 'b'] }, { status: 'ready', file_ids: [] }, { status: 'needs_file', file_ids: ['b'] }] };
  assert.deepEqual(docsToChoose(page), ['mine', 'a', 'b']);
  assert.deepEqual(docsToChoose({ ...page, doc: { id: 'mine', opened: true } }), ['a', 'b']);
});

test('drafting takes only papers with nothing drafted, and sending only what was read', () => {
  const papers = [
    { id: 1, status: 'ready' }, { id: 2, status: 'ready', feedback: fb('drafted') }, { id: 3, status: 'needs_file' },
    { id: 4, status: 'ready', feedback: fb('stopped', { opened: false }) }, { id: 5, status: 'ready', feedback: fb('drafted', { opened: false }) },
    { id: 6, status: 'ready', feedback: fb('drafted', { unplaced: 1 }) }, { id: 7, status: 'ready', feedback: fb('sent', { waiting: 0, sent: 3 }) },
    { id: 8, status: 'ready', feedback: fb('read_yourself') }, { id: 9, status: 'ready', changed: true, feedback: fb('sent', { waiting: 1, sent: 2 }) },
  ];
  assert.deepEqual(toDraft(papers).map((p) => p.id), [1, 4]);
  const some = [{ id: 1, status: 'ready', turned_in: true }, { id: 2, status: 'ready' }, { id: 3, status: 'ready', turned_in: true, matched: false }];
  assert.deepEqual(toDraft(some).map((p) => p.id), [1]);
  assert.equal(draftLabel(toDraft(some)), 'Draft feedback for 1 paper');
  assert.equal(draftLabel(toDraft([some[1]])), 'Draft feedback for 1 paper not turned in yet');
  assert.equal(paperState(some[2]).text, 'Not on this class’s list');
  assert.deepEqual(toSend(papers).map((p) => p.id), [2, 9]);
  assert.equal(nextToRead(papers, 7).id, 5);
  assert.equal(nextToRead(papers, 5), null);
  assert.match(paperState(papers[8]).text, /2 comments sent, 1 not sent · the student has changed it since/);
  assert.equal(paperState(papers[7]).text, 'Please read this one yourself');
  assert.equal(paperState(papers[0], { state: 'failed', why: 'Too long.' }).text, 'Too long.');
  assert.equal(paperState({ status: 'ready', turned_in: false }).text, 'Not turned in yet');
  assert.equal(writingSummary([{ turned_in: true, feedback: fb('sent') }, { feedback: fb('drafted') }]), '1 of 2 turned in · 1 for you to read · 1 sent');
});

test('a class that waits or a day that is full stops the rest and says so once', async () => {
  const refused = Object.assign(new Error('x'), { status: 429 });
  const out = await gradeEach([{ id: 1 }, { id: 2 }, { id: 3 }, { id: 4 }], {
    grade: async () => { throw refused; }, readError: () => ({ code: 'daily_limit', message: 'That is the daily limit.' }), report: () => {}, limit: 1,
  });
  assert.equal(draftedLine(out), 'That is the daily limit. 3 left.');
  assert.equal(draftedLine({ results: { a: { state: 'done' }, b: { state: 'failed' } }, ended: null, left: 0 }),
    '1 paper is ready for you to read. 1 paper was not drafted; it says why beside each.');
  assert.equal(draftedLine({ results: { a: { state: 'done', feedback: { state: 'read_yourself' } } }, ended: null, left: 0 }),
    'Please read 1 paper yourself, marked below. Lulia drafted nothing for it.');
  assert.match(sentLine({ a: { state: 'done', sent_now: 3, left_now: 1 } }), /sent to 1 student\..*1 paper has a comment that needs a new place/);
  assert.match(sentLine({ a: { state: 'failed' } }), /^Nothing was sent\. 1 paper was not sent/);
});

test('quoted words are marked where they stand, also where two comments overlap', () => {
  const text = 'Dogs 🐶 are loyal friends.';
  const items = [{ id: 'a', p: 1, at: [8, 17] }, { id: 'b', p: 1, at: [12, 25] }, { id: 'c', p: 2, at: [0, 4] }, { id: 'note', note: true }];
  const out = pieces(text, 1, items);
  assert.equal(out.map((x) => x.text).join(''), text);
  assert.deepEqual(out.map((x) => [x.start, x.ids]), [[0, []], [8, ['a']], [12, ['a', 'b']], [17, ['b']], [25, []]]);
  assert.deepEqual(numbered([items[2], items[1], items[0], items[3]]), { a: 1, b: 2, c: 3 });
  assert.deepEqual(pieces('No comment.', 1, []), [{ start: 0, text: 'No comment.', ids: [] }]);
});

test('a click takes the sentence round it', () => {
  const text = 'Dogs are loyal. They wait for you! “Woof.” no full stop here';
  assert.equal(text.slice(...sentenceAt(text, 3)), 'Dogs are loyal.');
  assert.equal(text.slice(...sentenceAt(text, 20)), 'They wait for you!');
  assert.equal(text.slice(...sentenceAt(text, 37)), '“Woof.”');
  assert.equal(text.slice(...sentenceAt(text, text.length)), 'no full stop here');
});

test('only what a teacher can change is saved, and a comment with no place is not sent', () => {
  const items = [{ id: 'note', note: true, text: 'Good.', on: false, yours: true }, { id: 'c1', text: 'Why?', p: 2, at: [0, 4], quote: 'Dogs', why: 'x' }];
  assert.deepEqual(asSaved(items), [{ id: 'note', note: true, on: false, text: 'Good.', p: null, at: null }, { id: 'c1', note: false, on: true, text: 'Why?', p: 2, at: [0, 4] }]);
  assert.equal(sendProblem(items), '');
  assert.match(sendProblem([items[0]]), /no comment to send/);
  assert.match(sendProblem([...items, { id: 'c2', text: 'Hm', at: null }]), /Choose the place for one comment/);
  assert.equal(sendProblem([...items, { id: 'c2', text: 'Hm', at: null, sent: true }]), '');
  assert.match(newId(), /^t[0-9a-z]{8}$/);
});
