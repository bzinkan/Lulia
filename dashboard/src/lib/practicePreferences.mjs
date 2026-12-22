import { LEVELS, STUDENT_SUPPORT } from './makeChoices.mjs';

export const slideIntros = Object.fromEntries(STUDENT_SUPPORT.map(item => [item.id || 'normal', item.label]));
const validIntro = value => typeof value === 'string' && Object.hasOwn(slideIntros, value);

export function slideIntroPatch(classId, value) {
  return classId && validIntro(value) ? { class_id: classId, student_slide_intro: value } : null;
}

export const slideSpaces = {
  normal: 'Automatic height',
  large: 'Taller answer boxes',
};

const validSlideSpace = value => typeof value === 'string' && Object.hasOwn(slideSpaces, value);

export function slideSpacePatch(classId, value) {
  return classId && validSlideSpace(value) ? { class_id: classId, student_slide_space: value } : null;
}

export const answerSpaces = {
  normal: 'Standard space',
  lines: 'Three extra lines',
  box: 'Blank work box',
};

export const worksheetPrintSizes = {
  normal: 'Standard print',
  large: 'Large print',
  extra_large: 'Extra-large print',
};

export const worksheetColumns = {
  normal: 'Automatic columns',
  single: 'One question per row',
};

const validColumns = value => typeof value === 'string' && Object.hasOwn(worksheetColumns, value);
const validPrintSize = value => typeof value === 'string' && Object.hasOwn(worksheetPrintSizes, value);
const validSpace = value => typeof value === 'string' && Object.hasOwn(answerSpaces, value);

// The preference is a separate, explicit save. Never forward the layout, other
// unsaved class defaults, a review token or the contents of a student's copy.
export function answerSpacePatch(classId, value) {
  return classId && validSpace(value) ? { class_id: classId, answer_space: value } : null;
}

export function printSizePatch(classId, value) {
  return classId && validPrintSize(value) ? { class_id: classId, worksheet_print_size: value } : null;
}

export function worksheetColumnsPatch(classId, value) {
  return classId && validColumns(value) ? { class_id: classId, worksheet_columns: value } : null;
}

export function savedSpaceEdit(body, original, version) {
  if (!body?.class_id || !body.review || !original || !version || original === version) return null;
  const value = body.action ? /^space_(.+)$/.exec(body.action)?.[1] : body.settings?.space;
  return validSpace(value) ? value : null;
}

// Week Plan supplies the class-specific ceiling. Create can only use the local grade
// until generation, when the API checks the class's subject-specific ceiling too.
export function worksheetSizes(grade) {
  const number = /^(k|kindergarten)$/i.test(grade) ? 0 : Number.parseInt(grade, 10);
  const limit = number <= 2 ? 8 : number <= 5 ? 16 : 24;
  return [4, 5, 6, 8, 10, 12, 15, 16, 20, 24].filter(n => n <= limit);
}

export function practiceChoices(draft = {}, { worksheet = true, slides = false, studentSupport, choices } = {}) {
  const result = {};
  if (slides && validIntro(draft.student_slide_intro)) result.student_slide_intro = draft.student_slide_intro;
  if (slides && validSlideSpace(draft.student_slide_space)) result.student_slide_space = draft.student_slide_space;
  if (LEVELS.some(l => l.id === draft.level)) result.level = draft.level;
  if (worksheet && choices?.includes(draft.question_count)) result.question_count = draft.question_count;
  if (worksheet && validColumns(draft.worksheet_columns)) result.worksheet_columns = draft.worksheet_columns;
  if (worksheet && validPrintSize(draft.worksheet_print_size)) result.worksheet_print_size = draft.worksheet_print_size;
  if (worksheet && validSpace(draft.answer_space)) result.answer_space = draft.answer_space;
  if (worksheet && !studentSupport && typeof draft.worked_example === 'boolean') result.worked_example = draft.worked_example;
  return Object.keys(result).length ? result : undefined;
}
