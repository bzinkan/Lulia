export const OPTIONC_ORIGIN = /^https:\/\/(?:[a-z0-9-]+\.)*optionc\.com$/i;
export const OPTIONC_READY = 'lulia-optionc-ready';
export const OPTIONC_GRADES = 'lulia-optionc-grades';
export const OPTIONC_NONCE = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

const SCORE = /^\d+(?:\.\d+)?(?:\s*(?:%|\/\s*\d+(?:\.\d+)?))?$/;
const DATE = /^\d{4}-\d{2}-\d{2}$/;
const CATEGORIES = new Set(['test', 'quiz', 'classwork', 'homework', 'exit_ticket']);

export function optioncMessage(event, opener, nonce) {
  const data = event.data;
  if (!opener || event.source !== opener || !OPTIONC_ORIGIN.test(event.origin) || !OPTIONC_NONCE.test(nonce)
    || data?.type !== OPTIONC_GRADES || data.nonce !== nonce) return null;
  const report = data.report;
  if (typeof report?.className !== 'string' || report.className.length > 160
    || !Array.isArray(report.columns) || !report.columns.length || report.columns.length > 60
    || !Array.isArray(report.rows) || !report.rows.length || report.rows.length > 300) return null;
  if (!report.columns.every((column) => typeof column?.title === 'string' && column.title.trim() && column.title.length <= 120
    && (column.category === undefined || CATEGORIES.has(column.category))
    && (column.points === null || (Number.isFinite(column.points) && column.points > 0 && column.points <= 1000))
    && (column.date === null || (typeof column.date === 'string' && DATE.test(column.date))))) return null;
  if (!report.rows.every((row) => typeof row?.name === 'string' && row.name.trim() && row.name.length <= 120
    && Array.isArray(row.scores) && row.scores.length === report.columns.length
    && row.scores.every((score) => typeof score === 'string' && score.length <= 40 && (!score || SCORE.test(score))))) return null;
  return data;
}

