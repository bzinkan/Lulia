// The rest of a class's year (Phase 164): what the year view says and draws, with no network. Every date comes from the
// server (tools/year_plan.py); this only words and arranges it.

export const UNIT_COLOURS = ['#4E8C96', '#6BA08A', '#C99A2E', '#8B6BA8', '#5B7FB0', '#7C9A3E', '#A0607A', '#8A7355'];

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

function parts(iso) {
  const [y, m, d] = String(iso).split('-').map(Number);
  return { y, m, d, weekday: new Date(Date.UTC(y, m - 1, d)).getUTCDay() };
}

export function shortDate(iso) {
  if (!iso) return '';
  const { m, d } = parts(iso);
  return `${MONTHS[m - 1]} ${d}`;
}

export function weekdayDate(iso) {
  if (!iso) return '';
  const { weekday } = parts(iso);
  return `${WEEKDAYS[weekday]} ${shortDate(iso)}`;
}

export function spanText(from, to) {
  if (!from) return '';
  if (!to || from === to) return shortDate(from);
  const a = parts(from);
  const b = parts(to);
  return a.m === b.m && a.y === b.y ? `${shortDate(from)} – ${b.d}` : `${shortDate(from)} – ${shortDate(to)}`;
}

export function daysText(n) {
  return `${n} ${n === 1 ? 'day' : 'days'}`;
}

