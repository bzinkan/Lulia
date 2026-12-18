import { test } from 'node:test';
import assert from 'node:assert/strict';
import { diagramDay, diagramScope, diagramApproval, selectDiagram } from '../src/lib/weekDiagrams.mjs';

const plan = { plan_id: 'reviewed', revision: 2 };
const scope = diagramScope(plan, 'science');
const first = { diagram: 'plant_cell', digest: 'original', colour: 'large preview' };

test('only the reviewed plan and class can carry choices through approval', () => {
  const draft = { scope, items: [diagramDay(selectDiagram(null, first), 'mon')] };
  assert.deepEqual(diagramApproval(null, scope, 'science'), {});
  assert.ok(diagramApproval(draft, diagramScope(plan, 'another'), 'another').problem);
  assert.ok(diagramApproval(draft, diagramScope({ ...plan, revision: 3 }, 'science'), 'science').problem);
  assert.ok(diagramApproval(draft, diagramScope({ ...plan, plan_id: 'new' }, 'science'), 'science').problem);
  assert.deepEqual(diagramApproval(draft, scope, 'science').payload, {
    class_id: 'science', items: [{ diagram: 'plant_cell', digest: 'original', display: 'colour', days: ['mon'] }],
  });
  assert.deepEqual(diagramApproval({ scope, items: [] }, scope, 'science').payload.items, []);
});

test('replacing a drawing keeps the same lessons and print choice and needs at least one day', () => {
  const selected = diagramDay(diagramDay(selectDiagram(null, first), 'tue'), 'fri');
  const replacement = selectDiagram({ ...selected, display: 'ink' }, { ...first, diagram: 'earth_layers', digest: 'new' });
  assert.deepEqual(replacement, { diagram: 'earth_layers', digest: 'new', display: 'ink', days: ['tue', 'fri'] });
  const empty = diagramDay(diagramDay(replacement, 'tue'), 'fri');
  assert.ok(diagramApproval({ scope, items: [empty] }, scope, 'science').problem);
  assert.deepEqual(selected.days, ['tue', 'fri']);
});
