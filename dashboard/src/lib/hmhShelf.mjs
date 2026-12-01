// What the HMH tab of Curriculum shows (Phase 123): the class's HMH lessons as GET /textbook/classes/{id}/shelf gives them.
// Dates are plain days ("2026-12-01"), so they are read as they are written, never moved by a time zone.

const day = new Intl.DateTimeFormat('en-US', { weekday: 'short', month: 'short', day: 'numeric', timeZone: 'UTC' });
const stamp = (options) => new Intl.DateTimeFormat('en-US', options);
const count = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** Today as a plain day, where the teacher is. */
export function todayHere(now = new Date()) {
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
}

/** "98 lessons · 20 with standards · 98 with student book pages · 12 in your plan". Nothing is said about a zero. */
export function summaryLine(totals) {
  if (!totals?.lessons) return '';
  return [count(totals.lessons, 'lesson'),
    totals.standards_read && `${totals.standards_read} with standards`,
    totals.with_pages && `${totals.with_pages} with student book pages`,
    totals.on_calendar && `${totals.on_calendar} in your plan`].filter(Boolean).join(' · ');
}

/** "Nov 30, 4:12 PM": when the bookmark last saved something. */
export function lastRead(iso, options = { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) {
  const when = iso ? new Date(iso) : null;
  return when && !Number.isNaN(when.getTime()) ? stamp(options).format(when) : '';
}

/** Units under their discipline under their program, in the order they came. */
export function byProgram(units) {
  const programs = [];
  for (const unit of units || []) {
    let program = programs.find((p) => p.name === unit.program);
    if (!program) { program = { name: unit.program, groups: [] }; programs.push(program); }
    let group = program.groups.find((g) => g.name === unit.group);
    if (!group) { group = { name: unit.group, units: [] }; program.groups.push(group); }
    group.units.push(unit);
  }
  return programs;
}

export const unitName = (unit) => [unit.label, unit.name].filter(Boolean).join(': ') || 'Lessons';

/** The unit the plan is on: the one with the next dated lesson from today on, else (a plan with no dates) the first with a
 * lesson not taught, else the last one taught, else none. */
export function currentUnitKey(units, today) {
  let next = null;
  let last = null;
  for (const unit of units || []) {
    for (const lesson of unit.lessons) {
      for (const { date } of lesson.days) {
        if (!date) continue;
        if (date >= today && (!next || date < next.date)) next = { date, key: unit.key };
        if (date < today && (!last || date > last.date)) last = { date, key: unit.key };
      }
    }
  }
  if (next) return next.key;
  const open = (units || []).find((unit) => unit.lessons.some((l) => l.days.some((d) => !d.date && !d.done)));
  return open?.key || last?.key || null;
}

/** The units and lessons that hold every word typed, in a title, an I Can, a code, a unit or a day's own words. */
export function searchUnits(units, query) {
  const words = String(query || '').toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return units || [];
  const has = (text) => words.every((word) => text.includes(word));
  return (units || []).map((unit) => {
    const place = [unit.program, unit.group, unitName(unit)].join(' ');
    const lessons = unit.lessons.filter((l) => has([place, l.label, l.title, l.i_can,
      ...l.target_standards.map((s) => s.code), ...l.review_standards.map((s) => s.code), ...l.days.map((d) => d.title)]
      .filter(Boolean).join(' ').toLowerCase()));
    return { ...unit, lessons };
  }).filter((unit) => unit.lessons.length);
}

/** "Tue, Dec 1 and Wed, Dec 2": the days a lesson is on, from today on first, three at most. */
export function daysText(days, today) {
  const dated = [...new Set((days || []).map((d) => d.date).filter(Boolean))].sort();
  if (!dated.length) return !(days || []).length ? '' : days.every((d) => d.done) ? 'In your plan, done' : 'In your plan';
  const coming = dated.filter((d) => d >= today);
  const shown = (coming.length ? coming : dated.slice(-3)).slice(0, 3);
  const said = shown.map((d) => day.format(new Date(`${d}T00:00:00Z`)));
  const more = dated.length - shown.length;
  const list = said.length > 1 ? `${said.slice(0, -1).join(', ')} and ${said[said.length - 1]}` : said[0];
  return `${coming.length ? '' : 'Taught '}${list}${more > 0 ? ` (${count(more, 'other day')})` : ''}`;
}

/** How many of a unit's standards the teacher has marked as taught, each code once. */
export function unitTaught(unit) {
  const codes = new Map(unit.lessons.flatMap((l) => l.target_standards).map((s) => [s.code, s.taught]));
  return { total: codes.size, taught: [...codes.values()].filter(Boolean).length };
}

/** What one click of the bookmark saved: { listed, read, standards, skipped } → "6th Grade Science: 24 lessons listed,
 * 18 read (16 with standards), 2 not saved." Empty when it saved and skipped nothing. */
export function receiptText(name, tally) {
  const { listed = 0, read = 0, standards = 0, skipped = 0 } = tally || {};
  const parts = [listed && `${count(listed, 'lesson')} listed`,
    read && `${listed ? read : count(read, 'lesson')} read for I Can and standards${standards < read ? ` (${standards} with standards)` : ''}`,
    skipped && `${count(skipped, 'page')} not saved`].filter(Boolean);
  return parts.length ? `${listed || read ? 'Saved to ' : ''}${name}: ${parts.join(', ')}.` : '';
}
