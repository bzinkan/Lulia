// Grading student slides turned in on Google Classroom (Phase 126). Plain functions, so the page
// and the tests share them. Every paper is asked for on its own: leaving the page only means the
// rest wait, and what was already graded is never graded twice.

const GRADABLE = new Set(['ready', 'changed', 'key_changed']);

/** The papers Lulia can grade now: turned in, opened, and not graded as they stand (or graded with an older key). */
export function gradable(papers) {
  return (papers || []).filter((p) => GRADABLE.has(p.status));
}

/** The Drive files Google has not let Lulia open yet, for the chooser. */
export function filesToChoose(papers) {
  return [...new Set((papers || []).filter((p) => p.status === 'needs_file').flatMap((p) => p.file_ids || []))];
}

/** Drafts with nothing flagged, which can be approved together. */
export function approvable(papers) {
  return (papers || []).map((p) => p.paper).filter((paper) => paper?.review_state === 'ready').map((paper) => paper.submission_id);
}

/** A paper's score as it goes to Classroom, out of the assignment's points there. */
export function classroomScore(paper, maxPoints) {
  if (!paper?.possible || !maxPoints) return null;
  return Math.round((paper.earned / paper.possible) * maxPoints * 100) / 100;
}

/** Approved papers whose score Classroom does not have from Lulia yet. */
export function unsent(papers, maxPoints) {
  return (papers || []).filter((p) => {
    if (p.paper?.review_state !== 'approved') return false;
    if (p.paper.sent == null || !maxPoints) return true;
    return Math.abs(p.paper.sent - classroomScore(p.paper, maxPoints)) >= 0.005;
  });
}

const STATES = {
  needs_you: { text: 'Needs you', tone: 'amber' },
  ready: { text: 'Ready to approve', tone: 'teal' },
  approved: { text: 'Approved', tone: 'green' },
};

/** What a row says about a student's work: { text, tone }. */
export function rowState(row, result) {
  if (result?.state === 'grading') return { text: 'Grading…', tone: 'teal' };
  if (result?.state === 'failed') return { text: result.why, tone: 'red' };
  if (row.status === 'changed') return { text: 'Turned in again', tone: 'amber' };
  if (row.status === 'key_changed') return { text: 'Key changed', tone: 'amber' };
  if (row.paper) return STATES[row.paper.review_state] || STATES.needs_you;
  return {
    ready: { text: 'Turned in', tone: 'teal' },
    needs_file: { text: 'Choose this copy', tone: 'amber' },
    no_slides: { text: 'Nothing Lulia can read', tone: 'red' },
    not_turned_in: { text: 'Not turned in', tone: 'grey' },
  }[row.status] || { text: 'Not turned in', tone: 'grey' };
}

const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

/** One line over the list: who turned it in and what is graded. */
export function workSummary(papers) {
  const rows = papers || [];
  const turnedIn = rows.filter((p) => p.status !== 'not_turned_in').length;
  const graded = rows.filter((p) => p.paper).length;
  const approved = rows.filter((p) => p.paper?.review_state === 'approved').length;
  const parts = [`${turnedIn} of ${rows.length} turned in`, `${graded} graded`];
  if (approved) parts.push(`${approved} approved`);
  return parts.join(' · ');
}

// The next one would be refused for the same reason.
const STOPS = new Set([
  'disabled', 'disconnected', 'reconnect', 'stale', 'drive_required', 'unlinked_course', 'not_ours', 'class_not_found',
  'classroom_roster_required', 'no_questions', 'assignment_not_found',
]);

export function stopsTheRest(error, code) {
  return !error?.status || error.status === 401 || STOPS.has(code);
}

/**
 * Grades the rows a few at a time. `grade(row)` returns what the server stored; `readError(error)`
 * gives { code, message }; `report(id, result)` hears about each. Stops when `stopped()` says so, or
 * when an error means the rest would fail too; what was not tried is left alone.
 */
