import assert from 'node:assert/strict';
import test from 'node:test';
import vm from 'node:vm';
import {
  cleanGrid, gradeCell, gridFromCsv, ixlBookmarkHref, ixlNote, ixlPayload, matchStudents, plannedFor, practicedSkills,
  nearMatches, ixlChoicesFor,
  skillChoices, studentsFor, codeKey, gridGrade, readGrid, subjectKind, classesFor, scoreGridUrl,
  subjectButtons, classNameFor, schoolYear, startingTicks, keptTicks, readingFills, readingCell, resultLine,
} from '../src/lib/ixlGrid.mjs';

const LULIA = 'http://localhost:3092';

// A made-up Score Grid the way IXL's page holds it: the report sits in the store a score cell's React tree leads to.
function fakeIxlPage({ path = '/analytics/score-grid', loaded = true } = {}) {
  const state = {
    reportCommons: { globalOptions: { dateRange: { localStartDateIncl: { _year: 2026, _month: 11, _day: 23 },
      localEndDateIncl: { _year: 2026, _month: 11, _day: 29 } } } },
    scoreGridReport: { options: { selectedSubject: '2', selectedGrades: ['5'], selectedStandardDocInfo: null }, data: {
      gradeSubjectJson: [{ subject: 0, subjectName: 'Math', subjectEnumName: 'MATH', gradeLabel: 'Grade' },
        { subject: 2, subjectName: 'Science', subjectEnumName: 'SCIENCE' }],
      skillPlanJson: [{ name: 'Jordan Reed’s growth plan', value: 1 }],
      reportJson: {
      studentLegend: [
        { userId: 101, firstName: 'Jordan', lastName: 'Reed', studentId: 'S-0091' },
        { userId: 102, firstName: 'Maya', lastName: 'Flint', studentId: 'S-0092' },
      ],
      table: [{ gradeShortOrdinal: '5th', categories: [{ categoryName: 'Whole numbers and place value', skills: [
        { permacode: '83P', enhancedSkillCode: '5-A.2', skillCode: 'A.2', taglessSkillName: 'Place value', skillName: '<b>Place value</b>',
          screenshot: 'https://example.invalid/x.png',
          studentMap: { 101: { userId: 101, score: 79, questionsAnswered: 104, secondsSpent: 2700 },
            102: { userId: 102, score: 100, questionsAnswered: 31, secondsSpent: 600 } } },
        { permacode: 'ZEC', enhancedSkillCode: '5-A.5', taglessSkillName: 'Spell word names', studentMap: {} },
        { permacode: 'GZR', enhancedSkillCode: '5-E.9', taglessSkillName: 'Divide by 2-digit numbers', studentMap: {},
          suggestedStudents: [102], coteacherSuggestedStudents: [] },
      ] }] }],
    } } },
  };
  const store = { getState: () => state };
  const cell = { '__reactFiber$abc': { memoizedProps: { className: 'x' }, return: { memoizedProps: { data: {} },
    return: { memoizedProps: loaded ? { store } : {}, return: null } } } };
  const posted = [];
  const listeners = [];
  const opened = { postMessage: (data, origin) => posted.push({ data, origin }) };
  const alerts = [];
  const notes = [];
  const document = {
    querySelectorAll: () => [cell], getElementById: () => null,
    createElement: () => ({ style: {}, setAttribute() {}, remove() {}, parentNode: null }),
    body: { appendChild: (el) => notes.push(el.textContent) },
  };
  const window = {
    open: (url, name) => { opened.url = url; opened.name = name; return opened; },
    addEventListener: (type, fn) => listeners.push(fn),
    removeEventListener: (type, fn) => listeners.splice(listeners.indexOf(fn), 1),
    alert: (m) => alerts.push(m),
  };
  const context = vm.createContext({
    window, location: { hostname: 'www.ixl.com', pathname: path },
    document, setTimeout: () => 0,
  });
  return { context, opened, posted, listeners, alerts, notes };
}

function runBookmark(page) {
  const href = ixlBookmarkHref(LULIA);
  assert.ok(href.startsWith('javascript:(function luliaIxl(openLulia) {'));
  assert.ok(!/\s{2}|\n/.test(href), 'one line');
  vm.runInContext(decodeURIComponent(href.slice('javascript:'.length)), page.context);
}

