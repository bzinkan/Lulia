// Grading a class's student slides and Google Forms quizzes on Google Classroom (Phase 126). Plain functions, so the page
// and the tests share them. Every paper is asked for on its own: leaving the page only means the
// rest wait, and what was already graded is never graded twice.

const GRADABLE = new Set(['ready', 'changed', 'key_changed']);

/** Whether an assignment, its detail or a setup is a Google Forms quiz. */
export const isForm = (thing) => thing?.kind === 'form';

export const SLIDES_CHOOSER_NOTE = 'With your agreement, hourly Slides checks also read answer boxes in the copies you choose. These checks use no AI and never grade work.';

/** The papers Lulia can grade now: opened (turned in or not), and not graded as they stand (or graded with an older key). */
export function gradable(papers) {
  return (papers || []).filter((p) => GRADABLE.has(p.status));
}

/** The Drive files Google has not let Lulia open yet, for the chooser. */
export function filesToChoose(papers) {
  return [...new Set((papers || []).filter((p) => p.status === 'needs_file').flatMap((p) => p.file_ids || []))];
}

// Only verified answer changes or matched Forms responses can bypass the Classroom
// turn-in check. Merely opening a copy or starting to type is not a new submission.
export function newSubmissions(papers = [], detail) {
  const pending = [];
  const rest = [];
  for (const row of papers) {
    if (row.new_submission === 'new' || row.new_submission === 'resubmitted') pending.push(row);
    else rest.push(row);
  }
  const forms = isForm(detail) && detail.watch?.source === 'forms';
  const slides = detail?.kind === 'slides' && detail.watch?.source === 'slides';
  const current = pending.filter((p) => forms || (slides && p.direct_submission) || (p.turned_in && !p.returned));
  return {
    rows: pending.length ? [...pending, ...rest] : papers,
    toGrade: gradable(current),
    files: filesToChoose(current),
    resubmitted: pending.filter((p) => !p.direct_submission && p.new_submission === 'resubmitted').length,
  };
}

