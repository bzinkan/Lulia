// What each kind of material is called and its colour, everywhere a material is listed (Phase 154). A kind is said in
// words with its own icon (components/MaterialBadge.jsx): the one-letter badges had a worksheet as W and a warm-up as
// U, and Brian could not tell them apart. The kinds are the server's (tools/class_materials.kind_of): change both.

export const KINDS = {
  warm_up:         { label: 'Warm-up',         colour: '#C9822B', group: 'warm_up' },
  teacher_guide:   { label: 'Teacher guide',   colour: '#2F7F8C', group: 'guide' },
  key_terms:       { label: 'Key terms',       colour: '#6A7F3A', group: 'other' },
  slides:         { label: 'Slides',          colour: '#C79A2C', group: 'slides' },
  worksheet:       { label: 'Worksheet',       colour: '#5E9A80', group: 'worksheet' },
  student_slides:  { label: 'Student slides',  colour: '#B0832A', group: 'slides' },
  reteach:         { label: 'Reteach',         colour: '#4F7F6B', group: 'worksheet' },
  challenge:       { label: 'Challenge',       colour: '#7A5C8E', group: 'worksheet' },
  fluency:         { label: 'Fluency',         colour: '#3F7FA0', group: 'worksheet' },
  own_sheet:       { label: 'Your own sheet',  colour: '#9A6B4E', group: 'worksheet' },
  task_cards:      { label: 'Task cards',      colour: '#8C5A82', group: 'other' },
  game:            { label: 'Game questions',  colour: '#A0603C', group: 'other' },
  homework_packet: { label: 'Homework packet', colour: '#78503C', group: 'other' },
  study_guide:     { label: 'Study guide',     colour: '#4E7F96', group: 'other' },
  activity:        { label: 'Online activity', colour: '#5B7DB1', group: 'other' },
  quiz_test:       { label: 'Quiz',            colour: '#4E8C96', group: 'quiz' },
  exit_ticket:     { label: 'Exit ticket',     colour: '#C3787E', group: 'exit_ticket' },
  other:           { label: 'Material',        colour: '#9A8678', group: 'other' },
};

/** The filters on a class's Materials, in the order of a lesson. */
export const GROUPS = [
  ['warm_up', 'Warm-ups'], ['worksheet', 'Worksheets'], ['exit_ticket', 'Exit tickets'], ['quiz', 'Quizzes'],
  ['slides', 'Slides'], ['guide', 'Teacher guides'], ['other', 'Other'],
];

const JOBS = ['reteach', 'challenge', 'fluency'];
const ACTIVITIES = ['label_diagram'];

/** The kind of one material from its template and how it is given; `job` is a worksheet's own job (decision 63). */
export function kindOf(templateId, delivery, job, game = false) {
  const template = templateId || '';
  if (delivery === 'student_slides') return 'student_slides';
  if (template === 'slide_deck' || template === 'slides') return 'slides';
  if (ACTIVITIES.includes(template)) return 'activity';
  if (template === 'worksheet' && JOBS.includes(job)) return job;
  if (template === 'task_cards' && game) return 'game';
  if (template === 'quiz') return 'quiz_test';
  return KINDS[template] ? template : 'other';
}

/** A kind's name; an unknown template is named from its own words. */
export function kindLabel(kind, templateId) {
  if (kind !== 'other' && KINDS[kind]) return KINDS[kind].label;
  const words = String(templateId || 'material').replace(/_/g, ' ').trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export function kindColour(kind) {
  return (KINDS[kind] || KINDS.other).colour;
}

const ORDER = Object.keys(KINDS);

/** A day's materials in the order a lesson uses them: warm-up first, exit ticket last. */
export function inLessonOrder(materials) {
  const at = (m) => ORDER.indexOf(kindOf(m.output_template_id, m.delivery, m.job));
  return [...(materials || [])].sort((a, b) => at(a) - at(b));
}
