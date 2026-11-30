import assert from 'node:assert/strict';
import test from 'node:test';
import { applyStandards, emptyStandards, lessonsToMatch, standardsSource, withWording } from '../src/lib/lessonStandards.mjs';

const pacing = {
  revision: 3,
  lessons: [
    { id: 'a', title: 'Adding fractions', target_standards: [], needs_standards: true },
    { id: 'b', title: 'Review', target_standards: [], needs_standards: false },
    { id: 'c', title: 'Volume', target_standards: ['5.MD.3'], needs_standards: false, standards_from: 'textbook' },
  ],
  standards: { '5.MD.3': { description: 'Volume', grade: '5', other_grade: false } },
};

test('only this week’s open lessons are looked up, each once', () => {
  const slots = [{ lesson_id: 'a' }, { lesson_id: 'a' }, { lesson_id: 'b' }, { lesson_id: null }];
  assert.deepEqual(lessonsToMatch(pacing, slots), ['a']);
  assert.deepEqual(lessonsToMatch(pacing, [{ lesson_id: 'c' }]), []);
  assert.deepEqual(lessonsToMatch(null, slots), []);
});

test('what the server found goes onto its lessons and keeps the rest', () => {
  const next = applyStandards(pacing, {
    lessons: { a: { target_standards: ['5.NF.1'], standards_from: 'lulia', needs_standards: false } },
    standards: { '5.NF.1': { description: 'Add fractions', grade: '5', other_grade: false } },
  });
  assert.deepEqual(next.lessons[0].target_standards, ['5.NF.1']);
  assert.equal(next.lessons[0].title, 'Adding fractions');
  assert.equal(next.lessons[2], pacing.lessons[2]);
  assert.deepEqual(Object.keys(next.standards), ['5.MD.3', '5.NF.1']);
  assert.deepEqual(lessonsToMatch(next, [{ lesson_id: 'a' }]), []);
  assert.deepEqual(pacing.lessons[0].target_standards, []);
});

test('a teacher reads where standards came from, and why there are none', () => {
  assert.equal(standardsSource('lulia'), 'Matched by Lulia');
  assert.equal(standardsSource(undefined), 'From your calendar');
  assert.equal(emptyStandards(null, true), 'Finding standards for this lesson…');
  assert.equal(emptyStandards('no_standard', false), 'No state standard fits these words.');
  assert.equal(emptyStandards('teacher', false), 'You chose no standards for this lesson.');
});

test('a reopened week shows its stored wording, and the class’s own wording wins', () => {
  const known = withWording({ '5.NF.1': { description: 'From the class', other_grade: false } },
    [{ code: '5.NF.1', description: 'Stored' }, { code: '6.NS.4', description: 'GCF' }]);
  assert.equal(known['5.NF.1'].description, 'From the class');
  assert.equal(known['6.NS.4'].description, 'GCF');
  assert.deepEqual(withWording(undefined, undefined), {});
});
