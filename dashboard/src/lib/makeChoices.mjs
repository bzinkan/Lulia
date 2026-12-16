// What a teacher can make from a standard, an HMH lesson or a day's lesson, and the file they want it as (Phase 132;
// a day's lesson, Phase 160). Plain functions, so the Curriculum page, Next Week, the Calendar, Create and the tests
// share them. Every file is made from one finished material: choosing one only says which button to show first.
import { studioMaterialLabel } from './studio.mjs';
import { addDays, iso, mondayOf } from './schoolWeek.mjs';
import { assessmentLabel, PURPOSES } from './assessmentPlan.mjs';

export const LEVELS = [
  { id: 'easier', label: 'Easier', hint: 'Same standard, smaller steps and simpler reading' },
  { id: 'on_grade', label: 'On grade', hint: 'What most of the class can do' },
  { id: 'challenge', label: 'Challenge', hint: 'Same standard, harder thinking' },
];

/** A class's level as the classes list gives it. */
export function levelOf(cls) {
  const kept = cls?.template_prefs?.level;
  return LEVELS.some((l) => l.id === kept) ? kept : 'on_grade';
}

export const STUDENT_SUPPORT = [
  { id: '', label: 'Automatic' },
  { id: 'questions_only', label: 'Questions and problems only' },
  { id: 'tutorial', label: 'Short tutorial, then questions' },
  { id: 'reading', label: 'Short reading, then questions' },
];

const PRACTICE_MATERIALS = new Set([
  'worksheet', 'warm_up', 'exit_ticket', 'quiz_test', 'task_cards', 'homework_packet',
  'slide_deck', 'student_slides', 'google_form',
]);

export function canChooseSupport(itemId) {
  return PRACTICE_MATERIALS.has(itemId);
}

function studentSupportFields(itemId, value) {
  return canChooseSupport(itemId) && value && STUDENT_SUPPORT.some((option) => option.id === value)
    ? { student_support: value } : {};
}

export const MAKE_GROUPS = [
  { id: 'print', label: 'Print', items: [
    { id: 'worksheet', template: 'worksheet', label: 'Worksheet', hint: 'Practice with an answer key' },
    { id: 'warm_up', template: 'warm_up', label: 'Warm-up', hint: 'A half page for the first minutes of class' },
    { id: 'exit_ticket', template: 'exit_ticket', label: 'Exit ticket', hint: 'A quick check at the end of class' },
    { id: 'quiz_test', template: 'quiz_test', label: 'Quiz or test', hint: 'Choose skills, questions and points' },
    { id: 'task_cards', template: 'task_cards', label: 'Task cards', hint: 'Cards to cut out, with a recording sheet' },
    { id: 'homework_packet', template: 'homework_packet', label: 'Homework packet', hint: 'A page for each night' },
    { id: 'study_guide', template: 'study_guide', label: 'Study guide', hint: 'Examples, words and practice' },
    { id: 'key_terms', template: 'key_terms', label: 'Key terms', hint: 'The words and what they mean' },
  ] },
  { id: 'teach', label: 'Teach', items: [
    { id: 'slide_deck', template: 'slide_deck', label: 'Slides to teach from', hint: 'PowerPoint or Google Slides' },
    { id: 'teacher_guide', template: 'teacher_guide', label: 'Teacher guide', hint: 'What to say, write and ask' },
  ] },
  { id: 'chromebooks', label: 'On Chromebooks', items: [
    { id: 'google_form', template: 'quiz_test', label: 'Google Form quiz or test', hint: 'Review written responses in Forms', google: true },
    { id: 'student_slides', template: 'student_slides', label: 'Slides students fill in', hint: 'An assignment they type into' },
  ] },
];

const FILES = {
  pdf: { id: 'pdf', label: 'PDF' },
  docx: { id: 'docx', label: 'Word' },
  pptx: { id: 'pptx', label: 'PowerPoint' },
  doc: { id: 'doc', label: 'Google Doc', google: 'doc' },
  form: { id: 'form', label: 'Google Form', google: 'form' },
  slides: { id: 'slides', label: 'Google Slides', google: 'slides' },
};