test('the bookmark reads the Score Grid, opens Lulia and hands the reading only to that window', () => {
  const page = fakeIxlPage();
  runBookmark(page);
  assert.equal(page.opened.url, LULIA + '/grades/ixl');
  assert.equal(page.posted.length, 0, 'nothing is sent before Lulia says it is ready');
  const hear = page.listeners[0];
  hear({ origin: 'https://evil.example', source: page.opened, data: { type: 'lulia-ixl-ready' } });
  hear({ origin: LULIA, source: {}, data: { type: 'lulia-ixl-ready' } });
  assert.equal(page.posted.length, 0, 'another page or window gets nothing');
  hear({ origin: LULIA, source: page.opened, data: { type: 'lulia-ixl-ready' } });
  assert.equal(page.posted.length, 1);
  assert.equal(page.posted[0].origin, LULIA);
  const report = JSON.parse(JSON.stringify(page.posted[0].data.grid));   // as postMessage copies it out of IXL's page
  assert.equal(report.kind, 'lulia-ixl-report');
  assert.deepEqual(report.students[0], { userId: 101, firstName: 'Jordan', lastName: 'Reed' }, 'IXL’s student ID number is left on the page');
  assert.ok(!JSON.stringify(report).includes('growth plan'), 'the growth plans, which name students, are left on the page');
  assert.ok(!JSON.stringify(report).includes('example.invalid'), 'pictures are left on the page');
  hear({ origin: LULIA, source: page.opened, data: { type: 'lulia-ixl-ready' } });
  assert.equal(page.posted.length, 1, 'handed over once');
  assert.deepEqual(page.notes, ['Sending grade 5 Science to Lulia...',
    'Sent grade 5 Science to Lulia. For another subject, choose it in the Subject menu here, then click Lulia IXL again.'],
    'the IXL page says what it sent and how to do the next subject');
  const grid = readGrid(report);
  assert.equal(grid.outdated, false);
  assert.equal(grid.start, '2026-11-23');
  assert.equal(grid.end, '2026-11-29');
  assert.equal(grid.subject, 'Science');
  assert.equal(grid.subjectId, 2);
  assert.deepEqual(grid.subjects, [{ id: 0, name: 'Math' }, { id: 2, name: 'Science' }]);
  assert.deepEqual(grid.grades, ['5']);
  assert.equal(grid.students[1].name, 'Maya Flint');
  assert.deepEqual(grid.skills.map((k) => k.skill), ['83P', 'GZR'], 'a skill nobody practised is left out unless it is starred');
  assert.deepEqual(grid.skills[0].cells[0], { id: '101', score: 79, questions: 104, seconds: 2700 });
  assert.deepEqual(grid.skills[1].suggested, ['102']);
  assert.equal(grid.skills[0].name, 'Place value');
});

test('a reading from a bookmark before version 4 is still read, and says it is older', () => {
  const old = readGrid({ kind: 'lulia-ixl-grid', version: 1, reader: 3, start: '2026-11-23', end: '2026-11-29',
    students: [{ id: '1', first: 'Jordan', last: 'Reed' }], skills: [{ skill: '83P', code: '5-A.2', name: 'Place value', cells: [['1', 70, 9, 60]] }] });
  assert.equal(old.outdated, true);
  assert.equal(old.skills.length, 1);
  assert.equal(readGrid({ kind: 'lulia-ixl-report', version: 1, students: 'x', table: [] }), null);
});

test('a reading goes to the class of its grade and subject', () => {
  assert.equal(subjectKind('Mathematics'), 'math');
  assert.equal(subjectKind('Math'), 'math');
  assert.equal(subjectKind('Science'), 'science');
  assert.equal(subjectKind('English language arts'), 'ela');
  assert.equal(subjectKind('Spanish language arts'), 'sla');
  assert.equal(subjectKind('Homeroom'), null);
  const classes = [
    { class_id: 'm5', grade_level: '5', subject: 'Mathematics' }, { class_id: 's5', grade_level: '5', subject: 'Science' },
    { class_id: 'm6', grade_level: '6', subject: 'Mathematics' }, { class_id: 's6', grade_level: '06', subject: 'Science' },
  ];
  const grid = (code, subject) => ({ subject, skills: [{ code }] });
  assert.deepEqual(classesFor(grid('5-A.2', 'Science'), classes).map((c) => c.class_id), ['s5']);
  assert.deepEqual(classesFor(grid('6-R.1', 'Science'), classes).map((c) => c.class_id), ['s6']);
  assert.deepEqual(classesFor(grid('5-A.2', 'Math'), classes).map((c) => c.class_id), ['m5']);
  assert.deepEqual(classesFor(grid('5-A.2', null), classes).map((c) => c.class_id), ['m5', 's5'], 'a file names no subject');
});

