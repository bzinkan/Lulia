// A layout request is a patch to one question. Never send HTML, drawing data, words or a key.
export function layoutPatch(item, values) {
  if (!item) return {};
  const allowed = ['space'];
  if (item.sizes.length) allowed.push('size');
  if (item.labels_available) allowed.push('labels');
  if (item.art_available) allowed.push('art');
  return Object.fromEntries(allowed.filter(field => values[field] !== undefined && values[field] !== item.settings[field])
    .map(field => [field, values[field]]));
}

export function canAdjustLayout(assignment, room) {
  return Boolean(assignment?.status === 'complete' && assignment.output_template_id === 'worksheet'
    && assignment.editor?.can_edit && !assignment.file_paths?.source && !assignment.plan_id
    && assignment.student_html && !assignment.trust?.release_blocked
    && (assignment.class_id || null) === (room || null));
}
