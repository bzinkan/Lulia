// Planning ahead (Phase 144). `board` is GET /next-week/ahead: the weeks ahead of a class, lesson by lesson and day by
// day, worked out by code from the class's plan, its check-ins and the lengths the teacher gave lessons. Dates are plain
// YYYY-MM-DD.

export const MAX_WEEKS = 4;

// Each lesson keeps one colour across its days. Retro Earth inks, dark enough for white text.
export const LESSON_COLOURS = ['#4E8C96', '#D86C52', '#6BA08A', '#C9973A', '#7A5C99', '#8A6A4F', '#3F6E8C', '#B65A7A'];

export const MATERIAL_CHIPS = {
  warm_up: { letter: 'U', label: 'Warm-up', colour: '#C9973A' },
  teacher_guide: { letter: 'TG', label: 'Teacher guide', colour: '#4E8C96' },
  worksheet: { letter: 'W', label: 'Worksheet', colour: '#6BA08A' },
  student_slides: { letter: 'S', label: 'Student slides', colour: '#7A5C99' },
  exit_ticket: { letter: 'E', label: 'Exit ticket', colour: '#D86C52' },
  quiz_test: { letter: 'Q', label: 'Quiz', colour: '#3F6E8C' },
};

function local(date) {
  const [y, m, d] = date.split('-').map(Number);
  return new Date(y, m - 1, d);
}

/** "Mon Dec 7". */
export function shortDay(date) {
  return local(date).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' }).replace(',', '');
}

/** "Fri, Jan 15". */
export function longDay(date) {
  return local(date).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' });
}

/** "Dec 21 – Jan 1". */
export function dateRange(from, to) {
  const f = local(from).toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
  const t = local(to).toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
  return f === t ? f : `${f} – ${t}`;
}

/** The same colour for a lesson every time, from its id. */
export function lessonColour(id) {
  let hash = 0;
  for (const ch of String(id || '')) hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;
  return LESSON_COLOURS[hash % LESSON_COLOURS.length];
}

/** The chips of a day's sheets, in the order Pack setup makes them. */
export function chipsFor(materials) {
  return (materials || []).filter(kind => MATERIAL_CHIPS[kind]).map(kind => ({ kind, ...MATERIAL_CHIPS[kind] }));
}

/** "20 teaching days · 9 lessons · through Fri, Jan 15." */
export function summaryLine(board) {
  if (!board?.weeks?.length) return '';
  const days = board.teaching_days || 0;
  const lessons = (board.lessons || []).length;
  return `${days} teaching day${days === 1 ? '' : 's'} · ${lessons} lesson${lessons === 1 ? '' : 's'} · through ${longDay(board.through)}.`;
}

/** "Winter break (Dec 21 – Jan 1) is skipped." for the weeks with no school inside the plan. */
export function breaksLine(board) {
  const parts = (board?.breaks || []).map(b => `${b.label || 'No school'} (${dateRange(b.from, b.to)})`);
  if (!parts.length) return '';
  return `${parts.join(' and ')} ${parts.length === 1 ? 'is' : 'are'} skipped.`;
}

/** What a week's chip says. `index` is its place in the plan; `settings` the class's plan-ahead settings. */
export function weekState(week, settings, index) {
  const last = settings?.last;
  if (last && last.week === week.monday && last.status === 'failed' && !['made', 'making'].includes(week.state)) {
    return { text: "Lulia couldn't make this week", tone: 'bad', message: last.message };
  }
  if (week.state === 'made') return { text: 'Pack made', tone: 'good' };
  if (week.state === 'making') return { text: 'Sheets being made now', tone: 'busy' };
  if (week.state === 'failed') return { text: "Some sheets weren't made", tone: 'bad' };
  if (last && last.week === week.monday && last.status === 'started') return { text: 'Lulia is planning this week now', tone: 'busy' };
  if (week.state === 'preview') return { text: 'Preview ready', tone: 'quiet' };
  if (index > 0 && settings?.auto && settings.through && week.monday <= settings.through) {
    return { text: 'Sheets made after the check-in before it', tone: 'quiet' };
  }
  return { text: index === 0 ? 'Not built yet' : 'Lessons only for now', tone: 'quiet' };
}

/** Whether the board is waiting on the job runner, so the page looks again soon. */
export function isWaiting(board) {
  const last = board?.settings?.last;
  if (last?.status === 'started') return true;
  return (board?.weeks || []).some(week => week.state === 'making');
}

/** Whether a cell is the first one of its lesson shown in its week row: it carries the lesson's name. */
export function startsRow(days, index) {
  const cell = days[index];
  if (!cell?.lesson_id) return false;
  for (let i = index - 1; i >= 0; i -= 1) {
    if (days[i].off) continue;
    return days[i].lesson_id !== cell.lesson_id;
  }
  return true;
}

/** Whether a cell is the last one of its lesson on the board: it carries the − / + for the lesson's days. */
export function endsLesson(board, date, lessonId) {
  const lesson = (board?.lessons || []).find(l => l.lesson_id === lessonId);
  const days = lesson?.days || [];
  return Boolean(days.length) && days[days.length - 1].date === date;
}

/** "Day 2 of 3", or "Day 2" when the lesson's length is not known. */
export function dayOf(cell) {
  if (!cell?.number) return '';
  return cell.of ? `Day ${cell.number} of ${cell.of}` : `Day ${cell.number}`;
}

/** "3 days". */
export function daysText(n) {
  return `${n} day${n === 1 ? '' : 's'}`;
}

/** Lulia's suggested lessons, as the teacher has left them: their days against the days there are. */
export function suggestionLine(lessons, schoolDays, missing = []) {
  const total = (lessons || []).reduce((sum, l) => sum + (Number(l.days) || 0), 0);
  const codes = new Set((lessons || []).flatMap(l => l.standards || []));
  let text = `${daysText(total)} for ${codes.size} standard${codes.size === 1 ? '' : 's'}.`;
  if (schoolDays) {
    if (total < schoolDays) text += ` ${daysText(schoolDays - total)} of these weeks ${schoolDays - total === 1 ? 'is' : 'are'} left to plan.`;
    else if (total > schoolDays) text += ` That runs ${daysText(total - schoolDays)} past these weeks; the rest follow on.`;
    else text += ' That fills these weeks.';
  }
  if (missing.length) text += ` Not taught yet: ${missing.join(', ')}.`;
  return text;
}

/** One more or one fewer day for a suggested lesson, 1 to 5. */
export function stepDays(lessons, index, step) {
  return lessons.map((lesson, i) => (i === index ? { ...lesson, days: Math.max(1, Math.min(5, lesson.days + step)) } : lesson));
}
