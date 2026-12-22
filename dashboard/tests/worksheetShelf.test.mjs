import test from 'node:test';
import assert from 'node:assert/strict';
import { shelfSubject, shelfOptions } from '../src/lib/worksheetShelf.mjs';

const facets = {
  grades: [{ grade_level: 'K', grade_band: 'K-2' }, { grade_level: '4', grade_band: '3-5' }],
  subjects: [{ grade_level: 'K', subject: 'ELA' }, { grade_level: '4', subject: 'Math' }],
  units: [{ grade_level: 'K', subject: 'ELA', unit_title: 'Sounds' }, { grade_level: '4', subject: 'Math', unit_title: 'Fractions' }],
};

test('known catalog subjects match class labels, preferring a literal match', () => {
  assert.equal(shelfSubject('Mathematics', facets.subjects, '4'), 'Math');
  assert.equal(shelfSubject('English Language Arts', facets.subjects, 'K'), 'ELA');
  assert.equal(shelfSubject('History', [{ grade_level: '5', subject: 'History' }], '5'), 'History');
  assert.equal(shelfSubject('History', [], '5'), 'Social Studies');
  assert.equal(shelfSubject('Choir', [], '5'), 'Choir');
});

test('the band filters the subjects and units before a teacher chooses a grade', () => {
  const first = shelfOptions(facets, { grade_band: 'K-2' });
  assert.deepEqual(first.subjectNames, ['ELA']);
  assert.deepEqual(first.units.map(row => row.unit_title), ['Sounds']);
  assert.deepEqual(shelfOptions(facets, { grade_level: '4' }).subjectNames, ['Math']);
  assert.deepEqual(shelfOptions(facets, { subject: 'Math' }).units.map(row => row.unit_title), ['Fractions']);
  assert.deepEqual(shelfOptions(facets, {}).subjectNames, ['ELA', 'Math']);
});
