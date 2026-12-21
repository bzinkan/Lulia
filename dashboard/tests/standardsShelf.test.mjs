import assert from 'node:assert/strict';
import test from 'node:test';
import { coverLine, searchStandards, stateFor, totalsLine, unitProgress, uploadText } from '../src/lib/standardsShelf.mjs';
import { standardCheck } from '../src/lib/stateStandards.mjs';

const standard = (code, extra = {}) => ({ code, description: `About ${code}`, taught: false, sheets: 0, hmh: [], plan: [], ...extra });
const units = [
  { unit_id: 'matter', name: 'Matter and Motion', strand: 'Physical Science', standards: [standard('6.PS.1', { taught: true }), standard('6.PS.2', { hmh: [{ title: 'States of matter' }] })] },
  { unit_id: 'cells', name: 'Cellular to Multicellular', strand: 'Life Science', standards: [standard('6.LS.1', { taught: true })] },
];

test('totals always say what is taught, and nothing else about a zero', () => {
  assert.equal(totalsLine({ standards: 13, taught: 4, with_hmh: 9, with_sheets: 6 }), '13 standards · 4 taught · 9 with HMH lessons · 6 with sheets');
  assert.equal(totalsLine({ standards: 1, taught: 0, with_hmh: 0, with_sheets: 0 }), '1 standard · 0 taught');
  assert.deepEqual([totalsLine({ standards: 0, taught: 0 }), totalsLine(null)], ['', '']);
});

test('what the class has on a standard is one line', () => {
  assert.equal(coverLine(standard('x', { hmh: [1, 2], sheets: 1, plan: ['Module 6'] })), '2 HMH lessons · 1 sheet · In My Plan: Module 6');
  assert.equal(coverLine(standard('x', { plan: ['A', 'B', 'C'] })), 'In My Plan: A, B and 1 more');
  assert.equal(coverLine(standard('x')), '');
});

test('search reads codes, wording, units and HMH titles, and can leave out the taught ones', () => {
  const codes = (...args) => searchStandards(units, ...args).flatMap((u) => u.standards.map((s) => s.code));
  assert.deepEqual(codes('states'), ['6.PS.2']);
  assert.deepEqual(codes('life'), ['6.LS.1']);
  assert.deepEqual(codes('6.ps matter'), ['6.PS.1', '6.PS.2']);
  assert.deepEqual(codes('', { onlyOpen: true }), ['6.PS.2']);
  assert.deepEqual(codes('cells', { onlyOpen: true }), []);
  assert.equal(searchStandards(units, ''), units);
  assert.deepEqual(unitProgress(units[0]), { total: 2, taught: 1 });
});

test('a teacher can find edition differences alongside topic and taught filters', () => {
  const checkReview = { status: 'ambiguous', code_checks: { '6.PS.1': 'conflict', '6.PS.2': 'wording', OTHER: 'other' } };
  assert.match(standardCheck(checkReview, '6.PS.1'), /Conflicting/);
  assert.match(standardCheck(checkReview, '6.PS.2'), /Wording differs/);
  assert.match(standardCheck(checkReview, 'OTHER'), /Code absent/);
  assert.equal(standardCheck(checkReview, '6.LS.1'), '');
  for (const status of ['custom', 'national_fallback', 'verified', 'mixed']) {
    assert.equal(standardCheck({ ...checkReview, status }, '6.PS.1'), '');
  }
  assert.equal(searchStandards(units, '', { checkReview }).length, 1);
  assert.deepEqual(searchStandards(units, 'matter', { checkReview, onlyOpen: true })[0].standards,
    [units[0].standards[1]]);
  assert.deepEqual(searchStandards(units, 'cells', { checkReview }), []);
  assert.equal(searchStandards(units, ''), units);
});

test('an upload says what was added and what could not be read', () => {
  assert.equal(uploadText({ standards_loaded: 212, name: 'Diocese', parts: 5, parts_failed: 0, truncated: false }), '212 standards added from Diocese.');
  assert.match(uploadText({ standards_loaded: 1, name: 'Diocese', parts: 5, parts_failed: 1 }), /^1 standard added.*1 of the file’s 5 parts could not be read/);
  assert.match(uploadText({ standards_loaded: 900, name: 'X', parts: 15, truncated: true }), /last pages were left out/);
  assert.equal(uploadText(null), '');
});

test('the tab shows the state picked, while Lulia has it, else the teacher’s own', () => {
  assert.equal(stateFor('TX', 'OH', ['OH', 'TX']), 'TX');
  assert.equal(stateFor('TX', 'OH', ['OH']), 'OH');
  assert.equal(stateFor('TX', 'OH'), 'TX', 'before the list is known');
  assert.deepEqual([stateFor(null, 'OH', ['OH']), stateFor(null, null, [])], ['OH', null]);
});
