export function courseChoices(catalog) {
  const available = new Set(catalog.available_standards.map(row => row.standard_id));
  return {
    checked: new Set(catalog.standards.map(row => row.standard_id).filter(id => available.has(id))),
    suggested: (catalog.suggested_standard_ids || []).filter(id => available.has(id)),
  };
}

export function standardMatches(row, query) {
  const words = [row.code, row.description, row.strand, row.framework_name].filter(Boolean).join(' ');
  return words.toLowerCase().includes(query.trim().toLowerCase());
}