test('on another page, or before the grid has loaded, the bookmark says what to do and reads nothing', () => {
  const elsewhere = fakeIxlPage({ path: '/analytics/student-usage' });
  runBookmark(elsewhere);
  assert.equal(elsewhere.opened.url, undefined);
  assert.match(elsewhere.alerts[0], /Score Grid/);
  const loading = fakeIxlPage({ loaded: false });
  runBookmark(loading);
  assert.equal(loading.opened.url, undefined);
  assert.match(loading.alerts[0], /finished loading/);
  assert.throws(() => ixlBookmarkHref('javascript:alert(1)'));
});

test('anything that is not a reading, or does not belong in one, is dropped on arrival', () => {
  assert.equal(cleanGrid(null), null);
  assert.equal(cleanGrid({ kind: 'other', version: 1, students: [], skills: [] }), null);
  const grid = cleanGrid({ kind: 'lulia-ixl-grid', version: 1, start: 'yesterday', end: '2026-11-29',
    students: [{ id: '5', first: 'Avery', last: 'Stone', password: 'x' }, { id: 'abc', first: 'Not', last: 'Anumber' }],
    skills: [
      { skill: '83P', code: '5-A.2', name: 'Place value', cells: [['5', 101, 1, 1], ['5', 70, -1, 30], ['9', 90, 1, 1]] },
      { skill: 'bad skill!', name: 'x', cells: [['5', 50, 1, 1]] },
    ] });
  assert.deepEqual(grid.students, [{ id: '5', first: 'Avery', last: 'Stone', name: 'Avery Stone' }]);
  assert.equal(grid.start, null);
  assert.deepEqual(grid.skills.map((k) => k.skill), ['83P']);
  assert.deepEqual(grid.skills[0].cells, [{ id: '5', score: 70, questions: null, seconds: 30 }]);
});

test('the Score Grid file reads the same way, SmartScores only', () => {
  const csv = 'Category,Fifth-grade skill code,Skill name,Permanent Skill ID,"Jordan Reed","Maya Flint"\r\n'
    + '"Whole numbers and place value",A.1,"Convert between standard and expanded form",HU7,,32\r\n'
    + '"Whole numbers and place value",A.2,"Place value",83P,100,50\r\n'
    + '"Whole numbers and place value",A.5,"Spell word names",ZEC\r\n';
  const grid = gridFromCsv(csv);
  assert.equal(grid.from, 'file');
  assert.deepEqual(grid.students.map((s) => s.name), ['Jordan Reed', 'Maya Flint']);
  assert.deepEqual(grid.skills.map((k) => [k.skill, k.code, k.cells.length]), [['HU7', 'A.1', 1], ['83P', 'A.2', 2]]);
  assert.deepEqual(grid.skills[1].cells[0], { id: '4', score: 100, questions: null, seconds: null });
  assert.throws(() => gridFromCsv('Student,Score\r\nJordan,9\r\n'), /Score Grid file/);
});

test('the class’s rule: the better of SmartScore toward the goal and questions toward the questions goal', () => {
  const rule = { goal: 80, questions: 100, points: 10 };
  assert.deepEqual(gradeCell(85, 30, rule), { points: 10, why: 'Reached a SmartScore of 80' });
  assert.deepEqual(gradeCell(52, 110, rule), { points: 10, why: 'Answered 110 questions' });
  assert.deepEqual(gradeCell(60, 40, rule), { points: 7.5, why: 'SmartScore 60 of 80' });
  assert.deepEqual(gradeCell(20, 70, rule), { points: 7, why: '70 of 100 questions' });
  assert.equal(gradeCell(52, 500, { goal: 80, questions: null, points: 10 }).points, 6.5);
  assert.equal(gradeCell(58, null, { goal: 80, questions: null, points: 5 }).points, 3.6);
});

