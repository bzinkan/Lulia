import { createPacingDraft } from './pacingDraft.mjs';

const normalized = (value) => value?.trim().toLowerCase();

function singleNamed(entries, key, value) {
  const matches = entries.filter((entry) => normalized(entry[key]) === normalized(value));
  return matches.length === 1 ? matches[0] : undefined;
}

function dataFor(lesson) {
  return JSON.stringify([
    lesson.title, lesson.objective, lesson.periods,
    lesson.target_standards || [], lesson.review_standards || [],
    lesson.hmh_url || null, lesson.kind || 'lesson',
  ]);
}

export function reviewGooglePacing(map, imported, nextKey) {
  const counts = { added: 0, updated: 0, archived: 0 };
  const matched = new Set();
  const units = imported.map((unit) => {
    const current = singleNamed(imported, 'name', unit.name) && singleNamed(map.units, 'name', unit.name);
    const oldLessons = current?.lessons.filter((lesson) => !lesson.archived) || [];
    return {
      ...unit,
      id: current?.id,
      lessons: unit.lessons.map((lesson) => {
        const old = singleNamed(unit.lessons, 'title', lesson.title) && singleNamed(oldLessons, 'title', lesson.title);
        if (!old) {
          counts.added++;
          return { ...lesson, id: undefined, source: 'google_drive' };
        }
        matched.add(old.id);
        const next = { ...lesson, id: old.id, hmh_url: lesson.hmh_url || old.hmh_url, source: 'google_drive' };
        if (dataFor(old) !== dataFor(next)) counts.updated++;
        return next;
      }),
    };
  });
  counts.archived = map.units.reduce((sum, unit) => sum + unit.lessons.filter(
    (lesson) => !lesson.archived && !matched.has(lesson.id),
  ).length, 0);
  return { draft: createPacingDraft({ ...map, units }, nextKey), counts };
}
