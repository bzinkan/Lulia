export const humanitiesActivities = {
  close_reading: ['Close reading', 1, 1],
  paired_texts: ['Compare two texts', 2, 2],
  historical_corroboration: ['Compare historical sources', 2, 3],
  classroom_dbq: ['Classroom DBQ', 1, 3],
  essay_planner: ['Essay planner', 0, 3],
  ap_us_history_dbq: ['AP U.S. History practice DBQ', 7, 7],
};

export function usesPhotographicArt(subject) {
  return /english|language arts|\bela\b|reading|writing|literature|grammar|composition|rhetoric|humanities|apush|history|social studies|social science|political science|government|geography|economics|civics/i.test(subject || '');
}

export function supportsApHistory(grade, subject) {
  return ['9', '10', '11', '12'].includes(String(grade).trim()) && /\b(history|social studies|apush)\b/i.test(subject || '');
}

export function supportsHumanities(section) {
  const grade = Number(section?.grade_level);
  return grade >= 6 && grade <= 12 && usesPhotographicArt(section?.subject);
}

export function canMakeActivity(activity, count) {
  const spec = humanitiesActivities[activity];
  return !!spec && count >= spec[1] && count <= spec[2];
}
