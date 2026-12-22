import assert from 'node:assert/strict';
import test from 'node:test';
import { finishedPlan } from '../src/lib/finishedPlan.mjs';

test('the planner stops on partial packs and retains each requested item', () => {
  const assignments = [{ status: 'complete' }, { status: 'failed' }, { status: 'generating' }];
  const plan_data = { generation_progress: { assignments, total: 3 } };
  for (const status of ['partial', 'complete']) {
    const result = finishedPlan('plan', { plan_data, status });
    assert.equal(result.status, 'partial');
    assert.equal(result.assignments, assignments);
    assert.match(result.summary, /1 of 3 materials ready/);
  }
  assert.equal(finishedPlan('plan', { plan_data, status: 'generating' }), null);
  assert.equal(finishedPlan('plan', { plan_data, status: 'failed' }), null);
});

test('all supported ready states count as finished', () => {
  const assignments = [{ status: 'complete' }, { status: 'ready' }, { status: 'completed' }];
  const data = { status: 'complete', plan_data: { generation_progress: { assignments } } };
  assert.equal(finishedPlan('plan', data).status, 'complete');
  assert.match(finishedPlan('plan', data).summary, /3 materials ready/);
});
