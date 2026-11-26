import { catalog } from './reportEvidence.mjs';

export const MAX_EXPORT_BYTES = 5 * 1024 * 1024;
const skillCode = /^[a-z]{1,3}\.\d{1,3}(?:\s|$)/i;
const tidy = value => value.trim().replace(/\s+/g, ' ');
const unique = values => [...new Set(values)].sort((a, b) => a.localeCompare(b));

// CSV is decoded only in the teacher's browser. Quoted names, embedded commas,
// newlines and escaped quotes are common in both exports.
export function csvRows(text) {
  if (typeof text !== 'string' || text.length > MAX_EXPORT_BYTES) throw new Error('Choose a CSV smaller than 5 MB.');
  const rows = [];
  let row = [], field = '', quoted = false, closed = false, count = 0;
  text = text.replace(/^\uFEFF/, '');
  function finishField() {
    row.push(tidy(field));
    if (++count > 300000 || row.length > 1000) throw new Error('Choose a smaller report or a single class.');
    field = '';
    closed = false;
  }
  function finishRow() {
    finishField();
    if (row.some(Boolean)) rows.push(row);
    row = [];
  }
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (quoted) {
      if (ch !== '"') field += ch;
      else if (text[i + 1] === '"') { field += '"'; i++; }
      else { quoted = false; closed = true; }
    } else if (ch === ',') finishField();
    else if (ch === '\n' || ch === '\r') {
      if (ch === '\r' && text[i + 1] === '\n') i++;
      finishRow();
    } else if (ch === '"' && !field && !closed) quoted = true;
    else if (closed || ch === '"') throw new Error('The CSV contains an incorrectly quoted field. Export it again.');
    else field += ch;
  }
  if (quoted) throw new Error('The CSV ends inside a quoted field. Export it again.');
  finishRow();
  return rows;
}

const headerIs = {
  student: /^(student(?: name)?|name|learner)$/,
  first: /^(student )?first name$/, last: /^(student )?last name$/,
  studentId: /^(student id|student email|email|username|student username)$/,
  classLabel: /^(class|classroom|class name|classroom name|course|section)$/,
  grade: /^grade(?: level)?$/, subject: /^subject$/,
  date: /^(date|date completed|completed date|completion date|completed at|last practiced|date last practiced|timestamp)$/,
  skill: /^(skill|skills|skill name|skill title)$/,
  activity: /^(activity|activity name|activity title)$/,
  score: /^(score|activity score|percentage|score \(%\)|percentage score|percent correct)$/,
  smartScore: /^smart\s?score(?: \(0[-–]100\))?$/,
};
const summaryColumn = /^(?:(?:class|group|overall|student|grand) )?(?:avg\.?|average|median|total)(?: smartscore| score)?$/i;
const day = (year, month, date) => {
  const value = [year, month, date].map((n, i) => String(n).padStart(i ? 2 : 4, '0')).join('-');
  const parsed = new Date(value + 'T00:00:00Z');
  return Number.isFinite(parsed.getTime()) && parsed.toISOString().startsWith(value + 'T') ? value : '';
};
export function reportDate(value) {
  const iso = /^(\d{4})-(\d{2})-(\d{2})(?:$|[T ])/i.exec(value);
  if (iso) return day(iso[1], iso[2], iso[3]);
  const us = /^(\d{1,2})[/-](\d{1,2})[/-](\d{4}|\d{2})(?:$|[ ,])/.exec(value);
  if (!us) return '';
  return day(us[3].length === 2 ? 2000 + Number(us[3]) : us[3], us[1], us[2]);
}
function scoreNumber(provider, value) {
  const pattern = provider === 'ixl' ? /^\d{1,3}$/ : /^\d{1,3}(?:\.\d+)?\s*%?$/;
  if (!pattern.test(value)) return null;
  const number = Number(value.replace('%', '').trim());
  return number <= 100 ? number : null;
}

function identify(provider, headers, body) {
  const lower = headers.map(h => h.toLowerCase());
  const at = Object.fromEntries(Object.entries(headerIs).map(([key, re]) => [key, lower.findIndex(s => re.test(s))]));
  if (provider === 'ixl' && !headers[0] && headers.length >= 2) {
    if (headers.slice(1).some(h => skillCode.test(h))) at.student = 0;
    else if (body.some(row => skillCode.test(row[0]))) at.skill = 0;
  }
  const person = at.student >= 0 || (at.first >= 0 && at.last >= 0) || at.studentId >= 0;
  let layout;
  if (provider === 'quill' && person && at.activity >= 0 && at.score >= 0 && at.date >= 0) layout = 'attempts';
  if (provider === 'ixl' && person && at.skill >= 0 && at.smartScore >= 0) layout = 'attempts';
  if (provider === 'ixl' && person && headers.some(h => skillCode.test(h))) layout = 'gradebook';
  if (provider === 'ixl' && at.skill >= 0 && !person && at.smartScore < 0) layout = 'grid';
  return layout ? { layout, at } : null;
}

