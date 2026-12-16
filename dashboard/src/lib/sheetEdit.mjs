// Editing a sheet by hand (Phase 112), as plain functions so the rules are tested without a page.
// A row is one question on the sheet. `kind`: 'sheet' was there when the editor opened, 'mine' is one the
// teacher is writing, 'lulia' is one Lulia writes when the sheet is saved.

const squash = (value) => String(value ?? '').split(/\s+/).filter(Boolean).join(' ');

/** Rows the editor opens with. */
export function startRows(questions) {
  return (questions || []).map((q) => ({
    key: `q${q.from}`,
    kind: 'sheet',
    from: q.from,
    text: q.question_text || '',
    answer: q.answer || '',
    choices: q.choices ? q.choices.join('\n') : null,
    drawing: q.drawing || null,
    dropDrawing: false,
    removed: false,
    ...(q.evidence_refs ? { evidence: q.evidence_refs } : {}),
    ...(q.criteria ? { criteria: q.criteria, originalCriteria: q.criteria, points: q.points } : {}),
    was: { ...(q.evidence_refs ? { evidence: q.evidence_refs } : {}), text: q.question_text || '', answer: q.answer || '', choices: q.choices ? q.choices.join('\n') : null },
  }));
}

/** How many questions the sheet will have. */
export function countOf(rows) {
  return rows.filter((row) => !row.removed).length;
}

/** The numbers the kept rows will print with, by row key. */
export function numbersOf(rows) {
  const out = {};
  let n = 0;
  rows.forEach((row) => { if (!row.removed) { n += 1; out[row.key] = n; } });
  return out;
}

export function quizFormat(type, row = {}) {
  return {
    type,
    choices: ['multiple_choice', 'multi_select'].includes(type) ? row.choices ?? '' : null,
    criteria: ['open_response', 'performance'].includes(type) ? row.criteria ?? [{ criterion: '', points: 1 }] : undefined,
  };
}

let made = 0;
/** Adds one question at the end: one Lulia writes, or an empty one for the teacher. */
export function addRow(rows, kind, quiz) {
  made += 1;
  return [...rows, {
    key: `${kind}${made}`, kind, from: null, text: '', answer: '', choices: null, drawing: null, dropDrawing: false,
    removed: false, was: { text: '', answer: '', choices: null },
    ...(quiz ? { skill: quiz.skills.length === 1 ? quiz.skills[0] : '',
      ...quizFormat(quiz.formats.includes('short_answer') ? 'short_answer' : quiz.formats[0]) } : {}),
  }];
}

/** A question Lulia was going to write becomes one the teacher writes. */
export function writeItMyself(rows, key) {
  return rows.map((row) => (row.key === key ? { ...row, kind: 'mine' } : row));
}

/** Removes a question. One from the sheet can be brought back until the sheet is saved; the last one stays. */
export function removeRow(rows, key) {
  const row = rows.find((r) => r.key === key);
  if (!row || countOf(rows) <= 1) return rows;
  if (row.kind === 'sheet') return rows.map((r) => (r.key === key ? { ...r, removed: true } : r));
  return rows.filter((r) => r.key !== key);
}

export function bringBack(rows, key) {
  return rows.map((r) => (r.key === key ? { ...r, removed: false } : r));
}

/** One fewer: the last question that is still on the sheet goes. */
export function oneFewer(rows) {
  const last = [...rows].reverse().find((row) => !row.removed);
  return last ? removeRow(rows, last.key) : rows;
}

/** Moves a question past its neighbour, skipping the ones that were removed. */
export function moveRow(rows, key, step) {
  const at = rows.findIndex((r) => r.key === key);
  let to = at + step;
  while (rows[to] && rows[to].removed) to += step;
  if (at < 0 || !rows[to]) return rows;
  const next = [...rows];
  const [row] = next.splice(at, 1);
  next.splice(to, 0, row);
  return next;
}

function questionChanged(row) {
  return row.dropDrawing || JSON.stringify(row.evidence) !== JSON.stringify(row.was.evidence)
    || squash(row.text) !== squash(row.was.text)
    || squash(row.answer) !== squash(row.was.answer) || (row.choices ?? '') !== (row.was.choices ?? '');
}

const criteriaChanged = (row) => JSON.stringify(row.criteria) !== JSON.stringify(row.originalCriteria);

