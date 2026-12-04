// Editing a whole gradebook column at once: what each row starts as, and what changed when the teacher saves.
// Plain functions, so the rules are tested without a page.

const SCANNED = new Set(['approved', 'ready', 'needs_you', 'draft']);

const plain = (value) => (value == null ? '' : String(Math.round(Number(value) * 100) / 100));

/** A row as the teacher first sees it, from the gradebook's cell for that student. A scanned paper is locked. */
export function startingRow(cell) {
  const state = cell?.state || 'empty';
  if (SCANNED.has(state)) return { locked: true, points: '', excused: false, missing: false };
  return {
    locked: false,
    points: state === 'typed' ? plain(cell.earned) : '',
    excused: state === 'excused',
    missing: state === 'missing' && cell.auto === false,
  };
}

/** Preview a score in the whole class or only in the empty score boxes. */
export function fillClassScores(rows, points, { everyone = false } = {}) {
  return Object.fromEntries(Object.entries(rows).map(([studentId, row]) => {
    if (everyone) return [studentId, { locked: false, points: String(points), excused: false, missing: false }];
    if (row.locked || row.excused || row.missing || row.points.trim()) return [studentId, row];
    return [studentId, { ...row, points: String(points) }];
  }));
}

const statusOf = (row) => {
  if (row.locked) return null;
  if (row.excused) return { status: 'excused' };
  if (row.missing) return { status: 'missing' };
  if (String(row.points).trim() !== '') return { status: 'score', points: Number(String(row.points).trim()) };
  return { status: 'clear' };
};

/** The marks to send: only rows that differ from how they started. An emptied row clears what was typed. */
export function classMarkChanges(start, rows) {
  const out = [];
  for (const [studentId, row] of Object.entries(rows)) {
    const before = statusOf(start[studentId] || row) ?? { status: 'clear' };
    const now = statusOf(row);
    if (!now) continue;
    if (before.status === now.status && (now.status !== 'score' || before.points === now.points)) continue;
    out.push({ student_id: studentId, ...now });
  }
  return out;
}