function reportFilters(rows) {
  const filters = {};
  const filterHeading = /^(subject|grade(?: level)?|class(?: name)?)\s*(?::\s*(.*))?$/i;
  for (const [index,row] of rows.entries()) {
    const separateValues = row.every(cell => filterHeading.test(cell) && !cell.includes(':'));
    for (const [i,cell] of row.entries()) {
      const match = filterHeading.exec(cell);
      if (!match) continue;
      const key = /^grade/i.test(match[1]) ? 'grade' : /^class/i.test(match[1]) ? 'classLabel' : 'subject';
      const value = match[2] || (separateValues ? rows[index + 1]?.[i] : row[i + 1]);
      if (value && !filterHeading.test(value) && !filters[key]) filters[key] = value;
    }
  }
  return filters;
}

export function parseReportExport(provider, text) {
  if (!['ixl', 'quill'].includes(provider)) throw new Error('Choose an IXL or Quill export.');
  const rows = csvRows(text);
  const headerIndex = rows.slice(0, 20).findIndex((row, i) => identify(provider, row, rows.slice(i + 1, i + 25)));
  if (headerIndex < 0) throw new Error('The headings do not identify a supported IXL Score Grid or Quill Data Export.');
  const headers = rows[headerIndex];
  const { layout, at } = identify(provider, headers, rows.slice(headerIndex + 1, headerIndex + 25));
  const records = [];
  let omitted = 0;
  const body = rows.slice(headerIndex + 1);
  const val = (row, i) => row[i] ?? '';
  const extraGridColumn = /^(?:subject|grade|grade level|category|code|skill (?:id|code|number)|strand)$/i;
  const dimensions = ['classLabel', 'date', 'skill'];
  const gridColumns = headers.map((h, i) => ({ h, i })).filter(({ h, i }) =>
    h && !dimensions.some(key => i === at[key]) && !summaryColumn.test(h) && !extraGridColumn.test(h));
  const bookColumns = headers.map((h, i) => ({ h, i })).filter(({ h }) => skillCode.test(h));
  const omittedColumns = layout === 'gradebook'
    ? headers.filter((h, i) => !Object.values(at).includes(i) && !skillCode.test(h) && !summaryColumn.test(h) && !extraGridColumn.test(h)).length
    : layout === 'grid' ? headers.filter(h => !h).length - Number(!headers[at.skill]) : 0;

  for (const [rowIndex, row] of body.entries()) {
    if (row.length > headers.length) throw new Error('The CSV has rows wider than its headings. Check the export layout.');
    const classLabel = val(row, at.classLabel);
    const date = reportDate(val(row, at.date));
    const id = val(row, at.studentId);
    const name = val(row, at.student) || [val(row, at.first), val(row, at.last)].filter(Boolean).join(' ');
    const grade = val(row, at.grade);
    const suffix = [grade && 'Grade ' + grade, val(row, at.subject)].filter(Boolean);
    function record(student, stableId, skill, raw, sourceSlot = rowIndex) {
      if (!student || !skill || summaryColumn.test(student) || (at.classLabel >= 0 && !classLabel)) { omitted++; return; }
      if (records.length >= 300000) throw new Error('Choose a smaller report or a single class.');
      records.push({ student: stableId ? student : student.toLowerCase(), displayName: (name || student).toLowerCase(),
        sourceName: name || student, sourceSlot, stableId, skill: [skill, ...suffix].join(' · '), itemTitle:skill,
        grade, subject:val(row, at.subject), classLabel,
        date, score: scoreNumber(provider, raw) });
    }
    if (layout === 'grid') {
      const skill = val(row, at.skill);
      if (summaryColumn.test(skill)) continue;
      // Section titles and separators span the table and have no scores.
      if (!skillCode.test(skill) && !gridColumns.some(({ i }) => val(row, i))) continue;
      for (const { h, i } of gridColumns) record(h, false, skill, val(row, i), i);
    } else if (layout === 'gradebook') {
      for (const { h, i } of bookColumns) record(id || name, Boolean(id), h, val(row, i));
    } else {
      record(id || name, Boolean(id), val(row, provider === 'ixl' ? at.skill : at.activity),
        val(row, provider === 'ixl' ? at.smartScore : at.score));
    }
  }
  if (!records.length) throw new Error('This export contains no recognizable report entries.');
  return { provider, records, omitted, omittedColumns, filters:reportFilters(rows.slice(0,headerIndex)), dated: at.date >= 0,
    classes: unique(records.map(r => r.classLabel).filter(Boolean)), skills: unique(records.map(r => r.skill)) };
}

