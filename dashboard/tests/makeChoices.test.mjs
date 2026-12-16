import assert from 'node:assert/strict';
import test from 'node:test';
import {
  LEVELS, MAKE_GROUPS, SLIDE_KINDS, choiceHint, choiceTurn, dayTarget, fileShownFirst, filesFor, groupsFor, itemFor, levelOf, makeHref,
  interventionHref, interventionTurn, makeTurn, moreItems, primaryQuizId, quickMakes,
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
  assert.deepEqual(ids(filesFor(itemFor('key_terms'), true)), ['pdf', 'docx', 'doc'], 'a list of words is a Doc, never a Form');
  assert.deepEqual(ids(filesFor(itemFor('key_terms'), false)), ['pdf', 'docx']);
  assert.equal(groupsFor(true).flatMap((g) => g.items).length, 12);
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

test('a warm-up from a mistake passes only the class, sheet, question numbers and group ID', () => {
  const sheet = '8dd2bca9-68af-4557-8cd5-52508b22c703';
  const pattern = 'ab'.repeat(32);
  const url = makeHref('c1', { summary: sheet, questions: [6, 8], pattern, wrote: 'private answer' }, 'warm_up');
  const query = new URL(url, 'https://localhost').searchParams;
  assert.deepEqual([...query.keys()], ['class', 'summary', 'q', 'pattern', 'make']);
  assert.deepEqual(makeTurn(query), {
    thread_id: null, class_id: 'c1', artifact_id: null, action: 'from_mistake',
    summary_id: sheet, question_numbers: [6, 8], pattern_id: pattern, template_id: 'warm_up',
  });
  query.delete('pattern');
  assert.equal(makeTurn(query).action, 'from_mistake', 'an unambiguous question set can resolve on the server');
  for (const [field, bad] of [['q', '6,no'], ['pattern', 'private answer'], ['make', 'worksheet'], ['summary', 'words']]) {
    const invalid = new URLSearchParams(query);
    invalid.set(field, bad);
    assert.equal(makeTurn(invalid), null);
  }
});

test('approved class results open a separate review with just the selected question and material', () => {
  const cls = 'e98f10db-6900-4964-b9eb-00afd4793287';
  const sheet = '8dd2bca9-68af-4557-8cd5-52508b22c703';
  for (const template of ['warm_up', 'worksheet', 'exit_ticket']) {
    const url = new URL(interventionHref(cls, sheet, 4, template), 'https://localhost');
    assert.equal(url.pathname, '/create');
    assert.deepEqual([...url.searchParams.keys()], ['class', 'intervention', 'q', 'make']);
    assert.equal(makeTurn(url.search), null, 'never generate on arrival');
    assert.deepEqual(interventionTurn(url.search), {
      class_id: cls, summary_id: sheet, action: 'from_mistake', intervention_question: 4, template_id: template,
    });
    for (const extra of ['&q=5', '&summary=' + sheet, '&thread=' + sheet, '&standard=6.LS.1', '&focus=words']) {
      assert.equal(interventionTurn(url.search + extra), null);
      assert.equal(makeTurn(url.search + extra), null);
    }
  }
  for (const q of [0, -1, '01', '4,5', '1e2', 1.2, 2147483648]) {
    assert.equal(interventionHref(cls, sheet, q, 'worksheet'), null);
  }
  assert.equal(interventionHref(cls, sheet, 1, 'quiz_test'), null);
  assert.equal(interventionHref('words', sheet, 1, 'worksheet'), null);
  assert.equal(interventionHref(cls, 'words', 1, 'worksheet'), null);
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
  assert.deepEqual(choiceTurn({ kind: 'key_terms' }, true), { template_id: 'key_terms' });
});

test('Create promotes one quiz and keeps every other material available exactly once', () => {
  assert.equal(primaryQuizId(true), 'google_form');
  assert.equal(primaryQuizId(false), 'quiz_test');
  assert.deepEqual(choiceTurn({ kind: primaryQuizId(true) }, true), { template_id: 'quiz_test', google: 'form' });
  assert.deepEqual(choiceTurn({ kind: primaryQuizId(false) }, false), { template_id: 'quiz_test' });
  // The providers check can finish after a teacher selects a printable quiz.
  assert.deepEqual(choiceTurn({ kind: 'quiz_test' }, true), { template_id: 'quiz_test' });
  for (const driveOn of [false, true]) {
    const choices = ['worksheet', ...ids(SLIDE_KINDS), primaryQuizId(driveOn), ...ids(moreItems(driveOn))];
    assert.deepEqual(choices.sort(), ids(groupsFor(driveOn).flatMap(group => group.items)).sort());
  }
});

test('the line under the topic says what the topic makes', () => {
  assert.equal(choiceHint({ kind: 'worksheet' }), 'A worksheet, under the standard that fits your topic');
  assert.equal(choiceHint({ kind: 'slides' }), 'Choose which slides first');
  assert.equal(choiceHint({ kind: 'slides', slides: 'student_slides' }), 'Slides students fill in, under the standard that fits your topic');
  assert.equal(choiceHint({ kind: 'warm_up' }, { day: 'today' }), 'Warm-up for today’s lesson, on your Calendar that day');
  assert.equal(choiceHint({ kind: 'worksheet' }, { day: 'Thursday' }), 'A worksheet for Thursday’s lesson, on your Calendar that day');
  assert.equal(choiceHint({ kind: 'slides' }, { noStandards: true }), 'Just your topic, at your grade level');
});

// --- A day's lesson, from its window on Next Week or the Calendar (Phase 160) --------------------------------------------
const PLAN = '0b6f2f0e-6a52-4d0e-9f43-0a1b2c3d4e5f';

test('a plan day is made on the date the Calendar puts it: the plan’s Monday plus the weekday', () => {
  assert.deepEqual(dayTarget('2026-11-30', { day: 'fri', date: '2026-12-04' }, PLAN), { day: '2026-12-04', plan: PLAN });
  assert.deepEqual(dayTarget('2026-11-30', { day: 'Wednesday' }, null), { day: '2026-12-02' }, 'no plan named: the class’s own');
  assert.equal(dayTarget('2026-12-02', { day: 'mon' }, PLAN).day, '2026-11-30', 'a week given by any of its days');
  assert.equal(dayTarget('2026-11-30', { day: 'fri', date: '2026-12-11' }, PLAN).day, '2026-12-04', 'the weekday decides, as on the server');
  assert.equal(dayTarget(null, { date: '2026-12-04T00:00:00' }, PLAN).day, '2026-12-04', 'no weekday: the date it carries');
  for (const none of [dayTarget('2026-11-30', {}, PLAN), dayTarget(null, { day: 'fri' }, PLAN), dayTarget('2026-11-30', null, PLAN)]) assert.equal(none, null);
});

test('a day’s address is read back as the turn that makes it from that day’s lesson', () => {
  const turn = (target, item, file) => makeTurn(makeHref('c1', target, item, file).split('?')[1]);
  const day = dayTarget('2026-11-30', { day: 'fri' }, PLAN);
  assert.deepEqual(turn(day, 'worksheet', null),
    { thread_id: null, class_id: 'c1', artifact_id: null, action: 'from_day', day: '2026-12-04', plan_id: PLAN, template_id: 'worksheet' });
  assert.deepEqual(turn(day, 'slide_deck', 'slides'),
    { thread_id: null, class_id: 'c1', artifact_id: null, action: 'from_day', day: '2026-12-04', plan_id: PLAN, template_id: 'slide_deck', google: 'slides' });
  assert.deepEqual(turn({ day: '2026-12-04' }, 'exit_ticket', 'docx'),
    { thread_id: null, class_id: 'c1', artifact_id: null, action: 'from_day', day: '2026-12-04', template_id: 'exit_ticket', file: 'docx' });
  assert.equal(makeTurn('class=c1&day=2026-12-04').template_id, 'worksheet', 'a day’s lesson always names its kind');
  assert.equal(makeTurn('class=c1&day=2026-12-04&plan=not-a-plan').plan_id, undefined, 'a plan that is not an id is left out');
  assert.equal(makeTurn('class=c1&day=Friday'), null, 'a day that is not a date makes nothing');
  assert.equal(makeTurn('class=c1&day=Friday&standard=6.G.3').action, 'from_standard', 'and the address may still name a standard');
});

test('one press makes a worksheet or slides, as Create’s first screen would', () => {
  assert.deepEqual(quickMakes(false).map((m) => [m.id, m.label, m.file]),
    [['worksheet', 'Worksheet', null], ['slide_deck', 'Slides to teach from', null], ['student_slides', 'Slides students fill in', null]]);
  assert.deepEqual(quickMakes(true).map((m) => m.file), [null, 'slides', 'slides'], 'Google Slides when Drive is on');
  // The address a button opens asks Create for the same thing its own first screen does.
  const day = { day: '2026-12-04', plan: PLAN };
  for (const driveOn of [true, false]) {
    for (const make of quickMakes(driveOn)) {
      const asked = makeTurn(makeHref('c1', day, make.id, make.file).split('?')[1]);
      const first = make.id === 'worksheet' ? { template_id: 'worksheet' } : choiceTurn({ kind: 'slides', slides: make.id }, driveOn);
      assert.deepEqual({ template_id: asked.template_id, ...(asked.google ? { google: asked.google } : {}) }, first, `${make.id} ${driveOn}`);
      assert.equal(asked.file, undefined);
    }
  }
});

test('both types of slides can explicitly request the Sunburst photo style or the standard style', () => {
  for (const slides of ['slide_deck', 'student_slides']) {
    for (const imageStyle of ['photorealistic', 'standard']) {
      assert.deepEqual(choiceTurn({ kind: 'slides', slides, imageStyle }, true),
        { template_id: slides, google: 'slides', slide_image_style: imageStyle });
    }
  }
  assert.deepEqual(choiceTurn({ kind: 'worksheet', imageStyle: 'photorealistic' }, true), {});
});
test('the Create workspace sends the chosen student support for a worksheet or either slide deck', () => {
  for (const studentSupport of ['questions_only', 'tutorial', 'reading']) {
    assert.deepEqual(choiceTurn({ kind: 'worksheet', studentSupport }, false), { student_support: studentSupport });
    for (const slides of ['slide_deck', 'student_slides']) {
      assert.deepEqual(choiceTurn({ kind: 'slides', slides, studentSupport }, true),
        { template_id: slides, google: 'slides', student_support: studentSupport });
    }
  }
  for (const studentSupport of ['', 'unknown']) {
    assert.deepEqual(choiceTurn({ kind: 'worksheet', studentSupport }, true), {});
  }
  assert.deepEqual(choiceTurn({ kind: 'teacher_guide', studentSupport: 'reading' }, false), { template_id: 'teacher_guide' });
});

test('the Make dialog and day shortcuts carry the support into Create', () => {
  for (const target of [{ standard: '6.G.1' }, { lesson: '6.1' }, { day: '2026-12-10' }]) {
    for (const item of ['worksheet', 'slide_deck', 'student_slides']) {
      const href = makeHref('c1', target, item, null, 'questions_only');
      assert.equal(makeTurn(href.split('?')[1]).student_support, 'questions_only');
    }
  }
  for (const [item, support] of [['worksheet', 'unknown'], ['key_terms', 'reading']]) {
    assert.equal(makeTurn(`class=c1&standard=X&make=${item}&student_support=${support}`).student_support, undefined);
  }
});
