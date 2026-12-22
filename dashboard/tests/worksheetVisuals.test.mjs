import assert from 'node:assert/strict';
import test from 'node:test';
import { canEditVisuals, editorLabel, reviewedChange, visualChange, visualPreview, visualQuestionKey } from '../src/lib/worksheetVisuals.mjs';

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

test('teacher can tell which controls are available before opening the editor', () => {
  const spaces = [{ number: 1, actions: [{ id: 'space_lines' }, { id: 'space_box' }] }];
  assert.equal(editorLabel(spaces), 'Edit answer space');
  assert.equal(editorLabel(worksheet.editor.visual_items), 'Edit visuals');
  assert.equal(editorLabel([...spaces, ...worksheet.editor.visual_items]), 'Edit visuals & answer space');
});

test('question navigation follows the offered order and stops at each end', () => {
  const items = [2, 5, 10].map(number => ({ number }));
  const jump = (index, key, options = {}) => visualQuestionKey(items, index, { key, ...options });
  assert.equal(jump(0, 'ArrowRight'), 5);
  assert.equal(jump(2, 'ArrowLeft'), 5);
  assert.equal(jump(1, 'Home'), 2);
  assert.equal(jump(1, 'End'), 10);
  assert.equal(jump(0, 'ArrowLeft'), null);
  assert.equal(jump(2, 'ArrowRight'), null);
  assert.equal(jump(0, 'Home'), null);
  assert.equal(jump(2, 'End'), null);
  for (const key of ['Tab', 'Enter', ' ', 'ArrowDown', 'Escape']) assert.equal(jump(1, key), null);
  for (const flag of ['ctrlKey', 'shiftKey', 'altKey', 'metaKey', 'defaultPrevented', 'isComposing']) {
    assert.equal(jump(1, 'ArrowRight', { [flag]: true }), null);
  }
});

const linked = { ...worksheet, plan_id: 'plan', status: 'complete', output_template_id: 'worksheet',
  editor: { ...worksheet.editor, visual_scope: 'pack', can_edit: true, visual_support_count: 2 } };
const response = {
  student_html: 'new student', original_student_html: 'original student', review: 'signed',
  original_student_description: 'Original picture.', student_description: 'Photo in place of the picture.',
  answer_key_description: 'never show', answer_key_html: 'never show', support_previews: [
    { profile: 'ell_beginner', label: 'Beginning English', status: 'changed', number: 4,
      original_student_description: 'Original large picture.', student_description: 'Large photo.',
      original_student_html: 'before 4', student_html: 'after 4', answer_key_html: 'never show' },
    { profile: 'iep_reading_reduced', label: 'Reduced reading', status: 'skipped', number: null,
      original_student_html: 'short', student_html: 'short', student_description: 'never show',
      reason: 'This copy omits question 4.' },
  ],
};

test('the signed preview gives each copy its own student pages, focus number and status', () => {
  const preview = visualPreview(linked, 4, 'photo', response);
  assert.equal(preview.changed, 2);
  assert.deepEqual(preview.copies.map(c => [c.id, c.changed, c.number, c.before, c.after]), [
    ['class', true, 4, 'original student', 'new student'],
    ['ell_beginner', true, 4, 'before 4', 'after 4'],
    ['iep_reading_reduced', false, null, 'short', 'short'],
  ]);
  assert.equal(preview.copies[2].reason, 'This copy omits question 4.');
  assert.deepEqual(preview.copies.map(c => [c.beforeDescription, c.afterDescription]), [
    ['Original picture.', 'Photo in place of the picture.'],
    ['Original large picture.', 'Large photo.'],
    [undefined, undefined],
  ]);
  assert.doesNotMatch(JSON.stringify(preview), /never show|secret/);
});

test('an omitted question still requires review, with one atomic save containing only identifiers', () => {
  const preview = visualPreview(linked, 4, 'photo', response);
  const checked = ['iep_reading_reduced', 'class', 'ell_beginner'];
  for (const id of checked) {
    const partial = checked.filter(other => id !== other);
    assert.equal(reviewedChange(linked, null, preview, [...partial, ...partial]), null);
  }
  assert.deepEqual(reviewedChange(linked, null, preview, checked), {
    class_id: 'class', number: 4, action: 'photo', plan_id: 'plan', review: 'signed',
    reviewed_profiles: ['ell_beginner', 'iep_reading_reduced'],
  });
  assert.equal(visualChange(linked, null, 4, 'photo', 'signed'), null);
  assert.equal(reviewedChange({ ...linked, assignment_id: 'other' }, null, preview, checked), null);
  assert.equal(reviewedChange(linked, 'thread', preview, checked), null);
  assert.equal(reviewedChange({ ...linked, editor: { ...linked.editor, visual_support_count: 1 } },
    null, preview, checked), null);
});

test('partial, malformed and duplicate linked responses cannot open a review', () => {
  const [first, second] = response.support_previews;
  for (const bad of [
    { review: '' }, { original_student_html: '' }, { student_html: null }, { support_previews: null },
    { support_previews: [first] }, { support_previews: [first, first] },
    { support_previews: [first, { ...second, status: 'failed' }] },
    { support_previews: [first, { ...second, student_html: 'replaced despite omission' }] },
    { support_previews: [{ ...first, student_html: 'before 4' }, second] },
    { support_previews: [{ ...first, number: 3 }, second] },
    { support_previews: [first, { ...second, reason: '' }] },
    { support_previews: [first, { ...second, number: 4 }] },
    { support_previews: [{ ...first, profile: 'custom' }, second] },
    { support_previews: [{ ...first, number: 0 }, second] },
    { support_previews: [{ ...first, student_html: '' }, second] },
    { support_previews: [{ ...first, original_student_html: null }, second] },
  ]) assert.equal(visualPreview(linked, 4, 'photo', { ...response, ...bad }), null);
  assert.equal(visualPreview(worksheet, 4, 'photo', response), null);
  assert.equal(visualPreview(linked, 2, 'photo', response), null);
  assert.equal(visualPreview(linked, 4, 'unsupported', response), null);
});

test('unsupported descriptions never fall back to raw markup or key metadata', () => {
  const preview = visualPreview(worksheet, 4, 'photo', {
    ...response, support_previews: [], original_student_description: '<img src="private">',
    student_description: { answer: 'never show' }, image_description: 'private', notes: 'never show',
  });
  assert.equal(preview.copies[0].beforeDescription, '');
  assert.equal(preview.copies[0].afterDescription, '');
  assert.doesNotMatch(JSON.stringify(preview), /private|never show/);
});

test('a single student page still saves from Create without any linked data', () => {
  const preview = visualPreview(worksheet, 4, 'photo', { ...response, support_previews: [] });
  assert.equal(preview.copies.length, 1);
  assert.deepEqual(reviewedChange(worksheet, 'thread', preview, []), {
    class_id: 'class', action: 'photo', number: 4, thread_id: 'thread', review: 'signed',
  });
});
