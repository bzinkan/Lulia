import { interventionHref } from './makeChoices.mjs';

export function skillAdvice(skill) {
  if (skill.old_key) return 'Some papers use an earlier answer key. Review those scores before choosing practice.';
  if (skill.limited) return skill.questions.length === 1
    ? 'Only one question checked this skill. Try a second example before drawing a conclusion.'
    : 'Only a few papers have scores for this skill. Check more work before deciding what to reteach.';
  if (skill.needs_look) return 'Review the missed questions together, then check the skill with a new example.';
  if (skill.follow_up) return 'The class earned most of the points. Look at the repeated errors before moving on.';
  return 'Try the skill in a new situation to see whether students can apply it independently.';
}

// Create rechecks this exact question. No skill wording, marks or answers travel in the address.
export function skillActions(classId, assignmentId, skill) {
  const number = skill.follow_up;
  if (skill.old_key || !number || !skill.questions.includes(number)) return [];
  return [['worksheet', 'Guided practice'], ['exit_ticket', 'Reassess with an exit ticket']]
    .map(([kind, label]) => ({ label, href: interventionHref(classId, assignmentId, number, kind) }))
    .filter(action => action.href);
}
