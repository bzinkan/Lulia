// One story for a science week (Phase 176): each day's step and question, as the server keeps them on a plan's day
// (`story`, settled by tools/week_story.py). The question is the title of the day's sheets.

export function dayStory(day) {
  const story = day && typeof day === 'object' ? day.story : null;
  if (!story || typeof story.question !== 'string' || !story.question.trim()) return null;
  return { step: typeof story.step === 'string' ? story.step.trim() : '', question: story.question.trim() };
}

// "Today's question · Compare", or "Today's question" for a day with no step.
export function storyHeading(story) {
  return story && story.step ? `Today’s question · ${story.step}` : 'Today’s question';
}
