// The class list page's draft: renumbering, removing everyone and setting the list beside Google Classroom all change
// this draft only; nothing is saved until Save list. Every student kept carries their id, so the server moves a
// number without moving anyone's papers or marks (tools/class_list.py).
import { nameParts, nearPairs } from './nameMatch.mjs';

export const MAX_NUMBER = 99;

/** The same name however it is spaced or capitalised: the server's ``class_list.name_key``. */
export const nameKey = (name) => String(name || '').split(/\s+/).filter(Boolean).join(' ').toLowerCase();

export const toRow = (s) => ({ student_id: s.student_id || null, class_number: s.class_number, display_name: s.display_name || '',
  saved_name: s.display_name || '', saved_number: s.class_number, who: null });
export const newRow = (number, name = '') => ({ student_id: null, class_number: number, display_name: name, saved_name: '',
  saved_number: null, who: null });

// A different name on a number that already had one: is it the same child or a new one?
export const nameChanged = (r) => !!r.saved_name && !!r.display_name.trim() && r.display_name.trim() !== r.saved_name;

const asNumber = (r) => (r.class_number === '' || Number.isNaN(Number(r.class_number)) ? Infinity : Number(r.class_number));
const byNumber = (a, b) => asNumber(a) - asNumber(b);

function byLastName(a, b) {
  const pa = nameParts(a.display_name);
  const pb = nameParts(b.display_name);
  if (!pa || !pb) return (pa ? -1 : 0) + (pb ? 1 : 0) || byNumber(a, b);       // students with no name go last
  return pa.last.localeCompare(pb.last) || pa.first.localeCompare(pb.first) || byNumber(a, b);
}

/** Numbers 1 to N: in the list's own order (closing any gap), or A to Z by last name. */
export function renumber(rows, how = 'order') {
  const list = how === 'last' ? [...rows].sort(byLastName) : [...rows];
  return list.map((r, i) => ({ ...r, class_number: i + 1 }));
}

/** Students on the saved list whose number changes when this draft is saved. */
export const movedNumbers = (rows) => rows.filter((r) => r.student_id && r.saved_number != null && asNumber(r) !== r.saved_number);

/** The next unused numbers after the highest in use, then any gap: the server's ``_free_numbers``. */
export function freeNumbers(used, count) {
  const taken = new Set([...used].map(Number));
  const top = Math.max(0, ...[...taken].filter((n) => n > 0 && Number.isFinite(n)));
  const after = [];
  for (let n = top + 1; n <= MAX_NUMBER; n += 1) if (!taken.has(n)) after.push(n);
  const gaps = [];
  for (let n = 1; n < top; n += 1) if (!taken.has(n)) gaps.push(n);
  return [...after, ...gaps].slice(0, count);
}

/** The draft set beside the Classroom course's names. A student in both keeps their record and number; a name only
 * Classroom has is added on the next free number (never one a student on the list now holds, so one taken off can
 * be put back on theirs); a student Classroom does not have comes off (``removed``, to put back). A name spelled
 * nearly the same as a student coming off is a question for the teacher, never a match (``questions``): that student
 * stays on until it is answered. */
export function mergeClassroom(rows, people, offList = []) {
  const wanted = new Map();
  for (const p of people) {
    const k = nameKey(p.name);
    if (k && !wanted.has(k)) wanted.set(k, p.name.trim());
  }
  const kept = [];
  const gone = [];
  for (const r of rows) {
    const k = nameKey(r.display_name);
    if (k && wanted.has(k)) { kept.push(r); wanted.delete(k); } else gone.push(r);
  }
  // A student this draft already took off (Remove everyone, then Update) comes back with their own record.
  const restored = [];
  for (const r of offList) {
    const k = nameKey(r.display_name);
    if (k && wanted.has(k)) { restored.push(r); wanted.delete(k); }
  }
  const leftover = [...wanted.values()];
  // A name nearly one of a student coming off, or already off, is asked about; that student stays on until answered.
  const offLeft = offList.filter((r) => !restored.includes(r) && r.display_name.trim());
  const pairs = nearPairs([...gone.filter((r) => r.display_name.trim()), ...offLeft], leftover, (r) => r.display_name, (n) => n);
  const asked = new Set(pairs.map(([r]) => r));
  const askedNames = new Set(pairs.map(([, n]) => n));
  const adding = leftover.filter((n) => !askedNames.has(n));
  restored.push(...offLeft.filter((r) => asked.has(r)));
  let list = [...kept, ...gone.filter((r) => asked.has(r))];
  for (const r of restored) list = putBack(list, r);
  const numbers = freeNumbers([...list, ...rows, ...offList].map(asNumber), adding.length);
  const added = numbers.map((n, i) => newRow(n, adding[i]));
  return {
    rows: [...list, ...added].sort(byNumber),
    removed: gone.filter((r) => !asked.has(r)),
    restored,
    added: added.map((r) => r.display_name),
    tooMany: adding.length - numbers.length,
    questions: pairs.map(([r, n]) => ({ key: rowKey(r), name: r.display_name.trim(), classroom: n })),
  };
}

