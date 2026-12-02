// The sheets a class can print, sorted for a teacher looking for one (Phase 135). Plain functions over
// GET /class-folders/{id}/printable, so the picker and its tests read the same rules.

const DAY_MS = 86400000;
const WEEKDAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
  'November', 'December'];

function parse(iso) {
  const [y, m, d] = String(iso).split('-').map(Number);
  return new Date(Date.UTC(y, m - 1, d));
}

/** "Tue Dec 2" for 2026-12-02. */
export function dayWords(iso) {
  if (!iso) return '';
  const d = parse(iso);
  return `${WEEKDAYS[d.getUTCDay()].slice(0, 3)} ${MONTHS[d.getUTCMonth()].slice(0, 3)} ${d.getUTCDate()}`;
}

function monday(iso) {
  const d = parse(iso);
  return new Date(d.getTime() - ((d.getUTCDay() + 6) % 7) * DAY_MS);
}

/** A local date as 2026-12-02. */
export function localDay(now = new Date()) {
  const pad = (n) => String(n).padStart(2, '0');
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

/** What has happened to one sheet in this class, in a few words. */
export function sheetStatus(sheet, roster) {
  if (sheet.papers) {
    const of = roster ? ` of ${roster}` : '';
    if (sheet.approved && sheet.approved === sheet.papers) return `${sheet.approved}${of} approved`;
    return `${sheet.papers}${of} scanned${sheet.approved ? `, ${sheet.approved} approved` : ''}`;
  }
  if (sheet.printed_at) return `printed ${dayWords(sheet.printed_at)}`;
  return 'not printed yet';
}

/** The line under a lesson's title: its day, then what has happened to its sheets. */
export function lessonLine(lesson, roster) {
  const when = lesson.day ? `For ${dayWords(lesson.day)}` : `Made ${dayWords(lesson.made)} · not on the calendar`;
  const sheets = lesson.sheets || [];
  const said = sheets.map((s) => sheetStatus(s, roster));
  if (sheets.length < 2) return `${when} · ${said[0] || 'nothing to print'}`;
  if (new Set(said).size === 1) return `${when} · ${said[0]}, ${sheets.length === 2 ? 'both' : 'all'}`;
  return `${when} · ${sheets.map((s, i) => `${chipLabel(s, lesson)}: ${said[i]}`).join(' · ')}`;
}

/** The chip for one sheet: its kind, and a count when there are two of a kind for one lesson. */
export function chipLabel(sheet, lesson) {
  const same = (lesson.sheets || []).filter((s) => s.kind === sheet.kind);
  if (same.length < 2) return sheet.label;
  return `${sheet.label} ${same.indexOf(sheet) + 1}`;
}

/** Whether a lesson matches what the teacher typed: words of the title, a kind, a day, or "not printed". */
export function matches(lesson, query) {
  const words = String(query || '').toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return true;
  const day = lesson.day ? parse(lesson.day) : null;
  const text = [
    lesson.title,
    ...(lesson.sheets || []).flatMap((s) => [s.label, s.title, sheetStatus(s, 0)]),
    day ? `${WEEKDAYS[day.getUTCDay()]} ${MONTHS[day.getUTCMonth()]} ${day.getUTCDate()} ${day.getUTCMonth() + 1}/${day.getUTCDate()}` : '',
  ].join(' ').toLowerCase();
  return words.every((w) => text.includes(w));
}

/**
 * Lessons in sections: This week (Monday to Sunday, in day order), Coming up, Earlier (newest first) and
 * Not on the calendar (newest made first). Empty sections are left out.
 */
export function sections(lessons, today) {
  const start = monday(today).getTime();
  const end = start + 7 * DAY_MS;
  const out = { week: [], ahead: [], past: [], undated: [] };
  for (const lesson of lessons || []) {
    if (!lesson.day) { out.undated.push(lesson); continue; }
    const t = parse(lesson.day).getTime();
    (t < start ? out.past : t >= end ? out.ahead : out.week).push(lesson);
  }
  const byDay = (a, b) => (a.day < b.day ? -1 : a.day > b.day ? 1 : 0);
  out.week.sort(byDay);
  out.ahead.sort(byDay);
  out.past.sort((a, b) => byDay(b, a));
  out.undated.sort((a, b) => ((a.made || '') < (b.made || '') ? 1 : -1));
  return [
    ['This week', out.week], ['Coming up', out.ahead], ['Earlier', out.past], ['Not on the calendar', out.undated],
  ].filter(([, list]) => list.length).map(([title, list]) => ({ title, lessons: list }));
}