export async function gradeEach(rows, { grade, readError, report, stopped = () => false, limit = 3 }) {
  const results = {};
  const queue = [...rows];
  let ended = null;
  async function worker() {
    while (queue.length && !ended && !stopped()) {
      const row = queue.shift();
      report(row.id, { state: 'grading' });
      let result;
      try {
        result = { state: 'done', ...(await grade(row)) };
      } catch (error) {
        const { code, message } = readError(error);
        result = { state: 'failed', code, why: message };
        if (stopsTheRest(error, code)) ended = ended || result;
      }
      results[row.id] = result;
      report(row.id, result);
    }
  }
  await Promise.all(Array.from({ length: Math.min(limit, rows.length) }, worker));
  return { results, ended, left: queue.length };
}

/** What happened, in a sentence, when the grading ends. */
export function gradedSummary({ results, ended, left }) {
  const all = Object.values(results);
  const done = all.filter((r) => r.state === 'done' && r.status !== 'unchanged');
  const same = all.filter((r) => r.state === 'done' && r.status === 'unchanged').length;
  const failed = all.filter((r) => r.state === 'failed').length;
  const flagged = done.filter((r) => r.paper?.review_state === 'needs_you').length;
  const parts = [];
  if (done.length) parts.push(`${plural(done.length, 'paper', 'papers')} graded${flagged ? `, ${flagged} of them ${flagged === 1 ? 'needs' : 'need'} you` : ''}.`);
  if (same) parts.push(`${plural(same, 'paper has', 'papers have')} not changed since ${same === 1 ? 'it was' : 'they were'} graded.`);
  if (failed) parts.push(`${plural(failed, 'paper was', 'papers were')} not graded.`);
  if (left) parts.push(ended ? `Lulia stopped before the other ${left}: ${ended.why}` : `${left} left to grade.`);
  return parts.join(' ') || 'Nothing to grade.';
}

/** A line under an assignment in the list: what it waits for, or how far grading has got. */
export function workLine(item) {
  if (item.setup === 'needed') return 'Your own slides · set up grading first';
  if (item.setup === 'key') return 'Check the key to start grading';
  if (!item.graded) return 'None graded yet';
  return `${item.graded} graded${item.approved ? `, ${item.approved} approved` : ''}`;
}

/**
 * Every box of an own-slides setup as the server takes it: what Lulia stored, with the teacher's
 * changes on top. `setup` is the setup's view; `edits` is {box number: changed fields}.
 */
export function keyBoxes(setup, edits = {}) {
  return (setup?.slides || []).flatMap((slide) => slide.boxes.map((box) => {
    const changed = edits[box.number] || {};
    const points = Number(changed.points ?? box.points);
    return {
      number: box.number,
      answer: String(changed.answer ?? box.answer ?? ''),
      kind: (changed.kind ?? box.kind) === 'open' ? 'open' : 'exact',
      points: Number.isFinite(points) && points > 0 ? points : 1,
      graded: changed.graded ?? box.graded ?? true,
      alternatives: box.alternatives || [],
    };
  }));
}

/** Why the key cannot be saved yet, or ''. */
export function keyProblem(boxes) {
  const graded = boxes.filter((b) => b.graded);
  if (!graded.length) return 'Grade at least one box.';
  const empty = graded.find((b) => !b.answer.trim());
  return empty ? `Give box ${empty.number} an answer, or untick it.` : '';
}

/** "9 boxes graded, 12 points" for the key. */
export function keySummary(boxes) {
  const graded = boxes.filter((b) => b.graded);
  const points = graded.reduce((sum, b) => sum + b.points, 0);
  return `${plural(graded.length, 'box', 'boxes')} graded, ${plural(points, 'point', 'points')}.`;
}

/** What happened when scores were sent to Classroom. */
export function scoresSummary(result) {
  const parts = [];
  if (result.sent) parts.push(`${plural(result.sent, 'score', 'scores')} sent to Classroom as ${result.sent === 1 ? 'a draft grade' : 'draft grades'}. Students see nothing until you return the work there.`);
  if (result.same) parts.push(`${plural(result.same, 'score was', 'scores were')} already there.`);
  return parts.join(' ') || 'No scores were sent.';
}