/** What the class list and the assignment say about the same checks, in the teacher's local time. */
export function watchSummary(watch, now = Date.now()) {
  if (!watch) return { active: false, status: '', checked: '' };
  const date = { month: 'short', day: 'numeric' };
  const active = !watch.consent_required && (watch.automatic || Date.parse(watch.until) > now);
  const source = watch.source === 'forms' ? ' Forms' : '';
  const status = watch.consent_required ? 'Waiting for permission to check answers'
    : watch.automatic ? 'Checking hourly'
    : active ? `Checking${source} until ${new Date(watch.until).toLocaleDateString(undefined, date)}`
    : watch.until ? 'Checks ended' : 'Checks stopped';
  const checked = watch.last_checked ? `Last checked ${new Date(watch.last_checked).toLocaleString(undefined, {
    ...date, hour: 'numeric', minute: '2-digit',
  })}` : '';
  return { active, status, checked };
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

/** Whether Classroom has this student's work as turned in (an older answer has no `turned_in`). */
export function turnedIn(row) {
  return typeof row?.turned_in === 'boolean' ? row.turned_in : row?.status !== 'not_turned_in';
}

/** A copy the student never turned in that Lulia can grade or has graded: the row says "Not turned in" by the name. */
export function notTurnedInCopy(row) {
  return !turnedIn(row) && row?.status !== 'not_turned_in';
}

// What a Forms quiz says where slides speak of a copy.
const FORM_STATES = {
  needs_file: { text: 'Lulia cannot open the Form', tone: 'amber' },
  no_response: { text: 'No response with this name', tone: 'amber' },
  not_turned_in: { text: 'No response yet', tone: 'grey' },
};

/** What a row says about a student's work: { text, tone }. `kind` is the assignment's ("form" or "slides"). */
export function rowState(row, result, kind) {
  if (result?.state === 'grading') return { text: 'Grading…', tone: 'teal' };
  if (result?.state === 'failed') return { text: result.why, tone: 'red' };
  if (row.status === 'needs_file' && kind === 'slides') return { text: 'Choose this copy', tone: 'amber' };
  if (row.direct_submission && row.status === 'changed') return { text: 'Changed since graded', tone: 'amber' };
  if (row.status === 'changed') return { text: turnedIn(row) ? 'Turned in again' : 'Changed since graded', tone: 'amber' };
  if (row.status === 'key_changed') return { text: 'Key changed', tone: 'amber' };
  if (row.paper) return STATES[row.paper.review_state] || STATES.needs_you;
  if (kind === 'form' && FORM_STATES[row.status]) return FORM_STATES[row.status];
  return {
    ready: turnedIn(row) ? { text: 'Turned in', tone: 'teal' } : { text: 'Ready to grade', tone: 'teal' },
    needs_file: { text: 'Choose this copy', tone: 'amber' },
    no_slides: { text: 'Nothing Lulia can read', tone: 'red' },
    blank: { text: 'Nothing typed yet', tone: 'grey' },
    not_turned_in: { text: 'Not turned in', tone: 'grey' },
  }[row.status] || { text: 'Not turned in', tone: 'grey' };
}

const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

/** One line over the list: who turned it in and what is graded. */
export function workSummary(papers) {
  const rows = papers || [];
  const graded = rows.filter((p) => p.paper).length;
  const approved = rows.filter((p) => p.paper?.review_state === 'approved').length;
  const parts = [`${rows.filter(turnedIn).length} of ${rows.length} turned in`, `${graded} graded`];
  if (approved) parts.push(`${approved} approved`);
  return parts.join(' · ');
}

/** The line under the summary when some copies were never turned in: they are graded too. Empty when none. */
export function notTurnedInLine(papers) {
  const rows = (papers || []).filter(notTurnedInCopy);
  if (!rows.length) return '';
  const blank = rows.filter((p) => p.status === 'blank').length;
  const line = rows.length === 1
    ? 'One student has a copy but has not turned it in.'
    : `${rows.length} students have copies but have not turned them in.`;
  if (!blank) return line;
  return `${line} ${blank === 1
    ? 'One copy has nothing typed, so it is not graded and that student stays not turned in.'
    : `${blank} copies have nothing typed, so they are not graded and those students stay not turned in.`}`;
}

/** How many of the papers Lulia can grade now are copies nobody turned in. */
export function notTurnedInToGrade(papers) {
  return gradable(papers).filter(notTurnedInCopy).length;
}

// The next one would be refused for the same reason: every assignment's (the connection, the class)...
const STOPS_ALL = new Set([
  'disabled', 'disconnected', 'reconnect', 'stale', 'drive_required', 'class_not_found', 'classroom_roster_required',
  'docs_off',
]);
// ...or only this assignment's.
const STOPS = new Set([
  ...STOPS_ALL, 'unlinked_course', 'not_ours', 'no_questions', 'assignment_not_found', 'setup_needed', 'not_set_up',
  'waiting', 'notice', 'choose', 'daily_limit', 'off',                       // feedback on writing
]);

export function stopsTheRest(error, code) {
  return !error?.status || error.status === 401 || STOPS.has(code);
}

/** Whether a failure means nothing else can be done now, whatever the assignment. */
export function stopsAll(error, code) {
  return !error?.status || error.status === 401 || STOPS_ALL.has(code);
}

/**
 * Grades the rows a few at a time. `grade(row)` returns what the server stored; `readError(error)`
 * gives { code, message }; `report(id, result)` hears about each. Stops when `stopped()` says so, or
 * when an error means the rest would fail too; what was not tried is left alone. With `group(row)`
 * (several assignments at once), a failure that belongs to one assignment leaves only that one's
 * other rows, kept in `closed` as {group: {why, code, left}}; the rest go on.
 */
export async function gradeEach(rows, { grade, readError, report, stopped = () => false, limit = 3, group = null }) {
  const results = {};
  const queue = [...rows];
  const closed = {};
  let ended = null;
  function close(name, result) {
    closed[name] = closed[name] || { why: result.why, code: result.code, left: 0 };
    for (let i = queue.length - 1; i >= 0; i -= 1) {
      if (group(queue[i]) === name) { queue.splice(i, 1); closed[name].left += 1; }
    }
  }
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
        if (group && !stopsAll(error, code)) {
          if (stopsTheRest(error, code)) close(group(row), result);
        } else if (stopsTheRest(error, code)) ended = ended || result;
      }
      results[row.id] = result;
      report(row.id, result);
    }
  }
  await Promise.all(Array.from({ length: Math.min(limit, rows.length) }, worker));
  return { results, ended, left: queue.length, closed };
}

