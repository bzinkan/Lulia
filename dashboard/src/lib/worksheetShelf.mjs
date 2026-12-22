// Classroom subject names and the shorter catalog labels in worksheet_library.py.
// Prefer an exact catalog match when both spellings are in use.
export function shelfSubject(subject, subjects, grade) {
  const requested = (subject || '').trim();
  const options = (subjects || []).filter(s => !grade || s.grade_level === grade);
  const names = options.map(s => s.subject);
  const exact = names.find(name => name?.toLowerCase() === requested.toLowerCase());
  if (exact) return exact;
  const choices = [
    ['Math', /^(?:math|mathematics)$/i],
    ['ELA', /^(?:ela|english|english language arts|reading|writing|language arts|literacy)$/i],
    ['Social Studies', /^(?:history|social studies|social science)$/i],
  ];
  const match = choices.find(([, pattern]) => pattern.test(requested));
  return match ? names.find(name => match[1].test(name)) || match[0] : requested;
}

export function shelfOptions(facets, filters) {
  const gradesInBand = (facets?.grades || []).filter(g => !filters.grade_band || g.grade_band === filters.grade_band);
  const grades = new Set(gradesInBand.map(g => g.grade_level));
  const matchesGrade = row => (!filters.grade_band || grades.has(row.grade_level))
    && (!filters.grade_level || row.grade_level === filters.grade_level);
  const subjectNames = [...new Set((facets?.subjects || []).filter(matchesGrade).map(s => s.subject))];
  const units = (facets?.units || []).filter(u => matchesGrade(u) && (!filters.subject || u.subject === filters.subject));
  return { gradesInBand, subjectNames, units };
}
