// Scores from a site's report file (Phase 139). The page reads a score the same way the server does
// (tools/score_file.py), so the teacher sees what each student will get before anything is imported; the server
// works the points out again from the scores as the file wrote them.
import { CATEGORY_ORDER } from './gradebook.mjs';

const PERCENT = /^(\d+(?:\.\d+)?)\s*%$/;
const FRACTION = /^(\d+(?:\.\d+)?)\s*(?:\/|out of|of)\s*(\d+(?:\.\d+)?)$/;
const NUMBER = /^\d+(?:\.\d+)?$/;

export const SITES = ['i-Ready', 'Quizlet', 'Khan Academy', 'DeltaMath', 'Zearn', 'Google Forms', 'Kahoot!', 'Blooket',
  'Gimkit', 'Quizizz', 'Edpuzzle', 'Newsela', 'Freckle', 'Prodigy', 'Nearpod', 'Formative', 'CommonLit', 'ReadWorks', 'OptionC'];

/** ['percent', 85] / ['fraction', 8, 10] / ['number', 8], or null when it is not a score. */
export function parseScore(raw) {
  let text = String(raw ?? '').trim().replace(/\s+/g, ' ').toLowerCase().replace(/^\+/, '');
  text = text.replace(/\s*(?:pts?|points?)\.?$/, '');
  if (!text) return null;
  let m = PERCENT.exec(text);
  if (m) return ['percent', Number(m[1])];
  m = FRACTION.exec(text);
  if (m) return Number(m[2]) > 0 ? ['fraction', Number(m[1]), Number(m[2])] : null;
  if (NUMBER.test(text)) return ['number', Number(text)];
  return null;
}

/** The part of full marks a score is: "85%" is 0.85, "8/10" is 0.8, 17 out of 20 is 0.85. With `cap` what it is
 * out of is a goal, and passing the goal is full marks and no more (3 lessons against a goal of 2). */
export function shareOf(raw, outOf, cap = false) {
  const got = parseScore(raw);
  if (!got) return null;
  const [kind, value, whole] = got;
  let part;
  if (kind === 'percent') part = value / 100;
  else if (kind === 'fraction') part = value / whole;
  else if (Number(outOf) > 0) part = value / Number(outOf);
  else return null;
  return cap ? Math.min(part, 1) : part;
}

/** Half up to a tenth, the way a teacher rounds (7.25 is 7.3). */
export function tenths(value) {
  return Math.floor(value * 10 + 0.5 + 1e-9) / 10;
}

export function pointsFor(raw, outOf, worth, cap = false) {
  const part = shareOf(raw, outOf, cap);
  if (part === null || !(Number(worth) > 0)) return null;
  return Math.min(tenths(part * Number(worth)), 1000);
}

/** What a column of the file is worth to start with: its own total when Lulia is sure of one, else 100 points
 * (a site's percent, as Add a grade suggests), or the points of the gradebook column it fills. */
function startingWorth(column, fill) {
  if (fill?.points_possible) return String(fill.points_possible);
  if (column.worth !== undefined) return String(column.worth ?? '');
  if (column.out_of == null) return '';
  if (column.kind === 'fraction' || (column.kind === 'number' && column.sure && column.out_of > 1)) return String(column.out_of);
  return '100';
}

/** Switching back to a new column restores the original OptionC title and points. */
export function optioncDestination(column, target) {
  return { fill: target?.key || '', title: target?.title || column.title, worth: startingWorth(column, target) };
}

/** Each column of the file as the teacher starts from it. */
export function startingColumns(reading) {
  const site = (reading.site || '').trim();
  const fillable = Object.fromEntries((reading.fillable || []).map((f) => [f.key, f]));
  return (reading.columns || []).map((c) => {
    const fill = c.match && fillable[c.match] ? c.match : '';
    if (reading.optionc_export) {
      return {
        id: c.id, on: Boolean(c.default), outOf: String(c.out_of ?? ''),
        category: CATEGORY_ORDER.includes(c.category) ? c.category : 'classwork',
        ...optioncDestination(c, fillable[fill]),
      };
    }
    const named = site && !reading.reader_table && !c.title.toLowerCase().includes(site.toLowerCase()) ? `${site} ${c.title}` : c.title;
    // An i-Ready week or lesson already in the gradebook is one the teacher chose before: it starts ticked.
    const on = Boolean(c.default || (reading.layout === 'iready' && fill));
    return { id: c.id, on, title: named.slice(0, 120), outOf: String(c.out_of ?? ''), worth: startingWorth(c, fillable[fill]), fill };
  });
}