/** What happened, in a sentence, when the grading ends. */
export function gradedSummary({ results, ended, left, closed = {} }) {
  const all = Object.values(results);
  const shut = Object.values(closed).reduce((sum, c) => sum + c.left, 0);
  const done = all.filter((r) => r.state === 'done' && r.status !== 'unchanged' && r.status !== 'blank');
  const same = all.filter((r) => r.state === 'done' && r.status === 'unchanged').length;
  const blank = all.filter((r) => r.state === 'done' && r.status === 'blank').length;
  const failed = all.filter((r) => r.state === 'failed').length;
  const flagged = done.filter((r) => r.paper?.review_state === 'needs_you').length;
  const parts = [];
  if (done.length) parts.push(`${plural(done.length, 'paper', 'papers')} graded${flagged ? `, ${flagged} of them ${flagged === 1 ? 'needs' : 'need'} you` : ''}.`);
  if (same) parts.push(`${plural(same, 'paper has', 'papers have')} not changed since ${same === 1 ? 'it was' : 'they were'} graded.`);
  if (blank) parts.push(`${plural(blank, 'copy', 'copies')} not turned in had nothing typed, so ${blank === 1 ? 'it was' : 'they were'} not graded.`);
  if (failed) parts.push(`${plural(failed, 'paper was', 'papers were')} not graded.`);
  if (shut) parts.push(`${plural(shut, 'paper was', 'papers were')} left where an assignment could not be graded; it says why below.`);
  if (left) parts.push(ended ? `Lulia stopped before the other ${left}: ${ended.why}` : `${left} left to grade.`);
  return parts.join(' ') || 'Nothing to grade.';
}

/** What a teacher calls their own: "Your own slides" or "Your own Form". */
const ownWords = (item) => (isForm(item) ? 'Your own Form' : 'Your own slides');

/** A line under an assignment in the list: what it waits for, or how far grading has got. */
export function workLine(item) {
  if (item.kind === 'doc') return 'Writing · draft feedback';
  if (item.setup === 'needed') return `${ownWords(item)} · set up grading first`;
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
      // A question of a Form with choices: its key is the choices ticked (the server writes the answer from them).
      ...(box.options?.length ? { answers: changed.answers ?? box.answers ?? [] } : {}),
    };
  }));
}

/** The choices ticked after a press on one: only that one for a question with one answer, unless its Form takes several. */
export function tickChoice(answers, option, several) {
  if (!several) return [option];
  return answers.includes(option) ? answers.filter((a) => a !== option) : [...answers, option];
}

/** Why the key cannot be saved yet, or ''. `kind` is the setup's ("form" or "slides"). */
export function keyProblem(boxes, kind) {
  const word = kind === 'form' ? 'question' : 'box';
  const graded = boxes.filter((b) => b.graded);
  if (!graded.length) return `Grade at least one ${word}.`;
  const empty = graded.find((b) => (b.answers ? !b.answers.length : !b.answer.trim()));
  if (!empty) return '';
  return empty.answers ? `Pick the right answer for question ${empty.number}, or untick the question.`
    : `Give ${word} ${empty.number} an answer, or untick it.`;
}

/** "9 boxes graded, 12 points" for the key. */
export function keySummary(boxes, kind) {
  const graded = boxes.filter((b) => b.graded);
  const points = graded.reduce((sum, b) => sum + b.points, 0);
  const count = kind === 'form' ? plural(graded.length, 'question', 'questions') : plural(graded.length, 'box', 'boxes');
  return `${count} graded, ${plural(points, 'point', 'points')}.`;
}

// ---------------------------------------------------------------------------
// A Google Forms quiz: the responses Lulia could not place
// ---------------------------------------------------------------------------
/** The students a response can still be given to: the ones with no response of their own. */
export function withoutResponse(papers) {
  return (papers || []).filter((p) => !p.paper && ['not_turned_in', 'no_response'].includes(p.status));
}

/** Who a response says it is from, for the teacher to read. */
export function responseName(response) {
  return response?.name || response?.email || 'No name typed';
}

/** "4 responses are from 5th Science." for a Form given to more than one class, or ''. */
export function elsewhereLine(form) {
  return (form?.elsewhere || [])
    .map((e) => `${e.count} ${e.count === 1 ? 'response is' : 'responses are'} from students in ${e.class_name}.`).join(' ');
}

/** What happened when scores were sent to Classroom. */
export function scoresSummary(result) {
  const parts = [];
  if (result.sent) parts.push(`${plural(result.sent, 'score', 'scores')} sent to Classroom as ${result.sent === 1 ? 'a draft grade' : 'draft grades'}. Students see nothing until you return the work there.`);
  if (result.same) parts.push(`${plural(result.same, 'score was', 'scores were')} already there.`);
  return parts.join(' ') || 'No scores were sent.';
}

