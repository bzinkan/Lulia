// When a mark the teacher enters on the review page is saved (Phase 136). Plain, so its test reads the same rule.
//
// A question nothing could mark is shown at 0 and waits for the teacher. Pressing None there used to do nothing,
// because 0 was already the number shown, so the paper could not be approved (Brian, 2026-12-02).

/**
 * The points to save, or null to leave the mark as it is.
 * `pressed`: the teacher pressed None or Full, which is always their mark, even when it is the number already shown.
 * Otherwise (a typed number) it is saved when it changes, or when the question is still waiting for the teacher.
 */
export function markToSave(value, grade, { pressed = false } = {}) {
  if (value === '' || value === null || value === undefined) return null;
  const n = Number(value);
  if (Number.isNaN(n)) return null;
  const waiting = grade.decided_by === 'none' && !grade.teacher_override;
  if (pressed || waiting || n !== Number(grade.points_earned)) return n;
  return null;
}

/** The score shown above the paper, using the teacher's saved gradebook score when there is one. */
export function reviewTotal({ gradebook, earned, possible, percentage }) {
  if (gradebook?.status !== 'score') return { earned, possible, percentage };
  const outOf = gradebook.possible ?? possible;
  return {
    earned: gradebook.points,
    possible: outOf,
    percentage: outOf > 0 ? Math.round(gradebook.points / outOf * 1000) / 10 : null,
  };
}
