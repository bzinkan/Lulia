import assert from 'node:assert/strict';
import test from 'node:test';
import { gradedLine, lessonLine, nothingYet, studentsWord } from '../src/lib/classCard.mjs';

test('the lesson line says Today, else the next or the last lesson with its day', () => {
  assert.deepEqual(lessonLine({ when: 'today', date: '2026-12-03', title: 'Dividing fractions' }),
    { label: 'Today', text: 'Dividing fractions' });
  assert.deepEqual(lessonLine({ when: 'next', date: '2026-12-04', title: 'Unit rates' }),
    { label: 'Next lesson', text: 'Fri · Unit rates' });
  assert.deepEqual(lessonLine({ when: 'last', date: '2026-12-01', title: 'Ratios' }), { label: 'Last lesson', text: 'Tue · Ratios' });
  assert.deepEqual(lessonLine(null), { label: 'This week', text: 'No lessons planned yet', none: true });
});

test('the graded line gives the average, how many papers and who is under 70%', () => {
  const last = { title: 'Exit Ticket 4.2', approved_at: '2026-12-02T15:00:00+00:00', average: 83.6, papers: 18, under: 3 };
  assert.deepEqual(gradedLine(last),
    { label: 'Graded Dec 2', title: 'Exit Ticket 4.2', result: 'Average 84% on 18 papers', under: '3 under 70%' });
  assert.equal(gradedLine({ ...last, under: 0 }).under, null);
  assert.equal(gradedLine({ ...last, average: 100, papers: 1, under: 0 }).result, '100% on 1 paper');
  assert.equal(gradedLine(null), null);
});

test('a class with no list or nothing made says so', () => {
  assert.equal(studentsWord(22), '22 students');
  assert.equal(studentsWord(1), '1 student');
  assert.equal(studentsWord(0), 'No class list yet');
  assert.equal(nothingYet({ lesson: null, last_graded: null, materials: 0, waiting: 0 }), true);
  assert.equal(nothingYet({ lesson: null, last_graded: null, materials: 2, waiting: 0 }), false);
  assert.equal(nothingYet({ lesson: { title: 'x' }, last_graded: null, materials: 0, waiting: 0 }), false);
});
