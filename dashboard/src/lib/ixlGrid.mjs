// "🟧 Lulia IXL" (Phase 104): a bookmark the teacher keeps in the bookmarks bar, clicked on IXL's Score Grid. IXL's
// page already holds, for every student and skill, the SmartScore, the questions answered and the time spent (the
// grid's own hover shows them); its exported file has the SmartScores only. The bookmark reads what the page holds,
// opens Lulia's Add from IXL, and hands the reading to that window alone (decision 54: IXL's pages are read by code,
// and students never reach a model). Names are matched to the class list here, in the teacher's browser; the server
// gets Lulia's own student IDs.
import { csvRows } from '../components/report-share/reportImport.mjs';
import { byLikeness, nearPairs } from './nameMatch.mjs';

// The one 🟧 Lulia bookmark reads IXL and fills OptionC (luliaBookmark.mjs); this is its name everywhere.
export const IXL_BOOKMARK_NAME = '🟧 Lulia';
export const SCORE_GRID_URL = 'https://www.ixl.com/analytics/score-grid';
export const IXL_ICON = 'https://www.ixl.com/favicon.ico';
export const READY = 'lulia-ixl-ready';
export const GRID = 'lulia-ixl-grid';
export const IXL_ORIGIN = /^https:\/\/(?:[a-z0-9-]+\.)*ixl\.com$/;
// A bookmark is a frozen copy of its code, and IXL's pages may not load code or send requests to Lulia (its
// content security policy), so a change to the bookmark means the teacher drags it again. Since version 4 the
// bookmark hands over IXL's report itself, trimmed to what grading needs, and this page reads it (gridFromReport):
// what Lulia understands of the report can change here without a new bookmark. Raise this only when the bookmark
// must send something it leaves out now (2: IXL's stars; 3: standards; 4: the report itself, with its subject).
export const READER_VERSION = 4;
export const REPORT = 'lulia-ixl-report';