test('names match only when each side has exactly one, and a teacher’s pick wins', () => {
  const ixl = [
    { id: '1', name: 'Jordan Reed' }, { id: '2', name: 'Maya Flint' }, { id: '3', name: 'Ava Gray' },
    { id: '4', name: 'Ava Gray' }, { id: '5', name: 'Noah  Vale' }, { id: '6', name: 'Cy Lane' },
  ];
  const roster = [
    { student_id: 'a', display_name: 'Reed, Jordan' }, { student_id: 'b', display_name: 'Maya Flint' },
    { student_id: 'c', display_name: 'Ava Gray' }, { student_id: 'd', display_name: 'Noah Vale' },
    { student_id: 'e', display_name: 'Cyrus Lane' },
  ];
  const m = matchStudents(ixl, roster, { 6: 'e' });
  assert.deepEqual(m.matches, { 1: 'a', 2: 'b', 5: 'd', 6: 'e' });
  assert.deepEqual(m.unmatched.map((s) => s.id), ['3', '4'], 'two IXL students with one name are never guessed');
  assert.deepEqual(m.unused.map((r) => r.student_id), ['c']);
  const skipped = matchStudents(ixl, roster, { 2: 'skip' });
  assert.equal(skipped.matches[2], undefined);
});

test('the skills shown are the ones this class practised, and the server gets IDs, never names', () => {
  const grid = cleanGrid({ kind: 'lulia-ixl-grid', version: 1, start: '2026-11-23', end: '2026-11-29',
    students: [{ id: '1', first: 'Jordan', last: 'Reed' }, { id: '2', first: 'Maya', last: 'Flint' }, { id: '3', first: 'Other', last: 'Section' }],
    skills: [
      { skill: 'HU7', code: '5-A.1', name: 'Expanded form', cells: [['1', 50, 10, 60], ['3', 90, 5, 60]] },
      { skill: '83P', code: '5-A.2', name: 'Place value', cells: [['1', 79, 104, 2700], ['2', 100, 31, 600]] },
      { skill: 'ESA', code: '5-A.3', name: 'Other section only', cells: [['3', 40, 9, 60]] },
    ] });
  const matches = { 1: 'a', 2: 'b' };
  assert.deepEqual(practicedSkills(grid, matches).map((k) => [k.skill, k.count, k.average]), [['83P', 2, 90], ['HU7', 1, 50]]);
  const body = ixlPayload(grid, ['83P'], matches, { goal: 80, questions: 100, points: 10, category: 'homework' });
  assert.deepEqual(body.skills, [{ skill: '83P', code: '5-A.2', name: 'Place value', grade: null, students: ['a', 'b'] }]);
  assert.deepEqual(body.cells.map((c) => [c.student_id, c.score, c.questions]), [['a', 79, 104], ['b', 100, 31]]);
  assert.deepEqual(body.students, ['a', 'b']);
  assert.ok(!JSON.stringify(body).includes('Reed'));
  assert.equal(body.rule.category, 'homework');
});

test('a reading writes the cells the server writes (tools/ixl_grades.fills)', () => {
  for (const keep of [false, true]) {
    assert.equal(readingFills(null, keep), true, 'an empty cell');
    assert.equal(readingFills({ status: 'missing', typed: false }, keep), true, 'IXL’s own Missing');
    assert.equal(readingFills({ status: 'score', typed: true }, keep), false, 'a typed score');
    assert.equal(readingFills({ status: 'excused', typed: true }, keep), false, 'an excuse');
  }
  assert.equal(readingFills({ status: 'score', typed: false }, false), true);
  assert.equal(readingFills({ status: 'score', typed: false }, true), false);
  assert.equal(readingFills({ status: 'missing', typed: true }, false), false);
  assert.equal(readingFills({ status: 'missing', typed: true }, true), true);
});