export function optioncCsv({ columns, rows }) {
  const headers = columns.map(({ title, points, date, category }) =>
    JSON.stringify(category ? [title, points, date, category] : [title, points, date]));
  const line = (values) => values.map((value) => '"' + value.replace(/"/g, '""') + '"').join(',');
  return [line(['Student Name', ...headers]), ...rows.map(({ name, scores }) => line([name, ...scores]))].join('\r\n');
}

// Standalone DOM reader. The bookmark generator makes this a single line.
export const OPTIONC_READER_SOURCE = String.raw`function luliaOptionC(openLulia, unsupported) {
  const LULIA = '__LULIA_ORIGIN__';
  const VERSION = Number('__LULIA_VERSION__');
  const text = (value) => String(value || '').replace(/\s+/g, ' ').trim();
  const hidden = '[hidden], [aria-hidden="true"], [inert]';
  const visible = (el) => el.getClientRects().length > 0 && getComputedStyle(el).visibility === 'visible'
    && !el.closest(hidden);
  const firstVisible = (root, selector) => [...root.querySelectorAll(selector)].find(visible);
  function shown(el) {
    if (!el || !visible(el)) return '';
    if (!el.querySelector(hidden)) return text(el.innerText);
    return text([...el.childNodes].map((node) => {
      if (node.nodeType === 3) return node.nodeValue;
      return node.nodeType === 1 ? shown(node) : '';
    }).join(' '));
  }
  const agreed = (values) => values.length && values.every((value) => value === values[0]) ? values[0] : null;
  const nameHeader = /^(?:student(?:s| name| names)?|name|last name,\s*first name)$/i;
  const totals = /^(?:(?:class|student|term|quarter|trimester|semester|final|overall|running|current|cumulative|category|total|weighted)\s*)?(?:avg|average|grade|grades|total|totals|percentage|percent|points|score|scores|weight|missing|comment|comments|rank)(?:\s*(?:earned|possible|average|grade|score|points|%))?$/i;
  const summaryColumn = /^(?:student\b|grade level$|(?:class|term|quarter|trimester|semester)\s+(?:avg|average|total|\d)|total\b|id$|#|attendance\b)|\b(?:avg\.?|average|subtotal)\s*$/i;
  const summary = /^(?:class average|class total|average|total|points possible|possible points|max points|due date|date due)$/i;
  const status = /\b(?:missing|excused|exempt|dropped|excluded|ungraded|not graded)\b/i;
  const scorePattern = __OPTIONC_SCORE__;
  function dateOf(value) {
    const date = text(value);
    if (/^\d{4}-\d{2}-\d{2}$/.test(date)) return date;
    const parts = /^(\d{1,2})\/(\d{1,2})\/(\d{2}|\d{4})$/.exec(date);
    if (!parts) return null;
    const [, month, day, year] = parts;
    return (year.length === 2 ? '20' + year : year) + '-' + month.padStart(2, '0') + '-' + day.padStart(2, '0');
  }
  function readScore(cell) {
    if (!visible(cell) || [cell.dataset.status, cell.title, cell.getAttribute('aria-label')].some((label) => status.test(label || ''))) return '';
    const inputs = [...cell.querySelectorAll('input:not([type=hidden]):not([type=checkbox]):not([type=radio])')].filter(visible);
    if (inputs.length > 1 || inputs.some((input) => input.value !== input.defaultValue)) return '';
    const value = inputs.length ? text(inputs[0].value) : shown(cell);
    return value.length <= 40 && scorePattern.test(value) ? value : '';
  }
  function readGrid(table, gradeHeading) {
    if (!visible(table) || (!gradeHeading && !/grade.?book|class.?grades/i.test(table.id + ' ' + (table.getAttribute('aria-label') || '')))) return null;
    const rows = [...table.rows].filter(visible);
    const header = rows.slice(0, 8).find((row) => [...row.cells].some((cell) => nameHeader.test(shown(cell))));
    if (!header) return null;
    const heads = [...header.cells];
    const student = heads.findIndex((cell) => nameHeader.test(shown(cell)));
    if (heads.some((cell) => cell.colSpan !== 1 || cell.rowSpan !== 1)) return null;
    const body = rows.slice(rows.indexOf(header) + 1).filter((row) => row.cells.length === heads.length
      && [...row.cells].every((cell) => cell.colSpan === 1 && cell.rowSpan === 1));
    const pointsRow = body.find((row) => /^(?:points possible|possible points|max points)$/i.test(shown(row.cells[student])));
    const datesRow = body.find((row) => /^(?:due date|date due)$/i.test(shown(row.cells[student])));
    const columns = [];
    for (let index = student + 1; index < heads.length; index++) {
      const cell = heads[index];
      if (!visible(cell)) continue;
      const raw = shown(cell);
      const assignment = firstVisible(cell, '[data-assignment-title], a[href*="assignment" i], button[data-assignment-id]');
      const explicitTitle = cell.dataset.assignmentTitle || assignment?.dataset.assignmentTitle;
      const knownTitle = text(explicitTitle) || shown(assignment);
      const details = knownTitle ? text(raw.replace(knownTitle, '')) : raw;
      const pointsLabel = /(?:^|\()\s*out of\s+(\d+(?:\.\d+)?)\)?|\((\d+(?:\.\d+)?)\s*(?:pts?|points)\.?\)|\b(?:points possible|max points)\s*:\s*(\d+(?:\.\d+)?)/i.exec(details);
      const dueLabel = /\bdue(?: date)?\s*:?\s*(\d{4}-\d{2}-\d{2}|\d{1,2}\/\d{1,2}\/\d{2,4})\b/i.exec(details);
      const title = knownTitle || text(raw.replace(pointsLabel?.[0] || '', '').replace(dueLabel?.[0] || '', ''));
      const points = [cell.dataset.pointsPossible, pointsLabel?.[1] ?? pointsLabel?.[2] ?? pointsLabel?.[3], shown(pointsRow?.cells[index])]
        .map(Number).filter((value) => value > 0 && value <= 1000);
      const dates = [cell.dataset.dueDate, dueLabel?.[1], shown(datesRow?.cells[index])].map(dateOf).filter(Boolean);
      if (!title || (!explicitTitle && (totals.test(title) || summaryColumn.test(title)))) continue;
      if (!knownTitle && !points.length && !dates.length) continue;
      columns.push({ index, title: title.slice(0, 120), points: agreed(points), date: agreed(dates) });
    }
    const people = body.flatMap((row) => {
      const label = row.cells[student];
      const name = visible(label) ? shown(firstVisible(label, 'a')) || shown(label) : '';
      if (!name || !/\p{L}/u.test(name) || summary.test(name)) return [];
      return [{ name: name.slice(0, 120), scores: columns.map(({ index }) => readScore(row.cells[index])) }];
    });
    return report(columns, people);
  }
  function report(columns, people) {
    const used = columns.map((_, i) => i).filter((i) => people.some((person) => person.scores[i] !== ''));
    if (!used.length) return null;
    const names = new Set(people.map((person) => person.name.normalize('NFKC').toLowerCase()));
    const titles = new Set(used.map((i) => JSON.stringify([columns[i].title.normalize('NFKC').toLowerCase(), columns[i].date])));
    if (names.size !== people.length || titles.size !== used.length) return { ambiguous: true };
    if (used.length > 60 || people.length > 300) return { tooLarge: true };
    return {
      columns: used.map((i) => { const { index, ...column } = columns[i]; return column; }),
      rows: people.map(({ name, scores }) => ({ name, scores: used.map((i) => scores[i]) })),
    };
  }

  const headings = [...document.querySelectorAll('h1, h2, h3')].map(shown).filter(Boolean);
  const gradeHeading = headings.find((heading) => /\bgrade\s*book\b|\bclass grades\b/i.test(heading));
  const tables = [...document.querySelectorAll('table')];
  const grids = __OPTIONC_OVERVIEW__ tables.flatMap((table) => {
    const grid = readGrid(table, gradeHeading);
    return grid ? [grid] : [];
  });
  if (!grids.length) {
    const message = 'Open the class Gradebook in OptionC so the students and assignment scores are visible, then click Lulia again.';
    if (unsupported) return unsupported(message);
    window.alert(message); return;
  }
  if (grids.length !== 1 || grids[0].ambiguous) {
    window.alert('Lulia found more than one possible match for students or assignments. Open one class and grading period, then click Lulia again.');
    return;
  }
  if (grids[0].tooLarge) {
    window.alert('Show up to 60 assignments for one class in OptionC, then click Lulia again.');
    return;
  }
  const classSelect = firstVisible(document, 'select[aria-label="Class" i], select[name="classId" i], select[name="sectionId" i], select[id*="classSection" i]');
  const className = text(classSelect?.selectedOptions[0]?.textContent || gradeHeading).slice(0, 160);
  const nonce = crypto.randomUUID();
  const target = (openLulia || window.open.bind(window))(LULIA + '/grades/optionc#' + nonce, '_blank');
  if (!target) {
    if (!openLulia) { window.alert('Allow pop-ups for OptionC, then click Lulia again.'); }
    return;
  }
  const lifetime = '__LULIA_VIA__' === 'extension' ? 60000 : 120000;
  const expires = Date.now() + lifetime;
  const receive = (event) => {
    if (Date.now() >= expires || event.source !== target || event.origin !== LULIA || event.data?.type !== '__OPTIONC_READY__' || event.data.nonce !== nonce) return;
    clearTimeout(timer);
    window.removeEventListener('message', receive);
    target.postMessage({ type: '__OPTIONC_GRADES__', nonce, bookmark: VERSION, via: '__LULIA_VIA__', report: { className, ...grids[0] } }, LULIA);
  };
  window.addEventListener('message', receive);
  const timer = setTimeout(() => window.removeEventListener('message', receive), lifetime);
}`
  .replace('__OPTIONC_SCORE__', () => String(SCORE))
  .replace('__OPTIONC_READY__', OPTIONC_READY)
  .replace('__OPTIONC_GRADES__', OPTIONC_GRADES);
