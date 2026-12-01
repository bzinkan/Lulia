// Which HMH lesson a calendar day is (Phase 115): what the review shows and what it saves. Lulia suggests; nothing is put
// on a day until the teacher presses Use these (tools/textbook_match.py).

const short = new Intl.DateTimeFormat('en-US', { weekday: 'short', month: 'short', day: 'numeric', timeZone: 'UTC' });
const say = (iso) => short.format(new Date(`${iso}T00:00:00Z`));

/** "Tue, Dec 1", or "Tue, Dec 1 – Wed, Dec 2 · 2 days". */
export function datesLabel(dates, days = 1) {
  const list = dates || [];
  if (!list.length) return '';
  const last = list[list.length - 1];
  return list.length > 1 || days > 1 ? `${say(list[0])}${last !== list[0] ? ` – ${say(last)}` : ''} · ${Math.max(list.length, days)} days` : say(list[0]);
}

/** The lessons the teacher still has to look at: a suggestion, or nothing found yet. */
export const toReview = (matches) => (matches?.lessons || []).filter((l) => l.source === 'suggested' || l.source === null);

/** The lessons that have their answer, for changing one later. */
export const settled = (matches) => (matches?.lessons || []).filter((l) => l.source && l.source !== 'suggested');

/** HMH's lessons under their modules or units, for a list to choose from. */
export function byUnit(hmh) {
  const groups = [];
  for (const lesson of hmh || []) {
    const name = [lesson.unit_label, lesson.unit_name].filter(Boolean).join(': ') || 'Lessons';
    let group = groups.find((g) => g.name === name);
    if (!group) { group = { name, lessons: [] }; groups.push(group); }
    group.lessons.push(lesson);
  }
  return groups;
}

/** Choices made in the review and not saved with Use these yet, kept in this tab for their class, so opening another
 * class and coming back does not lose them. They are lesson ids and HMH keys only. */
const picksKey = (classId) => `lulia.hmh.picks.${classId}`;

export function readPicks(storage, classId) {
  try {
    const kept = JSON.parse(storage.getItem(picksKey(classId)) || '{}');
    if (!kept || typeof kept !== 'object' || Array.isArray(kept)) return {};
    return Object.fromEntries(Object.entries(kept).filter(([, keys]) => Array.isArray(keys) && keys.every((k) => typeof k === 'string')));
  } catch { return {}; }
}

export function keepPicks(storage, classId, changed) {
  try {
    if (Object.keys(changed).length) storage.setItem(picksKey(classId), JSON.stringify(changed));
    else storage.removeItem(picksKey(classId));
  } catch { /* private mode */ }
}

/** The kept choices that still mean something: the lesson is still open, and the book still has every lesson chosen. */
export function livePicks(matches, changed) {
  const open = new Set(toReview(matches).map((l) => l.lesson_id));
  const known = new Set((matches?.hmh || []).map((h) => h.key));
  return Object.fromEntries(Object.entries(changed).filter(([id, keys]) => open.has(id) && keys.every((k) => known.has(k))));
}

/** What one HMH lesson is called in the review: "Module 6 · Lesson 2: Represent Addition… (pp. 133–136)". */
export function hmhName(lesson) {
  if (!lesson) return '';
  const place = [lesson.unit_label, lesson.lesson_label].filter(Boolean).join(' · ');
  return `${place ? `${place}: ` : ''}${lesson.title}${lesson.book_pages ? ` (pp. ${lesson.book_pages})` : ''}`;
}

/** What Use these saves: every suggestion as it stands now, and every row the teacher changed. "Lulia found none" is not
 * the teacher's answer, so a row with nothing on it stays open until they say HMH has none. */
export function choicesToSave(matches, changed) {
  return toReview(matches)
    .filter((l) => changed[l.lesson_id] !== undefined || (l.source === 'suggested' && l.keys.length))
    .map((l) => ({ lesson_id: l.lesson_id, keys: changed[l.lesson_id] ?? l.keys }));
}

/** The rows with nothing on them yet: what "None of HMH's for the other 2" marks. */
export const blanks = (matches, changed) => toReview(matches)
  .filter((l) => changed[l.lesson_id] === undefined && !(l.source === 'suggested' && l.keys.length));

/** The HMH lessons of one day of a lesson that takes several days, the same split the server uses (parts_for_day). */
export function partsForDay(parts, period, periods) {
  const list = parts || [];
  const count = list.length;
  const days = Math.max(1, periods || 1);
  const day = Math.min(Math.max(1, period || 1), days) - 1;
  if (count <= 1 || days === 1) return list;
  if (count <= days) return [list[Math.floor((day * count) / days)]];
  return list.slice(Math.floor((day * count) / days), Math.floor(((day + 1) * count) / days));
}

/** The sheets Lulia makes in place of the textbook's, in the order of a lesson (textbook_sheets.ORDER, Phase 127). */
const OWN_ORDER = ['warm_up', 'worksheet', 'reteach', 'challenge', 'fluency', 'exit_ticket'];
const OWN_NAMES = { warm_up: 'warm-up', worksheet: 'worksheet', reteach: 'reteach sheet', challenge: 'challenge sheet',
  fluency: 'fluency sheet', exit_ticket: 'exit ticket' };

export function ownKinds(kinds) {
  return OWN_ORDER.filter((kind) => (kinds || []).includes(kind));
}

/** "a warm-up, a worksheet and an exit ticket". Empty when Lulia makes none. */
export function ownWords(kinds) {
  const names = ownKinds(kinds).map((kind) => `${/^[aeiou]/.test(OWN_NAMES[kind]) ? 'an' : 'a'} ${OWN_NAMES[kind]}`);
  return names.length > 1 ? `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}` : names[0] || '';
}

/** A lesson as one of its days shows it: that day's pages, pieces and link. */
export function lessonOnDay(lesson, period, periods) {
  const parts = lesson?.textbook?.parts;
  const today = partsForDay(parts, period, periods);
  if (!parts || parts.length < 2 || today.length === parts.length) return lesson;
  return { ...lesson, book_pages: today.map((p) => p.book_pages).filter(Boolean).join(', ') || null,
    hmh_pieces: today.flatMap((p) => p.hmh_pieces || []), hmh_own: ownKinds(today.flatMap((p) => p.hmh_own || [])), hmh_url: today.find((p) => p.hmh_url)?.hmh_url || lesson.hmh_url };
}
