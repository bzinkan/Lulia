import assert from 'node:assert/strict';
import test from 'node:test';
import { canEditVisuals, visualChange } from '../src/lib/worksheetVisuals.mjs';

const worksheet = {
  assignment_id: 'sheet', class_id: 'class', answer_key: 'secret', student_html: 'student',
  editor: { visual_items: [{ number: 4, actions: [{ id: 'photo', title: 'New image' }] }] },
};

test('visual changes use only offered actions and the current question', () => {
  assert.equal(visualChange(worksheet, null, 1, 'photo'), null);
  assert.equal(visualChange(worksheet, null, 4, 'reveal'), null);
  assert.equal(visualChange({}, 'thread', 4, 'photo'), null);
  assert.deepEqual(visualChange(worksheet, null, 4, 'photo'), { class_id: 'class', number: 4, action: 'photo' });
});

test('save binds the teacher preview to the current Create conversation and class', () => {
  assert.deepEqual(visualChange(worksheet, 'thread', 4, 'photo', 'signed'), {
    class_id: 'class', thread_id: 'thread', number: 4, action: 'photo', review: 'signed',
  });
});

test('only the preview of a marked AI action confirms a model call', () => {
  const art = { editor: { visual_items: [{ number: 7, actions: [{ id: 'illustration', uses_ai: true }] }] } };
  assert.equal(visualChange(art, null, 7, 'illustration').confirm_ai, true);
  assert.equal(visualChange(art, null, 7, 'illustration', 'signed').confirm_ai, undefined);
});

test('only the eligible pack worksheet in its class can request a package revision', () => {
  const pack = { ...worksheet, plan_id: 'plan', status: 'complete', output_template_id: 'worksheet',
    editor: { ...worksheet.editor, visual_scope: 'pack', can_edit: true } };
  assert.equal(canEditVisuals(pack, 'class'), true);
  assert.equal(canEditVisuals(pack, 'other'), false);
  assert.equal(canEditVisuals({ ...pack, editor: worksheet.editor }, 'class'), false);
  assert.equal(visualChange(pack, 'thread', 4, 'photo'), null);
  assert.deepEqual(visualChange(pack, null, 4, 'photo', 'signed'),
    { class_id: 'class', plan_id: 'plan', action: 'photo', number: 4, review: 'signed' });
});