// Runs on IXL's page when the bookmark is clicked. Every statement ends in a semicolon and there are no line comments,
// because the bookmark's address is this code on one line. It finds the page's own report through the React tree of
// the score cells (the store the page draws from), keeps only names, skills and the three numbers, and gives them to
// the Lulia window it opened, once that window says it is ready.
export const IXL_READER_SOURCE = String.raw`function luliaIxl(openLulia) {
  var LULIA = '__LULIA_ORIGIN__';
  var VERSION = Number('__LULIA_VERSION__') || 0;
  var say = function (m) { window.alert('Lulia IXL: ' + m); };
  if (!/(^|\.)ixl\.com$/.test(location.hostname) || location.pathname.indexOf('/analytics/score-grid') !== 0) {
    say('Open your IXL Score Grid (Analytics, then Scores), then click this bookmark again.');
    return;
  }
  var store = null;
  var els = document.querySelectorAll('.score-grid-cell, .skill-row');
  for (var i = 0; i < els.length && !store; i++) {
    var key = Object.keys(els[i]).filter(function (k) { return k.indexOf('__reactFiber') === 0; })[0];
    var f = key ? els[i][key] : null;
    for (var hops = 0; f && !store && hops < 80; hops++) {
      var p = f.memoizedProps;
      if (p && p.store && typeof p.store.getState === 'function') { store = p.store; }
      f = f.return;
    }
  }
  var st = store ? store.getState() : null;
  var sg = (st && st.scoreGridReport) || {};
  var data = sg.data || {};
  var rep = data.reportJson;
  if (!rep || !rep.studentLegend || !rep.table) {
    say('The Score Grid has not finished loading, or it shows no students. Wait a moment, then click again.');
    return;
  }
  var pick = function (o, keys) {
    var r = {};
    keys.forEach(function (k) { if (o && o[k] !== undefined && o[k] !== null) { r[k] = o[k]; } });
    return r;
  };
  var SKILL = ['permacode', 'enhancedSkillCode', 'skillCode', 'taglessSkillName', 'skillName', 'fullGradeName',
    'suggestedStudents', 'coteacherSuggestedStudents', 'studentMap'];
  var skillsOf = function (list) { return (list || []).map(function (k) { return pick(k, SKILL); }); };
  var opts = sg.options || {};
  var report = {
    kind: 'lulia-ixl-report', version: 1,
    dateRange: (st.reportCommons && st.reportCommons.globalOptions && st.reportCommons.globalOptions.dateRange) || {},
    subject: opts.selectedSubject, grades: opts.selectedGrades, standardDoc: opts.selectedStandardDocInfo || null,
    subjects: (data.gradeSubjectJson || []).map(function (x) { return pick(x, ['subject', 'subjectName', 'subjectEnumName']); }),
    standardName: rep.standardName || null,
    students: rep.studentLegend.map(function (x) { return pick(x, ['userId', 'firstName', 'lastName']); }),
    table: rep.table.map(function (g) {
      var row = pick(g, ['grade', 'gradeShortOrdinal', 'gradeName', 'standardCode', 'standardName']);
      if (g.categories) {
        row.categories = g.categories.map(function (c) {
          var cat = pick(c, ['categoryName', 'categoryCode']);
          cat.skills = skillsOf(c.skills);
          return cat;
        });
      }
      if (g.skills) { row.skills = skillsOf(g.skills); }
      return row;
    })
  };
  var subj = report.subjects.filter(function (x) { return String(x.subject) === String(report.subject); })[0];
  var what = ['grade ' + (report.grades || []).join(' and '), subj ? subj.subjectName : ''].join(' ').replace(/\s+/g, ' ').trim();
  var note = function (m) {
    var old = document.getElementById('lulia-ixl-note');
    if (old) { old.remove(); }
    var d = document.createElement('div');
    d.id = 'lulia-ixl-note';
    d.setAttribute('role', 'status');
    d.style.cssText = 'position:fixed;right:16px;bottom:16px;z-index:2147483647;max-width:340px;background:#fff;border:2px solid #D86C52;border-radius:12px;padding:12px 14px;font:14px/1.4 sans-serif;color:#3b2f27;box-shadow:0 6px 24px rgba(0,0,0,.18);cursor:pointer';
    d.textContent = m;
    d.onclick = function () { d.remove(); };
    document.body.appendChild(d);
    setTimeout(function () { if (d.parentNode) { d.remove(); } }, 15000);
  };
  var w = (openLulia || window.open.bind(window))(LULIA + '/grades/ixl', 'lulia-ixl');
  if (!w) {
    if (!openLulia) { say('Your browser stopped Lulia opening. Allow pop-ups for ixl.com, then click again.'); }
    return;
  }
  note('Sending ' + what + ' to Lulia...');
  var lifetime = '__LULIA_VIA__' === 'extension' ? 60000 : 180000;
  var expires = Date.now() + lifetime;
  var sent = false;
  var hear = function (e) {
    if (sent || Date.now() >= expires || e.origin !== LULIA || e.source !== w || !e.data || e.data.type !== 'lulia-ixl-ready') { return; }
    sent = true;
    window.removeEventListener('message', hear);
    w.postMessage({ type: 'lulia-ixl-grid', bookmark: VERSION, via: '__LULIA_VIA__', grid: report }, LULIA);
    note('Sent ' + what + ' to Lulia. For another subject, choose it in the Subject menu here, then click Lulia IXL again.');
  };
  window.addEventListener('message', hear);
  setTimeout(function () { window.removeEventListener('message', hear); }, lifetime);
}`;

