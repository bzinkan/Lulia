// A unit of the teacher's (Phase 165): its lessons typed in the Add a unit window, an HMH unit's grade, and how the plan
// words a unit still to come. No network; the server decides where a unit goes and when its lessons join the plan.

const MAX_LESSONS = 20;
const MAX_DAYS = 10;

/** The lesson rows for `count` lessons: the ones typed are kept, new ones start empty with `days`. */
export function lessonRows(rows, count, days = 2) {
  const n = Math.max(0, Math.min(MAX_LESSONS, Number(count) || 0));
  const kept = (rows || []).slice(0, n);
  while (kept.length < n) kept.push({ title: '', days });
  return kept;
}

export function clampDays(value) {
  return Math.max(1, Math.min(MAX_DAYS, Math.round(Number(value) || 1)));
}

/** Every lesson says what it covers, so a unit can be saved. */
export function lessonsReady(rows) {
  return (rows || []).every((row) => String(row.title || '').trim().length > 0);
}

export function totalDays(rows) {
  return (rows || []).reduce((sum, row) => sum + clampDays(row.days), 0);
}

function gradeName(grade) {
  const g = String(grade ?? '').trim();
  if (!g) return '';
  if (g.toUpperCase() === 'K') return 'kindergarten';
  if (!/^\d+$/.test(g)) return `grades ${g}`;
  const n = Number(g);
  const end = n % 100 >= 11 && n % 100 <= 13 ? 'th' : { 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] || 'th';
  return `${n}${end} grade`;
}

function joinWords(items) {
  if (items.length <= 1) return items.join('');
  return `${items.slice(0, -1).join(', ')} and ${items[items.length - 1]}`;
}

/**
 * Whose grade an HMH unit is, from its lessons' places on the HMH tab (Phase 132): null when every lesson is the class's
 * own grade, else the grades and the warning the window shows before the teacher accepts it.
 */
export function hmhGrade(unit, classGrade, stateName = 'Your state') {
  const lessons = unit?.lessons || [];
  const away = lessons.filter((lesson) => lesson.place === 'other');
  const open = lessons.filter((lesson) => lesson.place === 'open' || lesson.place === 'none');
  const own = String(classGrade ?? '').trim();
  const grades = [...new Set(away.flatMap((lesson) => lesson.grades || []).map(String).filter((g) => g && g !== own))]
    .sort((a, b) => (Number(a) || 0) - (Number(b) || 0));
  if (!grades.length) {
    if (open.length === lessons.length && lessons.length) {
      return { grades: [], other: false, text: `Lulia hasn’t matched this unit’s lessons to ${stateName}’s standards yet, so its grade isn’t known.` };
    }
    return null;
  }
  const names = joinWords(grades.map(gradeName));
  const yours = own ? ` Your class is ${gradeName(own)}.` : '';
  const some = away.length < lessons.length ? `${away.length} of its ${lessons.length} lessons` : 'this unit';
  return { grades, other: true, text: `${stateName} teaches ${some} in ${names}.${yours} You can still add it.` };
}

/** The HMH units the bookmark saved for the class, by program, with how many lessons each has. */
export function hmhChoices(shelf) {
  return (shelf?.units || [])
    .filter((unit) => (unit.lessons || []).length > 0)
    .map((unit) => ({
      key: unit.key, program: unit.program, group: unit.group || '',
      title: unit.name || unit.label || 'Unit', under: unit.name && unit.label ? unit.label : '',
      count: unit.lessons.length, unit,
    }));
}

/**
 * The places a unit can go, as Where in the year? lists them (Phase 194). Now comes from the server, greyed out with its
 * reason when a built week holds the unit it would go before; for a unit of the teacher's own it also waits for the
 * lessons, because Now puts the unit in the plan with them.
 */
export function placeChoices(places, hasLessons) {
  return (places || []).map((place) => (place.id !== 'now' || place.disabled || hasLessons ? place
    : { ...place, disabled: true, why: 'Type its lessons to teach it now.' }));
}

/** The place to keep: the one chosen while it can still be chosen, else the server's default, else the first open one. */
export function keptPlace(choices, chosen, fallback) {
  const open = (choices || []).filter((place) => !place.disabled).map((place) => place.id);
  if (open.includes(chosen)) return chosen;
  if (open.includes(fallback)) return fallback;
  return open[0] || '';
}

/** What the plan says under a unit still to come. */
export function comingNote(unit) {
  const count = (unit.lessons || []).length;
  if (unit.mine && count) {
    const what = unit.from_hmh ? `Its ${count} HMH ${count === 1 ? 'lesson' : 'lessons'}` : `Your ${count} ${count === 1 ? 'lesson' : 'lessons'}`;
    return `${what} ${count === 1 ? 'joins' : 'join'} the plan when this unit comes up.`;
  }
  return 'Lulia writes its lessons when Next Week reaches it, or now.';
}
