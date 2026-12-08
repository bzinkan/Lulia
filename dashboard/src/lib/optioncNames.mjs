// A name the school's gradebook spells another way. The bookmark's Fill, on an OptionC grades page, could not find
// some of the students Lulia copied scores for; on the teacher's press it hands this window those names and the names
// on the page (schoolFill.mjs). Here Lulia finds the pairs that are nearly the same name, asks the teacher whether
// each is the same student (never a guess), writes its own class list the gradebook's way, and tells the bookmark
// which pairs to fill. Everything is matched in the browser; only a name the teacher agreed to is saved.
import { savePayload, toRow } from './classList.mjs';
import { nearPairs } from './nameMatch.mjs';
import { OPTIONC_NONCE, OPTIONC_ORIGIN } from './optioncImport.mjs';
import { FILL_MESSAGE, NAMES_MESSAGE, fillKey } from './schoolFill.mjs';

const MAX_NAMES = 300;
const names = (list) => Array.isArray(list) && list.length > 0 && list.length <= MAX_NAMES
  && list.every((n) => typeof n === 'string' && n.trim() && n.length <= 120);

/** The bookmark's hand-over, checked: from the OptionC page that opened this window, with this window's nonce, and
 * nothing but bounded lists of names. Null for anything else. */
export function optioncNames(event, opener, nonce) {
  const data = event.data;
  if (!opener || event.source !== opener || !OPTIONC_ORIGIN.test(event.origin) || !OPTIONC_NONCE.test(nonce)
    || data?.type !== NAMES_MESSAGE || data.nonce !== nonce) return null;
  if (!names(data.missing) || !names(data.page)) return null;
  if (typeof data.classId !== 'string' || data.classId.length > 64
    || typeof data.className !== 'string' || data.className.length > 160) return null;
  return data;
}

/** The gradebook's spelling, written the way Lulia's own list writes a name: "Rivers, Jae'lyn" becomes
 * "Jae'lyn Rivers" beside Lulia's "Jay'lyn Rivers", and stays "Rivers, Jae'lyn" where Lulia's list has
 * "Rivers, Jay'lyn". Null for anything Lulia would not keep as a name (too long, or more than letters). */
export function officialName(school, lulia) {
  const clean = String(school || '').normalize('NFC').replace(/\s+/g, ' ').trim();
  if (!clean || clean.length > 80 || !/^[\p{L}\p{M} .,'’-]+$/u.test(clean)) return null;
  const halves = clean.split(',').map((half) => half.trim());
  if (halves.length > 2 || halves.some((half) => !half)) return null;
  return halves.length === 2 && !String(lulia || '').includes(',') ? `${halves[1]} ${halves[0]}` : clean;
}

/** What to ask the teacher. ``students`` is the class list, ``missing`` the names Lulia copied that the page did not
 * have, ``page`` every student name on the page.
 *
 * A page name that is exactly a student of the class is that student, so it is nobody's second spelling. Every
 * student who is not on the page under their own name is weighed, not only the missing ones (one with no score was
 * never copied, and may be the one the page spells another way): a page name nearly two students' is never offered.
 * ``questions`` are the pairs to ask about; ``unplaced`` the missing students with no such name on the page;
 * ``unknown`` copied names that are no one student of this class (a copy from another class). */
export function spellingQuestions(students, missing, page) {
  const byKey = new Map();
  for (const s of students) {
    const key = fillKey(s.display_name);
    if (key) byKey.set(key, byKey.has(key) ? null : s);
  }
  const mine = [];
  const unknown = [];
  for (const name of missing) {
    const student = byKey.get(fillKey(name));
    if (student && !mine.includes(student)) mine.push(student);
    if (!student) unknown.push(name);
  }
  const onPage = new Set(page.map(fillKey));
  const free = [...new Map(page.filter((n) => fillKey(n) && !byKey.has(fillKey(n))).map((n) => [fillKey(n), n.trim()])).values()];
  const notOnPage = students.filter((s) => fillKey(s.display_name) && !onPage.has(fillKey(s.display_name)));
  const pairs = nearPairs(notOnPage, free, (s) => s.display_name, (n) => n)
    .filter(([s, n]) => mine.includes(s) && officialName(n, s.display_name));
  const asked = new Set(pairs.map(([s]) => s));
  return {
    questions: pairs.map(([s, n]) => ({ student_id: s.student_id, name: s.display_name, school: n,
      official: officialName(n, s.display_name) })),
    unplaced: mine.filter((s) => !asked.has(s)).map((s) => s.display_name),
    unknown,
  };
}

/** What Save sends to the class list route: the whole list as it is, with each agreed student under the gradebook's
 * spelling and their own id, so papers, marks and scan codes stay theirs (tools/class_list.py, ``keeps_ids``). Null
 * when a student asked about is no longer on the list. */
export function spellingPayload(students, agreed) {
  const official = new Map(agreed.map((q) => [q.student_id, q.official]));
  const rows = students.map(toRow).map((row) => (official.has(row.student_id)
    ? { ...row, display_name: official.get(row.student_id), who: 'same' } : row));
  if (rows.filter((row) => official.has(row.student_id)).length !== official.size) return null;
  return savePayload(rows);
}

/** What the bookmark is told to fill: the name Lulia copied beside the name on the page, never a score. */
export const fillMessage = (nonce, agreed) => ({ type: FILL_MESSAGE, nonce, pairs: agreed.map((q) => [q.name, q.school]) });