/** The groups a teacher sees: Google's own only when Google Drive is switched on. */
export function groupsFor(driveOn) {
  return MAKE_GROUPS.map((group) => ({ ...group, items: group.items.filter((item) => driveOn || !item.google) }));
}

export function itemFor(id) {
  return MAKE_GROUPS.flatMap((g) => g.items).find((item) => item.id === id) || null;
}

/** The files a thing can be had as, the usual one first. */
export function filesFor(item, driveOn) {
  const ids = item?.id === 'google_form' ? ['form']
    : item?.id === 'slide_deck' ? ['pptx', 'slides']
      : item?.id === 'student_slides' ? ['slides', 'pptx']
        : item?.id === 'teacher_guide' ? ['pdf', 'pptx', 'slides']
          : item?.id === 'key_terms' ? ['pdf', 'docx', 'doc']
            : item ? ['pdf', 'docx', 'doc', 'form'] : [];
  return ids.map((id) => FILES[id]).filter((file) => driveOn || !file.google);
}

/** Where the Make button goes: Create, which makes it at once. `target` is { standard }, { lesson } or a day's lesson
 * { day, plan } (`dayTarget`) or a named mistake { summary, questions, pattern }. */
export function makeHref(classId, target, itemId, fileId, studentSupport, purpose) {
  const params = new URLSearchParams({ class: classId, ...studentSupportFields(itemId, studentSupport) });
  if (target?.summary) {
    params.set('summary', target.summary);
    params.set('q', target.questions.join(','));
    if (target.pattern) params.set('pattern', target.pattern);
  } else if (target?.day) {
    params.set('day', target.day);
    if (target.plan) params.set('plan', target.plan);
  } else if (target?.lesson) params.set('lesson', target.lesson);
  else if (target?.standard) params.set('standard', target.standard);
  if (itemId) params.set('make', itemId);
  if (fileId) params.set('as', fileId);
  if (itemFor(itemId)?.template === 'quiz_test' && PURPOSES.some(p => p.id === purpose)) params.set('purpose', purpose);
  return `/create?${params}`;
}

export const INTERVENTIONS = [
  { id: 'warm_up', label: 'Warm-up', hint: 'A short set of fresh problems to start class' },
  { id: 'worksheet', label: 'Guided practice', hint: 'A short tutorial followed by practice questions' },
  { id: 'exit_ticket', label: 'Exit ticket', hint: 'A quick check after reteaching' },
];

const uuid = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;

/** Only identifiers travel between Grades and Create. Opening this link never starts a turn. */
export function interventionHref(classId, assignmentId, questionNumber, templateId) {
  const params = new URLSearchParams({ class: classId, intervention: assignmentId, q: questionNumber, make: templateId });
  return interventionTurn(params) ? `/create?${params}` : null;
}

/** A separate review step, even if an address also tries to make a material automatically. */
export function interventionTurn(search) {
  const params = new URLSearchParams(search || '');
  const classId = params.get('class');
  const sheetId = params.get('intervention');
  const q = params.get('q');
  const template = params.get('make');
  if ([...params].length !== 4 || !uuid.test(classId) || !uuid.test(sheetId)
      || !/^[1-9]\d*$/.test(q) || Number(q) > 2147483647 || !INTERVENTIONS.some(item => item.id === template)) return null;
  return { action: 'from_mistake', class_id: classId, summary_id: sheetId, intervention_question: Number(q), template_id: template };
}

