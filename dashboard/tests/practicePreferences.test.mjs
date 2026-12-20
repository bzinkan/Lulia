import test from 'node:test';
import assert from 'node:assert/strict';
import {
  answerSpacePatch, practiceChoices, printSizePatch, savedSpaceEdit, worksheetColumnsPatch, worksheetSizes, slideIntroPatch,
  slideSpacePatch,
} from '../src/lib/practicePreferences.mjs';

test('a student intro can be changed for one pack or explicitly saved for one class', () => {
  for (const student_slide_intro of ['normal', 'questions_only', 'reading', 'tutorial']) {
    const draft = { student_slide_intro };
    assert.deepEqual(practiceChoices(draft, { slides: true, worksheet: false }), draft);
    assert.equal(practiceChoices(draft), undefined);
    assert.deepEqual(slideIntroPatch('class', student_slide_intro), { class_id: 'class', ...draft });
  }
  assert.equal(slideIntroPatch(null, 'tutorial'), null);
  assert.equal(slideIntroPatch('class', '__proto__'), null);
  assert.equal(practiceChoices({ student_slide_intro: 'hello' }, { slides: true }), undefined);
});

test('student answer boxes only apply to student slides and can be reset independently', () => {
  for (const student_slide_space of ['normal', 'large']) {
    const draft = { student_slide_space };
    assert.deepEqual(practiceChoices(draft, { slides: true, worksheet: false }), draft);
    assert.equal(practiceChoices(draft), undefined);
    assert.deepEqual(slideSpacePatch('room', student_slide_space), { class_id: 'room', ...draft });
  }
  assert.equal(slideSpacePatch(null, 'large'), null);
  assert.equal(slideSpacePatch('room', '__proto__'), null);
  assert.equal(practiceChoices({ student_slide_space: 'box' }, { slides: true }), undefined);
});

test('a single-use choice retains false, omits unset fields and observes the grade ceiling', () => {
  const choices = worksheetSizes('K');
  assert.deepEqual(choices, [4, 5, 6, 8]);
  assert.equal(worksheetSizes('4').at(-1), 16);
  assert.equal(worksheetSizes('11').at(-1), 24);
  assert.equal(practiceChoices({ level: 'unknown', question_count: 10, worked_example: '' }, { choices }), undefined);
  const once = { level: 'challenge', question_count: 6, worked_example: false };
  assert.deepEqual(practiceChoices(once, { choices }), once);
  assert.deepEqual(practiceChoices(once, { choices, studentSupport: 'reading' }), { level: 'challenge', question_count: 6 });
  assert.deepEqual(practiceChoices(once, { choices, worksheet: false }), { level: 'challenge' });
});

test('worksheet overrides allow explicit standard space and stay independent of the introduction', () => {
  for (const answer_space of ['normal', 'lines', 'box']) {
    const draft = { answer_space, worked_example: true };
    assert.deepEqual(practiceChoices(draft, { studentSupport: 'reading' }), { answer_space });
    assert.equal(practiceChoices(draft, { worksheet: false }), undefined);
  }
  for (const answer_space of [null, '', 'auto', 'toString', ['lines']]) {
    assert.equal(practiceChoices({ answer_space }), undefined);
  }
});

test('class saves and removal only write the confirmed answer space', () => {
  for (const answer_space of ['normal', 'lines', 'box']) {
    assert.deepEqual(answerSpacePatch('room', answer_space), { class_id: 'room', answer_space });
  }
  assert.equal(answerSpacePatch(null, 'lines'), null);
  assert.equal(answerSpacePatch('room', { level: 'easy', answer_space: 'box' }), null);
});

test('only reviewed changes to answer space in a new version can offer class memory', () => {
  const edit = { class_id: 'room', number: 1, review: 'reviewed', action: 'space_lines' };
  const offer = patch => savedSpaceEdit({ ...edit, ...patch }, 'v1', 'v2');
  assert.equal(offer(), 'lines');
  assert.equal(offer({ action: 'space_normal' }), 'normal');
  assert.equal(offer({ action: undefined, settings: { size: 'large', space: 'box' } }), 'box');
  assert.equal(offer({ action: 'add_labels' }), null);
  assert.equal(offer({ action: undefined, settings: { art: 'detail' } }), null);
  assert.equal(offer({ review: '' }), null);
  assert.equal(offer({ class_id: null }), null);
  assert.equal(savedSpaceEdit(edit, 'v1', 'v1'), null);
  assert.equal(savedSpaceEdit(edit, 'v1', undefined), null);
});

test('a class print save sends only one option and a worksheet can override it just once', () => {
  for (const worksheet_print_size of ['normal', 'large', 'extra_large']) {
    const option = { worksheet_print_size };
    assert.deepEqual(printSizePatch('room', worksheet_print_size), { class_id: 'room', ...option });
    assert.deepEqual(practiceChoices({ ...option, class_id: 'room' }), option);
    assert.equal(practiceChoices(option, { worksheet: false }), undefined);
  }
  assert.equal(printSizePatch('', 'large'), null);
  for (const worksheet_print_size of [null, 11, '', 'small', 'constructor', ['large']]) {
    assert.equal(printSizePatch('room', worksheet_print_size), null);
    assert.equal(practiceChoices({ worksheet_print_size }), undefined);
  }
});

test('worksheet columns support one-time overrides and a narrow class patch', () => {
  for (const worksheet_columns of ['normal', 'single']) {
    const option = { worksheet_columns };
    assert.deepEqual(worksheetColumnsPatch('room', worksheet_columns), { class_id: 'room', ...option });
    assert.deepEqual(practiceChoices({ ...option, class_id: 'room' }), option);
    assert.equal(practiceChoices(option, { worksheet: false }), undefined);
  }
  assert.equal(worksheetColumnsPatch('', 'single'), null);
  for (const worksheet_columns of [null, 1, '', 'double', 'constructor', ['single']]) {
    assert.equal(worksheetColumnsPatch('room', worksheet_columns), null);
    assert.equal(practiceChoices({ worksheet_columns }), undefined);
  }
});
