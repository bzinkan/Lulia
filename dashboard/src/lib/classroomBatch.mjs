// Sending several materials to Google Classroom at once (Phase 125). Plain functions, so the
// page and the tests share them. Every material becomes its own private draft, one after
// another, through the same route a single one uses: a draft is never made twice.

const DAYS = { mon: 'Monday', tue: 'Tuesday', wed: 'Wednesday', thu: 'Thursday', fri: 'Friday' };

/** The pack's finished student materials. A teacher guide has no Classroom copy (Phase 119). */
export function sendable(items) {
  return (items || []).filter((item) => item.assignment_id && item.status === 'complete' && item.template !== 'teacher_guide');
}

/** "Monday" for a pack item's day, or ''. */
export function dayOf(item) {
  return DAYS[String(item?.day || '').toLowerCase().slice(0, 3)] || '';
}

/**
 * What the window shows for each pack item in the course chosen: 'ready', 'sent' (this version
 * already has a draft there), 'check' (Google never confirmed one) or 'blocked', with why.
 */
export function batchRows(items, choices, courseId) {
  const found = new Map((choices?.materials || []).map((material) => [material.assignment_id, material]));
  return sendable(items).map((item) => {
    const material = found.get(item.assignment_id);
    const attachments = (material?.attachments || []).filter((attachment) => !attachment.disabled);
    const draft = (material?.drafts || []).find((entry) => entry.course_id === courseId);
    const row = {
      id: item.assignment_id, template: item.template, day: dayOf(item),
      title: material?.title || item.title || 'Material', version: material?.version ?? null,
      attachments, url: null, why: '',
    };
    if (!material || material.problem) return { ...row, state: 'blocked', why: material?.problem || 'Lulia could not read this one.' };
    if (draft?.status === 'created') return { ...row, state: 'sent', url: draft.url };
    if (draft) return { ...row, state: 'check' };
    if (!attachments.length) {
      return {
        ...row, state: 'blocked',
        why: choices.drive_ready ? 'It has no student copy to attach.'
          : 'Connect Google Drive in Settings, with the same Google account, to attach it.',
      };
    }
    return { ...row, state: 'ready' };
  });
}

/** What starts ticked: the student slides, which are made for Classroom; in a pack with none, everything
 * ready. Once the slides are sent, the sheets the teacher prints are not ticked in their place. */
export function firstTicks(rows) {
  const slides = rows.filter((row) => row.template === 'student_slides');
  return (slides.length ? slides : rows).filter((row) => row.state === 'ready').map((row) => row.id);
}

// The next one would be refused for the same reason.
const STOPS = new Set(['disabled', 'disconnected', 'reconnect', 'stale', 'classroom_write_required', 'unlinked_course']);

/** Whether an error means none of the rest can be sent either. */
export function stopsTheRest(error, code) {
  return !error?.status || error.status === 401 || STOPS.has(code);
}

/**
 * Sends the rows one after another. `send(row)` returns Google's receipt; `readError(error)`
 * gives { code, message }; `report(id, result)` hears about each. Stops early when `stopped()`
 * says so, or when an error means the rest would fail too; what was not tried is left alone.
 */
export async function sendEach(rows, { send, readError, report, stopped = () => false }) {
  const results = {};
  const note = (id, result) => { results[id] = result; report(id, result); };
  for (const row of rows) {
    if (stopped()) break;
    report(row.id, { state: 'sending' });
    try {
      const receipt = await send(row);
      note(row.id, { state: 'sent', url: receipt?.url || null, existing: receipt?.status === 'existing' });
    } catch (error) {
      const { code, message } = readError(error);
      note(row.id, code === 'draft_uncertain' ? { state: 'check' } : { state: 'failed', code, why: message });
      if (stopsTheRest(error, code)) break;
    }
  }
  return results;
}

/** The line under the list when sending ends. `tried` is how many were asked for. */
export function batchSummary(results, tried) {
  const all = Object.values(results);
  const made = all.filter((result) => result.state === 'sent' && !result.existing).length;
  const there = all.filter((result) => result.state === 'sent' && result.existing).length;
  const check = all.filter((result) => result.state === 'check').length;
  const failed = all.filter((result) => result.state === 'failed').length;
  const left = tried - all.length;
  const parts = [];
  if (made) parts.push(`${made} draft${made === 1 ? '' : 's'} ready in Classroom`);
  if (there) parts.push(`${there} already there`);
  if (check) parts.push(`${check} to check in Classroom`);
  if (failed) parts.push(`${failed} not sent`);
  if (left) parts.push(`${left} not tried`);
  return parts.length ? `${parts.join(', ')}.` : '';
}
