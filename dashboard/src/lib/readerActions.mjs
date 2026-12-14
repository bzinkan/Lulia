// Ordered classroom card tuples: ID, teacher label, hint and packaged dashboard icon.
export const readerActions = {
  video: [
    ["worksheet", "Worksheet", "With answer key", "worksheet.svg"],
    ["slide_deck", "Teaching slides", "With questions", "chalkboard.svg"],
    ["quiz_test", "Quiz", "Check understanding", "clipboard.png"],
  ],
  article: [
    ["comprehension", "Reading check", "Main idea & evidence", "book.png"],
    ["worksheet", "Worksheet", "Practice the topic", "worksheet.svg"],
    ["slide_deck", "Teaching slides", "Discuss the reading", "chalkboard.svg"],
    ["key_terms", "Vocabulary", "Words in context", "key.svg"],
  ],
  pdf: [
    ["worksheet", "Worksheet", "With answer key", "worksheet.svg"],
    ["study_guide", "Study guide", "Key ideas & review", "book.png"],
    ["quiz_test", "Quiz", "Assess the reading", "clipboard.png"],
    ["slide_deck", "Teaching slides", "Teach the key ideas", "chalkboard.svg"],
  ],
  lesson: [
    ["lesson_plan", "Lesson plan", "Plan a class period", "planner.png"],
    ["worksheet", "Worksheet", "Lesson practice", "worksheet.svg"],
    ["slide_deck", "Teaching slides", "Model the skill", "chalkboard.svg"],
    ["exit_ticket", "Exit ticket", "End-of-lesson check", "check.png"],
  ],
  selection: [
    ["explain", "Explain", "Unpack the idea", "lightbulb.png"],
    ["simplify", "Simplify", "Make it easier to read", "pen.png"],
    ["questions", "Create questions", "With answer key", "worksheet.svg"],
    ["differentiate", "Differentiate", "Adjust the challenge", "accommodations.svg"],
  ],
  report: [
    ["import_scores", "Import scores", "Review matches", "report.png"],
    ["support", "Who needs support?", "Review by score", "students.png"],
    ["reteach", "Reteach", "Make focused practice", "reteach.svg"],
  ],
  gradebook: [
    ["import_grades", "Import grades", "Into Lulia", "document.png"],
    ["fill_grades", "Fill grades", "Into OptionC", "pen.png"],
  ],
};

export function allowsReaderAction(kind, action) {
  return typeof kind === 'string' && Object.hasOwn(readerActions, kind)
    && readerActions[kind].some(([id]) => id === action);
}
