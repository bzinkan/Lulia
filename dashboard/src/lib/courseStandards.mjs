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

export function standardMatches(row, query) {
  const words = [row.code, row.description, row.strand, row.framework_name].filter(Boolean).join(' ');
  return words.toLowerCase().includes(query.trim().toLowerCase());
}
