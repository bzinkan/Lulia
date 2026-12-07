import test from 'node:test';
import assert from 'node:assert/strict';
import { courseChoices, standardMatches } from '../src/lib/courseStandards.mjs';

const algebra = { standard_id: 'a', code: 'A.CED.1', description: 'Create equations', strand: 'Algebra', framework_name: 'Ohio mathematics' };
const geometry = { standard_id: 'g', code: 'G.CO.1', description: 'Define angles', strand: 'Geometry', framework_name: 'Ohio mathematics' };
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
