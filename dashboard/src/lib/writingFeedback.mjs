// Feedback on writing in Google Docs: what the page works out for itself. The server decides what may be read, drafted
// and sent; nothing here is a rule of its own.
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

export const isDoc = (thing) => thing?.kind === 'doc';
export const MAX_COMMENT = 1000;
export const NOTICE = 'Lulia sends this writing to its AI provider with the names on your class list hidden. It cannot catch every name. Nothing reaches a student until you press Send.';
export const UNTIL_RETURNED = 'Students see comments on turned-in work after you return it in Classroom.';

/** What to look for, as the form starts: this assignment's choices, the class's last ones, else the first kind with everything ticked. */
export function startChoices(page) {
  const options = page?.options || [];
  const saved = page?.settings;
  if (saved && options.some((o) => o.id === saved.kind)) return { own: '', rubric: '', spelling: false, ...saved, looks: [...(saved.looks || [])] };
  const first = options[0];
  return { kind: first?.id || '', looks: (first?.looks || []).map((l) => l.id), own: '', rubric: '', spelling: false };
}

/** Another kind of writing has its own list, so everything on it is ticked. */
export function withKind(options, choices, kind) {
  const option = (options || []).find((o) => o.id === kind);
  return option ? { ...choices, kind, looks: option.looks.map((l) => l.id) } : choices;
}

/** Why the choices cannot be saved yet, or ''. */
export function choicesProblem(choices) {
  if (!choices?.kind) return 'Choose the kind of writing.';
  if (!choices.looks?.length && !choices.own?.trim() && !choices.rubric?.trim()) return 'Tick at least one thing to look for, or write your own.';
  return '';
}

/** "Opinion · looking for a clear opinion, reasons, an ending" */
export function choicesLine(page) {
  const option = (page?.options || []).find((o) => o.id === page?.settings?.kind);
  if (!option) return '';
  const names = option.looks.filter((l) => page.settings.looks.includes(l.id)).map((l) => l.label.toLowerCase());
  if (page.settings.own) names.push(`“${page.settings.own}”`);
  if (page.settings.rubric) names.push('your rubric');
  if (page.settings.spelling) names.push('spelling');
  return `${option.label} · looking for ${names.join(', ')}`;
}

/** The Docs Google has not let Lulia open yet: the class's own first, then the students'. */
export function docsToChoose(page) {
  const students = (page?.papers || []).filter((p) => p.status === 'needs_file').flatMap((p) => p.file_ids || []);
  return [...new Set([...(page?.doc && !page.doc.opened ? [page.doc.id] : []), ...students])];
}

const AGAIN = new Set(['stopped']);

/** Papers one press of Draft reads: ones Lulia can open that have no draft yet, turned-in work before the rest. A paper
 *  the student changed since is the teacher's to draft again, one at a time, because it takes the place of comments
 *  they may have edited. */
export function toDraft(papers) {
  const all = (papers || []).filter((p) => p.matched !== false && p.status === 'ready' && (!p.feedback || AGAIN.has(p.feedback.state)));
  const turnedIn = all.filter((p) => p.turned_in);
  return turnedIn.length ? turnedIn : all;
}

export function draftLabel(papers) {
  return `Draft feedback for ${plural(papers.length, 'paper', 'papers')}${papers.some((p) => p.turned_in) ? '' : ' not turned in yet'}`;
}

/** Papers "Send the N I have read" sends: opened by the teacher, with something to send and a place for all of it. */
export function toSend(papers) {
  return (papers || []).filter((p) => p.feedback?.opened && ['drafted', 'taken_back', 'sent', 'unsure'].includes(p.feedback.state)
    && p.feedback.waiting > 0 && !p.feedback.unplaced && !p.feedback.forgotten);
}

const NOT_YET = { not_started: 'Not started', no_doc: 'No Google Doc in this work', needs_file: 'Choose this Doc in Google Drive' };

/** One line and a colour for a student's row. `result` is what just happened to it on this page. */
export function paperState(paper, result) {
  if (result?.state === 'working') return { text: result.text || 'Reading…', tone: 'teal' };
  if (result?.state === 'failed') return { text: result.why, tone: 'red' };
  const f = paper.feedback;
  const changed = paper.changed ? ' · the student has changed it since' : '';
  switch (f?.state) {
    case 'drafted': return { text: `${f.opened ? 'You have read this' : 'Ready for you to read'}${changed}`, tone: f.opened ? 'teal' : 'amber' };
    case 'read_yourself': return { text: 'Please read this one yourself', tone: 'red' };
    case 'sent': return { text: `${plural(f.sent, 'comment', 'comments')} sent${f.waiting ? `, ${f.waiting} not sent` : ''}${changed}`, tone: f.waiting ? 'amber' : 'green' };
    case 'taken_back': return { text: 'Comments taken back', tone: 'grey' };
    case 'unsure': return { text: 'Google did not answer. Send it again to finish.', tone: 'red' };
    case 'drafting': return { text: 'Being read in another window', tone: 'teal' };
    case 'sending': return { text: 'Being sent in another window', tone: 'teal' };
    default:
  }
  if (paper.matched === false) return { text: 'Not on this class’s list', tone: 'grey' };
  if (paper.status !== 'ready') return { text: NOT_YET[paper.status] || '', tone: paper.status === 'needs_file' ? 'amber' : 'grey' };
  return { text: paper.turned_in ? 'Turned in' : 'Not turned in yet', tone: 'grey' };
}