/** The turn Create sends for such an address, or null when it is not one. Anything it does not know is left out. */
export function makeTurn(search) {
  const params = new URLSearchParams(search || '');
  if (params.has('intervention')) return null;
  const classId = params.get('class');
  if (params.has('summary')) {
    const summary = params.get('summary');
    const numbers = params.get('q') || '';
    const pattern = params.get('pattern');
    if (!classId || !/^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(summary)
        || !/^[1-9]\d*(,[1-9]\d*)*$/.test(numbers) || params.get('make') !== 'warm_up'
        || (pattern !== null && !/^[a-f0-9]{64}$/.test(pattern))) return null;
    const questions = numbers.split(',').map(Number);
    if (!questions.every(Number.isSafeInteger)) return null;
    return { thread_id: null, class_id: classId, artifact_id: null, action: 'from_mistake',
      summary_id: summary, question_numbers: questions, ...(pattern ? { pattern_id: pattern } : {}), template_id: 'warm_up' };
  }
  const lesson = params.get('lesson');
  const standard = params.get('standard');
  const day = /^\d{4}-\d{2}-\d{2}$/.test(params.get('day') || '') ? params.get('day') : null;
  const plan = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(params.get('plan') || '') ? params.get('plan') : null;
  if (!classId || (!day && !lesson && !standard)) return null;
  const item = itemFor(params.get('make'));
  const file = FILES[params.get('as')];
  const fits = item && file && filesFor(item, true).some((f) => f.id === file.id) ? file : null;
  return {
    thread_id: null, class_id: classId, artifact_id: null,
    ...(day ? { action: 'from_day', day, ...(plan ? { plan_id: plan } : {}) }
      : lesson ? { action: 'from_lesson', lesson_key: lesson } : { action: 'from_standard', standard_code: standard }),
    // A day's lesson always names its kind, a worksheet included (as Create's own lesson card does).
    ...(item ? { template_id: item.template } : day ? { template_id: 'worksheet' } : {}),
    ...(fits?.google ? { google: fits.google } : fits ? { file: fits.id } : {}),
    ...studentSupportFields(item?.id, params.get('student_support')),
  };
}

// Worksheet lets a typed topic choose a format. Slides asks which kind.
// The quiz shortcut selects an ordinary catalog item, just like picking one under More.
export const SLIDE_KINDS = [
  { id: 'slide_deck', label: 'Slides to teach from', hint: 'You show them to the class' },
  { id: 'student_slides', label: 'Slides students fill in', hint: 'An assignment they type into' },
];
export const SLIDE_IMAGE_STYLES = [
  { id: 'standard', label: 'Standard Lulia images' },
  { id: 'photorealistic', label: 'Photorealistic Sunburst images' },
];
const WORKSHEET_AND_SLIDES = new Set(['worksheet', 'slide_deck', 'student_slides']);

export function primaryQuizId(driveOn) {
  return driveOn ? 'google_form' : 'quiz_test';
}

export function moreItems(driveOn) {
  const quizId = primaryQuizId(driveOn);
  return groupsFor(driveOn).flatMap(group => group.items)
    .filter(item => !WORKSHEET_AND_SLIDES.has(item.id) && item.id !== quizId);
}

/**
 * What a first-screen choice ({ kind: 'worksheet' | 'slides' | an item id, slides }) adds to the turn. A worksheet adds
 * no template, so "an exit ticket on area" typed under it is still an exit ticket. Slides add the kind chosen, and Google
 * Slides when Drive is on; null while the teacher has not said which. Anything else adds its item's kind.
 */
export function choiceTurn(choice, driveOn) {
  if (!choice) return {};
  const support = studentSupportFields(choice.kind === 'slides' ? choice.slides : choice.kind, choice.studentSupport);
  if (choice.kind === 'worksheet') return support;
  if (choice.kind === 'slides') {
    if (!SLIDE_KINDS.some((k) => k.id === choice.slides)) return null;
    const style = SLIDE_IMAGE_STYLES.find((item) => item.id === choice.imageStyle)?.id;
    return { template_id: choice.slides, ...(driveOn ? { google: 'slides' } : {}),
      ...(style ? { slide_image_style: style } : {}), ...support };
  }
  const item = itemFor(choice.kind);
  if (!item || WORKSHEET_AND_SLIDES.has(item.id)) return {};
  if (item.template === 'quiz_test' && choice.file) {
    const delivery = filesFor(itemFor('quiz_test'), driveOn).find(f => f.id === choice.file);
    if (!delivery) return null;
    return { template_id: item.template, ...(delivery.google ? { google: delivery.google } : { file: delivery.id }), ...support };
  }
  const google = item.google ? filesFor(item, true)[0]?.google : null;
  return { template_id: item.template, ...(google ? { google } : {}), ...support };
}

