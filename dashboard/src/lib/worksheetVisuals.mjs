import { supportProfiles } from './lessonCollection.mjs';

export function canEditVisuals(assignment, room) {
  return Boolean(assignment?.status === 'complete' && assignment.output_template_id === 'worksheet'
    && assignment.editor?.can_edit && assignment.editor.visual_items?.length
    && (!assignment.plan_id || assignment.editor.visual_scope === 'pack')
    && !assignment.file_paths?.source && assignment.student_html && !assignment.trust?.release_blocked
    && (assignment.class_id || null) === (room || null));
}

export function editorLabel(items) {
  const actions = items.flatMap(item => item.actions);
  const space = a => a.id.startsWith('space_');
  if (actions.every(space)) return 'Edit answer space';
  return actions.some(space) ? 'Edit visuals & answer space' : 'Edit visuals';
}

// Only the arrow buttons call this. Keep the question menu and change choices native.
export function visualQuestionKey(items, index, event) {
  if (event.ctrlKey || event.metaKey || event.altKey || event.shiftKey || event.defaultPrevented
      || event.isComposing) return null;
  let next;
  switch (event.key) {
    case 'ArrowLeft': next = index - 1; break;
    case 'ArrowRight': next = index + 1; break;
    case 'Home': next = 0; break;
    case 'End': next = items.length - 1; break;
    default: return null;
  }
  return next === index ? null : items[next]?.number ?? null;
}

const text = value => typeof value === 'string' && value.trim().length > 0;
const itemNumber = n => Number.isSafeInteger(n) && n > 0;

function descriptions(page) {
  // These are the server's student-safe transcripts, never image prompts, HTML, or answer fields.
  const plain = value => text(value) && !/[<>]/.test(value) ? value.trim() : '';
  return {
    beforeDescription: plain(page.original_student_description),
    afterDescription: plain(page.student_description),
  };
}

// Only student pages from this response enter the comparison. A shortened list could hide a
// linked version from the teacher, so do not offer a partial review or a partial save.
export function visualPreview(assignment, number, action, result) {
  const pack = Boolean(assignment?.plan_id);
  const count = assignment?.editor?.visual_support_count ?? 0;
  const supports = result?.support_previews ?? [];
  const before = result?.original_student_html ?? (count ? null : assignment?.student_html);
  if (!itemNumber(number) || !text(result?.review) || !text(result.student_html) || !text(before)
      || result.student_html === before
      || !Array.isArray(supports) || supports.length !== count || (count && !pack)
      || !assignment.editor?.visual_items?.find(q => q.number === number)?.actions.some(a => a.id === action)) {
    return null;
  }
  const copies = [{
    id: 'class', label: pack ? 'Class worksheet' : 'Student worksheet', changed: true,
    number, before, after: result.student_html, ...descriptions(result),
  }];
  for (const copy of supports) {
    if (!text(copy?.profile) || !Object.hasOwn(supportProfiles, copy.profile) || copies.some(c => c.id === copy.profile)
        || !text(copy.label) || !text(copy.original_student_html) || !text(copy.student_html)) return null;
    const changed = copy.status === 'changed';
    if (changed !== (copy.student_html !== copy.original_student_html)) return null;
    if (changed ? copy.number !== number
      : copy.status !== 'skipped' || copy.number !== null || !text(copy.reason)) return null;
    copies.push({
      id: copy.profile, label: copy.label, changed, number: copy.number,
      reason: changed ? '' : copy.reason, before: copy.original_student_html, after: copy.student_html,
      ...(changed && descriptions(copy)),
    });
  }
  return {
    assignment: assignment.assignment_id, number, action, review: result.review, copies,
    changed: copies.filter(c => c.changed).length,
  };
}

// Never send question text, answer fields, image bytes, external URLs or teacher-written prompts.
export function visualChange(assignment, threadId, number, action, review, reviewedProfiles = []) {
  const item = assignment?.editor?.visual_items?.find(q => q.number === number);
  const selected = item?.actions.find(change => change.id === action);
  if (!selected) return null;
  if (assignment.plan_id && (threadId || assignment.editor.visual_scope !== 'pack')) return null;
  const count = assignment.editor.visual_support_count ?? 0;
  if (review && (!text(review) || reviewedProfiles.length !== count
      || (count && !assignment.plan_id) || new Set(reviewedProfiles).size !== count
      || reviewedProfiles.some(id => !Object.hasOwn(supportProfiles, id)))) return null;
  return {
    class_id: assignment.class_id || null, number, action,
    ...(assignment.plan_id ? { plan_id: assignment.plan_id } : {}),
    ...(threadId ? { thread_id: threadId } : {}),
    ...(!review && selected.uses_ai === true ? { confirm_ai: true } : {}),
    ...(review ? { review } : {}),
    ...(review && count ? { reviewed_profiles: reviewedProfiles } : {}),
  };
}

// Only one proposal lives in the editor, never in local storage or the URL.
// A replacement worksheet, changed class or sign-in ends that editor session.
export function visualEditorScope(assignment, threadId, epoch) {
  return JSON.stringify([epoch, assignment.assignment_id, assignment.class_id, assignment.plan_id,
    threadId, assignment.updated_at, assignment.editor?.visual_scope, assignment.editor?.visual_support_count]);
}

// Mirror worksheet_visuals.proposed's 30-minute limit for returning to a
// preview. The server still checks the exact source, all copies and expiry at save.
export function canResumeVisual(draft, assignment, threadId, epoch, now = Date.now()) {
  const preview = draft?.preview;
  if (!preview || !Number.isFinite(draft.receivedAt)
      || preview.assignment !== assignment.assignment_id || !text(preview.review)
      || draft.scope !== visualEditorScope(assignment, threadId, epoch)) return false;
  const age = now - draft.receivedAt;
  return age >= 0 && age < 30 * 60_000 &&
    !!visualChange(assignment, threadId, preview.number, preview.action);
}

// The class worksheet and every adapted version, including omissions, are one reviewed change.
export function reviewedChange(assignment, threadId, preview, checked) {
  if (!preview?.copies?.length || !text(preview.review) || preview.assignment !== assignment.assignment_id) return null;
  if (preview.copies.length > 1 && !preview.copies.every(copy => checked.includes(copy.id))) return null;
  return visualChange(assignment, threadId, preview.number, preview.action, preview.review,
    preview.copies.slice(1).map(copy => copy.id));
}