/** How a row is told apart before it has an id: its id, else its name and number. */
export const rowKey = (r) => r.student_id || `new:${nameKey(r.display_name)}:${r.class_number}`;

/** The teacher's answer to "is Classroom's Nicole Williamson your Nichole Williamson?". The same student stays as
 * they are; two different students: yours comes off the list and Classroom's is added on the next free number. */
export function answerQuestion(rows, removed, question, same) {
  if (same) return { rows, removed };
  const row = rows.find((r) => rowKey(r) === question.key);
  if (!row) return { rows, removed };
  const rest = rows.filter((r) => r !== row);
  const [number] = freeNumbers([...rows, ...removed].map(asNumber), 1);
  return {
    rows: number ? [...rest, newRow(number, question.classroom)].sort(byNumber) : rest,
    removed: [...removed, row],
  };
}

/** A student taken off the list put back on their own number, unless the draft gave it to someone since. */
export function putBack(rows, row) {
  const taken = new Set(rows.map(asNumber));
  const number = taken.has(asNumber(row)) ? freeNumbers(taken, 1)[0] : row.class_number;
  return number ? [...rows, { ...row, class_number: number }].sort(byNumber) : rows;
}

/** What Save list sends: each student kept with their id; a row with no id, or a number given to a different child,
 * is new to the list. */
export function savePayload(rows) {
  return {
    keeps_ids: true,
    students: rows.filter((r) => Number.isFinite(asNumber(r))).map((r) => {
      const different = nameChanged(r) && r.who === 'new';
      return {
        class_number: Number(r.class_number),
        display_name: r.display_name.trim() || null,
        ...(r.student_id && !different ? { student_id: r.student_id } : {}),
      };
    }),
  };
}

/** Why Save list cannot save this draft yet, in the order they are on the page, so a grey button always says why:
 * a question about a Google Classroom name (over the list, ``row`` -1), a changed name nobody has said is the same
 * child or a new one, a student with no number (``savePayload`` would leave them off, and the server would retire
 * them), a number the server refuses (``class_list.save``: whole numbers 0 to 99), and a number two students share.
 * ``focus`` is what to put the cursor in. Empty when the draft can be saved. */
export function saveHolds(rows, questions = []) {
  const holds = questions.map((q) => ({ row: -1, focus: 'question', text: `Answer the question about ${q.classroom} at the top of the list` }));
  const taken = new Map();
  rows.forEach((r, i) => {
    const name = r.display_name.trim();
    const who = name || (r.student_id && r.saved_number != null ? `the student who was #${r.saved_number}` : '');
    if (nameChanged(r) && !r.who) {
      holds.push({ row: i, focus: 'who', text: `Under ${name}, choose Same student, new spelling or New student` });
    }
    if (r.class_number === '' || r.class_number == null) {
      if (who) holds.push({ row: i, focus: 'number', text: `Give ${who} a class number` });
      return;
    }
    const n = Number(r.class_number);
    if (!Number.isInteger(n) || n < 0 || n > MAX_NUMBER) {
      holds.push({ row: i, focus: 'number', text: `Class numbers go from 0 to ${MAX_NUMBER}, so change ${r.class_number}${who ? ` for ${who}` : ''}` });
      return;
    }
    if (!taken.has(n)) { taken.set(n, i); return; }
    const both = [rows[taken.get(n)].display_name.trim(), name].filter(Boolean);
    holds.push({ row: i, focus: 'number', text: `#${n} is on two students${both.length === 2 ? `, ${both[0]} and ${both[1]}` : ''}: give one of them another number` });
  });
  return holds;
}
