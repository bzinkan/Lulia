import assert from 'node:assert/strict';
import test from 'node:test';
import { coverLine, localListReason, searchStandards, stateFor, totalsLine, unitProgress, uploadText } from '../src/lib/standardsShelf.mjs';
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

test('Curriculum offers an in-class path for empty state lists only in the active school context', () => {
  for (const [state, grades, subject] of [
    ['CA', ['9'], 'Social Studies'], ['VT', ['K', ...Array.from({ length: 12 }, (_, i) => String(i + 1))], 'Social Studies'],
    ['CT', ['9', '10', '11', '12'], 'Science'],
  ]) {
    for (const grade of grades) {
      const coverage = { status: 'unavailable', count: 0, key: [state, grade, subject].join('/') };
      const data = { home_state: state, state_code: state, class_grade: grade, subject, coverage, units: [] };
      assert.equal(localListReason(data), 'empty');
      for (const patch of [{ home_state: 'OH' }, { home_state: null }, { is_fallback: true },
        { units }, { coverage: { ...coverage, count: 1 } }, { coverage: { ...coverage, key: coverage.key + '/course' } },
        { coverage: { ...coverage, key: 'OH/8/ELA' } }, { coverage: undefined }]) {
        assert.equal(localListReason({ ...data, ...patch }), '');
      }
      for (const status of ['national_fallback', 'unverified', 'custom', 'spot_checked', 'verified', 'ambiguous']) {
        assert.equal(localListReason({ ...data, coverage: { ...coverage, status } }), '');
      }
    }
  }
});

test('a conflict-only list is different from a partly usable list and preserves prior taught marks', () => {
  const standards = [standard('A', { tier: 'state', taught: true }), standard('B', { tier: 'state' })];
  const coverage = { key: 'UT/2/Science', status: 'ambiguous', count: 2, code_checks: { A: 'conflict', B: 'conflict' } };
  const data = { state_code: 'UT', home_state: 'UT', class_grade: '2', subject: 'Science', coverage, units: [{ standards }] };
  assert.equal(localListReason(data), 'conflicts');
  assert.equal(standards[0].taught, true);
  for (const code_checks of [{ A: 'conflict' }, { A: 'conflict', B: 'wording' }, { A: 'other', B: 'review' }, null]) {
    assert.equal(localListReason({ ...data, coverage: { ...coverage, code_checks } }), '');
  }
  for (const patch of [{ coverage: { ...coverage, count: 3 } }, { coverage: { ...coverage, status: 'verified' } },
    { units: [{ standards: [standards[0], { ...standards[1], tier: 'custom' }] }] }, { units: [] }]) {
    assert.equal(localListReason({ ...data, ...patch }), '');
  }
});
