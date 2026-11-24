const codeText = (codes) => (codes || []).join(', ');
const codesFromText = (value) => [...new Set(value.split(/[,;]/).map(code => code.trim()).filter(Boolean))];

export function createPacingDraft(map, nextDraftKey, { imported = false } = {}) {
  return {
    revision: map.revision,
    program: map.program,
    edition: map.edition,
    units: map.units.map(({ id, lessons, ...unit }) => ({
      ...unit,
      id: imported ? undefined : id,
      draftKey: imported || !id ? nextDraftKey() : id,
      lessons: lessons.map(({ id: lessonId, ...lesson }) => ({
        ...lesson,
        id: imported ? undefined : lessonId,
        draftKey: imported || !lessonId ? nextDraftKey() : lessonId,
        target_standards: codeText(lesson.target_standards),
        review_standards: codeText(lesson.review_standards),
      })),
    })),
  };
}

export function moveEntry(entries, index, delta) {
  const destination = index + delta;
  if (destination < 0 || destination >= entries.length) return entries;
  const reordered = [...entries];
  [reordered[index], reordered[destination]] = [reordered[destination], reordered[index]];
  return reordered;
}

export function pacingSaveBody(draft) {
  return {
    revision: draft.revision,
    program: draft.program.trim(),
    edition: draft.edition.trim(),
    units: draft.units.map(unit => ({
      ...(unit.id && { id: unit.id }),
      name: unit.name.trim(),
      lessons: unit.lessons.map(lesson => ({
        ...(lesson.id && { id: lesson.id }),
        title: lesson.title.trim(),
        objective: lesson.objective.trim(),
        periods: Number(lesson.periods),
        target_standards: codesFromText(lesson.target_standards),
        review_standards: codesFromText(lesson.review_standards),
        hmh_url: lesson.hmh_url?.trim() || null,
        kind: lesson.kind || 'lesson',
        archived: Boolean(lesson.archived),
        ...(lesson.source === 'google_drive' && { source: lesson.source }),
      })),
    })),
  };
}
