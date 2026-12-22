export function courseChoices(catalog) {
  const available = new Set(catalog.available_standards.map(row => row.standard_id));
  const current = catalog.standards.map(row => row.standard_id).filter(id => available.has(id));
  return {
    // The course's saved or recommended standards, which an empty save clears.
    current: new Set(current),
    // What starts ticked: a pilot preview's unreviewed candidates, else the course's own standards.
    checked: new Set(catalog.recommendation_candidates?.filter(id => available.has(id)) ?? current),
    suggested: (catalog.suggested_standard_ids || []).filter(id => available.has(id)),
  };
}

// Match only the printed spelling. A code by itself cannot prove the wording.
export function courseCode(evidence, row) {
  const code = String(row.code ?? '').trim().toUpperCase().replaceAll('–', '-');
  return Object.hasOwn(evidence?.course_codes || {}, code) ? evidence.course_codes[code] : null;
}

export function visibleCourseChoices(catalog, query, matchesOnly, courseOnly = false) {
  const evidence = catalog.course_evidence;
  const offered = new Set(catalog.suggested_standard_ids || []);
  const rows = catalog.available_standards.filter(row => {
    const update = evidence?.updates?.[row.standard_id];
    if (courseOnly && !courseCode(evidence, row)) return false;
    if (matchesOnly && !update && !evidence?.pages?.[row.standard_id]) return false;
    return standardMatches(row, query) || (update && standardMatches(update, query));
  });
  const suggested = rows.map(row => row.standard_id).filter(id => offered.has(id) && !evidence?.updates?.[id]);
  return { rows, suggested };
}

export function chooseVersion(selected, savedId, publishedId, choice) {
  const next = new Set(selected);
  next.delete(savedId);
  next.delete(publishedId);
  if (choice === savedId || choice === publishedId) next.add(choice);
  return next;
}

export function standardMatches(row, query) {
  const words = [row.code, row.description, row.strand, row.framework_name].filter(Boolean).join(' ');
  return words.toLowerCase().includes(query.trim().toLowerCase());
}