// A day's window on Next Week and the Calendar (Phase 160): the lesson on screen is what gets made.
const PLAN_DAYS = ['mon', 'tue', 'wed', 'thu', 'fri'];

/**
 * A plan day as a Make target: { day: 'YYYY-MM-DD', plan }. The date is the plan's Monday plus the weekday, the rule the
 * Calendar and the plan's own sheets use (`teacher_calendar._day_date`); a day with no weekday keeps the date it carries.
 * `planId` is the week it was read from, so a day of a week still in preview is the one made. Null when no date is known.
 */
export function dayTarget(weekDate, day, planId) {
  const [, y, m, d] = /^(\d{4})-(\d{2})-(\d{2})/.exec(weekDate || '') || [];
  const at = PLAN_DAYS.indexOf(String(day?.day || '').trim().toLowerCase().slice(0, 3));
  const own = /^\d{4}-\d{2}-\d{2}/.test(day?.date || '') ? day.date.slice(0, 10) : null;
  const date = y && at >= 0 ? iso(addDays(mondayOf(new Date(Number(y), Number(m) - 1, Number(d))), at)) : own;
  return date ? { day: date, ...(planId ? { plan: String(planId) } : {}) } : null;
}

/**
 * What a day's window makes with one press: a worksheet and the two kinds of slides,
 * aimed at that day's lesson. Slides are Google Slides when Drive is on, as `choiceTurn` has them; `file` is the `as`
 * of the address, null for the usual file. Everything else is behind More.
 */
export function quickMakes(driveOn) {
  return [itemFor('worksheet'), ...SLIDE_KINDS.map((kind) => itemFor(kind.id))].map((item) => ({
    id: item.id, label: item.label,
    file: driveOn && SLIDE_KINDS.some((kind) => kind.id === item.id) ? 'slides' : null,
  }));
}

/** The line under the topic box: what the topic will make. `day` names the day's lesson it is for. */
export function choiceHint(choice, { noStandards = false, day = null, studio = false, selectedCode = null } = {}) {
  if (noStandards) return 'Just your topic, at your grade level';
  if (choice?.kind === 'slides' && !SLIDE_KINDS.some((k) => k.id === choice.slides)) return 'Choose which slides first';
  let name = choice?.kind === 'slides' ? SLIDE_KINDS.find((k) => k.id === choice.slides).label
    : choice?.kind && choice.kind !== 'worksheet' && itemFor(choice.kind) ? itemFor(choice.kind).label : 'A worksheet';
  if (itemFor(choice?.kind)?.template === 'quiz_test') name = choice.plan ? assessmentLabel(choice.plan.purpose) : 'Quiz or test';
  if (studio) name = choice?.kind === 'worksheet' ? 'A problem set' : studioMaterialLabel(choice?.kind, name);
  if (selectedCode) return `${name}, aligned to ${selectedCode}`;
  if (day) return `${name} for ${day === 'today' ? 'today' : day}’s lesson, on your Calendar that day`;
  return `${name}, under the standard that fits your topic`;
}

/** The file a teacher asked for, when this material has one: "pdf", "docx" or "pptx". */
export function fileShownFirst(file, artifact) {
  if (!file || !artifact) return null;
  const template = artifact.delivery === 'student_slides' ? 'student_slides' : artifact.output_template_id;
  const item = itemFor(template) || itemFor('worksheet');
  return filesFor(item, false).some((f) => f.id === file) ? file : null;
}
