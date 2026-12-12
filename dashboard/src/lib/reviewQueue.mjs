// The Review list as the queue a teacher walks (Phase 191). Plain, so its test reads the same rules.
//
// Brian, 2026-12-09, with 30 papers of one sheet waiting: "if i have multiple assignments to review I need to
// be able to hit review or a button that takes me to review work. Right now i have to click a student to begin
// a review". The server already walks a sheet's papers in order (grading._review_queue); the list now shows
// them that way, a card a sheet, with a button that starts at the head of the queue.

const WAITING = new Set(['needs_you', 'ready']);

/** A paper still waiting for the teacher's approval. */
export function isWaiting(row) {
  return WAITING.has(row?.review_state);
}

const rank = (r) => (r.review_state === 'needs_you' ? 0 : r.review_state === 'ready' ? 1 : 2);
const number = (r) => (r.class_number == null || r.class_number === '' ? Infinity : Number(r.class_number));
const time = (r) => Date.parse(r?.created_at || '') || 0;

/**
 * A sheet's papers in the order its review queue takes them (grading._review_queue): the ones that need the
 * teacher, then the ones ready, each by class number (none last) and then oldest first. Approved papers are
 * not in the queue and come after, in the same order.
 */
export function queueOrder(rows) {
  return [...(rows || [])].sort((a, b) => rank(a) - rank(b) || number(a) - number(b) || time(a) - time(b));
}

/**
 * The papers as sheets, one card each: a sheet of one class, as the queue counts it. Sheets with papers waiting
 * come first, then the one whose newest paper came in last, as the server picks the next sheet (_next_sheet).
 */
export function sheetsOf(rows) {
  const by = new Map();
  for (const row of rows || []) {
    const key = `${row.assignment_id}|${row.effective_class_id || row.class_id || ''}`;
    if (!by.has(key)) by.set(key, { key, assignment_id: row.assignment_id, title: row.assignment_title || 'Untitled sheet', rows: [] });
    by.get(key).rows.push(row);
  }
  const sheets = [...by.values()].map((sheet) => {
    const ordered = queueOrder(sheet.rows);
    const count = (state) => ordered.filter((r) => r.review_state === state).length;
    const scores = ordered.map((r) => r.percentage).filter((p) => p != null && p !== '').map(Number).filter(Number.isFinite);
    const first = ordered.find(isWaiting);
    return {
      ...sheet,
      rows: ordered,
      needs: count('needs_you'),
      ready: count('ready'),
      approved: count('approved'),
      hasApprovedItemMarks: ordered.some((r) => r.has_approved_item_marks),
      waiting: ordered.filter(isWaiting).length,
      totalWaiting: Math.max(ordered.filter(isWaiting).length, ...ordered.map((r) => Number(r.sheet_waiting) || 0)),
      average: scores.length ? Math.round(scores.reduce((s, p) => s + p, 0) / scores.length) : null,
      methods: [...new Set(ordered.map((r) => r.submission_method).filter(Boolean))],
      latest: Math.max(...ordered.map(time)),
      firstId: first ? first.submission_id : null,
      readyIds: ordered.filter((r) => r.review_state === 'ready').map((r) => r.submission_id),
    };
  });
  return sheets.sort((a, b) => (b.waiting > 0) - (a.waiting > 0) || b.latest - a.latest
    || String(a.assignment_id).localeCompare(String(b.assignment_id)));
}

/** Where Start reviewing goes: the head of the first sheet's queue, and how many papers wait in all. */
export function startReviewing(sheets) {
  const first = (sheets || []).find((s) => s.waiting > 0 && s.firstId);
  if (!first) return null;
  const papers = (sheets || []).reduce((n, s) => n + s.waiting, 0);
  return { href: `/grades/${first.firstId}`, papers, sheets: (sheets || []).filter((s) => s.waiting > 0).length };
}

/** "Question 4", "Questions 2 and 7", "Questions 1, 2, 3 and 4 more". */
export function questionWords(numbers) {
  const list = (numbers || []).filter((n) => n != null);
  if (!list.length) return '';
  if (list.length === 1) return `Question ${list[0]}`;
  if (list.length > 4) return `Questions ${list.slice(0, 3).join(', ')} and ${list.length - 3} more`;
  return `Questions ${list.slice(0, -1).join(', ')} and ${list[list.length - 1]}`;
}

/**
 * What is left on a paper, in words for the list. `blocks` is true when the paper cannot be approved until it is
 * settled (grade_review.blockers: whose paper it is, a question nothing could mark). Null for an approved paper.
 */
export function rowReason(row) {
  if (!row || row.review_state === 'approved') return null;
  if (!row.student_id) return { text: 'Say whose paper this is', blocks: true };
  const open = row.open_questions || [];
  if (open.length) return { text: `${questionWords(open)} ${open.length === 1 ? 'needs' : 'need'} your mark`, blocks: true };
  const check = row.check_questions || [];
  if (check.length) return { text: `Check ${questionWords(check).replace(/^Q/, 'q')}`, blocks: false };
  if (row.review_state === 'ready') return { text: 'Nothing to question', blocks: false };
  return { text: 'Nothing left to check', blocks: false };
}

/** A score under 70% is coloured, as the class cards count it (Phase 156); the rest read plain. */
export function lowScore(percentage) {
  if (percentage == null || percentage === '') return false;
  const n = Number(percentage);
  return Number.isFinite(n) && n < 70;
}

/**
 * Where the paper page goes on: the next paper of this sheet still waiting, else the first paper of the next
 * sheet of the class with papers waiting (`next_sheet`), else nowhere. Skip for now and an approved paper's
 * button both use it.
 */
export function forward({ next_id, next_sheet } = {}) {
  if (next_id) return { href: `/grades/${next_id}`, sheet: null };
  if (next_sheet?.first_id) return { href: `/grades/${next_sheet.first_id}`, sheet: next_sheet };
  return null;
}

/** An approved paper whose sheet has nothing else waiting: the sheet is done. */
export function sheetDone({ review_state, next_id, waiting } = {}) {
  return review_state === 'approved' && !next_id && !Number(waiting);
}

/**
 * A key on the paper page: A approves and goes on, the right arrow skips. Never while typing in a box, and
 * never with Ctrl, Alt or the command key, so the browser's own shortcuts still work.
 */
export function reviewKey(event) {
  if (!event || event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey) return null;
  const target = event.target || {};
  const tag = String(target.tagName || '').toLowerCase();
  if (tag === 'input' || tag === 'textarea' || tag === 'select' || target.isContentEditable) return null;
  if (event.key === 'a' || event.key === 'A') return 'approve';
  if (event.key === 'ArrowRight') return 'skip';
  return null;
}
