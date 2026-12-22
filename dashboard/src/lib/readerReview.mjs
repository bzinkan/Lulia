import { allowsReaderAction } from './readerActions.mjs';

// Narrow to reviewed fields. Local checkbox and parsing state must never reach the API.
export function pageSelection(rows) {
  const included = rows.filter(row => !row.skip);
  if (!included.length || included.some(row => row.truncated || row.unreadable || !row.text?.trim())
      || included.reduce((total, row) => total + row.text.length, 0) > 20000) return null;
  return included.map(({ id, text }) => ({ id, text: text.trim() }));
}

// One line for text the teacher already checked in Reader, so they don't check it twice.
export function sourceSummary(rows, kind, attribution) {
  const unit = kind === 'selection' ? 'passage' : 'paragraph';
  const kept = rows.filter(row => !row.skip).length;
  if (!kept) return 'No ' + unit + ' is checked';
  return (kept < rows.length ? kept + ' of ' : '') + rows.length + ' ' + unit + (rows.length === 1 ? '' : 's')
    + (attribution ? ' from ' + attribution : '');
}

export function matchingLesson(shelf, ref) {
  if (!ref) return null;
  const [program, lesson] = ref.split('/');
  const link = 'https://www.hmhco.com/ui/#/allResources/' + program + '/pCID/' + lesson;
  const matches = (shelf?.units || []).flatMap(unit => (unit.lessons || [])
    .filter(item => item.hmh_url === link).map(item => ({ ...item, program: unit.program, unit: unit.label })));
  return matches.length === 1 ? matches[0] : null;
}

export function readerTurn(source, classId, { focus = '', level = 'all', count, lesson }) {
  const { kind, action, title, attribution } = source;
  if (!classId || !allowsReaderAction(kind, action) || action === 'lesson_plan'
      || !['lesson', 'article', 'pdf', 'selection'].includes(kind)) return null;
  if (kind === 'lesson' && lesson?.key) {
    // A book replacement can reuse unit.lesson numbers. Resolve the exact publisher reference.
    const ref = source.ref?.split('/')[1];
    if (!ref || !/^[A-Fa-f0-9]{32}$/.test(ref)) return null;
    return { action: 'from_lesson', class_id: classId, lesson_key: ref, template_id: action };
  }
  const blocks = pageSelection(source.blocks);
  if (!title.trim() || (!blocks && (kind !== 'lesson' || source.blocks.length))) return null;
  const draft = ['explain','simplify'].includes(action);
  return { action: 'from_reader', class_id: classId, reader_source: {
    kind, action, title: title.trim(), attribution, blocks: blocks || [], focus: focus.trim(),
    ...(action === 'differentiate' ? { level } : {}),
  }, ...(!draft && count ? { question_count: Number(count) } : {}) };
}

export function readerPlan(classId, title, objective, day, minutes) {
  return { class_id: classId, title: title.trim(), objective: objective.trim(), day, minutes: Number(minutes) };
}
