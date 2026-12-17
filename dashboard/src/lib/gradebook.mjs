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
    case 'slides_ready': return 'Answers found';
    default: return '–';
  }
}

// A live Classroom lookup may supersede an automatic mark. It never replaces a
// teacher's score, excuse or Missing decision, or a paper that's waiting for review.
export function automaticClassroomCell(cell) {
  return !cell?.submission_id && !cell?.set_aside && !cell?.file_url &&
    (['empty', 'turned_in', 'slides_ready'].includes(cell?.state) || (cell?.state === 'missing' && cell.auto === true));
}

function classroomState(copy) {
  if (!copy || copy.failed || copy.loading) return null;
  if (copy.kind === 'form' && copy.status === 'unplaced') return 'empty';
  if (!['found', 'no_copy'].includes(copy.status) || typeof copy.turned_in !== 'boolean') return null;
  if (copy.turned_in || copy.returned || (copy.kind === 'form' && copy.status === 'found')) return 'turned_in';
  return copy.kind === 'slides' && copy.slides_complete ? 'slides_ready' : 'missing';
}

/** Show only one current Classroom status, even while checking a previously Missing paper. */
export function classroomCopyNote(copy, automatic) {
  if (!copy || copy.loading) return 'Checking Classroom…';
  if (copy.status === 'not_in_course') return 'Lulia did not find this student in the Classroom course.';
  const state = classroomState(copy);
  if (!state) return 'Lulia couldn’t check Classroom. Try again in a moment.';
  if (state === 'empty') return 'Some Form responses are unmatched. Check them on Grade from Classroom.';
  if (state === 'slides_ready') return 'Answers found in Slides. Not turned in on Classroom.';
  if (state === 'missing') {
    if (copy.kind === 'form') return 'No response to the Form yet.';
    if (copy.status === 'no_copy') return 'Not turned in on Classroom. No copy is available yet.';
    return 'Not turned in on Classroom yet. Grade from Classroom can still grade their copy.';
  }
  if (copy.kind === 'form' && copy.status === 'found') {
    return automatic ? 'Their response is in, not graded yet.' : 'Their Form response is in.';
  }
  const label = copy.returned ? 'Returned on Classroom' : 'Turned in on Classroom';
  if (copy.status === 'no_copy') {
    return copy.kind === 'form' ? `${label}. No Form response matches this name.` : `${label}. No copy is attached.`;
  }
  if (copy.returned || !automatic) return `${label}.`;
  return 'Turned in on Classroom, not graded yet.';
}

/** Keep the open cell and Missing counts together while the gradebook stays mounted.
 * Match the server's visibility rules: hidden assignments and former students don't
 * count in the class Missing summary. Grade calculations stay on the server. */
export function reconcileClassroomCopy(book, { classId, studentId, key, assignmentId }, copy) {
  const state = classroomState(copy);
  if (!state || book?.class?.class_id !== classId) return book;
  const column = book.columns.find(c => c.key === key);
  const student = book.students.find(s => s.student_id === studentId);
  const cell = student?.cells[key];
  if (!column?.classroom || column.assignment_id !== assignmentId || !automaticClassroomCell(cell) || cell.state === state) return book;

  const cells = { ...student.cells, [key]: state === 'missing' ? { state, auto: true } : { state } };
  const missing = book.columns.filter(c => !c.hidden && cells[c.key]?.state === 'missing').map(c => c.key);
  const students = book.students.map(s => s === student ? { ...s, cells, missing } : s);
  const toGrade = students.filter(s => ['turned_in', 'slides_ready'].includes(s.cells[key]?.state)).length;
  const columns = book.columns.map(c => c === column ? { ...c, to_grade: toGrade } : c);
  const behind = students.filter(s => !s.former && s.missing.length);
  const summary = { ...book.summary, missing: behind.reduce((total, s) => total + s.missing.length, 0),
    missing_students: behind.map(s => s.name) };
  return { ...book, students, columns, summary };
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
