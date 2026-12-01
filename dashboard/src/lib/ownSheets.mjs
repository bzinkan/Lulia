// A teacher's own worksheet (Phase 103): the name boxes drawn on its pages and the key the teacher
// checks, as plain functions so the rules are tested without a page.

export const MIN_BOX = 0.02;

const clamp = (v) => Math.min(1, Math.max(0, Number(v) || 0));
const round = (v) => Math.round(v * 10000) / 10000;

/** The box between two points of a drag, as fractions of the page; null when it is a slip. */
export function boxFromDrag(a, b) {
  const x0 = clamp(Math.min(a.x, b.x));
  const x1 = clamp(Math.max(a.x, b.x));
  const y0 = clamp(Math.min(a.y, b.y));
  const y1 = clamp(Math.max(a.y, b.y));
  if (x1 - x0 < MIN_BOX || y1 - y0 < MIN_BOX) return null;
  return [round(x0), round(y0), round(x1), round(y1)];
}

const overlap = (a, b) => Math.min(a[2], b[2]) > Math.max(a[0], b[0]) && Math.min(a[3], b[3]) > Math.max(a[1], b[1]);

/** A box drawn on a page (Phase 128): it takes the place of any box it touches there. */
export function addBox(boxes, page, box) {
  return [...(boxes || []).filter((b) => b.page !== page || !overlap(b.box, box)), { page, box }]
    .sort((a, b) => a.page - b.page || a.box[1] - b.box[1]);
}

/** The boxes to save as every place a name is written, or what the teacher still has to do. */
export function namesForSave({ boxes, noName, pages, settled, checked }) {
  if (pages > 1 && !settled && !checked) return { wait: true };           // the key can be saved without them
  if (noName) return { names: [] };
  if (!boxes?.length) return { error: 'Draw a box on the page around where students write their name, or tick "No place for a name".' };
  return { names: boxes.map(({ page, box }) => ({ page, box })) };
}

/** A point of a pointer event over an element, as fractions of that element. */
export function pointIn(rect, clientX, clientY) {
  return { x: clamp((clientX - rect.left) / rect.width), y: clamp((clientY - rect.top) / rect.height) };
}

/** Rows the review screen edits: text fields stay strings until they are saved. */
export function editRows(questions) {
  return (questions || []).map((q, i) => ({
    key: `q${i}-${q.number}`,
    number: String(q.number ?? i + 1),
    text: q.text || '',
    kind: q.kind || 'short',
    answer: q.answer || '',
    alternatives: (q.alternatives || []).join(' | '),
    points: String(q.points ?? 1),
    uses_picture: Boolean(q.uses_picture),
    check: q.check || null,
    unsure: q.unsure || null,
  }));
}

/** A question Lulia wants the teacher to look at: it doubts the answer, is unsure, or has none. */
export function needsLook(row) {
  return Boolean(row.check || row.unsure || !String(row.answer || '').trim());
}

/** The questions to send, or the first thing wrong with them. */
export function questionsForSave(rows) {
  const seen = new Set();
  const questions = [];
  for (const row of rows) {
    const number = Number(String(row.number).trim());
    if (!Number.isInteger(number) || number < 1) return { error: 'Every question needs a whole number, 1 or more.' };
    if (seen.has(number)) return { error: `Two questions are numbered ${number}.` };
    seen.add(number);
    const points = Number(String(row.points).trim());
    if (!(points > 0) || points > 100) return { error: `Question ${number} needs points between 0 and 100.` };
    questions.push({
      number,
      text: String(row.text || '').trim(),
      kind: row.kind || 'short',
      answer: String(row.answer || '').trim(),
      alternatives: String(row.alternatives || '').split('|').map((a) => a.trim()).filter(Boolean).slice(0, 8),
      points,
      uses_picture: Boolean(row.uses_picture),
    });
  }
  if (!questions.length) return { error: 'A sheet needs at least one question to grade.' };
  if (!questions.some((q) => q.answer)) return { error: 'Give at least one answer, so Lulia has something to grade.' };
  return { questions };
}

/** The next question number after the ones on the sheet. */
export function nextNumber(rows) {
  return rows.reduce((n, r) => Math.max(n, Number(r.number) || 0), 0) + 1;
}

/** Where an uploaded sheet is now, so closing the window never loses it. */
export function keptIn(sheet, classes) {
  const cls = (classes || []).find((c) => c.class_id === sheet?.class_id);
  return cls ? `Kept in ${cls.name}, under Materials.` : 'Kept under Classes, with the sheets that are in no class yet.';
}

/** A teacher-readable message from a failed request. */
export function problem(e, fallback) {
  const text = String(e?.message || e || '');
  try {
    const detail = JSON.parse(text.replace(/^(API|Upload) \d+: /, ''))?.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail) && detail[0]?.msg) return detail[0].msg.replace(/^Value error, /, '');
  } catch { /* not JSON */ }
  return fallback;
}