test('late work: Only fill shows the late students as new, out of the column’s points, and keeps every score', () => {
  const rule = { goal: 80, questions: 100, points: 20 };
  const column = { points: 10, marks: {
    a: { status: 'score', points: 10, typed: false }, b: { status: 'score', points: 6, typed: true },
    c: { status: 'missing', points: null, typed: true }, d: { status: 'missing', points: null, typed: false },
  } };
  const at = (studentId, cell, keepScores, isFor = true) => readingCell({ cell, isFor, column, studentId, keepScores, rule });
  const did = (score, questions) => ({ score, questions });
  assert.deepEqual(at('a', did(40, 50), true), { kind: 'stays', mark: column.marks.a, typed: false });
  assert.deepEqual(at('b', did(100, 60), true), { kind: 'stays', mark: column.marks.b, typed: true });
  assert.deepEqual(at('c', did(80, 25), true), { kind: 'score', points: 10, outOf: 10, why: 'Reached a SmartScore of 80', fresh: true });
  assert.deepEqual(at('d', did(60, 20), true), { kind: 'score', points: 7.5, outOf: 10, why: 'SmartScore 60 of 80', fresh: true });
  assert.deepEqual(at('d', null, true), { kind: 'missing' }, 'still no practice');
  assert.deepEqual(at('e', null, true), { kind: 'missing' }, 'found in IXL now, no practice');
  // Update every score: a reading's own score is rewritten on the reading's points, the teacher's stay.
  assert.deepEqual(at('a', did(40, 50), false), { kind: 'score', points: 10, outOf: 20, why: 'SmartScore 40 of 80', fresh: false });
  assert.equal(at('b', did(100, 60), false).kind, 'stays');
  assert.equal(at('c', did(80, 25), false).kind, 'stays', 'a Missing the teacher marked is theirs unless they choose Only fill');
  // Not one of the students the skill is for: an earlier reading's mark goes, unless it is kept.
  assert.deepEqual(at('a', null, false, false), { kind: 'not_for' });
  assert.equal(at('a', null, true, false).kind, 'stays');
  assert.equal(at('b', null, false, false).kind, 'stays');
  // A skill with no column yet is filled whatever the choice, on the reading's points.
  const fresh = readingCell({ cell: did(80, 0), isFor: true, column: undefined, studentId: 'a', keepScores: true, rule });
  assert.deepEqual(fresh, { kind: 'score', points: 20, outOf: 20, why: 'Reached a SmartScore of 80', fresh: false });
});

test('the server is told to keep the scores, and what it did is said in one line', () => {
  const grid = cleanGrid({ kind: 'lulia-ixl-grid', version: 1, start: '2026-11-30', end: '2026-12-09',
    students: [{ id: '1', first: 'Lena', last: 'Park' }],
    skills: [{ skill: 'R3G', code: '6-R.3', name: 'Graph points', cells: [['1', 85, 30, 900]] }] });
  const rule = { goal: 80, questions: 100, points: 10, category: 'classwork' };
  assert.equal(ixlPayload(grid, ['R3G'], { 1: 'a' }, rule).keep_scores, false);
  assert.equal(ixlPayload(grid, ['R3G'], { 1: 'a' }, rule, false, true).keep_scores, true);
  const title = 'IXL 6-R.3 Graph points';
  assert.equal(resultLine({ title, new: false, filled: 2, missing: 1, left: 19, kept: 1, kept_scores: true }),
    `${title}: 2 new scores, 1 missing, 19 scores already there left as they were, 1 you typed yourself left as it was (updated)`);
  assert.equal(resultLine({ title, new: false, filled: 0, missing: 0, left: 22, kept: 0, kept_scores: true }),
    `${title}: 0 new scores, 22 scores already there left as they were (updated)`);
  assert.equal(resultLine({ title, new: true, filled: 22, missing: 1, left: 0, kept: 0, kept_scores: false }),
    `${title}: 22 scores, 1 missing`);
});

test('a cell filled from IXL says what it came from', () => {
  assert.equal(ixlNote({ source: 'ixl', smart_score: 79, questions: 104, seconds: 2700, why: 'Answered 104 questions' }),
    'SmartScore 79 · 104 questions · 45 min (Answered 104 questions)');
  assert.equal(ixlNote({ source: 'ixl', questions: 0 }), 'No practice on this skill in the dates read from IXL');
});

