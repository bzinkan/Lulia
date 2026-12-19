// The Today page (Phase 167): which day its lesson card is about, which sheet to print next, and what each day of
// the week strip says. It reads the same days the Calendar reads (GET /teacher-calendar/days), so the two agree.
import { inLessonOrder } from './materialKinds.mjs';

// Only suggest a prior stack when this class actually has one in its current list.
export function starterQuestions(items = []) {
  const hasStack = items.some(item => item.kind === 'stack' || item.kind === 'missing');
  const first = hasStack ? 'Who is missing from my last stack?'
    : items.length ? 'What needs my attention first?' : 'How do I plan a lesson from one topic?';
  return [first, items.some(item => item.kind === 'tomorrow')
    ? 'Which class needs a sheet for tomorrow?' : 'What do I have planned for tomorrow?'];
}

/** A day marked as no school, a holiday, a break, a PD day or a snow day. A half day is a school day. */
export function isOff(day) {
  return !!day?.school && !day.school.is_school_day;
}

/**
 * The day the card is about: today when it is in the week on screen, else the week's first school day (on a weekend
 * the week on screen is the coming one, so that is Monday).
 */
export function focusDay(days, todayIso) {
  const list = days || [];
  const today = list.find((d) => d.date === todayIso);
  if (today) return { day: today, isToday: true };
  return { day: list.find((d) => !isOff(d)) || list[0] || null, isToday: false };
}

/** No day of the week has a lesson, a planned lesson or anything made: a new class, or a week nobody planned. */
export function weekIsEmpty(days) {
  return (days || []).every((d) => !d.lesson && !d.planned && !(d.materials || []).length);
}

/** The sheet whose Print button is coloured: the first one of the day a student hands in that is not printed yet. */
export function nextToPrint(materials) {
  return inLessonOrder(materials).find((m) => m.printable && !m.printed_at) || null;
}

/**
 * One day of the week strip: the lesson's name and, from today on, what is still to print. Earlier days say nothing
 * about printing: a sheet printed outside Lulia's Print window has no print on record.
 */
export function stripDay(day, todayIso) {
  if (isOff(day)) return { title: 'No school', note: day.school.label || '', off: true };
  const title = day.lesson?.title || day.planned?.title || '';
  const toPrint = (day.materials || []).filter((m) => m.printable && !m.printed_at).length;
  let note = '';
  if (!day.lesson && day.planned) note = 'Planned, not made yet';
  else if (day.date >= todayIso && toPrint) note = `${toPrint} to print`;
  else if (!title && (day.materials || []).length) note = `${day.materials.length} made`;
  return { title, note, off: false };
}

/** "Today's lesson", or "Monday's lesson" when the card is about another day. `weekday` is "Monday". */
export function cardTitle(isToday, weekday) {
  return isToday ? 'Today’s lesson' : `${weekday}’s lesson`;
}
