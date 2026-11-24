const ideas = {
  math: [
    ['Count objects to 20', 'Compare the lengths of two objects', 'Exit ticket on making ten'],
    ['Add fractions with unlike denominators', 'Multiply decimals', 'Exit ticket on place value'],
    ['Write equivalent ratios', 'Compare rational numbers', 'Solve a one-step equation'],
    ['Compare linear and quadratic functions', 'Interpret a scatter plot', 'Solve a system of equations'],
  ],
  science: [
    ['What plants need to grow', 'Describe weather patterns', 'Sort materials by their properties'],
    ['Trace matter through a food web', 'Compare material properties', 'Explain patterns in shadows'],
    ['Trace energy through a food web', 'Model changes of state', 'Explain thermal energy transfer'],
    ['Explain energy transfers in a system', 'Interpret a population graph', 'Evaluate a scientific claim'],
  ],
  reading: [
    ['Retell a story in sequence', 'Identify characters and setting', 'Practice beginning sounds'],
    ['Find the main idea and supporting details', 'Compare two narrators', 'Use context clues'],
    ['Support a claim with textual evidence', 'Trace a theme across a story', 'Compare points of view'],
    ['Analyze a writer’s argument', 'Compare two interpretations of a text', 'Evaluate the effect of word choice'],
  ],
  social: [
    ['Identify community helpers', 'Read a simple map', 'Put events in order'],
    ['Compare primary and secondary sources', 'Read a map key', 'Build a timeline'],
    ['Compare accounts of a historical event', 'Interpret a historical map', 'Explain cause and effect'],
    ['Corroborate two primary sources', 'Evaluate a historical claim', 'Analyze the effects of a policy'],
  ],
};

export function classStarters(activeClass) {
  if (!activeClass) return ['Compare fractions', 'Find the main idea', 'What plants need to grow'];
  const subject = activeClass.subject || '';
  const grade = activeClass.grade_level === 'K' ? 0 : Number.parseInt(activeClass.grade_level, 10);
  const band = grade <= 2 ? 0 : grade <= 5 ? 1 : grade <= 8 ? 2 : 3;
  const key = /math/i.test(subject) ? 'math' : /science/i.test(subject) ? 'science'
    : /^ela$|english|language arts|reading|literacy/i.test(subject) ? 'reading' : /history|social studies/i.test(subject) ? 'social' : null;
  return key ? ideas[key][band] : [`Review key vocabulary in ${subject || activeClass.name}`, 'Compare two examples from today’s lesson', 'Exit ticket on today’s skill'];
}
