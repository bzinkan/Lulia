// What a teacher can make from a standard or an HMH lesson, and the file they want it as (Phase 132). Plain functions, so
// the Curriculum page, Create and the tests share them. Every file is made from one finished material: choosing one only
// says which button to show first.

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

export const MAKE_GROUPS = [
  { id: 'print', label: 'Print', items: [
    { id: 'worksheet', template: 'worksheet', label: 'Worksheet', hint: 'Practice with an answer key' },
    { id: 'exit_ticket', template: 'exit_ticket', label: 'Exit ticket', hint: 'A quick check at the end of class' },
    { id: 'quiz_test', template: 'quiz_test', label: 'Quiz', hint: 'Points and a score box' },
    { id: 'task_cards', template: 'task_cards', label: 'Task cards', hint: 'Cards to cut out, with a recording sheet' },
    { id: 'homework_packet', template: 'homework_packet', label: 'Homework packet', hint: 'A page for each night' },
    { id: 'study_guide', template: 'study_guide', label: 'Study guide', hint: 'Examples, words and practice' },
  ] },
  { id: 'teach', label: 'Teach', items: [
    { id: 'slide_deck', template: 'slide_deck', label: 'Slides to teach from', hint: 'PowerPoint or Google Slides' },
    { id: 'teacher_guide', template: 'teacher_guide', label: 'Teacher guide', hint: 'What to say, write and ask' },
  ] },
  { id: 'chromebooks', label: 'On Chromebooks', items: [
    { id: 'google_form', template: 'quiz_test', label: 'Google Form quiz', hint: 'Marks itself', google: true },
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
          : item ? ['pdf', 'docx', 'doc', 'form'] : [];
  return ids.map((id) => FILES[id]).filter((file) => driveOn || !file.google);
}

/** Where the Make button goes: Create, which makes it at once. `target` is { standard } or { lesson }. */
export function makeHref(classId, target, itemId, fileId) {
  const params = new URLSearchParams({ class: classId });
  if (target?.lesson) params.set('lesson', target.lesson);
  else if (target?.standard) params.set('standard', target.standard);
  if (itemId) params.set('make', itemId);
  if (fileId) params.set('as', fileId);
  return `/create?${params}`;
}

/** The turn Create sends for such an address, or null when it is not one. Anything it does not know is left out. */
export function makeTurn(search) {
  const params = new URLSearchParams(search || '');
  const classId = params.get('class');
  const lesson = params.get('lesson');
  const standard = params.get('standard');
  if (!classId || (!lesson && !standard)) return null;
  const item = itemFor(params.get('make'));
  const file = FILES[params.get('as')];
  const fits = item && file && filesFor(item, true).some((f) => f.id === file.id) ? file : null;
  return {
    thread_id: null, class_id: classId, artifact_id: null,
    ...(lesson ? { action: 'from_lesson', lesson_key: lesson } : { action: 'from_standard', standard_code: standard }),
    ...(item ? { template_id: item.template } : {}),
    ...(fits?.google ? { google: fits.google } : fits ? { file: fits.id } : {}),
  };
}

/** The file a teacher asked for, when this material has one: "pdf", "docx" or "pptx". */
export function fileShownFirst(file, artifact) {
  if (!file || !artifact) return null;
  const template = artifact.delivery === 'student_slides' ? 'student_slides' : artifact.output_template_id;
  const item = itemFor(template) || itemFor('worksheet');
  return filesFor(item, false).some((f) => f.id === file) ? file : null;
}
