export function canEditVisuals(assignment, room) {
  return Boolean(assignment?.status === 'complete' && assignment.output_template_id === 'worksheet'
    && assignment.editor?.can_edit && assignment.editor.visual_items?.length
    && (!assignment.plan_id || assignment.editor.visual_scope === 'pack')
    && !assignment.file_paths?.source && assignment.student_html && !assignment.trust?.release_blocked
    && (assignment.class_id || null) === (room || null));
}

// Never send question text, answer fields, image bytes, external URLs or teacher-written prompts.
export function visualChange(assignment, threadId, number, action, review) {
  const item = assignment?.editor?.visual_items?.find(q => q.number === number);
  const selected = item?.actions.find(change => change.id === action);
  if (!selected) return null;
  if (assignment.plan_id && (threadId || assignment.editor.visual_scope !== 'pack')) return null;
  return {
    class_id: assignment.class_id || null, number, action,
    ...(assignment.plan_id ? { plan_id: assignment.plan_id } : {}),
    ...(threadId ? { thread_id: threadId } : {}),
    ...(!review && selected.uses_ai === true ? { confirm_ai: true } : {}),
    ...(review ? { review } : {}),
  };
}
