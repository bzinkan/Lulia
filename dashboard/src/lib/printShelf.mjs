// What has happened to a class's sheets, in a few words (Phase 135), over GET /class-folders/{id}/printable and the
// lesson cards of the class's Materials (Phase 154, lib/classMaterials.mjs), so both read the same words.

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

/** Whether anything on the shelf has been printed for this class, or has come back from it. */
export function printedAny(lessons) {
  return (lessons || []).some((lesson) => (lesson.sheets || []).some((s) => !!s.printed_at || s.papers > 0));
}
