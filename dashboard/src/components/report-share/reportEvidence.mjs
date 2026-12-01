// The class report files Lulia reads, and the skills a teacher can match them to.
export const supportedReports = {
  ixl: { name: 'IXL' },
  quill: { name: 'Quill' },
};

export const catalog = {
  'comparing-fractions': ['Comparing fractions', /^compar(?:e|ing) fractions$/i, 'Compare two fractions on a number line and explain which is greater.'],
  'fraction-operations': ['Fraction operations', /^(fraction operations|(?:add|subtract|multiply|divide)(?:ing)? fractions|fractions)$/i, 'Model the operation with fraction diagrams.'],
  'unit-rates': ['Unit rates', /^(unit rates?|find unit rates?|ratios? and unit rates?)$/i, 'Compare two real-world rates with a double number line.'],
  ratios: ['Ratios', /^(ratios?|equivalent ratios?)$/i, 'Use a ratio table to compare two quantities.'],
  'place-value': ['Place value', /^place value$/i, 'Use a place-value chart to explain how the digits change.'],
  'linear-functions': ['Linear functions', /^linear functions?$/i, 'Connect a table, graph, and equation for the same relationship.'],
  'coordinate-plane': ['Coordinate plane', /^(coordinate plane|graph points)$/i, 'Plot and explain points on a coordinate grid.'],
  multiplication: ['Multiplication', /^multiplication$/i, 'Represent a multiplication problem with an array.'],
  division: ['Division', /^division$/i, 'Draw equal groups to explain a division result.'],
  'sentence-combining': ['Sentence combining', /^(sentence combining|combine sentences)$/i, 'Combine two sentences and compare the meaning of both versions.'],
  'verb-tense': ['Verb tense', /^(verb tense|verb tenses|consistent verb tense)$/i, 'Revise a short passage for consistent verb tense.'],
  'subject-verb-agreement': ['Subject–verb agreement', /^subject[ –-]verb agreement$/i, 'Underline the subject and choose the verb that agrees with it.'],
  'sentence-fragments': ['Sentence fragments', /^(sentence )?fragments?$/i, 'Turn a fragment into a complete sentence with a subject and verb.'],
  'run-on-sentences': ['Run-on sentences', /^run[ -]on sentences?$/i, 'Find the boundary between two ideas and revise the run-on.'],
  capitalization: ['Capitalization', /^capitalization$/i, 'Correct capitalization in a short paragraph and explain each change.'],
  punctuation: ['Punctuation', /^(punctuation|commas)$/i, 'Choose punctuation for three sentences and explain the difference.'],
  transitions: ['Transitions', /^transitions?$/i, 'Choose transition words that clarify the relationship between ideas.'],
  'text-evidence': ['Text evidence', /^(text evidence|textual evidence|using evidence)$/i, 'Choose a detail from a short passage and explain what it supports.'],
  'rock-cycle': ['Rock cycle', /^(the )?rock cycle$/i, 'Trace how a rock changes from one type to another.'],
  'water-cycle': ['Water cycle', /^(the )?water cycle$/i, 'Explain how water moves between two stages of the cycle.'],
  ecosystems: ['Ecosystems', /^ecosystems?$/i, 'Trace one interaction through a food web.'],
  photosynthesis: ['Photosynthesis', /^photosynthesis$/i, 'Use a diagram to explain inputs and outputs of photosynthesis.'],
};
