import test from 'node:test';
import assert from 'node:assert/strict';
import { courseChoices, courseCode, standardMatches, chooseVersion, visibleCourseChoices } from '../src/lib/courseStandards.mjs';

const algebra = { standard_id: 'a', code: 'A.CED.1', description: 'Create equations', strand: 'Algebra', framework_name: 'Ohio mathematics' };
const geometry = { standard_id: 'g', code: 'G.CO.1', description: 'Define angles', strand: 'Geometry', framework_name: 'Ohio mathematics' };
test('filtering bulk suggestions keeps version changes separate and searchable', () => {
  const catalog = {
    available_standards: [algebra, geometry],
    suggested_standard_ids: ['a', 'missing'],
    course_evidence: { pages: { a: 1 }, updates: { g: { standard_id: 'updated', description: 'New definition' } } },
  };
  assert.deepEqual(visibleCourseChoices(catalog, '', true).suggested, ['a']);
  assert.deepEqual(visibleCourseChoices(catalog, 'new definition', true), { rows: [geometry], suggested: [] });
  assert.deepEqual(visibleCourseChoices(catalog, 'angles', false).suggested, []);
  assert.deepEqual(visibleCourseChoices(catalog, 'ced', false).suggested, ['a']);
  assert.deepEqual(visibleCourseChoices(catalog, 'none', false), { rows: [], suggested: [] });
});

test('choosing a version preserves other selections and allows removal before saving', () => {
  const saved = new Set(['a', 'g']);
  const pending = chooseVersion(saved, 'g', 'updated', 'updated');
  assert.deepEqual([...pending], ['a', 'updated']);
  assert.deepEqual([...saved], ['a', 'g']);
  assert.deepEqual(chooseVersion(pending, 'g', 'updated', 'g'), saved);
  assert.deepEqual([...chooseVersion(pending, 'g', 'updated', null)], ['a']);
});

const national = { standard_id: 'n', code: 'HS.A', description: 'Solve equations', framework_name: 'Common Core' };

test('editing a course offers only selectable standards, including when state rows replace a national catalog', () => {
  const { checked, suggested } = courseChoices({
    standards: [national], available_standards: [algebra, geometry], suggested_standard_ids: ['a', 'absent'],
  });
  assert.deepEqual([...checked], []);
  assert.deepEqual(suggested, ['a']);
});

test('saved choices survive reopening the editor even when suggestions change', () => {
  const { checked, suggested } = courseChoices({ standards: [geometry], available_standards: [algebra, geometry] });
  assert.deepEqual([...checked], ['g']);
  assert.deepEqual(suggested, []);
});

test('a pilot preview starts with its unreviewed candidates ticked, and nothing is saved to clear', () => {
  const { checked, current } = courseChoices({
    standards: [], available_standards: [algebra, geometry], recommendation_candidates: ['g', 'absent'],
  });
  assert.deepEqual([...checked], ['g']);
  assert.deepEqual([...current], []);
});

test('teachers can find a course standard by code, wording, strand or framework', () => {
  for (const term of ['ced', '  EQUATIONS ', 'algebra', 'Ohio']) assert.ok(standardMatches(algebra, term));
  assert.equal(standardMatches(geometry, 'equations'), false);
  assert.equal(standardMatches(national, ''), true);
});

test('course codes keep Essential, shared wording and exact matches separate', () => {
  const shared = { standard_id: 's', code: ' hs–ps3–1 ', description: 'Energy' };
  const exact = { standard_id: 'e', code: 'HS-LS1-4', description: 'Cell division' };
  const evidence = { course_codes: {
    'HS-PS3-1': { page: 9, essential: false, shared: true },
    'HS-LS1-4': { page: 11, essential: true, shared: false },
  }, pages: { e: 11 } };
  const catalog = { available_standards: [shared, exact, algebra], course_evidence: evidence, suggested_standard_ids: ['e'] };
  assert.equal(courseCode(evidence, shared).shared, true);
  assert.equal(courseCode(evidence, exact).essential, true);
  assert.equal(courseCode(evidence, { code: 'HS.LS1.4' }), null);
  assert.equal(courseCode(null, exact), null);
  assert.deepEqual(visibleCourseChoices(catalog, '', false, true), { rows: [shared, exact], suggested: ['e'] });
  assert.deepEqual(visibleCourseChoices(catalog, '', true, true).rows, [exact]);
  assert.deepEqual(visibleCourseChoices(catalog, 'energy', false, true), { rows: [shared], suggested: [] });
});
