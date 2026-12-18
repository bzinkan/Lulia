import { scopedInsight } from './gradingInsight.mjs';

// The server makes the decision from approved, effective marks. Never promote a
// one-question practice link into a recommendation for the whole class.
export function planningChoices(data) {
  return (data?.skills || []).filter(skill => skill.planning_evidence && skill.needs_look
    && !skill.limited && !skill.old_key && skill.questions.length >= 2
    && skill.questions.includes(skill.follow_up));
}

export function tomorrowPreview(data, skill, response) {
  const insight = scopedInsight(response, data.class_id, data.assignment_id);
  if (!planningChoices(data).includes(skill) || !insight || skill.follow_up !== insight.question_number
      || insight.planning_evidence !== skill.planning_evidence || !insight.planning_focus?.trim()) return null;
  // The server strips identifiers from this authored skill. No student writing,
  // marks, predicted misconceptions, teacher labels or question text in the note.
  const focus = insight.planning_focus.trim();
  const steps = [
    ['3 min', 'Model a fresh example. Pause before the key step and ask what to do next.'],
    ['6 min', 'Try a second example in pairs. One partner explains the reasoning and the other checks it. Switch roles.'],
    ['3 min', 'Give an independent exit ticket with a new example. Ask for a reason, then review the work before moving on.'],
  ];
  const note = [`Tomorrow, revisit “${focus}” for 12 minutes.`, ...steps.map(step => step.join(' · '))].join('\n');
  return { focus, steps, note };
}
