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

const FRIDAY_PLANNING_HOUR = 15;   // Friday's classes are over

/** The week Next Week opens on: the coming one from Friday at 3 in the afternoon on, else this one. */
export function planningWeek(now = new Date()) {
  const fridayAfternoon = now.getDay() === 5 && now.getHours() >= FRIDAY_PLANNING_HOUR;
  return fridayAfternoon ? mondayOf(addDays(now, 7)) : currentSchoolWeek(now);
}

/** The Monday of the week an address names (?week=2026-11-23), or null when it names none. */
export function weekNamed(value) {
  const [, y, m, d] = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value || '') || [];
  const date = y ? new Date(Number(y), Number(m) - 1, Number(d)) : null;
  return date && iso(date) === value ? mondayOf(date) : null;
}
