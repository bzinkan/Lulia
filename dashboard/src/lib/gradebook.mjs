// What a gradebook cell, column and standard show (Phase 89). Plain functions, so
// the page and its tests read the same rules.

export const CATEGORY_LABELS = {
  test: 'Tests', quiz: 'Quizzes', classwork: 'Classwork', homework: 'Homework', exit_ticket: 'Exit tickets and warm-ups',
};
export const CATEGORY_ORDER = ['test', 'quiz', 'classwork', 'homework', 'exit_ticket'];

const TYPE = {
  test: ['Test', '#8C5A82'], quiz: ['Quiz', '#4E8C96'], classwork: ['Sheet', '#6BA08A'],
  homework: ['Homework', '#C07A3E'], exit_ticket: ['Exit ticket or warm-up', '#C9A03A'],
};

/** [label, colour] for a column's small type chip. */
export function columnType(column) {
  if (column.kind === 'added' && column.source?.provider === 'file') return ['Imported', '#7C8FA6'];
  if (column.kind === 'added') return ['Typed in', '#94A3B8'];
  return TYPE[column.category] || TYPE.classwork;
}

function points(n) {
  if (n == null) return '';
  const r = Math.round(Number(n) * 100) / 100;
  return Number.isInteger(r) ? String(r) : String(r);
}

/** The text in a cell, as points ("8/10") or a percent ("80%"). */
export function cellText(cell, column, mode = 'points') {
  if (!cell) return '–';
  switch (cell.state) {
    case 'approved':
    case 'typed':
    case 'ready':
    case 'needs_you': {
      const possible = cell.possible ?? column.possible;
      if (cell.earned == null) return '?';
      if (mode === 'percent' && possible) return `${Math.round((cell.earned / possible) * 100)}%`;
      return possible ? `${points(cell.earned)}/${points(possible)}` : points(cell.earned);
    }
    case 'excused': return 'Ex';
    case 'missing': return 'Missing';
    case 'turned_in': return 'Turned in';
    default: return '–';
  }
}

/** The score of a paper the teacher set aside, as "11/18", or ''. */
export function asideScore(cell, column) {
  const aside = cell?.set_aside;
  if (!aside || aside.earned == null) return '';
  const possible = aside.possible ?? column?.possible;
  return possible ? `${points(aside.earned)}/${points(possible)}` : points(aside.earned);
}

/** What a cell the teacher decided says (Phase 149): a score typed or a missing mark, alone or over a paper Lulia
 *  graded, which is then set aside. null for any other cell. */
export function teacherMarkWords(cell, column) {
  const aside = cell?.set_aside ? asideScore(cell, column) : null;
  const paper = aside ? ` (${aside})` : '';
  if (cell?.state === 'missing') {
    if (cell.auto) return column?.classroom ? 'Not turned in on Classroom.' : 'Not in the scanned stack.';
    return aside != null ? `You marked it missing, so the paper Lulia graded${paper} is set aside and does not count.` : 'You marked it missing.';
  }
  if (cell?.state === 'typed') {
    return aside != null ? `You typed this score. It counts in place of the paper Lulia graded${paper}.` : 'You typed this score.';
  }
  return null;
}

/**
 * What the gradebook says after a cell's button saved, as the popover closes: marking
 * missing, excusing or clearing has nothing more to type, so the box goes and this
 * line says what was kept.
 */
export function markedLine(status, student, column, cell) {
  const who = student?.name || 'The student';
  const what = column?.title || 'this grade';
  if (status === 'missing') return `${who} is marked missing for ${what}.`;
  if (status === 'excused') return `${who} is excused from ${what}.`;
  if (status === 'clear') {
    if (cell?.state === 'excused') return `${who} is no longer excused from ${what}.`;
    if (cell?.set_aside) return `${who}'s paper counts again for ${what}.`;
    return `Cleared ${who}'s mark for ${what}.`;
  }
  return null;
}

/**
 * What Save does with the score box in a cell's popover: 'save' a new score, 'next' when
 * nothing changes (the box is empty, or holds the score the teacher already typed), so the
 * teacher can Enter past a student they leave as they are, or 'invalid'.
 */
export function scoreStep(text, cell) {
  const typed = String(text ?? '').trim();
  if (typed === '') return 'next';
  const value = Number(typed);
  if (Number.isNaN(value) || value < 0) return 'invalid';
  if (cell?.state === 'typed' && cell.earned != null && Number(cell.earned) === value) return 'next';
  return 'save';
}

// The lists on Review; an address that names one of them (?filter=ready) is asking for Review.
const REVIEW_LISTS = ['review', 'ready', 'approved', 'all'];

/**
 * Which part of Grades opens (2026-12-09, Brian: "When i click on grades in the left panel it should open up
 * the gradebook first"): the gradebook, unless the address asks for Review by name (?view=review) or by one
 * of its lists, as a link that means "approve these papers" does.
 */
export function gradesView(params) {
  const view = params?.get('view');
  if (view === 'review' || view === 'gradebook') return view;
  return REVIEW_LISTS.includes(params?.get('filter')) ? 'review' : 'gradebook';
}

/** What a student's own Google file is called on a button: slides, doc, sheet or form (Phase 149). */
export function googleFileName(url) {
  const value = String(url || '');
  if (value.includes('/presentation/')) return 'slides';
  if (value.includes('/document/')) return 'doc';
  if (value.includes('/spreadsheets/')) return 'sheet';
  if (value.includes('/forms/')) return 'form';
  return 'file';
}

/** Whether a cell's score is low enough to show in red (under 70%). */
export function isLow(cell, column) {
  if (!cell || !['approved', 'typed'].includes(cell.state)) return false;
  const possible = cell.possible ?? column.possible;
  return Boolean(possible) && cell.earned / possible < 0.7;
}

/** The overall chip's tone. */
export function overallTone(percent) {
  if (percent == null) return 'none';
  return percent >= 90 ? 'hi' : percent < 70 ? 'lo' : 'mid';
}

export const LEVELS = {
  got: ['Got it', '#E3EFE9', '#3E6E5B'],
  near: ['Getting there', '#FBF0D3', '#8A6515'],
  not: ['Not yet', '#F8E1DA', '#C2412D'],
};

/**
 * One column's scores in class-number order, one a line, to paste into a school's
 * grade system: the counted score, "EX" for excused, and an empty line for anything
 * not yet a grade (a draft, missing, nothing).
 */
export function copyScores(students, column) {
  return students
    .filter((s) => !s.former)
    .slice()
    .sort((a, b) => (a.class_number ?? 9999) - (b.class_number ?? 9999))
    .map((s) => {
      const cell = s.cells[column.key];
      if (!cell) return '';
      if (cell.state === 'excused') return 'EX';
      if (cell.state === 'approved' || cell.state === 'typed') return points(cell.earned);
      return '';
    })
    .join('\n');
}

/** A student's standards, weakest first, with at least two questions behind them. */
export function weakestStandards(cells, limit = 3) {
  return Object.entries(cells || {})
    .filter(([, c]) => c && c.total >= 2 && c.percent != null && c.percent < 80)
    .sort((a, b) => a[1].percent - b[1].percent || b[1].total - a[1].total)
    .slice(0, limit)
    .map(([code, c]) => ({ code, wrong: c.total - c.correct, total: c.total, level: c.level }));
}

/** Short date for a column header: "Dec 3". */
export function shortDate(iso) {
  if (!iso) return '';
  const d = new Date(`${iso}T12:00:00`);
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
}
