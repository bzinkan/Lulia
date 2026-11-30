import assert from 'node:assert/strict';
import test from 'node:test';
import {
  HMH_ORIGIN, HMH_READER_SOURCE, PING, classForProgram, classesForProgram, hmhBookmarkHref, hmhLessonUrl, lessonPlace, noProgramNote,
  parseBookContents, programFit, programForClass, readHmh, tileLabels, unmatchedLines,
} from '../src/lib/hmhContents.mjs';

const REF = '916F5F15BAE719E89283333F22B49A34';

test('the HMH part is one line of code that sends only to its Lulia and asks HMH for nothing', () => {
  const href = hmhBookmarkHref('https://lulialessonlab.com');
  const code = decodeURIComponent(href.slice('javascript:'.length));
  assert.ok(!/\n/.test(href));
  assert.doesNotThrow(() => new Function(code));
  assert.ok(code.includes("var LULIA = 'https://lulialessonlab.com'"));
  assert.doesNotMatch(HMH_READER_SOURCE, /\bfetch\(|XMLHttpRequest|sessionStorage|localStorage|\.submit\(/, 'it reads the page and nothing else');
  assert.match(HMH_READER_SOURCE, /#\\\/discover\\\/\(\[A-Za-z0-9_-\]\+\)\\\/\?\$/, 'a Discover program page');
  assert.match(HMH_READER_SOURCE, /pCID\\\/\(\[A-Fa-f0-9\]\{32\}\)/, 'a lesson page');
  assert.throws(() => hmhBookmarkHref('javascript:alert(1)'));
  assert.ok(HMH_ORIGIN.test('https://www.hmhco.com') && !HMH_ORIGIN.test('https://hmhco.com.evil.test'));
});

test('a reading is checked again in Lulia: only a program, lessons, an I Can and codes survive', () => {
  const raw = {
    kind: 'lulia-hmh-reading', version: 1, publisher: 'hmh', program: { id: 'IM_NL20_G6', name: 'Into Math: Grade 6' },
    lessons: [{ unit_label: 'Module 3', unit_name: 'Fraction Division', label: 'Lesson 1', title: 'Understand Fraction Division', ref: REF.toLowerCase() },
      { unit_label: 'Module 3', label: 'Lesson 2', title: 'No link', ref: 'not-a-ref' }],
    lesson: { ref: REF, unit_label: 'Module 3', label: 'Lesson 2', title: '  Explore  Division ', i_can: 'I can divide.',
      standards: ['OH.Math.6.NS.1', '<b>', 'OH.Math.5.NF.4'], standards_shown: true, extra: 'ignored',
      pieces: [{ group: 'Wrap-up', title: 'Exit Ticket: Explore Division', component: 'Exit Ticket', link: 'dropped' }, { title: 'no component' }] },
    students: ['never kept'],
  };
  const clean = readHmh(raw);
  assert.deepEqual(clean.program, { id: 'IM_NL20_G6', name: 'Into Math: Grade 6' });
  assert.equal(clean.lessons.length, 1);
  assert.equal(clean.lessons[0].ref, REF);
  assert.deepEqual(clean.lesson.standards, ['OH.Math.6.NS.1', 'OH.Math.5.NF.4']);
  assert.equal(clean.lesson.title, 'Explore Division');
  assert.deepEqual(clean.lesson.pieces, [{ title: 'Exit Ticket: Explore Division', component: 'Exit Ticket', group: 'Wrap-up' }]);
  assert.equal(clean.students, undefined);
  assert.equal(readHmh({ ...raw, publisher: 'ixl' }), null);
  assert.equal(readHmh({ ...raw, program: { id: 'bad id!', name: 'x' } }), null);
  assert.equal(readHmh({ ...raw, lessons: [], lesson: null }), null);
});

test('a program finds the class it is for: grade and subject', () => {
  assert.deepEqual(programFit('Into Math: Grade 6'), { subject: 'math', grades: [6] });
  assert.deepEqual(programFit('HMH Into Science: Grades 6-8'), { subject: 'science', grades: [6, 7, 8] });
  const classes = [
    { class_id: 'm5', name: '5 Mathematics', grade_level: '5', subject: 'Mathematics' },
    { class_id: 'm6', name: '6th Grade Mathematics', grade_level: '6', subject: 'Mathematics' },
    { class_id: 's6', name: '6th Grade Science', grade_level: '6', subject: 'Science' },
    { class_id: 's5', name: '5th Grade Science', grade_level: '5', subject: 'Science' },
  ];
  assert.deepEqual(classesForProgram('Into Math: Grade 6', classes).map((c) => c.class_id), ['m6']);
  assert.deepEqual(classesForProgram('HMH Into Science: Grades 6-8', classes).map((c) => c.class_id), ['s6']);
  assert.deepEqual(classesForProgram('Into Math: Grade 4', classes), []);
});

test('the bookmark knows four steps in HMH and presses only what shows things (Phase 107)', () => {
  for (const step of ['programs:', 'program:', 'tile:', 'lesson:']) assert.ok(HMH_READER_SOURCE.includes(step), step);
  assert.doesNotMatch(HMH_READER_SOURCE, /assign|favou?rite|my lessons|share|delete|save/i, 'nothing that changes HMH is named');
  assert.match(HMH_READER_SOURCE, /e\.origin !== LULIA \|\| e\.source !== w/, 'steps come only from the Lulia window it opened');
  assert.match(HMH_READER_SOURCE, /\^\(Module\|Unit\|Discipline\)\\s\*\\d\+\$/, 'a tile is a module, unit or discipline, nothing else');
});

test('a class reads from the HMH program for its subject and grade', () => {
  const names = ['HMH Into Science: Grades 6-8', 'Into Math: Accelerated 7', 'Into Math: Advanced 1', 'Into Math: Grade 6'];
  assert.equal(programForClass({ subject: 'Mathematics', grade_level: '6' }, names), 'Into Math: Grade 6');
  assert.equal(programForClass({ subject: 'Science', grade_level: '6' }, names), 'HMH Into Science: Grades 6-8');
  assert.equal(programForClass({ subject: 'Mathematics', grade_level: '5' }, names), 'Into Math: Grade 5', 'HMH offers it under Also available');
  assert.equal(programForClass({ subject: 'Science', grade_level: '5' }, names), null);
  assert.equal(programForClass({ subject: 'Reading', grade_level: '5' }, names), null);
  assert.deepEqual(tileLabels(['Program Overview', 'Discipline 1Engineering Design', 'Discipline 2Life Science', 'ResourcesOhio'], [3]),
    ['Discipline 1', 'Discipline 2']);
  assert.deepEqual(tileLabels(['WelcomeStart Here', 'Module 1Integer Concepts'], [6, 7]), ['Module 6', 'Module 7']);
});

test('student book pages come from the eBook contents pages, each lesson running to the next (Phase 108)', () => {
  const pages = [
    { page: 'pagefm20.xhtml', text: 'Module 20 Classify Two-Dimensional Figures Module Opener 495 Are You Ready? 496 Lesson 1 Identify and Classify Polygons 497 Lesson 2 Classify and Organize Triangles 501 Lesson 3 Classify and Organize Quadrilaterals 505 Lesson 4 Use Venn Diagrams to Classify Two-Dimensional Figures 509 Module Review 513' },
    { page: 'pagefm9.xhtml', text: 'Module 6 Understand Addition and Subtraction of Fractions with Unlike Denominators Module Opener 127 Are You Ready? 128 Lesson 1 Represent Fraction Sums and Differences 129 Lesson 2 Represent Addition with Different-Sized Parts 133 Lesson 3 Represent Subtraction with Different-Sized Parts 137 Lesson 4 Rewrite Fractions with a Common Denominator 141 Module Review 145 Build Understanding Connect Concepts and Skills Apply and Practice © Houghton Mifflin Harcourt Publishing Company ix' },
  ];
  const lessons = parseBookContents(pages);
  assert.deepEqual(lessons.slice(0, 2), [
    { unit_number: 6, unit_name: 'Understand Addition and Subtraction of Fractions with Unlike Denominators', lesson_number: 1,
      title: 'Represent Fraction Sums and Differences', first_page: 129, last_page: 132 },
    { unit_number: 6, unit_name: 'Understand Addition and Subtraction of Fractions with Unlike Denominators', lesson_number: 2,
      title: 'Represent Addition with Different-Sized Parts', first_page: 133, last_page: 136 },
  ]);
  assert.deepEqual(lessons.find((l) => l.unit_number === 6 && l.lesson_number === 4), {
    unit_number: 6, unit_name: 'Understand Addition and Subtraction of Fractions with Unlike Denominators', lesson_number: 4,
    title: 'Rewrite Fractions with a Common Denominator', first_page: 141, last_page: 144 });
  assert.equal(lessons.filter((l) => l.unit_number === 20).length, 4, 'pages in any order are read in the book\'s order');
  assert.deepEqual(parseBookContents([{ page: 'pagefm3.xhtml', text: 'Welcome to Into Math' }]), []);
});

test('the bookmark reads a lesson\'s labelled pieces and the eBook\'s contents pages only', () => {
  assert.match(HMH_READER_SOURCE, /MuiDataGrid-row/, 'pieces come from the lesson page\'s own list');
  assert.match(HMH_READER_SOURCE, /\\\/epub\\\/\(\[A-Za-z0-9_\.-\]\+\)/, 'the Student eBook is known by its address');
  assert.match(HMH_READER_SOURCE, /'#pagefm' \+ n/, 'it turns only the contents (front matter) pages');
  assert.match(HMH_READER_SOURCE, /n > 60/, 'and stops');
});

test('a bookmark clicked in a second HMH tab asks the open Lulia window for itself, and a finished one stays quiet', () => {
  assert.equal(PING, 'lulia-hmh-ping');
  assert.match(HMH_READER_SOURCE, /post\(\{ type: 'lulia-hmh-ping' \}\)/);
  assert.match(HMH_READER_SOURCE, /if \(stopped\) \{ return; \}/, 'a finished tab no longer answers a ready');
});

test('an HMH page goes to the class its program is for, whatever class is open (Phase 113)', () => {
  const classes = [
    { class_id: 'm5', name: '5 Mathematics', grade_level: '5', subject: 'Mathematics' },
    { class_id: 's5', name: '5th Grade Science', grade_level: '5', subject: 'Science' },
    { class_id: 'm6a', name: '6 Math A', grade_level: '6', subject: 'Math' },
    { class_id: 'm6b', name: '6 Math B', grade_level: '6', subject: 'Math' },
  ];
  assert.equal(classForProgram('Into Math: Grade 5', classes, { activeId: 's5' }), 'm5', 'math never lands in science');
  assert.equal(classForProgram('Into Math: Grade 5', classes, { activeId: 's5', rememberedId: 'm5' }), 'm5');
  assert.equal(classForProgram('Into Math: Grade 6', classes, { activeId: 'm6b', rememberedId: 'm6a' }), 'm6b', 'the open class, when the program is for it');
  assert.equal(classForProgram('Into Math: Grade 6', classes, { activeId: 'm5', rememberedId: 'm6a' }), 'm6a');
  assert.equal(classForProgram('Into Math: Grade 6', classes, { activeId: 'm5' }), null, 'two classes fit: the teacher is asked');
  assert.equal(classForProgram('Into Math: Grade 6', classes, { activeId: 'm5', rememberedId: 'gone' }), null);
  assert.equal(classForProgram('HMH Into Science: Grades 6-8', classes, { activeId: 's5' }), null, 'grades 6-8 is not grade 5');
});

test('a calendar that matches no HMH lesson is never called finished', () => {
  const gap = { name: '5 Mathematics', program: { id: 'IM_NL20_G5', name: 'Into Math: Grade 5' }, window: 11, matched: 0, unnamed: 0, unmatched: 11 };
  const lines = unmatchedLines([gap, { name: '6th Grade Mathematics', program: { id: 'x', name: 'y' }, window: 9, matched: 9, unnamed: 0, unmatched: 0 }]);
  assert.equal(lines.length, 1);
  assert.match(lines[0], /^5 Mathematics: 11 of its 11 lessons in the next four weeks could not be matched/);
  assert.match(unmatchedLines([{ ...gap, program: null, subject: 'Math', grade_level: '5', unmatched: 0, unnamed: 4 }])[0],
    /nothing from HMH is saved for it/);
  const other = { name: '5th Morning Work', subject: 'Other', grade_level: '5', program: null, window: 5, unnamed: 5, unmatched: 0 };
  assert.deepEqual(unmatchedLines([other, { ...other, subject: 'Science' }], ['HMH Into Science: Grades 6-8']), [], 'no HMH program, no nagging');
  assert.deepEqual(unmatchedLines(undefined), []);
});

test('a class with no HMH program is told so, and only when the programs are known', () => {
  const names = ['HMH Into Science: Grades 6-8', 'Into Math: Accelerated 7', 'Into Math: Advanced 1', 'Into Math: Grade 6'];
  const science = { name: '5th Grade Science', grade_level: '5', subject: 'Science' };
  assert.equal(noProgramNote(science, names), `Your HMH lists no grade 5 Science program. It lists ${names.join(', ')}.`);
  assert.equal(noProgramNote(science, []), null);
  assert.equal(noProgramNote({ grade_level: '6', subject: 'Science' }, names), null);
  assert.equal(noProgramNote({ grade_level: '5', subject: 'Mathematics' }, names), null, 'HMH offers Grade 5 math under Also available');
});

test('a lesson has a place and an HMH address', () => {
  assert.equal(lessonPlace({ unit_label: 'Module 3', lesson_label: 'Lesson 2' }), 'Module 3 · Lesson 2');
  assert.equal(lessonPlace({ label: 'Lesson 1' }), 'Lesson 1');
  assert.equal(hmhLessonUrl('IM_NL20_G6', REF.toLowerCase()), `https://www.hmhco.com/ui/#/allResources/IM_NL20_G6/pCID/${REF}`);
});
