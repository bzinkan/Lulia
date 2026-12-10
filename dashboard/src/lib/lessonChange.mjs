// Changing one day's lesson in a week that is already built (Phase 197). The change itself is the server's: these
// decide when the page offers it, which day a link names, and the words the pack box starts with.

const DAYS = { mon: 'Monday', tue: 'Tuesday', wed: 'Wednesday', thu: 'Thursday', fri: 'Friday' };
const READY = ['complete', 'partial', 'failed'];
const BUILT = ['approved', 'generating', ...READY];

const keyOf = (day) => String((day && typeof day === 'object' ? day.day : day) || '').trim().toLowerCase().slice(0, 3);

/** Whether a lesson of this pack can be changed now: the week is built, it has sheets, and none is still being made. */
export function canChangeLesson(pack, sheets) {
  return Boolean(pack) && READY.includes(pack.status) && (sheets || []).length > 0;
}

/** The words the pack box starts with for a day: "On Wednesday, ". The teacher finishes the sentence. */
export function lessonDraft(day) {
  const name = DAYS[keyOf(day)];
  return name ? `On ${name}, ` : '';
}

/** The day a link asks to change ("?change=wed", from the Calendar), when this week has a lesson on it. */
export function askedDay(param, days) {
  const key = keyOf(param);
  return DAYS[key] && (days || []).some(day => keyOf(day) === key) ? key : null;
}

/** The Calendar's link for changing a lesson: its own week on Next Week, with the day named. Null for a lesson that
 *  is not from a built week, or a date that is not a school day. */
export function changeHref(date, lesson) {
  const day = new Date(`${String(date || '').slice(0, 10)}T00:00:00`);
  const key = Number.isNaN(day.getTime()) ? null : [null, 'mon', 'tue', 'wed', 'thu', 'fri', null][day.getDay()];
  if (!key || !lesson?.plan_id || !BUILT.includes(lesson.plan_status)) return null;
  const monday = new Date(day);
  monday.setDate(day.getDate() - (day.getDay() - 1));
  const two = n => String(n).padStart(2, '0');
  const week = `${monday.getFullYear()}-${two(monday.getMonth() + 1)}-${two(monday.getDate())}`;
  return `/next-week?${new URLSearchParams({ week, plan: lesson.plan_id, change: key })}`;
}