const STARRED = () => cleanGrid({ kind: 'lulia-ixl-grid', version: 1, start: '2026-11-23', end: '2026-11-29',
  students: [{ id: '1', first: 'Jordan', last: 'Reed' }, { id: '2', first: 'Maya', last: 'Flint' }, { id: '3', first: 'Avery', last: 'Stone' },
    { id: '4', first: 'Noah', last: 'Vale' }, { id: '9', first: 'Other', last: 'Section' }],
  skills: [
    { skill: '83P', code: '5-A.2', name: 'Place value', suggested: ['1', '2', '9'], cells: [['1', 79, 104, 2700]] },
    { skill: 'HU7', code: '5-A.1', name: 'Expanded form', cells: [['1', 50, 10, 60], ['2', 70, 20, 60], ['3', 90, 5, 60]] },
    { skill: 'ESA', code: '5-A.3', name: 'Relationship between place values', cells: [['4', 40, 9, 60]] },
    { skill: 'DZS', code: '5-A.4', name: 'Write numbers in words', suggested: ['9'], cells: [['9', 80, 9, 60]] },
    { skill: 'D9N', code: '5-L.3', name: 'Add fractions with unlike denominators', cells: [] , suggested: ['3'] },
  ] });

test('starred and planned skills come first, then the unit’s, then the most practised', () => {
  const matches = { 1: 'a', 2: 'b', 3: 'c', 4: 'd' };
  const planned = [{ what: 'IXL A.3 by Friday', ref: null, date: '2026-11-25' }];
  const grid = STARRED();
  grid.skills.find((k) => k.skill === 'HU7').standards = ['5.NBT.3'];
  grid.skills.find((k) => k.skill === 'ESA').standards = ['5.NBT.1', '5.NBT.2'];
  const choices = skillChoices(grid, matches, planned, ['5.NBT.3a', '5.NBT.1']);
  const by = Object.fromEntries(choices.map((k) => [k.skill, k]));
  assert.deepEqual(choices.map((k) => k.skill), ['ESA', '83P', 'D9N', 'HU7'], 'marked first (the unit’s among them first), then the rest');
  assert.equal(by['83P'].suggestedTo, 2, 'starred for two of this class’s students (one star was for another section)');
  assert.equal(by.ESA.planned.date, '2026-11-25');
  assert.equal(by.D9N.count, 0, 'a starred skill nobody has done yet is still there');
  assert.equal(by.HU7.inUnit, true, 'IXL lines it up with 5.NBT.3, which the unit holds as 5.NBT.3a');
  assert.deepEqual(by.ESA.unitStandards, ['5.NBT.1']);
  assert.equal(by['83P'].inUnit, false);
  assert.equal(by.DZS, undefined, 'starred only for another section and practised by none of this class');
});

test('Lulia ticks the starred and planned skills; a teacher who keeps one keeps one when the list is worked out again', () => {
  const planned = [{ what: 'IXL A.3 by Friday', ref: null, date: '2026-11-25' }];
  const grid = STARRED();
  grid.skills.find((k) => k.skill === 'HU7').standards = ['5.NBT.3'];
  const before = skillChoices(grid, { 1: 'a', 2: 'b', 3: 'c' }, planned, ['5.NBT.3']);
  assert.deepEqual(startingTicks(before, true), ['83P', 'ESA', 'D9N'], 'starred or planned, never HU7 for being the most practised');
  assert.deepEqual(startingTicks(skillChoices(grid, { 1: 'a', 2: 'b' }, [], ['5.NBT.3']).filter((k) => !k.starred), true), ['HU7'],
    'with nothing starred or planned, the unit’s skills the class practised');
  assert.deepEqual(startingTicks(skillChoices(grid, { 1: 'a', 2: 'b' }, [], []).filter((k) => !k.starred), false), [],
    'and without a unit, nothing');

  // The teacher leaves two of three out. A name matched by hand works the list out again: their one stays the only one.
  const mine = ['83P'];
  const after = skillChoices(grid, { 1: 'a', 2: 'b', 3: 'c', 4: 'd' }, planned, ['5.NBT.3']);
  assert.ok(startingTicks(after, true).length > 1, 'Lulia’s own ticks would have put the others back');
  assert.deepEqual(keptTicks(mine, after), ['83P']);
  assert.deepEqual(keptTicks(['83P', 'GONE'], after), ['83P'], 'a skill no longer listed is not added behind the teacher’s back');
  assert.deepEqual(keptTicks([], after), [], 'cleared stays cleared');
});