export function reviewCriteria(row) {
  return row.kind === 'sheet' && row.criteria?.length && questionChanged(row) && !criteriaChanged(row)
    ? JSON.stringify([row.text, row.answer, row.choices, row.dropDrawing, row.evidence]) : null;
}

export function changed(row) {
  return row.kind !== 'sheet' || row.removed || questionChanged(row) || criteriaChanged(row);
}

/** Has anything on the sheet changed? */
export function dirty(rows, start, words, startWords) {
  if (squash(words.title) !== squash(startWords.title) || squash(words.instructions) !== squash(startWords.instructions)) return true;
  if (rows.some(changed)) return true;
  return rows.map((r) => r.key).join() !== start.map((r) => r.key).join();
}

/** What stops a question from being saved, for the teacher. */
export function problem(row) {
  if (row.removed || row.kind === 'lulia') return null;
  if (!squash(row.text)) return 'Write the question, or remove it.';
  if (!squash(row.answer) && (row.kind === 'mine' || squash(row.was.answer))) return 'Write the answer, so it can be marked.';
  if (row.type && !row.skill) return 'Choose the skill this question measures.';
  if (row.type && row.choices !== null && !lines(row.choices).length) return 'Write the choices, one on each line.';
  if (lines(row.choices).length === 1) return 'Write at least two choices, one on each line.';
  if (row.criteria && changed(row)) {
    const labels = new Set(row.criteria.map(c => squash(c.criterion).toLowerCase()));
    if (labels.has('') || labels.size !== row.criteria.length) return 'Give each scoring criterion a distinct description.';
    const total = row.criteria.reduce((sum, c) => sum + Number(c.points), 0);
    if (row.kind === 'mine' && (total < 1 || total > 500 || row.criteria.some(c => !Number.isInteger(c.points) || c.points < 1))) {
      return 'Give each criterion at least one whole point, up to 500 points in total.';
    }
    if (row.kind === 'sheet' && (row.criteria.some(c => !Number.isInteger(c.points) || c.points < 1) || total !== row.points)) {
      return `Use whole points adding up to ${row.points}.`;
    }
    if (reviewCriteria(row) && row.confirmed !== reviewCriteria(row)) return 'Check that these criteria still fit this question and answer.';
  }
  return null;
}

/** Worth a look, but the teacher may save anyway. */
export function caution(row) {
  if (row.removed || row.kind !== 'sheet') return null;
  const words = squash(row.text) !== squash(row.was.text) || (row.choices ?? '') !== (row.was.choices ?? '');
  if (words && squash(row.answer) === squash(row.was.answer)) return 'You changed this question. Check that its answer is still right.';
  return null;
}

export function lines(text) {
  return String(text ?? '').split('\n').map(squash).filter(Boolean);
}

/** What the page sends: the whole sheet in order, a removed question left out, Lulia's as a count. */
export function payload(rows, words) {
  const kept = rows.filter((row) => !row.removed);
  return {
    title: words.title,
    instructions: words.instructions,
    questions: kept.filter((row) => row.kind !== 'lulia').map((row) => ({
      from: row.from,
      question_text: row.text,
      answer: row.answer,
      choices: row.choices === null ? null : lines(row.choices),
      drop_drawing: row.dropDrawing,
      ...(row.evidence ? { evidence_refs: row.evidence } : {}),
      ...(row.type ? { question_type: row.type, skill: row.skill } : {}),
      ...(row.criteria && changed(row) ? { criteria: row.criteria, criteria_confirmed: Boolean(reviewCriteria(row) && row.confirmed === reviewCriteria(row)) } : {}),
    })),
    lulia_adds: kept.filter((row) => row.kind === 'lulia').length,
  };
}

/** The part of a drawn sheet a click landed on: a question's number, 'title', 'instructions' or null. */
export function partAt(target) {
  for (let el = target; el && el.tagName !== 'BODY' && el.querySelectorAll; el = el.parentElement) {
    const part = el.getAttribute?.('data-lulia-part');      // a student slide says which part it is (Phase 186)
    if (part) return /^\d+$/.test(part) ? Number(part) : part;
    if (el.matches?.('h1')) return 'title';
    if (el.matches?.('.instructions')) return 'instructions';
    const marks = el.matches?.('.qnum, .question-number') ? [el] : [...el.querySelectorAll('.qnum, .question-number')];
    if (marks.length > 1) return null;
    const n = marks.length ? parseInt(marks[0].textContent, 10) : NaN;
    if (n > 0) return n;
  }
  return null;
}
