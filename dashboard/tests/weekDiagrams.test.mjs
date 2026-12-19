import { test } from 'node:test';
import assert from 'node:assert/strict';
import { diagramDay, diagramScope, diagramApproval, selectDiagram, hasSharedDiagrams,
  packDiagramChoices, packDiagramChange } from '../src/lib/weekDiagrams.mjs';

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

const built = {
  plan_id: 'p1', status: 'complete',
  plan_data: { figures: { source: 'library', items: [
    { letter: 'A', display: 'colour' }, { letter: 'B', display: 'ink' },
  ] } },
};
const figure = {
  letter: 'A', title: 'Plant cell', display: 'colour', review: 'copy-revision-a',
  ink: 'data:image/jpeg;base64,/9j/ABCD', colour: 'data:image/jpeg;base64,/9j/1234',
  affected: [
    { day: 'tue', material: 'Warm-up', support: false },
    { day: 'mon', material: 'Worksheet', support: false },
    { day: 'mon', material: 'Worksheet', support: true },
  ],
};

test('post-build editing applies only to completed packs with chosen library drawings', () => {
  assert.equal(hasSharedDiagrams(built), true);
  for (const pack of [undefined, {}, { ...built, status: 'partial' }, { ...built, plan_id: null },
    { ...built, plan_data: { figures: { source: 'library', items: [] } } },
    { ...built, plan_data: { figures: { source: 'generated', items: [figure] } } }]) {
    assert.equal(hasSharedDiagrams(pack), false);
    assert.equal(packDiagramChoices(pack, { items: [figure] }), null);
  }
  assert.deepEqual(packDiagramChoices(built, { items: [] }), []);
});

test('the signed display change follows both drawings loading and the teacher reviewing the linked copies', () => {
  const second = { ...figure, letter: 'B', display: 'ink', title: 'Earth layers', review: 'copy-revision-b' };
  const [a, b] = packDiagramChoices(built, { items: [figure, second] });
  assert.deepEqual(a.days, [
    { day: 'mon', materials: ['Worksheet', 'Worksheet · support copy'] },
    { day: 'tue', materials: ['Warm-up'] },
  ]);
  assert.equal(a.count, 3);
  assert.equal(a.before, figure.colour);
  assert.equal(a.after, figure.ink);
  assert.equal(b.after, figure.colour);
  const loaded = { before: true, after: true };
  assert.equal(packDiagramChange('science', a, loaded, false), null);
  assert.equal(packDiagramChange('', a, loaded, true), null);
  for (const partial of [{}, { before: true }, { after: true }]) {
    assert.equal(packDiagramChange('science', a, partial, true), null);
  }
  assert.deepEqual(packDiagramChange('science', a, loaded, true),
    { class_id: 'science', letter: 'A', display: 'ink', review: 'copy-revision-a' });
  assert.deepEqual(packDiagramChange('science', b, loaded, true),
    { class_id: 'science', letter: 'B', display: 'colour', review: 'copy-revision-b' });
});

test('a stale, malformed, externally hosted or incomplete figure cannot reach review', () => {
  for (const change of [{ letter: 'C' }, { display: 'ink' }, { review: '' }, { title: null },
    { ink: 'https://images.example.test/diagram.png' }, { colour: 'data:image/svg+xml,<svg/>' },
    { ink: figure.colour }, { affected: [] }, { affected: [null] },
    { affected: [{ day: 'mon', material: 'Worksheet' }] },
    { affected: [{ day: 'sun', material: 'Worksheet', support: false }] }]) {
    assert.equal(packDiagramChoices(built, { items: [{ ...figure, ...change }] }), null);
  }
  assert.equal(packDiagramChoices(built, { items: [figure, figure] }), null);
  assert.equal(packDiagramChoices(built, { items: [null] }), null);
});