test('a standard’s code compares the way both sides write it', () => {
  assert.deepEqual(['5.NF.1', '5.nf.1', '5.G.1a', '5.G.1.lp.b', '5.NBT.5', ' 5.OA.2 '].map(codeKey),
    ['5.NF.1', '5.NF.1', '5.G.1', '5.G.1', '5.NBT.5', '5.OA.2']);
  assert.notEqual(codeKey('5.NF.1'), codeKey('5.NF.10'));
});

test('with IXL’s Standards view on, the bookmark reads each skill’s standards, once a skill', () => {
  const page = fakeIxlPage();
  const report = page.context.document.querySelectorAll()[0]['__reactFiber$abc'].return.return.memoizedProps.store.getState();
  const skill = report.scoreGridReport.data.reportJson.table[0].categories[0].skills[0];
  report.scoreGridReport.data.reportJson.table = [
    { standardName: 'Explain patterns in zeros', standardCode: '5.NBT.2', skills: [skill] },
    { standardName: 'Read, write and compare decimals', standardCode: '5.NBT.3', skills: [{ ...skill }] },
  ];
  report.reportCommons.globalOptions.dateRange = { localStartDateIncl: '2026-11-23', localEndDateIncl: '2026-11-29' };
  runBookmark(page);
  page.listeners[0]({ origin: LULIA, source: page.opened, data: { type: 'lulia-ixl-ready' } });
  const grid = readGrid(JSON.parse(JSON.stringify(page.posted[0].data.grid)));
  assert.equal(grid.byStandard, true);
  assert.equal(grid.start, '2026-11-23');
  assert.equal(grid.skills.length, 1, 'one skill under two standards is one skill');
  assert.deepEqual(grid.skills[0].standards, ['5.NBT.2', '5.NBT.3']);
  assert.equal(grid.skills[0].cells.length, 2);
  assert.equal(grid.outdated, false);
});

test('a starred skill can be missing only for the students it was starred for', () => {
  const matches = { 1: 'a', 2: 'b', 3: 'c', 4: 'd' };
  const grid = STARRED();
  assert.deepEqual(studentsFor(grid.skills[0], matches).sort(), ['a', 'b']);
  assert.deepEqual(studentsFor(grid.skills[1], matches).sort(), ['a', 'b', 'c', 'd']);
  const body = ixlPayload(grid, ['83P', 'HU7'], matches, { goal: 80, questions: null, points: 10 });
  assert.deepEqual(body.skills.map((k) => [k.skill, k.students.sort()]), [['83P', ['a', 'b']], ['HU7', ['a', 'b', 'c', 'd']]]);
});

test('a Next Week line names a skill by its code, its shortcut or its name, never by a shared word', () => {
  const k = { skill: '83P', code: '5-A.2', name: 'Place value' };
  for (const line of [{ what: 'IXL A.2 by Friday' }, { what: 'Do 5-A.2' }, { ref: 'A.2', what: 'x' }, { ref: '83P', what: 'x' },
    { ref: '5-A.2', what: 'x' }, { what: 'Practice place value with IXL' }]) {
    assert.ok(plannedFor(k, [line]), JSON.stringify(line));
  }
  for (const line of [{ what: 'A.21 practice' }, { what: 'AX2' }, { what: 'IXL AA.2' }, { what: 'value' }, { ref: 'A.21', what: 'x' }]) {
    assert.equal(plannedFor(k, [line]), null, JSON.stringify(line));
  }
});

test('a reading from an older bookmark says so, so the teacher replaces it', () => {
  const old = cleanGrid({ kind: 'lulia-ixl-grid', version: 1, start: '2026-11-23', end: '2026-11-29',
    students: [{ id: '1', first: 'Jordan', last: 'Reed' }], skills: [{ skill: '83P', code: '5-A.2', name: 'Place value', cells: [['1', 70, 9, 60]] }] });
  assert.equal(old.outdated, true);
  assert.equal(gridFromCsv('Category,Fifth-grade skill code,Skill name,Permanent Skill ID,"Jordan Reed"\r\nX,A.2,Place value,83P,70\r\n').outdated, undefined);
});

