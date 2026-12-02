import assert from 'node:assert/strict';
import test from 'node:test';
import { dayTurn, todayCard } from '../src/lib/todayCard.mjs';

const WED = new Date(2026, 11, 2, 9, 30);
const lesson = (date, extra = {}) => ({ date, title: 'Lesson 3 · Animal Body Systems', standards: ['6.LS.4'], source: 'calendar', ...extra });

test('the card says which day it is, in the teacher’s own days', () => {
  const card = todayCard(lesson('2026-12-02'), '6th Grade Science', WED);
  assert.equal(card.heading, 'Today in 6th Grade Science · Wednesday, Dec 2');
  assert.equal(card.button, 'Use today’s lesson');
  assert.equal(card.source, 'From your calendar');
  assert.equal(todayCard(lesson('2026-12-03'), '6th Grade Science', WED).heading, 'Tomorrow in 6th Grade Science · Thursday, Dec 3');
  const monday = todayCard(lesson('2026-12-07', { source: 'plan' }), null, WED);
  assert.deepEqual([monday.heading, monday.button, monday.dayName, monday.source],
    ['Coming up · Monday, Dec 7', 'Use Monday’s lesson', 'Monday', 'From your Next Week plan']);
  assert.equal(todayCard(lesson('2026-12-02', { source: 'hmh' }), 'x', WED).source, 'From your HMH lessons');
});

test('no lesson, no card', () => {
  for (const none of [null, undefined, {}, { date: '2026-12-02' }, { date: 'Wednesday', title: 'x' }]) assert.equal(todayCard(none, 'c', WED), null);
});

test('the day goes with the turn only while the box holds the lesson’s words', () => {
  const using = { date: '2026-12-02', title: 'Lesson 3 · Animal Body Systems' };
  assert.deepEqual(dayTurn(using, ' Lesson 3 · Animal Body Systems '), { action: 'from_day', day: '2026-12-02' });
  assert.equal(dayTurn(using, 'Lesson 3 · Animal Body Systems, with a word bank'), null, 'changed words are the teacher’s own topic');
  assert.equal(dayTurn(null, 'anything'), null);
});
