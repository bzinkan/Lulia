// Standards of a calendar lesson on Next Week (Phase 109): what to show, and which lessons to look up.

const SOURCES = {
  textbook: 'From HMH',
  lulia: 'Matched by Lulia',
  unit: 'From the lessons before it',
  teacher: 'Your choice',
};

/** Where a lesson's standards came from, in a few words. */
export function standardsSource(from) {
  return SOURCES[from] || 'From your calendar';
}

/** What to say when a lesson has none. */
export function emptyStandards(from, finding) {
  if (finding) return 'Finding standards for this lesson…';
  if (from === 'teacher') return 'You chose no standards for this lesson.';
  if (from === 'no_standard') return 'No state standard fits these words.';
  return 'No standards yet.';
}

/** The ids of this week's lessons Lulia has not looked up. A lesson is asked about once. */
export function lessonsToMatch(pacing, slots) {
  const open = new Set((pacing?.lessons || []).filter(lesson => lesson.needs_standards).map(lesson => lesson.id));
  return [...new Set((slots || []).map(slot => slot.lesson_id))].filter(id => open.has(id));
}

/** The pacing options with what the server found or kept. */
export function applyStandards(pacing, result) {
  const found = result?.lessons || {};
  return {
    ...pacing,
    lessons: pacing.lessons.map(lesson => (found[lesson.id] ? { ...lesson, ...found[lesson.id] } : lesson)),
    standards: { ...(pacing.standards || {}), ...(result?.standards || {}) },
  };
}

/** Each code's wording, from the class's pacing and from a stored plan. */
export function withWording(standards, planStandards) {
  const known = {};
  for (const item of planStandards || []) {
    if (item?.code) known[item.code] = { description: item.description || '' };
  }
  return { ...known, ...(standards || {}) };
}
