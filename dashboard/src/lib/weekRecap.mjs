// How did this week go (Phase 131). `recap` is GET /next-week/recap: the week before the one being planned, its lessons
// with the teacher's answers, and the lessons those answers move. Dates are plain YYYY-MM-DD.

export const MAX_MORE_DAYS = 5;

function local(date) {
  const [y, m, d] = date.split('-').map(Number);
  return new Date(y, m - 1, d);
}

/** "Thu, Dec 3". */
export function dayLabel(date) {
  return local(date).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' });
}

/** "Mon, Dec 7", "Thu, Dec 3 and Fri, Dec 4", "Mon, Dec 7 to Wed, Dec 9". */
export function dayList(dates) {
  const days = (dates || []).map(dayLabel);
  if (days.length < 3) return days.join(' and ');
  return `${days[0]} to ${days[days.length - 1]}`;
}

/** What the card asks. `today` and `planned` are the day it is and the Monday being planned. */
export function recapTitle(weekStart, planned, today, over) {
  const lastWeek = local(planned);
  lastWeek.setDate(lastWeek.getDate() - 7);
  if (local(weekStart).getTime() !== lastWeek.getTime()) {
    return `How did the week of ${local(weekStart).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })} go?`;
  }
  if (today >= planned) return 'How did last week go?';
  return over ? 'How did this week go?' : 'How is this week going?';
}

/** The answers a lesson offers. One with days still to come is on track, or finished early. `today` is given while the
 * week is under way: a lesson whose last day is not over is on track too. */
export function outcomeChoices(lesson, today = null) {
  const going = lesson.later > 0 || (today !== null && (lesson.days || []).some(day => day >= today));
  return [
    { id: 'done', label: going ? 'On track' : 'Finished' },
    { id: 'more', label: 'Needs another day' },
    { id: 'not_taught', label: "Didn't get to it" },
    { id: 'drop', label: lesson.later > 0 ? 'Finished early' : 'Leave it out' },
  ];
}

export function answersOf(lessons) {
  return lessons.map(lesson => ({ lesson_id: lesson.lesson_id, outcome: lesson.outcome,
    ...(lesson.outcome === 'more' ? { days: lesson.more_days || 1 } : {}) }));
}

/** Lessons that still need class time. */
export function unfinished(lessons) {
  return lessons.filter(lesson => lesson.outcome === 'more' || lesson.outcome === 'not_taught');
}

export function allAsPlanned(lessons) {
  return lessons.every(lesson => lesson.outcome === 'done');
}

/** "Exit ticket, Fri: 71% on 20 papers, 2 to approve". */
export function resultText(row) {
  const when = local(row.date).toLocaleDateString('en-US', { weekday: 'short' });
  const papers = `${row.papers} paper${row.papers === 1 ? '' : 's'}`;
  const parts = [];
  if (row.papers > 0) parts.push(row.average === null || row.average === undefined ? papers : `${row.average}% on ${papers}`);
  if (row.waiting > 0) parts.push(`${row.waiting} to approve`);
  return `${row.label}, ${when}: ${parts.join(', ')}`;
}

/** One moved lesson: "Add mixed numbers: Tue, Dec 8 and Wed, Dec 9". A lesson left with no day says so. */
export function moveText(move) {
  return `${move.title}: ${move.to.length ? dayList(move.to) : 'no day now'}`;
}

/** The answered card in one line. `over` is false while the week is under way. */
export function recapSummary(recap, over = true) {
  const lessons = recap.lessons || [];
  const open = unfinished(lessons);
  const out = lessons.filter(lesson => lesson.outcome === 'drop' && !(lesson.later > 0));
  if (!open.length && !out.length) return allAsPlanned(lessons) ? (over ? 'Everything went as planned.' : 'Everything is on track.') : 'Your answers are saved.';
  const parts = open.map(lesson => {
    const move = (recap.moves || []).find(item => item.lesson_id === lesson.lesson_id);
    const where = recap.move_later && move?.to?.length ? ` on ${dayList(move.to)}` : '';
    if (!recap.move_later) return `${lesson.title} isn't finished, and you are fitting it in`;
    return lesson.outcome === 'more' ? `${lesson.title} gets ${lesson.more_days > 1 ? `${lesson.more_days} more days` : 'another day'}${where}`
      : `${lesson.title} is${where || ' next'}`;
  });
  parts.push(...out.map(lesson => `${lesson.title} is left out`));
  const others = recap.move_later ? (recap.moves || []).filter(move => !open.some(lesson => lesson.lesson_id === move.lesson_id) && move.to.length).length : 0;
  return `${parts.join('. ')}.${others ? ` ${others} later lesson${others === 1 ? '' : 's'} moved back.` : ''}`;
}

/** Each planned day's place in its lesson: the lesson's days before this week and the ones chosen in it, the way the
 * server counts them. `extra` is a day past what the lesson was planned for. */
export function dayNumbers(slots, lessonsById) {
  const count = new Map();
  for (const slot of slots) if (slot.lesson_id) count.set(slot.lesson_id, (count.get(slot.lesson_id) || 0) + 1);
  const reached = new Map();
  const out = {};
  for (const slot of [...slots].sort((a, b) => (a.date < b.date ? -1 : 1))) {
    const lesson = lessonsById.get(slot.lesson_id);
    if (!lesson) continue;
    const before = lesson.days_before ?? lesson.periods_taught ?? 0;
    const number = (reached.get(lesson.id) ?? before) + 1;
    reached.set(lesson.id, number);
    const planned = lesson.base_periods ?? lesson.periods ?? 1;
    out[slot.date] = { number, total: Math.max(lesson.periods ?? 1, before + count.get(lesson.id)), extra: number > planned };
  }
  return out;
}

/** The lesson each day of a week was planned with, for its choices to show again when it reopens. */
export function plannedLessons(plan) {
  const days = (plan?.focus || plan?.plan_data?.focus)?.pacing_days;
  if (!days || plan.before_recap) return {};
  return Object.fromEntries(Object.values(days).filter(day => day?.date && day.lesson_id).map(day => [day.date, day.lesson_id]));
}

/** The lesson chosen for each school day: the teacher's change, else the plan's, else the calendar's. */
export function weekSlots(pacing, dayCount, choices, plan) {
  const planned = plannedLessons(plan);
  const known = new Set((pacing?.lessons || []).map(lesson => lesson.id));
  return (pacing?.days || []).slice(0, dayCount).map(slot => ({
    date: slot.date,
    lesson_id: Object.hasOwn(choices, slot.date) ? choices[slot.date]
      : known.has(planned[slot.date]) ? planned[slot.date] : slot.lesson_id,
  }));
}
