// Does what a teacher's own site showed belong in this class? (Phase 114; Brian: 5th grade math must never land in 5th
// grade science.) The server has the last word (tools/class_fit.py); this says the same before anything is sent, with
// the same message. tests/fixtures/class_fit_cases.json keeps the two in step.

export const KINDS = { math: 'math', science: 'science', ela: 'language arts', social: 'social studies' };

const KIND = [
  ['math', /\b(?:math\w*|pre-?algebra|algebra|geometry|calculus)\b/i],
  ['science', /\b(?:sciences?|biology|chemistry|physics)\b/i],
  ['social', /\b(?:social|history|civics|geography|government)\b/i],
  ['ela', /\b(?:english|language arts|ela|reading|writing|literacy|literature)\b/i],
];

/** math, science, ela or social: the first one a name says. */
export function fitKind(text) {
  const value = String(text || '');
  if (/\bsocial (?:science|studies)/i.test(value)) return 'social';
  return KIND.find(([, pattern]) => pattern.test(value))?.[0] || null;
}

const number = (text) => (/^k/i.test(text) ? 0 : Number(text));
const span = (first, last) => Array.from({ length: Math.max(0, last - first + 1) }, (_, i) => first + i);

/** The grades a class is for: [5] from "5" or "5th", [6, 7, 8] from "6-8", [0] from "K". */
export function classGrades(value) {
  const text = String(value ?? '');
  const range = text.match(/\b(K|\d{1,2})(?:st|nd|rd|th)?\s*[-–]\s*(\d{1,2})(?:st|nd|rd|th)?\b/i);
  if (range) return span(number(range[1]), Number(range[2]));
  const one = text.match(/\b(K|kindergarten|\d{1,2})(?:st|nd|rd|th)?\b/i);
  return one ? [number(one[1])] : [];
}

/** The grades a program's name says it is for. Empty when it names none: "Into Math: Accelerated 7" is a level. */
export function sourceGrades(name) {
  const found = String(name || '').match(/\bGrades?\s*(K\b|\d{1,2})(?:\s*[-–]\s*(\d{1,2}))?/i);
  if (!found) return [];
  return found[2] ? span(number(found[1]), Number(found[2])) : [number(found[1])];
}

const a = (kind) => `a ${KINDS[kind]} class`;
const gradeWords = (grades) => {
  const said = [...grades].sort((x, y) => x - y).map((g) => (g === 0 ? 'K' : String(g)));
  return said.length === 1 ? `grade ${said[0]}` : `grades ${said[0]} to ${said[said.length - 1]}`;
};
const meets = (x, y) => x.some((g) => y.includes(g));

/** The class's subject, by its name when the subject says nothing ("Other", "5th Grade Science"). */
export const classKind = (cls) => fitKind(cls?.subject) || fitKind(cls?.name);

/** Why a program or a book does not belong in a class, as { reason, message }, or null when it does. A different subject
 * is never allowed; a different grade, a program that names none and a class that is neither need `chosen`. */
export function misfit(source, cls, { chosen = false } = {}) {
  const name = cls?.name || 'this class';
  const kind = fitKind(source);
  const theirs = classKind(cls);
  if (kind && theirs && kind !== theirs) {
    return { reason: 'subject', message: `Nothing was saved. That is ${source}, which is ${KINDS[kind]}, and ${name} is ${a(theirs)}.` };
  }
  if (chosen) return null;
  if (kind && !theirs) return { reason: 'other', message: `Nothing was saved. That is ${source}, and ${name} is not ${a(kind)}.` };
  const grades = sourceGrades(source);
  const classIs = classGrades(cls?.grade_level);
  if (grades.length && classIs.length && !meets(grades, classIs)) {
    return { reason: 'grade', message: `Nothing was saved. That is ${source}, and ${name} is ${gradeWords(classIs)}.` };
  }
  if (!kind || !grades.length) return { reason: 'level', message: `Nothing was saved. The name ${source} does not say it is for ${name}.` };
  return null;
}

/** The same for IXL skills, whose subject and grade come from IXL's own menus. */
export function skillsMisfit(subject, grade, cls, { chosen = false } = {}) {
  const name = cls?.name || 'this class';
  const kind = fitKind(subject);
  const theirs = classKind(cls);
  if (kind && theirs && kind !== theirs) {
    return { reason: 'subject', message: `Nothing was added. These are ${KINDS[kind]} skills in IXL, and ${name} is ${a(theirs)}.` };
  }
  if (chosen) return null;
  if (kind && !theirs) return { reason: 'other', message: `Nothing was added. These are ${KINDS[kind]} skills in IXL, and ${name} is not ${a(kind)}.` };
  const grades = classGrades(grade);
  const classIs = classGrades(cls?.grade_level);
  if (grades.length && classIs.length && !meets(grades, classIs)) {
    return { reason: 'grade', message: `Nothing was added. These are ${gradeWords(grades)} skills in IXL, and ${name} is ${gradeWords(classIs)}.` };
  }
  return null;
}
