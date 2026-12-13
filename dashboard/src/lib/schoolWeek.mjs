// Week math, all in LOCAL calendar days: toISOString() is UTC and shifts the day for every teacher west of UTC.

export function iso(d) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

export function addDays(d, n) {
  const x = new Date(d);
  x.setDate(x.getDate() + n);
  return x;
}

export function mondayOf(d) {
  const x = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  const dow = x.getDay();                      // Sun = 0
  return addDays(x, dow === 0 ? -6 : 1 - dow);
}

// The school week to open on: this week, or next week once it is the weekend.
export function currentSchoolWeek(today = new Date()) {
  const dow = today.getDay();
  return mondayOf(dow === 6 ? addDays(today, 2) : dow === 0 ? addDays(today, 1) : today);
}

const CLASSES_OVER_HOUR = 15;   // the day's classes are over

/** The week Next Week opens on: the coming one from Friday at 3 in the afternoon on, else this one. */
export function planningWeek(now = new Date()) {
  const fridayAfternoon = now.getDay() === 5 && now.getHours() >= CLASSES_OVER_HOUR;
  return fridayAfternoon ? mondayOf(addDays(now, 7)) : currentSchoolWeek(now);
}

/** A day picked as the first day to plan (Phase 138): a Saturday or Sunday means the Monday after it. */
export function schoolDay(d) {
  const x = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  const dow = x.getDay();
  return dow === 6 ? addDays(x, 2) : dow === 0 ? addDays(x, 1) : x;
}

/** The first day still to plan: today while its classes are ahead, from 3 in the afternoon the next school day. */
export function planningDay(now = new Date()) {
  const week = planningWeek(now);
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  if (iso(today) < iso(week)) return week;
  return now.getHours() >= CLASSES_OVER_HOUR ? addDays(today, 1) : today;
}

/** The first day to plan in the week of `monday`: the day still to plan when it falls in that week, else Monday. */
export function firstPlanningDay(monday, now = new Date()) {
  const day = iso(planningDay(now));
  return day > iso(monday) && day <= iso(addDays(monday, 4)) ? planningDay(now) : monday;
}

/** A week's school days in words: "Dec 7 – 11", or "Nov 30 – Dec 4" when they cross a month. The Calendar writes it so. */
export function weekRange(monday) {
  const friday = addDays(monday, 4);
  const month = d => d.toLocaleDateString('en-US', { month: 'short' });
  const end = monday.getMonth() === friday.getMonth() ? `${friday.getDate()}` : `${month(friday)} ${friday.getDate()}`;
  return `${month(monday)} ${monday.getDate()} – ${end}`;
}

/**
 * What a teacher calls the week of `monday`: This week, Next week or Last week, counted from the calendar week today
 * is in. On a Saturday or Sunday the coming Monday starts next week, as the Today page and Lulia's list say it.
 * Any other week has no word of its own.
 */
export function weekWord(monday, now = new Date()) {
  const weeks = Math.round((mondayOf(monday) - mondayOf(now)) / (7 * 24 * 60 * 60 * 1000));   // rounded: a clock change
  return weeks === 0 ? 'This week' : weeks === 1 ? 'Next week' : weeks === -1 ? 'Last week' : '';
}

/** The week on screen, said whole: "This week · Dec 7 – 11", "Next week · Dec 14 – 18", "Week of Jan 4 – 8". */
export function weekTitle(monday, now = new Date()) {
  const word = weekWord(monday, now);
  return word ? `${word} · ${weekRange(monday)}` : `Week of ${weekRange(monday)}`;
}

/** The weeks one tap away from the week on screen: this week and next week, without the one that is showing. */
export function weekJumps(shown, now = new Date()) {
  const thisWeek = mondayOf(now);
  return [thisWeek, addDays(thisWeek, 7)]
    .filter(monday => iso(monday) !== iso(shown))
    .map(monday => ({ monday, label: weekWord(monday, now) }));
}

/**
 * The week Next Week leads a teacher on to: the coming one, when the page shows the week under way and it is Thursday
 * or Friday, or that week is already built. Null on any other week, earlier in a week not built, and at the weekend,
 * when the page opens on the coming week itself.
 */
export function weekToLeadTo(shown, { built = false, now = new Date() } = {}) {
  const day = now.getDay();
  const thisWeek = mondayOf(now);
  if (day === 0 || day === 6 || iso(shown) !== iso(thisWeek)) return null;
  return built || day >= 4 ? addDays(thisWeek, 7) : null;
}

/**
 * What the lead says of the coming week, from the days the Calendar reads: null when there is nothing to lead to (no
 * school day Lulia plans, or lessons already built), 'planned' when its lessons are on the plan and not made, else
 * 'open'. Days that could not be read are 'unknown': the lead then claims nothing about the week.
 */
export function leadState(days) {
  if (!days) return 'unknown';
  const teaching = days.filter(day => !(day.school && !day.school.is_school_day) && !(day.own_day && !day.lesson));
  if (!teaching.length || teaching.some(day => day.lesson)) return null;
  return teaching.some(day => day.planned) ? 'planned' : 'open';
}

/** The Monday of the week an address names (?week=2026-11-23), or null when it names none. */
export function weekNamed(value) {
  const [, y, m, d] = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value || '') || [];
  const date = y ? new Date(Number(y), Number(m) - 1, Number(d)) : null;
  return date && iso(date) === value ? mondayOf(date) : null;
}