test('the grade of an IXL reading is the grade most of its skills carry', () => {
  assert.equal(gridGrade({ skills: [{ code: '5-A.2' }, { code: '5-E.10' }, { code: '6-R.1' }] }), '5');
  assert.equal(gridGrade({ skills: [{ code: 'K-B.1' }] }), 'K');
  assert.equal(gridGrade({ skills: [{ code: 'A.2' }] }), null);
  assert.equal(gridGrade(null), null);
});

test('IXL’s Score Grid opens on a subject and grade from its address', () => {
  assert.equal(scoreGridUrl(2, ['5']), 'https://www.ixl.com/analytics/score-grid#subject=2&grades=5');
  assert.equal(scoreGridUrl(0, ['5', '6']), 'https://www.ixl.com/analytics/score-grid#subject=0&grades=5,6');
  assert.equal(scoreGridUrl(null, ['x']), 'https://www.ixl.com/analytics/score-grid');
});

test('a subject gets a button only when the teacher teaches it; the rest of IXL waits behind More', () => {
  const ixl = [{ id: 0, name: 'Math' }, { id: 1, name: 'English language arts' }, { id: 2, name: 'Science' }, { id: 5, name: 'Spanish language arts' }];
  const names = (r) => [r.shown.map((x) => x.name), r.more.map((x) => x.name)];
  assert.deepEqual(names(subjectButtons(ixl, { mine: ['math', 'science'], hidden: [] }, { readingKind: 'math' })),
    [['Science'], ['English language arts', 'Spanish language arts']], 'read Math and Science: ELA and Spanish are not his');
  assert.deepEqual(names(subjectButtons(ixl, { mine: ['math'], hidden: [] }, { readingKind: 'math', teaches: ['science'] })),
    [['Science'], ['English language arts', 'Spanish language arts']], 'a Lulia class in Science counts as teaching it');
  assert.deepEqual(names(subjectButtons(ixl, { mine: ['science', 'sla'], hidden: ['sla'] }, { readingKind: 'science', classKinds: ['math'] })),
    [[], ['English language arts']], 'a hidden subject and one with a class at this grade are not offered here');
});

test('a class made from an IXL reading is named and dated for it', () => {
  assert.equal(classNameFor('5', 'science'), '5th Science');
  assert.equal(classNameFor('6', 'math'), '6th Math');
  assert.equal(classNameFor('1', 'ela'), '1st ELA');
  assert.equal(classNameFor('K', 'math'), 'K Math');
  assert.equal(schoolYear(new Date(2026, 10, 29)), '2026-2027');
  assert.equal(schoolYear(new Date(2027, 2, 1)), '2026-2027');
});

test('a name IXL spells differently is asked about, never paired by itself', () => {
  const ixl = [{ id: '1', name: "Kae'den Parks" }, { id: '2', name: 'Nicole Wills' }, { id: '3', name: 'Ava Gray' },
    { id: '4', name: 'Ayden Gray' }, { id: '5', name: 'Rowan Hill' }];
  const roster = [{ student_id: 'a', display_name: "Kay'den Parks", class_number: 1 },
    { student_id: 'b', display_name: 'Nichole Wills', class_number: 2 },
    { student_id: 'c', display_name: 'Avah Gray', class_number: 3 }, { student_id: 'd', display_name: 'Rowan Hill', class_number: 4 }];
  const m = matchStudents(ixl, roster);
  assert.deepEqual(m.matches, { 5: 'd' });
  assert.deepEqual(nearMatches(m).map((x) => [x.student_id, x.ixl_id]), [['a', '1'], ['b', '2'], ['c', '3']]);
  assert.deepEqual(nearMatches(m, { 2: 'skip' }, { a: ['1'] }).map((x) => x.student_id), ['c'],
    'a name marked not in this class, or a pair called two children, is not asked again');
  assert.deepEqual(ixlChoicesFor(roster[2], m).map((s) => s.name).slice(0, 1), ['Ava Gray']);
  const paired = matchStudents(ixl, roster, { 1: 'a', 2: 'b' });
  assert.deepEqual(paired.matches, { 1: 'a', 2: 'b', 5: 'd' }, 'the teacher said yes');
});
