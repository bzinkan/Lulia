import { LEVELS } from './makeChoices.mjs';

// Week Plan supplies the class-specific ceiling. Create can only use the local grade
// until generation, when the API checks the class's subject-specific ceiling too.
export function worksheetSizes(grade) {
  const number = /^(k|kindergarten)$/i.test(grade) ? 0 : Number.parseInt(grade, 10);
  const limit = number <= 2 ? 8 : number <= 5 ? 16 : 24;
  return [4, 5, 6, 8, 10, 12, 15, 16, 20, 24].filter(n => n <= limit);
}

export function practiceChoices(draft = {}, { worksheet = true, studentSupport, choices } = {}) {
  const result = {};
  if (LEVELS.some(l => l.id === draft.level)) result.level = draft.level;
  if (worksheet && choices?.includes(draft.question_count)) result.question_count = draft.question_count;
  if (worksheet && !studentSupport && typeof draft.worked_example === 'boolean') result.worked_example = draft.worked_example;
  return Object.keys(result).length ? result : undefined;
}