/** Each person in the file paired with a student where the server could tell; the rest are left out ('') until the
 * teacher pairs them. */
export function startingPairs(reading) {
  return Object.fromEntries((reading.people || []).map((p) => [p.key, p.student_id || '']));
}

/** The students already taken by another line of the file, so one student is never paired twice. */
export function takenBy(pairs, except) {
  const taken = new Set();
  for (const [key, sid] of Object.entries(pairs)) if (sid && key !== except) taken.add(sid);
  return taken;
}

/** The goal every week of an i-Ready file is counted against: a whole number of lessons, 1 to 20, or null. */
export function weeklyGoal(text) {
  const goal = Number(String(text ?? '').trim());
  return Number.isInteger(goal) && goal >= 1 && goal <= 20 ? goal : null;
}

/** Every week of an i-Ready file counted against one goal; its lesson columns are left as they are. */
export function withGoal(reading, choices, goal) {
  const weeks = new Set((reading.columns || []).filter((c) => c.part === 'week').map((c) => c.id));
  return choices.map((choice) => (weeks.has(choice.id) ? { ...choice, outOf: String(goal) } : choice));
}

/** What an i-Ready lesson file holds, in the teacher's words: [] for any other file. */
export function ireadyLines(reading) {
  const info = reading?.layout === 'iready' ? reading.iready : null;
  if (!info) return [];
  const own = Math.max(info.lessons - info.listed, 0);
  const lines = [];
  if (own > 0) {
    lines.push(`${own} of the ${info.lessons} lessons in this file are on students' own paths. They count in the weeks and are not listed one by one.`);
  }
  if (info.listed > 0) {
    lines.push(`${info.listed === 1 ? 'The 1 lesson you assigned is' : `The ${info.listed} lessons you assigned are`} listed under the weeks, with each student's best score. One assigned to fewer than half the class starts unticked.`);
  }
  if (info.other_subjects?.length && info.class_subject) {
    lines.push(`The ${info.other_subjects.join(' and ')} lessons start unticked, because this class is ${info.class_subject}.`);
  }
  if (info.undated > 0) lines.push(`${info.undated} ${info.undated === 1 ? 'row has' : 'rows have'} no completion date and ${info.undated === 1 ? 'is' : 'are'} left out.`);
  return lines;
}

/** What one column will put in the gradebook: scores, and the lines that are not scores ("Not started"). */
export function columnPreview(column, choice, pairs) {
  let scores = 0, words = 0, over = 0, low = null, high = null;
  for (const [key, raw] of Object.entries(column.values || {})) {
    if (!pairs[key]) continue;
    const part = shareOf(raw, choice.outOf, column.cap);
    if (part === null) { words += 1; continue; }
    scores += 1;
    if (part > 1) over += 1;
    low = low === null ? part : Math.min(low, part);
    high = high === null ? part : Math.max(high, part);
  }
  return { scores, words, over, low, high };
}

const normalized = value => String(value || '').normalize('NFC').trim().toLowerCase().replace(/\s+/g, ' ');

// Only full labels can suggest a destination. Keep periods, terms and sections distinct.
// The teacher still requests a preview before any scores go to the service.
export function suggestReaderClass(classes, className) {
  const label = normalized(className);
  if (!label || /(?:…|\.\.\.)$|^(?:grade\s*book|class grades|all classes|all assignments|(?:select |choose )?(?:a )?(?:class|section))$/.test(label)) return '';
  const key = value => normalized(value).replace(/\bmathematics\b/g, 'math')
    .replace(/\bgrade\s+(?=\d)/g, '').replace(/\b(\d{1,2})(?:st|nd|rd|th)(?:\s+grade)?\b/g, '$1')
    .replace(/^(\d{1,2}) ([a-z]+(?: [a-z]+)*)$/, '$2 $1');
  const matches = classes.filter(c => !c.archived_at && key(c.name) === key(label));
  return matches.length === 1 ? matches[0].class_id : '';
}

export function possibleDuplicate(reading, choice) {
  return !choice.fill && (reading.fillable || []).some(item => normalized(item.title) === normalized(choice.title));
}

export function readerScoreSummary(reading, choices, pairs) {
  let scores = 0, skipped = 0, kept = 0;
  for (const choice of choices) {
    if (!choice.on) continue;
    const column = reading.columns.find(c => c.id === choice.id);
    const target = reading.fillable?.find(c => c.key === choice.fill);
    for (const { key } of reading.people) {
      const id = pairs[key];
      if (!id || pointsFor(column.values[key], choice.outOf, choice.worth, column.cap) === null) skipped++;
      else if (target?.marks?.[id]?.typed) kept++;
      else scores++;
    }
  }
  return { scores, skipped, kept };
}