// ---------------------------------------------------------------------------
// Grade several (Phase 146): many Classroom assignments in one pass, with the same steps as one,
// in order: the teacher's own slides are set up (one chooser for every file), each key is checked,
// every student's copy is chosen, and then all of them are graded. Nothing is graded before its key
// is saved, and every grade is still a draft.
// ---------------------------------------------------------------------------
export const MAX_SEVERAL = 40;     // what the list shows for a class
const ID = /^[A-Za-z0-9_-]+$/;

/** An assignment's name in the address: "course.work". */
export function workKey(item) {
  return `${item.course_id}.${item.coursework_id}`;
}

/** The assignments an address names, in order, each once. Anything that is not a key is dropped. */
export function readKeys(text) {
  const keys = String(text || '').split(',').map((part) => part.trim())
    .filter((key) => { const [course, work, more] = key.split('.'); return ID.test(course || '') && ID.test(work || '') && more === undefined; });
  return [...new Set(keys)].slice(0, MAX_SEVERAL);
}

/** {course_id, coursework_id} of a key. */
export function splitKey(key) {
  const [course_id, coursework_id] = String(key).split('.');
  return { course_id, coursework_id };
}

/** What Select all ticks: every assignment with student work, turned in or only started. */
export function choosable(work) {
  return (work || []).filter((item) => item.kind !== 'doc' && (item.turned_in > 0 || item.started > 0 || item.responses > 0)).slice(0, MAX_SEVERAL);
}

function oncePer(items, by) {
  const seen = new Set();
  return items.filter((item) => { const k = by(item); if (seen.has(k)) return false; seen.add(k); return true; });
}

/**
 * Where each chosen assignment is: `setup` (the teacher's own slides, never set up), `keys` (a key
 * to check, once for assignments that share one) and `ready` (can be graded). Left-out ones are in none.
 */
export function severalStages(items, leftOut = {}) {
  const kept = (items || []).filter((item) => !leftOut[workKey(item)]);
  return {
    setup: kept.filter((item) => item.setup === 'needed'),
    keys: oncePer(kept.filter((item) => item.setup === 'key'), (item) => item.assignment_id || workKey(item)),
    ready: kept.filter((item) => !item.setup),
  };
}

/** One setup a file: assignments that give the same file share its key. */
export function setupRuns(items) {
  return oncePer((items || []).filter((item) => item.setup === 'needed'), (item) => item.file_id || workKey(item))
    .map((item) => ({ ...item, id: workKey(item) }));
}

/** The slides files of the assignments not set up, for one chooser. Google's chooser lists only the files Lulia cannot
 *  open yet, so the ones in `opened` are left out of it (Phase 147). */
export function setupFiles(items, opened = []) {
  const open = new Set(opened || []);
  return [...new Set((items || []).filter((item) => item.setup === 'needed' && item.file_id && !isForm(item)).map((item) => item.file_id))]
    .filter((id) => !open.has(id));
}

/** The teacher's own Forms not set up that Lulia cannot open yet. Classroom often gives only the link students open,
 *  which names no file in Drive, so these are asked for by title. */
export function setupForms(items, opened = []) {
  const open = new Set(opened || []);
  return setupRuns((items || []).filter(isForm)).filter((item) => !item.file_id || !open.has(item.file_id));
}

/** How to select several files in Google's chooser, which has no Select all. Nothing for one file. */
export function chooserTip(count) {
  if (!(count > 1)) return '';
  return count === 2
    ? 'Click one, then hold Shift and click the other.'
    : 'Click the first, then hold Shift and click the last, or hold Ctrl (⌘ on a Mac) and click each one.';
}

// A setup that failed for one of these will fail again: the assignment is left out, saying why.
const NOT_SETTABLE = new Set(['no_boxes', 'not_slides', 'not_ours', 'assignment_not_found', 'unlinked_course']);

/** After the setups ran: which to leave out and why, and which Lulia still cannot open. */
export function setupOutcome(results) {
  const leftOut = {};
  const unopened = [];
  let made = 0;
  for (const [key, result] of Object.entries(results || {})) {
    if (result.state === 'done') made += 1;
    else if (result.code === 'needs_file' || result.code === 'different_form') unopened.push(key);
    else if (NOT_SETTABLE.has(result.code)) leftOut[key] = result.why;
  }
  return { leftOut, unopened, made };
}

