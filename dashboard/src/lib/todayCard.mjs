// Create's Today card (Phase 140): the class's lesson on the teacher's first day still to plan, else the next school day
// that has one (GET /api/v1/create/today). Plain functions, so the page and the tests share them. Days are local.
import { addDays, iso } from './schoolWeek.mjs';

const SOURCES = {
  plan: 'From your Next Week plan',
  calendar: 'From your calendar',
  hmh: 'From your HMH lessons',
  pacing: 'From your pacing guide',
};

function localDay(value) {
  const [, y, m, d] = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value || '') || [];
  return y ? new Date(Number(y), Number(m) - 1, Number(d)) : null;
}

/** What the card says about a lesson, or null when there is none to show. */
export function todayCard(lesson, className, now = new Date()) {
  const day = localDay(lesson?.date);
  if (!day || !lesson.title) return null;
  const today = lesson.date === iso(now);
  const when = today ? 'Today' : lesson.date === iso(addDays(now, 1)) ? 'Tomorrow' : 'Coming up';
  const weekday = day.toLocaleDateString('en-US', { weekday: 'long' });
  const dayName = today ? 'today' : weekday;
  return {
    heading: `${when}${className ? ` in ${className}` : ''} · ${day.toLocaleDateString('en-US', { weekday: 'long', month: 'short', day: 'numeric' })}`,
    button: `Use ${dayName}’s lesson`,
    dayName,
    source: SOURCES[lesson.source] || SOURCES.plan,
    standards: (lesson.standards || []).slice(0, 4),
  };
}

/** The turn for the topic box once a day's lesson was put in it: only while its words are the lesson's own. */
export function dayTurn(using, text) {
  return using && text.trim() === using.title ? { action: 'from_day', day: using.date } : null;
}