/** Problems that stop an import, in the teacher's words; [] when it can go. */
export function importProblems(reading, choices, pairs) {
  const problems = [];
  const chosen = choices.filter((c) => c.on);
  const assignments = reading.optionc_export || reading.reader_table;
  if (!chosen.length) problems.push(assignments ? 'Choose at least one assignment to import.' : 'Tick at least one column to import.');
  const fills = chosen.map((c) => c.fill).filter(Boolean);
  if (new Set(fills).size !== fills.length) problems.push(assignments
    ? 'Two assignments would update the same grade. Choose a different destination.' : 'Two columns would fill the same gradebook column.');
  for (const choice of chosen) {
    const column = reading.columns.find((c) => c.id === choice.id);
    const target = reading.fillable?.find(c => c.key === choice.fill);
    if (target?.review_token && target.points_possible && Number(choice.worth) !== Number(target.points_possible)) {
      problems.push('Keep the existing points possible or choose a new assignment.');
    }
    if (!choice.title.trim()) problems.push(assignments ? 'Every assignment needs a name.' : 'Every column needs a name.');
    if (column.plain && !(Number(choice.outOf) > 0)) problems.push(`Say what ${choice.title || column.heading} is out of.`);
    if (!(Number(choice.worth) > 0 && Number(choice.worth) <= 1000)) problems.push(`Say what ${choice.title || column.heading} is worth (up to 1000 points).`);
    if (assignments && !columnPreview(column, choice, pairs).scores) {
      problems.push(`Match a student's score for ${choice.title} or deselect the assignment.`);
    }
  }
  const ids = Object.values(pairs).filter(Boolean);
  if (new Set(ids).size !== ids.length) problems.push(assignments
    ? 'Two names are paired with the same student.' : 'Two lines of the file are paired with the same student.');
  return [...new Set(problems)];
}

/** The import's body: Lulia's student IDs and each score as the file wrote it, never a name. */
export function importBody({ reading, choices, pairs, site, category, day, markMissing }) {
  const columns = [];
  for (const choice of choices.filter((c) => c.on)) {
    const column = reading.columns.find((c) => c.id === choice.id);
    const cells = Object.entries(column.values || {})
      .filter(([key, raw]) => pairs[key] && (!reading.optionc_export || shareOf(raw, choice.outOf) !== null))
      .map(([key, raw]) => ({ student_id: pairs[key], raw: String(raw).slice(0, 40) }));
    const target = reading.fillable?.find(c => c.key === choice.fill);
    columns.push({
      ...(target?.review_token ? { review_token: target.review_token } : {}),
      heading: column.heading, title: choice.title.trim().slice(0, 120),
      category: reading.optionc_export ? target?.category || choice.category : category,
      points_possible: Number(choice.worth), out_of: Number(column.plain ? choice.outOf : column.out_of) || 100,
      ...(column.cap ? { cap: true } : {}),
      due_date: column.date || day || null, column_key: choice.fill || null, cells,
    });
  }
  return { site: (site || '').trim().slice(0, 60) || null, mark_missing: !reading.optionc_export && Boolean(markMissing), columns };
}

/** The note on an imported cell: what the file said. */
export function fileNote(file) {
  if (!file) return '';
  const from = file.site ? `From ${file.site}` : 'From a file';
  if (!file.raw) return `${from}: no score`;
  const goal = file.cap && file.out_of ? ` of a goal of ${file.out_of}` : '';
  return `${from}: ${file.raw}${goal}${file.read ? ` (imported ${file.read})` : ''}`;
}

/** What went wrong with a file, as the teacher can say it when sending its headings. */
export const WRONG = [
  ['column', 'It read the wrong column'], ['left_out', 'It left out my scores'], ['names', 'It did not find my students'],
  ['refused', 'It would not read the file'], ['other', 'Something else'],
];

/** The headings Lulia would be sent, as the teacher is shown them: each table's row, and how many were hidden. */
export function headingPreview(report) {
  return (report?.tables || []).filter((table) => table.headings?.length).map((table) => {
    const cells = table.headings.map((h) => h.text || '(blank)');
    return { cells, sure: Boolean(table.sure), hidden: cells.filter((text) => /^\((?:name|words|email|number|date)\)$/.test(text)).length };
  });
}

/** A share as a whole percent. */
export function percent(part) {
  return part === null || part === undefined ? '' : `${Math.round(part * 100)}%`;
}