/** The bookmark's address for this Lulia (its origin is where the reading goes, and the only place it can go). */
export function ixlBookmarkHref(origin) {
  if (!/^https?:\/\/[a-z0-9.-]+(?::\d+)?$/i.test(String(origin || ''))) throw new Error('Lulia origin');
  const code = ('(' + IXL_READER_SOURCE.replace('__LULIA_ORIGIN__', origin).replace(/__LULIA_VIA__/g, 'bookmark') + ')()').replace(/\s+/g, ' ');
  return 'javascript:' + code.replace(/%/g, '%25').replace(/#/g, '%23').replace(/"/g, '%22');
}

const LIMITS = { students: 300, skills: 1500, text: 160 };
const DAY = /^\d{4}-\d{2}-\d{2}$/;
const SKILL = /^[A-Za-z0-9]{2,10}$/;
const STANDARD = /^[A-Za-z0-9][A-Za-z0-9.\-]{0,23}$/;
const text = (v, n = LIMITS.text) => (typeof v === 'string' ? v.replace(/\s+/g, ' ').trim().slice(0, n) : '');
const count = (v) => (Number.isInteger(v) && v >= 0 ? v : null);

/** What arrived from IXL's page, checked again here: the page decides nothing about what Lulia keeps. Null if it is
 * not a reading. Only names, skills and the three numbers survive. */
export function cleanGrid(raw) {
  if (!raw || raw.kind !== GRID || raw.version !== 1 || !Array.isArray(raw.students) || !Array.isArray(raw.skills)) return null;
  if (raw.students.length > LIMITS.students || raw.skills.length > LIMITS.skills) return null;
  const students = [];
  const ids = new Set();
  for (const s of raw.students) {
    const id = text(s?.id, 24);
    if (!/^\d{1,20}$/.test(id) || ids.has(id)) continue;
    ids.add(id);
    students.push({ id, first: text(s.first, 60), last: text(s.last, 60), name: text(`${text(s.first, 60)} ${text(s.last, 60)}`) });
  }
  const skills = [];
  const seen = new Set();
  for (const k of raw.skills) {
    const skill = text(k?.skill, 10);
    if (!SKILL.test(skill) || seen.has(skill) || !Array.isArray(k.cells)) continue;
    seen.add(skill);
    const cells = [];
    for (const c of k.cells.slice(0, LIMITS.students)) {
      if (!Array.isArray(c) || !ids.has(String(c[0]))) continue;
      const score = Number.isInteger(c[1]) && c[1] >= 0 && c[1] <= 100 ? c[1] : null;
      if (score === null) continue;
      cells.push({ id: String(c[0]), score, questions: count(c[2]), seconds: count(c[3]) });
    }
    const suggested = [...new Set((Array.isArray(k.suggested) ? k.suggested : []).map(String))].filter((id) => ids.has(id));
    const standards = [...new Set((Array.isArray(k.standards) ? k.standards : []).map((c) => text(c, 24)))]
      .filter((c) => STANDARD.test(c)).slice(0, 8);
    if (cells.length || suggested.length) skills.push({ skill, code: text(k.code, 16), name: text(k.name) || skill,
      category: text(k.category), grade: text(k.grade, 16), suggested, standards, cells });
  }
  if (!students.length) return null;
  return { from: 'page', start: DAY.test(raw.start || '') ? raw.start : null, end: DAY.test(raw.end || '') ? raw.end : null,
    students, skills, byStandard: raw.byStandard === true, outdated: raw.reader !== READER_VERSION };
}

const ixlDay = (d) => {
  if (typeof d === 'string') return DAY.test(d) ? d : null;
  return d && Number.isInteger(d._year) ? `${d._year}-${String(d._month).padStart(2, '0')}-${String(d._day).padStart(2, '0')}` : null;
};

/** IXL's report as the bookmark handed it over (version 4 and later) made into a reading: each skill once, with its
 * code, name, the students it is starred for, its state standards when IXL's Standards view is on, and every student's
 * SmartScore, questions and seconds; and the grid's subject and grades. Then checked like any reading (cleanGrid). */
export function gridFromReport(raw) {
  if (!raw || raw.kind !== REPORT || raw.version !== 1 || !Array.isArray(raw.students) || !Array.isArray(raw.table)) return null;
  const byPerm = new Map();
  const skills = [];
  const add = (k, category, grade, standard) => {
    const perm = String(k?.permacode || '');
    const have = byPerm.get(perm);
    if (have) {
      if (standard && !have.standards.includes(standard)) have.standards.push(standard);
      return;
    }
    const cells = Object.entries(k.studentMap || {})
      .filter(([, v]) => v && typeof v.score === 'number')
      .map(([id, v]) => [String(v.userId || id), v.score, v.questionsAnswered, v.secondsSpent]);
    const suggested = [...(k.suggestedStudents || []), ...(k.coteacherSuggestedStudents || [])].map(String);
    if (!cells.length && !suggested.length) return;
    const entry = { skill: perm, code: String(k.enhancedSkillCode || k.skillCode || ''), name: String(k.taglessSkillName || k.skillName || ''),
      category, grade, suggested, standards: standard ? [standard] : [], cells };
    byPerm.set(perm, entry);
    skills.push(entry);
  };
  const byStandard = raw.table.length > 0 && raw.table[0].standardCode !== undefined;
  for (const g of raw.table) {
    if (byStandard) {
      for (const k of g.skills || []) add(k, String(g.standardName || ''), String(k.fullGradeName || ''), String(g.standardCode || ''));
    } else {
      for (const c of g.categories || []) for (const k of c.skills || []) add(k, String(c.categoryName || ''), String(g.gradeShortOrdinal || ''), '');
    }
  }
  const clean = cleanGrid({ kind: GRID, version: 1, reader: READER_VERSION, byStandard,
    start: ixlDay(raw.dateRange?.localStartDateIncl), end: ixlDay(raw.dateRange?.localEndDateIncl),
    students: raw.students.map((x) => ({ id: String(x.userId), first: x.firstName, last: x.lastName })), skills });
  if (!clean) return null;
  const subject = (Array.isArray(raw.subjects) ? raw.subjects : []).find((x) => String(x.subject) === String(raw.subject));
  const subjects = (Array.isArray(raw.subjects) ? raw.subjects : [])
    .filter((x) => Number.isInteger(x?.subject) && x.subject >= 0 && x.subject < 100)
    .map((x) => ({ id: x.subject, name: text(x.subjectName, 40) })).slice(0, 8);
  return { ...clean, subject: subject ? text(subject.subjectName, 40) : null, subjectId: subject ? subject.subject : null, subjects,
    grades: (Array.isArray(raw.grades) ? raw.grades : []).map(String).filter((x) => /^(K|\d{1,2})$/i.test(x)).slice(0, 13) };
}

/** Whatever the bookmark handed over: a report from version 4 on, or an older bookmark's own reading. */
export function readGrid(raw) {
  return gridFromReport(raw) || cleanGrid(raw);
}

/** A subject as both sides can compare it: IXL's "Math" and a class's "Mathematics" are both math. */
export function subjectKind(name) {
  const w = String(name || '').toLowerCase();
  if (/spanish/.test(w)) return 'sla';
  if (/math|algebra|geometry|calculus/.test(w)) return 'math';
  if (/science|biology|chemistry|physics|earth|stem/.test(w)) return 'science';
  if (/english|language arts|\bela\b|reading|writing|literacy/.test(w)) return 'ela';
  if (/social|history|civics|geography|government/.test(w)) return 'social';
  return null;
}

/** A subject the way IXL's Subject menu names it. */
export const IXL_SUBJECT = { math: 'Math', science: 'Science', ela: 'English language arts', sla: 'Spanish language arts' };

/** IXL's Score Grid opened on one subject and grade (its address carries them after the #, as IXL's own menus set them). */
export function scoreGridUrl(subjectId, grades = []) {
  const parts = [];
  if (Number.isInteger(subjectId)) parts.push(`subject=${subjectId}`);
  const g = (grades || []).map(String).filter((x) => /^(K|\d{1,2})$/i.test(x));
  if (g.length) parts.push(`grades=${g.join(',')}`);
  return SCORE_GRID_URL + (parts.length ? `#${parts.join('&')}` : '');
}

/** A subject the way a Lulia class names it, for a class made from an IXL reading. */
export const LULIA_SUBJECT = { math: 'Mathematics', science: 'Science', ela: 'English Language Arts', sla: 'Spanish Language Arts',
  social: 'Social Studies' };
const SHORT_SUBJECT = { math: 'Math', science: 'Science', ela: 'ELA', sla: 'Spanish', social: 'Social Studies' };

/** "5th Science": the name of a class made from an IXL reading of grade 5 Science. */
export function classNameFor(grade, kind) {
  const g = String(grade || '').toUpperCase();
  const n = Number(g);
  const ord = g === 'K' ? 'K' : n === 1 ? '1st' : n === 2 ? '2nd' : n === 3 ? '3rd' : `${g}th`;
  return `${ord} ${SHORT_SUBJECT[kind] || LULIA_SUBJECT[kind] || 'Class'}`;
}

/** The school year a class made today belongs to ("2026-2027" from August on). */
export function schoolYear(today = new Date()) {
  const y = today.getFullYear();
  return today.getMonth() >= 6 ? `${y}-${y + 1}` : `${y - 1}-${y}`;
}

/** Which of the subjects IXL offers this teacher get a button. IXL's list is the school's IXL, not what the teacher
 * teaches (Brian has ELA and Spanish in his and teaches neither), so a button is only for a subject the teacher teaches:
 * one they have read from IXL (``memory.mine``) or have a Lulia class for (``teaches``). The rest wait behind More
 * subjects; one hidden with × (``memory.hidden``) is never offered. A subject with a class at this grade, or the one
 * being read, is shown elsewhere in the row. */
export function subjectButtons(ixlSubjects, memory, { classKinds = [], readingKind = null, teaches = [] } = {}) {
  const mine = new Set([...(memory?.mine || []), ...teaches]);
  const hidden = new Set(memory?.hidden || []);
  const out = { shown: [], more: [] };
  for (const x of ixlSubjects || []) {
    const kind = subjectKind(x.name);
    if (!kind || kind === readingKind || classKinds.includes(kind) || hidden.has(kind)) continue;
    (mine.has(kind) ? out.shown : out.more).push({ ...x, kind });
  }
  return out;
}

/** The teacher's classes that match an IXL reading's grade and subject. */
export function classesFor(grid, classes) {
  const grade = gridGrade(grid);
  const kind = subjectKind(grid?.subject);
  return (classes || []).filter((c) => (!grade || String(c.grade_level ?? '').trim().toUpperCase().replace(/^0+(?=\d)/, '') === grade)
    && (!kind || subjectKind(c.subject) === kind));
}

/** The Score Grid's exported file (Report view: one row a skill, one column a student) as the same reading, with
 * SmartScores only: the file has no questions or time, so a questions goal cannot apply to it. */
export function gridFromCsv(textIn) {
  const rows = csvRows(String(textIn || '').replace(/^﻿/, ''));
  const head = rows.findIndex((r) => r.some((h) => /^permanent skill id$/i.test(String(h).trim())));
  if (head < 0) throw new Error('This is not an IXL Score Grid file. In IXL, open Scores › Score Grid, press Export and choose Report view.');
  const header = rows[head].map((h) => String(h).trim());
  const at = (re) => header.findIndex((h) => re.test(h));
  const idCol = at(/^permanent skill id$/i), nameCol = at(/^skill name$/i), codeCol = at(/skill code$/i), catCol = at(/^category$/i);
  const fixed = new Set([idCol, nameCol, codeCol, catCol].filter((i) => i >= 0));
  const students = [];
  header.forEach((h, i) => {
    if (!fixed.has(i) && h) students.push({ id: String(i), first: '', last: '', name: text(h), column: i });
  });
  if (!students.length) throw new Error('This Score Grid file has no students in it.');
  const skills = [];
  for (const row of rows.slice(head + 1)) {
    const skill = text(row[idCol] || '', 10);
    if (!SKILL.test(skill)) continue;
    const cells = [];
    for (const s of students) {
      const v = String(row[s.column] ?? '').trim();
      if (/^(?:100|\d{1,2})$/.test(v)) cells.push({ id: s.id, score: Number(v), questions: null, seconds: null });
    }
    if (cells.length) skills.push({ skill, code: text(row[codeCol] || '', 16), name: text(row[nameCol] || '') || skill,
      category: text(row[catCol] || ''), grade: '', suggested: [], standards: [], cells });
  }
  return { from: 'file', start: null, end: null, students: students.map(({ column, ...s }) => s), skills };
}

/** One student's points on one skill, by the class's rule. The same arithmetic as tools/ixl_grades.grade. */
export function gradeCell(score, questions, rule) {
  const goal = rule.goal, need = rule.questions || null, points = Number(rule.points);
  const byScore = Math.min(Math.max(score, 0) / goal, 1);
  const byWork = need ? Math.min(Math.max(questions || 0, 0) / need, 1) : 0;
  const earned = Math.floor(points * Math.max(byScore, byWork) * 10 + 0.5 + 1e-9) / 10;
  let why;
  if (byScore >= 1) why = `Reached a SmartScore of ${goal}`;
  else if (need && byWork >= 1) why = `Answered ${questions} questions`;
  else if (need && byWork > byScore) why = `${questions} of ${need} questions`;
  else why = `SmartScore ${score} of ${goal}`;
  return { points: earned, why };
}

export function nameKey(value) {
  const name = String(value || '').trim();
  const parts = name.split(',');
  const ordered = parts.length === 2 ? `${parts[1]} ${parts[0]}` : name;
  return ordered.normalize('NFKC').toLowerCase().replace(/[’‘`]/g, "'").replace(/[.]/g, '').replace(/\s+/g, ' ').trim();
}

/** IXL's students matched to the class list. A full name that names exactly one student on each side matches by
 * itself; a pick the teacher made before (``saved``: IXL id to Lulia student id) wins. Everyone else is left for the
 * teacher, never guessed. */
export function matchStudents(students, roster, saved = {}) {
  const byName = new Map();
  for (const r of roster) {
    const key = nameKey(r.display_name);
    if (!key) continue;
    byName.set(key, byName.has(key) ? null : r.student_id);
  }
  const ixlCount = new Map();
  for (const s of students) ixlCount.set(nameKey(s.name), (ixlCount.get(nameKey(s.name)) || 0) + 1);
  const inClass = new Set(roster.map((r) => r.student_id));
  const matches = {};
  const taken = new Set();
  for (const s of students) {
    if (saved[s.id] && inClass.has(saved[s.id]) && !taken.has(saved[s.id])) { matches[s.id] = saved[s.id]; taken.add(saved[s.id]); }
  }
  for (const s of students) {
    if (matches[s.id] || saved[s.id] === 'skip') continue;
    const key = nameKey(s.name);
    const sid = ixlCount.get(key) === 1 ? byName.get(key) : null;
    if (sid && !taken.has(sid)) { matches[s.id] = sid; taken.add(sid); }
  }
  return {
    matches,
    unmatched: students.filter((s) => !matches[s.id]),
    unused: roster.filter((r) => !taken.has(r.student_id)),
  };
}

/** For each student of the class IXL did not find, the one IXL name left over that is nearly theirs (IXL's
 * "Kae'den Boykins" for "Kay'den Boykins"), to ask the teacher about: nothing is paired until they say it is the same
 * child. An IXL name the teacher marked as not in this class is never offered, nor a pair they said is two children
 * (``refused``: Lulia student id to the IXL ids). */
export function nearMatches(matched, saved = {}, refused = {}) {
  const open = matched.unmatched.filter((s) => saved[s.id] !== 'skip');
  const named = matched.unused.filter((r) => r.display_name);
  return nearPairs(named, open, (r) => r.display_name, (s) => s.name, (r, s) => (refused[r.student_id] || []).includes(s.id))
    .map(([r, s]) => ({ student_id: r.student_id, name: r.display_name, ixl_id: s.id, ixl_name: s.name }));
}

/** The IXL names left over, to choose a student's from: the ones nearly theirs first, then by last name. */
export function ixlChoicesFor(student, matched) {
  return byLikeness(student.display_name || '', matched.unmatched, (s) => s.name);
}

const codeTail = (code) => String(code || '').toUpperCase().replace(/\s+/g, '').replace(/^\d{1,2}-|^[A-Z]{1,3}-(?=[A-Z]{1,2}\.)/, '');
const words = (v) => String(v || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();

/** The Next Week IXL line (``planned``: {what, ref, date}) that names this skill, by its code ("A.2", "5-A.2"), IXL's
 * search shortcut ("83P") or its name, or null. A line that only shares a word with a skill names nothing. */
export function plannedFor(skill, planned = []) {
  const tail = codeTail(skill.code);
  const name = words(skill.name);
  return planned.find((line) => {
    const ref = String(line.ref || '').toUpperCase().replace(/\s+/g, '');
    if (ref && (codeTail(ref) === tail || ref === skill.skill.toUpperCase())) return true;
    const what = words(line.what);
    if (!what || !name) return false;
    if (what === name || (name.length >= 8 && what.includes(name))) return true;
    const raw = String(line.what || '').toUpperCase();
    const pattern = '(?:^|[^A-Z0-9.])(?:\\d{1,2}-)?' + tail.replace(/\./g, '\\.') + '(?![0-9])';
    return tail.length >= 3 && new RegExp(pattern).test(raw);
  }) || null;
}

/** A standard's code as both sides can compare it: IXL writes "5.NF.1", a unit may hold "5.nf.1", "5.NF.1a" or a
 * learning-progression row "5.G.1.lp.a". The lettered part and the progression go; the rest must match exactly. */
export function codeKey(code) {
  return String(code || '').trim().replace(/\.lp\..*$/i, '').replace(/(\d)[a-z]$/, '$1').toUpperCase();
}

/** The skills to choose from, with what Lulia knows about each: how many of the class's students practised it and
 * their average SmartScore, how many of them IXL says it is starred for, the Next Week line that names it, and
 * whether IXL aligns it to one of the unit's standards (``unitCodes``; IXL's Standards view must be on for a skill to
 * carry its standard). Starred and planned skills sort first, then the unit's, then the most practised. A skill
 * nobody in the class practised is kept only when it is starred or planned. */
export function skillChoices(grid, matches, planned = [], unitCodes = []) {
  const mine = new Set(Object.keys(matches));
  const unit = new Set(unitCodes.map(codeKey));
  return grid.skills
    .map((k, order) => {
      const cells = k.cells.filter((c) => mine.has(c.id));
      const total = cells.reduce((sum, c) => sum + c.score, 0);
      const suggestedTo = (k.suggested || []).filter((id) => mine.has(id)).length;
      const plan = plannedFor(k, planned);
      const unitStandards = (k.standards || []).filter((c) => unit.has(codeKey(c)));
      return { ...k, order, count: cells.length, average: cells.length ? Math.round(total / cells.length) : null,
        suggestedTo, planned: plan, starred: suggestedTo > 0, inUnit: unitStandards.length > 0, unitStandards };
    })
    .filter((k) => k.count > 0 || k.starred || k.planned)
    .sort((a, b) => Number(b.starred || Boolean(b.planned)) - Number(a.starred || Boolean(a.planned))
      || Number(b.inUnit) - Number(a.inUnit) || b.count - a.count || a.order - b.order);
}

/** The skills ticked before the teacher touches the list: what is starred in IXL or planned in Next Week; without
 * that, the unit's skills the class practised; at most 8. Nothing is ticked only because many students did it. Once
 * the teacher ticks or unticks, their choice stands (``keptTicks``). */
export function startingTicks(skills, canUnit) {
  const marked = skills.filter((k) => k.starred || k.planned);
  const tick = marked.length ? marked : canUnit ? skills.filter((k) => k.inUnit && k.count > 0) : [];
  return tick.map((k) => k.skill).slice(0, 8);
}

/** The teacher's own ticks when the list is worked out again (a name matched by hand, Next Week's tags arriving): every
 * tick kept while its skill is still listed, and nothing ticked for them. */
export function keptTicks(chosen, skills) {
  const listed = new Set(skills.map((k) => k.skill));
  return chosen.filter((s) => listed.has(s));
}

/** Kept for callers that want only what the class practised. */
export function practicedSkills(grid, matches) {
  return skillChoices(grid, matches).filter((k) => k.count > 0)
    .sort((a, b) => b.count - a.count || a.order - b.order);
}

/** The class's students a skill is for: the ones IXL says it is suggested to, when it is suggested to any of them;
 * otherwise everyone found in IXL. Only they can be marked missing on it. */
export function studentsFor(skill, matches) {
  const suggested = (skill.suggested || []).filter((id) => matches[id]).map((id) => matches[id]);
  return suggested.length ? [...new Set(suggested)] : [...new Set(Object.values(matches))];
}

/** Whether a reading writes a student's cell in a skill's column (``mark``: {status, points, typed} from the server, or
 * nothing). A mark the teacher made is theirs, except that a reading told to keep the scores fills a Missing whoever
 * marked it; such a reading writes nothing over a score or an excuse. The same answer as tools/ixl_grades.fills:
 * change both or neither. */
export function readingFills(mark, keepScores) {
  if (!mark) return true;
  if (keepScores) return mark.status === 'missing';
  return !mark.typed;
}

/** What one student's cell in a skill's column will be after the reading, for the table above the button:
 * ``not_for`` (the skill was starred for others), ``score`` (with points out of ``outOf``), ``missing``, ``stays``
 * (the mark there now is kept: ``mark`` says what it is, ``typed`` whether the teacher made it). ``column`` is the
 * skill's column from the server ({points, marks}) or nothing; ``fresh`` says the cell is new to the column. */
export function readingCell({ cell, isFor, column, studentId, keepScores, rule }) {
  const keeping = Boolean(column) && keepScores;
  const mark = column?.marks?.[studentId] || null;
  const stays = () => ({ kind: 'stays', mark, typed: Boolean(mark.typed) });
  // Not one of the students the skill is for: an earlier reading's mark goes, unless the teacher made it or the
  // reading keeps the scores (the server's ``stale``).
  if (!cell && !isFor) return mark && (mark.typed || keeping) ? stays() : { kind: 'not_for' };
  if (!readingFills(mark, keeping)) return stays();
  if (!cell) return { kind: 'missing' };
  const outOf = keeping && Number(column.points) > 0 ? Number(column.points) : Number(rule.points);
  const g = gradeCell(cell.score, cell.questions, { ...rule, points: outOf });
  // New to a column that is already there: the cell was Missing or empty.
  return { kind: 'score', points: g.points, outOf, why: g.why, fresh: Boolean(column) && mark?.status !== 'score' };
}

/** What happened to one column, in one line, for after the button. */
export function resultLine(c) {
  const n = (count, one, many) => `${count} ${count === 1 ? one : many}`;
  const parts = [c.kept_scores ? n(c.filled, 'new score', 'new scores') : n(c.filled, 'score', 'scores')];
  if (c.missing) parts.push(`${c.missing} missing`);
  if (c.left) parts.push(`${n(c.left, 'score', 'scores')} already there left as ${c.left === 1 ? 'it was' : 'they were'}`);
  if (c.kept) parts.push(`${c.kept} you typed yourself left as ${c.kept === 1 ? 'it was' : 'they were'}`);
  return `${c.title}: ${parts.join(', ')}${c.new ? '' : ' (updated)'}`;
}

/** What goes to the server: Lulia's student IDs, never a name. ``keepScores``: for a skill already in the gradebook,
 * fill only its Missing and empty cells. */
export function ixlPayload(grid, chosen, matches, rule, anyway = false, keepScores = false) {
  const pick = new Set(chosen);
  const skills = grid.skills.filter((k) => pick.has(k.skill));
  const cells = [];
  for (const k of skills) {
    for (const c of k.cells) {
      if (matches[c.id]) cells.push({ student_id: matches[c.id], skill: k.skill, score: c.score, questions: c.questions, seconds: c.seconds });
    }
  }
  return {
    rule: { goal: rule.goal, questions: rule.questions || null, points: Number(rule.points), category: rule.category || 'classwork' },
    start: grid.start, end: grid.end,
    skills: skills.map((k) => ({ skill: k.skill, code: k.code, name: k.name, grade: k.grade || null, students: studentsFor(k, matches) })),
    cells,
    students: [...new Set(Object.values(matches))],
    // What IXL says these skills are: the server refuses another subject's, and another grade's unless the teacher said so.
    subject: grid.subject || null, grade: gridGrade(grid) || null, chosen: anyway,
    keep_scores: Boolean(keepScores),
  };
}

export function minutes(seconds) {
  if (seconds === null || seconds === undefined) return '';
  const m = Math.round(seconds / 60);
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)} hr ${m % 60} min`;
}

/** What a cell filled from IXL was worked out from, for its hover text. */
export function ixlNote(ixl) {
  if (!ixl) return '';
  if (ixl.smart_score === undefined || ixl.smart_score === null) return 'No practice on this skill in the dates read from IXL';
  const parts = [`SmartScore ${ixl.smart_score}`];
  if (ixl.questions !== null && ixl.questions !== undefined) parts.push(`${ixl.questions} questions`);
  if (ixl.seconds !== null && ixl.seconds !== undefined) parts.push(minutes(ixl.seconds));
  return parts.join(' · ') + (ixl.why ? ` (${ixl.why})` : '');
}

/** The grade an IXL reading is for, from its skills' codes ("5-A.2" is fifth grade, "K-B.1" kindergarten): the grade
 * most of its skills carry, or null. */
export function gridGrade(grid) {
  const tally = new Map();
  for (const k of grid?.skills || []) {
    const m = String(k.code || '').match(/^(\d{1,2}|K)-/i);
    if (m) tally.set(m[1].toUpperCase(), (tally.get(m[1].toUpperCase()) || 0) + 1);
  }
  let best = null;
  for (const [grade, n] of tally) if (!best || n > best[1]) best = [grade, n];
  return best ? best[0] : null;
}