/** "12 of 21 turned in · 8 drafted · 3 sent" */
export function writingSummary(papers) {
  const all = papers || [];
  const parts = [`${all.filter((p) => p.turned_in).length} of ${all.length} turned in`];
  const drafted = all.filter((p) => ['drafted', 'taken_back', 'read_yourself'].includes(p.feedback?.state)).length;
  const sent = all.filter((p) => p.feedback?.state === 'sent').length;
  if (drafted) parts.push(`${drafted} for you to read`);
  if (sent) parts.push(`${sent} sent`);
  return parts.join(' · ');
}

/** What happened when several were drafted, in a sentence. */
export function draftedLine({ results, ended, left }) {
  const all = Object.values(results);
  const finished = all.filter((r) => r.state === 'done');
  const alone = finished.filter((r) => r.feedback?.state === 'read_yourself').length;
  const done = finished.length - alone;
  const failed = all.length - finished.length;
  const parts = [];
  if (alone) parts.push(`Please read ${plural(alone, 'paper', 'papers')} yourself, marked below. Lulia drafted nothing for ${alone === 1 ? 'it' : 'them'}.`);
  if (done) parts.push(`${plural(done, 'paper is', 'papers are')} ready for you to read.`);
  if (failed && !(ended && failed === 1)) parts.push(`${plural(failed, 'paper was', 'papers were')} not drafted; it says why beside each.`);
  if (ended) parts.push(ended.why);
  if (left) parts.push(`${left} left.`);
  return parts.join(' ') || 'Nothing to draft.';
}

export function sentLine(results) {
  const all = Object.values(results);
  const sent = all.filter((r) => r.state === 'done' && r.sent_now);
  const kept = all.filter((r) => r.state === 'done' && r.left_now).length;
  const failed = all.filter((r) => r.state === 'failed').length;
  const parts = [sent.length ? `Comments sent to ${plural(sent.length, 'student', 'students')}. ${UNTIL_RETURNED}` : 'Nothing was sent.'];
  if (kept) parts.push(`${plural(kept, 'paper has', 'papers have')} a comment that needs a new place.`);
  if (failed) parts.push(`${plural(failed, 'paper was', 'papers were')} not sent; it says why beside each.`);
  return parts.join(' ');
}

/** The number each comment carries on the page and in the writing: 1, 2, 3 in the order they stand in the writing. */
export function numbered(items) {
  const spots = (items || []).filter((i) => !i.note && i.p && i.at).sort((a, b) => a.p - b.p || a.at[0] - b.at[0]);
  return Object.fromEntries(spots.map((i, n) => [i.id, n + 1]));
}

/**
 * A line of writing in pieces, each with the comments that stand on it, so quoted words can be marked even where two
 * comments overlap: [{start, text, ids}].
 */
export function pieces(text, n, items) {
  const spots = (items || []).filter((i) => i.p === n && i.at && i.at[1] > i.at[0]);
  const cuts = [...new Set([0, text.length, ...spots.flatMap((i) => i.at)])].filter((c) => c >= 0 && c <= text.length).sort((a, b) => a - b);
  return cuts.slice(0, -1).map((start, i) => ({
    start, text: text.slice(start, cuts[i + 1]), ids: spots.filter((s) => s.at[0] <= start && s.at[1] >= cuts[i + 1]).map((s) => s.id),
  }));
}

/** The sentence round a click, for a teacher who clicks instead of dragging over the words. */
export function sentenceAt(text, offset) {
  const ends = [...text.matchAll(/[.!?]+["'”’)]*(?=\s|$)/g)].map((m) => m.index + m[0].length);
  const end = ends.find((e) => e >= offset) ?? text.length;
  let start = ends.filter((e) => e < end && e <= offset).pop() ?? 0;
  while (start < end && /\s/.test(text[start])) start += 1;
  return [start, end];
}

/** An id for a comment the teacher adds, kept by the server so that saving twice adds it once. */
export function newId(random = Math.random) {
  return `t${Array.from({ length: 8 }, () => Math.floor(random() * 36).toString(36)).join('')}`;
}

/** What is sent to be saved: only what a teacher can change. */
export function asSaved(items) {
  return items.map((i) => ({ id: i.id, note: Boolean(i.note), on: i.on !== false, text: i.text, p: i.p ?? null, at: i.p && i.at ? i.at : null }));
}

/** What stops this paper from being sent, or ''. */
export function sendProblem(items) {
  const going = (items || []).filter((i) => !i.sent && i.on !== false && i.text.trim());
  if (!going.length) return 'There is no comment to send.';
  const lost = going.filter((i) => !i.note && !i.at).length;
  if (lost) return `Choose the place for ${lost === 1 ? 'one comment' : `${lost} comments`} first, or remove ${lost === 1 ? 'it' : 'them'}.`;
  if (going.some((i) => i.text.length > MAX_COMMENT)) return `A comment can be up to ${MAX_COMMENT.toLocaleString('en-US')} characters.`;
  return '';
}

/** The next paper to read after this one, going round once: one that is drafted and not opened yet. */
export function nextToRead(papers, id) {
  const all = papers || [];
  const from = all.findIndex((p) => p.id === id) + 1;
  return [...all.slice(from), ...all.slice(0, from)].find((p) => p.id !== id && p.feedback?.state === 'drafted' && !p.feedback.opened) || null;
}
