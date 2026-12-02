// The name a class is offered from its grade and subject, the same in the class form and in the welcome steps
// (Phase 141). A class made from an IXL reading keeps its shorter name (ixlGrid.classNameFor).

function ordinal(n) {
  const tens = n % 100;
  if (tens >= 11 && tens <= 13) return `${n}th`;
  return `${n}${{ 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] || 'th'}`;
}

/** "K" is "Kindergarten", "3" is "3rd Grade"; anything else is said as it is. */
export function gradeTitle(grade) {
  const text = String(grade ?? '').trim();
  if (/^k$/i.test(text)) return 'Kindergarten';
  return /^\d{1,2}$/.test(text) ? `${ordinal(Number(text))} Grade` : text;
}

/** "3rd Grade Science". */
export function defaultClassName(grade, subject) {
  return [gradeTitle(grade), String(subject ?? '').trim()].filter(Boolean).join(' ');
}
