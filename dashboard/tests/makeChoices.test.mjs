import assert from 'node:assert/strict';
import test from 'node:test';
import {
  LEVELS, MAKE_GROUPS, SLIDE_KINDS, choiceHint, choiceTurn, fileShownFirst, filesFor, groupsFor, itemFor, levelOf, makeHref, makeTurn,
  moreItems,
} from '../src/lib/makeChoices.mjs';

const ids = (files) => files.map((f) => f.id);

test('a class’s level is the one kept on it, else on grade', () => {
  assert.deepEqual(LEVELS.map((l) => l.id), ['easier', 'on_grade', 'challenge']);
  assert.equal(levelOf({ template_prefs: { level: 'easier' } }), 'easier');
  for (const cls of [null, undefined, {}, { template_prefs: null }, { template_prefs: { level: 'hardest' } }]) assert.equal(levelOf(cls), 'on_grade');
});

test('everything can be had as a file, and Google’s only when Google is on', () => {
  for (const item of MAKE_GROUPS.flatMap((g) => g.items)) {
    assert.ok(filesFor(item, true).length, item.id);
    assert.ok(item.google || filesFor(item, false).length, item.id);
    assert.ok(filesFor(item, false).every((f) => !f.google), item.id);
  }
  assert.deepEqual(ids(filesFor(itemFor('worksheet'), true)), ['pdf', 'docx', 'doc', 'form']);
  assert.deepEqual(ids(filesFor(itemFor('worksheet'), false)), ['pdf', 'docx']);
  assert.deepEqual(ids(filesFor(itemFor('slide_deck'), true)), ['pptx', 'slides']);
  assert.deepEqual(ids(filesFor(itemFor('student_slides'), true)), ['slides', 'pptx'], 'Google Slides first: it is an assignment');
  assert.deepEqual(ids(filesFor(itemFor('student_slides'), false)), ['pptx']);
  assert.deepEqual(ids(filesFor(itemFor('google_form'), true)), ['form']);
  assert.equal(groupsFor(false).flatMap((g) => g.items).some((i) => i.id === 'google_form'), false);
  assert.equal(groupsFor(true).flatMap((g) => g.items).length, 11);
  assert.deepEqual([filesFor(null, true), itemFor('nothing'), itemFor(null)], [[], null, null]);
});

test('Make’s address is read back as the turn Create sends', () => {
  const turn = (target, item, file) => makeTurn(makeHref('c1', target, item, file).split('?')[1]);
  assert.deepEqual(turn({ lesson: '6.1' }, 'worksheet', 'docx'),
    { thread_id: null, class_id: 'c1', artifact_id: null, action: 'from_lesson', lesson_key: '6.1', template_id: 'worksheet', file: 'docx' });
  assert.deepEqual(turn({ standard: '6.LS.1' }, 'slide_deck', 'slides'),
    { thread_id: null, class_id: 'c1', artifact_id: null, action: 'from_standard', standard_code: '6.LS.1', template_id: 'slide_deck', google: 'slides' });
  assert.deepEqual(turn({ standard: 'RL.5.1 & more' }, 'google_form', 'form').standard_code, 'RL.5.1 & more', 'any code survives the address');
  assert.deepEqual([turn({ standard: 'x' }, 'google_form', 'form').template_id, turn({ standard: 'x' }, 'google_form', 'form').google], ['quiz_test', 'form']);
  assert.equal(turn({ standard: 'x' }, 'teacher_guide', 'pptx').file, 'pptx');
});

test('an older link still makes a worksheet, and what is not known is left out', () => {
  assert.deepEqual(makeTurn('?class=c1&standard=6.LS.1'),
    { thread_id: null, class_id: 'c1', artifact_id: null, action: 'from_standard', standard_code: '6.LS.1' });
  const odd = makeTurn('class=c1&standard=6.LS.1&make=anything&as=exe');
  assert.deepEqual([odd.template_id, odd.file, odd.google], [undefined, undefined, undefined]);
  const wrong = makeTurn('class=c1&standard=6.LS.1&make=slide_deck&as=docx');
  assert.deepEqual([wrong.template_id, wrong.file], ['slide_deck', undefined], 'slides have no Word file');
  for (const none of ['', 'standard=6.LS.1', 'class=c1', null]) assert.equal(makeTurn(none), null);
});

test('the file asked for is shown first only on a material that has it', () => {
  assert.equal(fileShownFirst('docx', { output_template_id: 'quiz_test' }), 'docx');
  assert.equal(fileShownFirst('docx', { output_template_id: 'slide_deck' }), null);
  assert.equal(fileShownFirst('pptx', { output_template_id: 'worksheet', delivery: 'student_slides' }), 'pptx');
  assert.equal(fileShownFirst('pdf', { output_template_id: 'teacher_guide' }), 'pdf');
  assert.equal(fileShownFirst('pptx', { output_template_id: 'homework_packet' }), null);
  assert.deepEqual([fileShownFirst(null, {}), fileShownFirst('pdf', null)], [null, null]);
});

test('Create’s first screen: a worksheet adds nothing, slides say which, More is everything else', () => {
  assert.deepEqual(choiceTurn({ kind: 'worksheet' }, true), {}, 'typed words may still name another kind');
  assert.deepEqual(choiceTurn(null, true), {});
  assert.equal(choiceTurn({ kind: 'slides' }, true), null, 'nothing is made until the teacher says which slides');
  assert.deepEqual(choiceTurn({ kind: 'slides', slides: 'slide_deck' }, true), { template_id: 'slide_deck', google: 'slides' });
  assert.deepEqual(choiceTurn({ kind: 'slides', slides: 'student_slides' }, false), { template_id: 'student_slides' });
  assert.deepEqual(choiceTurn({ kind: 'warm_up' }, true), { template_id: 'warm_up' });
  assert.deepEqual(choiceTurn({ kind: 'google_form' }, true), { template_id: 'quiz_test', google: 'form' });
  assert.deepEqual(choiceTurn({ kind: 'nothing' }, true), {});
  assert.deepEqual(SLIDE_KINDS.map((k) => k.id), ['slide_deck', 'student_slides']);
  assert.deepEqual(moreItems(false).map((i) => i.id),
    ['warm_up', 'exit_ticket', 'quiz_test', 'task_cards', 'homework_packet', 'study_guide', 'teacher_guide']);
  assert.equal(moreItems(true).at(-1).id, 'google_form');
});

test('the line under the topic says what the topic makes', () => {
  assert.equal(choiceHint({ kind: 'worksheet' }), 'A worksheet, under the standard that fits your topic');
  assert.equal(choiceHint({ kind: 'slides' }), 'Choose which slides first');
  assert.equal(choiceHint({ kind: 'slides', slides: 'student_slides' }), 'Slides students fill in, under the standard that fits your topic');
  assert.equal(choiceHint({ kind: 'warm_up' }, { day: 'today' }), 'Warm-up for today’s lesson, on your Calendar that day');
  assert.equal(choiceHint({ kind: 'worksheet' }, { day: 'Thursday' }), 'A worksheet for Thursday’s lesson, on your Calendar that day');
  assert.equal(choiceHint({ kind: 'slides' }, { noStandards: true }), 'Just your topic, at your grade level');
});
