// Starting a built week over (Phase 111). `built` is GET /next-week/built-week: each day with its lesson,
// the sheets that would go and the ones the teacher used, which stay. Dates are plain YYYY-MM-DD.

const NAMES = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
const DAY_KEYS = ['mon', 'tue', 'wed', 'thu', 'fri'];

function local(date) {
  const [y, m, d] = date.split('-').map(Number);
  return new Date(y, m - 1, d);
}
function plain(d) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

/** Monday to Friday of the week that starts on `weekDate`. */
export function weekDates(weekDate) {
  return [0, 1, 2, 3, 4].map((add) => { const d = local(weekDate); d.setDate(d.getDate() + add); return plain(d); });
}

/** The first day to offer: today when the week is under way, so the days already taught stay. */
export function firstDay(weekDate, today) {
  return weekDates(weekDate).includes(today) ? today : weekDate;
}

/** `first` when it is a weekday of the week that starts on `weekDate`, else that Monday. */
export function dayInWeek(weekDate, first) {
  return weekDates(weekDate).includes(first) ? first : weekDate;
}

/** The days a week plans from its first day (Phase 138). `dates` are the week's school days; `count` is how many
 * the teacher asked for. `span` counts from the week's first school day to the last day planned: the days before
 * the first one are sent too, so a lesson that began on them keeps its day number, and the server drops them. */
export function daysFrom(dates, first, count) {
  const sorted = [...dates].sort();
  const before = sorted.filter((date) => date < first).length;
  const available = sorted.length - before;
  const n = Math.max(0, Math.min(count, available));
  return { available, count: n, span: before + n, days: sorted.slice(before, before + n) };
}

/** The weekdays a week started over from `from` leaves alone. */
export function weekdaysBefore(weekDate, from) {
  return weekDates(weekDate).filter((date) => date < from);
}

/** "Monday", "Monday and Tuesday", "Monday, Tuesday and Wednesday". */
export function dayNames(dates) {
  const names = dates.map((date) => NAMES[local(date).getDay()]);
  return names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`;
}

/** Days already built before `from`, which starting over leaves alone. */
export function daysBefore(built, from) {
  return (built?.days || []).filter((day) => day.date < from).map((day) => day.date);
}

/** What a new week that begins on `from` takes the place of, or null when that is nothing. */
export function replacing(built, from) {
  const days = (built?.days || []).filter((day) => day.date >= from);
  if (!days.length) return null;
  return {
    lessons: days.filter((day) => day.lesson).length,
    sheets: days.reduce((sum, day) => sum + day.remove.length, 0),
    keep: days.flatMap((day) => day.keep),
  };
}

/** The first day a preview replaces: the day the teacher chose, else the preview's own first day. */
export function planStart(plan, days, weekDate) {
  if (plan?.replace_from) return plan.replace_from;
  const week = weekDates(weekDate);
  const dates = (days || []).map((day) => {
    const at = DAY_KEYS.indexOf(String(day.day || '').trim().toLowerCase().slice(0, 3));
    return at >= 0 ? week[at] : String(day.date || '').slice(0, 10);
  }).filter(Boolean).sort();
  return dates[0] || weekDate;
}

function some(n, word) { return `${n} ${word}${n === 1 ? '' : 's'}`; }

/** "5 lessons and 11 sheets" */
export function replacedText({ lessons, sheets }) {
  return [lessons ? some(lessons, 'lesson') : '', sheets ? some(sheets, 'sheet') : ''].filter(Boolean).join(' and ') || 'nothing yet';
}