/** Today as the teacher's computer has it, for the server to take within a day of its own. */
export function localToday(now = new Date()) {
  const pad = value => String(value).padStart(2, '0');
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

/** A colour for each unit, in the order the year lists them. */
export function colourOf(units) {
  const out = {};
  (units || []).forEach((unit, index) => { out[unit.id] = UNIT_COLOURS[index % UNIT_COLOURS.length]; });
  return out;
}

/** How much longer than planned the units written so far run, the longest first. */
export function longerThanPlanned(units) {
  return (units || [])
    .filter(unit => unit.written && unit.planned_days && unit.days > unit.planned_days)
    .map(unit => ({ name: unit.name, days: unit.days - unit.planned_days }))
    .sort((a, b) => b.days - a.days);
}

/** The line at the top: on track, behind, or past the finish by the teacher's choice. */
export function fitLine(year) {
  const fit = year?.fit;
  if (!fit) return null;
  const finish = year.settings?.finish;
  if (finish && finish < year.today) {
    return { tone: 'quiet', text: `Your test date is behind you. The rest of the year runs to ${shortDate(year.settings.last_day)}.` };
  }
  if (fit.over > 0) {
    const reviewEnd = year.review?.to;
    if (fit.late_ok) {
      return { tone: 'quiet', text: `The review runs to ${shortDate(reviewEnd)}, ${daysText(fit.over).replace('day', 'school day')} past ${shortDate(finish)}. You chose this.` };
    }
    const longer = longerThanPlanned(year.units)[0];
    const why = longer ? `${longer.name} runs ${daysText(longer.days)} longer than planned. ` : '';
    const end = reviewEnd ? `The review would end ${shortDate(reviewEnd)}, after your finish date of ${shortDate(finish)}.`
      : `The units run past your finish date of ${shortDate(finish)}.`;
    return { tone: 'ask', lead: `Behind by ${daysText(fit.over)}.`, text: `${why}${end}` };
  }
  const spare = fit.spare ? `, so ${daysText(fit.spare)} to spare` : ', with none to spare';
  const from = fit.from ? ` from ${shortDate(fit.from)} to ${shortDate(finish)}` : ` before ${shortDate(finish)}`;
  return { tone: 'ok', lead: 'On track.', text: `${fit.planned} days planned for the ${fit.to_finish} school days${from}${spare}.` };
}

/** The words on a fix's button. */
export function fixLabel(fix, year) {
  if (fix.kind === 'unit') return `Take ${daysText(fix.from - fix.to)} from ${fix.name} (${fix.from} → ${fix.to})`;
  if (fix.kind === 'review') return `Shorten the review to ${daysText(fix.to)}`;
  return `Let it run past ${shortDate(year?.settings?.finish)}`;
}

/** The units not written yet, as the server takes them back: in order, with their days and side of the test. */
export function waitingUnits(year) {
  return (year?.units || []).filter(unit => !unit.written)
    .map(unit => ({ key: unit.key, days: unit.days, after_test: unit.after_test, review: Boolean(unit.review_of) }));
}

/** The fewest and most days a unit not written yet may have: a review of a unit taught earlier may be short. */
export function unitDayRange(unit) {
  return unit?.review || unit?.review_of ? { min: 1, max: 10 } : { min: 3, max: 60 };
}

/** One more or one fewer day for a unit not written yet. */
export function stepUnit(units, key, step) {
  return units.map(unit => {
    if (unit.key !== key) return unit;
    const { min, max } = unitDayRange(unit);
    return { ...unit, days: Math.max(min, Math.min(max, unit.days + step)) };
  });
}

/**
 * Where a review of the unit `key` can wait in the year (Phase 166): after any other unit still to come before the
 * test, or after the test. It starts after the last of them, so the review comes late in the year.
 */
export function reviewPlaces(units, key, hasTest = true) {
  const before = (units || []).filter(unit => !unit.written && !unit.after_test && unit.key !== key);
  const options = before.map(unit => ({ id: `after:${unit.key}`, label: `After ${unit.name}` }));
  if (!options.length) options.push({ id: 'next', label: 'Next' });
  if (hasTest) options.push({ id: 'after_test', label: 'After the test' });
  const last = before.length ? `after:${before[before.length - 1].key}` : 'next';
  return { options, initial: last };
}

/** What Already taught will do to a unit, said before the teacher presses it. */
export function taughtText(unit) {
  const n = (unit?.codes || []).length;
  const marks = n ? `Its ${n === 1 ? 'standard is' : `${n} standards are`} marked taught, and it` : 'It';
  return `${marks} leaves the units still to come, so the units after it move up.`;
}

/** Names said as a list: "A", "A and B", "A, B and C". */
export function namesText(names) {
  const list = (names || []).filter(Boolean);
  if (list.length <= 1) return list[0] || '';
  return `${list.slice(0, -1).join(', ')} and ${list[list.length - 1]}`;
}

/** Teach it now, or Teach it next when the class is in the middle of another unit (Phase 168). */
export function teachLabel(unit) {
  return unit?.teach?.after ? 'Teach it next' : 'Teach it now';
}

/** What Teach it now will do to the year, said before the teacher presses it. */
export function teachText(unit) {
  const teach = unit?.teach || {};
  const passes = teach.passes || [];
  const ahead = [...passes, ...(teach.waiting || [])];
  const out = [];
  if (teach.after) out.push(`It comes right after ${teach.after}, which the class is on now.`);
  if (ahead.length) out.push(`It goes ahead of ${namesText(ahead)}.`);
  if (passes.length) out.push(`${namesText(passes)} ${passes.length === 1 ? 'keeps its' : 'keep their'} lessons and ${passes.length === 1 ? 'follows' : 'follow'} it.`);
  return out.join(' ');
}

/** What Lulia writes lessons for when a unit taught now has no lessons of the teacher's. */
export function teachLeftText(unit) {
  const teach = unit?.teach || {};
  const left = teach.left || [];
  const taught = teach.taught || [];
  if (!taught.length) return 'Lulia writes its lessons.';
  return `${namesText(taught)} ${taught.length === 1 ? 'is' : 'are'} marked taught, so Lulia writes lessons for ${namesText(left)} only.`;
}

/** A unit moved up or down among the units on its side of the test. */
export function moveUnit(units, key, direction) {
  const at = units.findIndex(unit => unit.key === key);
  if (at < 0) return units;
  const side = units[at].after_test;
  let other = at + direction;
  while (other >= 0 && other < units.length && units[other].after_test !== side) other += direction;
  if (other < 0 || other >= units.length) return units;
  const out = units.slice();
  [out[at], out[other]] = [out[other], out[at]];
  return out;
}

/** The weeks of the strip, each with its five weekdays and the month it starts, when a new month begins. */
export function stripWeeks(cells) {
  const weeks = [];
  let lastMonth = null;
  for (let i = 0; i < (cells || []).length; i += 5) {
    const days = cells.slice(i, i + 5);
    const friday = parts(days[days.length - 1].date);
    const month = friday.m !== lastMonth ? MONTHS[friday.m - 1] : '';
    lastMonth = friday.m;
    weeks.push({ monday: days[0].date, month, days });
  }
  return weeks;
}

/** What a unit's row says under its name. */
export function unitStatus(unit) {
  if (unit.written) {
    if (unit.state === 'now') {
      const index = unit.lessons.findIndex(lesson => lesson.state === 'now');
      if (index >= 0) return `You are here: lesson ${index + 1} of ${unit.lessons.length}, ${unit.lessons[index].title}`;
      return 'You are here';
    }
    if (unit.state === 'taught') return 'Taught';
    const longer = unit.planned_days && unit.days !== unit.planned_days
      ? ` · ${daysText(Math.abs(unit.days - unit.planned_days))} ${unit.days > unit.planned_days ? 'longer' : 'shorter'} than planned` : '';
    const n = unit.lessons.length;
    return `${n} ${n === 1 ? 'lesson' : 'lessons'} written${longer}`;
  }
  if (unit.beyond) return 'Past the last day of school';
  if (unit.review_of) {
    return `A review of ${unit.review_of}, taught earlier. ${unit.state === 'next' ? 'Its lessons are written when Next Week reaches it, or now.' : 'Lulia writes its lessons when its turn comes.'}`;
  }
  const mine = (unit.lessons || []).length;
  if (unit.mine && mine) {
    const what = unit.from_hmh ? `${mine} HMH ${mine === 1 ? 'lesson' : 'lessons'}` : `Your ${mine} ${mine === 1 ? 'lesson' : 'lessons'}`;
    return `${what}. ${mine === 1 ? 'It joins' : 'They join'} your plan when this unit comes up.`;
  }
  if (unit.state === 'next') return 'Its lessons are written when Next Week reaches it, or now.';
  return 'Its lessons come later.';
}

/** The days off between today and the last day, as a count and their names. */
export function daysOffSummary(daysOff, lastDay) {
  const kept = (daysOff || []).filter(day => !lastDay || day.date <= lastDay);
  const names = [...new Set(kept.map(day => day.label))];
  return { count: kept.length, names };
}

/** What a week on Next Week can say about the unit whose lessons it needs written first. */
export function dueLine(due) {
  if (!due) return '';
  return `This week reaches ${due.name}, the next unit of your year plan. Lulia writes its lessons first (about ${daysText(due.days)}).`;
}