/** A list in parts of `size`: Google's chooser is opened on at most that many files at once. */
export function inParts(list, size) {
  const out = [];
  for (let i = 0; i < (list || []).length; i += size) out.push(list.slice(i, i + size));
  return out;
}

/** Every paper that can be graded now, across the assignments, each carrying its assignment's key. */
export function severalRows(details, order = Object.keys(details || {})) {
  return order.flatMap((key) => gradable(details?.[key]?.papers)
    .map((row) => ({ ...row, id: `${key}.${row.id}`, key, submission: row.id })));
}

/** Every student's copy Google has not let Lulia open yet, across the assignments. */
export function severalFiles(details) {
  return [...new Set(Object.values(details || {}).filter((detail) => !isForm(detail)).flatMap((detail) => filesToChoose(detail?.papers)))];
}

/** Drafts with nothing flagged, across the assignments. */
export function severalApprovable(details) {
  return Object.values(details || {}).flatMap((detail) => approvable(detail?.papers));
}

/** What a chosen assignment's line says: { text, tone }. */
export function severalLine(item, { detail, failed, closed, leftOut, notGraded = 0 } = {}) {
  if (leftOut) return { text: leftOut === true ? 'Left out' : `Left out: ${leftOut}`, tone: 'grey' };
  if (failed) return { text: failed, tone: 'red' };
  if (item.setup === 'needed') return { text: `${ownWords(item)} · set up first`, tone: 'amber' };
  if (item.setup === 'key') return { text: 'Check the key', tone: 'amber' };
  if (closed) return { text: `Stopped: ${closed.why}`, tone: 'red' };
  if (!detail) return { text: isForm(item) ? 'Reading the responses…' : 'Reading the copies…', tone: 'grey' };
  const papers = detail.papers || [];
  const parts = [workSummary(papers)];
  const closedForm = isForm(detail) && detail.form?.opened === false;
  const toChoose = closedForm ? 0 : papers.filter((p) => p.status === 'needs_file').length;
  const loose = detail.form?.loose?.length || 0;          // responses whose student only the teacher can say
  const toGrade = gradable(papers).length;
  const needsYou = papers.filter((p) => p.paper?.review_state === 'needs_you').length;
  // A copy nobody turned in is graded with the rest, and the line says so: "13 of 21 turned in" alone reads as 13.
  const late = notTurnedInToGrade(papers);
  const lateNote = !late ? '' : late === toGrade ? ', not turned in' : `, ${late} of them not turned in`;
  if (closedForm) parts.push('Lulia cannot open the Form: open it to choose it again');
  if (loose) parts.push(`${plural(loose, 'response', 'responses')} to place: open it`);
  if (toChoose) parts.push(`${plural(toChoose, 'copy', 'copies')} to choose`);
  if (toGrade) parts.push(`${toGrade} to grade${lateNote}`);
  if (needsYou) parts.push(`${needsYou} ${needsYou === 1 ? 'needs' : 'need'} you`);
  if (notGraded) parts.push(`${notGraded} not graded: open it to see why`);
  return { text: parts.join(' · '), tone: notGraded || needsYou || closedForm || loose ? 'amber' : toChoose || toGrade ? 'teal' : 'green' };
}

/**
 * Under Grade several's button: how many of the papers it grades were never turned in, so a teacher who
 * reads "13 of 21 turned in" knows the other copies are graded too. Empty when every one was turned in.
 */
export function severalNotTurnedInLine(details) {
  const rows = Object.values(details || {}).flatMap((detail) => gradable(detail?.papers));
  const late = rows.filter(notTurnedInCopy).length;
  if (!late) return '';
  const head = rows.length === 1 ? 'This copy was not turned in.'
    : late === rows.length ? `None of these ${late} copies was turned in.`
      : `${late} of these ${rows.length} ${late === 1 ? 'was' : 'were'} not turned in.`;
  return `${head} Lulia grades a copy as it is now. One with nothing typed in it is not graded.`;
}

/** In the list of assignments, after "13 of 21 turned in": the students who opened their copy and never turned it in,
 *  or how many responses a Forms quiz has (students often send a Form and never press Mark as done). */
export function openedNote(item) {
  if (isForm(item)) return item.responses == null ? '' : ` · ${plural(item.responses, 'response', 'responses')}`;
  return item?.started > 0 ? ` · ${item.started} more opened it` : '';
}