export function validReportPeriod(dateFrom, dateTo) {
  return [dateFrom, dateTo].every(v => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v) && reportDate(v) === v)
    && dateFrom <= dateTo;
}

function validateSelection(parsed, { classLabel, dateFrom, dateTo, target }) {
  if (!validReportPeriod(dateFrom, dateTo) || !Number.isFinite(target) || target < 0 || target > 100 ||
      (parsed.classes.length ? !parsed.classes.includes(classLabel) : classLabel !== '')) {
    throw new Error('Select a class, report item, valid dates and target.');
  }
}

function summarizeRecords(records, dated, { dateFrom, dateTo, target }) {
  const summary = { numerator: 0, denominator: 0, unscored: 0, ambiguous: 0, invalidDate: 0 };
  const byStudent = new Map();
  const namesWithId = new Set();
  const namesWithoutId = new Set();
  for (const record of records) {
    if (dated && !record.date) { summary.invalidDate++; continue; }
    if (dated && (record.date < dateFrom || record.date > dateTo)) continue;
    const key = (record.stableId ? 'id:' : 'name:') + record.student;
    (record.stableId ? namesWithId : namesWithoutId).add(record.displayName);
    if (!byStudent.has(key)) byStudent.set(key, []);
    byStudent.get(key).push(record);
  }
  for (const attempts of byStudent.values()) {
    // A name occurring twice may belong to two pupils. Never collapse it
    // without a provider ID. With an ID use the latest dated scored day.
    const first = attempts[0];
    const mixedIds = namesWithId.has(first.displayName) && namesWithoutId.has(first.displayName);
    if (mixedIds || (!first.stableId && attempts.length > 1) || attempts.some(a => a.displayName !== first.displayName)) {
      summary.ambiguous += attempts.length;
      continue;
    }
    const scored = attempts.filter(a => a.score !== null);
    if (!scored.length) { summary.unscored++; continue; }
    const last = scored.reduce((max, a) => a.date > max ? a.date : max, '');
    const candidates = new Set(scored.filter(a => a.date === last).map(a => a.score));
    if (candidates.size !== 1) { summary.ambiguous += scored.length; continue; }
    summary.denominator++;
    if ([...candidates][0] < target) summary.numerator++;
  }
  return summary;
}

export function summarizeReportExport(parsed, selection) {
  validateSelection(parsed, selection);
  if (!parsed.skills.includes(selection.skill)) throw new Error('Choose a report item.');
  return summarizeRecords(parsed.records.filter(r => r.skill === selection.skill && r.classLabel === selection.classLabel),
    parsed.dated, selection);
}

export function instructionalSkillForItem(item) {
  const title = item.split(' · ')[0].replace(/^[a-z]{1,3}\.\d{1,3}\s+/i, '');
  return Object.values(catalog).find(([, pattern]) => pattern.test(title))?.[0] || '';
}

export function rankReportNeeds(parsed, selection) {
  validateSelection(parsed, selection);
  const bySkill = new Map();
  for (const record of parsed.records) {
    if (record.classLabel !== selection.classLabel) continue;
    if (!bySkill.has(record.skill)) bySkill.set(record.skill, []);
    bySkill.get(record.skill).push(record);
  }
  const ranked = [];
  for (const [skill, records] of bySkill) {
    const summary = summarizeRecords(records, parsed.dated, selection);
    if (summary.denominator < 5 || summary.numerator === 0) continue;
    ranked.push({ skill, ...summary, instructionalSkill: instructionalSkillForItem(skill) });
  }
  // Favor the item with the most pupils below target. Break a tie by the
  // proportion of the scored learners, then the source label.
  return ranked.sort((a, b) => b.numerator - a.numerator || a.denominator - b.denominator || a.skill.localeCompare(b.skill));
}

// The only export contract that can be shared with a browser task. Rebuild
// it from known labels and numbers; raw file fields stay local.
export function approvedBrowserFact({ source, method, skill, dateFrom, dateTo, numerator, denominator, target }) {
  if (!['ixl', 'quill'].includes(source) || !['csv', 'teacher'].includes(method) ||
      !Object.values(catalog).some(([label]) => label === skill) || !validReportPeriod(dateFrom, dateTo) ||
      !Number.isSafeInteger(denominator) || denominator < 5 || denominator > 999 ||
      !Number.isSafeInteger(numerator) || numerator < 0 || numerator > denominator ||
      !Number.isFinite(target) || target < 0 || target > 100) return null;
  return { source, method, skill, numerator, denominator, target, dateFrom, dateTo };
}
