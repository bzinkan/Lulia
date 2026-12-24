import test from 'node:test';
import assert from 'node:assert/strict';
import {
  FEEDBACK_ADMIN_PATH, areaLine, askFor, dayOf, inboxQuery, labelOf, roomLeft, sentNotice, teacherStatus, teachesLine,
  whyNotYet,
} from '../src/lib/productFeedback.mjs';

test('the box asks for what the kind needs', () => {
  assert.match(askFor('problem'), /what happened instead/);
  assert.match(askFor('idea'), /wish Lulia did/);
  assert.equal(askFor(''), 'What would you like to tell Lulia?');
});

test('Send stays off until there is a kind and some words, and says why', () => {
  assert.equal(whyNotYet({ kind: '', message: 'It broke' }), 'Choose what kind of message this is.');
  assert.equal(whyNotYet({ kind: 'idea', message: '   ' }), 'Write a few words first.');
  assert.equal(whyNotYet({ kind: 'idea', message: 'A dark mode' }), '');
  assert.match(whyNotYet({ kind: 'idea', message: 'x'.repeat(2001) }), /^That is 2,001 characters\. Keep it under 2,000/);
  assert.match(whyNotYet({ kind: 'idea', message: 'A dark mode', leftToday: 0 }), /tomorrow/);
});

test('the count shows only when the box is nearly full', () => {
  assert.equal(roomLeft('x'.repeat(1599)), '');
  assert.equal(roomLeft('x'.repeat(1600)), '1,600 of 2,000');
  assert.equal(roomLeft('x'.repeat(50), 60), '50 of 60');
});

test('a teacher is told where their message stands', () => {
  const lulia = { from: 'lulia', message: 'Fixed.' };
  const mine = { from: 'teacher', message: 'Thanks.' };
  assert.deepEqual(teacherStatus({ status: 'open', replies: [] }), { tone: 'sent', label: 'Sent' });
  assert.deepEqual(teacherStatus({ status: 'in_progress', replies: [lulia] }), { tone: 'answered', label: 'Lulia answered' });
  assert.deepEqual(teacherStatus({ status: 'open', replies: [lulia, mine] }), { tone: 'sent', label: 'You wrote back' });
  assert.deepEqual(teacherStatus({ status: 'resolved', replies: [] }), { tone: 'read', label: 'Read' });
  // an answer is still the news on a message that was then closed
  assert.equal(teacherStatus({ status: 'resolved', replies: [lulia] }).label, 'Lulia answered');
  assert.equal(teacherStatus({ status: 'resolved', replies: [lulia, mine] }).label, 'Read');
});

test('the thanks says when a name was left out', () => {
  assert.match(sentNotice(true), /left a student's name out/);
  assert.doesNotMatch(sentNotice(false), /name/);
});

test('labels and days read plainly', () => {
  const kinds = [{ id: 'idea', label: 'An idea' }];
  assert.equal(labelOf(kinds, 'idea'), 'An idea');
  assert.equal(labelOf(kinds, 'gone'), '');
  assert.equal(labelOf(undefined, 'idea'), '');
  const now = new Date('2026-12-23T15:00:00Z');
  assert.equal(dayOf('2026-12-21T15:00:00+00:00', now), 'Mon, Dec 21');
  assert.equal(dayOf('2025-06-02T15:00:00+00:00', now), 'Mon, Jun 2, 2025');
  assert.equal(dayOf('not a day', now), '');
});

test('the console says what a teacher teaches, where and on what', () => {
  assert.equal(teachesLine({ grade: '5', subject: 'Math', teacher: { state: 'OH' }, browser: 'Chrome on a Chromebook' }),
    'grade 5 Math · OH · Chrome on a Chromebook');
  assert.equal(teachesLine({ teacher: { state: 'TX' } }), 'TX');
  assert.equal(teachesLine({}), '');
});

test('the console asks only for what the filter names', () => {
  assert.equal(inboxQuery(), FEEDBACK_ADMIN_PATH);
  assert.equal(inboxQuery({ status: 'open', kind: '', area: 'week_plan' }), `${FEEDBACK_ADMIN_PATH}?status=open&area=week_plan`);
});

test('a part of Lulia is summed up most serious first', () => {
  assert.equal(areaLine({ problem: 3, idea: 1, question: 0, praise: 2 }), '3 problems · 1 idea · 2 likes');
  assert.equal(areaLine({ problem: 1, question: 1 }), '1 problem · 1 question');
  assert.equal(areaLine({}), '');
});
