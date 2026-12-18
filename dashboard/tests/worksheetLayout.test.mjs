import test from 'node:test';
import assert from 'node:assert/strict';
import { layoutPatch, canAdjustLayout } from '../src/lib/worksheetLayout.mjs';

const item = {
  sizes: ['normal', 'large'], labels_available: true, art_available: false,
  settings: { size: 'large', space: 'normal', labels: true, art: 'normal' },
};

test('only sends changed settings that exist for the selected question, including undo', () => {
  assert.deepEqual(layoutPatch(item, item.settings), {});
  assert.deepEqual(layoutPatch(item, { size: 'normal', labels: false, art: 'larger', answer: 'hidden' }),
    { size: 'normal', labels: false });
  assert.deepEqual(layoutPatch({ ...item, sizes: [], labels_available: false, art_available: true },
    { size: 'full', labels: false, art: 'larger', space: 'box', html: 'x' }), { space: 'box', art: 'larger' });
});

test('only editable Create worksheets in their original conversation can adjust layout', () => {
  const a = { status: 'complete', output_template_id: 'worksheet', editor: { can_edit: true },
    class_id: 'one', student_html: 'worksheet' };
  assert.equal(canAdjustLayout(a, 'one'), true);
  assert.equal(canAdjustLayout(a, 'two'), false);
  assert.equal(canAdjustLayout(a, null), false);
  assert.equal(canAdjustLayout({ ...a, class_id: null }, null), true);
  for (const patch of [{ status: 'generating' }, { output_template_id: 'quiz_test' }, { plan_id: 'week' },
    { file_paths: { source: 'shelf' } }, { trust: { release_blocked: true } }, { editor: { can_edit: false } }]) {
    assert.equal(canAdjustLayout({ ...a, ...patch }, 'one'), false);
  }
});
