import assert from 'node:assert/strict';
import test from 'node:test';
import {
  HMH_ORIGIN, HMH_READER_SOURCE, classesForProgram, hmhBookmarkHref, hmhLessonUrl, lessonPlace, programFit, programForClass,
  readHmh, tileLabels,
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
      standards: ['OH.Math.6.NS.1', '<b>', 'OH.Math.5.NF.4'], standards_shown: true, extra: 'ignored' },
    students: ['never kept'],
  };
  const clean = readHmh(raw);
  assert.deepEqual(clean.program, { id: 'IM_NL20_G6', name: 'Into Math: Grade 6' });
  assert.equal(clean.lessons.length, 1);
  assert.equal(clean.lessons[0].ref, REF);
  assert.deepEqual(clean.lesson.standards, ['OH.Math.6.NS.1', 'OH.Math.5.NF.4']);
  assert.equal(clean.lesson.title, 'Explore Division');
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

test('a lesson has a place and an HMH address', () => {
  assert.equal(lessonPlace({ unit_label: 'Module 3', lesson_label: 'Lesson 2' }), 'Module 3 · Lesson 2');
  assert.equal(lessonPlace({ label: 'Lesson 1' }), 'Lesson 1');
  assert.equal(hmhLessonUrl('IM_NL20_G6', REF.toLowerCase()), `https://www.hmhco.com/ui/#/allResources/IM_NL20_G6/pCID/${REF}`);
});
