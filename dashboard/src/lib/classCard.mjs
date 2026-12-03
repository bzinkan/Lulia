// What a class card says (Phase 156): where the class is this week and how its last graded sheet went.

const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

/** "22 students", or that the class has no list yet. */
export function studentsWord(count) {
  if (!count) return 'No class list yet';
  return `${count} ${count === 1 ? 'student' : 'students'}`;
}

/** The week's lesson as { label, text }: today's, else the next one this week, else the last one taught, with its day. */
export function lessonLine(lesson) {
  if (!lesson) return { label: 'This week', text: 'No lessons planned yet', none: true };
  if (lesson.when === 'today') return { label: 'Today', text: lesson.title };
  const day = WEEKDAYS[new Date(`${lesson.date}T00:00:00`).getDay()];
  // "Tuesday" alone on a Thursday could be either week's: say whether it is ahead or behind
  return { label: lesson.when === 'next' ? 'Next lesson' : 'Last lesson', text: `${day} · ${lesson.title}` };
}

/** The last graded sheet as { label, title, result, under }, or null while nothing is approved. */
export function gradedLine(last) {
  if (!last) return null;
  const day = new Date(last.approved_at).toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
  const percent = `${Math.round(last.average)}%`;
  return {
    label: `Graded ${day}`,
    title: last.title,
    // one paper has a score, not an average
    result: last.papers === 1 ? `${percent} on 1 paper` : `Average ${percent} on ${last.papers} papers`,
    under: last.under > 0 ? `${last.under} under 70%` : null,
  };
}

/** A class with nothing in it yet gets one plain line instead of empty facts. */
export function nothingYet(c) {
  return !c.lesson && !c.last_graded && !c.materials && !c.waiting;
}
