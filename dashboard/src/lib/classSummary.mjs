// Display order and words for the teacher's approved-paper summary. The API owns every count.
export function amount(n, one, many = `${one}s`) {
  return `${n} ${n === 1 ? one : many}`;
}

export function questionList(numbers) {
  return new Intl.ListFormat('en', { style: 'long', type: 'conjunction' }).format(numbers.map(String));
}

export function orderedQuestions(questions) {
  const lost = (q) => q.possible - q.earned;
  return {
    look: questions.filter((q) => q.needs_look).sort((a, b) => lost(b) - lost(a) || a.n - b.n),
    rest: questions.filter((q) => !q.needs_look).sort((a, b) => a.n - b.n),
  };
}

export function leadSentence(questions, creditLinePercent, waiting = false) {
  if (!questions.some((q) => q.marked > 0)) return 'There are no question scores to summarize yet.';
  const { look } = orderedQuestions(questions);
  if (!look.length) return `The class earned at least ${creditLinePercent}% of the points on every scored question.`;
  const subject = look.length === 1 ? 'Question' : 'Questions';
  const opening = waiting ? `So far, ${subject.toLowerCase()}` : subject;
  return `${opening} ${questionList(look.map((q) => q.n))} cost the class the most points.`;
}

export function waitingSentence(counted, waiting) {
  const left = waiting.needs + waiting.ready;
  if (!left) return '';
  return `This counts the ${amount(counted, 'paper')} you approved. ${left} ${left === 1 ? 'is' : 'are'} still waiting.`;
}

export function summaryAddress(assignmentId) {
  const params = new URLSearchParams({ view: 'review', filter: 'all', summary: assignmentId });
  return `/grades?${params}`;
}
