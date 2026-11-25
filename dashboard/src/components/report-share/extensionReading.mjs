import { readReportFrame, supportedReports } from './reportEvidence.mjs';

// What Lulia for Chrome sends (extension/handoff.mjs and extension/reportPage.mjs).
// dashboard/tests/extensionReading.test.mjs checks that both sides agree.
export const READING_KIND = 'lulia-report-reading';
export const READING_VERSION = 1;

const LIMITS = { headings: 12, fields: 24, rows: 400, columns: 120, text: 200 };
const EXTENSION_ID = /^[a-p]{32}$/;
const IXL_SKILL_CODE = /^[A-Z]{1,3}\.\d{1,3}\s/i;
// A few names report pages use for the labels reportEvidence reads.
const FIELD_LABELS = {
  class: 'Class', 'class name': 'Class', roster: 'Class', classroom: 'Class',
  grade: 'Grade', subject: 'Subject', section: 'Section', group: 'Group',
  'date range': 'Date range', 'time period': 'Date range', 'time range': 'Date range',
  dates: 'Dates', date: 'Date', period: 'Period',
  skill: 'Skill', topic: 'Topic', quiz: 'Quiz', assignment: 'Assignment', activity: 'Activity',
  student: 'Student', filter: 'Filter',
  students: 'Students', 'class size': 'Class size', 'students assessed': 'Students assessed',
};

// The page lays out the table as text tokens with full confidence, the same
// shape the OCR reader produces, so one reader decides what the report is.
const CHAR = 7;
const GAP = 48;
const LEFT = 18;
const ROW = 29;
const HEIGHT = 14;

export function extensionIds(list) {
  return Array.isArray(list) ? [...new Set(list.filter((id) => typeof id === 'string' && EXTENSION_ID.test(id)))] : [];
}

const text = (value) => (typeof value === 'string' ? value.replace(/\s+/g, ' ').trim().slice(0, LIMITS.text) : null);

// Everything from the extension is checked again here: the page decides
// nothing about how Lulia reads it.
export function cleanReading(raw) {
  if (!raw || typeof raw !== 'object' || raw.kind !== READING_KIND || raw.version !== READING_VERSION) return null;
  if (typeof raw.provider !== 'string' || !Object.hasOwn(supportedReports, raw.provider)) return null;
  const table = raw.table;
  if (!table || !Array.isArray(table.headers) || !Array.isArray(table.rows)) return null;
  const width = table.headers.length;
  if (width < 2 || width > LIMITS.columns || !table.rows.length || table.rows.length > LIMITS.rows) return null;
  const headers = table.headers.map(text);
  if (headers.includes(null)) return null;
  const rows = [];
  for (const row of table.rows) {
    if (!Array.isArray(row) || row.length !== width) return null;
    const cells = row.map(text);
    if (cells.includes(null)) return null;
    rows.push(cells);
  }
  const list = (values, max) => (Array.isArray(values) ? values.slice(0, max).map(text).filter(Boolean) : []);
  const fields = (Array.isArray(raw.fields) ? raw.fields.slice(0, LIMITS.fields) : []).flatMap((field) => {
    const label = text(field?.label);
    const value = text(field?.value);
    return label && value ? [{ label, value }] : [];
  });
  return {
    provider: raw.provider,
    title: text(raw.title) ?? '',
    headings: list(raw.headings, LIMITS.headings),
    fields,
    headers,
    rows,
    cut: raw.cut === true,
    readAt: Number.isFinite(raw.readAt) ? raw.readAt : 0,
  };
}

export function reportTitle(reading) {
  const { name, reports } = supportedReports[reading.provider];
  const prefix = name.toLowerCase() + ' ';
  const candidates = [...reading.headings, ...reading.title.split(/\s+[|–—-]\s+|\s*\|\s*/)];
  for (const candidate of candidates) {
    const value = candidate.trim();
    const bare = value.toLowerCase().startsWith(prefix) ? value.slice(prefix.length) : value;
    if (reports.some((report) => report[2].test(bare))) return bare;
  }
  return '';
}

function fieldLines(fields) {
  return fields.flatMap(({ label, value }) => {
    const known = FIELD_LABELS[label.toLowerCase()];
    return known ? [known + ': ' + value] : [];
  });
}

// Columns with no heading cannot be named, so they are left out. An IXL grid
// whose corner cell is blank still names its skills, so it is labelled Skill.
function tableOf({ headers, rows }) {
  const named = headers.map((heading, index) => {
    if (heading || index > 0) return heading;
    const coded = rows.filter((row) => IXL_SKILL_CODE.test(row[0])).length;
    return coded * 2 >= rows.length ? 'Skill' : '';
  });
  const keep = named.flatMap((heading, index) => (heading ? [index] : []));
  return { headers: keep.map((index) => named[index]), rows: rows.map((row) => keep.map((index) => row[index])) };
}

export function readingTokens(reading) {
  const lines = [reportTitle(reading), ...fieldLines(reading.fields)].filter(Boolean);
  const { headers, rows } = tableOf(reading);
  const width = (value) => Math.max(10, value.length * CHAR);
  const tokens = [];
  let y = 16;
  for (const line of lines) {
    tokens.push({ text: line, x: LEFT, y, width: width(line), height: HEIGHT, confidence: 99 });
    y += ROW;
  }
  if (!headers.length) return tokens;
  const columns = [];
  let x = LEFT;
  for (let column = 0; column < headers.length; column += 1) {
    columns.push(x);
    x += Math.max(...[headers, ...rows].map((row) => width(row[column]))) + GAP;
  }
  for (const row of [headers, ...rows]) {
    row.forEach((cell, column) => {
      if (cell) tokens.push({ text: cell, x: columns[column], y, width: width(cell), height: HEIGHT, confidence: 99 });
    });
    y += ROW;
  }
  return tokens;
}

export function frameFromReading(reading) {
  // A new tab always has to supply its own identity. Only a scrolling OCR
  // capture may inherit a title from the previous frame.
  if (!reportTitle(reading)) return null;
  const frame = readReportFrame(reading.provider, readingTokens(reading));
  if (!frame) return null;
  const hiddenColumns = reading.headers.length - tableOf(reading).headers.length;
  const warnings = [];
  if (reading.cut) warnings.push('Only part of the source table was available. Additional rows or columns may be missing.');
  if (hiddenColumns) warnings.push(hiddenColumns + ' unnamed column(s) omitted.');
  return { ...frame, warnings, viewportKey: JSON.stringify(['extension', reading.headers, reading.rows]) };
}
